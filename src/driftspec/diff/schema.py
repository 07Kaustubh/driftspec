"""Schema comparison engine for detecting drift between expected and actual responses."""

from __future__ import annotations

from typing import Any

from driftspec.models import DriftResult, DriftType, Severity


def compare_response_to_schema(
    actual_response: dict[str, Any],
    expected_schema: dict[str, Any],
    endpoint: str,
    status_code: str,
    base_path: str = "response.body",
) -> list[DriftResult]:
    """Compare an actual API response body against the expected OpenAPI schema.

    Args:
        actual_response: The actual JSON response body
        expected_schema: The OpenAPI schema for this response
        endpoint: Endpoint identifier (e.g., "GET /pets/{id}")
        status_code: The HTTP status code
        base_path: Base JSON path for field tracking

    Returns:
        List of drift results found
    """
    drifts: list[DriftResult] = []
    _compare_object(actual_response, expected_schema, endpoint, base_path, drifts)
    return drifts


def compare_status_codes(
    actual_status: int,
    documented_statuses: list[str],
    endpoint: str,
) -> list[DriftResult]:
    """Compare actual response status code against documented status codes."""
    drifts: list[DriftResult] = []
    actual_str = str(actual_status)

    # Check for default response
    has_default = "default" in documented_statuses

    if actual_str not in documented_statuses and not has_default:
        # Determine severity based on status class
        if actual_status >= 500:
            severity = Severity.CRITICAL
        elif actual_status >= 400:
            severity = Severity.WARNING
        else:
            severity = Severity.WARNING

        drifts.append(
            DriftResult(
                endpoint=endpoint,
                drift_type=DriftType.UNDOCUMENTED_STATUS,
                severity=severity,
                expected=f"One of: {', '.join(documented_statuses)}",
                actual=actual_str,
                field_path="response.status_code",
                description=(
                    f"API returned status {actual_status} which is not documented "
                    f"in the spec. Documented statuses: {', '.join(documented_statuses)}"
                ),
            )
        )

    return drifts


def _compare_object(
    actual: Any,
    schema: dict[str, Any],
    endpoint: str,
    path: str,
    drifts: list[DriftResult],
) -> None:
    """Recursively compare an actual value against a schema definition."""
    if not isinstance(schema, dict):
        return

    # Handle nullable
    nullable = schema.get("nullable", False)
    if actual is None and nullable:
        return

    # Handle oneOf/anyOf/allOf
    if "oneOf" in schema:
        _compare_one_of(actual, schema["oneOf"], endpoint, path, drifts)
        return
    if "anyOf" in schema:
        _compare_any_of(actual, schema["anyOf"], endpoint, path, drifts)
        return
    if "allOf" in schema:
        merged = _merge_all_of(schema["allOf"])
        _compare_object(actual, merged, endpoint, path, drifts)
        return

    schema_type = schema.get("type")

    # Handle object type
    if schema_type == "object" or "properties" in schema:
        _compare_object_fields(actual, schema, endpoint, path, drifts)
    elif schema_type == "array":
        _compare_array(actual, schema, endpoint, path, drifts)
    else:
        # Primitive type check
        _compare_type(actual, schema, endpoint, path, drifts)


def _compare_object_fields(
    actual: Any,
    schema: dict[str, Any],
    endpoint: str,
    path: str,
    drifts: list[DriftResult],
) -> None:
    """Compare object fields against schema properties."""
    if not isinstance(actual, dict):
        if actual is not None:
            drifts.append(
                DriftResult(
                    endpoint=endpoint,
                    drift_type=DriftType.WRONG_TYPE,
                    severity=Severity.CRITICAL,
                    expected="object",
                    actual=type(actual).__name__,
                    field_path=path,
                    description=f"Expected object at {path}, got {type(actual).__name__}",
                )
            )
        return

    properties = schema.get("properties", {})
    required_fields = set(schema.get("required", []))

    # Check for missing required fields in actual response
    for field_name in required_fields:
        if field_name not in actual:
            drifts.append(
                DriftResult(
                    endpoint=endpoint,
                    drift_type=DriftType.MISSING_FIELD,
                    severity=Severity.CRITICAL,
                    expected=f"Required field '{field_name}'",
                    actual="Field not present in response",
                    field_path=f"{path}.{field_name}",
                    description=(
                        f"Required field '{field_name}' is documented in the spec "
                        f"but missing from the actual API response at {path}"
                    ),
                )
            )

    # Check for undocumented fields in actual response
    additional_properties = schema.get("additionalProperties", True)
    for field_name in actual:
        field_path = f"{path}.{field_name}"
        if field_name not in properties:
            if additional_properties is False or (
                isinstance(additional_properties, dict) and not additional_properties
            ):
                drifts.append(
                    DriftResult(
                        endpoint=endpoint,
                        drift_type=DriftType.UNDOCUMENTED_FIELD,
                        severity=Severity.WARNING,
                        expected="Field not in spec",
                        actual=f"Field '{field_name}' present with value type: {type(actual[field_name]).__name__}",
                        field_path=field_path,
                        description=(
                            f"Field '{field_name}' is returned by the API but not "
                            f"documented in the OpenAPI spec at {path}"
                        ),
                    )
                )
        else:
            # Recurse into documented fields
            field_schema = properties[field_name]
            if isinstance(field_schema, dict):
                _compare_object(
                    actual[field_name], field_schema, endpoint, field_path, drifts
                )


def _compare_array(
    actual: Any,
    schema: dict[str, Any],
    endpoint: str,
    path: str,
    drifts: list[DriftResult],
) -> None:
    """Compare array response against schema."""
    if not isinstance(actual, list):
        if actual is not None:
            drifts.append(
                DriftResult(
                    endpoint=endpoint,
                    drift_type=DriftType.WRONG_TYPE,
                    severity=Severity.CRITICAL,
                    expected="array",
                    actual=type(actual).__name__,
                    field_path=path,
                    description=f"Expected array at {path}, got {type(actual).__name__}",
                )
            )
        return

    # Check items schema against first few elements
    items_schema = schema.get("items", {})
    if items_schema and actual:
        for i, item in enumerate(actual[:3]):  # Check first 3 items
            _compare_object(item, items_schema, endpoint, f"{path}[{i}]", drifts)


def _compare_type(
    actual: Any,
    schema: dict[str, Any],
    endpoint: str,
    path: str,
    drifts: list[DriftResult],
) -> None:
    """Compare a primitive value's type against the expected schema type."""
    if actual is None:
        if not schema.get("nullable", False):
            # Null when not nullable - might be a missing optional field
            return
        return

    schema_type = schema.get("type")
    if schema_type is None:
        return

    actual_type = _get_json_type(actual)
    expected_types = _normalize_type(schema_type)

    if actual_type not in expected_types:
        # Special case: integer is valid for number
        if actual_type == "integer" and "number" in expected_types:
            return

        drifts.append(
            DriftResult(
                endpoint=endpoint,
                drift_type=DriftType.WRONG_TYPE,
                severity=Severity.CRITICAL,
                expected=schema_type,
                actual=actual_type,
                field_path=path,
                description=(
                    f"Type mismatch at {path}: spec says '{schema_type}' "
                    f"but API returns '{actual_type}'"
                ),
            )
        )


def _compare_one_of(
    actual: Any,
    schemas: list[dict[str, Any]],
    endpoint: str,
    path: str,
    drifts: list[DriftResult],
) -> None:
    """Check if actual matches any of the oneOf schemas."""
    for schema in schemas:
        test_drifts: list[DriftResult] = []
        _compare_object(actual, schema, endpoint, path, test_drifts)
        if not test_drifts:
            return  # Matches at least one
    # None matched - report as schema mismatch
    drifts.append(
        DriftResult(
            endpoint=endpoint,
            drift_type=DriftType.SCHEMA_MISMATCH,
            severity=Severity.WARNING,
            expected=f"One of {len(schemas)} schemas",
            actual=str(type(actual).__name__),
            field_path=path,
            description=f"Value at {path} doesn't match any of the oneOf schemas",
        )
    )


def _compare_any_of(
    actual: Any,
    schemas: list[dict[str, Any]],
    endpoint: str,
    path: str,
    drifts: list[DriftResult],
) -> None:
    """Check if actual matches any of the anyOf schemas."""
    # anyOf behaves similarly to oneOf for comparison purposes
    _compare_one_of(actual, schemas, endpoint, path, drifts)


def _merge_all_of(schemas: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge allOf schemas into a single schema."""
    merged: dict[str, Any] = {"type": "object", "properties": {}, "required": []}
    for schema in schemas:
        if not isinstance(schema, dict):
            continue
        if "properties" in schema:
            merged["properties"].update(schema["properties"])
        if "required" in schema:
            merged["required"].extend(schema["required"])
        # Inherit other attributes from last schema
        for key in ("type", "additionalProperties", "nullable"):
            if key in schema:
                merged[key] = schema[key]
    return merged


def _get_json_type(value: Any) -> str:
    """Get the JSON type name for a Python value."""
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    if value is None:
        return "null"
    return "unknown"


def _normalize_type(schema_type: str | list[str]) -> set[str]:
    """Normalize schema type to a set of valid types."""
    if isinstance(schema_type, list):
        return set(schema_type)
    return {schema_type}

"""OpenAPI 3.x spec parser with $ref resolution and endpoint extraction."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import jsonref
import yaml
from openapi_spec_validator import validate

from driftspec.models import EndpointInfo


def load_spec_from_file(path: Path) -> dict[str, Any]:
    """Load an OpenAPI spec from a local file (JSON or YAML)."""
    content = path.read_text(encoding="utf-8")
    if path.suffix in (".json",):
        raw = json.loads(content)
    else:
        raw = yaml.safe_load(content)
    return raw


def load_spec_from_url(url: str) -> dict[str, Any]:
    """Load an OpenAPI spec from a URL."""
    response = httpx.get(url, timeout=30, follow_redirects=True)
    response.raise_for_status()
    content_type = response.headers.get("content-type", "")
    if "json" in content_type or url.endswith(".json"):
        return response.json()
    return yaml.safe_load(response.text)


def load_spec_from_stdin(content: str) -> dict[str, Any]:
    """Load an OpenAPI spec from stdin content."""
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return yaml.safe_load(content)



def _deep_convert(obj: Any) -> Any:
    """Recursively convert JsonRef proxy objects to plain Python types."""
    if isinstance(obj, dict):
        return {k: _deep_convert(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_deep_convert(item) for item in obj]
    return obj

def resolve_refs(spec: dict[str, Any], max_depth: int = 5) -> dict[str, Any]:
    """Resolve $ref references in the spec up to a given depth."""
    # jsonref handles $ref resolution
    resolved = jsonref.replace_refs(spec)
    # Convert back to plain dict to avoid JsonRef proxy objects
    return _deep_convert(resolved)


def validate_spec(spec: dict[str, Any]) -> list[str]:
    """Validate an OpenAPI spec. Returns list of errors (empty if valid)."""
    errors: list[str] = []
    try:
        validate(spec)
    except Exception as e:
        errors.append(str(e))
    return errors


def extract_endpoints(spec: dict[str, Any]) -> list[EndpointInfo]:
    """Extract all endpoint information from a parsed OpenAPI spec."""
    endpoints: list[EndpointInfo] = []
    paths = spec.get("paths", {})

    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue

        # Path-level parameters
        path_params = path_item.get("parameters", [])

        for method in ("get", "post", "put", "patch", "delete", "head", "options"):
            operation = path_item.get(method)
            if operation is None:
                continue

            # Merge path-level and operation-level parameters
            op_params = operation.get("parameters", [])
            all_params = _merge_parameters(path_params, op_params)

            # Extract request body
            request_body = operation.get("requestBody")
            if request_body and isinstance(request_body, dict):
                request_body = _simplify_request_body(request_body)

            # Extract responses
            responses = _extract_responses(operation.get("responses", {}))

            endpoint = EndpointInfo(
                method=method.upper(),
                path=path,
                summary=operation.get("summary") or operation.get("description", ""),
                parameters=all_params,
                request_body=request_body,
                responses=responses,
            )
            endpoints.append(endpoint)

    return endpoints


def _merge_parameters(
    path_params: list[dict], op_params: list[dict]
) -> list[dict]:
    """Merge path-level and operation-level parameters (op overrides path)."""
    merged: dict[str, dict] = {}
    for param in path_params:
        if isinstance(param, dict):
            key = f"{param.get('in', '')}:{param.get('name', '')}"
            merged[key] = param
    for param in op_params:
        if isinstance(param, dict):
            key = f"{param.get('in', '')}:{param.get('name', '')}"
            merged[key] = param
    return list(merged.values())


def _simplify_request_body(request_body: dict[str, Any]) -> dict[str, Any]:
    """Simplify request body to essential schema info."""
    result: dict[str, Any] = {
        "required": request_body.get("required", False),
    }
    content = request_body.get("content", {})
    for media_type, media_obj in content.items():
        if isinstance(media_obj, dict) and "schema" in media_obj:
            result["content_type"] = media_type
            result["schema"] = media_obj["schema"]
            break
    return result


def _extract_responses(responses: dict[str, Any]) -> dict[str, dict]:
    """Extract response information keyed by status code."""
    result: dict[str, dict] = {}
    for status_code, response_obj in responses.items():
        if not isinstance(response_obj, dict):
            continue
        response_info: dict[str, Any] = {
            "description": response_obj.get("description", ""),
        }
        content = response_obj.get("content", {})
        for media_type, media_obj in content.items():
            if isinstance(media_obj, dict) and "schema" in media_obj:
                response_info["content_type"] = media_type
                response_info["schema"] = media_obj["schema"]
                break
        # Extract headers
        headers = response_obj.get("headers", {})
        if headers:
            response_info["headers"] = headers
        result[str(status_code)] = response_info
    return result


def load_and_parse_spec(
    source: str, resolve: bool = True, max_ref_depth: int = 5
) -> tuple[dict[str, Any], list[EndpointInfo]]:
    """Load, validate, resolve refs, and extract endpoints from a spec.

    Args:
        source: File path, URL, or '-' for stdin
        resolve: Whether to resolve $ref references
        max_ref_depth: Maximum recursion depth for $ref resolution

    Returns:
        Tuple of (resolved spec dict, list of endpoints)
    """
    # Load the spec
    path = Path(source)
    if source.startswith(("http://", "https://")):
        spec = load_spec_from_url(source)
    elif path.exists():
        spec = load_spec_from_file(path)
    else:
        raise FileNotFoundError(f"Spec not found: {source}")

    # Resolve $refs
    if resolve:
        spec = resolve_refs(spec, max_depth=max_ref_depth)

    # Extract endpoints
    endpoints = extract_endpoints(spec)

    return spec, endpoints

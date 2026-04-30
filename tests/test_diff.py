"""Tests for schema diff engine."""

from __future__ import annotations

import pytest

from driftspec.diff.schema import (
    compare_response_to_schema,
    compare_status_codes,
)
from driftspec.models import DriftType, Severity


class TestCompareStatusCodes:
    """Tests for status code comparison."""

    def test_documented_status_code(self) -> None:
        """Test that documented status codes produce no drift."""
        drifts = compare_status_codes(
            actual_status=200,
            documented_statuses=["200", "400", "404"],
            endpoint="GET /pets/{id}",
        )
        assert len(drifts) == 0

    def test_undocumented_status_code(self) -> None:
        """Test detection of undocumented status codes."""
        drifts = compare_status_codes(
            actual_status=404,
            documented_statuses=["200", "400"],
            endpoint="GET /pets/{id}",
        )
        assert len(drifts) == 1
        assert drifts[0].drift_type == DriftType.UNDOCUMENTED_STATUS
        assert drifts[0].severity == Severity.WARNING

    def test_server_error_is_critical(self) -> None:
        """Test that 5xx undocumented status is critical."""
        drifts = compare_status_codes(
            actual_status=500,
            documented_statuses=["200"],
            endpoint="GET /pets",
        )
        assert len(drifts) == 1
        assert drifts[0].severity == Severity.CRITICAL

    def test_default_response_covers_all(self) -> None:
        """Test that 'default' response covers undocumented statuses."""
        drifts = compare_status_codes(
            actual_status=418,
            documented_statuses=["200", "default"],
            endpoint="GET /pets",
        )
        assert len(drifts) == 0


class TestCompareResponseToSchema:
    """Tests for response body schema comparison."""

    def test_matching_response(self) -> None:
        """Test that a matching response produces no drift."""
        actual = {"id": 1, "name": "doggie", "status": "available"}
        schema = {
            "type": "object",
            "properties": {
                "id": {"type": "integer"},
                "name": {"type": "string"},
                "status": {"type": "string"},
            },
        }
        drifts = compare_response_to_schema(actual, schema, "GET /pets/1", "200")
        assert len(drifts) == 0

    def test_undocumented_field(self) -> None:
        """Test detection of undocumented fields."""
        actual = {"id": 1, "name": "doggie", "created_at": "2024-01-15"}
        schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "id": {"type": "integer"},
                "name": {"type": "string"},
            },
        }
        drifts = compare_response_to_schema(actual, schema, "GET /pets/1", "200")
        undocumented = [d for d in drifts if d.drift_type == DriftType.UNDOCUMENTED_FIELD]
        assert len(undocumented) == 1
        assert "created_at" in undocumented[0].field_path

    def test_wrong_type(self) -> None:
        """Test detection of type mismatches."""
        actual = {"id": 1, "price": 29.99}
        schema = {
            "type": "object",
            "properties": {
                "id": {"type": "integer"},
                "price": {"type": "string"},
            },
        }
        drifts = compare_response_to_schema(actual, schema, "GET /pets/1", "200")
        type_errors = [d for d in drifts if d.drift_type == DriftType.WRONG_TYPE]
        assert len(type_errors) == 1
        assert type_errors[0].severity == Severity.CRITICAL

    def test_missing_required_field(self) -> None:
        """Test detection of missing required fields."""
        actual = {"id": 1}
        schema = {
            "type": "object",
            "required": ["id", "name"],
            "properties": {
                "id": {"type": "integer"},
                "name": {"type": "string"},
            },
        }
        drifts = compare_response_to_schema(actual, schema, "GET /pets/1", "200")
        missing = [d for d in drifts if d.drift_type == DriftType.MISSING_FIELD]
        assert len(missing) == 1
        assert "name" in missing[0].field_path

    def test_nested_object_comparison(self) -> None:
        """Test drift detection in nested objects."""
        actual = {"id": 1, "category": {"id": 1, "name": "Dogs", "extra": True}}
        schema = {
            "type": "object",
            "properties": {
                "id": {"type": "integer"},
                "category": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "id": {"type": "integer"},
                        "name": {"type": "string"},
                    },
                },
            },
        }
        drifts = compare_response_to_schema(actual, schema, "GET /pets/1", "200")
        undocumented = [d for d in drifts if d.drift_type == DriftType.UNDOCUMENTED_FIELD]
        assert len(undocumented) == 1
        assert "extra" in undocumented[0].field_path

    def test_array_items_comparison(self) -> None:
        """Test drift detection in array items."""
        actual = [{"id": 1, "name": "doggie", "secret": "hidden"}]
        schema = {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "integer"},
                    "name": {"type": "string"},
                },
            },
        }
        drifts = compare_response_to_schema(actual, schema, "GET /pets", "200")
        undocumented = [d for d in drifts if d.drift_type == DriftType.UNDOCUMENTED_FIELD]
        assert len(undocumented) >= 1

    def test_nullable_field(self) -> None:
        """Test that nullable fields don't trigger drift when null."""
        actual = {"id": 1, "name": None}
        schema = {
            "type": "object",
            "properties": {
                "id": {"type": "integer"},
                "name": {"type": "string", "nullable": True},
            },
        }
        drifts = compare_response_to_schema(actual, schema, "GET /pets/1", "200")
        assert len(drifts) == 0

    def test_integer_valid_for_number(self) -> None:
        """Test that integer is accepted when number type is expected."""
        actual = {"value": 42}
        schema = {
            "type": "object",
            "properties": {
                "value": {"type": "number"},
            },
        }
        drifts = compare_response_to_schema(actual, schema, "GET /data", "200")
        assert len(drifts) == 0

    def test_wrong_type_object_vs_primitive(self) -> None:
        """Test type mismatch between object and primitive."""
        actual = "not an object"
        schema = {"type": "object", "properties": {"id": {"type": "integer"}}}
        drifts = compare_response_to_schema(actual, schema, "GET /data", "200")
        type_errors = [d for d in drifts if d.drift_type == DriftType.WRONG_TYPE]
        assert len(type_errors) == 1

    def test_additional_properties_allowed(self) -> None:
        """Test that extra fields are OK when additionalProperties is true."""
        actual = {"id": 1, "extra_field": "value"}
        schema = {
            "type": "object",
            "additionalProperties": True,
            "properties": {
                "id": {"type": "integer"},
            },
        }
        drifts = compare_response_to_schema(actual, schema, "GET /pets/1", "200")
        undocumented = [d for d in drifts if d.drift_type == DriftType.UNDOCUMENTED_FIELD]
        assert len(undocumented) == 0

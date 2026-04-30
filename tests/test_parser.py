"""Tests for OpenAPI parser module."""

from __future__ import annotations

from pathlib import Path

import pytest

from driftspec.parser.openapi import (
    extract_endpoints,
    load_and_parse_spec,
    load_spec_from_file,
    resolve_refs,
    validate_spec,
)


class TestLoadSpec:
    """Tests for spec loading functionality."""

    def test_load_yaml_spec(self, petstore_spec_path: Path) -> None:
        """Test loading a YAML spec file."""
        spec = load_spec_from_file(petstore_spec_path)
        assert spec is not None
        assert "openapi" in spec
        assert spec["openapi"] == "3.0.3"
        assert "paths" in spec
        assert "components" in spec

    def test_load_stale_spec(self, petstore_stale_spec_path: Path) -> None:
        """Test loading the stale spec file."""
        spec = load_spec_from_file(petstore_stale_spec_path)
        assert spec is not None
        assert "paths" in spec

    def test_load_nonexistent_file(self) -> None:
        """Test loading a file that doesn't exist."""
        with pytest.raises(FileNotFoundError):
            load_and_parse_spec("/nonexistent/path.yaml")


class TestResolveRefs:
    """Tests for $ref resolution."""

    def test_resolve_refs_basic(self, petstore_spec_path: Path) -> None:
        """Test that $refs are resolved."""
        spec = load_spec_from_file(petstore_spec_path)
        resolved = resolve_refs(spec)

        # The Pet schema ref should be resolved in the response
        post_pet = resolved["paths"]["/pet"]["post"]
        response_schema = post_pet["responses"]["200"]["content"]["application/json"]["schema"]
        # After resolution, it should have the actual properties, not $ref
        assert "properties" in response_schema
        assert "name" in response_schema["properties"]

    def test_resolve_nested_refs(self, petstore_spec_path: Path) -> None:
        """Test that nested $refs (e.g., Category inside Pet) are resolved."""
        spec = load_spec_from_file(petstore_spec_path)
        resolved = resolve_refs(spec)

        pet_schema = resolved["components"]["schemas"]["Pet"]
        category = pet_schema["properties"]["category"]
        # Category ref should be resolved to have properties
        assert "properties" in category
        assert "id" in category["properties"]
        assert "name" in category["properties"]


class TestExtractEndpoints:
    """Tests for endpoint extraction."""

    def test_extract_endpoints_count(self, petstore_spec_path: Path) -> None:
        """Test correct number of endpoints extracted."""
        spec = load_spec_from_file(petstore_spec_path)
        resolved = resolve_refs(spec)
        endpoints = extract_endpoints(resolved)

        # petstore.yaml has: POST /pet, GET /pet/{petId}, PUT /pet/{petId},
        # DELETE /pet/{petId}, GET /pet/findByStatus, GET /store/inventory
        assert len(endpoints) == 6

    def test_endpoint_methods(self, petstore_spec_path: Path) -> None:
        """Test endpoint method extraction."""
        spec = load_spec_from_file(petstore_spec_path)
        resolved = resolve_refs(spec)
        endpoints = extract_endpoints(resolved)

        methods = {ep.method for ep in endpoints}
        assert "GET" in methods
        assert "POST" in methods
        assert "PUT" in methods
        assert "DELETE" in methods

    def test_endpoint_paths(self, petstore_spec_path: Path) -> None:
        """Test endpoint path extraction."""
        spec = load_spec_from_file(petstore_spec_path)
        resolved = resolve_refs(spec)
        endpoints = extract_endpoints(resolved)

        paths = {ep.path for ep in endpoints}
        assert "/pet" in paths
        assert "/pet/{petId}" in paths
        assert "/pet/findByStatus" in paths
        assert "/store/inventory" in paths

    def test_endpoint_parameters(self, petstore_spec_path: Path) -> None:
        """Test endpoint parameter extraction."""
        spec = load_spec_from_file(petstore_spec_path)
        resolved = resolve_refs(spec)
        endpoints = extract_endpoints(resolved)

        # Find GET /pet/{petId}
        get_pet = next(
            ep for ep in endpoints
            if ep.method == "GET" and ep.path == "/pet/{petId}"
        )
        assert len(get_pet.parameters) == 1
        assert get_pet.parameters[0]["name"] == "petId"
        assert get_pet.parameters[0]["in"] == "path"

    def test_endpoint_responses(self, petstore_spec_path: Path) -> None:
        """Test endpoint response extraction."""
        spec = load_spec_from_file(petstore_spec_path)
        resolved = resolve_refs(spec)
        endpoints = extract_endpoints(resolved)

        # Find GET /pet/{petId}
        get_pet = next(
            ep for ep in endpoints
            if ep.method == "GET" and ep.path == "/pet/{petId}"
        )
        assert "200" in get_pet.responses
        assert "400" in get_pet.responses
        assert "404" in get_pet.responses

    def test_endpoint_request_body(self, petstore_spec_path: Path) -> None:
        """Test request body extraction."""
        spec = load_spec_from_file(petstore_spec_path)
        resolved = resolve_refs(spec)
        endpoints = extract_endpoints(resolved)

        # Find POST /pet
        post_pet = next(
            ep for ep in endpoints
            if ep.method == "POST" and ep.path == "/pet"
        )
        assert post_pet.request_body is not None
        assert post_pet.request_body["required"] is True


class TestLoadAndParseSpec:
    """Tests for the combined load-and-parse function."""

    def test_load_and_parse(self, petstore_spec_path: Path) -> None:
        """Test the complete load-and-parse pipeline."""
        spec, endpoints = load_and_parse_spec(str(petstore_spec_path))
        assert spec is not None
        assert len(endpoints) > 0
        assert "paths" in spec

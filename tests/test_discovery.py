"""Tests for Discovery Agent (mocked HTTP + mocked LLM)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import respx
from httpx import Response

from driftspec.agents.discovery import (
    _substitute_path_params,
    compare_response_node,
    create_discovery_graph,
    generate_payload_node,
    parse_spec_node,
    should_continue,
)
from driftspec.models import DriftType, EndpointInfo, Severity


class TestDiscoveryHelpers:
    """Tests for discovery agent helper functions."""

    def test_substitute_path_params(self) -> None:
        """Test path parameter substitution."""
        path = "/pets/{petId}/toys/{toyId}"
        params = {"petId": 42, "toyId": 7}
        result = _substitute_path_params(path, params)
        assert result == "/pets/42/toys/7"

    def test_substitute_path_params_defaults(self) -> None:
        """Test that unmatched params get default values."""
        path = "/pets/{petId}"
        params = {}
        result = _substitute_path_params(path, params)
        assert result == "/pets/1"  # Default substitution

    def test_should_continue_true(self) -> None:
        """Test should_continue returns 'continue' when more endpoints exist."""
        state = {
            "current_index": 0,
            "endpoints": [MagicMock(), MagicMock()],
            "spec": {},
            "results": [],
            "errors": [],
            "base_url": "",
            "crawler_config": {},
            "llm_config": {},
            "discover_undocumented": False,
            "payloads": [],
        }
        assert should_continue(state) == "continue"

    def test_should_continue_done(self) -> None:
        """Test should_continue returns 'done' when at last endpoint."""
        state = {
            "current_index": 1,
            "endpoints": [MagicMock(), MagicMock()],
            "spec": {},
            "results": [],
            "errors": [],
            "base_url": "",
            "crawler_config": {},
            "llm_config": {},
            "discover_undocumented": False,
            "payloads": [],
        }
        assert should_continue(state) == "done"


class TestParseSpecNode:
    """Tests for parse_spec_node."""

    def test_initializes_state(self) -> None:
        """Test that parse_spec_node initializes correctly."""
        state = {
            "spec": {"openapi": "3.0.3"},
            "endpoints": [],
            "current_index": 0,
            "results": [],
            "errors": [],
            "base_url": "",
            "crawler_config": {},
            "llm_config": {},
            "discover_undocumented": False,
            "payloads": [],
        }
        result = parse_spec_node(state)
        assert result["current_index"] == 0
        assert result["results"] == []
        assert result["errors"] == []


class TestGeneratePayloadNode:
    """Tests for payload generation with mocked LLM."""

    @patch("driftspec.agents.discovery._get_llm")
    def test_generates_payloads(self, mock_get_llm: MagicMock) -> None:
        """Test payload generation with mocked LLM."""
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(
            content='{"payloads": [{"description": "Get pet", "params": {"petId": 1}, "body": null, "expected_status": 200}]}'
        )
        mock_get_llm.return_value = mock_llm

        endpoint = EndpointInfo(
            method="GET",
            path="/pets/{petId}",
            parameters=[{"name": "petId", "in": "path", "schema": {"type": "integer"}}],
            responses={"200": {"description": "Success"}},
        )

        state = {
            "spec": {},
            "endpoints": [endpoint],
            "current_index": 0,
            "results": [],
            "errors": [],
            "base_url": "http://localhost",
            "crawler_config": {"base_url": "http://localhost"},
            "llm_config": {"provider": "openai", "model": "gpt-4o-mini", "openai_api_key": "test"},
            "discover_undocumented": False,
            "payloads": [],
        }

        result = generate_payload_node(state)
        assert "payloads" in result
        assert len(result["payloads"]) == 1
        assert result["payloads"][0]["expected_status"] == 200

    @patch("driftspec.agents.discovery._get_llm")
    def test_fallback_on_llm_failure(self, mock_get_llm: MagicMock) -> None:
        """Test that payload generation falls back on LLM error."""
        mock_get_llm.side_effect = Exception("LLM unavailable")

        endpoint = EndpointInfo(
            method="GET",
            path="/pets",
            responses={"200": {"description": "Success"}},
        )

        state = {
            "spec": {},
            "endpoints": [endpoint],
            "current_index": 0,
            "results": [],
            "errors": [],
            "base_url": "http://localhost",
            "crawler_config": {"base_url": "http://localhost"},
            "llm_config": {"provider": "openai", "model": "gpt-4o-mini", "openai_api_key": "test"},
            "discover_undocumented": False,
            "payloads": [],
        }

        result = generate_payload_node(state)
        assert len(result["payloads"]) == 1
        assert result["payloads"][0]["description"] == "Default happy path request"


class TestCompareResponseNode:
    """Tests for response comparison node."""

    def test_detects_undocumented_status(self) -> None:
        """Test detection of undocumented status codes."""
        endpoint = EndpointInfo(
            method="GET",
            path="/pets/{petId}",
            responses={"200": {"description": "Success", "schema": {"type": "object", "properties": {"id": {"type": "integer"}}}}},
        )

        state = {
            "spec": {},
            "endpoints": [endpoint],
            "current_index": 0,
            "results": [],
            "errors": [],
            "base_url": "",
            "crawler_config": {},
            "llm_config": {},
            "discover_undocumented": False,
            "payloads": [
                {
                    "description": "test",
                    "params": {},
                    "body": None,
                    "expected_status": 200,
                    "response": {
                        "status_code": 404,
                        "body": {"message": "Not found"},
                        "headers": {},
                        "error": None,
                    },
                }
            ],
        }

        result = compare_response_node(state)
        drifts = result["results"]
        undocumented_status = [d for d in drifts if d.drift_type == DriftType.UNDOCUMENTED_STATUS]
        assert len(undocumented_status) == 1


class TestDiscoveryGraph:
    """Tests for the compiled discovery graph."""

    def test_graph_compiles(self) -> None:
        """Test that the discovery graph compiles without error."""
        graph = create_discovery_graph()
        assert graph is not None

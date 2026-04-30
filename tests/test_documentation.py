"""Tests for Documentation Agent (mocked LLM)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from driftspec.agents.documentation import (
    create_documentation_graph,
    generate_doc_node,
    generate_fixed_spec,
    init_documentation_node,
    run_documentation,
    should_continue_docs,
)
from driftspec.models import DocPatch, DriftResult, DriftType, Severity


@pytest.fixture
def sample_drift_results() -> list[DriftResult]:
    """Sample drift results for testing."""
    return [
        DriftResult(
            endpoint="GET /pets/{petId}",
            drift_type=DriftType.UNDOCUMENTED_FIELD,
            severity=Severity.WARNING,
            expected="Field not in spec",
            actual="Field 'created_at' present",
            field_path="response.body.created_at",
            description="Field 'created_at' returned by API but not documented",
        ),
        DriftResult(
            endpoint="GET /pets/{petId}",
            drift_type=DriftType.WRONG_TYPE,
            severity=Severity.CRITICAL,
            expected="string",
            actual="number",
            field_path="response.body.price",
            description="Type mismatch: spec says 'string' but API returns 'number'",
        ),
    ]


class TestDocumentationHelpers:
    """Tests for documentation agent helper functions."""

    def test_should_continue_docs_true(self, sample_drift_results: list[DriftResult]) -> None:
        """Test should_continue_docs returns 'continue' when more drifts exist."""
        state = {
            "drift_results": sample_drift_results,
            "current_index": 0,
            "generated_docs": [],
            "pr_body": "",
            "pr_title": "",
            "llm_config": {},
            "spec_content": "",
            "spec_path": "",
            "errors": [],
        }
        assert should_continue_docs(state) == "continue"

    def test_should_continue_docs_done(self, sample_drift_results: list[DriftResult]) -> None:
        """Test should_continue_docs returns 'done' at last drift."""
        state = {
            "drift_results": sample_drift_results,
            "current_index": 1,
            "generated_docs": [],
            "pr_body": "",
            "pr_title": "",
            "llm_config": {},
            "spec_content": "",
            "spec_path": "",
            "errors": [],
        }
        assert should_continue_docs(state) == "done"

    def test_init_documentation_node(self) -> None:
        """Test initialization of documentation state."""
        state = {
            "drift_results": [],
            "current_index": 5,
            "generated_docs": [],
            "pr_body": "old",
            "pr_title": "old",
            "llm_config": {},
            "spec_content": "",
            "spec_path": "",
            "errors": [],
        }
        result = init_documentation_node(state)
        assert result["current_index"] == 0
        assert result["generated_docs"] == []
        assert result["pr_body"] == ""
        assert result["pr_title"] == ""


class TestGenerateDocNode:
    """Tests for doc generation with mocked LLM."""

    @patch("driftspec.agents.documentation._get_llm")
    def test_generates_doc_patch(
        self, mock_get_llm: MagicMock, sample_drift_results: list[DriftResult]
    ) -> None:
        """Test doc patch generation with mocked LLM."""
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(
            content='{"description": "Added created_at field", "openapi_yaml": "created_at:\\n  type: string\\n  format: date-time", "changelog_entry": "Added missing created_at field documentation"}'
        )
        mock_get_llm.return_value = mock_llm

        state = {
            "drift_results": sample_drift_results,
            "current_index": 0,
            "generated_docs": [],
            "pr_body": "",
            "pr_title": "",
            "llm_config": {"provider": "openai", "model": "gpt-4o-mini", "openai_api_key": "test"},
            "spec_content": "",
            "spec_path": "openapi.yaml",
            "errors": [],
        }

        result = generate_doc_node(state)
        assert len(result["generated_docs"]) == 1
        assert result["generated_docs"][0].description == "Added created_at field"


class TestGenerateFixedSpec:
    """Tests for fixed spec generation."""

    def test_adds_undocumented_endpoint(self) -> None:
        """Test that undocumented endpoints are added to the spec."""
        spec = {
            "openapi": "3.0.3",
            "paths": {
                "/pets": {"get": {"responses": {"200": {"description": "OK"}}}},
            },
        }
        drifts = [
            DriftResult(
                endpoint="GET /pets/{petId}/vaccinations",
                drift_type=DriftType.UNDOCUMENTED_ENDPOINT,
                severity=Severity.WARNING,
                description="Undocumented endpoint exists",
            ),
        ]
        result = generate_fixed_spec(spec, drifts)
        assert "/pets/{petId}/vaccinations" in result
        assert "Undocumented endpoint" in result

    def test_adds_undocumented_status(self) -> None:
        """Test that undocumented status codes are added."""
        spec = {
            "openapi": "3.0.3",
            "paths": {
                "/pets/{petId}": {
                    "get": {"responses": {"200": {"description": "OK"}}},
                },
            },
        }
        drifts = [
            DriftResult(
                endpoint="GET /pets/{petId}",
                drift_type=DriftType.UNDOCUMENTED_STATUS,
                severity=Severity.WARNING,
                actual="404",
                description="API returns 404 but not documented",
            ),
        ]
        result = generate_fixed_spec(spec, drifts)
        assert "404" in result


class TestDocumentationGraph:
    """Tests for the compiled documentation graph."""

    def test_graph_compiles(self) -> None:
        """Test that the documentation graph compiles without error."""
        graph = create_documentation_graph()
        assert graph is not None

    @patch("driftspec.agents.documentation._get_llm")
    def test_run_documentation_empty(self, mock_get_llm: MagicMock) -> None:
        """Test run_documentation with no drift results."""
        patches, title, body = run_documentation(
            drift_results=[],
            llm_config={"provider": "openai", "model": "gpt-4o-mini", "openai_api_key": "test"},
        )
        assert patches == []
        assert "No drift" in title

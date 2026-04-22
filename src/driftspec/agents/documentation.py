"""Documentation Agent - LangGraph state machine for generating documentation patches."""

from __future__ import annotations

import json
import logging
from typing import Any, TypedDict

import yaml
from langgraph.graph import END, START, StateGraph

from driftspec.agents.prompts import (
    DOCUMENTATION_DOC_GENERATION_PROMPT,
    DOCUMENTATION_PR_TITLE_PROMPT,
)
from driftspec.models import DocPatch, DriftResult

logger = logging.getLogger(__name__)


class DocumentationState(TypedDict):
    """State for the Documentation Agent graph."""

    drift_results: list[DriftResult]
    current_index: int
    generated_docs: list[DocPatch]
    pr_body: str
    pr_title: str
    llm_config: dict
    spec_content: str
    spec_path: str
    errors: list[str]


def _get_llm(config: dict) -> Any:
    """Get the LLM instance based on configuration."""
    provider = config.get("provider", "openai")
    model = config.get("model", "gpt-4o-mini")

    if provider == "ollama":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model,
            base_url=config.get("ollama_base_url", "http://localhost:11434") + "/v1",
            api_key="ollama",  # type: ignore[arg-type]
            temperature=0,
        )
    else:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model,
            api_key=config.get("openai_api_key", ""),  # type: ignore[arg-type]
            temperature=0,
        )


def init_documentation_node(state: DocumentationState) -> dict:
    """Initialize the documentation generation process."""
    return {
        "current_index": 0,
        "generated_docs": [],
        "errors": [],
        "pr_body": "",
        "pr_title": "",
    }


def generate_doc_node(state: DocumentationState) -> dict:
    """Generate documentation patch for the current drift result."""
    idx = state["current_index"]
    drift_results = state["drift_results"]
    generated_docs = list(state.get("generated_docs", []))

    if idx >= len(drift_results):
        return {"generated_docs": generated_docs}

    drift = drift_results[idx]
    llm_config = state["llm_config"]

    try:
        llm = _get_llm(llm_config)
        prompt = DOCUMENTATION_DOC_GENERATION_PROMPT.format(
            endpoint=drift.endpoint,
            drift_type=drift.drift_type.value,
            expected=drift.expected or "Not specified",
            actual=drift.actual or "Not specified",
            field_path=drift.field_path or "N/A",
        )

        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)

        # Parse the JSON response
        try:
            doc_data = json.loads(content)
        except json.JSONDecodeError:
            start = content.find("{")
            end = content.rfind("}") + 1
            if start >= 0 and end > start:
                doc_data = json.loads(content[start:end])
            else:
                doc_data = {
                    "description": drift.description,
                    "openapi_yaml": "",
                    "changelog_entry": drift.description,
                }

        # Create a DocPatch
        patch = DocPatch(
            file_path=state.get("spec_path", "openapi.yaml"),
            original_content="",  # Will be filled when applying
            patched_content=doc_data.get("openapi_yaml", ""),
            description=doc_data.get("description", drift.description),
        )
        generated_docs.append(patch)

        # Store suggested fix back on the drift result
        drift.suggested_fix = doc_data.get("openapi_yaml", "")

    except Exception as e:
        errors = list(state.get("errors", []))
        errors.append(f"Doc generation failed for {drift.endpoint}: {e}")
        return {"generated_docs": generated_docs, "errors": errors}

    return {"generated_docs": generated_docs}


def next_drift_node(state: DocumentationState) -> dict:
    """Move to the next drift result."""
    return {"current_index": state["current_index"] + 1}


def generate_pr_content_node(state: DocumentationState) -> dict:
    """Generate PR title and body from all drift findings."""
    drift_results = state["drift_results"]
    llm_config = state["llm_config"]

    if not drift_results:
        return {
            "pr_title": "fix(api): No drift detected",
            "pr_body": "No schema drift issues found.",
        }

    # Generate PR title
    types = list(set(d.drift_type.value for d in drift_results))
    severities = list(set(d.severity.value for d in drift_results))

    try:
        llm = _get_llm(llm_config)
        title_prompt = DOCUMENTATION_PR_TITLE_PROMPT.format(
            count=len(drift_results),
            types=", ".join(types),
            severities=", ".join(severities),
        )
        response = llm.invoke(title_prompt)
        pr_title = (
            response.content.strip()
            if hasattr(response, "content")
            else str(response).strip()
        )
    except Exception:
        pr_title = f"fix(api): Resolve {len(drift_results)} schema drift issues detected by DriftSpec"

    # Generate PR body
    from datetime import datetime

    from driftspec.models import ScanReport
    from driftspec.output.markdown import generate_pr_body

    report = ScanReport(
        spec_path=state.get("spec_path", ""),
        base_url="",
        scanned_at=datetime.now(),
        total_endpoints=0,
        endpoints_scanned=0,
        total_drifts=len(drift_results),
        critical_count=sum(1 for d in drift_results if d.severity.value == "critical"),
        warning_count=sum(1 for d in drift_results if d.severity.value == "warning"),
        info_count=sum(1 for d in drift_results if d.severity.value == "info"),
        drifts=drift_results,
        coverage_percent=0,
        llm_cost_usd=0,
        scan_duration_seconds=0,
    )
    pr_body = generate_pr_body(report)

    return {"pr_title": pr_title, "pr_body": pr_body}


def should_continue_docs(state: DocumentationState) -> str:
    """Determine whether to continue processing drift results or finish."""
    idx = state["current_index"]
    drift_results = state["drift_results"]
    if idx + 1 >= len(drift_results):
        return "done"
    return "continue"


def create_documentation_graph() -> Any:
    """Create and compile the Documentation Agent graph."""
    graph = StateGraph(DocumentationState)

    graph.add_node("init", init_documentation_node)
    graph.add_node("generate_doc", generate_doc_node)
    graph.add_node("next_drift", next_drift_node)
    graph.add_node("generate_pr", generate_pr_content_node)

    graph.add_edge(START, "init")
    graph.add_edge("init", "generate_doc")
    graph.add_conditional_edges(
        "generate_doc",
        should_continue_docs,
        {
            "continue": "next_drift",
            "done": "generate_pr",
        },
    )
    graph.add_edge("next_drift", "generate_doc")
    graph.add_edge("generate_pr", END)

    return graph.compile()


def run_documentation(
    drift_results: list[DriftResult],
    llm_config: dict,
    spec_path: str = "",
    spec_content: str = "",
) -> tuple[list[DocPatch], str, str]:
    """Run the documentation agent and return patches, PR title, and PR body.

    Args:
        drift_results: List of drift findings from discovery agent
        llm_config: LLM configuration dict
        spec_path: Path to the original spec file
        spec_content: Original spec file content

    Returns:
        Tuple of (doc_patches, pr_title, pr_body)
    """
    if not drift_results:
        return [], "No drift detected", "No schema drift issues found."

    initial_state: DocumentationState = {
        "drift_results": drift_results,
        "current_index": 0,
        "generated_docs": [],
        "pr_body": "",
        "pr_title": "",
        "llm_config": llm_config,
        "spec_content": spec_content,
        "spec_path": spec_path,
        "errors": [],
    }

    graph = create_documentation_graph()
    final_state = graph.invoke(initial_state)

    return (
        final_state.get("generated_docs", []),
        final_state.get("pr_title", ""),
        final_state.get("pr_body", ""),
    )


def generate_fixed_spec(
    original_spec: dict,
    drift_results: list[DriftResult],
) -> str:
    """Generate a corrected OpenAPI spec based on drift findings.

    Applies fixes directly to the spec dict and returns YAML string.
    """
    spec = dict(original_spec)  # Shallow copy
    paths = spec.get("paths", {})

    for drift in drift_results:
        # Parse endpoint
        parts = drift.endpoint.split(" ", 1)
        if len(parts) != 2:
            continue
        method, path = parts[0].lower(), parts[1]

        if path not in paths:
            if drift.drift_type.value == "undocumented_endpoint":
                # Add the endpoint
                paths[path] = {
                    method: {
                        "summary": "Undocumented endpoint (discovered by DriftSpec)",
                        "responses": {
                            "200": {"description": "Success"},
                        },
                    }
                }
            continue

        path_item = paths[path]
        operation = path_item.get(method, {})

        if drift.drift_type.value == "undocumented_status":
            # Add the undocumented status code
            if drift.actual:
                responses = operation.get("responses", {})
                responses[drift.actual] = {
                    "description": "Undocumented response (discovered by DriftSpec)"
                }
                operation["responses"] = responses

        elif drift.drift_type.value == "undocumented_field":
            # Add field to schema
            if drift.field_path:
                _add_field_to_schema(operation, drift)

        elif drift.drift_type.value == "wrong_type":
            # Fix type in schema
            if drift.field_path:
                _fix_type_in_schema(operation, drift)

        path_item[method] = operation
        paths[path] = path_item

    spec["paths"] = paths
    return yaml.dump(spec, default_flow_style=False, sort_keys=False)


def _add_field_to_schema(operation: dict, drift: DriftResult) -> None:
    """Add an undocumented field to the operation schema."""
    # This is a simplified version - in practice, you'd navigate the schema tree
    responses = operation.get("responses", {})
    for status_code, response_obj in responses.items():
        content = response_obj.get("content", {})
        for media_type, media_obj in content.items():
            schema = media_obj.get("schema", {})
            properties = schema.get("properties", {})
            if drift.field_path:
                field_name = drift.field_path.split(".")[-1]
                if field_name not in properties:
                    properties[field_name] = {"type": "string", "description": "Discovered by DriftSpec"}
                    schema["properties"] = properties
                    media_obj["schema"] = schema


def _fix_type_in_schema(operation: dict, drift: DriftResult) -> None:
    """Fix a type mismatch in the operation schema."""
    responses = operation.get("responses", {})
    for status_code, response_obj in responses.items():
        content = response_obj.get("content", {})
        for media_type, media_obj in content.items():
            schema = media_obj.get("schema", {})
            properties = schema.get("properties", {})
            if drift.field_path:
                field_name = drift.field_path.split(".")[-1]
                if field_name in properties and drift.actual:
                    properties[field_name]["type"] = drift.actual
                    schema["properties"] = properties
                    media_obj["schema"] = schema

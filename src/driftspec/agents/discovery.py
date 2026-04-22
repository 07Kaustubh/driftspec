"""Discovery Agent - LangGraph state machine for API endpoint crawling and drift detection."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from driftspec.agents.prompts import (
    DISCOVERY_ENDPOINT_INFERENCE_PROMPT,
    DISCOVERY_PAYLOAD_PROMPT,
)
from driftspec.crawler.http import AsyncCrawler, CrawlerConfig, CrawlResult
from driftspec.diff.schema import compare_response_to_schema, compare_status_codes
from driftspec.models import DriftResult, DriftType, EndpointInfo, Severity

logger = logging.getLogger(__name__)


class DiscoveryState(TypedDict):
    """State for the Discovery Agent graph."""

    spec: dict
    endpoints: list[EndpointInfo]
    current_index: int
    results: list[DriftResult]
    errors: list[str]
    base_url: str
    crawler_config: dict
    llm_config: dict
    discover_undocumented: bool
    payloads: list[dict]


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


def parse_spec_node(state: DiscoveryState) -> dict:
    """Parse the spec and initialize endpoints list. Already done by caller."""
    # The spec and endpoints are already parsed before the graph runs
    return {"current_index": 0, "results": [], "errors": []}


def generate_payload_node(state: DiscoveryState) -> dict:
    """Generate test payloads for the current endpoint using LLM."""
    idx = state["current_index"]
    endpoints = state["endpoints"]

    if idx >= len(endpoints):
        return {"payloads": []}

    endpoint = endpoints[idx]
    llm_config = state["llm_config"]

    try:
        llm = _get_llm(llm_config)
        prompt = DISCOVERY_PAYLOAD_PROMPT.format(
            method=endpoint.method,
            path=endpoint.path,
            parameters=json.dumps(endpoint.parameters, default=str),
            request_body=json.dumps(endpoint.request_body, default=str),
            responses=json.dumps(endpoint.responses, default=str),
        )

        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)

        # Parse the JSON response
        # Try to extract JSON from the response
        try:
            payload_data = json.loads(content)
        except json.JSONDecodeError:
            # Try to find JSON in the response
            start = content.find("{")
            end = content.rfind("}") + 1
            if start >= 0 and end > start:
                payload_data = json.loads(content[start:end])
            else:
                payload_data = {"payloads": [{"description": "Default happy path", "params": {}, "body": None, "expected_status": 200}]}

        payloads = payload_data.get("payloads", [])
        return {"payloads": payloads}

    except Exception as e:
        logger.warning(f"LLM payload generation failed for {endpoint.method} {endpoint.path}: {e}")
        # Fallback: generate a simple happy-path payload
        default_payloads: list[dict[str, Any]] = [
            {
                "description": "Default happy path request",
                "params": {},
                "body": None,
                "expected_status": 200,
            }
        ]
        return {"payloads": default_payloads}


def execute_request_node(state: DiscoveryState) -> dict:
    """Execute HTTP requests for the current endpoint payloads."""
    idx = state["current_index"]
    endpoints = state["endpoints"]
    payloads = state.get("payloads", [])

    if idx >= len(endpoints) or not payloads:
        return {"payloads": []}

    endpoint = endpoints[idx]
    crawler_config_dict = state["crawler_config"]

    config = CrawlerConfig(
        base_url=crawler_config_dict["base_url"],
        timeout=crawler_config_dict.get("timeout", 10),
        concurrency=crawler_config_dict.get("concurrency", 5),
        auth_header=crawler_config_dict.get("auth_header", ""),
        auth_query=crawler_config_dict.get("auth_query", ""),
        verbose=crawler_config_dict.get("verbose", False),
    )

    # Substitute path parameters
    results_with_responses: list[dict] = []

    async def _crawl() -> list[CrawlResult]:
        async with AsyncCrawler(config) as crawler:
            crawl_results: list[CrawlResult] = []
            for payload in payloads:
                path = _substitute_path_params(endpoint.path, payload.get("params", {}))
                result = await crawler.crawl_endpoint(
                    method=endpoint.method,
                    path=path,
                    params=_extract_query_params(payload.get("params", {}), endpoint.parameters),
                    body=payload.get("body"),
                    expected_status=payload.get("expected_status", 200),
                )
                crawl_results.append(result)
            return crawl_results

    try:
        crawl_results = asyncio.run(_crawl())
        for i, crawl_result in enumerate(crawl_results):
            payload_with_response = {**payloads[i], "response": {
                "status_code": crawl_result.status_code,
                "body": crawl_result.body,
                "headers": crawl_result.headers,
                "error": crawl_result.error,
            }}
            results_with_responses.append(payload_with_response)
    except Exception as e:
        errors = state.get("errors", [])
        errors.append(f"Crawl error for {endpoint.method} {endpoint.path}: {e}")
        return {"payloads": payloads, "errors": errors}

    return {"payloads": results_with_responses}


def compare_response_node(state: DiscoveryState) -> dict:
    """Compare responses against the spec to detect drift."""
    idx = state["current_index"]
    endpoints = state["endpoints"]
    payloads = state.get("payloads", [])
    results = list(state.get("results", []))

    if idx >= len(endpoints):
        return {"results": results}

    endpoint = endpoints[idx]
    endpoint_label = f"{endpoint.method} {endpoint.path}"
    documented_statuses = list(endpoint.responses.keys())

    for payload in payloads:
        response_data = payload.get("response", {})
        if response_data.get("error"):
            continue

        status_code = response_data.get("status_code", 0)
        body = response_data.get("body")

        # Compare status codes
        status_drifts = compare_status_codes(
            actual_status=status_code,
            documented_statuses=documented_statuses,
            endpoint=endpoint_label,
        )
        results.extend(status_drifts)

        # Compare response body schema
        status_str = str(status_code)
        if status_str in endpoint.responses and body is not None:
            response_spec = endpoint.responses[status_str]
            if "schema" in response_spec:
                schema_drifts = compare_response_to_schema(
                    actual_response=body,
                    expected_schema=response_spec["schema"],
                    endpoint=endpoint_label,
                    status_code=status_str,
                )
                results.extend(schema_drifts)

    return {"results": results}


def next_endpoint_node(state: DiscoveryState) -> dict:
    """Move to the next endpoint."""
    return {"current_index": state["current_index"] + 1}


def should_continue(state: DiscoveryState) -> str:
    """Determine whether to continue to next endpoint or finish."""
    idx = state["current_index"]
    endpoints = state["endpoints"]
    if idx + 1 >= len(endpoints):
        return "done"
    return "continue"


def create_discovery_graph() -> Any:
    """Create and compile the Discovery Agent graph."""
    graph = StateGraph(DiscoveryState)

    graph.add_node("parse_spec", parse_spec_node)
    graph.add_node("generate_payload", generate_payload_node)
    graph.add_node("execute_request", execute_request_node)
    graph.add_node("compare_response", compare_response_node)
    graph.add_node("next_endpoint", next_endpoint_node)

    graph.add_edge(START, "parse_spec")
    graph.add_edge("parse_spec", "generate_payload")
    graph.add_edge("generate_payload", "execute_request")
    graph.add_edge("execute_request", "compare_response")
    graph.add_conditional_edges(
        "compare_response",
        should_continue,
        {
            "continue": "next_endpoint",
            "done": END,
        },
    )
    graph.add_edge("next_endpoint", "generate_payload")

    return graph.compile()


async def run_discovery(
    spec: dict,
    endpoints: list[EndpointInfo],
    base_url: str,
    llm_config: dict,
    crawler_config: dict | None = None,
    discover_undocumented: bool = False,
) -> list[DriftResult]:
    """Run the discovery agent and return drift results.

    This is the main entry point for the discovery agent.
    """
    if crawler_config is None:
        crawler_config = {"base_url": base_url}
    elif "base_url" not in crawler_config:
        crawler_config["base_url"] = base_url

    initial_state: DiscoveryState = {
        "spec": spec,
        "endpoints": endpoints,
        "current_index": 0,
        "results": [],
        "errors": [],
        "base_url": base_url,
        "crawler_config": crawler_config,
        "llm_config": llm_config,
        "discover_undocumented": discover_undocumented,
        "payloads": [],
    }

    graph = create_discovery_graph()

    # Run the graph
    final_state = graph.invoke(initial_state)

    results = final_state.get("results", [])

    # Discover undocumented endpoints if requested
    if discover_undocumented:
        inferred = await _discover_undocumented_endpoints(
            endpoints, llm_config, crawler_config
        )
        results.extend(inferred)

    return results


async def _discover_undocumented_endpoints(
    existing_endpoints: list[EndpointInfo],
    llm_config: dict,
    crawler_config: dict,
) -> list[DriftResult]:
    """Use LLM to infer and probe undocumented endpoints."""
    results: list[DriftResult] = []

    try:
        llm = _get_llm(llm_config)
        endpoints_str = "\n".join(
            f"  {ep.method} {ep.path}" for ep in existing_endpoints
        )
        prompt = DISCOVERY_ENDPOINT_INFERENCE_PROMPT.format(endpoints=endpoints_str)

        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)

        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            start = content.find("{")
            end = content.rfind("}") + 1
            if start >= 0 and end > start:
                data = json.loads(content[start:end])
            else:
                return results

        inferred = data.get("inferred_endpoints", [])

        # Probe each inferred endpoint
        config = CrawlerConfig(
            base_url=crawler_config["base_url"],
            timeout=crawler_config.get("timeout", 10),
            concurrency=crawler_config.get("concurrency", 5),
            auth_header=crawler_config.get("auth_header", ""),
            auth_query=crawler_config.get("auth_query", ""),
        )

        async with AsyncCrawler(config) as crawler:
            for ep in inferred:
                method = ep.get("method", "GET")
                path = ep.get("path", "")
                if not path:
                    continue

                crawl_result = await crawler.crawl_endpoint(
                    method=method, path=path
                )

                if crawl_result.is_success and crawl_result.status_code < 404:
                    results.append(
                        DriftResult(
                            endpoint=f"{method} {path}",
                            drift_type=DriftType.UNDOCUMENTED_ENDPOINT,
                            severity=Severity.WARNING,
                            expected="Endpoint not in spec",
                            actual=f"Returns {crawl_result.status_code}",
                            description=(
                                f"Undocumented endpoint {method} {path} exists and returns "
                                f"status {crawl_result.status_code}. Reason: {ep.get('reason', 'inferred')}"
                            ),
                        )
                    )

    except Exception as e:
        logger.warning(f"Undocumented endpoint discovery failed: {e}")

    return results


def _substitute_path_params(path: str, params: dict) -> str:
    """Substitute path parameters with actual values."""
    result = path
    for key, value in params.items():
        result = result.replace(f"{{{key}}}", str(value))
    # Replace any remaining path params with defaults
    import re
    result = re.sub(r"\{(\w+)\}", "1", result)
    return result


def _extract_query_params(params: dict, endpoint_params: list[dict]) -> dict:
    """Extract query parameters from params dict."""
    query_param_names = {
        p.get("name") for p in endpoint_params if p.get("in") == "query"
    }
    return {k: v for k, v in params.items() if k in query_param_names}

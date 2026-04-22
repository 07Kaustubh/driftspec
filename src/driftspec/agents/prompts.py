"""LLM prompt templates for DriftSpec agents."""

# Discovery Agent - Payload Generation
DISCOVERY_PAYLOAD_PROMPT = """You are an API testing expert. Given an endpoint specification, generate smart test payloads that will reveal schema drift between documentation and reality.

Endpoint: {method} {path}
Parameters: {parameters}
Request Body Schema: {request_body}
Documented Responses: {responses}

Generate 2-3 payloads:
1. A valid "happy path" request that should return the primary success response
2. A boundary case that tests edge conditions (empty strings, max values, special chars)
3. An invalid request that should trigger a documented error response

For each payload, output JSON:
{{"payloads": [{{"description": "...", "params": {{...}}, "body": {{...}}, "expected_status": 200}}]}}

IMPORTANT:
- Use realistic values for path parameters (e.g., integer IDs like 1, 2, 3)
- For query parameters, use values that match the documented types
- For request bodies, follow the schema exactly
- Only output valid JSON, nothing else."""

# Discovery Agent - Undocumented Endpoint Inference
DISCOVERY_ENDPOINT_INFERENCE_PROMPT = """You are an API architecture expert. Given the existing endpoints of an API, infer likely additional endpoints that may exist but are undocumented.

Existing endpoints:
{endpoints}

Based on common REST API patterns, suggest likely additional endpoints. Consider:
- Standard health/status endpoints (/health, /version, /docs)
- Plural/singular variations
- Nested resources (e.g., if /users exists, /users/{{id}}/posts might too)
- Common CRUD operations that seem missing

Output JSON:
{{"inferred_endpoints": [{{"method": "GET", "path": "/health", "reason": "Standard health check endpoint"}}]}}

Only suggest endpoints that are highly likely to exist. Output valid JSON only."""

# Documentation Agent - Doc Generation
DOCUMENTATION_DOC_GENERATION_PROMPT = """You are a technical writer specializing in API documentation. Given a schema drift finding, generate:
1. A clear, concise description of what changed
2. The corrected OpenAPI YAML snippet that accurately documents the actual behavior
3. A markdown paragraph suitable for a changelog

Drift finding:
- Endpoint: {endpoint}
- Type: {drift_type}
- Expected (per spec): {expected}
- Actual (from API): {actual}
- Field path: {field_path}

Output JSON:
{{"description": "...", "openapi_yaml": "...", "changelog_entry": "..."}}

IMPORTANT:
- The openapi_yaml should be a valid YAML snippet that can replace the relevant section
- The description should be 1-2 sentences max
- The changelog entry should be suitable for a CHANGELOG.md file
- Only output valid JSON, nothing else."""

# Documentation Agent - PR Title Generation
DOCUMENTATION_PR_TITLE_PROMPT = """Given the following drift findings, generate a concise PR title.

Number of findings: {count}
Types: {types}
Severities: {severities}

Output a single line PR title in the format:
fix(api): Resolve N schema drift issues detected by DriftSpec

Only output the title, nothing else."""

# DriftSpec

[![PyPI version](https://img.shields.io/pypi/v/driftspec.svg)](https://pypi.org/project/driftspec/)
[![CI](https://github.com/07Kaustubh/driftspec/actions/workflows/ci.yml/badge.svg)](https://github.com/07Kaustubh/driftspec/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)

**LLM-native CLI tool that detects API contract drift between OpenAPI specs and actual API behavior.**

> The open-source successor to [Optic](https://github.com/opticdev/optic) (acquired by Atlassian, archived Jan 2026). A pip-installable CLI alternative to commercial tools like Capo.dev and Beeceptor.

---

## Quick Start

```bash
pip install driftspec

# Scan an API against its spec
driftspec scan openapi.yaml --base-url https://api.example.com

# Generate a detailed report
driftspec report openapi.yaml --base-url https://api.example.com --format markdown

# Auto-fix the spec
driftspec fix openapi.yaml --base-url https://api.example.com --output fixed.yaml

# Create a GitHub PR with fixes
driftspec pr openapi.yaml --base-url https://api.example.com --repo owner/repo
```

## Screenshot

```
┌──────────────────────────────────────────────────────┐
│              DriftSpec Scan Results                    │
│              Scanned: petstore.yaml                   │
├──────────────────────────────────────────────────────┤
│ Base URL          https://petstore.swagger.io/v3      │
│ Endpoints Scanned 6/6                                 │
│ Coverage          100.0%                              │
│ Findings          2 critical, 3 warning, 1 info       │
├──────────────────────────────────────────────────────┤
│ Severity │ Endpoint        │ Type            │ Field  │
├──────────┼─────────────────┼─────────────────┼────────┤
│ 🔴 CRIT  │ GET /pets/{id}  │ wrong_type      │ price  │
│ 🔴 CRIT  │ GET /pets/{id}  │ missing_field   │ name   │
│ 🟡 WARN  │ GET /pets/{id}  │ undocumented    │ created│
│ 🟡 WARN  │ GET /pets/{id}  │ unDoc_status    │ 404    │
│ 🟡 WARN  │ GET /pets/*/vax │ undoc_endpoint  │ -      │
│ 🔵 INFO  │ GET /pets       │ stale_example   │ -      │
└──────────┴─────────────────┴─────────────────┴────────┘
```

## Features

- **OpenAPI 3.0/3.1 Support** — Parse JSON and YAML specs with full `$ref` resolution
- **Smart Payload Generation** — LLM generates realistic test payloads for each endpoint
- **Schema Drift Detection** — Find undocumented fields, wrong types, missing status codes
- **Undocumented Endpoint Discovery** — Infer and probe likely hidden endpoints
- **Multiple Output Formats** — Rich terminal tables, JSON (for CI), Markdown (for PRs)
- **Auto-Fix Specs** — Generate corrected OpenAPI YAML that matches actual behavior
- **GitHub PR Integration** — Auto-create PRs with detailed drift findings
- **LLM Flexibility** — GPT-4o-mini (default) or free local models via Ollama
- **Async Crawling** — Fast concurrent endpoint testing with configurable limits

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         DriftSpec CLI                             │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌──────────────────────┐       ┌──────────────────────────┐    │
│  │   Discovery Agent     │       │   Documentation Agent     │    │
│  │   (LangGraph)         │       │   (LangGraph)             │    │
│  │                        │       │                            │    │
│  │  • Parse OpenAPI spec  │──────▶│  • Generate missing docs   │    │
│  │  • Crawl API endpoints │       │  • Update OpenAPI sections │    │
│  │  • Compare response    │       │  • Create PR description   │    │
│  │    vs documented       │       │  • Format Markdown report  │    │
│  │  • Identify drift      │       │                            │    │
│  │    (schema, status,    │       └──────────────────────────┘    │
│  │     types, fields)     │                    │                   │
│  └──────────────────────┘                    ▼                   │
│                                    ┌──────────────────┐           │
│                                    │  Output Layer     │           │
│                                    │  • JSON report    │           │
│                                    │  • Markdown report│           │
│                                    │  • Updated spec   │           │
│                                    │  • GitHub PR      │           │
│                                    └──────────────────┘           │
└─────────────────────────────────────────────────────────────────┘
```

## CLI Commands

### `driftspec scan`

Scan an API for contract drift against its OpenAPI spec.

```bash
driftspec scan <spec-path-or-url> --base-url <api-url> [options]
```

### `driftspec report`

Generate a drift report in JSON or Markdown format.

```bash
driftspec report <spec-path-or-url> --base-url <api-url> --format json|markdown
```

### `driftspec fix`

Fix drift issues and output a corrected OpenAPI spec.

```bash
driftspec fix <spec-path-or-url> --base-url <api-url> --output <fixed-spec-path>
```

### `driftspec pr`

Scan for drift and create a GitHub PR with fixes.

```bash
driftspec pr <spec-path-or-url> --base-url <api-url> --repo <owner/repo> --branch <branch>
```

### Options

| Option | Description | Default |
|--------|-------------|---------|
| `--base-url` | Live API base URL (required) | - |
| `--auth-header` | Auth header (e.g., "Bearer token") | - |
| `--auth-query` | Auth query param (e.g., "api_key=xyz") | - |
| `--timeout` | Request timeout (seconds) | 10 |
| `--concurrency` | Max concurrent requests | 5 |
| `--severity` | Minimum severity (critical/warning/info) | info |
| `--format` | Output format (json/markdown/rich) | rich |
| `--model` | LLM model | gpt-4o-mini |
| `--provider` | LLM provider (openai/ollama) | openai |
| `--discover` | Enable undocumented endpoint discovery | false |
| `--dry-run` | Preview without creating PR | false |
| `--verbose` | Show detailed request/response logs | false |

## Configuration

### Environment Variables

```bash
OPENAI_API_KEY=sk-...          # Required for openai provider
GITHUB_TOKEN=ghp_...           # Required for PR creation
DRIFTSPEC_PROVIDER=openai      # LLM provider
DRIFTSPEC_MODEL=gpt-4o-mini    # LLM model
```

### Config File (`.driftspec.yaml`)

```yaml
provider: openai
model: gpt-4o-mini
timeout: 10
concurrency: 5
severity: info
discover: false
```

### Using Local Models (Free)

```bash
# Install Ollama and pull a model
ollama pull llama3.2

# Run DriftSpec with Ollama
driftspec scan spec.yaml --base-url https://api.example.com --provider ollama --model llama3.2
```

## CI Integration

```yaml
name: API Drift Check
on: [push, pull_request]

jobs:
  drift-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - run: pip install driftspec
      - run: driftspec scan openapi.yaml --base-url ${{ secrets.API_BASE_URL }} --format json --severity warning
        env:
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
```

## Cost Estimate

| Provider | Model | Typical Scan (10 endpoints) | Cost |
|----------|-------|---------------------------|------|
| OpenAI | gpt-4o-mini | ~2K tokens | $0.01-$0.05 |
| Ollama | llama3.2 | Local | $0.00 |

## Competitive Positioning

DriftSpec is the **spiritual successor to Optic** and an **open-source alternative** to:

- **Optic** — Acquired by Atlassian, archived Jan 2026. No longer maintained.
- **Capo.dev** — Commercial, closed-source API testing platform.
- **Beeceptor** — Commercial mock/intercept tool, limited drift detection.
- **Schemathesis** — Tests spec compliance (different direction: spec → tests, not spec ↔ reality).
- **mitmproxy2swagger** — Generation only, no drift detection.

## Development

```bash
git clone https://github.com/07Kaustubh/driftspec.git
cd driftspec
pip install -e ".[dev]"
pytest
ruff check src/
```

## License

MIT © Kaustubh Bhargava

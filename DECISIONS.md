# Technical Decisions

This document explains the architectural and technology choices made in DriftSpec.

---

## 1. Why LangGraph over CrewAI/AutoGen

**Decision:** Use LangGraph for agent orchestration.

**Rationale:**
- LangGraph is the industry standard for stateful agent workflows (31K+ GitHub stars)
- Used in production by Uber, Replit, Elastic, and other major companies
- Provides explicit state machines with clear control flow (not magic "autonomy")
- First-class support for loops, conditional edges, and human-in-the-loop
- CrewAI and AutoGen are more suited for multi-agent chat scenarios, not structured workflows
- LangGraph's StateGraph pattern maps perfectly to our "iterate over endpoints" flow

**Trade-offs:**
- Slightly more boilerplate than CrewAI's decorator approach
- Requires explicit state management (which we consider a feature, not a bug)

---

## 2. Why 2 Agents Not 1

**Decision:** Separate Discovery Agent and Documentation Agent.

**Rationale:**
- **Separation of concerns**: Discovery is stateful + iterative (loop over endpoints). Documentation is batch + generative (process all findings at once).
- **Different failure modes**: Discovery fails on network errors, timeouts, auth issues. Documentation fails on LLM hallucination, YAML generation errors.
- **Independent testability**: Each agent can be tested in isolation with different mocking strategies.
- **Composability**: Users can run just discovery (for CI checks) without paying LLM costs for doc generation.

**Trade-offs:**
- Slightly more code than a monolithic agent
- State must be passed between agents (simple — just a list of DriftResult)

---

## 3. Why Not Full-Stack UI

**Decision:** CLI-first architecture with no web UI.

**Rationale:**
- CLI tools integrate naturally into CI/CD pipelines (GitHub Actions, GitLab CI, etc.)
- Dashboards are for demos; CLIs are for production use
- Rich terminal output provides excellent DX without a browser
- Lower maintenance burden (no frontend framework, no deployment infrastructure)
- Can always add a UI later that wraps the CLI/library

**Trade-offs:**
- Less "impressive" in demos
- No real-time collaboration features
- Must rely on terminal width for formatting

---

## 4. Why httpx over requests

**Decision:** Use httpx as the HTTP client.

**Rationale:**
- Native async support (crucial for concurrent endpoint scanning)
- Modern API design with type hints
- Compatible with respx for test mocking (requests uses responses library)
- Automatic redirect following, timeout handling, connection pooling
- requests is synchronous-only; wrapping it in asyncio adds complexity

**Trade-offs:**
- Less widespread than requests (though adoption is high)
- Slightly different API patterns (minor learning curve)

---

## 5. Why Typer + Rich over argparse

**Decision:** Use Typer for CLI framework and Rich for terminal output.

**Rationale:**
- Typer provides type-safe argument parsing with zero boilerplate
- Automatic --help generation with beautiful formatting
- Rich provides colored output, tables, panels, progress bars
- Combined, they create a professional CLI experience that stands out
- argparse requires verbose setup code and produces plain output

**Trade-offs:**
- Additional dependencies (vs stdlib argparse)
- Typer requires Python 3.9+ (not an issue since we target 3.11+)

---

## 6. Competitive Landscape

| Tool | Status | Direction | DriftSpec Advantage |
|------|--------|-----------|-------------------|
| **Optic** | Dead (archived Jan 2026) | Was detecting API changes | We're actively maintained |
| **Schemathesis** | Active | Tests spec compliance (spec → tests) | We detect reality drift (spec ↔ reality) |
| **mitmproxy2swagger** | Active | Generates specs from traffic | We detect drift, not just generate |
| **Capo.dev** | Active | Commercial platform | We're open-source, pip-installable |
| **Beeceptor** | Active | Commercial mock/intercept | We're open-source, focused on drift |

**Our unique position:** The only open-source tool that uses LLMs to intelligently detect schema drift AND auto-generate fixes with PR integration.

---

## 7. Why Pydantic Settings over python-decouple/environs

**Decision:** Use pydantic-settings for configuration management.

**Rationale:**
- Type-safe configuration with automatic validation
- Built-in .env file support
- Composable with YAML config files
- Same ecosystem as our data models (Pydantic)
- Automatic environment variable prefix support

---

## 8. Why pyproject.toml + hatch over setup.py/setuptools

**Decision:** Modern Python packaging with hatch.

**Rationale:**
- pyproject.toml is the standard (PEP 517/518/621)
- Hatch is fast, well-maintained, and supports editable installs
- No setup.py/setup.cfg complexity
- Better dependency specification with optional groups
- Works seamlessly with pip install -e .

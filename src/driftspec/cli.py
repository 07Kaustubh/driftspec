"""DriftSpec CLI - Typer application with scan, report, fix, and pr commands."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from driftspec.models import ScanReport

import typer
from rich.console import Console

from driftspec import __version__

app = typer.Typer(
    name="driftspec",
    help="DriftSpec - Detect API contract drift between OpenAPI specs and actual API behavior.",
    add_completion=False,
)
console = Console()


def version_callback(value: bool) -> None:
    if value:
        console.print(f"DriftSpec v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Optional[bool] = typer.Option(
        None, "--version", "-v", callback=version_callback, is_eager=True,
        help="Show version and exit.",
    ),
) -> None:
    """DriftSpec - LLM-native API contract drift detection."""
    pass


@app.command()
def scan(
    spec_path: str = typer.Argument(..., help="Path or URL to OpenAPI spec"),
    base_url: str = typer.Option(..., "--base-url", "-b", help="Live API base URL to test against"),
    auth_header: str = typer.Option("", "--auth-header", help="Auth header value (e.g., 'Bearer token123')"),
    auth_query: str = typer.Option("", "--auth-query", help="Auth query param (e.g., 'api_key=xyz')"),
    timeout: int = typer.Option(10, "--timeout", "-t", help="Request timeout in seconds"),
    concurrency: int = typer.Option(5, "--concurrency", "-c", help="Max concurrent requests"),
    severity: str = typer.Option("info", "--severity", "-s", help="Minimum severity to report (critical/warning/info)"),
    format: str = typer.Option("rich", "--format", "-f", help="Output format (json/markdown/rich)"),
    model: str = typer.Option("gpt-4o-mini", "--model", "-m", help="LLM model to use"),
    provider: str = typer.Option("openai", "--provider", "-p", help="LLM provider (openai/ollama)"),
    discover: bool = typer.Option(False, "--discover", help="Enable undocumented endpoint discovery"),
    verbose: bool = typer.Option(False, "--verbose", help="Show detailed request/response logs"),
) -> None:
    """Scan an API for contract drift against its OpenAPI spec."""
    from driftspec.config import get_settings

    settings = get_settings()

    # Override settings with CLI options
    _provider = provider or settings.provider
    _model = model or settings.model
    _auth_header = auth_header or settings.auth_header
    _auth_query = auth_query or settings.auth_query

    console.print(f"[bold blue]DriftSpec[/bold blue] v{__version__}")
    console.print(f"Scanning: {spec_path}")
    console.print(f"Base URL: {base_url}")
    console.print(f"Provider: {_provider} / Model: {_model}")
    console.print()

    start_time = time.time()

    try:
        # Parse the spec
        from driftspec.parser.openapi import load_and_parse_spec

        spec, endpoints = load_and_parse_spec(spec_path)
        console.print(f"Found [bold]{len(endpoints)}[/bold] endpoints in spec")

        # Run discovery agent
        from driftspec.agents.discovery import run_discovery

        llm_config = {
            "provider": _provider,
            "model": _model,
            "openai_api_key": settings.openai_api_key,
            "ollama_base_url": settings.ollama_base_url,
        }

        crawler_config = {
            "base_url": base_url,
            "timeout": timeout,
            "concurrency": concurrency,
            "auth_header": _auth_header,
            "auth_query": _auth_query,
            "verbose": verbose,
        }

        results = asyncio.run(
            run_discovery(
                spec=spec,
                endpoints=endpoints,
                base_url=base_url,
                llm_config=llm_config,
                crawler_config=crawler_config,
                discover_undocumented=discover,
            )
        )

        # Filter by severity
        severity_order = {"critical": 0, "warning": 1, "info": 2}
        min_severity = severity_order.get(severity, 2)
        filtered_results = [
            r for r in results
            if severity_order.get(r.severity.value, 2) <= min_severity
        ]

        scan_duration = time.time() - start_time

        # Build report
        from driftspec.models import ScanReport

        report = ScanReport(
            spec_path=spec_path,
            base_url=base_url,
            scanned_at=datetime.now(),
            total_endpoints=len(endpoints),
            endpoints_scanned=len(endpoints),
            total_drifts=len(filtered_results),
            critical_count=sum(1 for r in filtered_results if r.severity.value == "critical"),
            warning_count=sum(1 for r in filtered_results if r.severity.value == "warning"),
            info_count=sum(1 for r in filtered_results if r.severity.value == "info"),
            drifts=filtered_results,
            coverage_percent=(len(endpoints) / max(len(endpoints), 1)) * 100,
            llm_cost_usd=0.0,  # Estimated from token usage when available
            scan_duration_seconds=scan_duration,
        )

        # Output
        _output_report(report, format)

    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        if verbose:
            import traceback
            console.print(traceback.format_exc())
        raise typer.Exit(1)


@app.command()
def report(
    spec_path: str = typer.Argument(..., help="Path or URL to OpenAPI spec"),
    base_url: str = typer.Option(..., "--base-url", "-b", help="Live API base URL to test against"),
    format: str = typer.Option("markdown", "--format", "-f", help="Output format (json/markdown)"),
    auth_header: str = typer.Option("", "--auth-header", help="Auth header value"),
    auth_query: str = typer.Option("", "--auth-query", help="Auth query param"),
    timeout: int = typer.Option(10, "--timeout", "-t", help="Request timeout in seconds"),
    concurrency: int = typer.Option(5, "--concurrency", "-c", help="Max concurrent requests"),
    model: str = typer.Option("gpt-4o-mini", "--model", "-m", help="LLM model to use"),
    provider: str = typer.Option("openai", "--provider", "-p", help="LLM provider (openai/ollama)"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output file path"),
    verbose: bool = typer.Option(False, "--verbose", help="Show detailed logs"),
) -> None:
    """Generate a drift report in JSON or Markdown format."""
    from driftspec.config import get_settings

    settings = get_settings()
    _provider = provider or settings.provider
    _model = model or settings.model

    start_time = time.time()

    try:
        from driftspec.agents.discovery import run_discovery
        from driftspec.parser.openapi import load_and_parse_spec

        spec, endpoints = load_and_parse_spec(spec_path)

        llm_config = {
            "provider": _provider,
            "model": _model,
            "openai_api_key": settings.openai_api_key,
            "ollama_base_url": settings.ollama_base_url,
        }

        crawler_config = {
            "base_url": base_url,
            "timeout": timeout,
            "concurrency": concurrency,
            "auth_header": auth_header or settings.auth_header,
            "auth_query": auth_query or settings.auth_query,
            "verbose": verbose,
        }

        results = asyncio.run(
            run_discovery(
                spec=spec,
                endpoints=endpoints,
                base_url=base_url,
                llm_config=llm_config,
                crawler_config=crawler_config,
            )
        )

        scan_duration = time.time() - start_time

        from driftspec.models import ScanReport

        report_obj = ScanReport(
            spec_path=spec_path,
            base_url=base_url,
            scanned_at=datetime.now(),
            total_endpoints=len(endpoints),
            endpoints_scanned=len(endpoints),
            total_drifts=len(results),
            critical_count=sum(1 for r in results if r.severity.value == "critical"),
            warning_count=sum(1 for r in results if r.severity.value == "warning"),
            info_count=sum(1 for r in results if r.severity.value == "info"),
            drifts=results,
            coverage_percent=100.0,
            llm_cost_usd=0.0,
            scan_duration_seconds=scan_duration,
        )

        if format == "json":
            from driftspec.output.json_report import generate_json_report
            output_text = generate_json_report(report_obj)
        else:
            from driftspec.output.markdown import generate_markdown_report
            output_text = generate_markdown_report(report_obj)

        if output:
            Path(output).write_text(output_text)
            console.print(f"Report saved to: {output}")
        else:
            console.print(output_text)

    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        if verbose:
            import traceback
            console.print(traceback.format_exc())
        raise typer.Exit(1)


@app.command()
def fix(
    spec_path: str = typer.Argument(..., help="Path or URL to OpenAPI spec"),
    base_url: str = typer.Option(..., "--base-url", "-b", help="Live API base URL to test against"),
    output: str = typer.Option(..., "--output", "-o", help="Output path for the fixed spec"),
    auth_header: str = typer.Option("", "--auth-header", help="Auth header value"),
    auth_query: str = typer.Option("", "--auth-query", help="Auth query param"),
    timeout: int = typer.Option(10, "--timeout", "-t", help="Request timeout in seconds"),
    concurrency: int = typer.Option(5, "--concurrency", "-c", help="Max concurrent requests"),
    model: str = typer.Option("gpt-4o-mini", "--model", "-m", help="LLM model to use"),
    provider: str = typer.Option("openai", "--provider", "-p", help="LLM provider (openai/ollama)"),
    verbose: bool = typer.Option(False, "--verbose", help="Show detailed logs"),
) -> None:
    """Fix drift issues and output a corrected OpenAPI spec."""
    from driftspec.config import get_settings

    settings = get_settings()
    _provider = provider or settings.provider
    _model = model or settings.model

    try:
        from driftspec.agents.discovery import run_discovery
        from driftspec.agents.documentation import generate_fixed_spec
        from driftspec.parser.openapi import load_and_parse_spec

        spec, endpoints = load_and_parse_spec(spec_path)
        console.print(f"Parsed {len(endpoints)} endpoints from spec")

        llm_config = {
            "provider": _provider,
            "model": _model,
            "openai_api_key": settings.openai_api_key,
            "ollama_base_url": settings.ollama_base_url,
        }

        crawler_config = {
            "base_url": base_url,
            "timeout": timeout,
            "concurrency": concurrency,
            "auth_header": auth_header or settings.auth_header,
            "auth_query": auth_query or settings.auth_query,
            "verbose": verbose,
        }

        console.print("Running discovery agent...")
        results = asyncio.run(
            run_discovery(
                spec=spec,
                endpoints=endpoints,
                base_url=base_url,
                llm_config=llm_config,
                crawler_config=crawler_config,
            )
        )

        if not results:
            console.print("[green]No drift detected! Spec is accurate.[/green]")
            raise typer.Exit(0)

        console.print(f"Found {len(results)} drift issues. Generating fixed spec...")

        # Generate fixed spec
        fixed_yaml = generate_fixed_spec(spec, results)
        Path(output).write_text(fixed_yaml)
        console.print(f"[green]Fixed spec written to:[/green] {output}")

    except typer.Exit:
        raise
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        if verbose:
            import traceback
            console.print(traceback.format_exc())
        raise typer.Exit(1)


@app.command()
def pr(
    spec_path: str = typer.Argument(..., help="Path or URL to OpenAPI spec"),
    base_url: str = typer.Option(..., "--base-url", "-b", help="Live API base URL to test against"),
    repo: str = typer.Option(..., "--repo", "-r", help="GitHub repo (owner/repo)"),
    branch: str = typer.Option("main", "--branch", help="Base branch for PR"),
    auth_header: str = typer.Option("", "--auth-header", help="Auth header value"),
    auth_query: str = typer.Option("", "--auth-query", help="Auth query param"),
    timeout: int = typer.Option(10, "--timeout", "-t", help="Request timeout in seconds"),
    concurrency: int = typer.Option(5, "--concurrency", "-c", help="Max concurrent requests"),
    model: str = typer.Option("gpt-4o-mini", "--model", "-m", help="LLM model to use"),
    provider: str = typer.Option("openai", "--provider", "-p", help="LLM provider (openai/ollama)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would be done without creating PR"),
    verbose: bool = typer.Option(False, "--verbose", help="Show detailed logs"),
) -> None:
    """Scan for drift and create a GitHub PR with fixes."""
    from driftspec.config import get_settings

    settings = get_settings()
    _provider = provider or settings.provider
    _model = model or settings.model
    _github_token = settings.github_token

    if not dry_run and not _github_token:
        console.print("[red]Error:[/red] GITHUB_TOKEN environment variable is required for PR creation.")
        console.print("Set it in .env or as an environment variable. Use --dry-run to preview.")
        raise typer.Exit(1)

    try:
        from driftspec.agents.discovery import run_discovery
        from driftspec.agents.documentation import (
            generate_fixed_spec,
            run_documentation,
        )
        from driftspec.parser.openapi import load_and_parse_spec

        spec, endpoints = load_and_parse_spec(spec_path)
        console.print(f"Parsed {len(endpoints)} endpoints from spec")

        llm_config = {
            "provider": _provider,
            "model": _model,
            "openai_api_key": settings.openai_api_key,
            "ollama_base_url": settings.ollama_base_url,
        }

        crawler_config = {
            "base_url": base_url,
            "timeout": timeout,
            "concurrency": concurrency,
            "auth_header": auth_header or settings.auth_header,
            "auth_query": auth_query or settings.auth_query,
            "verbose": verbose,
        }

        console.print("Running discovery agent...")
        results = asyncio.run(
            run_discovery(
                spec=spec,
                endpoints=endpoints,
                base_url=base_url,
                llm_config=llm_config,
                crawler_config=crawler_config,
            )
        )

        if not results:
            console.print("[green]No drift detected! No PR needed.[/green]")
            raise typer.Exit(0)

        console.print(f"Found {len(results)} drift issues. Running documentation agent...")

        # Run documentation agent
        patches, pr_title, pr_body = run_documentation(
            drift_results=results,
            llm_config=llm_config,
            spec_path=spec_path,
        )

        # Generate fixed spec
        fixed_yaml = generate_fixed_spec(spec, results)

        if dry_run:
            console.print("\n[bold]--- DRY RUN ---[/bold]")
            console.print(f"\n[bold]PR Title:[/bold] {pr_title}")
            console.print(f"\n[bold]PR Body:[/bold]\n{pr_body}")
            console.print("\n[bold]Fixed spec preview (first 50 lines):[/bold]")
            for line in fixed_yaml.split("\n")[:50]:
                console.print(f"  {line}")
            return

        # Create the PR
        from driftspec.github.pr import create_drift_pr

        pr_url = create_drift_pr(
            github_token=_github_token,
            repo_name=repo,
            spec_content=fixed_yaml,
            spec_file_path=spec_path if not spec_path.startswith(("http://", "https://")) else "openapi.yaml",
            pr_title=pr_title,
            pr_body=pr_body,
            base_branch=branch,
        )

        console.print(f"\n[green]✅ PR created:[/green] {pr_url}")

    except typer.Exit:
        raise
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        if verbose:
            import traceback
            console.print(traceback.format_exc())
        raise typer.Exit(1)


def _output_report(report: ScanReport, format: str) -> None:
    """Output a report in the specified format."""
    if format == "json":
        from driftspec.output.json_report import generate_json_report
        console.print(generate_json_report(report))
    elif format == "markdown":
        from driftspec.output.markdown import generate_markdown_report
        console.print(generate_markdown_report(report))
    else:
        from driftspec.output.rich_console import render_scan_report
        render_scan_report(report, console)

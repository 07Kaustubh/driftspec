"""Rich terminal output formatting for scan results."""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from driftspec.models import DriftResult, ScanReport, Severity


def get_severity_style(severity: Severity) -> str:
    """Get Rich style for a severity level."""
    return {
        Severity.CRITICAL: "bold red",
        Severity.WARNING: "bold yellow",
        Severity.INFO: "bold blue",
    }[severity]


def get_severity_badge(severity: Severity) -> str:
    """Get a colored badge for severity."""
    return {
        Severity.CRITICAL: "🔴 CRITICAL",
        Severity.WARNING: "🟡 WARNING",
        Severity.INFO: "🔵 INFO",
    }[severity]


def render_scan_report(report: ScanReport, console: Console | None = None) -> None:
    """Render a complete scan report to the terminal using Rich."""
    if console is None:
        console = Console()

    # Header
    console.print()
    console.print(
        Panel.fit(
            "[bold]DriftSpec Scan Results[/bold]",
            subtitle=f"Scanned: {report.spec_path}",
            border_style="blue",
        )
    )

    # Summary stats
    stats_table = Table(show_header=False, box=None, padding=(0, 2))
    stats_table.add_column("Label", style="dim")
    stats_table.add_column("Value", style="bold")

    stats_table.add_row("Base URL", report.base_url)
    stats_table.add_row("Endpoints Scanned", f"{report.endpoints_scanned}/{report.total_endpoints}")
    stats_table.add_row("Coverage", f"{report.coverage_percent:.1f}%")
    stats_table.add_row("Scan Duration", f"{report.scan_duration_seconds:.1f}s")
    stats_table.add_row("LLM Cost", f"${report.llm_cost_usd:.4f}")
    stats_table.add_row(
        "Findings",
        Text.assemble(
            (f"{report.critical_count} critical", "red"),
            ", ",
            (f"{report.warning_count} warning", "yellow"),
            ", ",
            (f"{report.info_count} info", "blue"),
        ),
    )

    console.print(stats_table)
    console.print()

    # Drift findings table
    if report.drifts:
        drift_table = Table(
            title="Drift Findings",
            show_lines=True,
            border_style="dim",
        )
        drift_table.add_column("Severity", width=12)
        drift_table.add_column("Endpoint", style="cyan", min_width=20)
        drift_table.add_column("Type", style="magenta")
        drift_table.add_column("Description", ratio=2)
        drift_table.add_column("Field Path", style="dim")

        for drift in report.drifts:
            drift_table.add_row(
                Text(get_severity_badge(drift.severity)),
                drift.endpoint,
                drift.drift_type.value,
                drift.description,
                drift.field_path or "-",
            )

        console.print(drift_table)
    else:
        console.print(
            Panel(
                "[green]✅ No drift detected! API matches spec perfectly.[/green]",
                border_style="green",
            )
        )

    console.print()


def render_drift_detail(drift: DriftResult, console: Console | None = None) -> None:
    """Render detailed view of a single drift finding."""
    if console is None:
        console = Console()

    style = get_severity_style(drift.severity)
    console.print(f"\n[{style}]{get_severity_badge(drift.severity)}[/{style}]", end=" ")
    console.print(f"[bold]{drift.endpoint}[/bold]")
    console.print(f"  Type: {drift.drift_type.value}")
    console.print(f"  Description: {drift.description}")
    if drift.field_path:
        console.print(f"  Field: {drift.field_path}")
    if drift.expected:
        console.print(f"  Expected: [green]{drift.expected}[/green]")
    if drift.actual:
        console.print(f"  Actual: [red]{drift.actual}[/red]")
    if drift.suggested_fix:
        console.print(f"  Fix:\n{drift.suggested_fix}")

"""JSON report generator for scan results."""

from __future__ import annotations

from typing import Any

from driftspec.models import ScanReport


def generate_json_report(report: ScanReport) -> str:
    """Generate a JSON report from scan results."""
    return report.model_dump_json(indent=2)


def generate_json_report_dict(report: ScanReport) -> dict[str, Any]:
    """Generate a JSON-serializable dict from scan results."""
    data = report.model_dump(mode="json")
    return data


def save_json_report(report: ScanReport, output_path: str) -> None:
    """Save JSON report to a file."""
    with open(output_path, "w") as f:
        f.write(generate_json_report(report))

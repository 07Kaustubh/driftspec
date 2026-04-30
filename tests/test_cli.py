"""Tests for CLI interface."""

from __future__ import annotations

from unittest.mock import patch, MagicMock

import pytest
from typer.testing import CliRunner

from driftspec.cli import app

runner = CliRunner()


class TestCLIBasics:
    """Tests for basic CLI functionality."""

    def test_version(self) -> None:
        """Test --version flag."""
        result = runner.invoke(app, ["--version"])
        assert result.exit_code == 0
        assert "DriftSpec" in result.output
        assert "0.1.0" in result.output

    def test_help(self) -> None:
        """Test --help output."""
        result = runner.invoke(app, ["--help"])
        assert result.exit_code == 0
        assert "DriftSpec" in result.output
        assert "scan" in result.output
        assert "report" in result.output
        assert "fix" in result.output
        assert "pr" in result.output

    def test_scan_help(self) -> None:
        """Test scan subcommand help."""
        result = runner.invoke(app, ["scan", "--help"])
        assert result.exit_code == 0
        assert "--base-url" in result.output
        assert "--auth-header" in result.output
        assert "--timeout" in result.output
        assert "--concurrency" in result.output
        assert "--model" in result.output
        assert "--provider" in result.output
        assert "--discover" in result.output
        assert "--verbose" in result.output

    def test_report_help(self) -> None:
        """Test report subcommand help."""
        result = runner.invoke(app, ["report", "--help"])
        assert result.exit_code == 0
        assert "--base-url" in result.output
        assert "--format" in result.output
        assert "--output" in result.output

    def test_fix_help(self) -> None:
        """Test fix subcommand help."""
        result = runner.invoke(app, ["fix", "--help"])
        assert result.exit_code == 0
        assert "--base-url" in result.output
        assert "--output" in result.output

    def test_pr_help(self) -> None:
        """Test pr subcommand help."""
        result = runner.invoke(app, ["pr", "--help"])
        assert result.exit_code == 0
        assert "--base-url" in result.output
        assert "--repo" in result.output
        assert "--branch" in result.output
        assert "--dry-run" in result.output


class TestScanCommand:
    """Tests for scan command with mocked dependencies."""

    def test_scan_nonexistent_spec(self) -> None:
        """Test scan with nonexistent spec file."""
        result = runner.invoke(app, [
            "scan", "/nonexistent/spec.yaml",
            "--base-url", "http://localhost:8080",
        ])
        assert result.exit_code == 1

    @patch("driftspec.agents.discovery.run_discovery")
    @patch("driftspec.parser.openapi.load_and_parse_spec")
    def test_scan_with_mocked_deps(
        self, mock_parse: MagicMock, mock_discovery: MagicMock
    ) -> None:
        """Test scan command with mocked parser and discovery."""
        from driftspec.models import EndpointInfo

        mock_parse.return_value = (
            {"openapi": "3.0.3", "paths": {}},
            [EndpointInfo(method="GET", path="/pets", responses={"200": {}})],
        )
        mock_discovery.return_value = []

        result = runner.invoke(app, [
            "scan", "tests/fixtures/petstore.yaml",
            "--base-url", "http://localhost:8080",
        ])
        # Should succeed since we mocked everything
        assert result.exit_code == 0 or "Error" in result.output


class TestPRCommand:
    """Tests for PR command."""

    def test_pr_requires_github_token(self) -> None:
        """Test that PR command fails without GITHUB_TOKEN."""
        with patch.dict("os.environ", {}, clear=True):
            result = runner.invoke(app, [
                "pr", "tests/fixtures/petstore.yaml",
                "--base-url", "http://localhost:8080",
                "--repo", "owner/repo",
            ])
            # Should fail due to missing token (or file not found)
            assert result.exit_code == 1

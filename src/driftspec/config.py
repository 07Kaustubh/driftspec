"""Configuration management for DriftSpec using Pydantic Settings."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class DriftSpecSettings(BaseSettings):
    """DriftSpec configuration with env vars, .env file, and .driftspec.yaml support."""

    model_config = SettingsConfigDict(
        env_prefix="DRIFTSPEC_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM settings
    provider: str = Field(default="openai", description="LLM provider (openai/ollama)")
    model: str = Field(default="gpt-4o-mini", description="LLM model name")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    ollama_base_url: str = Field(
        default="http://localhost:11434", description="Ollama server URL"
    )

    # Scanning settings
    base_url: str = Field(default="", description="Default API base URL")
    timeout: int = Field(default=10, description="Request timeout in seconds")
    concurrency: int = Field(default=5, description="Max concurrent requests")

    # Auth settings
    auth_header: str = Field(default="", description="Auth header value")
    auth_query: str = Field(default="", description="Auth query parameter")

    # Output settings
    severity: str = Field(
        default="info", description="Minimum severity to report"
    )
    format: str = Field(default="rich", description="Output format")
    verbose: bool = Field(default=False, description="Enable verbose logging")

    # GitHub settings
    github_token: str = Field(default="", alias="GITHUB_TOKEN")

    # Discovery settings
    discover: bool = Field(
        default=False, description="Enable undocumented endpoint discovery"
    )
    dry_run: bool = Field(default=False, description="Don't create PR")

    @classmethod
    def load(cls, config_path: Path | None = None) -> DriftSpecSettings:
        """Load settings from env + optional .driftspec.yaml file."""
        file_values: dict[str, Any] = {}

        # Check for config file
        if config_path and config_path.exists():
            with open(config_path) as f:
                file_values = yaml.safe_load(f) or {}
        else:
            # Try default locations
            for candidate in [Path(".driftspec.yaml"), Path(".driftspec.yml")]:
                if candidate.exists():
                    with open(candidate) as f:
                        file_values = yaml.safe_load(f) or {}
                    break

        # Env vars take precedence over file values
        return cls(**file_values)


def get_settings(config_path: Path | None = None) -> DriftSpecSettings:
    """Get DriftSpec settings (convenience function)."""
    return DriftSpecSettings.load(config_path)

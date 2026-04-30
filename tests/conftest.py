"""Pytest fixtures for DriftSpec tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def petstore_spec_path() -> Path:
    """Path to the standard petstore spec fixture."""
    return FIXTURES_DIR / "petstore.yaml"


@pytest.fixture
def petstore_stale_spec_path() -> Path:
    """Path to the stale petstore spec with intentional drift."""
    return FIXTURES_DIR / "petstore_stale.yaml"


@pytest.fixture
def mock_responses() -> dict:
    """Load mock API response fixtures."""
    responses_path = FIXTURES_DIR / "responses" / "mock_responses.json"
    with open(responses_path) as f:
        return json.load(f)


@pytest.fixture
def sample_pet_response(mock_responses: dict) -> dict:
    """A sample pet response with drift (extra fields)."""
    return mock_responses["get_pet_200"]


@pytest.fixture
def sample_pet_list_response(mock_responses: dict) -> list:
    """A sample pet list response."""
    return mock_responses["list_pets_200"]


@pytest.fixture
def sample_inventory_response(mock_responses: dict) -> dict:
    """A sample inventory response."""
    return mock_responses["inventory_200"]


@pytest.fixture
def llm_config() -> dict:
    """Mock LLM config for testing."""
    return {
        "provider": "openai",
        "model": "gpt-4o-mini",
        "openai_api_key": "test-key",
    }


@pytest.fixture
def crawler_config() -> dict:
    """Mock crawler config for testing."""
    return {
        "base_url": "https://petstore3.swagger.io/api/v3",
        "timeout": 10,
        "concurrency": 5,
        "auth_header": "",
        "auth_query": "",
        "verbose": False,
    }

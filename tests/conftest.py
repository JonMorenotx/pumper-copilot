from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture
def examples():
    return EXAMPLES


@pytest.fixture(autouse=True)
def no_api_key(monkeypatch):
    """Tests never call the real API."""
    monkeypatch.delenv("XAI_API_KEY", raising=False)

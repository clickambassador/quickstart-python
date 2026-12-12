"""Starts the mock API (mock/server.mjs, built from openapi/openapi.json) for the tests. Needs Node on the PATH."""

from __future__ import annotations

import json
import subprocess
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent


class Mock:
    def __init__(self, url: str) -> None:
        self.url = url

    def calls(self) -> list[dict[str, Any]]:
        with urllib.request.urlopen(f"{self.url}/__calls") as response:
            calls: list[dict[str, Any]] = json.load(response)
            return calls


@pytest.fixture(scope="session")
def mock() -> Iterator[Mock]:
    process = subprocess.Popen(["node", str(ROOT / "mock" / "server.mjs"), "0"], stdout=subprocess.PIPE, text=True)
    assert process.stdout is not None
    try:
        yield Mock(process.stdout.readline().strip())
    finally:
        process.terminate()

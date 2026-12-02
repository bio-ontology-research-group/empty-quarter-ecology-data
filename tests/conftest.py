"""Shared pytest configuration for the package tests.

Tests that need files installed by scripts/release/download_bulk_artifacts.sh
(listed in BULK_ARTIFACTS.tsv, not tracked in Git) carry the marker

    @pytest.mark.bulk("metadata/metagenome/eq.emapper.annotations.gz", ...)

`make test` deselects them (`-m "not bulk"`); `make test-bulk` runs only them.
When a named input is missing the test is SKIPPED with a reason that names the
file; it never passes silently.
"""
from __future__ import annotations

from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "bulk(*paths): needs bulk inputs from BULK_ARTIFACTS.tsv (repository-relative paths); "
        "skipped with the missing file named when they are not installed",
    )


def pytest_runtest_setup(item: pytest.Item) -> None:
    for marker in item.iter_markers(name="bulk"):
        missing = [p for p in marker.args if not (PROJECT_ROOT / p).exists()]
        if missing:
            pytest.skip(
                "bulk input not installed: "
                + ", ".join(missing)
                + " (install with scripts/release/download_bulk_artifacts.sh)"
            )

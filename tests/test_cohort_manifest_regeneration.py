"""The cohort/product manifest generator reproduces the committed files.

scripts/release/build_cohort_product_manifest.py rebuilds the three cohort
tables and metadata/cohorts/cohort_product_manifest.json, including the product
annotations of scripts/metadata/annotate_cohort_product_manifest.py (crosswalk
product, internal_location/public_location, used_by). A dry run into a
temporary directory must give the committed bytes.
"""
from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COHORTS = PROJECT_ROOT / "metadata/cohorts"
BUILDER = PROJECT_ROOT / "scripts/release/build_cohort_product_manifest.py"
BULK_INPUTS = (
    "metadata/metagenome/eq.emapper.annotations.gz",
    "metadata/metagenome/measured_function_inputs.tar.gz",
)


def test_dry_run_reproduces_committed_manifest_and_tables(tmp_path: Path) -> None:
    subprocess.run(
        [sys.executable, str(BUILDER), "--root", str(PROJECT_ROOT), "--out-dir", str(tmp_path)],
        check=True,
        cwd=PROJECT_ROOT,
        stdout=subprocess.DEVNULL,
    )
    for name in (
        "shotgun_cohort_accounting.tsv",
        "mimag_quality_boundary.tsv",
        "taxonomy_snapshot_reconciliation.tsv",
    ):
        assert (tmp_path / name).read_bytes() == (COHORTS / name).read_bytes(), name
    generated = json.loads((tmp_path / "cohort_product_manifest.json").read_text(encoding="utf-8"))
    committed = json.loads((COHORTS / "cohort_product_manifest.json").read_text(encoding="utf-8"))
    differing = sorted(
        key for key in set(generated) | set(committed) if generated.get(key) != committed.get(key)
    )
    assert not differing, f"top-level manifest keys differ: {differing}"
    # The annotation step ran: crosswalk product and locations are present.
    assert "EQ-PROT-CROSSWALK-v1.0.0" in generated["products"]
    for pid, product in generated["products"].items():
        assert "public_location" in product, pid
    assert (tmp_path / "cohort_product_manifest.json").read_bytes() == (
        COHORTS / "cohort_product_manifest.json"
    ).read_bytes()


@pytest.mark.bulk(*BULK_INPUTS)
def test_installed_bulk_inputs_match_their_pins() -> None:
    with (PROJECT_ROOT / "BULK_ARTIFACTS.tsv").open(newline="", encoding="utf-8") as handle:
        pins = {row["path"]: row for row in csv.DictReader(handle, delimiter="\t")}
    for relative in BULK_INPUTS:
        path = PROJECT_ROOT / relative
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
                digest.update(block)
        assert digest.hexdigest() == pins[relative]["sha256"], relative
        assert path.stat().st_size == int(pins[relative]["bytes"]), relative

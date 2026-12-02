"""The per-specimen outcome table and the two manuscript assay tables are reproducible."""
import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def test_specimen_outcomes_rebuild_identically(tmp_path):
    out = tmp_path / "outcomes.tsv"
    subprocess.run([sys.executable, str(ROOT / "scripts/metadata/build_specimen_assay_outcomes.py"),
                    "--output", str(out)], check=True, capture_output=True)
    assert out.read_bytes() == (ROOT / "metadata/samples/specimen_assay_outcomes.tsv").read_bytes()


def test_outcome_totals():
    rows = read(ROOT / "metadata/samples/specimen_assay_outcomes.tsv")
    assert len(rows) == 2550
    prim = [r for r in rows if r["primary_site_soil"] == "True"]
    assert len(prim) == 2232
    count = lambda col: sum(r[col] == "True" for r in prim)  # noqa: E731
    assert count("has_retained_amplicon_profile") == 1186
    assert count("has_shotgun_library") == 547
    assert count("legacy_mastersheet_wgs_flag") == 143
    assert count("legacy_mastersheet_amplicon_flag") == 1009
    assert all(r["amplicon_workflow_exit"] for r in prim)


def test_manuscript_tables_rebuild_identically(tmp_path):
    subprocess.run([sys.executable, str(ROOT / "scripts/manuscript/generate_assay_tables.py"),
                    "--out-dir", str(tmp_path)], check=True, capture_output=True)
    for name in ("assay_coverage_table.tex", "missingness_table.tex",
                 "assay_coverage_table.tsv", "missingness_table.tsv"):
        assert (tmp_path / name).read_bytes() == (ROOT / "paper/updated_tables" / name).read_bytes()
    miss = {r["trip"]: r for r in read(tmp_path / "missingness_table.tsv")}
    assert miss["All"]["Retained profile"] == "1186"
    assert sum(int(miss["All"][c]) for c in ("No extract", "No PCR product", "No profile",
                                              "Below 1,000 reads", "Retained profile")) == 2232

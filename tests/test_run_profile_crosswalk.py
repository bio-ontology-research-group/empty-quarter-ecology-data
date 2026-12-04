"""Tests of the explicit raw-file -> run -> profile crosswalk of the 16S amplicon profiles.

1. The released crosswalk is reproduced byte for byte from the package tables, the read-file names
   recorded at ENA for each run (metadata/amplicon/ena_run_files.tsv) and the cached KG v3.0.1
   snapshot (tests/fixtures/run_profile_crosswalk/, retrieval query and date in its header).
2. Synthetic cases that the ordinal pairing of generate_taxonomy_abox.groovy gets wrong:
   permuted profile names (the profile name says one sample, the raw files another) and a sample
   with two runs whose profile names sort in the opposite order of the libraries.
"""
import csv
import importlib.util
import io
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "rdf" / "build_run_profile_crosswalk.py"
FIXTURE = REPO / "tests" / "fixtures" / "run_profile_crosswalk" / "kg301_amplicon_run_workflow.tsv"
RELEASED = REPO / "metadata" / "amplicon" / "run_profile_crosswalk.tsv"
RUN_FILES = REPO / "metadata" / "amplicon" / "ena_run_files.tsv"


def load():
    spec = importlib.util.spec_from_file_location("xw", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def render(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def test_released_crosswalk_is_reproduced():
    xw = load()
    rows, summary = xw.build(REPO, FIXTURE, RUN_FILES)
    assert render(rows) == RELEASED.read_text()
    assert summary["canonical_profiles"] == 1271
    assert summary["profile_name_vs_raw_file_sample_mismatches"] == 0
    assert summary["graph_runs_compared"] == 1242
    runs = summary["graph_runs_by_status"]
    assert sum(runs.values()) == 1242
    # the read-file names recorded at ENA assign every profile, each to a run of its own
    assert {r["assignment_basis"] for r in rows} == {"ena_submitted_file"}
    assert len({r["run_accession"] for r in rows}) == 1271
    # the lib2 runs of the 30 two-library samples follow the order of the 2025 profiles
    assert summary["lib2_run_order_follows_2025_profile_order_within_each_series"] is True


def write(path, header, rows):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    return path


def synthetic(tmp_path, profiles, runs):
    """profiles: (profile_id, raw sample token, 'M-25'|'M-23'); runs: (sample, run, library_name)."""
    sheet = write(tmp_path / "sheet.tsv", ["sampleID", "forwardReads", "reverseReads", "run"],
                  [(p, f"/x/{pre}-0001_{s}_{'SU0001' if pre == 'M-25' else 'xGen-1'}_L00{2 if pre == 'M-25' else 1}_R1_001.fastq.gz",
                    f"/x/{pre}-0001_{s}_R2.fastq.gz", "A" if pre == "M-25" else "B") for p, s, pre in profiles])
    sub = write(tmp_path / "sub.tsv", ["sample_name", "run_accession", "library_name", "biosample_accession"],
                [(s, r, lib, "ERS0") for s, r, lib in runs])
    canon = write(tmp_path / "canon.tsv", ["profile", "role", "total_reads"],
                  [(p, "biological", str(100 + i)) for i, (p, _s, _pre) in enumerate(profiles)])
    return [(sheet, "trips1-4")], [sub], canon


def test_permuted_profile_names_follow_the_raw_file(tmp_path):
    xw = load()
    # profile names swapped relative to their raw files: e1_A carries the reads of sample B
    profiles = [("e1_A", "B", "M-25"), ("e2_B", "A", "M-25")]
    runs = [("A", "ERR1", "A_amp_lib1"), ("B", "ERR2", "B_amp_lib1")]
    sheets, subs, canon = synthetic(tmp_path, profiles, runs)
    rows, summary = xw.build(tmp_path, None, None, sheets, subs, canon)
    got = {r["profile_id"]: r["run_accession"] for r in rows}
    assert got == {"e1_A": "ERR2", "e2_B": "ERR1"}
    assert summary["profile_name_vs_raw_file_sample_mismatches"] == 2
    # the ordinal rule of the groovy generator keys on the profile name and would give the opposite
    ordinal = {p: {"A": "ERR1", "B": "ERR2"}[p.split("_")[-1]] for p, _s, _pre in profiles}
    assert ordinal != got


def test_repeated_runs_are_not_paired_by_sort_order(tmp_path):
    xw = load()
    # sample S has a 2023 library (lib1, registered among 2023 neighbours) and a 2025 re-sequencing (lib2);
    # sorting the profile names puts the 2025 profile first, so ordinal pairing swaps them
    profiles = [("e0900_S", "S", "M-25"), ("e8000_S", "S", "M-23"),
                ("e8001_N1", "N1", "M-23"), ("e8002_N2", "N2", "M-23"), ("e8003_N3", "N3", "M-23")]
    runs = [("N1", "ERR10", "N1_amp_lib1"), ("S", "ERR11", "S_amp_lib1"), ("N2", "ERR12", "N2_amp_lib1"),
            ("N3", "ERR13", "N3_amp_lib1"), ("S", "ERR20", "S_amp_lib2")]
    sheets, subs, canon = synthetic(tmp_path, profiles, runs)
    rows, _ = xw.build(tmp_path, None, None, sheets, subs, canon)
    got = {r["profile_id"]: (r["run_accession"], r["assignment_basis"]) for r in rows}
    assert got["e8000_S"] == ("ERR11", "submission_block")
    assert got["e0900_S"] == ("ERR20", "submission_block")
    ordinal = dict(zip(sorted(["e0900_S", "e8000_S"]), sorted(["ERR11", "ERR20"])))
    assert ordinal["e0900_S"] == "ERR11"  # what KG v3.0.1 does


def test_ena_file_names_override_inference(tmp_path):
    xw = load()
    profiles = [("e0900_S", "S", "M-25"), ("e8000_S", "S", "M-23"), ("e8001_N1", "N1", "M-23")]
    runs = [("N1", "ERR10", "N1_amp_lib1"), ("S", "ERR11", "S_amp_lib1"), ("S", "ERR20", "S_amp_lib2")]
    sheets, subs, canon = synthetic(tmp_path, profiles, runs)
    ena = write(tmp_path / "ena.tsv", ["run_accession", "submitted_ftp"],
                [("ERR11", "ftp/M-25-0001_S_SU0001_L002_R1_001.fastq.gz;ftp/r2"),
                 ("ERR20", "ftp/M-23-0001_S_xGen-1_L001_R1_001.fastq.gz;ftp/r2")])
    rows, _ = xw.build(tmp_path, None, ena, sheets, subs, canon)
    got = {r["profile_id"]: (r["run_accession"], r["assignment_basis"]) for r in rows}
    assert got["e0900_S"] == ("ERR11", "ena_submitted_file")
    assert got["e8000_S"] == ("ERR20", "ena_submitted_file")

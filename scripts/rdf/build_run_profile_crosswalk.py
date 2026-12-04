#!/usr/bin/env python3
"""Explicit raw-file -> run -> profile crosswalk for the 16S amplicon profiles, and its comparison
with the profile-to-run association asserted in KG v3.0.1.

Why: generate_taxonomy_abox.groovy (lines ~361 and ~570) derives the sample name of a profile from
the last "_" token of the profile name, sorts the profiles of a sample and its runs, and pairs them
by position, reusing the last run when there are more profiles than runs and attaching every run
when a sample has one profile and several runs. This script states the association explicitly.

Inputs (all released package tables, paths relative to the repository root unless given):
  evidence/controls/source_snapshots/ibex_20250714_16s_samplesheet.tsv   profile -> raw read files (Trips 1-4)
  evidence/controls/source_snapshots/ibex_trip5_16s_samplesheet.tsv      profile -> raw read files (Trip 5)
  metadata/sra-submissions/submission-sheet.tsv, submission-sheet-trip5.tsv   sample -> run, library name
  evidence/contaminant-screen/removal_fraction_by_sample.tsv             the 1,271 canonical profiles, read totals
Optional:
  --graph TSV   snapshot of the run -> workflow association in KG v3.0.1 (written by the companion
                fetch script; columns run_accession, workflow, workflow_label, domain_total)
  --ena TSV     run-to-file table (metadata/amplicon/ena_run_files.tsv, or an ENA filereport with
                run_accession and submitted_ftp); the file names recorded by ENA decide the assignment.

Assignment of a profile to a run, in decreasing strength:
  ena_submitted_file      raw file name of the profile equals a submitted file of the run (only with --ena)
  unique_sample_name      the sample named in the raw file has exactly one run
  submission_block        the sample has two runs (lib1, lib2) and two profiles from different
                          sequencing batches; lib1 is given to the profile whose batch matches the
                          batch of the neighbouring single-run, single-profile rows of the submission
                          sheet, lib2 to the other profile (by elimination)
  unresolved              anything else (no run, or no decisive neighbourhood)

usage: build_run_profile_crosswalk.py [--repo DIR] [--graph TSV] [--ena TSV] --out TSV [--summary JSON]
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import sys
from pathlib import Path

RAW_SAMPLE = [re.compile(r"^M-2\d-\d+_(.+?)_(?:UDP|SU|xGen)"), re.compile(r"^(.+?)_(?:UDP|SU|xGen)")]
BLOCK_WINDOW = 4


def read_tsv(path: Path) -> list[dict]:
    with open(path, newline="") as fh:
        return list(csv.DictReader((l for l in fh if not l.startswith("#")), delimiter="\t"))


def basename(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def raw_sample(path: str) -> str | None:
    b = basename(path)
    for pat in RAW_SAMPLE:
        m = pat.match(b)
        if m:
            return m.group(1)
    return None


def batch_of(path: str, sheet: str, group: str) -> str:
    """Sequencing batch from the raw file name: M-25-... L002 (NovaSeq, July 2025), M-23-.../xGen L001 (2023)."""
    b = basename(path)
    if sheet == "trip5":
        return "trip5"
    if b.startswith("M-25-"):
        return "2025_novaseq_L002"
    return "2023_xgen_L001"


def build(repo: Path, graph: Path | None = None, ena: Path | None = None,
          samplesheets: list[tuple[Path, str]] | None = None,
          submissions: list[Path] | None = None, canonical: Path | None = None):
    samplesheets = samplesheets or [
        (repo / "evidence/controls/source_snapshots/ibex_20250714_16s_samplesheet.tsv", "trips1-4"),
        (repo / "evidence/controls/source_snapshots/ibex_trip5_16s_samplesheet.tsv", "trip5"),
    ]
    if not submissions:
        submissions = [repo / "metadata/sra-submissions/submission-sheet.tsv",
                       repo / "metadata/sra-submissions/submission-sheet-trip5.tsv"]
        later = repo / "metadata/sra-submissions/submission-sheet-sites61-64.tsv"
        if later.exists():
            submissions.append(later)
    canonical = canonical or repo / "evidence/contaminant-screen/removal_fraction_by_sample.tsv"

    canon = {r["profile"]: r for r in read_tsv(canonical)}

    # profile -> raw files. All sample-sheet profiles take part in the assignment; only the
    # canonical profiles (those in the released feature table) are written out.
    allprof = {}
    for path, sheet in samplesheets:
        for r in read_tsv(path):
            p = r["sampleID"]
            if p in allprof:
                raise SystemExit(f"profile {p} appears in two sample sheets")
            allprof[p] = {
                "profile_id": p,
                "raw_sample": raw_sample(r["forwardReads"]),
                "name_sample": p.split("_")[-1],
                "raw_r1": basename(r["forwardReads"]),
                "raw_r2": basename(r["reverseReads"]),
                "source_sheet": sheet,
                "batch": batch_of(r["forwardReads"], sheet, r.get("run", "")),
                "total_reads": int(float(canon[p]["total_reads"])) if p in canon else None,
                "role": canon[p]["role"] if p in canon else "not_in_feature_table",
            }
    prof = {p: v for p, v in allprof.items() if p in canon}
    missing = sorted(set(canon) - set(prof))
    if missing:
        raise SystemExit(f"{len(missing)} canonical profiles have no raw-file record, e.g. {missing[:3]}")

    # submission rows (deduplicated on run, keeping first occurrence order)
    sub_rows, seen = [], set()
    for path in submissions:
        for r in read_tsv(path):
            if r["run_accession"] in seen:
                continue
            seen.add(r["run_accession"])
            sub_rows.append({**r, "_sheet": path.name, "_pos": len(sub_rows)})
    runs_of = collections.defaultdict(list)
    for r in sub_rows:
        runs_of[r["sample_name"]].append(r)
    profiles_of = collections.defaultdict(list)
    for p in allprof.values():
        profiles_of[p["raw_sample"]].append(p)

    ena_file_run = {}
    if ena:
        for r in read_tsv(ena):
            files = (r.get("submitted_ftp") or "").split(";")
            files += [r.get("submitted_file_r1") or "", r.get("submitted_file_r2") or ""]
            for f in files:
                if f:
                    ena_file_run[basename(f)] = r["run_accession"]

    assign = {}  # profile -> (run row, basis)
    for p in allprof.values():
        if ena_file_run.get(p["raw_r1"]):
            run = ena_file_run[p["raw_r1"]]
            row = next(r for r in sub_rows if r["run_accession"] == run)
            assign[p["profile_id"]] = (row, "ena_submitted_file")
    for sample, plist in profiles_of.items():
        cands = runs_of.get(sample, [])
        todo = [p for p in plist if p["profile_id"] not in assign]
        if not todo:
            continue
        if len(cands) == 1 and len(plist) == 1:
            assign[todo[0]["profile_id"]] = (cands[0], "unique_sample_name")
        elif len(cands) == 2 and len(plist) == 2 and len({p["batch"] for p in plist}) == 2:
            lib1 = min(cands, key=lambda r: r["library_name"])
            block = block_batch(lib1, sub_rows, runs_of, profiles_of)
            match = [p for p in plist if p["batch"] == block]
            if len(match) == 1:
                other = next(p for p in plist if p is not match[0])
                lib2 = next(r for r in cands if r is not lib1)
                assign[match[0]["profile_id"]] = (lib1, "submission_block")
                assign[other["profile_id"]] = (lib2, "submission_block")

    # graph snapshot: decode which profile the generator attached to each run, by sample name and read total
    # independent consistency check of the block inference: the lib2 runs were registered in one
    # contiguous series; if lib2 = the 2025 re-sequencing, their accession order follows the order of
    # the 2025 profile numbers (eNNNN) of the same samples.
    lib2_pairs = []
    for sample, cands in runs_of.items():
        if len(cands) == 2:
            lib2 = max(cands, key=lambda r: r["library_name"])
            a = [p for p in profiles_of.get(sample, []) if p["batch"] == "2025_novaseq_L002"]
            if len(a) == 1:
                lib2_pairs.append((lib2["run_accession"], int(a[0]["profile_id"].split("_")[0][1:])))
    lib2_pairs.sort()
    # registered in separate series (consecutive accessions); check the order within each series
    series, cur = [], []
    for pair in lib2_pairs:
        if cur and int(pair[0][3:]) - int(cur[-1][0][3:]) > 2:
            series.append(cur)
            cur = []
        cur.append(pair)
    if cur:
        series.append(cur)
    lib2_monotonic = all(x[1] < y[1] for s in series for x, y in zip(s, s[1:]))

    graph_rows = read_tsv(graph) if graph else []
    by_name_total = collections.defaultdict(list)
    for p in prof.values():
        by_name_total[(p["name_sample"], p["total_reads"])].append(p["profile_id"])
    graph_profile_of_run = {}
    graph_status_of_run = {}
    for g in graph_rows:
        run = g["run_accession"]
        if not g.get("workflow"):
            graph_status_of_run[run] = "no_workflow_in_graph"
            continue
        m = re.match(r"16S amplicon processing of (\S+) \((ERR\d+)\)", g["workflow_label"])
        if not m or m.group(2) != run:
            graph_status_of_run[run] = "unparsed_label"
            continue
        hits = by_name_total.get((m.group(1), int(float(g["domain_total"]))), [])
        if len(hits) == 1:
            graph_profile_of_run[run] = hits[0]
            graph_status_of_run[run] = "decoded"
        else:
            graph_status_of_run[run] = f"ambiguous_decode_{len(hits)}"

    out = []
    for pid in sorted(prof):
        p = prof[pid]
        row, basis = assign.get(pid, (None, "unresolved"))
        cands = runs_of.get(p["raw_sample"], [])
        graph_runs = sorted(r for r, gp in graph_profile_of_run.items() if gp == pid)
        if not graph_rows:
            status = "not_compared"
        elif row is None:
            status = "graph_links_profile" if graph_runs else "absent_in_both"
        elif graph_runs == [row["run_accession"]]:
            status = "agree"
        elif row["run_accession"] in graph_runs:
            status = "graph_adds_extra_run"
        elif row["run_accession"] in graph_status_of_run and graph_status_of_run[row["run_accession"]] == "no_workflow_in_graph":
            status = "run_without_workflow_in_graph"
        elif row["run_accession"] not in graph_status_of_run:
            status = "run_not_in_graph"
        else:
            status = "disagree"
        out.append({
            "profile_id": pid,
            "role": p["role"],
            "sample_in_raw_file": p["raw_sample"],
            "sample_in_profile_name": p["name_sample"],
            "raw_file_r1": p["raw_r1"],
            "raw_file_r2": p["raw_r2"],
            "source_samplesheet": p["source_sheet"],
            "sequencing_batch": p["batch"],
            "candidate_runs": ";".join(sorted(r["run_accession"] for r in cands)),
            "run_accession": row["run_accession"] if row else "",
            "library_name": row["library_name"] if row else "",
            "biosample_accession": row["biosample_accession"] if row else "",
            "assignment_basis": basis,
            "profile_total_reads": p["total_reads"],
            "kg301_runs": ";".join(graph_runs),
            "kg301_status": status,
        })
    run_summary = collections.Counter()
    xw_profile_of_run = {row["run_accession"]: pid for pid, (row, _b) in assign.items()}
    for g in graph_rows:
        run = g["run_accession"]
        st = graph_status_of_run[run]
        if st != "decoded":
            run_summary[st] += 1
        elif run not in xw_profile_of_run:
            run_summary["graph_profile_but_crosswalk_unresolved"] += 1
        elif xw_profile_of_run[run] == graph_profile_of_run[run]:
            run_summary["agree"] += 1
        else:
            run_summary["disagree"] += 1
    summary = {
        "canonical_profiles": len(prof),
        "profiles_by_assignment_basis": dict(collections.Counter(o["assignment_basis"] for o in out)),
        "profiles_by_kg301_status": dict(collections.Counter(o["kg301_status"] for o in out)),
        "graph_runs_compared": len(graph_rows),
        "graph_runs_by_status": dict(run_summary),
        "profile_name_vs_raw_file_sample_mismatches": sum(o["sample_in_raw_file"] != o["sample_in_profile_name"] for o in out),
        "samples_with_two_runs": sum(1 for s, r in runs_of.items() if len(r) == 2),
        "lib2_runs_checked_against_2025_profile_order": len(lib2_pairs),
        "lib2_run_series": len(series),
        "lib2_run_order_follows_2025_profile_order_within_each_series": lib2_monotonic,
    }
    return out, summary


def block_batch(row, sub_rows, runs_of, profiles_of):
    """Majority sequencing batch of the nearest single-run, single-profile neighbours of a submission row."""
    votes = collections.Counter()
    pos = row["_pos"]
    for d in range(1, BLOCK_WINDOW + 1):
        for q in (pos - d, pos + d):
            if 0 <= q < len(sub_rows) and sub_rows[q]["_sheet"] == row["_sheet"]:
                s = sub_rows[q]["sample_name"]
                if len(runs_of[s]) == 1 and len(profiles_of.get(s, [])) == 1:
                    votes[profiles_of[s][0]["batch"]] += 1
    if not votes:
        return None
    (top, n), *rest = votes.most_common()
    if rest and rest[0][1] == n:
        return None
    return top


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--graph", type=Path)
    ap.add_argument("--ena", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--summary", type=Path)
    a = ap.parse_args()
    out, summary = build(a.repo, a.graph, a.ena)
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    js = json.dumps(summary, indent=2, sort_keys=True)
    if a.summary:
        a.summary.write_text(js + "\n")
    print(js)


if __name__ == "__main__":
    sys.exit(main())

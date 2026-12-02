#!/usr/bin/env python3
"""Check the numbers of the manuscript against the package (`make numbers`).

Three steps, all from repository files (no bulk download needed):

1. Descriptor recount. analysis/descriptor_checks/scripts/run_all.py --skip-bulk
   is run in a shadow copy of the repository (the tracked results and figures are
   not touched). Every value it recomputes must equal the committed
   analysis/descriptor_checks/results/descriptor_numbers.json; values that need
   bulk inputs (relative-abundance matrix, laboratory-record extracts) are taken
   from the committed file and reported as such.
2. Assay tables. scripts/manuscript/generate_assay_tables.py regenerates the
   assay-coverage and 16S-outcome tables into a temporary folder and compares
   them, cell by cell, with the tables of the manuscript.
3. Manuscript text. scripts/metadata/ph_profile_overlap.py is run, then every
   number that one of the patterns in CHECKS below locates in the manuscript
   (*.tex of the paper folder and its updated_tables/) is compared with the
   package value.

Output: a table "check | manuscript value | package value | file:line | status"
on stdout, and optionally --tsv / --json reports. Exit status 1 if any number
differs or a step fails; numbers whose pattern is not found are listed as
"not found" and do not fail the check (the manuscript wording may change).

Usage (repository root, with the package environment):
    python scripts/manuscript/check_manuscript_numbers.py \
        [--paper-dir paper] [--tsv out.tsv] [--json out.json] [--no-recount]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
DESCRIPTOR = "analysis/descriptor_checks"
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}
NUM = r"(?:\d[\d,]*(?:\.\d+)?|" + "|".join(NUMBER_WORDS) + r")"


# --------------------------------------------------------------------------- helpers
def parse_number(text: str) -> float:
    text = text.strip().lower()
    if text in NUMBER_WORDS:
        return float(NUMBER_WORDS[text])
    return float(text.replace(",", ""))


def decimals(text: str) -> int:
    return len(text.split(".")[1]) if "." in text else 0


def same(manuscript: str, package: float) -> bool:
    """Equal after rounding the package value to the precision printed in the text."""
    digits = decimals(manuscript)
    return round(float(package), digits) == round(parse_number(manuscript), digits)


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def get(data: dict, dotted: str) -> Any:
    value: Any = data
    for part in dotted.split("|"):
        value = value[part]
    return value


class Prose:
    """LaTeX text with comments removed and whitespace collapsed, with a map back to lines."""

    def __init__(self, path: Path, label: str):
        self.label = label
        chars: list[str] = []
        lines: list[int] = []
        for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = re.sub(r"(?<!\\)%.*$", "", raw)
            for ch in line + " ":
                if ch.isspace():
                    if chars and chars[-1] == " ":
                        continue
                    ch = " "
                chars.append(ch)
                lines.append(number)
        self.text = "".join(chars)
        self.lines = lines

    def line_of(self, offset: int) -> int:
        return self.lines[min(offset, len(self.lines) - 1)]


# --------------------------------------------------------------------------- package values
def package_values(root: Path, descriptor: dict, overlap: dict) -> dict:
    items = descriptor["items"]
    entries = {name: item["entries"] for name, item in items.items()}
    manifest = json.loads((root / "metadata/cohorts/cohort_product_manifest.json").read_text())
    ph = read_tsv(root / "metadata/ph/ph_accepted_measurements.tsv")
    comp = {"S": "Surface", "D": "Subsurface", "PR": "Root-adjacent"}
    ph_cells = Counter((r["trip"], comp[r["compartment_code"]]) for r in ph)
    return {
        "n": entries,
        "cohorts": manifest["cohorts"],
        "products": manifest["products"],
        "ph_total": len(ph),
        "ph_trip": Counter(r["trip"] for r in ph),
        "ph_cells": ph_cells,
        "ph_comp": Counter(comp[r["compartment_code"]] for r in ph),
        "overlap": overlap,
    }


Value = Callable[[dict, re.Match], float]


def n(item: str, path: str) -> Value:
    return lambda v, m: get(v["n"][item], path)


def cohort(cid: str, key: str = "count") -> Value:
    return lambda v, m: v["cohorts"][cid][key]


def product(pid: str, key: str) -> Value:
    return lambda v, m: v["products"][pid][key]


def by_op(item: str, gt: str, ge: str, path: str) -> Value:
    """Pick the 'more than 90%' or 'at least 90%' entry from the wording of the match."""
    return lambda v, m: get(v["n"][item][gt if m.group("op") == "more than" else ge], path)


def flowcell(v: dict, m: re.Match) -> float:
    shotgun = v["n"]["n05_shotgun_runs"]["runs"]["libraries_by_flowcell"]
    amplicon = v["n"]["n04_16s_runs"]["flowcell_totals_1271"]
    return shotgun[m.group("fc")] if m.group("fc") in shotgun else amplicon[m.group("fc")]


def ph_row(column: str) -> Value:
    def value(v: dict, m: re.Match) -> float:
        trip = m.group("trip")
        if column == "Total":
            return v["ph_trip"][trip] if trip != "Total" else v["ph_total"]
        return v["ph_comp"][column] if trip == "Total" else v["ph_cells"][(trip, column)]
    return value


# (check id, regex with named groups, {group: package value})
CHECKS: list[tuple[str, str, dict[str, Value]]] = [
    ("GUNC, all bins",
     rf"GUNC passed (?P<pass>{NUM}) of the (?P<bins>{NUM}) bins, flagged (?P<flagged>{NUM}) as chimeric and left (?P<unscored>{NUM}) unscored",
     {"pass": n("n01_genome_quality", "gunc_all_bins|pass"), "bins": n("n01_genome_quality", "gunc_all_bins|bins"),
      "flagged": n("n01_genome_quality", "gunc_all_bins|flagged"),
      "unscored": n("n01_genome_quality", "gunc_all_bins|unscored")}),
    ("GUNC, representatives",
     rf"(?:representatives, |GUNC: )(?P<pass>{NUM}) pass(?:ed)?, (?P<flagged>{NUM}) (?:were )?flagged,? (?:and )?(?P<unscored>{NUM}) (?:were )?unscored",
     {"pass": n("n01_genome_quality", "gunc_representatives|pass"),
      "flagged": n("n01_genome_quality", "gunc_representatives|flagged"),
      "unscored": n("n01_genome_quality", "gunc_representatives|unscored")}),
    ("GUNC among representatives above 90% completeness",
     rf"(?P<n>{NUM}) representatives with (?P<op>more than|at least) 90\\% completeness, (?P<flagged>{NUM}) (?:are|were) flagged and (?P<unscored>{NUM}) (?:are |were )?unscored",
     {"n": by_op("n01_genome_quality", "reps_completeness_gt90", "reps_completeness_ge90", "n"),
      "flagged": by_op("n01_genome_quality", "reps_completeness_gt90", "reps_completeness_ge90", "flagged"),
      "unscored": by_op("n01_genome_quality", "reps_completeness_gt90", "reps_completeness_ge90", "unscored")}),
    ("Pass, >=90% complete, <5% contaminated",
     rf"(?P<pass>{NUM}) representatives that pass the (?:chimerism )?screen and have (?P<op>at least|more than) 90\\% completeness and less than 5\\% contamination[^.]*?(?:leaves (?P<nolab>{NUM}))?\.",
     {"pass": by_op("n01_genome_quality", "pass_compl_gt90_contam_lt5", "pass_compl_ge90_contam_lt5", "pass"),
      "nolab": by_op("n01_genome_quality", "pass_compl_gt90_contam_lt5", "pass_compl_ge90_contam_lt5",
                     "pass_excluding_lab_contaminant")}),
    ("MIMAG high quality",
     rf"(?P<hq>{NUM}) meet the high-quality criteria",
     {"hq": n("n01_genome_quality", "mimag_strict_tier_counts|high")}),
    ("MIMAG medium quality",
     rf"Another (?P<mq>{NUM}) meet the",
     {"mq": n("n01_genome_quality", "mimag_strict_tier_counts|medium")}),
    ("Bacterial and archaeal representatives",
     rf"(?P<b>{NUM}) bacterial and (?P<a>{NUM}) archaeal (?:genomes|representatives)",
     {"b": n("n08_taxonomic_novelty", "domains|Bacteria"), "a": n("n08_taxonomic_novelty", "domains|Archaea")}),
    ("Phyla",
     rf"(?P<all>{NUM}) phyla, (?P<b>{NUM}) bacterial and (?P<a>{NUM}) archaeal",
     {"all": n("n08_taxonomic_novelty", "phyla|all"), "b": n("n08_taxonomic_novelty", "phyla|Bacteria"),
      "a": n("n08_taxonomic_novelty", "phyla|Archaea")}),
    ("Representatives without species / genus name",
     rf"(?P<sp>{NUM}) representatives \((?P<sppct>{NUM})\\%\) are classified only to genus rank or above and (?P<ge>{NUM}) \((?P<gepct>{NUM})\\%\) only to family",
     {"sp": n("n08_taxonomic_novelty", "taxonomic_novelty|All::species|unnamed"),
      "sppct": n("n08_taxonomic_novelty", "taxonomic_novelty|All::species|pct"),
      "ge": n("n08_taxonomic_novelty", "taxonomic_novelty|All::genus|unnamed"),
      "gepct": n("n08_taxonomic_novelty", "taxonomic_novelty|All::genus|pct")}),
    ("Archaea without species name",
     rf"Among the (?P<a>{NUM}) archaeal representatives, (?P<un>{NUM}) are classified only above species",
     {"a": n("n08_taxonomic_novelty", "domains|Archaea"),
      "un": n("n08_taxonomic_novelty", "taxonomic_novelty|Archaea::species|unnamed")}),
    ("Field/laboratory XRF median Spearman",
     rf"median Spearman correlation (?:was |of )?(?P<rho>-?{NUM})",
     {"rho": n("n03_xrf_agreement", "xrf_field_lab|median_spearman")}),
    ("XRF matched sites",
     rf"laboratory observation at (?P<sites>{NUM}) sites",
     {"sites": n("n03_xrf_agreement", "xrf_field_lab|matched_sites")}),
    ("Read recruitment, all libraries",
     rf"relative-abundance product assigned a median of (?P<pct>{NUM})\\% of reads to the catalogue, (?P<diff>{NUM}) percentage points more",
     {"pct": n("n02_read_recruitment", "recruitment_all_551|relative_abundance_product_mapped_pct|median"),
      "diff": n("n02_read_recruitment", "product_difference_551|relabund_minus_bowtie2_pp|median")}),
    ("Recruitment difference IQR and count",
     rf"interquartile range (?P<q1>{NUM}) to (?P<q3>{NUM}) points; higher in (?P<hi>{NUM}) of (?P<libs>{NUM}) libraries\), and the two recruitment values were rank-correlated at (?P<rho>{NUM})",
     {"q1": n("n02_read_recruitment", "product_difference_551|relabund_minus_bowtie2_pp|q1"),
      "q3": n("n02_read_recruitment", "product_difference_551|relabund_minus_bowtie2_pp|q3"),
      "hi": n("n02_read_recruitment", "product_difference_551|relabund_higher_in"),
      "libs": n("n02_read_recruitment", "product_difference_551|libraries"),
      "rho": n("n02_read_recruitment", "product_difference_551|spearman_relabund_vs_bowtie2")}),
    ("Read recruitment, 546 core libraries",
     rf"On the (?P<libs>{NUM}) core-transect libraries the relative-abundance product assigned a median of (?P<pct>{NUM})\\%",
     {"libs": n("n02_read_recruitment", "recruitment_core_546|relative_abundance_product_mapped_pct|n"),
      "pct": n("n02_read_recruitment", "recruitment_core_546|relative_abundance_product_mapped_pct|median")}),
    ("Bowtie2 alignment rate (sentence on the 546 core libraries)",
     rf"Bowtie2 alignment rate of (?P<pct>{NUM})\\%",
     {"pct": n("n02_read_recruitment", "recruitment_core_546|bowtie2_overall_alignment_pct|median")}),
    ("Genomes detected per library",
     rf"median of (?P<rel>{NUM}) genomes per library and the depth and breadth product (?P<cf>{NUM}) genomes",
     {"rel": n("n02_read_recruitment", "genome_agreement_550|detected_relabund_median"),
      "cf": n("n02_read_recruitment", "genome_agreement_550|detected_bowtie2_cf10_median")}),
    ("Genome-level agreement",
     rf"correlated at a median of (?P<r>{NUM}) per library, the Bray--Curtis dissimilarity of the mapped-read composition had a median of (?P<bc>{NUM}), and the most abundant genome was the same in (?P<top>{NUM}) of (?P<libs>{NUM}) libraries",
     {"r": n("n02_read_recruitment", "genome_agreement_550|pearson_log_abundance_both_median"),
      "bc": n("n02_read_recruitment", "genome_agreement_550|bray_curtis_mapped_median"),
      "top": n("n02_read_recruitment", "genome_agreement_550|same_top_genome"),
      "libs": n("n02_read_recruitment", "genome_agreement_550|libraries")}),
    ("Shotgun libraries and runs",
     rf"(?P<libs>{NUM}) libraries; (?P<runs>{NUM}) runs",
     {"libs": n("n05_shotgun_runs", "runs|libraries"), "runs": n("n05_shotgun_runs", "runs|runs")}),
    ("Libraries per shotgun flow cell",
     rf"flow cell (?P<fc>[A-Z0-9]{{9}})(?: carried)? (?P<libs>{NUM}) libraries",
     {"libs": flowcell}),
    ("Primary-site specimens",
     rf"amplicon profile \((?P<n>{NUM}) of the (?P<all>{NUM}) primary-site specimens",
     {"n": n("n06_assay_survival", "assay_survival_totals|amplicon"),
      "all": n("n06_assay_survival", "assay_survival_totals|collected")}),
    ("DNA extracts at primary sites",
     rf"(?P<cat>{NUM}) at primary sites; (?P<lab>{NUM}) in the laboratory records",
     {"cat": n("n06_assay_survival", "assay_survival_totals|extract_catalogue"),
      "lab": n("n06_assay_survival", "assay_survival_totals|extract_lab_records")}),
    ("Specimen catalogue",
     rf"(?P<src>{NUM}) source records: .{{0,200}}?The (?P<kg>{NUM}) non-control entries",
     {"src": cohort("EQ-SPECIMEN-SOURCE-2550"), "kg": cohort("EQ-SPECIMEN-KG-2516")}),
    ("Canonical amplicon profiles",
     rf"(?P<n>{NUM}) profiles (?:of the canonical table|\(Table)",
     {"n": cohort("EQ-AMP-CANONICAL-1271")}),
    ("Deduplicated 16S cohort",
     rf"deduplicated cohort & (?P<n>{NUM})",
     {"n": cohort("EQ-AMP-DEDUP-1186")}),
    ("Amplicon-matched shotgun cohort",
     rf"amplicon profile and shotgun library & (?P<n>{NUM})",
     {"n": cohort("EQ-MATCHED-AMP-WGS-442")}),
    ("Bakta proteins",
     rf"Bakta predicted (?P<n>{NUM}) proteins",
     {"n": product("EQ-PROT-BAKTA-v1.0.0", "protein_count")}),
    ("Bakta/eggNOG annotation counts",
     rf"(?P<prot>{NUM}) proteins \((?P<egg>{NUM}) annotated; (?P<ko>{NUM}) KO across (?P<kos>{NUM}) KOs, (?P<pfam>{NUM}) Pfam, (?P<cazy>{NUM}) CAZy\)",
     {"prot": product("EQ-PROT-BAKTA-v1.0.0", "protein_count"),
      "egg": product("EQ-PROT-BAKTA-v1.0.0", "eggnog_annotated_proteins"),
      "ko": product("EQ-PROT-BAKTA-v1.0.0", "proteins_with_ko"),
      "kos": product("EQ-PROT-BAKTA-v1.0.0", "distinct_kos"),
      "pfam": product("EQ-PROT-BAKTA-v1.0.0", "distinct_pfams"),
      "cazy": product("EQ-PROT-BAKTA-v1.0.0", "distinct_cazy")}),
    ("Pyrodigal proteins",
     rf"predicted (?P<n>{NUM}) proteins on the (?P<g>{NUM}) representative genomes",
     {"n": product("EQ-PROT-PYRODIGAL-REP-v1.0.0", "protein_count"),
      "g": product("EQ-PROT-PYRODIGAL-REP-v1.0.0", "source_genomes")}),
    ("Catalogue contigs and bases",
     rf"(?P<contigs>{NUM}) contigs totalling (?P<bp>{NUM})~?bp",
     {"contigs": product("EQ-MAG-REFINED-v1.0.0", "total_contigs"),
      "bp": product("EQ-MAG-REFINED-v1.0.0", "total_bases")}),
    ("Asserted triples",
     rf"(?P<n>{NUM}) asserted triples from (?P<m>{NUM})",
     {"n": product("EQ-KG-ASSERTED-v3.0.1", "asserted_triples"), "m": product("EQ-KG-ASSERTED-v3.0.1", "modules")}),
    ("XRF records",
     rf"(?P<lab>{NUM}) laboratory records; (?P<field>{NUM}) field sessions",
     {"lab": product("EQ-XRF-CANONICAL-v1.0.0", "lab_canonical_records"),
      "field": product("EQ-XRF-CANONICAL-v1.0.0", "field_complete_sessions")}),
    ("Admitted pH measurements",
     rf"(?:leaves the|all) (?P<n>{NUM}) (?:admitted measurements|measurement processes)",
     {"n": lambda v, m: v["ph_total"]}),
    ("Trip 4 pH measurements",
     rf"all (?P<n>{NUM}) Trip~4 measurements",
     {"n": lambda v, m: v["ph_trip"]["4"]}),
    ("pH table (campaign by compartment)",
     rf"(?:^| )(?P<trip>[1-5]|Total) & (?P<s>{NUM}) & (?P<d>{NUM}) & (?P<pr>{NUM}) & (?P<t>{NUM}) \\\\",
     {"s": ph_row("Surface"), "d": ph_row("Subsurface"), "pr": ph_row("Root-adjacent"), "t": ph_row("Total")}),
    ("pH values on profiled specimens",
     rf"(?P<n>{NUM}) of the (?P<tot>{NUM}) (?:admitted )?pH values (?:were measured on|belong to|come from) (?:specimens|tubes)",
     {"n": lambda v, m: v["overlap"]["totals"]["ph_on_profiled_specimen_after"],
      "tot": lambda v, m: v["overlap"]["ph_values"]}),
]
# Checks restricted to one file (the pH table pattern would match other tables).
CHECK_FILES = {"pH table (campaign by compartment)": r"tab:ph_coverage"}


def locate(prose: list[Prose], values: dict) -> list[dict]:
    rows: list[dict] = []
    for check, pattern, groups in CHECKS:
        rx = re.compile(pattern)
        hits = 0
        for doc in prose:
            if check in CHECK_FILES and CHECK_FILES[check] not in doc.text:
                continue
            text = doc.text
            if check in CHECK_FILES:  # restrict to the labelled table environment
                anchor = text.index(CHECK_FILES[check])
                start = text.rfind("\\begin{table", 0, anchor)
                end = text.find("\\end{table", anchor)
                text = " " * start + text[start:end]
            for match in rx.finditer(text):
                hits += 1
                for group, value_fn in groups.items():
                    shown = match.group(group)
                    if shown is None:
                        continue
                    where = f"{doc.label}:{doc.line_of(match.start(group))}"
                    try:
                        package = value_fn(values, match)
                    except (KeyError, TypeError) as exc:
                        rows.append({"check": f"{check} [{group}]", "manuscript": shown, "package": "",
                                     "where": where, "status": f"NO PACKAGE VALUE ({exc})"})
                        continue
                    rows.append({"check": f"{check} [{group}]", "manuscript": shown, "package": package,
                                 "where": where, "status": "ok" if same(shown, package) else "MISMATCH"})
        if hits == 0:
            rows.append({"check": check, "manuscript": "", "package": "", "where": "",
                         "status": "not found"})
    return rows


# --------------------------------------------------------------------------- steps
def shadow_root(root: Path, tmp: Path) -> Path:
    """Repository view in which analysis/descriptor_checks is a private copy."""
    import shutil

    shadow = tmp / "shadow"
    shadow.mkdir()
    for entry in root.iterdir():
        if entry.name in ("analysis", ".git"):
            continue
        (shadow / entry.name).symlink_to(entry.resolve())
    (shadow / "analysis").mkdir()
    for entry in (root / "analysis").iterdir():
        if entry.name != "descriptor_checks":
            (shadow / "analysis" / entry.name).symlink_to(entry.resolve())
    shutil.copytree(root / DESCRIPTOR, shadow / DESCRIPTOR,
                    ignore=shutil.ignore_patterns("__pycache__"))
    return shadow


def compare_tree(new: Any, old: Any, path: str, out: list[dict]) -> None:
    if isinstance(new, dict) and isinstance(old, dict):
        for key in new:
            if key in old:
                compare_tree(new[key], old[key], f"{path}/{key}", out)
        return
    if isinstance(new, list) and isinstance(old, list) and len(new) == len(old):
        for i, (a, b) in enumerate(zip(new, old)):
            compare_tree(a, b, f"{path}[{i}]", out)
        return
    if isinstance(new, str) and new.startswith("skipped"):
        return  # needs a bulk input (run_all.py --skip-bulk); the committed value is used
    if new != old:
        out.append({"check": f"descriptor recount {path}", "manuscript": "", "package": json.dumps(new)[:80],
                    "where": f"{DESCRIPTOR}/results/descriptor_numbers.json (committed {json.dumps(old)[:80]})",
                    "status": "MISMATCH"})


def descriptor_step(root: Path, tmp: Path, recount: bool) -> tuple[dict, list[dict]]:
    committed = json.loads((root / DESCRIPTOR / "results/descriptor_numbers.json").read_text())
    if not recount:
        return committed, [{"check": "descriptor recount", "manuscript": "", "package": "", "where": "",
                            "status": "skipped (--no-recount)"}]
    shadow = shadow_root(root, tmp)
    proc = subprocess.run([sys.executable, str(shadow / DESCRIPTOR / "scripts/run_all.py"), "--skip-bulk"],
                          cwd=shadow, capture_output=True, text=True,
                          env={**os.environ, "MPLBACKEND": "Agg"})
    (tmp / "run_all.log").write_text(proc.stdout + proc.stderr)
    if proc.returncode != 0:
        return committed, [{"check": "descriptor recount (run_all.py --skip-bulk)", "manuscript": "",
                            "package": "", "where": proc.stderr.strip().splitlines()[-1][:120] if proc.stderr else "",
                            "status": "FAILED"}]
    fresh = json.loads((shadow / DESCRIPTOR / "results/descriptor_numbers.json").read_text())
    rows: list[dict] = []
    recomputed = 0
    for item, body in fresh["items"].items():
        old = committed["items"].get(item)
        if old is None:
            rows.append({"check": f"descriptor recount {item}", "manuscript": "", "package": "new item",
                         "where": "", "status": "MISMATCH"})
            continue
        for key, entry in body["entries"].items():
            if key in old["entries"]:
                recomputed += 1
                compare_tree(entry, old["entries"][key], f"{item}/{key}", rows)
    only_committed = sum(len(set(v["entries"]) - set(fresh["items"].get(k, {}).get("entries", {})))
                         for k, v in committed["items"].items())
    rows.append({"check": "descriptor recount (run_all.py --skip-bulk)", "manuscript": "",
                 "package": f"{recomputed} entries recomputed; {only_committed} need bulk inputs (committed values used)",
                 "where": f"{DESCRIPTOR}/results/descriptor_numbers.json", "status": "ok" if not rows else "MISMATCH"})
    return committed, rows


def find_table(paper: Path, generated_name: str, label: str) -> Path | None:
    """The generated table the manuscript inputs, else the file that holds the labelled table."""
    if (paper / "updated_tables" / generated_name).is_file():
        return paper / "updated_tables" / generated_name
    for path in sorted(paper.glob("*.tex")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if label in text and "\\begin{tabular" in text:
            return path
    return None


def assay_step(root: Path, paper: Path, tmp: Path) -> list[dict]:
    coverage = find_table(paper, "assay_coverage_table.tex", "tab:sample_coverage")
    missing = find_table(paper, "missingness_table.tex", "tab:missingness")
    cmd = [sys.executable, str(root / "scripts/manuscript/generate_assay_tables.py"), "--root", str(root),
           "--out-dir", str(tmp / "updated_tables"), "--json", str(tmp / "assay_tables.json")]
    if coverage:
        cmd += ["--compare-coverage", str(coverage)]
    if missing:
        cmd += ["--compare-missingness", str(missing)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    rows = []
    for label, path in (("assay coverage table (tab:sample_coverage)", coverage),
                        ("16S outcome table (tab:missingness)", missing)):
        rows.append({"check": label, "manuscript": "", "package": "generate_assay_tables.py",
                     "where": str(path.relative_to(paper.parent)) if path else "",
                     "status": "not found" if path is None else "pending"})
    report = json.loads((tmp / "assay_tables.json").read_text()) if (tmp / "assay_tables.json").exists() else {}
    bad = report.get("mismatches", [])
    for row, key in zip(rows, ("coverage", "missingness")):
        if row["status"] == "pending":
            mine = [b for b in bad if b.startswith(key)]
            row["status"] = "ok" if (proc.returncode == 0 or not mine) else "MISMATCH"
            row["manuscript"] = "; ".join(mine)[:200]
    for name in ("assay_coverage_table.tex", "missingness_table.tex"):
        shipped = paper / "updated_tables" / name
        generated = tmp / "updated_tables" / name
        if shipped.is_file() and generated.is_file():
            rows.append({"check": f"regenerated {name} equals the manuscript copy", "manuscript": "",
                         "package": "", "where": f"updated_tables/{name}",
                         "status": "ok" if shipped.read_bytes() == generated.read_bytes() else "MISMATCH"})
    if proc.returncode not in (0, 1):
        rows.append({"check": "generate_assay_tables.py", "manuscript": "", "package": "",
                     "where": proc.stderr.strip()[-120:], "status": "FAILED"})
    return rows


def overlap_step(root: Path, tmp: Path) -> tuple[dict, list[dict]]:
    out = tmp / "ph_overlap.json"
    proc = subprocess.run([sys.executable, str(root / "scripts/metadata/ph_profile_overlap.py"),
                           "--root", str(root), "--json", str(out)], capture_output=True, text=True)
    if proc.returncode != 0:
        return {}, [{"check": "ph_profile_overlap.py", "manuscript": "", "package": "",
                     "where": proc.stderr.strip()[-120:], "status": "FAILED"}]
    data = json.loads(out.read_text())
    total = data["totals"]
    return data, [{"check": "ph_profile_overlap.py", "manuscript": "",
                   "package": (f"{total['ph_on_profiled_specimen_after']} of {data['ph_values']} pH values on a "
                               f"profiled specimen (workbook link: {total['ph_on_profiled_specimen_before']})"),
                   "where": "metadata/ph/ph_accepted_measurements.tsv", "status": "ok"}]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--paper-dir", type=Path, default=None,
                        help="manuscript folder (default: <root>/paper)")
    parser.add_argument("--tsv", type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--no-recount", action="store_true",
                        help="use the committed descriptor_numbers.json without rerunning run_all.py")
    args = parser.parse_args()
    root = args.root.resolve()
    paper = (args.paper_dir or root / "paper").resolve()

    with tempfile.TemporaryDirectory(prefix="numbers-", dir=os.environ.get("TMPDIR") or None) as name:
        tmp = Path(name)
        descriptor, rows = descriptor_step(root, tmp, not args.no_recount)
        rows += assay_step(root, paper, tmp)
        overlap, overlap_rows = overlap_step(root, tmp)
        rows += overlap_rows
        values = package_values(root, descriptor, overlap)
        tex = sorted(paper.glob("*.tex")) + sorted(paper.glob("updated_tables/*.tex"))
        prose = [Prose(p, str(p.relative_to(paper))) for p in tex]
        rows += locate(prose, values)

    def fmt(value: Any) -> str:
        return f"{value:g}" if isinstance(value, float) else str(value)

    width = max(len(r["check"]) for r in rows)
    print(f"{'check':<{width}}  {'manuscript':>14}  {'package':>14}  {'file:line':<28}  status")
    for r in rows:
        print(f"{r['check']:<{width}}  {fmt(r['manuscript']):>14}  {fmt(r['package']):>14}  "
              f"{r['where']:<28}  {r['status']}")
    counts = Counter(r["status"].split(" ")[0] for r in rows)
    print("summary:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())), f"(paper: {paper})")
    if args.tsv:
        with args.tsv.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["check", "manuscript", "package", "where", "status"],
                                    delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    if args.json:
        args.json.write_text(json.dumps({"paper_dir": str(paper), "summary": counts, "rows": rows},
                                        indent=1, default=str) + "\n")
    failed = [r for r in rows if r["status"] in ("MISMATCH", "FAILED") or r["status"].startswith("NO PACKAGE")]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

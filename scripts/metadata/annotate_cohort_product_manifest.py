#!/usr/bin/env python3
"""Post-process metadata/cohorts/cohort_product_manifest.json (revision of 2 Dec 2026).

scripts/release/build_cohort_product_manifest.py calls annotate_manifest() after
every rebuild; run this script alone only to re-annotate the manifest on disk
(for example with --manuscripts). It
1. registers the gene-level protein crosswalk EQ-PROT-CROSSWALK-v1.0.0 (executed
   23 Nov 2026) as a product, with counts read from
   metadata/cohorts/source/protein_crosswalk/, and marks the former open item
   UNRESOLVED-PROT-CALLER-RECONCILIATION as resolved;
2. moves internal storage URIs (ibex://, shaheen://, cluster paths) of every
   product into a field `internal_location` and adds `public_location`;
3. with --manuscripts, records per product a `used_by` map {paper: evidence}
   where the evidence is the first manuscript line matching a product-specific
   pattern (file name and line number). Without --manuscripts an existing
   `used_by` map is kept.

The fields checked by validate_cohort_joins_and_counts (counts, the
sequence_equivalence_* flags, used_by_papers) are not changed.

Usage (repository root):
    python scripts/metadata/annotate_cohort_product_manifest.py \
        [--manuscripts papers.json]   # {"data": [tex, ...], "ecology": [...], ...}
Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = "metadata/cohorts/cohort_product_manifest.json"
XWALK_DIR = "metadata/cohorts/source/protein_crosswalk"
# Provenance record, not a default input: where the full per-gene crosswalk table was
# written when the crosswalk was executed. It is stored under internal_location.
XWALK_INTERNAL = "shaheen:///project/k10018/empty-quarter/data/catalog/gene-crosswalk-20261123/"
PUBLIC_PENDING = "genome archive deposit (DOI pending)"
INTERNAL_RE = re.compile(r"^(ibex|shaheen)://|^/(ibex|project|scratch)/")

# product -> paper -> regex that must match a manuscript line to establish use
USE_RULES: dict[str, dict[str, str]] = {
    "EQ-MAG-REFINED-v1.0.0": {
        "data": r"5,438", "ecology": r"5,438\$? species", "proteome": r"5,438 species genomes",
        "virome": r"5,438 cellular species", "twin": r"5,438 species"},
    "EQ-COVERM-REL-ABUND-v1.0.0": {
        "data": r"CoverM v0\.7\.0", "ecology": r"CoverM v0\.7\.0", "proteome": r"CoverM v0\.7\.0"},
    "EQ-COVERM-REFINED-v1.0.0": {"data": r"CoverM v0\.6\.1"},
    "EQ-PROT-BAKTA-v1.0.0": {
        "data": r"Bakta v1\.12", "ecology": r"companion eggNOG-mapper v2\.1\.13",
        "proteome": r"public genome release \(Bakta\)"},
    "EQ-PROT-PYRODIGAL-REP-v1.0.0": {
        "data": r"20,451,986 Pyrodigal", "ecology": r"Pyrodigal v3\.7\.1",
        "proteome": r"gene-level crosswalk of the data paper"},
    "EQ-PROT-CROSSWALK-v1.0.0": {
        "data": r"EQ-PROT-CROSSWALK-v1\.0\.0", "proteome": r"gene-level crosswalk"},
    "EQ-KG-ASSERTED-v3.0.1": {"data": r"knowledge graph", "ecology": r"zenodo\.23134168"},
    "EQ-PH-SHARED-v1.0.1": {"data": r"CaCl", "ecology": r"CaCl"},
    "EQ-XRF-CANONICAL-v1.0.0": {"data": r"XRF", "ecology": r"XRF"},
    "EQ-COVERM-LEGACY-991-v0": {"data": r"991"},
    "EQ-COVERM-ARCHAEA-COMP-v1.0.0": {"data": r"competitive", "proteome": r"competitive"},
    "EQ-TAX-LEGACY-ANALYTICAL-v0": {"data": r"taxonomy snapshot|EQ-TAX-LEGACY"},
    "EQ-KO-LEGACY-ANALYTICAL-v0": {"data": r"EQ-KO-LEGACY|rep\\_ko|legacy KO"},
    "EQ-MICROTRAIT-REP-v1.0.0": {"data": r"microTrait", "ecology": r"microTrait",
                                 "proteome": r"microTrait"},
}
PUBLIC = {
    "EQ-KG-ASSERTED-v3.0.1": "Zenodo, doi:10.5281/zenodo.23134168",
    "EQ-PH-SHARED-v1.0.1": "this repository, metadata/ph/ and metadata/samples/ph/",
    "EQ-XRF-CANONICAL-v1.0.0": "this repository, metadata/geochemistry/ and metadata/xrf/",
    "EQ-TAX-LEGACY-ANALYTICAL-v0": "this repository, metadata/cohorts/",
    "EQ-COVERM-ARCHAEA-COMP-v1.0.0": "this repository (summary table only)",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def crosswalk_product(root: Path) -> tuple[dict, dict]:
    d = root / XWALK_DIR
    text = (d / "crosswalk_summary.txt").read_text()
    head = dict(re.findall(r"([A-Za-z][A-Za-z ]+?) (\d+)(?:;|$)", text.splitlines()[0]))
    classes = {}
    for line in text.splitlines()[2:]:
        cls, egg, genes, share, _ = line.split("\t")
        classes.setdefault(cls, 0)
        classes[cls] += int(genes)
    genes = int(head["Pyrodigal genes"])
    assert sum(classes.values()) == genes, "class counts do not add up"
    product = {
        "version_id": "EQ-PROT-CROSSWALK-v1.0.0",
        "product_family": "protein_crosswalk",
        "relates": ["EQ-PROT-PYRODIGAL-REP-v1.0.0", "EQ-PROT-BAKTA-v1.0.0"],
        "source_genomes": int(head["genomes"]),
        "pyrodigal_genes": genes,
        "bakta_cds": int(head["Bakta CDS"]),
        "bakta_cds_matched_to_pyrodigal_gene": int(head["Bakta CDS matched to a Pyrodigal gene"]),
        "eggnog_records": int(head["eggNOG records"]),
        "genes_by_match_class": classes,
        "match_class_definitions": ("exact: same contig, strand, start and end; same_stop: same contig, "
                                    "strand and stop position, different start; overlap: no shared stop, at "
                                    "least half of the gene overlaps a Bakta CDS; none: no counterpart"),
        "summary_path": f"{XWALK_DIR}/crosswalk_summary.txt",
        "summary_sha256": sha256(d / "crosswalk_summary.txt"),
        "per_genome_table_path": f"{XWALK_DIR}/crosswalk_by_genome.tsv",
        "per_genome_table_sha256": sha256(d / "crosswalk_by_genome.tsv"),
        "script_path": f"{XWALK_DIR}/xwalk.py",
        "script_sha256": sha256(d / "xwalk.py"),
        "executed_on": "2026-11-23",
        "verification_status": "EXECUTED_SUMMARY_LOCAL_FULL_TABLE_REMOTE",
        "used_by_papers": ["data", "proteome"],
    }
    resolved = {
        "id": "UNRESOLVED-PROT-CALLER-RECONCILIATION",
        "status": "RESOLVED_CROSSWALK_EXECUTED",
        "description": (
            f"Gene-level crosswalk EQ-PROT-CROSSWALK-v1.0.0 executed on 23 Nov 2026 between the "
            f"{genes:,} Pyrodigal genes (EQ-PROT-PYRODIGAL-REP-v1.0.0) and the {int(head['Bakta CDS']):,} "
            f"Bakta coding sequences of EQ-PROT-BAKTA-v1.0.0 on the {int(head['genomes']):,} representatives: "
            f"exact {classes['exact']:,}, same stop {classes['same_stop']:,}, overlap {classes['overlap']:,}, "
            f"no counterpart {classes['none']:,}. The two products are not sequence-equivalent and remain "
            f"separate; the crosswalk transfers Bakta/eggNOG annotation to matched Pyrodigal genes."),
    }
    return product, resolved


def find_use(patterns: dict[str, str], papers: dict[str, list[str]]) -> dict[str, str]:
    out = {}
    for paper, rx in patterns.items():
        for f in papers.get(paper, []):
            lines = Path(f).read_text(encoding="utf-8", errors="replace").splitlines()
            hit = next((i for i, line in enumerate(lines, 1) if re.search(rx, line)), None)
            if hit:
                out[paper] = f"{Path(f).name}:{hit}"
                break
    return out


def annotate_manifest(m: dict, root: Path, papers: dict[str, list[str]] | None = None) -> dict:
    """Apply steps 1-3 of the module docstring to manifest `m` in place and return it.

    Called by scripts/release/build_cohort_product_manifest.py after every rebuild,
    and by main() below for a manifest already on disk.
    """
    product, resolved = crosswalk_product(root)
    m["products"]["EQ-PROT-CROSSWALK-v1.0.0"] = {**m["products"].get("EQ-PROT-CROSSWALK-v1.0.0", {}), **product}
    m["unresolved_and_pending_items"] = [resolved if i["id"] == resolved["id"] else i
                                         for i in m["unresolved_and_pending_items"]]
    for pid in ("EQ-PROT-PYRODIGAL-REP-v1.0.0", "EQ-PROT-BAKTA-v1.0.0"):
        m["products"][pid]["gene_level_crosswalk"] = "EQ-PROT-CROSSWALK-v1.0.0"

    for pid, prod in m["products"].items():
        internal = dict(prod.get("internal_location", {}))
        for key in [k for k, v in prod.items() if isinstance(v, str) and INTERNAL_RE.search(v)]:
            internal[key] = prod.pop(key)
        if pid == "EQ-PROT-CROSSWALK-v1.0.0":
            internal.setdefault("full_per_gene_table", XWALK_INTERNAL)
        if internal:
            prod["internal_location"] = dict(sorted(internal.items()))
        prod["public_location"] = PUBLIC.get(pid, PUBLIC_PENDING)
        if papers is not None:
            prod["used_by"] = find_use(USE_RULES.get(pid, {}), papers)
            prod["used_by_note"] = ("paper: manuscript file and line of the first sentence that uses the product; "
                                    "papers not listed do not cite this product in the manuscript files checked")
        m["products"][pid] = dict(sorted(prod.items()))
    m["products"] = dict(sorted(m["products"].items()))
    return m


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--manuscripts", type=Path, help="JSON {paper: [tex files]}")
    a = p.parse_args()
    path = a.root / MANIFEST
    m = json.loads(path.read_text(encoding="utf-8"))
    papers = json.loads(a.manuscripts.read_text()) if a.manuscripts else None
    annotate_manifest(m, a.root, papers)
    path.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({pid: {"used_by": pr.get("used_by"), "public_location": pr["public_location"],
                            "internal_location": pr.get("internal_location")}
                      for pid, pr in m["products"].items()}, indent=1))


if __name__ == "__main__":
    main()

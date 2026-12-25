"""Tests of the genome bridge module (release/genome-bridge, version 1.1.0).

Fast by default (seconds): the module is regenerated in memory from the package tables and compared byte
for byte with the released file, and the entity counts are checked. The competency queries in
sparql/genome_bridge/ then run with rdflib over a slice of the module (built by the same generator from the
tables restricted to a few libraries: all Trip 2 libraries, 10Dr2 and the first alkaline, profiled ones) plus a
small cached KG v3.0.1 extract (tests/fixtures/genome_bridge/). Every graph answer is compared with an answer
computed from the same tables by a separate stdlib join on names.

Full mode (GENOME_BRIDGE_FULL=1; run on the cluster, minutes) uses all 551 libraries. GENOME_BRIDGE_DETECTION
points to the long relative-abundance table (sample, genome, relative_abundance_fraction) for the
detection-dependent query CQ-C; without it, the 10Dr2 rows in the fixture are used. With
GENOME_BRIDGE_EXPECTED_OUT=DIR the graph answers are also written there as TSV.
"""
from __future__ import annotations

import collections
import csv
import gzip
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path

import pytest
import rdflib
import rdflib.plugins.sparql.algebra as sparql_algebra

# The queries are written in join order. rdflib's own reordering groups all patterns with the same number
# of unbound variables, which turns them into cross products on a graph of millions of triples; keep the
# written order instead (Virtuoso and Jena plan the queries themselves).
sparql_algebra.reorderTriples = lambda triples: list(triples)

REPO = Path(__file__).resolve().parents[1]
FIX = REPO / "tests" / "fixtures" / "genome_bridge"
RQ = REPO / "sparql" / "genome_bridge"
REL = REPO / "release" / "genome-bridge"
MG = REPO / "metadata" / "metagenome" / "canonical"
FULL_DETECTION = os.environ.get("GENOME_BRIDGE_DETECTION")
EXPECTED_OUT = os.environ.get("GENOME_BRIDGE_EXPECTED_OUT")
FULL = os.environ.get("GENOME_BRIDGE_FULL") == "1"


def tsv(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


@pytest.fixture(scope="module")
def gb():
    spec = importlib.util.spec_from_file_location("gb", REPO / "scripts" / "rdf" / "generate_genome_bridge.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def full(gb):
    tables = gb.load_tables(REPO)
    spec, ext = gb.specimen_and_extract_iris(REPO / "ontology/rubalkhali_samples.owl", REPO / "ontology/rubalkhali_dna.owl")
    T, _D, report = gb.build(tables, spec, ext, None)
    return tables, spec, ext, T, report


def detection_rows():
    return tsv(FULL_DETECTION) if FULL_DETECTION else tsv(FIX / "detection_10Dr2.tsv.gz")


@pytest.fixture(scope="module")
def slice_libs(full):
    tables = full[0]
    if FULL:
        return {r["sample"] for r in tables["libraries"]}
    trip2 = {r["sample"] for r in tables["libraries"] if r["trip"] == "2"}
    with_genomes = {r["sample"] for r in tables["reps"]}
    return trip2 | {"10Dr2"} | set(sorted(alkaline_profiled_specimens(8.0) & with_genomes)[:4])


@pytest.fixture(scope="module")
def built(gb, full, slice_libs):
    tables, spec, ext, _T, _r = full
    sub = dict(tables)
    sub["libraries"] = [r for r in tables["libraries"] if r["sample"] in slice_libs]
    sub["reps"] = [r for r in tables["reps"] if r["sample"] in slice_libs]
    T, D, report = gb.build(sub, spec, ext, detection_rows())
    return gb, sub, T, D, report


def to_graph(gb, *triple_lists, extra_nt=None):
    g = rdflib.Graph()
    for T in triple_lists:
        nt = "\n".join(f"<{s}> <{p}> {o if isinstance(o, gb.Lit) else '<' + o + '>'} ." for s, p, o in T)
        g.parse(data=nt, format="nt")
    if extra_nt:
        with gzip.open(extra_nt, "rt") as fh:
            # the extract is of KG v3.0.1; since 3.1.0 the pH quality is PATO_0001842, and KG 3.3.0 types the 16S
            # runs RAK_0000080 (docs/KG_V3_3_0_CORRECTIONS.md)
            g.parse(data="".join(l for l in fh if not l.startswith("#")).replace("RAK_0000071>", "RAK_0000080>")
                    .replace("PATO_PATO_0001842>", "PATO_0001842>"), format="nt")
    return g


@pytest.fixture(scope="module")
def graph(built):
    gb, _tables, T, D, _r = built
    return to_graph(gb, T, D, extra_nt=FIX / "kg301_extract.nt.gz")


def run(graph, name, threshold=None):
    text = (RQ / name).read_text()
    if threshold is not None:
        assert "FILTER(?ph > 8.5)" in text
        text = text.replace("FILTER(?ph > 8.5)", f"FILTER(?ph > {threshold})")
        name = name.replace(".rq", f"_ph_gt_{threshold}.rq")
    res = graph.query(text)
    rows = [{str(k): (None if v is None else str(v)) for k, v in zip(res.vars, row)} for row in res]
    if EXPECTED_OUT:
        out = Path(EXPECTED_OUT)
        out.mkdir(parents=True, exist_ok=True)
        with open(out / name.replace(".rq", ".tsv"), "w", newline="") as fh:
            w = csv.writer(fh, delimiter="\t", lineterminator="\n")
            w.writerow([str(v) for v in res.vars])
            w.writerows([[r[str(v)] for v in res.vars] for r in rows])
    return rows


# ------------------------------------------------------------------ counts and file identity
def test_counts(full):
    r = full[4]
    assert r["libraries"] == 551
    assert r["runs"] == 554
    assert r["assemblies"] == 549
    assert r["genomes"] == 5438
    assert (r["genomes_domain_Bacteria"], r["genomes_domain_Archaea"]) == (4847, 591)
    assert (r["genomes_gunc_pass"], r["genomes_gunc_flagged"], r["genomes_gunc_unscored"]) == (4319, 837, 282)
    assert r["genomes_mimag_high"] == 126
    assert r["libraries_input_dna_extract"] + r["libraries_input_specimen"] == 551


def test_released_module_is_reproduced(gb):
    released = json.loads((REL / "generation_report.json").read_text())
    data = (REL / released["module_file"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == released["module_sha256"]
    terms = gb.parse_terms_ttl(REPO / "ontology-src/genome_bridge_terms.ttl")
    tables = gb.load_tables(REPO)
    spec, ext = gb.specimen_and_extract_iris(REPO / "ontology/rubalkhali_samples.owl", REPO / "ontology/rubalkhali_dna.owl")
    T0, _D0, _ = gb.build(tables, spec, ext, None)
    text, n = gb.render_module(terms, T0)
    # KG 3.3.0 corrects the parent and definition of the three run classes; nothing else may differ from 1.1.0
    assert text.count("rdfs:subClassOf rak:0000079 ;") == 3 and text.count("A bioinformatic workflow run that ") == 6
    text = text.replace("rdfs:subClassOf rak:0000079 ;", "rdfs:subClassOf rak:0000070 ;")
    text = text.replace("A bioinformatic workflow run that ", "A bioinformatic workflow that ")
    assert text.encode() == data
    assert n == released["module_triples"]


def test_no_specimen_iri_is_minted(gb, full):
    """Every specimen the module refers to is an existing KG v3.0.1 specimen IRI, never a new one."""
    T = full[3]
    minted = {s for s, _p, _o in T}
    with gzip.open(FIX / "kg301_extract.nt.gz", "rt") as fh:
        existing = {l.split()[0][1:-1] for l in fh if "elements/1.1/identifier" in l}
    linked = {o for _s, p, o in T if p == gb.DERIVED_FROM and o.startswith(gb.RAK + "6")}
    assert len(linked) == 551 and linked <= existing and not (linked & minted)


def test_new_identifiers_stay_in_their_ranges(gb, full, built):
    T, D = full[3], built[3]
    pat = re.compile(r"^RAK_(0000(6\d\d)|2000(1\d\d)|P5[1-5]\d{4}|65\d{5}|78[1-6]\d{4}|4[6]\d{5}|5[6]\d{5}|"
                     r"L500\d{3}|D[56]00\d{3}|E500001|G[VQ]\d{8})$")
    subjects = {s for s, _p, _o in T + D if s.startswith(gb.RAK)}
    bad = sorted(s for s in subjects if not pat.match(s[len(gb.KB):]))
    assert not bad, bad[:5]


# ------------------------------------------------------------------ table-side answers (stdlib only)
def table_cq_a(detection_rows, specimen="10Dr2"):
    amp = sorted(r["run"] for r in tsv(REPO / "metadata/amplicon/combined_samplesheet_accessions.tsv")
                 if r["source_sample_name"] == specimen)
    lib = next(r for r in tsv(MG / "library_metadata.tsv") if r["sample"] == specimen)
    det = [r for r in detection_rows if r["sample"] == specimen]
    top = max(det, key=lambda r: float(r["relative_abundance_fraction"]))
    rep = next(r for r in tsv(MG / "refined_representatives.tsv") if r["mag"] == top["genome"])
    ena = next(r for r in tsv(MG / "ena_genome_accessions.tsv") if r["genome"] == top["genome"])
    gunc = next(r for r in tsv(MG / "genome_quality_flags.tsv") if r["mag"] == top["genome"])
    return {"amplicon_run": amp, "shotgun_run": lib["run_accession"].split(";"), "assembly": lib["assembly_accession"],
            "genome": top["genome"], "relative_abundance": float(top["relative_abundance_fraction"]),
            "lineage": rep["gtdb_r232_classification"], "completeness": float(rep["Completeness"]),
            "contamination": float(rep["Contamination"]), "chimerism": gunc["gunc_status"],
            "genome_accession": ena["gca_accession"]}


def table_cq_b(keep):
    libs = {r["sample"]: r for r in tsv(MG / "library_metadata.tsv") if r["sample"] in keep}
    flags = {r["mag"]: r for r in tsv(MG / "genome_quality_flags.tsv")}
    n = collections.Counter()
    for g in tsv(MG / "refined_representatives.tsv"):
        if g["sample"] not in libs:
            continue
        lib = libs[g["sample"]]
        if (lib["compartment"] == "Rhizosphere" and flags[g["mag"]]["gunc_status"] == "pass"
                and float(g["Completeness"]) >= 90 and float(g["Contamination"]) < 5):
            n[int(lib["trip"])] += 1
    return dict(n)


def alkaline_profiled_specimens(threshold=8.5):
    ph = {r["sample_id"] for r in tsv(REPO / "metadata/ph/ph_accepted_measurements.tsv")
          if r["disposition"] == "ADMITTED_MEASUREMENT" and float(r["ph_value"]) > threshold}
    profiled = {r["profile"].split("_")[-1] for r in tsv(REPO / "evidence/contaminant-screen/removal_fraction_by_sample.tsv")
                if r["role"] == "biological" and float(r["total_reads"]) > 0}
    libs = {r["sample"] for r in tsv(MG / "library_metadata.tsv")}
    return ph & profiled & libs


def table_cq_c(detection_rows, libs, threshold=8.5):
    keep = alkaline_profiled_specimens(threshold) & libs
    return sorted({r["genome"] for r in detection_rows if r["sample"] in keep and float(r["relative_abundance_fraction"]) > 0})


def table_cq_c_reduced(libs, threshold=8.5):
    keep = alkaline_profiled_specimens(threshold) & libs
    return sorted({g["mag"] for g in tsv(MG / "refined_representatives.tsv") if g["sample"] in keep})


# ------------------------------------------------------------------ competency queries
@pytest.mark.skipif(not FULL, reason="full mode only (GENOME_BRIDGE_FULL=1)")
def test_counts_query(graph):
    got = {r["what"]: int(r["n"]) for r in run(graph, "counts.rq")}
    assert got["shotgun libraries"] == 551 and got["shotgun runs"] == 554
    assert got["primary assemblies"] == 549 and got["representative genomes"] == 5438
    assert (got["bacterial genomes"], got["archaeal genomes"]) == (4847, 591)
    assert (got["chimerism screen pass"], got["chimerism screen flagged"], got["chimerism screen unscored"]) == (4319, 837, 282)
    assert got["MIMAG high-quality genomes"] == 126


def test_cq_a_worked_example(graph):
    want = table_cq_a(detection_rows())
    rows = run(graph, "cq_a_specimen_to_genome.rq")
    assert len(rows) == 1, rows
    r = rows[0]
    assert [r["amplicon_run"]] == want["amplicon_run"] == ["ERR16062320"]
    assert [r["shotgun_run"]] == want["shotgun_run"] == ["ERR17796560"]
    assert r["assembly"] == want["assembly"] == "ERZ30552869"
    assert r["genome"] == want["genome"] == "10Dr2__single_SemiBin_6"
    assert r["genome_accession"] == want["genome_accession"] == "GCA_990080536"
    assert round(float(r["completeness"]), 1) == round(want["completeness"], 1) == 97.1
    assert round(float(r["contamination"]), 1) == round(want["contamination"], 1) == 3.4
    assert r["lineage"] == want["lineage"] and "f__Micromonosporaceae;g__;s__" in r["lineage"]
    assert r["chimerism"] == want["chimerism"] == "pass"
    assert float(r["relative_abundance"]) == pytest.approx(want["relative_abundance"])


def test_cq_b_root_adjacent_by_campaign(graph, slice_libs):
    want = table_cq_b(slice_libs)
    rows = run(graph, "cq_b_root_adjacent_quality_by_campaign.rq")
    got = {int(re.match(r"Trip(\d)", r["campaign"]).group(1)): int(r["genomes"]) for r in rows}
    assert got == want
    assert sum(got.values()) > 0 or not FULL


# At pH > 8.5 the answer is empty by graph and by table: the three admitted values above 8.5 belong to
# F60Sr1 and to the Trip 4 replicate-2 tubes S58Sr2 and S60PRr2, none of which has a shotgun library.
# The same queries are therefore also run at pH > 8.0 so that the join is exercised.
@pytest.mark.parametrize("threshold", [8.5, 8.0])
def test_cq_c_reduced(graph, slice_libs, threshold):
    want = table_cq_c_reduced(slice_libs, threshold)
    got = [r["genome"] for r in run(graph, "cq_c_reduced_assembled_from_alkaline_profiled_specimens.rq",
                                    None if threshold == 8.5 else threshold)]
    assert got == want
    assert len(got) == 0 if threshold == 8.5 else len(got) > 0


@pytest.mark.parametrize("threshold", [8.5, 8.0])
def test_cq_c_detected(graph, slice_libs, threshold):
    det = detection_rows()
    want = table_cq_c(det, slice_libs & {r["sample"] for r in det}, threshold)
    got = [r["genome"] for r in run(graph, "cq_c_detected_in_alkaline_profiled_specimens.rq",
                                    None if threshold == 8.5 else threshold)]
    assert got == want
    if threshold == 8.5:
        assert got == []
    elif FULL and FULL_DETECTION:
        assert len(got) > 0

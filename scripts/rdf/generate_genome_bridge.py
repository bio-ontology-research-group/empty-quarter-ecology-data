#!/usr/bin/env python3
"""Generate the genome bridge module (version 1.0.0): shotgun libraries, runs, primary assemblies and
the 5,438 representative genomes of the Rub' al-Khali resource, linked to the specimen and DNA extract
individuals of KG v3.0.1. The module is supplementary: it is NOT part of the archived KG v3.0.1.

Inputs (released package tables only; paths relative to the repository root):
  metadata/metagenome/canonical/library_metadata.tsv        551 libraries, runs, BioSamples, assemblies
  metadata/cohorts/shotgun_cohort_accounting.tsv            kits, platforms, post-QC reads, cohort flags
  evidence/mag-catalogue-20261024/source/ena_deposit/wgs_runs.tsv        instrument, flow cell, lanes per run
  evidence/mag-catalogue-20261024/source/ena_deposit/wgs_assemblies.tsv  contigs and length per assembly
  metadata/metagenome/canonical/refined_representatives.tsv  source library, strategy, CheckM2, GTDB R232
  metadata/metagenome/canonical/genome_quality_flags.tsv     GUNC status, probable laboratory contaminant
  metadata/metagenome/canonical/ena_genome_accessions.tsv    MIMAG tier, GCA or binned-metagenome accession
  metadata/metagenome/canonical/genome_manifest.tsv          contig count and length of each genome FASTA
  ontology/rubalkhali_samples.owl, ontology/rubalkhali_dna.owl  KG v3.0.1 modules (byte-identical to the
                                                             release, see evidence/kg-v3.0.1/input-modules-manifest.json):
                                                             specimen and DNA extract IRIs; no new specimen IRI is minted
  ontology-src/genome_bridge_terms.ttl                       the new terms (copied into the module)
Optional:
  --detection PATH   long table (sample, genome, relative_abundance_fraction; gzip allowed) of the CoverM 0.7.0
                     relative-abundance product EQ-COVERM-REL-ABUND-v1.0.0. It is not in the package; when given,
                     detections of the 551 study libraries are written to a separate file (--detection-out).

Output is deterministic (sorted subjects and statements, fixed identifier assignment by sorted names).

usage: generate_genome_bridge.py [--repo DIR] [--out-dir DIR] [--detection PATH --detection-out FILE]
"""
from __future__ import annotations

import argparse
import collections
import csv
import gzip
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

VERSION = "1.0.0"
MODULE_FILE = f"rubalkhali_genome_bridge_v{VERSION}.ttl"

KB = "https://rubalkhali.science/kb/"
RAK = KB + "RAK_"
SIO = "http://semanticscience.org/resource/SIO_"
OBO = "http://purl.obolibrary.org/obo/"
RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"
XSD = "http://www.w3.org/2001/XMLSchema#"
DCE = "http://purl.org/dc/elements/1.1/"
RDFXML = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"

PREFIXES = [
    ("rak", RAK), ("rak_kb", KB), ("sio", SIO), ("obo", OBO), ("rdf", "http://www.w3.org/1999/02/22-rdf-syntax-ns#"),
    ("rdfs", RDFS), ("owl", OWL), ("xsd", XSD), ("dc", DCE), ("skos", "http://www.w3.org/2004/02/skos/core#"),
    ("edam", "http://edamontology.org/"), ("dcterms", "http://purl.org/dc/terms/"),
]

# KG v3.0.1 terms reused
C_FASTQ, C_LIBPREP, C_SEQ = RAK + "0000063", RAK + "0000065", RAK + "0000066"
P_REL_VALUE, P_LINEAGE = RAK + "2000020", RAK + "2000025"
# new terms (ontology-src/genome_bridge_terms.ttl)
C_LIB, C_ASM, C_ASMPROC, C_BINPROC, C_MAG = (RAK + f"0000{n}" for n in (600, 601, 602, 603, 604))
C_COMPL_Q, C_CONT_Q, C_COMPL_V, C_CONT_V = (RAK + f"0000{n}" for n in (605, 606, 607, 608))
C_MAPPROC, C_DETDS, C_DET_Q, C_DET_V, C_COHORT, C_CATALOGUE = (RAK + f"0000{n}" for n in (609, 610, 611, 612, 613, 614))
(P_KIT, P_INSTR, P_FLOWCELL, P_ACC, P_COMPL, P_CONT, P_NCONTIG, P_LENGTH, P_MIMAG, P_GUNC, P_REFINED,
 P_STRATEGY, P_LABCONT, P_LOWRANK, P_LOWTAXON, P_POSTQC, P_LANE) = (RAK + f"2000{n}" for n in range(100, 117))

HAS_INPUT, HAS_OUTPUT, IS_PART_OF, SPECIFIED_BY = SIO + "000230", SIO + "000229", SIO + "000068", SIO + "000339"
HAS_MEMBER, DERIVED_FROM, HAS_ATTR, ATTR_OF = SIO + "000059", SIO + "000244", SIO + "000008", SIO + "000011"
MV_OF, HAS_MV, HAS_UNIT = SIO + "000215", SIO + "000216", SIO + "000221"
UO_PERCENT = OBO + "UO_0000187"
LABEL, SEEALSO, DC_ID = RDFS + "label", RDFS + "seeAlso", DCE + "identifier"

RANKS = ["domain", "phylum", "class", "order", "family", "genus", "species"]
COHORTS = [  # (column, number, label)
    (None, 1, "all 551 read-bearing shotgun libraries of the study"),
    ("in_550_nonzero_mapped", 2, "550 libraries with non-zero genome mapping"),
    ("in_546_core_transect", 3, "546 core-transect libraries"),
    ("in_545_read_depth_model", 4, "545 core-transect libraries in the read-depth model"),
    ("in_442_amplicon_matched", 5, "442 core-transect libraries with a matched amplicon profile"),
    ("in_441_matched_read_depth_model", 6, "441 amplicon-matched libraries in the read-depth model"),
    ("in_150_legacy_coverm", 7, "150 libraries of the legacy CoverM product"),
]
PROTOCOLS = {  # key -> (L number, label, seeAlso or None)
    "prep_NEBNext Ultra II": (500001, "Shotgun library preparation with NEBNext Ultra II DNA Library Prep Kit (NEB)", None),
    "prep_QIAseq FX": (500002, "Shotgun library preparation with QIAseq FX DNA Library UDI Kit (QIAGEN)", None),
    "assembly": (500003, "Metagenome assembly with MEGAHIT v1.2.9", None),
    "binning": (500004, "Genome binning with SemiBin2 v2.2.1 (single-sample and self-supervised), DAS Tool v1.1.7 "
                "refinement, CheckM2 v1.1.0 quality, dRep v3.6.2 species dereplication, GTDB-Tk v2.7.2 with GTDB R232 "
                "taxonomy and GUNC v1.1.1 chimerism screen against proGenomes 3", None),
    "mapping": (500005, "Genome relative abundance with CoverM v0.7.0 genome mode (EQ-COVERM-REL-ABUND-v1.0.0)", None),
}
INSTRUMENT_CLASS = {"Illumina NovaSeq 6000": OBO + "OBI_0002630", "Illumina NovaSeq X": OBO + "OBI_0003663"}


# ----------------------------------------------------------------------------- terms
class Lit(str):
    """A literal already in Turtle/N-Triples syntax."""


def iri(x: str) -> str:
    return x


def lit(value, dtype: str | None = None, lang: str | None = None) -> Lit:
    s = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
    if lang:
        return Lit(f'"{s}"@{lang}')
    if dtype:
        return Lit(f'"{s}"^^<{XSD}{dtype}>')
    return Lit(f'"{s}"')


def dbl(x: str) -> Lit:
    return lit(repr(float(x)), "double")


def integer(x) -> Lit:
    return lit(int(x), "integer")


def boolean(x: bool) -> Lit:
    return lit("true" if x else "false", "boolean")


def read_tsv(path: Path) -> list[dict]:
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


# ----------------------------------------------------------------------------- KG v3.0.1 lookups
def specimen_and_extract_iris(samples_owl: Path, dna_owl: Path):
    """Return {specimen identifier: specimen IRI} and {specimen IRI: [extract IRIs]} from the released modules."""
    about = "{%s}about" % RDFXML
    res = "{%s}resource" % RDFXML
    spec = {}
    for _ev, el in ET.iterparse(samples_owl, events=("end",)):
        if el.tag == "{%s}Description" % RDFXML or el.get(about):
            s = el.get(about)
            for ch in el:
                if ch.tag == "{%s}identifier" % DCE and s:
                    if ch.text in spec and spec[ch.text] != s:
                        raise SystemExit(f"specimen identifier {ch.text} has two IRIs")
                    spec[ch.text] = s
            if el.get(about):
                el.clear()
    ext = collections.defaultdict(list)
    for _ev, el in ET.iterparse(dna_owl, events=("end",)):
        s = el.get(about)
        if not s:
            continue
        ins = [ch.get(res) for ch in el if ch.tag == "{http://semanticscience.org/resource/}SIO_000230"]
        outs = [ch.get(res) for ch in el if ch.tag == "{http://semanticscience.org/resource/}SIO_000229"]
        for i in ins:
            ext[i].extend(outs)
        el.clear()
    return spec, ext


def lowest_named(lineage: str):
    parts = lineage.split(";")
    for rank, part in reversed(list(zip(RANKS, parts))):
        name = part.split("__", 1)[1] if "__" in part else part
        if name:
            return rank, name
    return None, None


# ----------------------------------------------------------------------------- build
def load_tables(repo: Path) -> dict:
    mg = repo / "metadata/metagenome/canonical"
    ena = repo / "evidence/mag-catalogue-20261024/source/ena_deposit"
    return {
        "libraries": read_tsv(mg / "library_metadata.tsv"),
        "cohort": read_tsv(repo / "metadata/cohorts/shotgun_cohort_accounting.tsv"),
        "runs": read_tsv(ena / "wgs_runs.tsv"),
        "assemblies": read_tsv(ena / "wgs_assemblies.tsv"),
        "reps": read_tsv(mg / "refined_representatives.tsv"),
        "flags": read_tsv(mg / "genome_quality_flags.tsv"),
        "ena_genomes": read_tsv(mg / "ena_genome_accessions.tsv"),
        "manifest": read_tsv(mg / "genome_manifest.tsv"),
    }


def build(tables: dict, specimens: dict, extracts: dict, detection: list[dict] | None = None):
    """Return (module triples, detection triples, report). Triples are (s, p, o) strings; o is a Lit or an IRI."""
    T = []
    add = lambda s, p, o: T.append((s, p, o))
    report = collections.Counter()

    libs = sorted(tables["libraries"], key=lambda r: r["sample"])
    cohort = {r["sample"]: r for r in tables["cohort"]}
    runs_by_acc = {r["ena_run"]: r for r in tables["runs"]}
    asm_by_sample = {r["sample_id"]: r for r in tables["assemblies"]}
    if len(libs) != len({r["sample"] for r in libs}):
        raise SystemExit("duplicate library sample")

    # static individuals: study, protocols, kits, instruments
    study = RAK + "E500001"
    add(study, RDF_TYPE, SIO + "001066")
    add(study, LABEL, lit("Rub' al Khali shotgun metagenomes, assemblies and genomes (ENA PRJEB125153)"))
    add(study, SEEALSO, "https://identifiers.org/bioproject/PRJEB125153")
    add(study, P_ACC, lit("PRJEB125153"))
    add(study, IS_PART_OF, RAK + "E000010")  # umbrella project of KG v3.0.1
    proto = {}
    for key, (num, label, _see) in PROTOCOLS.items():
        proto[key] = RAK + f"L{num:06d}"
        add(proto[key], RDF_TYPE, SIO + "001043")
        add(proto[key], LABEL, lit(label))
    kits, instruments = {}, {}
    for r in sorted(tables["runs"], key=lambda r: r["ena_run"]):
        if r["library_kit"] not in kits:
            kits[r["library_kit"]] = None
        key = (r["instrument_model"], r["instrument_id"])
        instruments.setdefault(key, None)
    for n, k in enumerate(sorted(kits), start=500001):
        kits[k] = RAK + f"D{n:06d}"
        add(kits[k], RDF_TYPE, SIO + "010462")
        add(kits[k], LABEL, lit(k))
    for n, key in enumerate(sorted(instruments), start=600001):
        instruments[key] = RAK + f"D{n:06d}"
        add(instruments[key], RDF_TYPE, INSTRUMENT_CLASS[key[0]])
        add(instruments[key], RDF_TYPE, SIO + "000956")
        add(instruments[key], LABEL, lit(f"{key[0]} (instrument {key[1]})"))
    cohorts = {}
    for col, num, label in COHORTS:
        c = RAK + f"{7850000 + num}"
        cohorts[col] = c
        add(c, RDF_TYPE, C_COHORT)
        add(c, LABEL, lit(f"Shotgun library cohort: {label}"))

    # libraries, runs, assemblies
    lib_iri, fastq_iris, asm_iri = {}, collections.defaultdict(list), {}
    all_runs = sorted((acc, r["sample"]) for r in libs for acc in r["run_accession"].split(";"))
    fastq_of_run = {acc: RAK + f"{7810001 + i}" for i, (acc, _s) in enumerate(all_runs)}
    seq_of_run = {acc: RAK + f"P{520001 + i}" for i, (acc, _s) in enumerate(all_runs)}
    asm_samples = sorted(r["sample"] for r in libs if r["assembly_accession"])
    asm_iri = {s: RAK + f"{7820001 + i}" for i, s in enumerate(asm_samples)}
    asmproc_iri = {s: RAK + f"P{530001 + i}" for i, s in enumerate(asm_samples)}

    for i, r in enumerate(libs):
        s = r["sample"]
        c = cohort[s]
        L = lib_iri[s] = RAK + f"{6510001 + i}"
        prep = RAK + f"P{510001 + i}"
        spec = specimens.get(s)
        if not spec:
            raise SystemExit(f"library {s}: no specimen IRI in KG v3.0.1")
        ex = extracts.get(spec, [])
        if len(ex) > 1:
            raise SystemExit(f"specimen {s} has {len(ex)} extracts")
        report["libraries_input_dna_extract" if ex else "libraries_input_specimen"] += 1
        kit_name = c["library_prep_kits"]
        add(prep, RDF_TYPE, C_LIBPREP)
        add(prep, LABEL, lit(f"Shotgun library preparation for {s}"))
        add(prep, HAS_INPUT, ex[0] if ex else spec)
        add(prep, HAS_OUTPUT, L)
        add(prep, SPECIFIED_BY, proto["prep_" + kit_name])
        run_rows = [runs_by_acc[a] for a in r["run_accession"].split(";")]
        for kit in sorted({rr["library_kit"] for rr in run_rows}):
            add(prep, P_KIT, kits[kit])
        add(L, RDF_TYPE, C_LIB)
        add(L, LABEL, lit(f"{s}_wgs"))
        add(L, DC_ID, lit(s))
        add(L, DERIVED_FROM, spec)
        add(L, SEEALSO, f"https://identifiers.org/biosample/{r['biosample_accession']}")
        if c["post_qc_reads"]:
            add(L, P_POSTQC, integer(c["post_qc_reads"]))
        else:
            report["libraries_without_post_qc_read_count"] += 1
        for col, _n, _l in COHORTS:
            if col is None or c[col] == "1":
                add(cohorts[col], HAS_MEMBER, L)
        for acc in r["run_accession"].split(";"):
            rr = runs_by_acc[acc]
            if rr["sample_id"] != s:
                raise SystemExit(f"run {acc} belongs to {rr['sample_id']}, library table says {s}")
            seq, fq = seq_of_run[acc], fastq_of_run[acc]
            fastq_iris[s].append(fq)
            add(seq, RDF_TYPE, C_SEQ)
            add(seq, LABEL, lit(f"Shotgun sequencing of {s} ({acc})"))
            add(seq, HAS_INPUT, L)
            add(seq, HAS_OUTPUT, fq)
            add(seq, IS_PART_OF, study)
            add(seq, P_INSTR, instruments[(rr["instrument_model"], rr["instrument_id"])])
            add(seq, P_FLOWCELL, lit(rr["flowcell"]))
            add(seq, P_LANE, lit(rr["lanes"]))
            add(seq, SEEALSO, f"https://www.ebi.ac.uk/ena/browser/view/{rr['ena_experiment']}")
            add(fq, RDF_TYPE, C_FASTQ)
            add(fq, LABEL, lit(f"Shotgun FASTQ dataset for {acc}"))
            add(fq, P_ACC, lit(acc))
            add(fq, SEEALSO, f"https://identifiers.org/insdc.run/{acc}")
            report["runs"] += 1
        if r["assembly_accession"]:
            a = asm_by_sample[s]
            if a["ena_analysis"] != r["assembly_accession"]:
                raise SystemExit(f"assembly accession mismatch for {s}")
            A, AP = asm_iri[s], asmproc_iri[s]
            add(AP, RDF_TYPE, C_ASMPROC)
            add(AP, LABEL, lit(f"Metagenome assembly of {s}"))
            add(AP, SPECIFIED_BY, proto["assembly"])
            for fq in fastq_iris[s]:
                add(AP, HAS_INPUT, fq)
            add(AP, HAS_OUTPUT, A)
            add(A, RDF_TYPE, C_ASM)
            add(A, LABEL, lit(f"Primary metagenome assembly of {s} ({a['ena_analysis']})"))
            add(A, P_ACC, lit(a["ena_analysis"]))
            add(A, SEEALSO, f"https://www.ebi.ac.uk/ena/browser/view/{a['ena_analysis']}")
            add(A, P_NCONTIG, integer(a["n_contigs"]))
            add(A, P_LENGTH, integer(a["total_bp"]))
            report["assemblies"] += 1
        report["libraries"] += 1

    # genomes
    flags = {r["mag"]: r for r in tables["flags"]}
    enag = {r["genome"]: r for r in tables["ena_genomes"]}
    mani = {r["mag"]: r for r in tables["manifest"]}
    reps = sorted(tables["reps"], key=lambda r: r["mag"])
    catalogue = RAK + "7860001"
    add(catalogue, RDF_TYPE, C_CATALOGUE)
    add(catalogue, LABEL, lit("Catalogue of 5,438 species-representative genomes (refined MAG catalogue v1.0.0)"))
    genome_iri = {}
    by_source = collections.defaultdict(list)
    for i, g in enumerate(reps):
        name = g["mag"]
        G = genome_iri[name] = RAK + f"{7830001 + i}"
        by_source[g["sample"]].append(G)
        f, e, m = flags[name], enag[name], mani[name]
        add(catalogue, HAS_MEMBER, G)
        add(G, RDF_TYPE, C_MAG)
        add(G, LABEL, lit(name))
        add(G, DC_ID, lit(name))
        add(G, DERIVED_FROM, asm_iri[g["sample"]])
        add(G, P_STRATEGY, lit(g["strategy"] or "not_recorded"))
        add(G, P_REFINED, boolean(g["refined_sub"] == "1"))
        add(G, P_NCONTIG, integer(m["contigs"]))
        add(G, P_LENGTH, integer(m["bases"]))
        add(G, P_MIMAG, lit(e["mimag_tier"]))
        add(G, P_GUNC, lit(f["gunc_status"]))
        add(G, P_LABCONT, boolean(f["probable_laboratory_contaminant"] == "1"))
        lineage = g["gtdb_r232_classification"]
        add(G, P_LINEAGE, lit(lineage))
        rank, taxon = lowest_named(lineage)
        add(G, P_LOWRANK, lit(rank))
        add(G, P_LOWTAXON, lit(taxon))
        acc = e["gca_accession"] or e["binned_assembly_accession"]
        add(G, P_ACC, lit(acc))
        add(G, SEEALSO, f"https://www.ebi.ac.uk/ena/browser/view/{acc}")
        for kind, qcls, vcls, prop, value, qn, vn in (
            ("completeness", C_COMPL_Q, C_COMPL_V, P_COMPL, g["Completeness"], 5610001, 4610001),
            ("contamination", C_CONT_Q, C_CONT_V, P_CONT, g["Contamination"], 5620001, 4620001),
        ):
            Q, V = RAK + f"{qn + i}", RAK + f"{vn + i}"
            add(G, HAS_ATTR, Q)
            add(Q, RDF_TYPE, qcls)
            add(Q, ATTR_OF, G)
            add(Q, HAS_MV, V)
            add(V, RDF_TYPE, vcls)
            add(V, MV_OF, Q)
            add(V, HAS_UNIT, UO_PERCENT)
            add(V, prop, dbl(value))
        report["genomes"] += 1
        report["genomes_domain_" + lineage.split(";")[0].replace("d__", "")] += 1
        report["genomes_gunc_" + f["gunc_status"]] += 1
        report["genomes_mimag_" + e["mimag_tier"]] += 1
    for k, s in enumerate(sorted(by_source)):
        B = RAK + f"P{540001 + k}"
        add(B, RDF_TYPE, C_BINPROC)
        add(B, LABEL, lit(f"Genome binning of the assembly of {s}"))
        add(B, SPECIFIED_BY, proto["binning"])
        add(B, HAS_INPUT, asm_iri[s])
        for G in by_source[s]:
            add(B, HAS_OUTPUT, G)
        report["binning_processes"] += 1

    # optional detection, written to a separate file
    D = []
    if detection is not None:
        dadd = lambda s, p, o: D.append((s, p, o))
        det = collections.defaultdict(list)
        for row in detection:
            if row["sample"] in lib_iri and float(row["relative_abundance_fraction"]) > 0:
                det[row["sample"]].append(row)
        n = 0
        for k, s in enumerate(sorted(lib_iri)):
            MP, DS = RAK + f"P{550001 + k}", RAK + f"{7840001 + k}"
            dadd(MP, RDF_TYPE, C_MAPPROC)
            dadd(MP, LABEL, lit(f"Genome relative abundance of library {s}"))
            dadd(MP, SPECIFIED_BY, proto["mapping"])
            for fq in fastq_iris[s]:
                dadd(MP, HAS_INPUT, fq)
            dadd(MP, HAS_OUTPUT, DS)
            dadd(DS, RDF_TYPE, C_DETDS)
            dadd(DS, LABEL, lit(f"Genome relative abundance dataset for {s}"))
            for row in sorted(det.get(s, []), key=lambda r: r["genome"]):
                if row["genome"] not in genome_iri:  # only possible when a subset of the tables is built
                    report["detections_skipped_genome_not_in_module"] += 1
                    continue
                n += 1
                V, Q = RAK + f"GV{n:08d}", RAK + f"GQ{n:08d}"
                dadd(DS, HAS_MEMBER, V)
                dadd(V, RDF_TYPE, C_DET_V)
                dadd(V, MV_OF, Q)
                dadd(V, P_REL_VALUE, dbl(row["relative_abundance_fraction"]))
                dadd(Q, RDF_TYPE, C_DET_Q)
                dadd(Q, ATTR_OF, genome_iri[row["genome"]])
                dadd(Q, ATTR_OF, lib_iri[s])
            report["detection_libraries_with_detections" if det.get(s) else "detection_libraries_without_detections"] += 1
        report["detections"] = n
    return T, D, dict(report)


# ----------------------------------------------------------------------------- KG v3.0.1 extract for tests
EXTRACT_QUERY = """PREFIX sio: <http://semanticscience.org/resource/SIO_>
PREFIX rak: <https://rubalkhali.science/kb/RAK_>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dc: <http://purl.org/dc/elements/1.1/>
CONSTRUCT {
  ?sp a ?spt ; dc:identifier ?id ; sio:000244 ?site .
  ?coll sio:000059 ?sp . ?samp sio:000229 ?coll ; sio:000068 ?visit . ?visit sio:000068 ?trip . ?trip rdfs:label ?tripl .
  ?ep sio:000230 ?sp ; sio:000229 ?ex . ?ex a ?ext .
  ?ap a ?apt ; sio:000230 ?ex ; sio:000229 ?al . ?al a ?alt . ?as sio:000230 ?al ; sio:000229 ?af .
  ?af a ?aft ; rdfs:label ?afl ; rdfs:seeAlso ?afs . ?wf a ?wft ; sio:000230 ?af .
  ?q a ?qt ; sio:000011 ?sp ; sio:000216 ?v . ?v sio:000300 ?ph .
} WHERE {
  VALUES ?sp { %s }
  ?sp a ?spt ; dc:identifier ?id ; sio:000244 ?site .
  OPTIONAL { ?coll sio:000059 ?sp . ?samp sio:000229 ?coll ; sio:000068 ?visit . ?visit sio:000068 ?trip . ?trip rdfs:label ?tripl }
  OPTIONAL { ?ep sio:000230 ?sp ; sio:000229 ?ex . ?ex a ?ext . FILTER(?ext = rak:0000040)
    OPTIONAL { ?ap a ?apt ; sio:000230 ?ex ; sio:000229 ?al . FILTER(?apt = rak:0000065) ?al a ?alt .
      ?as sio:000230 ?al ; sio:000229 ?af . ?af a ?aft ; rdfs:label ?afl ; rdfs:seeAlso ?afs . FILTER(?aft = rak:0000063)
      OPTIONAL { ?wf a ?wft ; sio:000230 ?af . FILTER(?wft = rak:0000071) } } }
  OPTIONAL { ?q sio:000011 ?sp ; a ?qt ; sio:000216 ?v . ?v sio:000300 ?ph .
    FILTER(?qt = <http://purl.obolibrary.org/obo/PATO_PATO_0001842>) }
}"""


def fetch_kg_extract(specimen_iris, out: Path, endpoint: str, batch: int = 60):
    """Read-only CONSTRUCT queries against the public endpoint; writes N-Triples (gzip) with a header."""
    import datetime
    import urllib.parse
    import urllib.request
    lines = set()
    iris = sorted(specimen_iris)
    for k in range(0, len(iris), batch):
        q = EXTRACT_QUERY % " ".join(f"<{x}>" for x in iris[k:k + batch])
        data = urllib.parse.urlencode({"query": q}).encode()
        req = urllib.request.Request(endpoint, data=data, headers={"Accept": "application/n-triples"})
        with urllib.request.urlopen(req, timeout=300) as r:
            for line in r.read().decode("utf-8").splitlines():
                if line.strip() and not line.startswith("#"):
                    lines.add(line.strip())
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    head = [f"# KG v3.0.1 extract for the {len(iris)} specimens of the shotgun libraries",
            f"# endpoint: {endpoint}", f"# retrieved_utc: {stamp}",
            f"# query (one per batch of {batch} specimens; %s = the specimen IRIs):"]
    head += ["#   " + l for l in EXTRACT_QUERY.splitlines()]
    with gzip.GzipFile(out, "wb", mtime=0) as fh:
        fh.write(("\n".join(head + sorted(lines)) + "\n").encode())
    return len(lines)


# ----------------------------------------------------------------------------- serialisation
def curie(x: str) -> str:
    for p, ns in PREFIXES:
        if x.startswith(ns):
            local = x[len(ns):]
            if local and all(ch.isalnum() or ch in "_-" for ch in local):
                return f"{p}:{local}"
    return f"<{x}>"


def term(x) -> str:
    if isinstance(x, Lit):
        if "^^<" in x:
            head, dt = x.rsplit("^^<", 1)
            return f"{head}^^{curie(dt[:-1])}"
        return str(x)
    return curie(x)


def turtle(triples, header_comment: str, ontology_iri: str, extra_header: list[tuple] = ()) -> str:
    lines = [f"# {l}" for l in header_comment.splitlines()]
    lines += [f"@prefix {p}: <{ns}> ." for p, ns in PREFIXES] + [""]
    head = [(ontology_iri, RDF_TYPE, OWL + "Ontology")] + list(extra_header)
    by_s = collections.defaultdict(set)
    for s, p, o in list(head) + list(triples):
        by_s[s].add((p, o))
    order = [ontology_iri] + sorted(k for k in by_s if k != ontology_iri)
    for s in order:
        po = sorted(by_s[s], key=lambda t: (t[0] != RDF_TYPE, t[0], str(t[1])))
        body = " ;\n    ".join(f"{'a' if p == RDF_TYPE else curie(p)} {term(o)}" for p, o in po)
        lines.append(f"{curie(s)} {body} .")
    return "\n".join(lines) + "\n"


def parse_terms_ttl(path: Path):
    """Read the new term file with rdflib (small) and return its triples in this module's representation."""
    import rdflib
    g = rdflib.Graph()
    g.parse(path, format="turtle")
    out = []
    for s, p, o in g:
        if isinstance(o, rdflib.Literal):
            if o.language:
                o2 = lit(str(o), lang=o.language)
            elif o.datatype:
                o2 = Lit(lit(str(o)) + f"^^<{o.datatype}>")
            else:
                o2 = lit(str(o))
        else:
            o2 = str(o)
        out.append((str(s), str(p), o2))
    return out


def count_unique(triples) -> int:
    return len(set(triples))


def render_module(terms, T):
    """Turtle text of the main module and its number of distinct triples."""
    onto = KB + f"rubalkhali_genome_bridge/{VERSION}"
    header = [
        (onto, RDFS + "label", lit(f"Rub' al-Khali genome bridge module v{VERSION}")),
        (onto, OWL + "versionInfo", lit(VERSION)),
        (onto, RDFS + "comment", lit("Supplementary RDF module generated from the released package tables by "
                                     "scripts/rdf/generate_genome_bridge.py. It is not part of the archived KG v3.0.1 "
                                     "(doi:10.5281/zenodo.23134168) and is not loaded in the public endpoint; load it "
                                     "next to the 16 KG v3.0.1 modules.")),
    ]
    text = turtle(terms + T, f"Rub' al-Khali genome bridge module v{VERSION}. Generated; do not edit.", onto, header)
    return text, count_unique(terms + T) + 1 + len(header)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--out-dir", type=Path)
    ap.add_argument("--detection", type=Path)
    ap.add_argument("--detection-out", type=Path)
    ap.add_argument("--fetch-kg-extract", type=Path, help="write the KG v3.0.1 test extract (N-Triples, gzip) and exit")
    ap.add_argument("--endpoint", default="https://rubalkhali.science/sparql")
    a = ap.parse_args()
    repo = a.repo
    out_dir = a.out_dir or repo / "release" / "genome-bridge"
    out_dir.mkdir(parents=True, exist_ok=True)
    tables = load_tables(repo)
    spec, ext = specimen_and_extract_iris(repo / "ontology/rubalkhali_samples.owl", repo / "ontology/rubalkhali_dna.owl")
    if a.fetch_kg_extract:
        n = fetch_kg_extract({spec[r["sample"]] for r in tables["libraries"]}, a.fetch_kg_extract, a.endpoint)
        print(f"{n} triples written to {a.fetch_kg_extract}")
        return 0
    detection = read_tsv(a.detection) if a.detection else None
    T, D, report = build(tables, spec, ext, detection)
    terms = parse_terms_ttl(repo / "ontology-src/genome_bridge_terms.ttl")
    text, n_triples = render_module(terms, T)
    path = out_dir / MODULE_FILE
    path.write_text(text)
    report["module_triples"] = n_triples
    report["module_term_triples"] = count_unique(terms)
    report["module_file"] = path.name
    report["module_sha256"] = hashlib.sha256(text.encode()).hexdigest()
    report["module_bytes"] = len(text.encode())
    onto = KB + f"rubalkhali_genome_bridge/{VERSION}"
    if detection is not None:
        dpath = a.detection_out or out_dir / f"rubalkhali_genome_bridge_detection_v{VERSION}.ttl.gz"
        donto = KB + f"rubalkhali_genome_bridge_detection/{VERSION}"
        dtext = turtle(D, f"Genome detection (CoverM 0.7.0 relative abundance) for the genome bridge module v{VERSION}. "
                          "Optional; requires the main module.", donto,
                       [(donto, OWL + "imports", onto), (donto, OWL + "versionInfo", lit(VERSION))])
        with gzip.GzipFile(dpath, "wb", mtime=0) as fh:
            fh.write(dtext.encode())
        report["detection_triples"] = count_unique(D) + 3
        report["detection_file"] = dpath.name
        report["detection_sha256_uncompressed"] = hashlib.sha256(dtext.encode()).hexdigest()
        report["detection_sha256_gz"] = hashlib.sha256(dpath.read_bytes()).hexdigest()
        report["detection_input_sha256"] = hashlib.sha256(a.detection.read_bytes()).hexdigest()
    rep_path = out_dir / ("generation_report.json" if detection is None else "generation_report_with_detection.json")
    rep_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    sys.exit(main())

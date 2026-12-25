#!/usr/bin/env python3
"""Validate a soil electrical-conductivity build (output of generate_ec_dataset.py).

Checks, in this order:
1. structure: counts against the accepted table, both directions of every
   pattern link, one value, unit and quality per process, units and classes,
   every specimen present in the sample module, every project term present in
   ontology-src/ec_terms.ttl with a definition;
2. ShEx: every measuring process conforms to shex/ec_measurements.shex;
3. negative control: the same graph without the unit of one value must fail.

Usage:  python scripts/validation/validate_ec.py --build <output dir> --evidence <dir>
The ShEx steps need Java and the Jena classpath of scripts/validation/shexvalidate.sh.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
from pathlib import Path

from rdflib import RDF, Graph, Namespace, URIRef

ROOT = Path(__file__).resolve().parents[2]
SIO = Namespace("http://semanticscience.org/resource/")
KB = "https://rubalkhali.science/kb/"
QUALITY, VALUE, UNIT = (URIRef(KB + f"RAK_000033{i}") for i in (0, 1, 2))
IAO = URIRef("http://purl.obolibrary.org/obo/IAO_0000115")
SHAPE = "https://rubalkhali.science/schema/ec_measurements#ECMeasurementProcessShape"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def structure(graph: Graph, accepted: list[dict[str, str]], samples: Graph, terms: Graph) -> dict[str, object]:
    processes = sorted(graph.subjects(RDF.type, SIO.SIO_001054))
    problems: list[str] = []
    values = set()
    for process in processes:
        out = list(graph.objects(process, SIO.SIO_000229))
        inputs = set(graph.objects(process, SIO.SIO_000230))
        if len(out) != 1 or len(inputs) != 1 or (process, SIO.SIO_000291, None) in graph:
            problems.append(f"process links: {process}")
            continue
        value, bearer = out[0], next(iter(inputs))
        values.add(value)
        qualities = list(graph.objects(value, SIO.SIO_000215))
        numbers = list(graph.objects(value, SIO.SIO_000300))
        if (len(qualities) != 1 or len(numbers) != 1 or float(numbers[0]) <= 0
                or list(graph.objects(value, SIO.SIO_000221)) != [UNIT]
                or (value, RDF.type, VALUE) not in graph or (value, SIO.SIO_000232, process) not in graph):
            problems.append(f"value: {value}")
            continue
        quality = qualities[0]
        if ((quality, RDF.type, QUALITY) not in graph or (quality, SIO.SIO_000216, value) not in graph
                or (quality, SIO.SIO_000011, bearer) not in graph or (bearer, SIO.SIO_000008, quality) not in graph):
            problems.append(f"quality: {quality}")
        if (bearer, None, None) not in samples:
            problems.append(f"specimen absent from the sample module: {bearer}")
    recorded = sorted(round(float(row["ec_ds_m"]), 9) for row in accepted)
    in_graph = sorted(float(next(graph.objects(value, SIO.SIO_000300))) for value in values)
    if recorded != in_graph:
        problems.append("values differ from the accepted table")
    if {URIRef(row["specimen_iri"]) for row in accepted} != {next(graph.objects(p, SIO.SIO_000230)) for p in processes}:
        problems.append("specimens differ from the accepted table")
    for term in (QUALITY, VALUE, UNIT):
        if not list(terms.objects(term, IAO)):
            problems.append(f"term without definition: {term}")
    return dict(processes=len(processes), values=len(values), accepted_rows=len(accepted), problems=problems,
                passed=not problems and len(processes) == len(accepted) == len(values))


def shex(graph_path: Path, shape_map: Path) -> tuple[int, str]:
    run = subprocess.run(["bash", str(ROOT / "scripts/validation/shexvalidate.sh"), str(graph_path),
                          str(ROOT / "shex/ec_measurements.shex"), str(shape_map)],
                         capture_output=True, text=True)
    return run.returncode, (run.stdout + run.stderr).strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--sample-module", type=Path, default=ROOT / "ontology/rubalkhali_samples.owl")
    parser.add_argument("--skip-shex", action="store_true")
    args = parser.parse_args()
    module = next((args.build / "kg").glob("rubalkhali_ec_*.ttl"))
    graph = Graph().parse(module, format="turtle")
    with (args.build / "normalized/ec_accepted_measurements.tsv").open(encoding="utf-8") as handle:
        accepted = list(csv.DictReader(handle, delimiter="\t"))
    report: dict[str, object] = dict(
        module=module.name, module_sha256=sha(module), triples=len(graph),
        shape_schema_sha256=sha(ROOT / "shex/ec_measurements.shex"),
        structure=structure(graph, accepted, Graph().parse(args.sample_module),
                            Graph().parse(ROOT / "ontology-src/ec_terms.ttl", format="turtle")))
    passed = bool(report["structure"]["passed"])
    args.evidence.mkdir(parents=True, exist_ok=True)
    if not args.skip_shex:
        processes = sorted(str(p) for p in graph.subjects(RDF.type, SIO.SIO_001054))
        shape_map = args.evidence / "ec_validation.shexmap"
        shape_map.write_text("".join(f"<{p}>@<{SHAPE}>\n" for p in processes))
        code, log = shex(module, shape_map)
        (args.evidence / "shex_validation.log").write_text(log + "\n")
        value = next(graph.objects(URIRef(processes[0]), SIO.SIO_000229))
        graph.remove((value, SIO.SIO_000221, None))
        negative = args.evidence / "ec_negative_missing_unit.ttl"
        negative.write_text("".join(sorted(f"{s.n3()} {p.n3()} {o.n3()} .\n" for s, p, o in graph)))
        negative_map = args.evidence / "ec_negative_missing_unit.shexmap"
        negative_map.write_text(f"<{processes[0]}>@<{SHAPE}>\n")
        negative_code, negative_log = shex(negative, negative_map)
        (args.evidence / "ec_negative_missing_unit.log").write_text(negative_log + "\n")
        report["shex"] = dict(nodes=len(processes), conform=code == 0, exit_code=code,
                              negative_control_rejected=negative_code == 1, negative_exit_code=negative_code)
        passed = passed and code == 0 and negative_code == 1
    report["passed"] = passed
    (args.evidence / "validation_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()

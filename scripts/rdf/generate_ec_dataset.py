#!/usr/bin/env python3
"""Audit a versioned soil electrical-conductivity workbook and build its RDF module.

The workbook records the conductivity of 1:5 soil-to-water extracts (EC 1:5,
reported by the meter at 25 degrees C) with one row per tube, method blank,
reference soil and check standard. Every row of the ``Samples`` sheet is kept
in the audit table with a disposition. A sample reading enters the RDF graph
only if

* its batch passes the blank and continuing check-standard limits,
* its meter range has no failed independent check standard,
* its extract has the 1:5 ratio of water volume to soil mass, and
* its workbook identifier resolves, through the version's explicit specimen
  link table, to exactly one sample of the sample ledger and the sample module.

No source cell is repaired. A ``FROZEN`` version is refused while any specimen
link is unconfirmed by the laboratory.

The RDF follows the four-individual SIO measurement pattern of
``docs/MEASUREMENT_PATTERN.md``, as the soil-pH module does:

    specimen -> conductivity quality -> measurement value <- measuring process

The value carries the number in decisiemens per metre through
``sio:SIO_000300``. The extraction method is a protocol individual because the
reading depends on the soil-to-water ratio and on the preparation of the soil.
Each preparation recorded in the workbook has its own protocol individual.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Iterable

from openpyxl import load_workbook
from rdflib import DCTERMS, OWL, RDF, RDFS, XSD, Graph, Literal, Namespace, URIRef
from rdflib.namespace import split_uri

BASE = Namespace("https://rubalkhali.science/kb/")
SIO = Namespace("http://semanticscience.org/resource/")
DC = Namespace("http://purl.org/dc/elements/1.1/")
DCAT = Namespace("http://www.w3.org/ns/dcat#")

SCHEMA_VERSION = "ec-measurement-v1"
PROTOCOL_KEY = "EQ-EC-1TO5-WATER-4G-v1.0.0"
DEVICE_KEY = "oakton-PC700"
QUALITY_CLASS = BASE["RAK_0000330"]   # electrical conductivity of a 1:5 soil-to-water extract
VALUE_CLASS = BASE["RAK_0000331"]     # soil-extract electrical conductivity measurement value
UNIT = BASE["RAK_0000332"]            # decisiemens per metre
ADMITTED = "ADMITTED_MEASUREMENT"
TRIP = 5
COMPARTMENT = {"S": "Surface", "D": "Deep"}
WORKBOOK_ID_RE = re.compile(
    r"^EQ-(?P<site>\d{3})-(?P<layer>[SD])(?:-r(?P<tube>\d))?(?P<dried>-dried)?(?:-(?P<portion>dup\d*|a|b))?$")
# Preparation recorded in the workbook -> protocol key suffix, label and description.
PREPARATIONS = {
    "As is": ("", "soil as collected", "soil as collected, neither dried nor sieved"),
    "Sieved 2 mm": ("-SIEVED2MM", "soil sieved to 2 mm", "soil as collected, sieved to 2 mm"),
    "Dried 40 °C, crushed and mixed": ("-DRIED40C", "soil dried at 40 degrees C",
                                       "soil dried at 40 degrees C to constant mass, crushed and mixed"),
    "Dried 40 °C, crushed, sieved and mixed": ("-DRIED40C-SIEVED", "soil dried at 40 degrees C and sieved",
                                               "soil dried at 40 degrees C to constant mass, crushed, sieved and mixed"),
}
RATIO, RATIO_TOLERANCE = 5.0, 0.01
# Lower bound of each meter range in microsiemens per centimetre (Oakton PC 700).
RANGE_FLOOR_US = {"r1": 0.0, "r2": 20.0, "r3": 200.0, "r4": 2000.0, "r5": 20000.0}
LIMITS = {"blank_max_us_cm": 5.0, "ccv_max_deviation": 0.03, "icv_max_deviation": 0.02,
          "water_to_soil_ml_per_g": RATIO, "ratio_tolerance": RATIO_TOLERANCE}
REQUIRED = ["Batch ID", "Date", "Run order", "Sample / QC ID", "Type", "Duplicate of (sample ID)",
            "Site", "Depth (cm)", "Soil mass (g)", "Water (mL)", "Soil prep", "Temp (°C)", "EC reading", "Unit",
            "Meter range", "CCV true value (µS/cm)", "Notes"]
AUDIT_COLUMNS = [
    "source_sheet", "source_row", "batch", "measurement_date", "run_order", "workbook_id", "row_type",
    "duplicate_of", "trip", "site", "compartment", "depth_label_workbook", "sample_id", "replicate",
    "specimen_iri", "specimen_link_status", "specimen_link_evidence", "preparation", "protocol_key",
    "soil_mass_g", "water_ml",
    "temperature_c", "temperature_in_protocol_range", "reading", "reading_unit", "meter_range",
    "ec_us_cm", "ec_ds_m", "batch_blank_us_cm", "batch_blank_pass", "batch_ccv_max_deviation",
    "batch_ccv_pass", "meter_range_check", "notes", "disposition", "kg_eligible", "reason_codes"]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stable_iri(role: str, key: str) -> tuple[URIRef, str]:
    canonical = f"{SCHEMA_VERSION}|{role}|{key}"
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return URIRef(str(BASE) + f"RAK_EC_{role.upper()}_{digest}"), canonical


def number(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value)):
        return float(value)
    return None


def text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, float):
        return repr(round(value, 10))
    return str(value).strip()


def to_us_cm(reading: float, unit: str) -> float:
    unit = unit.replace(" ", "")
    if unit == "µS/cm":
        return reading
    if unit == "mS/cm":
        return reading * 1000.0
    raise ValueError(f"Unsupported unit: {unit!r}")


def table(sheet, first_header: str) -> tuple[list[str], list[tuple[int, list[object]]]]:
    """Return the header and the non-empty rows below it, with 1-based row numbers."""
    rows = list(sheet.iter_rows(values_only=True))
    start = next(i for i, row in enumerate(rows) if row and row[0] == first_header)
    header = [text(cell) for cell in rows[start]]
    body = [(i + 1, list(row)) for i, row in enumerate(rows[start + 1:], start + 1)
            if any(cell is not None for cell in row)]
    return header, body


def read_sample_ledger(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8") as handle:
        rows = [row for row in csv.DictReader(handle, delimiter="\t")
                if row["trip"].replace("Trip", "").strip() == str(TRIP)]
    result = {row["sample_id"].strip(): row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate sample identifier in the sample ledger")
    return result


def read_sample_iris(path: Path) -> dict[str, URIRef]:
    graph = Graph().parse(path)
    found: dict[str, set[URIRef]] = {}
    for subject, identifier in graph.subject_objects(DC.identifier):
        found.setdefault(str(identifier).strip(), set()).add(URIRef(subject))
    return {key: next(iter(values)) for key, values in found.items() if len(values) == 1}


def read_links(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    links = {row["workbook_id"]: row for row in rows}
    if len(links) != len(rows):
        raise ValueError("Duplicate workbook identifier in the specimen link table")
    return links


def range_checks(workbook, set_aside: list[str]) -> dict[str, str]:
    """Outcome of the independent check standards per meter range.

    A range is ``failed`` when every check standard of confirmed origin read in
    that range is outside the limit, ``passed`` when at least one is inside it,
    and ``not_checked`` when none was read. A standard that the laboratory
    declared faulty in its preparation is named in the version manifest
    (``check_standards_set_aside``); a range whose only standards are set aside
    is ``check_standard_set_aside``. Only a ``DRAFT`` version may hold one.
    """
    header, body = table(workbook["Checks"], "Date")
    col = {name: i for i, name in enumerate(header)}
    outcome: dict[str, list[bool]] = {}
    aside: set[str] = set()
    for _, row in body:
        true_value, reading = number(row[col["True value"]]), number(row[col["Reading"]])
        standard = text(row[col["Standard"]])
        if true_value is None or reading is None or "origin to confirm" in standard:
            continue
        true_us = to_us_cm(true_value, text(row[col["Unit"]]))
        meter_range = max((name for name, floor in RANGE_FLOOR_US.items() if true_us >= floor),
                          key=lambda name: RANGE_FLOOR_US[name])
        if any(standard.startswith(name) for name in set_aside):
            aside.add(meter_range)
            continue
        outcome.setdefault(meter_range, []).append(
            abs(reading / true_value - 1.0) <= LIMITS["icv_max_deviation"])
    return {name: ("passed" if any(outcome[name]) else "failed") if name in outcome
            else "check_standard_set_aside" if name in aside else "not_checked"
            for name in RANGE_FLOOR_US}


def audit_workbook(workbook_path: Path, ledger: dict[str, dict[str, str]], sample_iris: dict[str, URIRef],
                   links: dict[str, dict[str, str]], set_aside: list[str]
                   ) -> tuple[list[dict[str, object]], dict[str, str]]:
    workbook = load_workbook(workbook_path, data_only=True, read_only=False)
    header, body = table(workbook["Samples"], "Batch ID")
    missing = [name for name in REQUIRED if name not in header]
    if missing:
        raise ValueError(f"Samples sheet lacks columns: {missing}")
    col = {name: i for i, name in enumerate(header)}
    checks = range_checks(workbook, set_aside)

    parsed = []
    for source_row, row in body:
        get = lambda name: row[col[name]]
        reading, unit = number(get("EC reading")), text(get("Unit"))
        parsed.append(dict(
            source_row=source_row, batch=text(get("Batch ID")), date=text(get("Date")),
            run_order=text(get("Run order")), workbook_id=text(get("Sample / QC ID")), row_type=text(get("Type")),
            duplicate_of=text(get("Duplicate of (sample ID)")), site_text=text(get("Site")),
            depth=text(get("Depth (cm)")), soil=number(get("Soil mass (g)")), water=number(get("Water (mL)")),
            preparation=text(get("Soil prep")),
            temperature=number(get("Temp (°C)")), reading=reading, unit=unit,
            meter_range=text(get("Meter range")), ccv_true=number(get("CCV true value (µS/cm)")),
            notes=text(get("Notes")),
            ec_us=to_us_cm(reading, unit) if reading is not None and unit else None))

    batches: dict[str, dict[str, object]] = {}
    for item in parsed:
        batch = batches.setdefault(item["batch"], dict(blanks=[], ccv=[]))
        if item["row_type"] == "BLK" and item["ec_us"] is not None:
            batch["blanks"].append(item["ec_us"])
        if item["row_type"] == "CCV" and item["ec_us"] is not None and item["ccv_true"]:
            batch["ccv"].append(abs(item["ec_us"] / item["ccv_true"] - 1.0))
    for batch in batches.values():
        batch["blank"] = max(batch["blanks"]) if batch["blanks"] else None
        batch["blank_pass"] = batch["blank"] is not None and batch["blank"] <= LIMITS["blank_max_us_cm"]
        batch["ccv_dev"] = max(batch["ccv"]) if batch["ccv"] else None
        batch["ccv_pass"] = batch["ccv_dev"] is not None and batch["ccv_dev"] <= LIMITS["ccv_max_deviation"]

    rows: list[dict[str, object]] = []
    for item in parsed:
        batch = batches[item["batch"]]
        reasons: list[str] = []
        record: dict[str, object] = dict(
            source_sheet="Samples", source_row=item["source_row"], batch=item["batch"],
            measurement_date=item["date"], run_order=item["run_order"], workbook_id=item["workbook_id"],
            row_type=item["row_type"], duplicate_of=item["duplicate_of"], trip="", site="", compartment="",
            depth_label_workbook=item["depth"], sample_id="", replicate="", specimen_iri="",
            specimen_link_status="", specimen_link_evidence="", preparation=item["preparation"], protocol_key="",
            soil_mass_g=item["soil"], water_ml=item["water"],
            temperature_c=item["temperature"],
            temperature_in_protocol_range=("" if item["temperature"] is None
                                           else 20.0 <= item["temperature"] <= 25.0),
            reading=item["reading"], reading_unit=item["unit"], meter_range=item["meter_range"],
            ec_us_cm=item["ec_us"], ec_ds_m=None if item["ec_us"] is None else item["ec_us"] / 1000.0,
            batch_blank_us_cm=batch["blank"], batch_blank_pass=batch["blank_pass"],
            batch_ccv_max_deviation=batch["ccv_dev"], batch_ccv_pass=batch["ccv_pass"],
            meter_range_check=checks.get(item["meter_range"], ""), notes=item["notes"])
        kind = item["row_type"]
        if kind in {"BLK", "CCV", "ICV", "REF"}:
            disposition = {"BLK": "QC_METHOD_BLANK", "CCV": "QC_CHECK_STANDARD", "ICV": "QC_CHECK_STANDARD",
                           "REF": "QC_REFERENCE_SOIL"}[kind]
        elif kind not in {"S", "DUP"}:
            disposition = "QUARANTINED_ROW_TYPE"
            reasons.append("row_type_not_recognised")
        else:
            match = WORKBOOK_ID_RE.fullmatch(item["workbook_id"])
            link = links.get(item["workbook_id"])
            specimen_ok = False
            if match is None:
                reasons.append("workbook_id_unparseable")
            elif link is None:
                reasons.append("absent_from_specimen_link_table")
            else:
                site, layer = int(match.group("site")), match.group("layer")
                sample_id = link["sample_id"]
                entry, iri = ledger.get(sample_id), sample_iris.get(sample_id)
                record.update(trip=TRIP, site=site, compartment=COMPARTMENT[layer], sample_id=sample_id,
                              specimen_link_status=link["link_status"],
                              specimen_link_evidence=link["evidence_id"])
                sample = re.fullmatch(r"V(\d+)([SD])r(\d+)", sample_id)
                site_in_sheet = re.search(r"\d+", item["site_text"])
                second_portion = (match.group("portion") or "a") != "a"
                if sample is None or int(sample.group(1)) != site or sample.group(2) != layer:
                    reasons.append("specimen_link_conflicts_with_workbook_id")
                elif match.group("tube") and match.group("tube") != sample.group(3):
                    reasons.append("specimen_link_conflicts_with_workbook_id")
                elif site_in_sheet is None or int(site_in_sheet.group()) != site:
                    reasons.append("site_conflicts_with_workbook_id")
                elif second_portion != (kind == "DUP"):
                    reasons.append("duplicate_flag_conflicts_with_workbook_id")
                elif bool(match.group("dried")) and not item["preparation"].startswith("Dried"):
                    reasons.append("preparation_conflicts_with_workbook_id")
                elif entry is None or entry["site"] != str(site) or entry["compartment"] != COMPARTMENT[layer]:
                    reasons.append("absent_from_sample_ledger")
                elif iri is None:
                    reasons.append("absent_from_sample_module")
                else:
                    record.update(replicate=int(sample.group(3)), specimen_iri=str(iri))
                    specimen_ok = True
            preparation = PREPARATIONS.get(item["preparation"])
            if preparation is not None:
                record.update(protocol_key=PROTOCOL_KEY.replace("-v1.0.0", preparation[0] + "-v1.0.0"))
            ratio_ok = bool(item["soil"]) and item["water"] is not None and abs(
                item["water"] / item["soil"] / RATIO - 1.0) <= RATIO_TOLERANCE
            if item["ec_us"] is None:
                disposition = "PENDING_MEASUREMENT"
                reasons.append("reading_missing")
            elif item["ec_us"] <= 0:
                disposition = "QUARANTINED_VALUE_RANGE"
                reasons.append("reading_not_positive")
            elif not specimen_ok:
                disposition = "QUARANTINED_SPECIMEN_RECONCILIATION"
            elif preparation is None or not ratio_ok:
                disposition = "QUARANTINED_PROTOCOL"
                reasons.append("preparation_not_recognised" if preparation is None
                               else "water_to_soil_ratio_outside_1_percent_of_5")
            elif not batch["blank_pass"] or not batch["ccv_pass"]:
                disposition = "QUARANTINED_QC"
                reasons.append("batch_blank_above_limit" if not batch["blank_pass"]
                               else "batch_check_standard_outside_3_percent")
            elif checks.get(item["meter_range"]) == "failed":
                disposition = "QUARANTINED_METER_RANGE"
                reasons.append(f"meter_range_{item['meter_range']}_check_standard_outside_2_percent")
            else:
                disposition = ADMITTED
        record.update(disposition=disposition, kg_eligible=disposition == ADMITTED,
                      reason_codes=";".join(reasons))
        rows.append(record)
    identifiers = [row["workbook_id"] for row in rows]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("Workbook identifiers are not unique")
    return rows, checks


def build_graph(rows: list[dict[str, object]], workbook_sha: str, dataset_version: str, dataset_status: str
                ) -> tuple[Graph, list[dict[str, object]], list[dict[str, object]], URIRef]:
    graph = Graph()
    slug = re.sub(r"[^a-z0-9]+", "_", dataset_version.lower()).strip("_")
    ontology_iri = URIRef(str(BASE) + f"rubalkhali_ec_{slug}.owl")
    graph.add((ontology_iri, RDF.type, OWL.Ontology))
    graph.add((ontology_iri, OWL.versionInfo, Literal(dataset_version)))
    graph.add((ontology_iri, DCTERMS.description, Literal(
        f"Versioned soil electrical-conductivity module; status {dataset_status}. "
        "Only audited rows are represented.")))

    dataset_iri, dataset_key = stable_iri("source", workbook_sha)
    graph.add((dataset_iri, RDF.type, DCAT.Dataset))
    graph.add((dataset_iri, DCTERMS.identifier, Literal(dataset_version)))
    graph.add((dataset_iri, DCTERMS.identifier, Literal(workbook_sha)))
    graph.add((dataset_iri, DCTERMS.title, Literal(
        f"Empty Quarter soil electrical-conductivity workbook snapshot {dataset_version}")))

    admitted_rows = [item for item in rows if item["disposition"] == ADMITTED]
    protocols: dict[str, URIRef] = {}
    protocol_entries = []
    for name, (suffix, label, description) in PREPARATIONS.items():
        key = PROTOCOL_KEY.replace("-v1.0.0", suffix + "-v1.0.0")
        if not any(item["protocol_key"] == key for item in admitted_rows):
            continue
        protocol_iri, protocol_key = stable_iri("protocol", key)
        protocols[key] = protocol_iri
        protocol_entries.append((protocol_iri, protocol_key))
        graph.add((protocol_iri, RDF.type, SIO.SIO_001043))
        graph.add((protocol_iri, DCTERMS.identifier, Literal(key)))
        graph.add((protocol_iri, RDFS.label, Literal(
            f"1:5 soil-to-water electrical-conductivity protocol, {label}")))
        graph.add((protocol_iri, DCTERMS.description, Literal(
            f"Soil extracted with deionised water at 1:5 (mass to volume; 4 g with 20 mL unless the audit "
            f"table records another mass; {description}); "
            "mixed end over end for 30 min; extract separated by centrifugation for 10 min at 3000 g; "
            "conductivity read at 20-25 degrees C and reported by the meter at 25 degrees C; daily "
            "calibration at 1413 microsiemens per centimetre; method blank at or below 5 microsiemens per "
            "centimetre and continuing check standard within 3% in every batch.")))
        graph.add((protocol_iri, DCTERMS.source, dataset_iri))

    device_iri, device_key = stable_iri("device", DEVICE_KEY)
    graph.add((device_iri, RDF.type, SIO.SIO_000956))
    graph.add((device_iri, DCTERMS.identifier, Literal(DEVICE_KEY)))
    graph.add((device_iri, RDFS.label, Literal("Oakton PC 700 conductivity meter")))

    def entry(iri: URIRef, role: str, canonical: str, row: dict[str, object] | None = None) -> dict[str, object]:
        return dict(entity_iri=str(iri), entity_role=role, canonical_key=canonical,
                    key_sha256=str(iri).rsplit("_", 1)[-1],
                    workbook_id=row["workbook_id"] if row and role != "session" else "",
                    source_sheet=row["source_sheet"] if row else "", source_row=row["source_row"] if row else "")

    registry = ([entry(dataset_iri, "source", dataset_key)]
                + [entry(iri, "protocol", key) for iri, key in protocol_entries]
                + [entry(device_iri, "device", device_key)])
    sessions: dict[str, URIRef] = {}
    session_rows: list[dict[str, object]] = []
    for row in admitted_rows:
        protocol_iri = protocols[row["protocol_key"]]
        session_key_text = f"{row['batch']}|{row['measurement_date']}"
        if session_key_text not in sessions:
            session_iri, session_key = stable_iri("session", session_key_text)
            sessions[session_key_text] = session_iri
            graph.add((session_iri, RDF.type, SIO.SIO_000999))
            graph.add((session_iri, DCTERMS.identifier, Literal(session_key_text)))
            graph.add((session_iri, RDFS.label, Literal(
                f"Soil electrical-conductivity batch {row['batch']} of {row['measurement_date']}")))
            graph.add((session_iri, DCTERMS.date, Literal(row["measurement_date"], datatype=XSD.date)))
            graph.add((session_iri, DCTERMS.description, Literal(
                f"Method blank {text(row['batch_blank_us_cm'])} microsiemens per centimetre; largest deviation "
                f"of the continuing check standard {100 * float(row['batch_ccv_max_deviation']):.1f}%.")))
            graph.add((session_iri, SIO.SIO_000132, device_iri))
            graph.add((session_iri, SIO.SIO_000772, dataset_iri))
            graph.add((dataset_iri, SIO.SIO_000773, session_iri))
            registry.append(entry(session_iri, "session", session_key, row))
            session_rows.append(dict(
                session_iri=str(session_iri), batch=row["batch"], measurement_date=row["measurement_date"],
                blank_us_cm=row["batch_blank_us_cm"], ccv_max_deviation=row["batch_ccv_max_deviation"],
                device_iri=str(device_iri)))
        session_iri = sessions[session_key_text]
        base_key = f"{row['workbook_id']}|{row['measurement_date']}|{row['protocol_key']}"
        process_iri, process_key = stable_iri("process", base_key)
        quality_iri, quality_key = stable_iri("quality", base_key)
        value_iri, value_key = stable_iri("value", base_key)
        specimen_iri = URIRef(str(row["specimen_iri"]))
        tail = f"{row['sample_id']} (workbook {row['workbook_id']}) on {row['measurement_date']}"

        graph.add((process_iri, RDF.type, SIO.SIO_001054))
        graph.add((process_iri, RDFS.label, Literal(f"Soil electrical-conductivity measuring process for {tail}")))
        graph.add((process_iri, DCTERMS.identifier, Literal(base_key)))
        graph.add((process_iri, DCTERMS.date, Literal(row["measurement_date"], datatype=XSD.date)))
        graph.add((process_iri, SIO.SIO_000230, specimen_iri))
        graph.add((process_iri, SIO.SIO_000229, value_iri))
        graph.add((process_iri, SIO.SIO_000339, protocol_iri))
        graph.add((process_iri, SIO.SIO_000132, device_iri))
        graph.add((process_iri, SIO.SIO_000068, session_iri))
        graph.add((process_iri, SIO.SIO_000772, dataset_iri))
        graph.add((dataset_iri, SIO.SIO_000773, process_iri))

        graph.add((quality_iri, RDF.type, QUALITY_CLASS))
        graph.add((quality_iri, RDFS.label, Literal(
            f"Electrical conductivity of the 1:5 water extract of {row['sample_id']} "
            f"(workbook {row['workbook_id']})")))
        graph.add((quality_iri, SIO.SIO_000011, specimen_iri))
        graph.add((quality_iri, SIO.SIO_000216, value_iri))
        graph.add((specimen_iri, SIO.SIO_000008, quality_iri))

        graph.add((value_iri, RDF.type, SIO.SIO_000070))
        graph.add((value_iri, RDF.type, VALUE_CLASS))
        graph.add((value_iri, RDFS.label, Literal(f"Electrical-conductivity value for {tail}")))
        graph.add((value_iri, DCTERMS.identifier, Literal(base_key)))
        graph.add((value_iri, SIO.SIO_000300, Literal(round(float(row["ec_ds_m"]), 9), datatype=XSD.double)))
        graph.add((value_iri, SIO.SIO_000221, UNIT))
        graph.add((value_iri, SIO.SIO_000215, quality_iri))
        graph.add((value_iri, SIO.SIO_000232, process_iri))
        registry.extend([entry(process_iri, "process", process_key, row),
                         entry(quality_iri, "quality", quality_key, row),
                         entry(value_iri, "value", value_key, row)])
    return graph, registry, session_rows, ontology_iri


def write_tsv(path: Path, columns: list[str], rows: Iterable[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: text(row.get(column)) for column in columns})


def serialize_sorted_turtle(graph: Graph, path: Path) -> None:
    """Write deterministic N-Triples syntax, which is valid Turtle."""
    lines = ["# Versioned soil electrical-conductivity graph.",
             "# N-Triples syntax is used for deterministic byte serialization."]
    triples = sorted(graph, key=lambda triple: tuple(term.n3() for term in triple))
    lines.extend(f"{s.n3()} {p.n3()} {o.n3()} ." for s, p, o in triples)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def serialize_rdfxml(graph: Graph, path: Path) -> None:
    """Write deterministic, flat RDF/XML."""
    for prefix, namespace in (("rdf", RDF), ("rdfs", RDFS), ("owl", OWL), ("dcterms", DCTERMS), ("sio", SIO)):
        ET.register_namespace(prefix, str(namespace))
    root = ET.Element(ET.QName(str(RDF), "RDF"))
    for subject in sorted(set(graph.subjects()), key=lambda node: node.n3()):
        description = ET.SubElement(root, ET.QName(str(RDF), "Description"))
        description.set(ET.QName(str(RDF), "about"), str(subject))
        for predicate, obj in sorted(graph.predicate_objects(subject), key=lambda pair: (pair[0].n3(), pair[1].n3())):
            namespace, local = split_uri(predicate)
            element = ET.SubElement(description, ET.QName(str(namespace), local))
            if isinstance(obj, URIRef):
                element.set(ET.QName(str(RDF), "resource"), str(obj))
            else:
                if obj.datatype is not None:
                    element.set(ET.QName(str(RDF), "datatype"), str(obj.datatype))
                element.text = str(obj)
    ET.indent(root, space="  ")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True, short_empty_elements=True)
    with path.open("ab") as handle:
        handle.write(b"\n")


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser()
    parser.add_argument("--version-dir", type=Path, required=True,
                        help="metadata/samples/ec/versions/<version> with manifest.json")
    parser.add_argument("--sample-ledger", type=Path, default=root / "evidence/release/sample_ledger.tsv")
    parser.add_argument("--sample-module", type=Path, default=root / "ontology/rubalkhali_samples.owl")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    version_dir = args.version_dir.resolve()
    manifest = json.loads((version_dir / "manifest.json").read_text())
    version, status = manifest["dataset_version"], manifest["status"]
    workbook_path = version_dir / manifest["source"]["file"]
    links_path = version_dir / manifest["specimen_links"]["file"]
    workbook_sha = sha256_file(workbook_path)
    if workbook_sha != manifest["source"]["sha256"]:
        raise ValueError("Workbook hash differs from the version manifest")
    if sha256_file(links_path) != manifest["specimen_links"]["sha256"]:
        raise ValueError("Specimen link table hash differs from the version manifest")
    if date.fromisoformat(manifest["measurement_cutoff"]) > date.today():
        raise ValueError("Measurement cutoff lies in the future")

    links = read_links(links_path)
    unconfirmed = sorted(key for key, row in links.items() if row["link_status"] != "confirmed_by_laboratory")
    if status == "FROZEN" and unconfirmed:
        raise ValueError(f"A FROZEN version needs laboratory-confirmed specimen links; unconfirmed: {len(unconfirmed)}")
    if status not in {"FROZEN", "DRAFT"}:
        raise ValueError("Status must be FROZEN or DRAFT")

    set_aside = [item["standard"] for item in manifest.get("check_standards_set_aside", [])]
    rows, checks = audit_workbook(workbook_path, read_sample_ledger(args.sample_ledger),
                                  read_sample_iris(args.sample_module), links, set_aside)
    pending_ranges = sorted({str(row["meter_range"]) for row in rows if row["disposition"] == ADMITTED
                             and row["meter_range_check"] == "check_standard_set_aside"})
    if status == "FROZEN" and pending_ranges:
        raise ValueError(f"A FROZEN version needs a valid check standard in every used meter range; "
                         f"pending: {pending_ranges}")
    if status == "FROZEN" and not manifest.get("measurement_campaign_closed", False):
        raise ValueError("A FROZEN version needs a closed measurement campaign")
    late = [row["workbook_id"] for row in rows if row["measurement_date"] > manifest["measurement_cutoff"]]
    if late:
        raise ValueError(f"Rows dated after the measurement cutoff: {late[:5]}")
    graph, registry, sessions, ontology_iri = build_graph(rows, workbook_sha, version, status)

    out = args.output_dir.resolve()
    normalized, kg = out / "normalized", out / "kg"
    kg.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "_", version.lower()).strip("_")
    write_tsv(normalized / "ec_observation_audit.tsv", AUDIT_COLUMNS, rows)
    write_tsv(normalized / "ec_accepted_measurements.tsv", AUDIT_COLUMNS,
              [row for row in rows if row["disposition"] == ADMITTED])
    write_tsv(normalized / "ec_measurement_sessions.tsv",
              ["session_iri", "batch", "measurement_date", "blank_us_cm", "ccv_max_deviation", "device_iri"],
              sessions)
    write_tsv(normalized / "ec_entity_registry.tsv",
              ["entity_iri", "entity_role", "canonical_key", "key_sha256", "workbook_id", "source_sheet",
               "source_row"], registry)
    serialize_sorted_turtle(graph, kg / f"rubalkhali_ec_{slug}.ttl")
    serialize_rdfxml(graph, kg / f"rubalkhali_ec_{slug}.owl")

    admitted = [row for row in rows if row["disposition"] == ADMITTED]
    summary = dict(
        schema_version=SCHEMA_VERSION, dataset_version=version, status=status, ontology_iri=str(ontology_iri),
        source=dict(file=manifest["source"]["file"], sha256=workbook_sha, bytes=workbook_path.stat().st_size),
        protocol_key=PROTOCOL_KEY, protocols=dict(sorted(Counter(str(row["protocol_key"]) for row in admitted).items())),
        limits=LIMITS, meter_range_checks=checks, meter_ranges_awaiting_check_standard=pending_ranges,
        counts=dict(
            source_rows=len(rows), admitted_rows=len(admitted),
            admitted_sites=len({row["site"] for row in admitted}),
            admitted_specimens=len({row["specimen_iri"] for row in admitted}),
            rdf_measurement_processes=len(list(graph.subjects(RDF.type, SIO.SIO_001054))),
            rdf_values=len(list(graph.subjects(RDF.type, VALUE_CLASS))),
            sessions=len(sessions), triples=len(graph),
            dispositions=dict(sorted(Counter(str(row["disposition"]) for row in rows).items()))),
        specimen_links=dict(total=len(links), unconfirmed=len(unconfirmed)),
        release_gate=dict(canonical_kg_import_allowed=status == "FROZEN" and not unconfirmed and not pending_ranges))
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

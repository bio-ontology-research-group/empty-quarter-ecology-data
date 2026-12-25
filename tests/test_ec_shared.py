"""Soil electrical-conductivity module: generator, tables, graph and schema."""
import csv
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from rdflib import RDF, Graph, Namespace, URIRef

ROOT = Path(__file__).resolve().parents[1]
VERSION_DIR = ROOT / "metadata/samples/ec/versions/EQ-EC-SHARED-v1.0.0"
SECOND_DRAFT = ROOT / "metadata/samples/ec/versions/EQ-EC-SHARED-v0.2.0-draft"
FIRST_DRAFT = ROOT / "metadata/samples/ec/versions/EQ-EC-SHARED-v0.1.0-draft"
needs_drafts = pytest.mark.skipif(not (FIRST_DRAFT.is_dir() and SECOND_DRAFT.is_dir()),
                                  reason="the two draft versions are kept by the group, outside the public package")
GENERATOR = ROOT / "scripts/rdf/generate_ec_dataset.py"
SIO = Namespace("http://semanticscience.org/resource/")
KB = "https://rubalkhali.science/kb/"
QUALITY, VALUE, UNIT = (URIRef(KB + f"RAK_000033{i}") for i in (0, 1, 2))


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def run(version_dir: Path, out: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(GENERATOR), "--version-dir", str(version_dir),
                           "--output-dir", str(out)], capture_output=True, text=True)


@pytest.fixture(scope="module")
def build(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("ec") / "build"
    result = run(VERSION_DIR, out)
    assert result.returncode == 0, result.stderr
    return out


def graph_of(build: Path) -> Graph:
    return Graph().parse(next((build / "kg").glob("*.ttl")), format="turtle")


def test_every_workbook_row_has_a_disposition(build: Path) -> None:
    summary = json.loads((build / "summary.json").read_text())
    assert summary["status"] == "FROZEN"
    assert summary["release_gate"]["canonical_kg_import_allowed"]
    assert summary["counts"]["dispositions"] == {
        "ADMITTED_MEASUREMENT": 140, "QC_CHECK_STANDARD": 17, "QC_METHOD_BLANK": 14, "QC_REFERENCE_SOIL": 6}
    assert summary["counts"]["source_rows"] == 177
    assert summary["counts"]["admitted_sites"] == 60
    assert summary["counts"]["admitted_specimens"] == 123
    assert summary["counts"]["rdf_measurement_processes"] == summary["counts"]["rdf_values"] == 140
    assert summary["counts"]["sessions"] == 13
    assert summary["meter_range_checks"] == {"r1": "not_checked", "r2": "passed",
                                             "r3": "passed", "r4": "passed", "r5": "passed"}
    assert summary["meter_ranges_awaiting_check_standard"] == []
    assert summary["specimen_links"]["unconfirmed"] == 0


@needs_drafts
def test_the_second_draft_still_builds_as_a_draft(tmp_path: Path) -> None:
    out = tmp_path / "second"
    assert run(SECOND_DRAFT, out).returncode == 0
    summary = json.loads((out / "summary.json").read_text())
    assert summary["status"] == "DRAFT" and not summary["release_gate"]["canonical_kg_import_allowed"]
    assert summary["counts"]["admitted_rows"] == 138 and summary["meter_ranges_awaiting_check_standard"] == ["r2"]


def test_released_tables_and_module_match_the_generator(build: Path) -> None:
    for name in ("ec_accepted_measurements", "ec_observation_audit", "ec_measurement_sessions",
                 "ec_entity_registry"):
        assert (build / f"normalized/{name}.tsv").read_bytes() == (ROOT / f"metadata/ec/{name}.tsv").read_bytes()
    for module in (build / "kg").iterdir():
        assert module.read_bytes() == (ROOT / "ontology" / module.name).read_bytes()


@needs_drafts
def test_a_failed_check_standard_keeps_its_range_out_of_the_graph(tmp_path: Path) -> None:
    """The first draft has one failed standard in the range 2-20 mS/cm and no other."""
    out = tmp_path / "first"
    assert run(FIRST_DRAFT, out).returncode == 0
    audit = {row["workbook_id"]: row for row in read_tsv(out / "normalized/ec_observation_audit.tsv")}
    quarantined = {key for key, row in audit.items() if row["disposition"] == "QUARANTINED_METER_RANGE"}
    assert quarantined == {"EQ-041-D", "EQ-045-D", "EQ-051-D", "EQ-055-S", "EQ-057-D", "EQ-059-D"}
    text = next((out / "kg").glob("*.ttl")).read_text()
    assert all(f"{key}|" not in text for key in quarantined)


@needs_drafts
def test_a_set_aside_standard_is_named_and_flags_its_readings(tmp_path: Path) -> None:
    """In the second draft the only standard of the range 20-200 uS/cm is set aside."""
    draft = tmp_path / "draft"
    assert run(SECOND_DRAFT, draft).returncode == 0
    accepted = read_tsv(draft / "normalized/ec_accepted_measurements.tsv")
    flagged = [row for row in accepted if row["meter_range_check"] == "check_standard_set_aside"]
    assert len(flagged) == 99 and {row["meter_range"] for row in flagged} == {"r2"}
    version = tmp_path / "version"
    shutil.copytree(SECOND_DRAFT, version)
    manifest = json.loads((version / "manifest.json").read_text())
    del manifest["check_standards_set_aside"]
    (version / "manifest.json").write_text(json.dumps(manifest))
    assert run(version, tmp_path / "out").returncode == 0
    audit = read_tsv(tmp_path / "out/normalized/ec_observation_audit.tsv")
    assert sum(row["disposition"] == "QUARANTINED_METER_RANGE" for row in audit) == 99


def test_the_low_range_rests_on_the_standard_made_by_weight(build: Path) -> None:
    accepted = read_tsv(build / "normalized/ec_accepted_measurements.tsv")
    low = [row for row in accepted if row["meter_range"] == "r2"]
    assert len(low) == 101 and {row["meter_range_check"] for row in low} == {"passed"}


def test_repeats_and_dried_portions_are_separate_measurements(build: Path) -> None:
    accepted = {row["workbook_id"]: row for row in read_tsv(build / "normalized/ec_accepted_measurements.tsv")}
    assert accepted["EQ-041-D"]["sample_id"] == accepted["EQ-041-D-dup"]["sample_id"] == "V41Dr1"
    assert accepted["EQ-041-D-r2-a"]["sample_id"] == accepted["EQ-041-D-r2-b"]["sample_id"] == "V41Dr2"
    assert accepted["EQ-012-D"]["sample_id"] == accepted["EQ-012-D-r2-dried-a"]["sample_id"] == "V12Dr2"
    assert accepted["EQ-052-S"]["sample_id"] == "V52Sr3"
    assert accepted["EQ-041-D-r2-a"]["protocol_key"] == "EQ-EC-1TO5-WATER-4G-DRIED40C-SIEVED-v1.0.0"
    assert accepted["EQ-059-S-dup"]["protocol_key"] == "EQ-EC-1TO5-WATER-4G-SIEVED2MM-v1.0.0"
    assert accepted["EQ-048-D"]["protocol_key"] == "EQ-EC-1TO5-WATER-4G-DRIED40C-v1.0.0"
    assert float(accepted["EQ-048-D"]["soil_mass_g"]) == 3.75 and float(accepted["EQ-048-D"]["water_ml"]) == 18.75
    graph = graph_of(build)
    assert len(list(graph.subjects(RDF.type, SIO.SIO_001043))) == 4
    specimen = URIRef(accepted["EQ-041-D"]["specimen_iri"])
    assert len(list(graph.objects(specimen, SIO.SIO_000008))) == 2


@needs_drafts
def test_identifiers_of_the_drafts_are_kept(build: Path) -> None:
    now = {row["canonical_key"]: row["entity_iri"] for row in read_tsv(build / "normalized/ec_entity_registry.tsv")}
    for draft, count in ((FIRST_DRAFT, 253), (SECOND_DRAFT, None)):
        earlier = {row["canonical_key"]: row["entity_iri"]
                   for row in read_tsv(draft / "normalized/ec_entity_registry.tsv") if row["entity_role"] != "source"}
        assert count is None or len(earlier) == count
        assert all(now[key] == iri for key, iri in earlier.items())


def test_values_units_and_conversion(build: Path) -> None:
    accepted = {row["workbook_id"]: row for row in read_tsv(build / "normalized/ec_accepted_measurements.tsv")}
    assert accepted["EQ-052-S"]["reading_unit"] == "mS/cm"
    assert float(accepted["EQ-052-S"]["ec_us_cm"]) == 33100.0 and float(accepted["EQ-052-S"]["ec_ds_m"]) == 33.1
    assert float(accepted["EQ-012-D"]["ec_ds_m"]) == pytest.approx(0.0392)
    assert accepted["EQ-001-S"]["sample_id"] == accepted["EQ-001-S-dup"]["sample_id"] == "V1Sr1"
    assert accepted["EQ-041-S"]["compartment"] == "Surface" and accepted["EQ-012-D"]["compartment"] == "Deep"
    graph = graph_of(build)
    values = list(graph.subjects(RDF.type, VALUE))
    assert len(values) == 140
    for value in values:
        assert list(graph.objects(value, SIO.SIO_000221)) == [UNIT]
        assert 0 < float(next(graph.objects(value, SIO.SIO_000300))) < 100
    in_graph = sorted(float(next(graph.objects(value, SIO.SIO_000300))) for value in values)
    assert in_graph == pytest.approx(sorted(float(row["ec_ds_m"]) for row in accepted.values()))


def test_pattern_links_are_asserted_in_both_directions(build: Path) -> None:
    graph = graph_of(build)
    samples = Graph().parse(ROOT / "ontology/rubalkhali_samples.owl")
    for process in graph.subjects(RDF.type, SIO.SIO_001054):
        value = next(graph.objects(process, SIO.SIO_000229))
        quality = next(graph.objects(value, SIO.SIO_000215))
        bearer = next(graph.objects(process, SIO.SIO_000230))
        assert (value, SIO.SIO_000232, process) in graph
        assert (quality, SIO.SIO_000216, value) in graph and (quality, RDF.type, QUALITY) in graph
        assert (quality, SIO.SIO_000011, bearer) in graph and (bearer, SIO.SIO_000008, quality) in graph
        assert (process, SIO.SIO_000291, None) not in graph
        assert (bearer, None, None) in samples


def test_identifiers_follow_the_registry_and_do_not_depend_on_the_specimen_link(build: Path, tmp_path: Path) -> None:
    registry = read_tsv(build / "normalized/ec_entity_registry.tsv")
    assert len({row["entity_iri"] for row in registry}) == len(registry) == 439
    for row in registry:
        digest = hashlib.sha256(row["canonical_key"].encode()).hexdigest()
        assert row["entity_iri"] == f"{KB}RAK_EC_{row['entity_role'].upper()}_{digest}"
    version = tmp_path / "version"
    shutil.copytree(VERSION_DIR, version)
    links = (version / "specimen_links.tsv").read_text().replace("V1Sr1\t", "V1Sr2\t")
    (version / "specimen_links.tsv").write_text(links)
    manifest = json.loads((version / "manifest.json").read_text())
    manifest["specimen_links"]["sha256"] = hashlib.sha256(links.encode()).hexdigest()
    (version / "manifest.json").write_text(json.dumps(manifest))
    assert run(version, tmp_path / "out").returncode == 0
    relinked = read_tsv(tmp_path / "out/normalized/ec_entity_registry.tsv")
    assert [row["entity_iri"] for row in relinked] == [row["entity_iri"] for row in registry]
    accepted = {row["workbook_id"]: row for row in read_tsv(tmp_path / "out/normalized/ec_accepted_measurements.tsv")}
    assert accepted["EQ-001-S"]["sample_id"] == "V1Sr2"


@needs_drafts
def test_a_frozen_version_needs_confirmed_specimen_links(tmp_path: Path) -> None:
    version = tmp_path / "version"
    shutil.copytree(SECOND_DRAFT, version)
    manifest = json.loads((version / "manifest.json").read_text())
    manifest["status"] = "FROZEN"
    (version / "manifest.json").write_text(json.dumps(manifest))
    result = run(version, tmp_path / "out")
    assert result.returncode != 0 and "laboratory-confirmed specimen links" in result.stderr
    links = (version / "specimen_links.tsv").read_text().replace(
        "provisional_replicate_unconfirmed\t", "confirmed_by_laboratory\tTEST")
    (version / "specimen_links.tsv").write_text(links)
    manifest["specimen_links"]["sha256"] = hashlib.sha256(links.encode()).hexdigest()
    (version / "manifest.json").write_text(json.dumps(manifest))
    result = run(version, tmp_path / "out")
    assert result.returncode != 0 and "valid check standard" in result.stderr


def test_a_changed_workbook_is_refused(tmp_path: Path) -> None:
    version = tmp_path / "version"
    shutil.copytree(VERSION_DIR, version)
    with (version / "soil_ec_workbook.xlsx").open("ab") as handle:
        handle.write(b"x")
    result = run(version, tmp_path / "out")
    assert result.returncode != 0 and "hash differs" in result.stderr


def test_terms_are_declared_with_definitions() -> None:
    terms = Graph().parse(ROOT / "ontology-src/ec_terms.ttl", format="turtle")
    definition = URIRef("http://purl.obolibrary.org/obo/IAO_0000115")
    for term in (QUALITY, VALUE, UNIT):
        assert len(list(terms.objects(term, definition))) == 1
    assert (QUALITY, URIRef("http://www.w3.org/2000/01/rdf-schema#subClassOf"),
            URIRef("http://purl.obolibrary.org/obo/PATO_0001757")) in terms


@pytest.mark.skipif(shutil.which("java") is None or shutil.which("groovy") is None, reason="needs Java and Groovy")
def test_shex_accepts_the_module_and_rejects_a_value_without_unit(build: Path, tmp_path: Path) -> None:
    result = subprocess.run([sys.executable, str(ROOT / "scripts/validation/validate_ec.py"), "--build", str(build),
                             "--evidence", str(tmp_path / "evidence")], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads((tmp_path / "evidence/validation_report.json").read_text())
    assert report["shex"] == {"conform": True, "exit_code": 0, "negative_control_rejected": True,
                              "negative_exit_code": 1, "nodes": 140}
    assert report["module_sha256"] == json.loads((ROOT / "evidence/ec/validation_report.json").read_text())["module_sha256"]

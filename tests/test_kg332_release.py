"""The published manifest of KG 3.3.2 agrees with its evidence files and with the data descriptor."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/kg-v3.3.2"


def read(name):
    return json.loads((EVIDENCE / name).read_text())


def test_manifest_agrees_with_evidence():
    manifest, parsed, loaded = read("manifest.json"), read("parsed-export.json"), read("asserted-loader-report.json")
    n = manifest["counts"]["asserted"]
    assert manifest["version"] == "3.3.2"
    assert n == parsed["quads"] == loaded["triples"] == sum(parsed["parts"].values())
    assert parsed["passed"] and read("release-checks.json")["passed"]
    assert len(read("input-modules-manifest.json")["records"]) == 18


def test_abundances_belong_to_the_assignment_alone():
    correction, streaming = read("correction-332.json"), read("streaming.json")
    checks = read("release-checks.json")
    # The five numbering messages are one gap: run RAK_P290707, withdrawn before 3.3.0, and its records.
    assert streaming["turtle_parser"]["passed"] and not streaming["execution_errors"]
    assert streaming["structural_results"]["violations"]["by_code"] == {
        f"{kind}_id_not_contiguous": 1 for kind in ("assignment", "dataset", "process", "quality", "value")}
    assert streaming["structural_results"]["category_counts"]["taxon_subjects"] == 8061
    control = read("shapes-control-331.json")["results"]
    assert [k for k, v in control.items() if not v["conform"]] == ["rubalkhali_taxonomy_abox.ttl"]
    assert correction and checks["passed"]


def test_shape_and_generator_use_the_new_pattern():
    shape = (ROOT / "shex/taxonomy.shex").read_text()
    assert "sio:SIO_000332" in shape


def test_descriptor_states_the_release():
    manifest = read("manifest.json")
    records = " ".join((ROOT / "paper/04_data_records.tex").read_text().split())
    usage = (ROOT / "paper/06_usage.tex").read_text()
    assert f"{manifest['counts']['asserted']:,} asserted triples in 18 RDF modules" in records
    assert manifest["graphs"]["asserted"] in usage
    assert manifest["doi"].rsplit("/", 2)[-2] + "/" + manifest["doi"].rsplit("/", 1)[-1] in usage

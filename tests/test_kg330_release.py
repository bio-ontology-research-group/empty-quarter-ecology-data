"""The published manifest of KG 3.3.0 agrees with its evidence files and with the data descriptor."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/kg-v3.3.0"


def read(name):
    return json.loads((EVIDENCE / name).read_text())


def test_manifest_agrees_with_evidence():
    manifest, parsed, loaded = read("manifest.json"), read("parsed-export.json"), read("asserted-loader-report.json")
    n = manifest["counts"]["asserted"]
    assert manifest["version"] == "3.3.0"
    assert n == parsed["quads"] == loaded["triples"] == sum(parsed["parts"].values())
    assert parsed["passed"] and read("release-checks.json")["passed"]
    assert len(read("input-modules-manifest.json")["records"]) == 18
    assert manifest["counts"]["pangenome"] == 85174


def test_descriptor_states_the_release():
    manifest = read("manifest.json")
    records = " ".join((ROOT / "paper/04_data_records.tex").read_text().split())
    usage = (ROOT / "paper/06_usage.tex").read_text()
    assert f"{manifest['counts']['asserted']:,} asserted triples in 18 RDF modules" in records
    assert manifest["graphs"]["asserted"] in usage
    assert manifest["doi"].rsplit("/", 2)[-2] + "/" + manifest["doi"].rsplit("/", 1)[-1] in usage

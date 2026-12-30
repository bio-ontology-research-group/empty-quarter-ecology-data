"""The published manifest of KG 3.3.1 agrees with its evidence files."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/kg-v3.3.1"


def read(name):
    return json.loads((EVIDENCE / name).read_text())


def test_manifest_agrees_with_evidence():
    manifest, parsed, loaded = read("manifest.json"), read("parsed-export.json"), read("asserted-loader-report.json")
    n = manifest["counts"]["asserted"]
    assert manifest["version"] == "3.3.1"
    assert n == parsed["quads"] == loaded["triples"] == sum(parsed["parts"].values())
    assert parsed["passed"] and read("release-checks.json")["passed"]
    assert len(read("input-modules-manifest.json")["records"]) == 18


def test_shape_requires_the_unit_and_the_generator_writes_it():
    assert "sio:SIO_000221 [obo:UO_0000187]" in (ROOT / "shex/xrf.shex").read_text()
    generator = (ROOT / "scripts/rdf/generate_xrf_abox.groovy").read_text()
    assert 'UO + "0000187"' in generator and generator.count("(hasUnit, ") == 3

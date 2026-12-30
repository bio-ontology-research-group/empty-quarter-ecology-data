#!/usr/bin/env python3
"""ShEx conformance of the corrected modules: every record of the small modules, one run of the amplicon profiles.
  python check_shapes.py --modules DIR --shex DIR --validator ShexValidate.java --jena 'LIB/*' --out DIR
"""
import argparse, json, subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from rdflib import Graph, URIRef
from rdflib.namespace import RDF
from check_consistency import taxonomy_slice, KB, SIO

R = lambda n: KB + "RAK_" + n
SHAPES = {
    "rubalkhali_measurements.owl": ("measurements.shex", {R("0000018"): "ExpeditionShape", R("0000003"): "VisitShape", **{
        R("000000" + n): "MeasurementProcessShape" for n in "6789"}}),
    "rubalkhali_samples.owl": ("samples.shex", {R("0000024"): "SamplingProcessShape", SIO + "001418": "SampleShape"}),
    "rubalkhali_xrf.owl": ("xrf.shex", {R("0000025"): "XRFProcessShape"}),
    "rubalkhali_dna.owl": ("dna.shex", {R("0000040"): "DNAExtractShape", R("0000309"): "ExtractionProcessShape",
        R("0000041"): "MeasurementProcessShape", R("0000043"): "DNAConcentrationQualityShape",
        R("0000044"): "DNAConcentrationValueShape"}),
    "rubalkhali_qc.owl": ("qc.shex", {R("0000200"): "SequencingQCProcessShape"}),
    "rubalkhali_controls.ttl": ("controls.shex", {R("0000300"): "ControlMaterialShape",
        R("0000309"): "ExtractionProcessShape", R("0000311"): "PCRProcessShape", R("0000308"): "LaboratoryBatchShape",
        R("0000318"): "ControlFASTQShape"}),
    "rubalkhali_ph_eq_ph_shared_v1_0_1.ttl": ("ph_measurements.shex", {SIO + "001054": "PHMeasurementProcessShape",
        SIO + "001089": "PHMeasurementValueShape", SIO + "000999": "PHSessionShape"}),
    "rubalkhali_ec_eq_ec_shared_v1_0_0.ttl": ("ec_measurements.shex", {SIO + "001054": "ECMeasurementProcessShape"}),
    "rubalkhali_taxonomy_abox.ttl": ("taxonomy.shex", {R("0000081"): "TaxonomicAssignmentShape",
        R("0000076"): "AbsoluteAbundanceValueShape", R("0000073"): "RelativeAbundanceValueShape"}),
}


def check(job):
    a, name = job
    shex, shapes = SHAPES[name]
    shex = (a.shex / shex).resolve()
    path = a.modules / name
    data = a.out / (name + ".ttl")
    if "taxonomy" in name:
        g = taxonomy_slice(path)
    else:
        g = Graph().parse(path, format="xml" if path.suffix == ".owl" else "turtle")
    g.serialize(data, format="turtle")
    base = next((l.split("<")[1].split(">")[0] for l in shex.read_text().splitlines()
                 if l.upper().startswith("BASE")), shex.as_uri()).rstrip("#")
    entries, n = [], {}
    for cls, shape in shapes.items():
        nodes = sorted(set(g.subjects(RDF.type, URIRef(cls))))
        n[shape] = len(nodes)
        entries += [f"<{x}>@<{base}#{shape}>" for x in nodes]
    m = a.out / (name + ".shexmap")
    m.write_text(",\n".join(entries))
    r = subprocess.run(["java", "--source", "21", "-Xmx8g", "-cp", a.jena, str(a.validator), str(data), str(shex), str(m)],
                       capture_output=True, text=True)
    return name, dict(conform=r.returncode == 0 and r.stdout.startswith("CONFORM") and all(n.values()), nodes=n,
                      message="\n".join(l for l in (r.stdout + r.stderr).splitlines()[1:] if not l.endswith("Status = conformant"))[:1500])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for x in ("modules", "shex", "validator", "out"):
        ap.add_argument("--" + x, type=Path, required=True)
    ap.add_argument("--jena", required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(8) as pool:
        results = dict(pool.map(check, [(a, n) for n in SHAPES]))
    passed = all(r["conform"] for r in results.values())
    (a.out / "shapes.json").write_text(json.dumps(dict(passed=passed, results=results), indent=2) + "\n")
    print(json.dumps(results, indent=1), "\nPASSED" if passed else "\nFAILED")
    raise SystemExit(0 if passed else 1)

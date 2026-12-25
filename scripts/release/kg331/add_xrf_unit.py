#!/usr/bin/env python3
"""Module correction of KG 3.3.1, applied to the frozen XRF module of KG 3.3.0: every XRF value has the unit percent.

  python add_xrf_unit.py --source <scientific of 3.3.0> --out <dir>

In each field session the elements and the light-element remainder add up to 100, and silica is silicon multiplied by
the oxide-to-element mass ratio in all records but one. Both are checked here before the unit is written.
"""
import argparse, hashlib, json, re
from collections import defaultdict
from pathlib import Path

KB, SIO, OBO = "https://rubalkhali.science/kb/RAK_", "http://semanticscience.org/resource/SIO_", "http://purl.obolibrary.org/obo/"
MODULE, VALUES = "rubalkhali_xrf.owl", 19763
SOURCE_SHA = "d55e40649ea2c2f210e6bb6ecb95575e58d0ee431640fa6e71663c25945a1446"
PERCENT = OBO + "UO_0000187"
# id -> new definition
DEFINITIONS = {
    "RAK_0000030": "A measurement value giving the percentage by mass of a chemical analyte in a material, as reported by "
                   "an X-ray fluorescence analyser.",
    "RAK_2000012": "A data property relating a measurement value to its number: the percentage by mass of a chemical "
                   "analyte in a material.",
    "RAK_2000013": "A data property relating a measurement value to the error reported for it by the instrument, in the "
                   "unit of the value.",
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def correct_ontology(g):
    """New wording of three definitions of the project ontology; returns the changed term ids."""
    from rdflib import Literal, URIRef
    from rdflib.namespace import DCTERMS, SKOS
    for i, text in DEFINITIONS.items():
        t = URIRef(KB + i[4:])
        for p in (URIRef(OBO + "IAO_0000115"), SKOS.definition):
            old = list(g.objects(t, p))
            if len(old) != 1:
                raise SystemExit(f"{i}: {len(old)} definitions")
            g.remove((t, p, None))
            g.add((t, p, Literal(text, lang=old[0].language)))
        g.remove((t, DCTERMS.description, None))
    return sorted(DEFINITIONS)


def main():
    from rdflib import Graph, URIRef
    from rdflib.namespace import OWL, RDF, RDFS
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--source", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args()
    if sha(a.source / MODULE) != SOURCE_SHA:
        raise SystemExit("not the XRF module of release 3.3.0")
    s, k = lambda n: URIRef(SIO + n), lambda n: URIRef(KB + n)
    g = Graph().parse(a.source / MODULE, format="xml")
    before = set(g)
    if (None, s("000221"), None) in g:
        raise SystemExit("a value has a unit already")
    values = dict(g.subject_objects(k("2000012")))
    runs = defaultdict(dict)
    for v, x in values.items():
        runs[g.value(v, s("000232"))][str(g.value(v, RDFS.label)).split(" measurement value")[0]] = float(x)
    # evidence for the unit
    oxide = re.compile(r"[A-Z][a-z]?\d*O\d*$")
    field = [r for p, r in runs.items() if (p, s("000061"), None) in g]
    sums = [sum(x for n, x in r.items() if not oxide.match(n)) for r in field]
    if len(field) != 71 or not all(99.9 < x < 100.1 for x in sums):
        raise SystemExit(f"field sessions do not add up to 100: {sorted(sums)}")
    silica = {p: r["SiO2"] / r["Si"] for p, r in runs.items() if "Si" in r and "SiO2" in r}
    other = [str(g.value(p, RDFS.label)) for p, x in silica.items() if not 2.03 < x < 2.25]    # 60.084 / 28.086 = 2.139
    # sample V1Dr1: the instrument export itself gives Si 41.4 and SiO2 41.5
    if len(silica) != 795 or len(other) != 1 or "V1Dr1" not in other[0]:
        raise SystemExit(f"silica and silicon differ from the mass ratio: {other}")
    if not all(float(x) > 0 for x in values.values()):
        raise SystemExit("value that is not positive")
    for v in values:
        g.add((v, s("000221"), URIRef(PERCENT)))
    g.add((s("000221"), RDF.type, OWL.ObjectProperty))
    g.add((URIRef(PERCENT), RDF.type, OWL.NamedIndividual))
    if len(values) != VALUES or before - set(g) or len(g) != len(before) + VALUES + 2:
        raise SystemExit("unexpected number of edits")
    a.out.mkdir(parents=True, exist_ok=True)
    g.serialize(a.out / MODULE, format="xml")
    if set(Graph().parse(a.out / MODULE, format="xml")) != set(g):
        raise SystemExit("written file differs from the graph")
    report = {MODULE: dict(values_with_unit_percent=len(values), field_sessions_adding_up_to_100=len(field),
                           records_with_silica_at_the_mass_ratio=len(silica) - len(other), triples=len(g), sha256=sha(a.out / MODULE))}
    (a.out / "correction-331.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""OWL consistency of both graphs with SIO 1.64 on representative records (HermiT, from the ROBOT jar).

One case per module: the schema with one record of every kind (same classes, same properties) and the records they
link to (at most three links per property); for the amplicon profiles one run at domain rank. The pangenome modules
are treated alike. Each negative control puts one of the corrected faults back and must be rejected.
  python check_consistency.py --ontology rubalkhali.owl --modules DIR --rakpr DIR --robot robot.jar --out DIR
"""
import argparse, json, subprocess
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from rdflib import Graph, URIRef, BNode, Literal
from rdflib.collection import Collection
from rdflib.namespace import RDF, RDFS, OWL, XSD

KB, SIO, OBO = "https://rubalkhali.science/kb/", "http://semanticscience.org/resource/SIO_", "http://purl.obolibrary.org/obo/"
k, s = lambda x: URIRef(KB + x), lambda x: URIRef(SIO + x)
META = {OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty, OWL.Ontology, RDFS.Datatype}


def representatives(path, hops=2):
    g = Graph().parse(path, format="xml" if path.suffix == ".owl" else "turtle")
    kinds = {}
    for x in sorted(x for x in set(g.subjects()) if isinstance(x, URIRef)):
        types = frozenset(t for t in g.objects(x, RDF.type) if isinstance(t, URIRef))
        if types & META:
            continue
        kinds.setdefault((types if not any("NCBITaxon" in t for t in types) else "organism",
                          frozenset(g.predicates(x))), x)
    keep, frontier = set(), set(kinds.values())
    for _ in range(hops):
        keep |= frontier
        frontier = {o for x in frontier for q in set(g.predicates(x)) for p, o in
                    [(q, o) for o in sorted(o for o in g.objects(x, q) if isinstance(o, URIRef))[:3]]
                    if isinstance(o, URIRef) and p != RDF.type and p not in (s("000008"), s("000059"), s("000229"))} - keep
    out = Graph()

    def copy(x):
        links = {}                       # at most three links per property: enough to show a second value
        for p, o in sorted(g.predicate_objects(x)):
            if isinstance(o, URIRef) and p != RDF.type:
                links[p] = links.get(p, 0) + 1
                if links[p] > 3:
                    continue
            out.add((x, p, o))
            if isinstance(o, BNode) and (o, None, None) not in out:
                copy(o)
    for x in keep:
        copy(x)
    return out, len(kinds)


def module_records(path):
    if "taxonomy" in path.name:
        return taxonomy_slice(path), 1
    return representatives(path)


def taxonomy_slice(path):
    """The first amplicon run with its domain-level datasets."""
    g = Graph()
    run, ds = f"<{KB}RAK_P290001>", (f"<{KB}RAK_7740001>", f"<{KB}RAK_7740002>")
    numbers = {f"{i:08d}" for i in range(1, 5)}
    subjects = {run, *ds, f"<{KB}RAK_L000012>", *(f"<{KB}RAK_{t}{n}>" for t in ("V", "Q") for n in numbers),
                f"<{KB}RAK_TA00000001>", f"<{KB}RAK_TA00000002>"}
    grep = subprocess.run(["grep", "-F", "-f", "-", str(path)], input="\n".join("RAK_" + x.split("RAK_")[1] + " <"
                          for x in sorted(subjects)), capture_output=True, text=True).stdout
    g.parse(data="\n".join(l for l in grep.splitlines() if l.split(" ", 1)[0] in subjects), format="nt")
    return g


def prepare(schema, data):
    """Schema and records in one graph, every term they use declared."""
    base = schema + data
    for t in list(base.subjects(RDF.type, OWL.Ontology)):
        base.remove((t, None, None))
    for t in set(base.predicates()) - {RDF.type}:
        if str(t).startswith((KB, SIO)) and not (set(base.objects(t, RDF.type)) & META):
            literal = any(isinstance(o, Literal) for o in base.objects(None, t))
            base.add((t, RDF.type, OWL.DatatypeProperty if literal else OWL.ObjectProperty))
    for o in set(base.objects(None, RDF.type)):
        if isinstance(o, URIRef) and str(o).startswith((KB, OBO, SIO)):
            base.add((o, RDF.type, OWL.Class))
    return base


def chain(g):
    b = BNode()
    Collection(g, b, [s("000068"), s("000291")])
    g.add((s("000291"), OWL.propertyChainAxiom, b))


def has_value(*props):
    def edit(g):
        for x in props:
            g.add((k(x), RDFS.subPropertyOf, s("000300")))
    return edit


def lineage(g):
    has_value("RAK_2000025")(g)
    g.add((k("RAK_V00000001"), k("RAK_2000025"), Literal("Domain: Bacteria")))


def ph_unit(g):
    v = next(g.subjects(RDF.type, s("001089")))
    g.add((s("000221"), RDF.type, OWL.ObjectProperty))
    g.add((v, s("000221"), URIRef(OBO + "UO_0000196")))


def time_text(g):
    v = next(g.subjects(k("RAK_2000006"), None))
    g.remove((v, k("RAK_2000006"), None))
    g.add((v, k("RAK_2000006"), Literal("2023-03-17T07:58")))


# name -> (module, edit that puts the fault back)
CONTROLS = {
    "control_1_run_typed_as_workflow": ("rubalkhali_taxonomy_abox.ttl",
                                        lambda g: g.add((k("RAK_P290001"), RDF.type, k("RAK_0000071")))),
    "control_1_assembly_run_as_workflow": ("rubalkhali_genome_bridge_v1.1.0.ttl",
                                           lambda g: g.add((k("RAK_0000602"), RDFS.subClassOf, k("RAK_0000070")))),
    "control_3_lineage_on_count": ("rubalkhali_taxonomy_abox.ttl", lineage),
    "control_3_xrf_error_as_value": ("rubalkhali_xrf.owl", has_value("RAK_2000013")),
    "control_3_interval_ends_as_values": ("rubalkhali_measurements.owl", has_value("RAK_2000010", "RAK_2000011")),
    "control_5_abundance_quality_as_text": ("rubalkhali_taxonomy_abox.ttl",
                                            lambda g: g.add((k("RAK_0000078"), RDFS.subClassOf, s("000651")))),
    "control_7_target_chain": ("schema", chain),
    "control_7_target_chain_pangenome": ("rakpr_sites_env_samples.ttl", chain),
    "control_ph_with_unit": ("rubalkhali_ph_eq_ph_shared_v1_0_1.ttl", ph_unit),
    "control_visit_time_as_text": ("rubalkhali_measurements.owl", time_text)}


def main():
    a = argparse.ArgumentParser(description=__doc__)
    for n in ("ontology", "modules", "rakpr", "robot", "out"):
        a.add_argument("--" + n, required=True, type=Path)
    a.add_argument("--combined", action="store_true", help="records of all modules in one case (long run)")
    a = a.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    schema = Graph().parse(a.ontology, format="xml") + Graph().parse(a.rakpr / "rakpr_tbox.ttl", format="turtle")
    paths = [p for p in sorted(a.modules.iterdir()) if p.name.startswith("rubalkhali_")]
    paths += [p for p in sorted(a.rakpr.glob("rakpr_*.ttl")) if p.name not in ("rakpr_tbox.ttl", "rakpr_merged.ttl")]
    with ProcessPoolExecutor(20) as pool:
        parts = dict(zip([p.name for p in paths], pool.map(module_records, paths)))
    kinds = {n: c for n, (_, c) in parts.items()}
    if a.combined:
        everything = Graph()
        for g, _ in parts.values():
            everything += g
        cases = {"combined": prepare(schema, everything)}
    else:
        cases = {"schema": prepare(schema, Graph())}
        cases.update({n: prepare(schema, g) for n, (g, _) in parts.items()})
        for name, (module, edit) in CONTROLS.items():
            g = Graph() + cases[module]
            edit(g)
            cases[name] = g

    def reason(item):
        name, g = item
        path = a.out / f"{name}.rdf"
        g.serialize(path, format="xml")
        run = subprocess.run(["java", "-Xmx" + ("48g" if a.combined else "8g"), "-cp", str(a.robot),
                              str(Path(__file__).with_name("HermitCheck.java")), str(path), str(a.modules / "sio.owl")],
                             capture_output=True, text=True, timeout=None if a.combined else 400)
        lines = [l for l in run.stdout.splitlines() if l.startswith(("CONSISTENT", "INCONSISTENT", "UNSATISFIABLE", "REJECTED"))]
        result = dict(accepted=run.returncode == 0, message=lines[-1] if lines else "no answer: " + run.stderr[-300:])
        print(name, result, flush=True)
        return name, result
    with ThreadPoolExecutor(32) as pool:
        results = dict(pool.map(reason, cases.items()))
    passed = all(not r["accepted"] and not r["message"].startswith("no answer") if n in CONTROLS else r["accepted"]
                 for n, r in results.items())
    report = dict(passed=passed, reasoner="HermiT", sio="1.64", record_kinds=kinds, results=results)
    (a.out / ("consistency-combined.json" if a.combined else "consistency.json")).write_text(json.dumps(report, indent=2) + "\n")
    print("PASSED" if passed else "FAILED")
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()

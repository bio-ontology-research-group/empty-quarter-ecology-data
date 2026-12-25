#!/usr/bin/env python3
"""Module corrections of KG 3.3.0, applied to the frozen modules of KG 3.2.0.

  python migrate_sio164.py small    --source <scientific of 3.2.0> --sio <sio-release.owl 1.64> --out <dir>
  python migrate_sio164.py taxonomy --source <scientific of 3.2.0> --out <dir>

Follows the co-author review of 23 December 2026 (docs/KG_V3_3_0_CORRECTIONS.md). Every edit has an
expected count; the script stops when a count differs, so it can only run on the modules it was written for.
"""
import argparse, hashlib, json, re, shutil
from pathlib import Path

KB = "https://rubalkhali.science/kb/"
SIO = "http://semanticscience.org/resource/SIO_"
OBO = "http://purl.obolibrary.org/obo/"
SIO_SHA = "b06eed118ff809099c1e3772f6b83958264d031a496619f62bf0b0b0b9f6ffce"
AIR_TEXT = "Air temperature, measured about 1 m above the ground surface."

# id -> (label, parent, definition)
NEW_TERMS = {
    "RAK_0000079": ("bioinformatic workflow run", SIO + "000999",
                    "A procedure execution in which the steps of a bioinformatic workflow are carried out on input data."),
    "RAK_0000080": ("16S amplicon processing run", KB + "RAK_0000079",
                    "A bioinformatic workflow run in which a 16S rRNA amplicon processing workflow is applied to the "
                    "sequence reads of one sequencing run."),
    "RAK_0000081": ("taxonomic assignment", SIO + "000015",
                    "An information content entity stating that sequence reads of a FASTQ dataset were assigned to a "
                    "taxon at a given rank. It carries the taxonomic lineage and has the abundance qualities of the "
                    "taxon in that dataset as attributes."),
    "RAK_0000082": ("near-surface air at a sampling site", SIO + "000004",
                    "The air at a sampling site, about 1 m above the ground surface, during a site visit."),
}
# id -> (parents to remove, parents to add, new definition)
PARENTS = {
    "RAK_0000309": ([SIO + "000994"], [SIO + "000999"], "A procedure execution in which DNA is extracted from a sample."),
    "RAK_0000311": ([SIO + "000994"], [SIO + "000999"],
                    "A procedure execution in which target DNA is amplified by the polymerase chain reaction."),
    "RAK_0000072": ([SIO + "000651"], [SIO + "000005"],
                    "A quality of a taxonomic assignment: the proportion of the assigned reads of a dataset that "
                    "belong to the taxon."),
    "RAK_0000078": ([SIO + "000651"], [SIO + "000005"],
                    "A quality of a taxonomic assignment: the number of reads of a dataset assigned to the taxon."),
    "RAK_0000073": ([SIO + "000070"], [SIO + "000257"],
                    "A dimensionless quantity giving the reads assigned to a taxon as a fraction of the assigned "
                    "reads of a dataset."),
    "RAK_0000076": ([SIO + "000070"], [SIO + "000794"], "A count of the sequence reads of a dataset assigned to a taxon."),
    "RAK_0000029": ([SIO + "001088", OBO + "PATO_0000033"], [SIO + "000005", OBO + "PATO_0001470"],
                    "A quality of a material: the proportion by mass of a chemical analyte in it, as reported by an "
                    "X-ray fluorescence analyser. The label follows the wording of the instrument exports."),
    "RAK_0000204": ([OBO + "PATO_0000033"], [SIO + "000005", OBO + "PATO_0001470"],
                    "A quality of a set of sequence reads: the proportion of bases that are guanine or cytosine."),
    "RAK_0000210": ([OBO + "PATO_0000122"], [SIO + "000005", OBO + "PATO_0000070"],
                    "A quality of a set of sequence reads: the number of base positions per read."),
    "RAK_0000216": ([SIO + "001088"], [SIO + "000070"],
                    "A measurement value giving the percentage of bases in a set of sequence reads that are guanine or cytosine."),
    "RAK_0000222": ([SIO + "000041"], [SIO + "000794"], "A count of the base positions per sequence read."),
    "RAK_0000602": ([KB + "RAK_0000070"], [KB + "RAK_0000079"],
                    "A bioinformatic workflow run that assembles the shotgun reads of one library de novo "
                    "into contigs, producing a metagenome assembly."),
    "RAK_0000603": ([KB + "RAK_0000070"], [KB + "RAK_0000079"],
                    "A bioinformatic workflow run that groups the contigs of a metagenome assembly into "
                    "genome bins, refines and quality-filters the bins and outputs metagenome-assembled genomes."),
    "RAK_0000609": ([KB + "RAK_0000070"], [KB + "RAK_0000079"],
                    "A bioinformatic workflow run that aligns the shotgun reads of one library to a set "
                    "of reference genomes and reports the fraction of reads assigned to each genome."),
}
# data properties that are no longer 'has value' (functional in SIO), with their domain
NOT_HAS_VALUE = {
    "RAK_2000010": (SIO + "000391", "A data property relating a time measurement to the start of the interval it describes."),
    "RAK_2000011": (SIO + "000391", "A data property relating a time measurement to the end of the interval it describes."),
    "RAK_2000013": (SIO + "000070", "A data property relating a measurement value to the error reported for it by the instrument."),
    "RAK_2000025": (None, "A data property relating a taxonomic assignment or a genome to its taxonomic lineage, "
                          "written as a string of rank names."),
}


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 23), b""):
            h.update(b)
    return h.hexdigest()


def expect(name, got, want):
    if got != want:
        raise SystemExit(f"{name}: {got} edits, expected {want}")
    return got


def correct_ontology(g):
    """Edit the project ontology (3.2.0 terms) in place; returns the changed term ids."""
    from rdflib import Literal, URIRef, BNode
    from rdflib.namespace import RDF, RDFS, OWL, DCTERMS, SKOS
    IAO = URIRef(OBO + "IAO_0000115")
    changed = set()

    def define(term, text):
        for p in (IAO, SKOS.definition):
            old = list(g.objects(term, p))
            g.remove((term, p, None))
            g.add((term, p, Literal(text, lang=old[0].language if old else "en")))
        g.remove((term, DCTERMS.description, None))
        changed.add(str(term).split("/")[-1])

    for i, (label, parent, text) in NEW_TERMS.items():
        t = URIRef(KB + i)
        if (t, None, None) in g:
            raise SystemExit(f"identifier in use: {i}")
        g.add((t, RDF.type, OWL.Class)); g.add((t, RDFS.label, Literal(label)))
        g.add((t, RDFS.subClassOf, URIRef(parent)))
        define(t, text)
    for i, (drop, add, text) in PARENTS.items():
        t = URIRef(KB + i)
        for p in drop:
            if (t, RDFS.subClassOf, URIRef(p)) not in g:
                raise SystemExit(f"{i} lacks parent {p}")
            g.remove((t, RDFS.subClassOf, URIRef(p)))
        for p in add:
            g.add((t, RDFS.subClassOf, URIRef(p)))
        if text:
            define(t, text)
        changed.add(i)
    for i, (domain, text) in NOT_HAS_VALUE.items():
        t = URIRef(KB + i)
        if (t, RDFS.subPropertyOf, URIRef(SIO + "000300")) not in g:
            raise SystemExit(f"{i} is not a kind of 'has value'")
        g.remove((t, RDFS.subPropertyOf, None)); g.remove((t, RDFS.domain, None))
        if domain:
            g.add((t, RDFS.domain, URIRef(domain)))
        define(t, text)
    # domains that named the property 'has value' where a class is required
    punned = list(g.subjects(RDFS.domain, URIRef(SIO + "000300")))
    for t in punned:
        g.remove((t, RDFS.domain, URIRef(SIO + "000300")))
        if not str(t).endswith("RAK_2000017"):      # nucleotide sequence: not a measurement value
            g.add((t, RDFS.domain, URIRef(SIO + "000070")))
        changed.add(str(t).split("/")[-1])
    expect("domains", len(punned), 14)
    # 'part of' o 'has target' -> 'has target'
    target, removed = URIRef(SIO + "000291"), 0
    for node in list(g.objects(target, OWL.propertyChainAxiom)):
        if list(g.items(node)) != [URIRef(SIO + "000068"), target]:
            raise SystemExit("unexpected chain on 'has target'")
        g.remove((target, OWL.propertyChainAxiom, node))
        while isinstance(node, BNode):
            rest = g.value(node, RDF.rest)
            g.remove((node, None, None))
            node = rest
        removed += 1
    expect("target chain", removed, 1)
    # quality -> value -> process -> target or input: every link they derive is a record already, and they put the
    # graph outside OWL 2 DL ('has attribute' becomes non-simple, SIO_000753 has a cardinality on it)
    bearer, removed = URIRef(SIO + "000011"), 0
    for node in list(g.objects(bearer, OWL.propertyChainAxiom)):
        if [str(x)[-6:] for x in g.items(node)] not in (["000216", "000232", "000291"], ["000216", "000232", "000230"]):
            raise SystemExit("unexpected chain on 'is attribute of'")
        g.remove((bearer, OWL.propertyChainAxiom, node))
        while isinstance(node, BNode):
            rest = g.value(node, RDF.rest)
            g.remove((node, None, None))
            node = rest
        removed += 1
    expect("measurement chains", removed, 2)
    return sorted(changed)


def move_run_classes(g, classes):
    """Assembly, binning and read-mapping runs become kinds of workflow run, in axiom and definition."""
    from rdflib import Literal, URIRef
    from rdflib.namespace import RDFS
    n = 0
    for c in (URIRef(KB + x) for x in classes):
        if (c, RDFS.subClassOf, URIRef(KB + "RAK_0000070")) in g:
            g.remove((c, RDFS.subClassOf, URIRef(KB + "RAK_0000070")))
            g.add((c, RDFS.subClassOf, URIRef(KB + "RAK_0000079")))
            n += 1
        for p, o in list(g.predicate_objects(c)):
            if str(o).startswith("A bioinformatic workflow that "):
                g.remove((c, p, o))
                g.add((c, p, Literal(str(o).replace("workflow that", "workflow run that", 1), lang=o.language)))
    return n


def relocate(g, name, sites=0, inputs=0, origins=0):
    """'has target' only for what a process changes: a site is a location, a measured thing an input.

    A sample is no longer derived from the site; its sampling process is located there.
    """
    from rdflib import URIRef
    from rdflib.namespace import RDF, OWL
    s = lambda n: URIRef(SIO + n)
    site = re.compile(re.escape(KB) + r"RAK_1000\d{3}$")
    measuring = {s("001054"), URIRef(KB + "RAK_0000041")}
    located = measured = derived = 0
    for p, x in list(g.subject_objects(s("000291"))):
        g.remove((p, s("000291"), x))
        if site.match(str(x)):
            g.add((p, s("000061"), x))
            located += 1
        elif measuring & set(g.objects(p, RDF.type)):
            g.add((p, s("000230"), x))
            if (x, s("000008"), None) not in g:
                raise SystemExit(f"{p}: measured thing without a quality")
            measured += 1
        else:
            raise SystemExit(f"{name}: unexpected target of {p}")
    for x, y in list(g.subject_objects(s("000244"))):
        if site.match(str(y)):
            g.remove((x, s("000244"), y))
            derived += 1
    expect(name + " locations", located, sites)
    expect(name + " inputs", measured, inputs)
    expect(name + " origins", derived, origins)
    for p in ("000291", "000244"):                      # declarations no record uses any more
        if (None, s(p), None) not in g:
            g.remove((s(p), None, None))
    if name.endswith(".owl"):
        for p, used in (("000061", sites), ("000230", inputs)):
            if used:
                g.add((s(p), RDF.type, OWL.ObjectProperty))
    return dict(processes_located_in_site=located, measured_things_as_input=measured, samples_not_derived_from_site=derived)


def small(a):
    from rdflib import Graph, Literal, URIRef
    from rdflib.namespace import RDF, RDFS, DCTERMS
    src, out = Path(a.source), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    s = lambda n: URIRef(SIO + n)
    k = lambda n: URIRef(KB + n)
    report = {}

    def load(name):
        return Graph().parse(src / name, format="xml" if name.endswith(".owl") else "turtle")

    def save(g, name, counts):
        fmt = "xml" if name.endswith(".owl") else "turtle"
        g.serialize(out / name, format=fmt)
        if set(Graph().parse(out / name, format=fmt)) != set(g):
            raise SystemExit(f"{name}: written file differs from the graph")
        report[name] = dict(counts, triples=len(g), sha256=sha(out / name))
        print(name, report[name], flush=True)

    def retype(g, name, old, new, want, cls=None):
        n = 0
        for x in list(g.subjects(RDF.type, s(old))):
            g.remove((x, RDF.type, s(old)))
            if new:
                g.add((x, RDF.type, s(new)))
            elif cls and not (set(g.objects(x, RDF.type)) & {k(c) for c in cls}):
                raise SystemExit(f"{x} would lose its only class")
            n += 1
        g.remove((s(old), RDF.type, None))     # declaration of the class no record uses any more
        return expect(name, n, want)

    if sha(a.sio) != SIO_SHA:
        raise SystemExit("not the reviewed SIO 1.64 file")
    shutil.copyfile(a.sio, out / "sio.owl")
    report["sio.owl"] = dict(version="1.64", sha256=SIO_SHA)

    g = load("rubalkhali_dna.owl")
    save(g, "rubalkhali_dna.owl", dict(experiment_type_removed=retype(g, "dna", "000994", None, 1647, ["RAK_0000309"]),
                                       **relocate(g, "rubalkhali_dna.owl", inputs=993)))
    for name, counts in (("rubalkhali_samples.owl", dict(sites=1004, origins=2516)), ("rubalkhali_xrf.owl", dict(sites=71))):
        g = load(name)
        save(g, name, relocate(g, name, **counts))
    g = load("rubalkhali_controls.ttl")
    save(g, "rubalkhali_controls.ttl", dict(experiment_type_removed=retype(
        g, "controls", "000994", None, a.controls, ["RAK_0000309", "RAK_0000311"])))
    for name, want in (("rubalkhali_ph_eq_ph_shared_v1_0_1.ttl", 29), ("rubalkhali_ec_eq_ec_shared_v1_0_0.ttl", 13)):
        g = load(name)
        counts = dict(sessions_as_procedure_execution=retype(g, name, "000994", "000999", want))
        if "_ph_" in name:                 # SIO pH is a dimensionless quantity: no unit
            values = set(g.subjects(RDF.type, s("001089")))
            for v in values:
                if list(g.objects(v, s("000221"))) != [URIRef(OBO + "UO_0000196")]:
                    raise SystemExit(f"unexpected unit of {v}")
                g.remove((v, s("000221"), None))
            if not values:
                raise SystemExit("no pH values")
            counts["ph_units_removed"] = len(values)
        counts.update(relocate(g, name, inputs=712 if "_ph_" in name else 140))
        save(g, name, counts)

    # assembly and binning runs are executions
    name = "rubalkhali_genome_bridge_v1.1.0.ttl"
    g = load(name)
    n = move_run_classes(g, ("RAK_0000602", "RAK_0000603", "RAK_0000609"))
    save(g, name, dict(run_classes_moved=expect("bridge", n, 3)))

    # base positions and reads are counts: SIO counts carry no unit
    name = "rubalkhali_qc.owl"
    g, n = load(name), 0
    for c in ("RAK_0000214", "RAK_0000215", "RAK_0000223", "RAK_0000224"):
        for v in list(g.subjects(RDF.type, k(c))):
            units = list(g.objects(v, s("000221")))
            if len(units) != 1:
                raise SystemExit(f"{v}: {len(units)} units")
            g.remove((v, s("000221"), None))
            n += 1
    for unit in ("UO_0000189", "UO_0000244"):  # declarations of units no value uses any more
        if (None, s("000221"), URIRef(OBO + unit)) in g:
            raise SystemExit(f"unit still in use: {unit}")
        g.remove((URIRef(OBO + unit), None, None))
    for p in ("RAK_2000080", "RAK_2000081"):
        for v, x in list(g.subject_objects(k(p))):
            if float(x) != int(float(x)):
                raise SystemExit("read length is not whole")
            g.remove((v, k(p), x)); g.add((v, k(p), Literal(int(float(x)))))
    save(g, name, dict(units_removed_from_counts=expect("qc", n, 2188)))

    # temperature: of the air about 1 m above the ground (R. Hoehndorf, 25 December 2026)
    name = "rubalkhali_measurements.owl"
    g, n = load(name), 0
    seen = set()
    for value in sorted(g.subjects(RDF.type, k("RAK_0000010"))):
        q, proc = g.value(value, s("000215")), g.value(value, s("000232"))
        site, visit = g.value(q, s("000011")), g.value(proc, s("000068"))
        if not (q and proc and site and visit) or g.value(visit, s("000291")) != site or visit in seen:
            raise SystemExit(f"unexpected temperature record {value}")
        seen.add(visit)
        air = k("RAK_AIR_" + str(visit).split("RAK_")[1])
        if (site, s("000008"), q) not in g or list(g.objects(value, DCTERMS.description)) != [Literal("Surface temperature.")]:
            raise SystemExit(f"unexpected temperature record {value}")
        g.remove((site, s("000008"), q)); g.remove((q, s("000011"), site))
        g.remove((value, DCTERMS.description, None))
        g.add((value, DCTERMS.description, Literal(AIR_TEXT)))
        g.add((air, RDF.type, URIRef("http://www.w3.org/2002/07/owl#NamedIndividual")))
        g.add((air, RDF.type, k("RAK_0000082")))
        g.add((air, RDFS.label, Literal(f"Near-surface air: {g.value(visit, RDFS.label)}")))
        g.add((air, s("000061"), site)); g.add((air, s("000008"), q)); g.add((q, s("000011"), air))
        g.add((proc, s("000230"), air))
        n += 1
    from rdflib.namespace import OWL, XSD
    times = 0
    for v, x in list(g.subject_objects(k("RAK_2000006"))):      # SIO measurement values take xsd:dateTime
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", str(x)):
            raise SystemExit(f"unexpected time {x}")
        g.remove((v, k("RAK_2000006"), x))
        g.add((v, k("RAK_2000006"), Literal(str(x) + ":00", datatype=XSD.dateTime)))
        times += 1
    expect("times", times, 260)
    g.add((k("RAK_0000082"), RDF.type, OWL.Class))
    for p in ("000061", "000230"):
        g.add((s(p), RDF.type, OWL.ObjectProperty))
    save(g, name, dict(air_temperature_records=expect("temperature", n, 260), times_as_datetime=times,
                       **relocate(g, name, sites=13778)))
    (out / "migration-small.json").write_text(json.dumps(report, indent=2) + "\n")


def taxonomy(a):
    """Streaming edit: runs as executions, one taxonomic assignment per dataset, taxon and rank, integer counts."""
    name = "rubalkhali_taxonomy_abox.ttl"
    src, out = Path(a.source) / name, Path(a.out) / name
    out.parent.mkdir(parents=True, exist_ok=True)
    R = "<" + KB + "RAK_"
    T = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
    NI = "<http://www.w3.org/2002/07/owl#NamedIndividual>"
    L = "<http://www.w3.org/2000/01/rdf-schema#label>"
    P = lambda n: f"<{SIO}{n}>"
    out_p, in_p, member, about, attr, attr_of, value_of, has_mv = (P(x) for x in
        ("000229", "000230", "000059", "000332", "000008", "000011", "000215", "000216"))
    lin, absv = f"{R}2000025>", f"{R}2000026>"
    run_old, run_new = f"{R}0000071>", f"{R}0000080>"
    pato_old, pato_new = f"<{OBO}PATO_0000033>", f"<{OBO}PATO_0001470>"
    rel_class, abs_class = f"{R}0000073>", f"{R}0000076>"
    fastq_of_run, run_of_ds, ds_of_v = {}, {}, {}
    pending, lineage, taxon = {}, {}, {}
    c = dict(runs=0, assignments=0, lineage_moved=0, counts_as_integer=0, pato=0, quality_links=0)
    a_iri = lambda v: f"{R}TA{(v + 1) // 2:08d}>"
    digits = re.compile(r'^"(\d+)\.0"\^\^')
    vp, qp = R + "V", R + "Q"
    nv, nq = len(vp), len(qp)
    with src.open(encoding="utf-8") as f, out.open("x", encoding="utf-8", buffering=1 << 22) as w:
        for line in f:
            if line[0] != "<":
                w.write(line)
                continue
            s, p, o = line.rstrip("\n")[:-2].split(" ", 2)
            if s.startswith(vp):
                v = int(s[nv:-1])
                if p == lin:                       # moved to the assignment
                    pending.setdefault(v, {})["lin"] = o
                    c["lineage_moved"] += 1
                    continue
                if p == absv:
                    m = digits.match(o)
                    if not m or v % 2 != 1:
                        raise SystemExit("unexpected count: " + line)
                    line = f'{s} {p} "{m.group(1)}"^^<http://www.w3.org/2001/XMLSchema#integer> .\n'
                    c["counts_as_integer"] += 1
                elif p == value_of and o != f"{qp}{v:08d}>":
                    raise SystemExit("value and quality numbers differ: " + line)
                elif p == T and o in (rel_class, abs_class) and (o == abs_class) != (v % 2 == 1):
                    raise SystemExit("count and fraction are not paired: " + line)
                w.write(line)
                if p == L:                         # last statement of a value
                    rec = pending[v]
                    rec["label"] = o
                    if v % 2 == 0:
                        x, y = pending.pop(v - 1), pending.pop(v)
                        head_a, head_r = '"Absolute abundance of ', '"Relative abundance of '
                        run_a, run_r = run_of_ds[ds_of_v.pop(v - 1)], run_of_ds[ds_of_v.pop(v)]
                        if x["lin"] != y["lin"] or run_a != run_r or not x["label"].startswith(head_a) \
                                or x["label"][len(head_a):] != y["label"][len(head_r):]:
                            raise SystemExit(f"count and fraction {v} describe different assignments")
                        t = a_iri(v)
                        w.write(f'\n{t} {T} {NI} .\n{t} {T} {R}0000081> .\n{t} {about} {fastq_of_run[run_a]} .\n'
                                f'{t} {attr} {qp}{v - 1:08d}> .\n{t} {attr} {qp}{v:08d}> .\n{t} {lin} {x["lin"]} .\n'
                                f'{t} {L} "Taxonomic assignment of {x["label"][len(head_a):]} .\n')
                        c["assignments"] += 1
                continue
            if s.startswith(qp):
                q = int(s[nq:-1])
                if p == T and o == pato_old:
                    if q % 2:
                        raise SystemExit("count quality typed as concentration")
                    line = f"{s} {p} {pato_new} .\n"
                    c["pato"] += 1
                elif p == has_mv:
                    if o != f"{vp}{q:08d}>":
                        raise SystemExit("quality and value numbers differ: " + line)
                    w.write(f"{s} {attr_of} {a_iri(q)} .\n")
                    c["quality_links"] += 1
                elif p == attr_of and not o.startswith(R + "77"):
                    if q % 2:
                        taxon[q] = o
                    elif taxon.pop(q - 1) != o:
                        raise SystemExit(f"count and fraction {q} name different taxa")
                w.write(line)
                continue
            if p == out_p:
                run_of_ds[o] = s
            elif p == in_p:
                fastq_of_run[s] = o
            elif p == member:
                ds_of_v[int(o[nv:-1])] = s
            elif p == T and o == run_old:
                line = f"{s} {p} {run_new} .\n"
                c["runs"] += 1
            elif s == run_old and p == T:          # class declarations
                line += "".join(f"{x} {T} <http://www.w3.org/2002/07/owl#Class> .\n" for x in
                                (run_new, f"{R}0000081>")) + f"{about} {T} <http://www.w3.org/2002/07/owl#ObjectProperty> .\n"
            elif s == f"{R}L000012>" and p == L:   # the plan the runs follow
                line += f"{s} {T} {run_old} .\n{s} {T} {P('000091')} .\n"
            elif s == pato_old:
                line = line.replace(pato_old, pato_new, 1)
            w.write(line)
    n = c["assignments"]
    if pending or taxon or ds_of_v or not (c["runs"] == 1246 and n == 1488723 == c["counts_as_integer"] == c["pato"]
                                           and c["lineage_moved"] == c["quality_links"] == 2 * n):
        raise SystemExit(f"counts differ: {c} open {len(pending)} {len(taxon)} {len(ds_of_v)}")
    c.update(sha256=sha(out), bytes=out.stat().st_size)
    (out.parent / "migration-taxonomy.json").write_text(json.dumps({name: c}, indent=2) + "\n")
    print(json.dumps(c, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="step", required=True)
    x = sub.add_parser("small"); x.add_argument("--source", required=True); x.add_argument("--sio", required=True)
    x.add_argument("--out", required=True); x.add_argument("--controls", type=int, default=79)
    x = sub.add_parser("taxonomy"); x.add_argument("--source", required=True); x.add_argument("--out", required=True)
    args = ap.parse_args()
    globals()[args.step](args)

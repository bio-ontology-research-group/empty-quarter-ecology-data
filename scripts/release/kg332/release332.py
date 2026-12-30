#!/usr/bin/env python3
"""Release steps of the Rub' al-Khali knowledge graph 3.3.2 (asserted RDF).

Run on a server with Docker, in this order:
  ontology  inputs  stage  load  checks  export  archive  package  [rakpr]
EQ_KG_ROOT names a new, empty release directory. Every step writes its evidence
under EQ_KG_ROOT/evidence and stops at the first failed condition. The database
is a new, loopback-only container of its own.

Release 3.3.2 = release 3.3.1 with the read count and the relative abundance as
attributes of the taxonomic assignment alone, which is about its dataset and its
taxon (assignment_about_taxon.py). The modules named in CORRECTED come from that script;
every other module must be byte-identical to 3.3.1. A staging build sets
EQ_KG_STAGING=1: it uses a container and directory of its own and stops before
export, archive and package.
"""
import argparse, datetime as dt, gzip, hashlib, html, json, os, re, secrets, shutil, subprocess, sys, tarfile, time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
VERSION, PREVIOUS = "3.3.2", "3.3.1"
STAGING = os.environ.get("EQ_KG_STAGING") == "1"
EC_MODULE = os.environ.get("EQ_EC_MODULE", "rubalkhali_ec_eq_ec_shared_v1_0_0.ttl")
RELEASED = os.environ["EQ_KG_RELEASED"] if "EQ_KG_RELEASED" in os.environ else dt.date.today().isoformat()
ROOT = Path(os.environ.get("EQ_KG_ROOT", "/nonexistent")).resolve()
CONTAINER = os.environ.get("EQ_KG_CONTAINER", "eq_kg_3_3_2_staging" if STAGING else "eq_kg_3_3_2")
PORT = int(os.environ.get("EQ_KG_PORT", "18909" if STAGING else "18908"))
ENDPOINT = f"http://127.0.0.1:{PORT}/sparql"
GRAPH = f"https://rubalkhali.science/graph/asserted/{VERSION}"
RECORD = "25793294"
DOI = f"https://doi.org/10.5281/zenodo.{RECORD}"
BASE = f"https://zenodo.org/records/{RECORD}/files/"
MIRROR = f"https://bio2vec.net/data/empty-quarter/kg/{VERSION}/"
KB = "https://rubalkhali.science/kb/"
IMAGE = "openlink/virtuoso-opensource-7@sha256:0dbe1ab4fa0cb7bbafc1f6c0c2b0a5d6f22d918dbd17672f2ddb24580aa6756a"
PUB = ROOT / "publication" / "kg" / VERSION
MODULES = ["rubalkhali.owl", "rubalkhali_sites.owl", "rubalkhali_samples.owl", "rubalkhali_measurements.owl",
           "rubalkhali_dna.owl", "rubalkhali_sra.owl", "rubalkhali_xrf.owl", "rubalkhali_qc.owl",
           "rubalkhali_controls.ttl", "rubalkhali_ph_eq_ph_shared_v1_0_1.ttl", EC_MODULE, "rubalkhali_taxonomy_abox.ttl",
           "ecosystem_module.ttl", "rubalkhali_genome_bridge_v1.1.0.ttl", "sio.owl", "envo.owl", "pato.owl", "uo.owl"]
RAKPR_GRAPH = "https://rubalkhali.science/graph/rakpr/1.0.1"
RAKPR_FILES = ["rakpr_tbox.ttl", "rakpr_sites_env_samples.ttl", "rakpr_cultures.ttl", "rakpr_dna_extraction.ttl",
               "rakpr_assemblies.ttl", "rakpr_drep_clusters.ttl"]
RAKPR_TRIPLES = 85174
DEPOSIT = ["manifest.json", "dataset.jsonld", "dataset.ttl", "definition-provenance.json", "input-modules-manifest.json",
           "release-checks.json"]
LICENCE_FILES = ["LICENSE-DATA.md", "LICENSE-SOFTWARE", "THIRD_PARTY_ATTRIBUTIONS.json"]
# relative to release 3.3.1, the previous deposit
CHANGES = [
    "The read count and the relative abundance (2,977,446 qualities) are attributes of their taxonomic assignment alone",
    "Every taxonomic assignment (1,488,723) is about (sio:SIO_000332) its FASTQ dataset and its taxon",
    "The definition of a taxonomic assignment names the dataset, the taxon and the two attributes",
    "The shapes require one bearer per abundance quality, and one dataset and one taxon per assignment",
]
# Modules corrected relative to 3.3.1; every other module of 3.3.1 must be byte-identical.
CORRECTED = {"rubalkhali_taxonomy_abox.ttl"}


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def need_root():
    prefix = "kg-3.3.2-staging-" if STAGING else "kg-3.3.2-"
    if ROOT.parent != Path("/data/empty-quarter-releases") or not ROOT.name.startswith(prefix):
        raise SystemExit(f"EQ_KG_ROOT must be /data/empty-quarter-releases/{prefix}<label>")
    if not STAGING and ("staging" in ROOT.name or "draft" in EC_MODULE.lower()):
        raise SystemExit("a release build takes a frozen conductivity module and a release directory")
    (ROOT / "evidence").mkdir(parents=True, exist_ok=True)


def evidence(name, payload):
    (ROOT / "evidence" / name).write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2)[:3000], flush=True)


def query(q, timeout=900):
    request = Request(ENDPOINT + "?" + urlencode({"query": q, "format": "application/sparql-results+json"}))
    with urlopen(request, timeout=timeout) as response:
        for header in ("X-SQL-State", "X-SQL-Message", "X-SPARQL-MaxRows"):
            if response.headers.get(header):
                raise RuntimeError(f"partial or failed query result ({header})")
        return json.load(response)["results"]["bindings"]


def count(graph=GRAPH):
    return int(query(f"SELECT (COUNT(*) AS ?n) FROM <{graph}> WHERE {{?s ?p ?o}}")[0]["n"]["value"])


def sql(text, name, timeout=14400):
    from kg_admin import execute
    out, failed = execute(CONTAINER, text, timeout=timeout)
    (ROOT / "evidence" / name).write_text(out)
    if failed:
        raise RuntimeError(name)
    return out


# ------------------------------------------------------------------ ontology
def ontology(a):
    """Root ontology 3.3.2 = ontology 3.3.1 with the definition of assignment_about_taxon + release metadata."""
    from rdflib import Graph, Literal, Namespace, URIRef
    from rdflib.namespace import RDF, RDFS, OWL, DCTERMS, XSD
    from rdflib.compare import isomorphic
    from assignment_about_taxon import correct_ontology
    need_root()
    out = ROOT / "ontology"
    out.mkdir(exist_ok=False)
    IAO = URIRef("http://purl.obolibrary.org/obo/IAO_0000115")
    PAV = Namespace("http://purl.org/pav/")
    g = Graph().parse(a.source, format="xml")
    old = set(g)
    root = URIRef(KB)
    types = (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty, RDF.Property)
    rak = lambda graph: {s for t in types for s in graph.subjects(RDF.type, t) if str(s).startswith(KB + "RAK_")}
    before = rak(g)
    changed = correct_ontology(g)
    after = rak(g)
    if after != before:
        raise SystemExit("unexpected set of project terms")
    undefined = [str(s) for s in after if not list(g.objects(s, IAO))]
    if undefined:
        raise SystemExit(f"terms without a definition: {undefined[:5]}")
    for p in (OWL.versionIRI, OWL.versionInfo, OWL.priorVersion, DCTERMS.modified, PAV.version, PAV.previousVersion,
              RDFS.isDefinedBy, DCTERMS.provenance, OWL.imports):
        g.remove((root, p, None))
    for name in ("sio.owl", "envo.owl", "pato.owl", "uo.owl"):
        g.add((root, OWL.imports, URIRef(MIRROR + "modules/" + name)))
    for p, o in [(PAV.version, Literal("v" + VERSION)), (PAV.previousVersion, Literal("v" + PREVIOUS)),
                 (OWL.versionIRI, URIRef(f"{KB}v{VERSION}/")), (OWL.versionInfo, Literal(VERSION)),
                 (OWL.priorVersion, URIRef(f"{KB}v{PREVIOUS}/")),
                 (DCTERMS.modified, Literal(RELEASED, datatype=XSD.date)),
                 (DCTERMS.provenance, URIRef(MIRROR + "definition-provenance.json")),
                 (RDFS.isDefinedBy, URIRef(f"{KB}v{VERSION}/"))]:
        g.add((root, p, o))
    for triple in old:
        if str(triple[0]).startswith(KB + "RAK_") and str(triple[0])[len(KB):] not in changed and triple not in g:
            raise SystemExit(f"axiom of an unchanged term lost: {triple}")
    for ext, fmt in [("owl", "xml"), ("ttl", "turtle"), ("jsonld", "json-ld"), ("nt", "nt")]:
        path = out / f"rubalkhali.{ext}"
        g.serialize(path, format=fmt)
        if not isomorphic(g, Graph().parse(path, format=fmt)):
            raise SystemExit(f"serialization {ext} differs from the graph")
    rows = []
    for s in sorted(after):
        label = next(iter(g.objects(s, RDFS.label)), s)
        rows.append((str(s), str(label), str(next(iter(g.objects(s, IAO))))))
    sections = "".join(f'<section id="{html.escape(i.split("/")[-1])}"><h2>{html.escape(l)}</h2>'
                       f'<p><a href="{i}">{i}</a></p><p>{html.escape(d)}</p></section>' for i, l, d in rows)
    (out / f"ontology-{VERSION}.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        f"<title>Rub al-Khali ontology {VERSION}</title><style>body{{font:18px/1.6 system-ui;max-width:900px;"
        f"margin:3rem auto;padding:1rem;color:#172e32}}section{{border-top:1px solid #ccd;padding:.6rem 0}}</style>"
        f"<h1>Rub al-Khali ontology {VERSION}</h1>{sections}</html>\n")
    evidence("ontology-validation.json", dict(
        version=VERSION, source_sha256=sha(a.source), corrected_terms=changed,
        source_triples=len(old), triples=len(g), project_terms=len(after), terms_from_previous_release=len(before),
        terms_added=[], defined_terms=len(after), unchanged_terms_preserved=True, reference_imports=4,
        sha256=sha(out / "rubalkhali.owl"), passed=True))


# -------------------------------------------------------------------- inputs
def inputs(a):
    """Collect the eighteen modules and write the checksum manifest."""
    need_root()
    target = ROOT / "inputs" / "scientific"
    target.mkdir(parents=True, exist_ok=False)
    previous = {r["file"]: r for r in json.loads(Path(a.previous_manifest).read_text())["records"]}
    sources = {name: Path(a.modules) / name for name in MODULES}
    sources["rubalkhali.owl"] = ROOT / "ontology" / "rubalkhali.owl"
    for name in CORRECTED:
        sources[name] = Path(a.corrected) / name
    records = []
    for name in MODULES:
        shutil.copyfile(sources[name], target / name)
        digest = sha(target / name)
        record = dict(file=name, bytes=(target / name).stat().st_size, sha256=digest,
                      type="rdfxml" if name.endswith(".owl") else "turtle", load_graph=GRAPH)
        if name not in previous:
            raise SystemExit(f"module absent from release {PREVIOUS}: {name}")
        same = digest == previous[name]["sha256"]
        record[f"sha256_in_{PREVIOUS}"] = previous[name]["sha256"]
        if same != (name not in CORRECTED and name != "rubalkhali.owl"):
            raise SystemExit(f"module state differs from the correction list: {name}")
        record["status"] = f"identical to {PREVIOUS}" if same else f"corrected in {VERSION}"
        records.append(record)
    manifest = dict(
        version=VERSION, version_iri=f"{KB}v{VERSION}/", module_count=len(records),
        load_contract="Load these 18 RDF modules into one asserted graph. Import declarations name the listed "
                      "reference ontologies.",
        identifier_policy="Every identifier of release 3.3.1 is kept; none is added.",
        changes=CHANGES, records=records)
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    evidence("inputs.json", dict(passed=True, modules=len(records),
                                 status={r["file"]: r["status"] for r in records}))


# --------------------------------------------------------------------- stage
def stage(a):
    need_root()
    if (ROOT / "database").exists():
        raise SystemExit("database directory exists; inspect it")
    names = subprocess.check_output(["docker", "ps", "-a", "--format", "{{.Names}}"], text=True).split()
    if CONTAINER in names:
        raise SystemExit("container exists; inspect it")
    for part in ("database", "exports"):
        (ROOT / part).mkdir()
    private = ROOT / "database.private.env"
    private.touch(mode=0o600, exist_ok=False)
    private.write_text("DBA_PASSWORD=" + secrets.token_hex(32) + "\nSPARQL_UPDATE=false\n")
    env = {"Parameters_NumberOfBuffers": "8000000", "Parameters_MaxDirtyBuffers": "6000000",
           "Parameters_MaxQueryMem": "8G", "Parameters_ThreadsPerQuery": "8", "Parameters_AsyncQueueMaxThreads": "12",
           "Parameters_TransactionAfterImageLimit": "250000000", "SPARQL_MaxConstructTriples": "100000000",
           "SPARQL_MaxMemInUse": "17179869184", "Flags_hash_join_enable": "1",
           "Parameters_DirsAllowed": "., /database, /release-inputs, /release-exports",
           "SPARQL_ResultSetMaxRows": "1000000", "SPARQL_MaxQueryExecutionTime": "300",
           "SPARQL_MaxQueryCostEstimationTime": "60", "HTTPServer_MaxClientConnections": "30",
           "HTTPServer_ServerThreads": "20"}
    command = ["docker", "run", "-d", "--name", CONTAINER, "--label", f"org.rubalkhali.kg.version={VERSION}",
               "--label", "org.rubalkhali.kg.role=release-candidate", "--memory", "80g", "--memory-swap", "80g",
               "--cpus", "12", "--env-file", str(private)]
    for key, value in env.items():
        command += ["-e", f"VIRT_{key}={value}"]
    command += ["-p", f"127.0.0.1:{PORT}:8890", "-v", f"{ROOT / 'database'}:/database",
                "-v", f"{ROOT / 'inputs'}:/release-inputs:ro", "-v", f"{ROOT / 'exports'}:/release-exports", IMAGE]
    container = subprocess.check_output(command, text=True).strip()
    subprocess.run(["docker", "exec", "-u", "0", CONTAINER, "chown", "65532:65532", "/release-exports"], check=True)
    for _ in range(120):
        try:
            count("urn:eq:release-test:startup")
            break
        except Exception:
            time.sleep(2)
    else:
        raise TimeoutError("database startup")
    evidence("stage_database.json", dict(created_utc=dt.datetime.now(dt.timezone.utc).isoformat(), kg_version=VERSION,
             container=CONTAINER, container_id=container, image=IMAGE, root=str(ROOT), sparql_url=ENDPOINT,
             public_updates_enabled=False, query_time_inference_configured=False, memory_limit_gib=80, cpu_limit=12))


# ---------------------------------------------------------------------- load
def load(a):
    from prepare_wkt_import import prepare
    need_root()
    out = ROOT / "evidence" / "asserted_load"
    out.mkdir(exist_ok=False)
    source_dir = ROOT / "inputs" / "scientific"
    manifest = json.loads((source_dir / "manifest.json").read_text())
    records = manifest["records"]
    if manifest["version"] != VERSION or [r["file"] for r in records] != MODULES:
        raise SystemExit("unexpected module manifest")
    if count() != 0:
        raise SystemExit("target graph holds triples; a new database is required")
    statements, adaptations = [], []
    for record in records:
        name, source = record["file"], source_dir / record["file"]
        if source.stat().st_size != record["bytes"] or sha(source) != record["sha256"]:
            raise SystemExit(f"hash or size mismatch: {name}")
        directory = "/release-inputs/scientific"
        if name == "rubalkhali_sites.owl":
            loader = ROOT / "inputs" / "loader"
            loader.mkdir(exist_ok=False)
            adaptation = prepare(source, loader / name, "xml")
            if adaptation["source_sha256"] != record["sha256"] or adaptation["typed_point_whitespace_changes"] != 70:
                raise SystemExit("site loader copy differs from the 70-point input")
            adaptations.append(adaptation)
            directory = "/release-inputs/loader"
        statements.append(f"ld_dir('{directory}', '{name}', '{GRAPH}');")
    (out / "import_adaptations.json").write_text(json.dumps(adaptations, indent=2) + "\n")
    text = "\n".join(statements) + "\nrdf_loader_run();\ncheckpoint;\n"
    (out / "load.sql").write_text(text)
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    sql(text, "asserted_load/load.log")
    audit = sql("SELECT LL_FILE, LL_STATE, LL_ERROR FROM DB.DBA.LOAD_LIST;\n"
                "SELECT concat('LOAD_FAILURES=', CAST(COUNT(*) AS VARCHAR)) AS gate "
                "FROM DB.DBA.LOAD_LIST WHERE LL_STATE <> 2 OR LL_ERROR IS NOT NULL;\n",
                "asserted_load/loader_inventory.log")
    if not re.search(r"(?m)^LOAD_FAILURES=0\s*$", audit):
        raise SystemExit("loader inventory reports failures")
    triples = count()
    report = dict(version=VERSION, started_utc=started, completed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                  graph=GRAPH, module_count=len(records), triples=triples,
                  input_manifest_sha256=sha(source_dir / "manifest.json"), import_adaptations=adaptations, passed=True)
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)


# -------------------------------------------------------------------- export
def export(a):
    need_root()
    if STAGING:
        raise SystemExit("a staging build is not exported")
    expected = json.loads((ROOT / "evidence/asserted_load/report.json").read_text())["triples"]
    sql((HERE / "configure_dataset.sql").read_text(), "configure_dataset.log")
    sql((HERE / "export_graph.sql").read_text(), "install_exporter.log")
    shutil.copy2(HERE / "export_fixture.ttl", ROOT / "inputs/export_fixture.ttl")
    sql((HERE / "export_fixture.sql").read_text(), "export_fixture.log")
    chmod = lambda names: subprocess.run(["docker", "exec", "-u", "0", CONTAINER, "chmod", "0644",
                                          *("/release-exports/" + n for n in names)], check=True)
    chmod(["export-fixture-000001.nq"])
    subprocess.run([sys.executable, str(HERE / "verify_export_fixture.py"), "--export",
                    str(ROOT / "exports/export-fixture-000001.nq"), "--output",
                    str(ROOT / "evidence/export_fixture.json")], check=True)
    sql("SPARQL CLEAR GRAPH <urn:eq:release-test:export>;\nCHECKPOINT;", "clear_fixture.log")
    sql(f"DB.DBA.EQ_EXPORT_GRAPH ('{GRAPH}', '/release-exports/asserted-', 250000000);", "export_asserted.log")
    parts = sorted((ROOT / "exports").glob("asserted-*.nq"))
    if not parts:
        raise SystemExit("export wrote no file")
    chmod([p.name for p in parts])
    PUB.mkdir(parents=True, exist_ok=True)
    name = f"rubalkhali-kg-{VERSION}-asserted.nq.gz"
    target = PUB / name
    raw, lines = hashlib.sha256(), 0
    with target.open("xb") as dest, gzip.GzipFile(filename="", mode="wb", fileobj=dest, compresslevel=1, mtime=0) as z:
        for p in parts:
            with p.open("rb") as f:
                for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
                    raw.update(b)
                    lines += b.count(b"\n")
                    z.write(b)
    if not lines == expected == count():
        raise SystemExit(f"export holds {lines} quads, loader counted {expected}")
    # independent parse of every exported part, with the graph context of every quad checked
    suffix = f" <{GRAPH}> .\n".encode()
    parsed = {}
    for p in parts:
        with (ROOT / "evidence" / f"parse-{p.stem}.log").open("w") as log:
            process = subprocess.Popen([a.rapper, "-i", "nquads", "-o", "nquads", str(p)],
                                       stdout=subprocess.PIPE, stderr=log)
            n = 0
            for line in process.stdout:
                if not line.endswith(suffix):
                    raise SystemExit("unexpected graph context in " + p.name)
                n += 1
            if process.wait() != 0:
                raise SystemExit("parser failed on " + p.name)
        parsed[p.name] = n
    if sum(parsed.values()) != expected:
        raise SystemExit("parsed quad count differs from the loader count")
    entry = dict(name=name, url=BASE + name, bytes=target.stat().st_size, sha256=sha(target),
                 uncompressed_sha256=raw.hexdigest(), triples=lines, graph=GRAPH, kind="asserted",
                 media_type="application/gzip",
                 description="Asserted union of the eighteen checksum-listed modules, exported as N-Quads.")
    evidence("parsed-export.json", dict(passed=True, quads=expected, parts=parsed,
                                        parser="Raptor rapper; graph context of every quad checked"))
    evidence("asserted_export.json", dict(passed=True, files=[entry]))


# -------------------------------------------------------------------- checks
def checks(a):
    """Release conditions, asked of the staged database."""
    need_root()
    P = "PREFIX rak: <https://rubalkhali.science/kb/RAK_> PREFIX sio: <http://semanticscience.org/resource/SIO_> " \
        "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> PREFIX obo: <http://purl.obolibrary.org/obo/> " \
        "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "
    F = f"FROM <{GRAPH}> "
    one = lambda q: int(query(P + q)[0]["n"]["value"])
    results = {}
    results["amplicon_profiles"] = one(f"SELECT (COUNT(DISTINCT ?w) AS ?n) {F} WHERE {{ ?w a rak:0000080 }}")
    results["amplicon_profiles_with_exactly_one_run"] = one(
        f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ {{ SELECT ?w (COUNT(DISTINCT ?d) AS ?k) WHERE "
        f"{{ ?w a rak:0000080 ; sio:000230 ?d }} GROUP BY ?w }} FILTER(?k = 1) }}")
    results["runs_with_more_than_one_profile"] = one(
        f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ {{ SELECT ?d (COUNT(DISTINCT ?w) AS ?k) WHERE "
        f"{{ ?w a rak:0000080 ; sio:000230 ?d }} GROUP BY ?d }} FILTER(?k > 1) }}")
    results["amplicon_runs"] = one(f"SELECT (COUNT(DISTINCT ?d) AS ?n) {F} WHERE {{ ?d a rak:0000063 ; "
                                   f"rdfs:label ?l FILTER(STRSTARTS(?l, 'FASTQ dataset for ')) }}")
    results["quality_processes_with_exactly_one_run"] = one(
        f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ {{ SELECT ?q (COUNT(DISTINCT ?d) AS ?k) WHERE "
        f"{{ ?q rdfs:label ?l ; sio:000230 ?d FILTER(STRSTARTS(?l, 'MultiQC Analysis for ')) }} GROUP BY ?q }} "
        f"FILTER(?k = 1) }}")
    results["quality_processes"] = one(f"SELECT (COUNT(DISTINCT ?q) AS ?n) {F} WHERE {{ ?q rdfs:label ?l "
                                       f"FILTER(STRSTARTS(?l, 'MultiQC Analysis for ')) }}")
    results["malformed_obo_identifiers"] = one(
        f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ ?s ?p ?o FILTER(isIRI(?o) && "
        f"REGEX(STR(?o), '^http://purl.obolibrary.org/obo/(PATO_PATO_|UO_UO_)')) }}")
    results["ph_values_with_unit"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ ?v sio:000221 obo:UO_0000196 }}")
    results["ph_values"] = one(f"SELECT (COUNT(DISTINCT ?v) AS ?n) {F} WHERE {{ ?v a sio:001089 ; sio:000300 ?x }}")
    results["umbrella_links"] = [b["o"]["value"] for b in query(
        P + f"SELECT ?o {F} WHERE {{ rak:E000010 rdfs:seeAlso ?o }}")]
    results["genomes"] = one(f"SELECT (COUNT(DISTINCT ?g) AS ?n) {F} WHERE {{ ?g a rak:0000604 }}")
    crosswalk, totals = {}, {}
    with open(a.crosswalk) as f:
        header = f.readline().rstrip("\n").split("\t")
        for line in f:
            row = dict(zip(header, line.rstrip("\n").split("\t")))
            if int(row["profile_total_reads"] or 0) > 0:  # profiles with reads have records in the graph
                crosswalk[row["profile_id"]] = row["run_accession"]
                totals[row["profile_id"]] = int(row["profile_total_reads"])
    graph_pairs = {(b["l"]["value"]) for b in query(
        P + f"SELECT ?l {F} WHERE {{ ?w a rak:0000080 ; rdfs:label ?l }}")}
    expected_runs = sorted(crosswalk.values())
    graph_runs = sorted(re.search(r"\((ERR\d+)\)$", l).group(1) for l in graph_pairs)
    controls = re.compile(r"^(?:EB(?:[1-9]|1[0-8])|Negative[1-7]|T_Neg_Ctrl[12])$")
    expected_specimen_runs = sorted(r for p, r in crosswalk.items() if not controls.match(p.split("_")[-1]))
    results["profile_runs_equal_profile_to_run_table"] = graph_runs == expected_specimen_runs
    # each profile, recognised by specimen name and read total, sits on the run of the profile-to-run table
    graph_links, offset = [], 0
    while True:
        page = query(P + f"SELECT ?l (SUM(?v) AS ?t) {F} WHERE {{ ?w a rak:0000080 ; rdfs:label ?l ; sio:000229 ?d . "
                         f"?d a rak:0000074 ; rdfs:label ?dl . FILTER(STRENDS(?dl, '(Domain)')) "
                         f"?d sio:000059 ?m . ?m rak:2000026 ?v }} GROUP BY ?w ?l ORDER BY ?w LIMIT 500 OFFSET {offset}")
        for b in page:
            m = re.match(r"16S amplicon processing of (\S+) \((ERR\d+)\)$", b["l"]["value"])
            graph_links.append((m.group(1), m.group(2), int(round(float(b["t"]["value"])))))
        if len(page) < 500:
            break
        offset += 500
    expected_links = sorted((p.split("_")[-1], crosswalk[p], totals[p]) for p in crosswalk
                            if not controls.match(p.split("_")[-1]))
    results["profile_run_links_checked_by_read_total"] = len(graph_links)
    results["profile_run_links_equal_table_by_read_total"] = sorted(graph_links) == expected_links
    K = "PREFIX kb: <https://rubalkhali.science/kb/> PREFIX dc: <http://purl.org/dc/elements/1.1/> "
    with open(a.ec_accepted) as f:
        header = f.readline().rstrip("\n").split("\t")
        ec_rows = [dict(zip(header, line.rstrip("\n").split("\t"))) for line in f]
    ec_graph = sorted((b["s"]["value"], round(float(b["v"]["value"]), 9)) for b in query(
        P + K + f"SELECT ?s ?v {F} WHERE {{ ?m a sio:001054 ; sio:000229 ?x ; sio:000230 ?b ; sio:000339 ?proto ; "
                f"sio:000068 ?session . ?x a kb:RAK_0000331 ; sio:000300 ?v ; sio:000221 kb:RAK_0000332 ; "
                f"sio:000215 ?q ; sio:000232 ?m . ?q a kb:RAK_0000330 ; sio:000011 ?b ; sio:000216 ?x . "
                f"?b sio:000008 ?q ; dc:identifier ?s }}"))
    results["conductivity_measurements_complete_in_graph"] = len(ec_graph)
    results["conductivity_values"] = one(K + f"SELECT (COUNT(DISTINCT ?x) AS ?n) {F} WHERE {{ ?x a kb:RAK_0000331 }}")
    results["conductivity_rows_in_accepted_table"] = len(ec_rows)
    results["conductivity_graph_equals_table"] = ec_graph == sorted(
        (r["sample_id"], round(float(r["ec_ds_m"]), 9)) for r in ec_rows)
    results["conductivity_values_without_unit"] = one(
        K + f"SELECT (COUNT(DISTINCT ?x) AS ?n) {F} WHERE {{ ?x a kb:RAK_0000331 "
            f"FILTER NOT EXISTS {{ ?x sio:000221 kb:RAK_0000332 }} }}")
    results["conductivity_terms_with_definition"] = one(
        K + f"SELECT (COUNT(DISTINCT ?t) AS ?n) {F} WHERE {{ VALUES ?t {{ kb:RAK_0000330 kb:RAK_0000331 kb:RAK_0000332 }} "
            f"?t rdfs:label ?l ; obo:IAO_0000115 ?d }}")
    # correction of 3.3.2
    AQ = "VALUES ?c { rak:0000072 rak:0000078 } ?q a ?c "
    results["abundance_qualities"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ {AQ} }}")
    results["abundance_quality_bearers"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ {AQ} . ?q sio:000011 ?b }}")
    results["abundance_qualities_of_an_assignment"] = one(
        f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ {AQ} . ?q sio:000011 ?b . ?b a rak:0000081 ; sio:000008 ?q }}")
    results["links_to_abundance_qualities"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ {AQ} . ?b sio:000008 ?q }}")
    results["assignment_subjects"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ ?a a rak:0000081 ; sio:000332 ?x }}")
    results["assignments_about_the_input_of_their_run"] = one(
        f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ ?a a rak:0000081 ; sio:000332 ?d ; sio:000008 ?q . ?q a rak:0000078 ; "
        f"sio:000216 ?v . ?s sio:000059 ?v . ?w sio:000229 ?s ; sio:000230 ?d }}")
    results["assignments_about_a_labelled_taxon"] = one(
        f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ {{ SELECT DISTINCT ?a ?t WHERE {{ ?a a rak:0000081 ; sio:000332 ?t . "
        f"?t rdfs:label ?l FILTER NOT EXISTS {{ ?t a rak:0000063 }} }} }} }}")
    results["qualities_with_more_than_one_bearer"] = one(
        f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ {{ SELECT ?q (COUNT(DISTINCT ?b) AS ?k) WHERE {{ ?q sio:000011 ?b }} "
        f"GROUP BY ?q }} FILTER(?k > 1) }}")
    # correction of 3.3.1
    results["xrf_values"] = one(f"SELECT (COUNT(DISTINCT ?v) AS ?n) {F} WHERE {{ ?v rak:2000012 ?x }}")
    results["xrf_values_in_percent"] = one(f"SELECT (COUNT(DISTINCT ?v) AS ?n) {F} WHERE {{ ?v rak:2000012 ?x ; sio:000221 obo:UO_0000187 }}")
    results["xrf_unit_links"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ ?v rak:2000012 ?x ; sio:000221 ?u }}")
    results["percent_label"] = [b["l"]["value"] for b in query(P + f"SELECT DISTINCT ?l {F} WHERE {{ obo:UO_0000187 rdfs:label ?l }}")]
    # corrections of 3.3.0
    results["taxonomic_assignments"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ ?a a rak:0000081 }}")
    results["read_counts"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ ?v rak:2000026 ?x FILTER(datatype(?x) = xsd:integer) }}")
    results["values_with_lineage"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ ?v rak:2000025 ?l ; sio:000215 ?q }}")
    results["workflows_with_input"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ VALUES ?c {{ rak:0000070 rak:0000071 sio:000127 }} "
                                          f"?w a ?c ; sio:000230 ?d }}")
    results["records_typed_experiment"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ ?w a sio:000994 }}")
    results["target_property_chains"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ VALUES ?p {{ sio:000291 sio:000011 }} ?p <http://www.w3.org/2002/07/owl#propertyChainAxiom> ?c }}")
    results["sites_as_target_or_origin"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ VALUES ?p {{ sio:000291 sio:000244 }} "
                                               f"?site a rak:0000002 . ?x ?p ?site }}")
    results["targets"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ ?p sio:000291 ?x }}")
    results["targets_of_control_extractions"] = one(f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ ?p a rak:0000309 ; sio:000291 ?x . ?x a rak:0000300 }}")
    results["processes_located_in_a_site"] = one(
        f"SELECT (COUNT(DISTINCT ?p) AS ?n) {F} WHERE {{ VALUES ?c {{ rak:0000003 rak:0000009 rak:0000024 rak:0000025 rak:0000034 }} "
        f"?p a ?c ; sio:000061 ?site . ?site a rak:0000002 }}")
    results["samples_with_one_site"] = one(
        f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ {{ SELECT ?x (COUNT(DISTINCT ?site) AS ?k) WHERE {{ ?p a rak:0000024 ; "
        f"sio:000061 ?site ; sio:000229 ?c . ?c sio:000059 ?x }} GROUP BY ?x }} FILTER(?k = 1) }}")
    results["air_temperatures"] = one(f"SELECT (COUNT(DISTINCT ?v) AS ?n) {F} WHERE {{ ?v a rak:0000010 ; sio:000215 ?q . "
                                      f"?q sio:000011 ?air . ?air a rak:0000082 ; sio:000061 ?site . ?site a rak:0000002 }}")
    # a node with two different values of SIO 'has value' or a sub-property of it breaks the functional property
    valued = [b["p"]["value"] for b in query(P + f"SELECT DISTINCT ?p {F} WHERE {{ ?p rdfs:subPropertyOf sio:000300 }}")]
    results["kinds_of_has_value"] = len(valued)
    results["nodes_with_two_values"] = one(
        f"SELECT (COUNT(*) AS ?n) {F} WHERE {{ {{ SELECT ?v (COUNT(?x) AS ?k) WHERE {{ VALUES ?p {{ sio:000300 "
        + " ".join(f"<{x}>" for x in valued) + " } ?v ?p ?x } GROUP BY ?v } FILTER(?k > 1) }")
    results["sio_version"] = [b["v"]["value"] for b in query(
        P + f"SELECT ?v {F} WHERE {{ <http://semanticscience.org/ontology/sio.owl> <http://www.w3.org/2002/07/owl#versionInfo> ?v }}")]
    results["conductivity_module_is_draft"] = "draft" in EC_MODULE.lower()
    results["triples"] = count()
    conditions = dict(
        abundances_belong_to_assignments=results["abundance_qualities"] == results["abundance_quality_bearers"]
        == results["abundance_qualities_of_an_assignment"] == results["links_to_abundance_qualities"] == 2977446,
        assignments_about_dataset_and_taxon=results["assignment_subjects"] == 2977446
        and results["assignments_about_the_input_of_their_run"] == results["assignments_about_a_labelled_taxon"] == 1488723,
        one_bearer_per_quality=results["qualities_with_more_than_one_bearer"] == 0,
        xrf_values_in_percent=results["xrf_values"] == results["xrf_values_in_percent"] == results["xrf_unit_links"] == 19763
        and set(results["percent_label"]) == {"percent"},  # plain and xsd:string form
        assignments=results["taxonomic_assignments"] == results["read_counts"] == 1488723,
        lineage_apart_from_values=results["values_with_lineage"] == 0,
        runs_apart_from_workflows=results["workflows_with_input"] == 0 and results["amplicon_profiles"] == 1246,
        no_routine_experiments=results["records_typed_experiment"] == 0,
        target_and_measurement_chains_removed=results["target_property_chains"] == 0,
        sites_are_locations=results["sites_as_target_or_origin"] == 0 and results["processes_located_in_a_site"] == 14853,
        every_sample_has_one_site=results["samples_with_one_site"] == 2516,
        targets_only_where_changed=results["targets"] == results["targets_of_control_extractions"] == 31,
        air_temperature=results["air_temperatures"] == 260,
        one_value_per_node=results["nodes_with_two_values"] == 0 and results["kinds_of_has_value"] > 20,
        sio_release=results["sio_version"] == ["1.64"],
        conductivity_complete=results["conductivity_measurements_complete_in_graph"]
        == results["conductivity_values"] == results["conductivity_rows_in_accepted_table"] > 0,
        conductivity_equals_table=results["conductivity_graph_equals_table"],
        conductivity_unit_present=results["conductivity_values_without_unit"] == 0,
        conductivity_terms_defined=results["conductivity_terms_with_definition"] == 3,
        conductivity_module_frozen=STAGING or not results["conductivity_module_is_draft"],
        every_profile_has_one_run=results["amplicon_profiles"] == results["amplicon_profiles_with_exactly_one_run"],
        no_run_shared_by_profiles=results["runs_with_more_than_one_profile"] == 0,
        every_quality_process_has_one_run=results["quality_processes"] == results["quality_processes_with_exactly_one_run"],
        obo_identifiers_well_formed=results["malformed_obo_identifiers"] == 0,
        ph_values_without_unit=results["ph_values_with_unit"] == 0 and results["ph_values"] == 712,
        umbrella=results["umbrella_links"] == ["https://identifiers.org/bioproject/PRJEB107792"],
        genomes=results["genomes"] == 5438,
        profile_runs=results["profile_runs_equal_profile_to_run_table"],
        profile_runs_by_read_total=results["profile_run_links_equal_table_by_read_total"],
        loader_count=results["triples"] == json.loads((ROOT / "evidence/asserted_load/report.json").read_text())["triples"])
    evidence("release_checks.json", dict(passed=all(conditions.values()), conditions=conditions, results=results))
    if not all(conditions.values()):
        raise SystemExit("release conditions not met")


# ------------------------------------------------------------------ pangenome
def rakpr(a):
    """Cultured-genome (RAK-PR) knowledge graph of the companion pangenome resource, in its own named graph."""
    need_root()
    target = ROOT / "inputs" / "rakpr"
    target.mkdir(exist_ok=False)
    records = []
    for name in RAKPR_FILES:
        shutil.copyfile(Path(a.source) / name, target / name)
        records.append(dict(file=name, bytes=(target / name).stat().st_size, sha256=sha(target / name),
                            type="turtle", load_graph=RAKPR_GRAPH))
    if count(RAKPR_GRAPH) != 0:
        raise SystemExit("pangenome graph holds triples")
    before = count()
    sql("\n".join(f"ld_dir('/release-inputs/rakpr', '{n}', '{RAKPR_GRAPH}');" for n in RAKPR_FILES)
        + "\nrdf_loader_run();\ncheckpoint;\n", "rakpr_load.log")
    audit = sql("SELECT concat('LOAD_FAILURES=', CAST(COUNT(*) AS VARCHAR)) AS gate FROM DB.DBA.LOAD_LIST "
                "WHERE LL_STATE <> 2 OR LL_ERROR IS NOT NULL;\n", "rakpr_loader_inventory.log")
    triples = count(RAKPR_GRAPH)
    if not re.search(r"(?m)^LOAD_FAILURES=0\s*$", audit) or triples != RAKPR_TRIPLES or count() != before:
        raise SystemExit(f"pangenome graph load: {triples} triples")
    shared = int(query(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ GRAPH <{RAKPR_GRAPH}> {{ ?s ?p ?o }} "
                       f"GRAPH <{GRAPH}> {{ ?s ?q ?v }} FILTER(isIRI(?s)) }}")[0]["n"]["value"])
    sql(f"DB.DBA.EQ_EXPORT_GRAPH ('{RAKPR_GRAPH}', '/release-exports/rakpr-', 250000000);", "export_rakpr.log")
    parts = sorted((ROOT / "exports").glob("rakpr-*.nq"))
    subprocess.run(["docker", "exec", "-u", "0", CONTAINER, "chmod", "0644",
                    *("/release-exports/" + p.name for p in parts)], check=True)
    out = PUB / "pangenome"
    out.mkdir(parents=True, exist_ok=False)
    name = "rakpr-kg-1.0.1.nq.gz"
    lines, suffix = 0, f" <{RAKPR_GRAPH}> .\n".encode()
    with (out / name).open("xb") as dest, gzip.GzipFile(filename="", mode="wb", fileobj=dest, compresslevel=1, mtime=0) as z:
        for p in parts:
            process = subprocess.Popen([a.rapper, "-i", "nquads", "-o", "nquads", str(p)],
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            for line in process.stdout:
                if not line.endswith(suffix):
                    raise SystemExit("unexpected graph context in " + p.name)
                lines += 1
            if process.wait() != 0:
                raise SystemExit("parser failed on " + p.name)
            z.write(p.read_bytes())
    if lines != RAKPR_TRIPLES:
        raise SystemExit(f"pangenome export holds {lines} quads")
    for n in RAKPR_FILES:
        shutil.copyfile(target / n, out / n)
    evidence("rakpr.json", dict(passed=True, graph=RAKPR_GRAPH, triples=triples, files=records,
                                subjects_shared_with_asserted_graph=shared, export=name,
                                export_sha256=sha(out / name), asserted_graph_triples_unchanged=before))


# ------------------------------------------------------------------- archive
def archive(a):
    need_root()
    PUB.mkdir(parents=True, exist_ok=True)
    path = PUB / f"rubalkhali-kg-{VERSION}-modules.tar.gz"
    source_dir = ROOT / "inputs" / "scientific"
    with path.open("xb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=1, mtime=0) as gz, \
            tarfile.open(fileobj=gz, mode="w|") as t:
        for f in sorted(source_dir.iterdir()):
            if f.suffix in (".ttl", ".owl") or f.name == "manifest.json":
                t.add(f, arcname="scientific/" + f.name)
        for n in LICENCE_FILES:
            t.add(HERE / n, arcname=n)
    expected = {r["file"]: r for r in json.loads((source_dir / "manifest.json").read_text())["records"]}
    seen = {}
    with tarfile.open(path, "r|gz") as t:
        for member in t:
            name = member.name.split("/")[-1]
            if name in expected:
                h, f = hashlib.sha256(), t.extractfile(member)
                for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
                    h.update(b)
                if member.size != expected[name]["bytes"] or h.hexdigest() != expected[name]["sha256"]:
                    raise SystemExit("archived module differs: " + name)
                seen[name] = h.hexdigest()
    if set(seen) != set(expected):
        raise SystemExit("module archive is incomplete")
    evidence("module-archive-validation.json", dict(passed=True, modules=len(seen), hashes=seen))


# ------------------------------------------------------------------- package
def package(a):
    need_root()
    for n in ["asserted_export.json", "parsed-export.json", "module-archive-validation.json", "release_checks.json",
              "ontology-validation.json"]:
        if not json.loads((ROOT / "evidence" / n).read_text())["passed"]:
            raise SystemExit(n)
    for n in LICENCE_FILES:
        shutil.copy2(HERE / n, PUB / n)
    shutil.copy2(HERE / "definitions.json", PUB / "definition-provenance.json")
    for src, dst in [("inputs/scientific/manifest.json", "input-modules-manifest.json"),
                     ("evidence/asserted_load/report.json", "asserted-loader-report.json"),
                     ("evidence/export_fixture.json", "export-fixture-validation.json"),
                     ("evidence/release_checks.json", "release-checks.json"),
                     ("evidence/ontology-validation.json", "ontology-validation.json")]:
        shutil.copy2(ROOT / src, PUB / dst)
    (PUB / "ontology").mkdir(exist_ok=True)
    for f in (ROOT / "ontology").iterdir():
        shutil.copy2(f, PUB / "ontology" / f.name)
    shutil.copy2(ROOT / "ontology/rubalkhali.owl", PUB / "rubalkhali.owl")
    if a.detection_module:
        shutil.copy2(a.detection_module, PUB / Path(a.detection_module).name)
    triples = json.loads((ROOT / "evidence/asserted_load/report.json").read_text())["triples"]
    files = json.loads((ROOT / "evidence/asserted_export.json").read_text())["files"]
    for f in files:
        f["url"] = BASE + f["name"]
    kit = ROOT / "rebuild-kit"
    kit.mkdir(exist_ok=False)
    shutil.copytree(HERE, kit / "code", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for n in LICENCE_FILES + ["input-modules-manifest.json", "asserted-loader-report.json",
                              "export-fixture-validation.json", "release-checks.json", "ontology-validation.json"]:
        shutil.copy2(PUB / n, kit / n)
    for n in ["parsed-export.json", "module-archive-validation.json"]:
        shutil.copy2(ROOT / "evidence" / n, kit / n)
    shutil.copy2(HERE / "README.md", kit / "README.md")
    secret = (ROOT / "database.private.env").read_text().split("DBA_PASSWORD=", 1)[1].splitlines()[0].encode()
    if any(secret in f.read_bytes() for f in kit.rglob("*") if f.is_file()):
        raise SystemExit("database credential found in the kit")
    kit_name = f"rubalkhali-kg-{VERSION}-kit.tar.gz"
    with tarfile.open(PUB / kit_name, "w:gz", compresslevel=1) as t:
        t.add(kit, arcname="rebuild-kit")
    listed = [(kit_name, "source", "Build, load and export code with the validation evidence.", "application/gzip"),
              (f"rubalkhali-kg-{VERSION}-modules.tar.gz", "modules",
               "Eighteen RDF modules, checksum manifest and licence notices.", "application/gzip"),
              ("rubalkhali.owl", "ontology",
               "OWL ontology with an English definition for each of its terms.", "application/rdf+xml")]
    if a.detection_module:
        listed.append((Path(a.detection_module).name, "optional-module",
                       "Optional module: detection of each genome in each shotgun library (relative abundance).",
                       "application/gzip"))
    for n, kind, description, mime in listed:
        f = PUB / n
        files.append(dict(name=n, url=BASE + n, bytes=f.stat().st_size, sha256=sha(f), kind=kind,
                          media_type=mime, description=description))
    graphs, counts = dict(asserted=GRAPH), dict(asserted=triples)
    pangenome = ROOT / "evidence" / "rakpr.json"
    if pangenome.exists():
        info = json.loads(pangenome.read_text())
        shutil.copy2(pangenome, PUB / "pangenome" / "pangenome-graph-validation.json")
        graphs["pangenome"], counts["pangenome"] = info["graph"], info["triples"]
        archive_name = "rakpr-kg-1.0.1.tar.gz"
        with (PUB / archive_name).open("xb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz, \
                tarfile.open(fileobj=gz, mode="w|") as t:
            for f in sorted((PUB / "pangenome").iterdir()):
                t.add(f, arcname="pangenome/" + f.name)
        f = PUB / archive_name
        files.append(dict(name=f.name, url=BASE + f.name, bytes=f.stat().st_size, sha256=sha(f), kind="pangenome-graph",
                          graph=info["graph"], media_type="application/gzip",
                          description="Knowledge graph of the cultured-genome and pangenome resource (RAK-PR 1.0.1), "
                                      "served in its own named graph: six Turtle modules, N-Quads and validation record."))
    manifest = dict(
        version=VERSION, release_mode="asserted-only", released_at=RELEASED, version_iri=f"{KB}v{VERSION}/",
        license="https://creativecommons.org/licenses/by/4.0/",
        license_scope="Project-authored RDF, ontology terms and metadata; imported content retains source licences.",
        third_party_licenses=BASE + "THIRD_PARTY_ATTRIBUTIONS.json", files=files, graphs=graphs,
        counts=counts, default_graph=GRAPH, available_modes=["asserted"], query_time_inference=False,
        input_manifest_url=BASE + "input-modules-manifest.json",
        input_manifest_sha256=sha(PUB / "input-modules-manifest.json"),
        source_repository="https://github.com/bio-ontology-research-group/empty-quarter-ecology-data",
        doi=DOI, previous_release="https://doi.org/10.5281/zenodo.25639436",
        previous_release_version="3.3.1", changes=CHANGES,
        definition_provenance=BASE + "definition-provenance.json")
    (PUB / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    from build_discovery import build
    build(PUB / "manifest.json", PUB)
    (PUB / "service-description.ttl").write_text(f"""@prefix sd: <http://www.w3.org/ns/sparql-service-description#> .
@prefix void: <http://rdfs.org/ns/void#> .
@prefix dct: <http://purl.org/dc/terms/> .
<https://rubalkhali.science/sparql> a sd:Service;
 sd:endpoint <https://rubalkhali.science/sparql>;
 sd:supportedLanguage sd:SPARQL11Query;
 sd:defaultDataset [ a sd:Dataset; sd:defaultGraph [ a sd:Graph; void:triples {triples}; dct:license <https://creativecommons.org/licenses/by/4.0/> ];
 sd:namedGraph [ a sd:NamedGraph; sd:name <{GRAPH}>; sd:graph [ a sd:Graph; void:triples {triples} ] ] ] .
""")
    deposit = ROOT / "deposit"
    deposit.mkdir(exist_ok=False)
    for name in sorted(DEPOSIT + LICENCE_FILES + [f["name"] for f in files]):
        os.link(PUB / name, deposit / name)
    (deposit / "SHA256SUMS").write_text("".join(sha(f) + "  " + f.name + "\n" for f in sorted(deposit.iterdir())))
    print(json.dumps(manifest, indent=2), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="step", required=True)
    s = sub.add_parser("ontology"); s.add_argument("--source", required=True)
    s = sub.add_parser("inputs"); s.add_argument("--modules", required=True); s.add_argument("--corrected", required=True)
    s.add_argument("--previous-manifest", required=True)
    sub.add_parser("stage"); sub.add_parser("load")
    s = sub.add_parser("export"); s.add_argument("--rapper", default="rapper")
    s = sub.add_parser("checks"); s.add_argument("--crosswalk", required=True); s.add_argument("--ec-accepted", required=True)
    sub.add_parser("archive")
    s = sub.add_parser("rakpr"); s.add_argument("--source", required=True); s.add_argument("--rapper", default="rapper")
    s = sub.add_parser("package"); s.add_argument("--detection-module")
    a = p.parse_args()
    globals()[a.step](a)


if __name__ == "__main__":
    main()

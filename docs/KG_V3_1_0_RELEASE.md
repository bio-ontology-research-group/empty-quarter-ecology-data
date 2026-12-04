# KG v3.1.0

KG v3.1.0 holds 46,134,023 asserted triples from seventeen modules in the graph
`https://rubalkhali.science/graph/asserted/3.1.0`. Project-authored RDF, terms,
definitions and dataset metadata are CC BY 4.0; imported vocabularies retain
their licences (LICENSE-DATA.md, THIRD_PARTY_ATTRIBUTIONS.json).

## Content relative to KG v3.0.1

| Module | In 3.1.0 |
|---|---|
| Taxonomy records | Each 16S profile is linked to the run that holds its read files. 29 specimens with two libraries have each profile on its own run, specimen T2Dr2 has one record on its 2025 run, and eleven profiles of sites 61-64 are included (1,246 profiles with reads). |
| Sequencing | 1,253 runs: the 1,242 runs of 3.0.1 and the eleven runs registered at ENA on 4 December 2026. The umbrella project links to PRJEB107792. |
| Read quality | Each read-quality record is attached to the run that holds the read file. |
| pH | Quality and unit use PATO_0001842 and UO_0000196. |
| Genome module | `rubalkhali_genome_bridge_v1.1.0.ttl`: 551 shotgun libraries, 554 runs, 549 assemblies and 5,438 genomes linked to specimens (210,071 triples). |
| Ontology | 374 terms with definitions: the 342 terms of 3.0.1 and the 32 terms of the genome module. |
| Other eleven modules | Byte-identical to 3.0.1. |

Every identifier of 3.0.1 keeps its meaning. Records added in 3.1.0 take
identifiers above the ranges used in 3.0.1; the identifiers of the second
T2Dr2 record of 3.0.1 (process `RAK_P290707` and its datasets, values and
qualities) are retired.

## Profile-to-run table

`metadata/amplicon/run_profile_crosswalk.tsv` gives the run of each of the
1,271 profiles of the released feature table. It is built by
`scripts/rdf/build_run_profile_crosswalk.py` from the sample sheets of the two
ampliseq executions and `metadata/amplicon/ena_run_files.tsv`, the read-file
names recorded at ENA for each of the 1,279 runs of PRJEB106069. Every profile
is assigned by the file name of its forward reads. The taxonomy generator
reads this table (`--run-profile-crosswalk`); the read-quality generator reads
the run-to-file table.

## Rebuild the modules

```sh
export EQ_RUN_PROFILE_CROSSWALK=$SOURCE/data/metadata/amplicon/run_profile_crosswalk.tsv
export EQ_EXPECTED_MANIFEST=/absolute/path/to/evidence/kg-v3.1.0/fresh_modules_manifest.json
bash scripts/release/rebuild_public_sources.sh $SOURCE /absolute/path/to/new-output
```

`$SOURCE` is the frozen source tree of release 3.0.0 with the generators of
this repository, `submission-sheet-sites61-64.tsv` in
`data/metadata/sra-submissions/` and the two tables above in
`data/metadata/amplicon/`. The driver checks the sixteen generated or pinned
modules against `evidence/kg-v3.1.0/fresh_modules_manifest.json`. Two
consecutive builds on 4 December 2026 gave identical files. Without the two
environment variables the same driver reproduces the sixteen modules of 3.0.0
byte for byte (checked on the same day).

## Build the graph

`scripts/release/kg310/release310.py` runs the steps `ontology`, `inputs`,
`stage`, `load`, `export`, `checks`, `archive` and `package` in a new release
directory and a new, loopback-only Virtuoso container (pinned image). Its
README lists the release conditions that `checks` asks of the loaded graph.
Run it on a server; the build of 4 December 2026 ran on the group server.

## Genome detection

`rubalkhali_genome_bridge_detection_v1.1.0.ttl.gz` (3,299,638 triples) is an
optional module for the same graph: the relative abundance of each genome in
each shotgun library.

## Pangenome knowledge graph

The release files carry the knowledge graph of the cultured-genome and
pangenome resource (RAK-PR 1.0.0: six Turtle files, 85,272 triples) in the
named graph `https://rubalkhali.science/graph/rakpr/1.0.0`. It shares the
namespace, has identifier ranges of its own and refers to 23 terms of the
asserted graph, all present there. Step `rakpr` of the release script loads,
exports and validates it; `evidence/kg-v3.1.0/pangenome-graph-validation.json`
holds the file checksums.

## Evidence

`evidence/kg-v3.1.0/` holds the release manifest, the seventeen-module
inventory, the release checks, the loader and export validation records, the
ontology, the rebuild kit and the expected hashes of the regenerated modules.

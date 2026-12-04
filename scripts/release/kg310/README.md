# Rub al-Khali KG 3.1.0

Release 3.1.0 holds seventeen RDF modules in one asserted graph
(https://rubalkhali.science/graph/asserted/3.1.0).

Content of this release, relative to 3.0.1 (doi:10.5281/zenodo.23134168):

- Each 16S profile is linked to the sequencing run that holds its read files.
  The link is read from the profile-to-run table
  (metadata/amplicon/run_profile_crosswalk.tsv in the source repository), which
  is built from the read-file names recorded at ENA for every run.
- Read-quality records are attached to the run that holds the read file.
- Runs and profiles of eleven specimens of the auxiliary sites 61-64
  (ENA runs registered on 4 December 2026).
- Genome module (rubalkhali_genome_bridge_v1.1.0.ttl): shotgun libraries, runs,
  assemblies and 5,438 representative genomes, linked to their specimens.
  The optional detection module gives the relative abundance of each genome in
  each shotgun library.
- pH records use PATO_0001842 and UO_0000196.
- The umbrella project links to PRJEB107792.
- The ontology includes the 32 terms of the genome module, each with a definition.

The release also carries the knowledge graph of the cultured-genome and
pangenome resource (RAK-PR 1.0.0; six Turtle files, 85,272 triples) in its own
named graph, https://rubalkhali.science/graph/rakpr/1.0.0. It uses the same
namespace with identifier ranges of its own and refers to terms of the
asserted graph. Step `rakpr` loads, exports and validates it.

Every identifier of release 3.0.1 keeps its meaning in 3.1.0. Records added in
3.1.0 take identifiers above the ranges used in 3.0.1.

## Rebuild

Scientific modules: the source repository
https://github.com/bio-ontology-research-group/empty-quarter-data-paper
regenerates them from the released tables with
`scripts/release/rebuild_public_sources.sh` (environment variables
`EQ_RUN_PROFILE_CROSSWALK` and `EQ_EXPECTED_MANIFEST` select this release).

Graph: unpack the modules archive, then run the steps of
`code/release310.py` in order, with `EQ_KG_ROOT` naming a new directory:
`ontology`, `inputs`, `stage`, `load`, `export`, `checks`, `archive`, `rakpr`, `package`.
`stage` starts a new, loopback-only database from the pinned Virtuoso image.
Python packages are listed in `code/backend-requirements.lock`; `export` uses
the Raptor `rapper` command to parse every exported file.

`release-checks.json` records the release conditions: one run per profile, one
profile per run, one run per read-quality record, well-formed OBO identifiers,
5,438 genomes, and equality of the profile-run links with the profile-to-run
table.

Project RDF and terms: CC BY 4.0. Software: MIT. Imported terms retain their
licences, listed in THIRD_PARTY_ATTRIBUTIONS.json.

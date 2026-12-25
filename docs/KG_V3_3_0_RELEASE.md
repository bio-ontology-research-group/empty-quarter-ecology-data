# KG v3.3.0

KG v3.3.0 holds 56,550,960 asserted triples from eighteen modules in the graph
`https://rubalkhali.science/graph/asserted/3.3.0`. The pangenome graph RAK-PR
1.0.1 (85,174 triples) is served beside it in
`https://rubalkhali.science/graph/rakpr/1.0.1`. The archive is
https://doi.org/10.5281/zenodo.25635592; the same files, the single modules and
the ontology serialisations are at https://bio2vec.net/data/empty-quarter/kg/3.3.0/.
Project-authored RDF, terms, definitions and dataset metadata are CC BY 4.0;
imported vocabularies retain their licences (LICENSE-DATA.md,
THIRD_PARTY_ATTRIBUTIONS.json).

Changes relative to v3.1.0, the previous archived release, are listed in
`manifest.json`. The modelling patterns and the tests are described in
[KG_V3_3_0_CORRECTIONS.md](KG_V3_3_0_CORRECTIONS.md). Every record identifier
of v3.1.0 keeps its meaning.

## Rebuild

`scripts/release/kg330/README.md` gives the steps. The modules are derived from
the modules of v3.2.0 by the deterministic migration `migrate_sio164.py`, and
`release330.py` loads, checks, exports and packages them in a new release
directory with a loopback-only Virtuoso container (pinned image). Run it on a
server. The generators under `scripts/rdf/` write the same patterns for new data.

## Evidence

`evidence/kg-v3.3.0/` holds the manifest, checksums, release checks, loader and
export reports, and the ontology validation of the published build.

## Genome detection

`rubalkhali_genome_bridge_detection_v1.1.0.ttl.gz` is an optional module for the
same graph: the relative abundance of each genome in each shotgun library.

# KG v3.3.1

KG v3.3.1 holds 56,570,722 asserted triples from eighteen modules in the graph
`https://rubalkhali.science/graph/asserted/3.3.1`. The pangenome graph RAK-PR
1.0.1 (85,174 triples) is served beside it in
`https://rubalkhali.science/graph/rakpr/1.0.1`. The archive is
https://doi.org/10.5281/zenodo.25639436; the same files, the single modules and
the ontology serialisations are at https://bio2vec.net/data/empty-quarter/kg/3.3.1/.
Project-authored RDF, terms, definitions and dataset metadata are CC BY 4.0;
imported vocabularies retain their licences (LICENSE-DATA.md,
THIRD_PARTY_ATTRIBUTIONS.json).

Every XRF value (19,763) has the unit percent (`obo:UO_0000187`) through `sio:SIO_000221` (has unit); the evidence is in
[XRF_ACQUISITION.md](XRF_ACQUISITION.md). The XRF shape (`shex/xrf.shex`) requires the unit. The definitions of
`rak:RAK_0000030`, `rak:RAK_2000012` and `rak:RAK_2000013` state the mass percentage. All other modules are identical to
those of v3.3.0, and every record identifier keeps its meaning. The modelling patterns are described in
[KG_V3_3_0_CORRECTIONS.md](KG_V3_3_0_CORRECTIONS.md).

## Rebuild

`scripts/release/kg331/README.md` gives the steps. The modules are derived from
the modules of v3.3.0 by `add_xrf_unit.py`, and
`release331.py` loads, checks, exports and packages them in a new release
directory with a loopback-only Virtuoso container (pinned image). Run it on a
server. The generators under `scripts/rdf/` write the same patterns for new data.

## Evidence

`evidence/kg-v3.3.1/` holds the manifest, checksums, release checks, loader and
export reports, and the ontology validation of the published build.

## Genome detection

`rubalkhali_genome_bridge_detection_v1.1.0.ttl.gz` is an optional module for the
same graph: the relative abundance of each genome in each shotgun library.

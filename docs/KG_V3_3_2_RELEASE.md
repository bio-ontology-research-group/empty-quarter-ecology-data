# KG v3.3.2

KG v3.3.2 holds 46,149,661 asserted triples from eighteen modules in the graph
`https://rubalkhali.science/graph/asserted/3.3.2`. The pangenome graph RAK-PR
1.0.1 (85,174 triples) is served beside it in
`https://rubalkhali.science/graph/rakpr/1.0.1`. The archive is
https://doi.org/10.5281/zenodo.25793294; the same files, the single modules and
the ontology serialisations are at https://bio2vec.net/data/empty-quarter/kg/3.3.2/.
Project-authored RDF, terms, definitions and dataset metadata are CC BY 4.0;
imported vocabularies retain their licences (LICENSE-DATA.md,
THIRD_PARTY_ATTRIBUTIONS.json).

Each of the 1,488,723 taxonomic assignments (`rak:RAK_0000081`) is about (`sio:SIO_000332`)
its FASTQ dataset and its taxon, and is the only bearer (`sio:SIO_000011`) of its read count and its relative
abundance. In v3.3.1 both abundances were also attributes of the taxon and of the dataset. The taxonomy
shape (`shex/taxonomy.shex`) requires exactly one bearer, and the module of v3.3.1 fails it. The definition of
`rak:RAK_0000081` states the pattern. All other modules are identical to
those of v3.3.1, and every record identifier keeps its meaning. The modelling patterns are described in
[KG_V3_3_0_CORRECTIONS.md](KG_V3_3_0_CORRECTIONS.md).

## Rebuild

`scripts/release/kg332/README.md` gives the steps. The modules are derived from
the modules of v3.3.1 by `assignment_about_taxon.py`, and
`release332.py` loads, checks, exports and packages them in a new release
directory with a loopback-only Virtuoso container (pinned image). Run it on a
server. The generators under `scripts/rdf/` write the same patterns for new data.

## Evidence

`evidence/kg-v3.3.2/` holds the manifest, checksums, release checks, loader and
export reports, and the ontology validation of the published build. `streaming.json` is the check of every amplicon
record; its five numbering messages are one gap, run `RAK_P290707` and its records, withdrawn before v3.3.0.

## Genome detection

`rubalkhali_genome_bridge_detection_v1.1.0.ttl.gz` is an optional module for the
same graph: the relative abundance of each genome in each shotgun library.

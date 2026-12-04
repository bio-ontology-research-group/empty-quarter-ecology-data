# Zenodo record text for KG v3.1.0 (new version of 10.5281/zenodo.23134168)

Title: The microbial diversity of Rub' al-Khali (Empty Quarter)
Version: 3.1.0
Licence: CC BY 4.0
Related identifier: is new version of 10.5281/zenodo.23134168

Description:

This dataset contains version 3.1.0 of the Rub al-Khali microbial survey
knowledge graph, integrating microbiome and environmental data from five
expeditions covering 60 core sampling sites and 10 named locations of special
interest in the Rub al-Khali (Empty Quarter), Saudi Arabia.

The asserted graph holds 46,134,023 triples from seventeen RDF modules. Version
3.1.0 links each 16S rRNA amplicon profile to the sequencing run that holds its
read files, using the file names recorded at ENA, and attaches each
read-quality record to its run. It includes the runs and profiles of eleven
specimens of the auxiliary sites 61-64, and a genome module with 551 shotgun
libraries, 554 runs, 549 assemblies and 5,438 representative genomes linked to
their specimens. An optional module gives the relative abundance of each genome
in each shotgun library. The ontology has 374 project terms, each with an
English definition. Every identifier of version 3.0.1 keeps its meaning.

The record also carries the knowledge graph of the cultured-genome and
pangenome resource (RAK-PR 1.0.0, 85,272 triples), served in its own named
graph on the same endpoint.

Files: the combined N-Quads export, the archive of the seventeen modules with
its checksum manifest, the ontology, the optional genome detection module, the
pangenome knowledge graph, the rebuild kit with the validation evidence, and
dataset descriptions in schema.org and DCAT. Endpoint:
https://rubalkhali.science/sparql. Source:
https://github.com/bio-ontology-research-group/empty-quarter-data-paper.

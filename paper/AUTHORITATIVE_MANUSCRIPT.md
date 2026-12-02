# Authoritative submission sources

The Scientific Data submission is a single article built from `sn-article.tex`.
It includes `01_introduction.tex`, `02_methods.tex`,
`03_knowledge_representation.tex`, `kg_model.tex`, `knowledge_examples.tex`,
`04_data_records.tex`, `05_validation.tex`, and `06_usage.tex`.
`main.tex` is a compatibility wrapper for the same article.

Protocol details are integrated into Methods. The Supplementary Information
file is built from `sn-supplement.tex`. The complete 93-channel XRF mapping and environmental
observations are repository data listed in Data Records. `xrf_table.tex`
and `env_table.tex` are retained generated artifacts, not article inputs.

The article uses `sn-bibliography.bib`, `sn-jnl.cls`, `sn-mathphys-num.bst`,
`updated_tables/samples_table.tex`, and the generated transect figure.
`02_methods_taxonomy.tex` and `sample_coverage_table.tex` are retained source
artifacts; their content is represented in the current Methods and sample table.
The paper workflow stages and builds one data-paper PDF; its ecology-paper
branch still builds that paper's main article and supplement.

The current Overleaf project is `6a741d888df17653bc201f8a`; the retired project
`6923feb98c08b3a931f0b384` is not authoritative. The manuscript describes
KG v3.0.1. Author contributions and final approval remain author-controlled.
Review packets retain their dated comparisons; the current unified review
supersedes earlier two-document submission packages.

## Revision of 23 November 2026

After the side-by-side review of 23 November the article gained one reconciliation
table of specimens, profiles and libraries (Technical Validation), a new Table 2 of
assay coverage by campaign and compartment (`updated_tables/assay_coverage_table.tex`,
replacing `updated_tables/samples_table.tex`), recommended genome subsets, a worked
example for specimen 10Dr2, the alignment fractions within species clusters, the
wording of XRF values as instrument signals, and a gene crosswalk between the Bakta
and Pyrodigal products (`EQ-PROT-CROSSWALK-v1.0.0`). The description-logic patterns
and six RDF listings moved to `sn-supplement.tex`, so there is now a Supplementary
Information file. Numbers and sources are recorded in
`../empty-quarter/data-paper-fix-20261123/README.txt`.

## Revision of 2 December 2026

After the two review reports of 2 December the introduction states the need and
positions the resource against recent desert genome descriptors; internal product
identifiers moved to Supplementary Table S3 and earlier analytical products to
Supplementary Section S5; Methods gained collection dates, read quality control, the
shotgun selection pattern, the failed assembly of 51Sr1 and the refined-subset genomes;
Technical Validation gained the technical-variation analysis of the doubly prepared
specimens, the blank benchmark, the per-analyte XRF agreement, cross-assay competency
questions on the genome bridge module and the run-to-profile check. New figures are in
`figures/descriptor/`; the two assay tables are generated
(`updated_tables/assay_coverage_table.tex`, `updated_tables/missingness_table.tex`).
The change log is `../empty-quarter/revision-20261202/data/CHANGES.md`.

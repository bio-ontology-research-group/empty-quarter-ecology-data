# Canonical MAG catalogue: Tier 1 staging

Status: **sequence archive, functional annotations and recruitment verified;
ENA deposit private until 25 November 2026**. These tables describe the 5,438
actual refined dRep representatives and the 551 read-bearing libraries.

- `library_metadata.tsv`: campaign, source site code, compartment and replicate
  for each library, with its ENA BioSample, experiment, run and primary-assembly
  accessions in study PRJEB125153 (secondary ERP204894). Three libraries carry two
  runs; 51Sr1 and F5Dr1 yielded no contigs and have no assembly accession.
- `../provenance/shotgun_library_dna_input.tsv`: kit, place of preparation, target
  input and DNA values of each of the 554 libraries (one ENA run each). The 402
  libraries of the 1 ng protocol have the recorded input in ng; the other 152 have the
  DNA concentration of the extract. A negative concentration is a reading below the
  blank (DNA not detected). Source: laboratory plate files compiled by Marwa Abdelhakim.
- `ena_genome_accessions.tsv`: the 12,434 refined bins deposited as binned
  metagenomes, their MIMAG tier, and for 5,437 representatives the MAG BioSample,
  analysis, GCA and sequence accessions. `48Dr2__self_SemiBin_25` (contamination
  exactly 10%) is deposited as a binned metagenome only. Sources and the GCA
  cross-check are described in
  `evidence/mag-catalogue-20261024/source/ena_deposit/README.md`.
- `refined_representatives.tsv`: representative-to-library/bin provenance and
  CheckM2 estimates and GTDB R232 lineages for the **actual refined dRep representatives**. The FASTA
  basename refers to `05_refine/_drep/out/dereplicated_genomes/` on IBEX.
  `legacy_link_target` records how the pickup catalogue links that identifier.
  It must not be used to assign refined-bin quality to a parent-bin FASTA.
  Taxonomy comes from the checksummed native GTDB-Tk v2.7.2 / R232 summaries;
  both their identifier sets and the upstream file checksums are checked.
- `gunc_progenomes3.tsv`: GUNC v1.1.1 chimerism screen of the 12,434 refined bins
  against proGenomes 3, with GUNC's scores and default verdict. `gunc_status` is
  `unscored` when the reference representation score is below 0.3 and otherwise
  `pass` or `flagged`: 9,597 / 2,300 / 537 bins and 4,319 / 837 / 282
  representatives. The unmodified GUNC output is
  `evidence/mag-catalogue-20261024/source/gunc/GUNC.progenomes_3.maxCSS_level.tsv`.
- `release_status.json`: source checksums, reconciled counts and open gates.
  `sequence_release`, `annotation_release` and `recruitment_release` denote
  verified staging candidates; `public_release` remains false.
- `genome_manifest.tsv`: per-FASTA size, SHA-256, contig count and base count.
- `packaging_receipt.json`: verified archive checksum, size and integrity checks.
- `analysis_receipt.json`: completion receipt of the annotation and recruitment
  rebuild, with the size and SHA-256 of `refined_functional_tables.tar.gz` and
  `refined_coverm_profiles.tar.gz`.

The archive is kept on the project storage of the compute cluster until it is deposited
(`release/refined_mags.tar.gz` of the catalogue build).
It contains 2,485,945 contigs and 20,490,828,267 bases; its compressed size is
7,215,750,013 bytes and SHA-256 is
`e7f46a9faee01ad7a723fe2fc4ad2310d19e0d2f1dbc832a787d8749a1303d6c`.
Authorized IBEX users can retrieve this file with `scp`; verify its checksum
against the receipt before use. `BULK_ARTIFACTS.tsv` records this private staging
location explicitly.

The planned public copy is the Zenodo deposit "Metagenome-assembled genome
catalogue of Rub' al-Khali (Empty Quarter) desert soils", v1.0.0 (pending DOI
placeholder `DATA-BULK-ARCHIVE-DOI`), to be linked from
https://rubalkhali.science/. `scripts/release/stage_mag_zenodo.py --out DIR` writes
its metadata tables, scoped data dictionary, README, Zenodo record metadata and
upload helper; `DIR/finish_on_ibex.sh` then hard-links the three archives from the
IBEX `release/` directory, checks them against the receipts and writes
`SHA256SUMS`. The staged upload set is
the folder `zenodo-v1.0.0/` of the catalogue build;
`upload_to_zenodo.sh` creates an unpublished draft with a reserved DOI and
uploads every file in `SHA256SUMS`. Record the DOI in `BULK_ARTIFACTS.tsv`, the
manuscript bibliography (`rubalkhali_mags_v1`) and the portal after publication.

The two analysis archives sit next to the sequence archive in the same IBEX
`release/` directory and are recorded in `BULK_ARTIFACTS.tsv`. Bakta v1.12.0
(database v6.0 full) and eggNOG-mapper v2.1.13 (eggNOG v5.0.2) annotated the exact
refined sequences; Bowtie2 v2.5.1, SAMtools v1.16.1 and CoverM v0.6.1 mapped all
551 libraries against a reference containing every refined contig. Jobs, resources
and the completion receipt are recorded in
`evidence/mag-catalogue-20261024/analysis_run.json`; all jobs completed on
30 October 2026. Parent-bin annotations and coverage are excluded.

Rebuild from the checked-in evidence snapshot with:

```bash
uv run python scripts/release/prepare_mag_metadata.py
uv run python scripts/release/build_cohort_product_manifest.py
PYTHONPATH=. uv run pytest -q tests/test_mag_metadata.py tests/test_cohort_product_manifest.py
```

Cross-paper cohort membership (`551 -> 550 -> 546 -> 545 -> 442 -> 441` shotgun
libraries, `1,271 -> 1,237 -> 1,227 -> 1,186` amplicon profiles, and `193`
archaeal competitive-mapping profiles), the strict vs operational MIMAG boundary
on `48Dr2__self_SemiBin_25` (`10.0%` contamination), the distinction between the
`19,186,792` Bakta release proteins (snapshot identifier `EQ-PROT-BAKTA-v1.0.0`)
and the `20,451,986` Pyrodigal representative proteins (snapshot identifier
`EQ-PROT-PYRODIGAL-REP-v1.0.0`, associated with the same `5,438` representative
genome identifiers; matching identifiers do not establish identical underlying
FASTA sequence contents or coordinates), and the four snapshot CoverM mapping
products are recorded in `metadata/cohorts/`.

The original source paths and unresolved issues are documented in
`evidence/mag-catalogue-20261024/README.md`. MAGs remain tabular/bulk data at
Tier 1; graph entities and ShEx validation belong to Tier 2.

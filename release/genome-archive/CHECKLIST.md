# Genome archive v1.1.0: what a person must do before and after deposit

This folder prepares version 1.1.0 of the genome-archive deposit. It extends `../zenodo-mag-v1.0.0/`
(the v1.0.0 recipe, never uploaded): all 29 v1.0.0 data files are unchanged; README.md and SHA256SUMS are
replaced; five files are added (relative-abundance table and its row index, Pyrodigal proteins, earlier KO
matrix and its method note). `FILES.tsv` lists every file with size, SHA-256, description, licence, product
and the companion papers that use it. Nothing has been uploaded.

Where the files are (Shaheen III)
- v1.0.0 set, read-only: `/project/k10018/empty-quarter-zenodo-v1.0.0/` (column `source` = `base`)
- v1.1.0 additions: `/scratch/hohndor/data-rev-20261202/cluster-prov/staging/deposit-v1.1.0/` (`source` = `extra`).
  /scratch is purged by KSL policy: copy this folder to /project (for example
  `/project/k10018/empty-quarter-zenodo-v1.1.0-additions/`) before the deposit if it will not happen soon, and
  pass the new folder with `--extra`.

Before uploading
1. Decide whether `library_batches.tsv` (laboratory batch, kit, date and run per library) is public (open
   question carried over from v1.0.0). If not, delete its row from FILES.tsv and its line from SHA256SUMS
   (and regenerate SHA256SUMS's own checksum in FILES.tsv).
2. Confirm the ORCIDs of Rund Tawfiq and Marwa Abdelhakim (marked "to confirm" in sn-article.tex). Five
   creators have no ORCID in the manuscript (Alajel, Kulmanov, Sivakumar, Wang, Rueping); the v1.0.0 draft
   metadata held ORCIDs for four of them (Alajel 0000-0002-8840-6931, Sivakumar 0009-0003-8029-0836,
   Wang 0000-0002-9604-7895, Rueping 0000-0003-4580-5227) whose source is not recorded: confirm and add them to
   `zenodo_metadata.json` if correct. Susana Martinez Arbas: the manuscript gives LCSB, University of
   Luxembourg; the v1.0.0 draft gave NIUM. The draft follows the manuscript.
3. Check the description and title in `zenodo_metadata.json`; version is 1.1.0.
4. Dry run as a short sbatch job (verifies every SHA-256 of 12.8 GB, sends nothing; done once in job 16384744):
   `bash upload_genome_archive.sh --base /project/k10018/empty-quarter-zenodo-v1.0.0 --extra <additions folder>`
5. Deposit (creates an unpublished draft with a reserved DOI; the token is read from the environment only):
   `ZENODO_TOKEN=<token with deposit:write> bash upload_genome_archive.sh --yes-deposit --base ... --extra ...`
   Total upload is about 12 GB; run it inside `tmux`/`screen` on the login node or split it, because a dropped
   SSH master kills processes started through it.

After uploading
6. Review the draft at https://zenodo.org/deposit (authors, licence CC BY 4.0, file list = FILES.tsv), then
   publish it there by hand.
7. Write the DOI into `BULK_ARTIFACTS.tsv`, the manuscript bibliography entry `rubalkhali_mags_v1`
   (placeholder `DATA-BULK-ARCHIVE-DOI`) and the portal; replace `ibex://` / `shaheen://` logical URIs of the
   four products in `metadata/cohorts/cohort_product_manifest.json` by the DOI.
8. Register the gene crosswalk (`EQ-PROT-CROSSWALK-v1.0.0`) in the product manifest if not done yet.

Known limits of the added files
- `genome_ko_legacy_v0.tsv.gz` is the sparse matrix `mag_by_ko_copy.npz` of the ecology build (11,395 KOs),
  written as a table. The product manifest names an upstream IBEX file `rep_ko_v2.tsv`
  (SHA-256 af1b7761...) that is not on Shaheen and was not compared byte for byte.
- `genome_relative_abundance_coverm070.tsv.gz`: the minimap2 version used inside CoverM 0.7.0 is not recorded
  in the Shaheen copies; the per-profile CoverM logs are on IBEX (paths in the `.samples.tsv`).

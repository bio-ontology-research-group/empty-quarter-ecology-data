# Catalogue novelty against other genome collections (revision, Dec 2026)

Question (reviewer): how many of the 5,438 species representatives of the Rub' al-Khali MAG catalogue have
no counterpart at the species level (95% average nucleotide identity) in other genome collections, and what does
the catalogue add for read recruitment of independent hot-desert metagenomes?

## Part 1: genome comparison

- Collections (`external_collections.tsv`: source, URL, retrieval date, genome files, archive checksums):
  the global desert-soil survey of Leung et al. (PRJNA832417), Tengger Desert (PRJEB60065), Negev biocrust
  (PRJEB36534) and SPIRE hot-desert, cold/polar and other soil genomes (packed set gathered for the proteome
  companion, `inputs/desert_set_sources.tsv`); Qaidam Basin (Liu et al. 2025); deserts of NW China
  (Li et al. 2026, PRJNA1532915); SMAG (Ma et al. 2023, all 40,039 MAGs of Zenodo 8223844, because the
  21,077-genome species set is only available on request); Microflora Danica MQ MAGs (Zenodo 15524854).
  GTDB R232 is covered by the GTDB-Tk classification of the catalogue (species name or not).
- Method: skani 0.3.1 `dist`, catalogue genomes as queries (`skani_dist.sbatch`). A counterpart is a genome
  with ANI >= 95% and aligned fraction >= 30% of the shorter genome (max of skani's two aligned fractions);
  10% (the dRep setting used to build the catalogue) and 50% are reported as sensitivity, as is the stricter
  rule that >= 30% of the catalogue genome itself aligns.
- Outputs: `per_genome_best_hits.tsv`, `summary_overall.tsv` (all genomes, the 4,319 passing GUNC, genomes
  with >= 90% completeness and < 5% contamination), `summary_by_collection.tsv`, `summary_by_domain.tsv`,
  `summary_by_phylum.tsv`, `summary_by_detection.tsv` (number of the 551 libraries in which the genome has a
  CoverM covered fraction >= 10%), `catalogue_novelty.pdf/.png`.

## Part 2: read recruitment

`recruitment_selection.tsv` lists the selection rule and the 11 runs (Sinai desert PRJNA810925, two lowest run
accessions per site label; Kuwait desert soil PRJEB108235, all runs), fixed before mapping. Neither study
contributed genomes to any reference. `fetch_reads.sh` streams the first 10 million read pairs of each run.
`recruit.sbatch` builds arm A (external desert collections dereplicated at 95%) and arm B (arm A plus the
catalogue genomes without a 95% counterpart in arm A), maps every mate with minimap2 -x sr and counts reads
whose primary alignment has >= 95% identity over >= 50% of the read. Output `recruitment_counts.tsv`,
summarised by `summarise_recruitment.py` into `recruitment_per_run.tsv`.

## Rerun

```bash
cp novelty.env.example novelty.env    # fill in paths
python3 download_external.py "$WORK/ext"          # login node with internet; restartable
bash fetch_reads.sh recruitment_selection.tsv "$WORK/reads" 10000000 4
for c in ours desert qaidam li2026 mfd smag; do sbatch --account=<acct> prepare_genomes.sbatch novelty.env $c; done
for c in desert qaidam li2026 mfd smag; do sbatch --account=<acct> skani_dist.sbatch novelty.env $c; done
sbatch --account=<acct> summarise.sbatch novelty.env     # -> WORK/results
sbatch --account=<acct> recruit.sbatch novelty.env       # -> WORK/recruit/recruitment_counts.tsv
python3 summarise_recruitment.py WORK/recruit/recruitment_counts.tsv recruitment_selection.tsv recruitment_per_run.tsv
python3 plot_novelty.py summary_by_collection.tsv catalogue_novelty
```

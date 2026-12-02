# Amplicon technical variation and blank-derived contaminant benchmark

`scripts/technical_variation.py` reads the canonical 16S feature table (bulk artifact,
`BULK_ARTIFACTS.tsv`, SHA-256 129f47d8...; the script refuses any other checksum) and
package metadata, and writes:

| Output | Content |
|---|---|
| `results/technical_variation.json` | every number, with its definition: C (recount), A (technical vs biological variation), B (blank benchmark) |
| `results/profile_metadata.tsv` | role, specimen, campaign, site, compartment, preparation, extraction blank per profile |
| `results/technical_pairs.tsv`, `results/reference_pairs.tsv` | pairwise distances (variant and genus level; Bray-Curtis and Jaccard; unrarefied and rarefied) |
| `results/paired_technical_vs_field_replicate_*.tsv`, `results/nearest_neighbour_*.tsv`, `results/alpha_rarefied.tsv` | per-specimen inputs of the paired test and the nearest-neighbour check |
| `results/contaminant_read_share_by_profile.tsv` | benchmark: share of each biological profile's reads in the 351 Trip 5 candidate contaminant variants |
| `results/contaminant_read_share_summary.tsv` | the same by campaign and compartment |
| `results/control_profiles.tsv` | every sequenced extraction blank and no-template control |
| `figures/technical_variation_genus_rarefied.{png,pdf}` | dissimilarity classes, technical pairs marked |

Rerun (Python 3.11 with numpy 2.1.3, scipy 1.14.1, pandas 2.2.3, matplotlib 3.9.4 as in
`environment/requirements.lock.txt`), from the repository root:

```bash
python analysis/amplicon_technical_variation/scripts/technical_variation.py \
    --table /path/to/feature-table-trips1-5.tsv --cache /path/to/cache-dir \
    --fasta /path/to/ASV_seqs-trips1-5.fasta
```

Defaults: rarefaction depth 10,000 reads, 100 rarefactions, 2,000 bootstrap replicates,
seed 20261202. Run time about 10 minutes on a workstation; memory under 8 GB.

Caveats: the contaminant share outside Trip 5 is an extrapolation (those profiles were
never compared with these blanks); a high share reproduced in both preparations of one
specimen indicates specimen DNA, not reagent DNA. Preparation labels for profiles absent
from `evidence/batch-adjacency-20261004/batch_meta.tsv` are inferred as documented in
`scripts/common.py`.

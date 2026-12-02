#!/bin/bash
# skani 0.3.1 distances of the 5,438 catalogue representatives (queries) against one collection
# (references), in reference chunks of 8,000 genomes to bound memory.
# Output: WORK/skani/<collection>.tsv.gz (skani dist columns, all pairs with AF >= 5% in either direction
# that pass skani's default 80% ANI screen).
# Usage: sbatch --account=<acct> skani_dist.sbatch ENV_FILE COLLECTION
#SBATCH --partition=workq
#SBATCH --job-name=nov-skani
#SBATCH --nodes=1
#SBATCH --time=06:00:00
set -euo pipefail
source "$1"; C=$2
T=$(nproc)
O=$WORK/skani; mkdir -p "$O/chunks_$C"
module load singularity >/dev/null 2>&1 || true
SK="singularity exec -B $WORK $SKANI_SIF skani"
$SK --version
split -l 8000 -d -a 3 "$WORK/lists/$C.txt" "$O/chunks_$C/ref_"
for r in "$O"/chunks_$C/ref_???; do
  [ -s "$r.tsv" ] && continue
  $SK dist -t "$T" --ql "$WORK/lists/ours.txt" --rl "$r" --min-af 5 -o "$r.tsv.part"
  mv "$r.tsv.part" "$r.tsv"
done
{ head -1 "$O/chunks_$C/ref_000.tsv"; for f in "$O"/chunks_$C/ref_???.tsv; do tail -n +2 "$f"; done; } | gzip > "$O/$C.tsv.gz"
rm -rf "$O/chunks_$C"
echo "$C: $(zcat "$O/$C.tsv.gz" | tail -n +2 | wc -l) pairs"

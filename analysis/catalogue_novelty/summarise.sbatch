#!/bin/bash
# Build external_collections.tsv and the novelty summary tables from the skani outputs.
# Usage: sbatch --account=<acct> summarise.sbatch ENV_FILE
#   ENV_FILE defines WORK, SCRIPTS (this folder), CANONICAL (metadata/metagenome/canonical of the package),
#   COVERM_TAR (refined_coverm_profiles.tar.gz), DESERT_ARCHIVE_TAR (+ .sha256 beside it), MAPPING_ACTIVATE
#   (a Python with pandas), optionally WRAP.
#SBATCH --partition=workq
# (shared-partition jobs were killed with signal 9 on 2 Dec 2026, so whole nodes are used)
#SBATCH --job-name=nov-sum
#SBATCH --nodes=1
#SBATCH --time=02:00:00
set -euo pipefail
source "$1"
if [ -n "${WRAP:-}" ] && [ -z "${EQ_ENVS_MOUNTED:-}" ]; then exec $WRAP bash "$0" "$@"; fi
eval "$MAPPING_ACTIVATE"
O=$WORK/results; mkdir -p "$O"
python3 -I "$SCRIPTS/build_collections_table.py" "$WORK" "$SCRIPTS/inputs/desert_set_sources.tsv" \
  "$DESERT_ARCHIVE_TAR.sha256" "$O/external_collections.tsv"
python3 -I "$SCRIPTS/summarise_novelty.py" --skani-dir "$WORK/skani" --lists-dir "$WORK/lists" \
  --desert-sources "$SCRIPTS/inputs/desert_set_sources.tsv" --canonical "$CANONICAL" --coverm "$COVERM_TAR" --out "$O"

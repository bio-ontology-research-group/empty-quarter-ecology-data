#!/bin/bash
# Unpack one genome collection into WORK/genomes/<collection>/ and write WORK/lists/<collection>.txt
# (one FASTA path per line). Archives stay packed in WORK/ext.
# Usage: sbatch --account=<acct> prepare_genomes.sbatch ENV_FILE COLLECTION
#   COLLECTION: ours | desert | qaidam | li2026 | mfd | smag
#SBATCH --partition=workq
# (shared-partition jobs were killed with signal 9 on 2 Dec 2026, so whole nodes are used)
#SBATCH --job-name=nov-prep
#SBATCH --nodes=1
#SBATCH --time=06:00:00
set -euo pipefail
source "$1"; C=$2
G=$WORK/genomes/$C; mkdir -p "$G" "$WORK/lists"
cd "$G"
case $C in
  ours)   tar -xzf "$EQ_REFINED_MAGS_TAR" ;;
  desert) tar -xzf "$DESERT_ARCHIVE_TAR" --wildcards '*/inputs/fastas/*' ;;
  qaidam) unzip -q -o "$WORK/ext/qaidam/1773mMAGs.zip" ;;
  li2026) for z in "$WORK"/ext/li2026/batch_*.zip; do unzip -q -o "$z" 'ncbi_dataset/data/*/*.fna'; done ;;
  mfd)    tar -xzf "$WORK/ext/mfd/MFD.ilm_mag.tar.gz" ;;
  smag)   # split archive; compression detected from the magic bytes of the first part
          parts=("$WORK"/ext/smag/mag.tar.gz.??)   # glob order = aa, ab, ...
          magic=$(od -An -tx1 -N3 "${parts[0]}" | tr -d ' ')
          case $magic in
            425a68) Z=-j ;; 1f8b*) Z=-z ;; *) Z= ;;
          esac
          cat "${parts[@]}" | tar -x $Z -f - ;;
  *) echo "unknown collection $C"; exit 1 ;;
esac
# nested per-genome archives (if any) are left compressed; skani reads .gz directly
find "$G" -type f \( -name '*.fa' -o -name '*.fna' -o -name '*.fasta' -o -name '*.fa.gz' -o -name '*.fna.gz' -o -name '*.fasta.gz' \) \
  -size +1k | sort > "$WORK/lists/$C.txt"
echo "$C: $(wc -l < "$WORK/lists/$C.txt") genome files"

#!/bin/bash
# Fetch the first N read pairs (default 10,000,000) of each selected run of recruitment_selection.tsv
# from the ENA FASTQ mirror. Only the leading part of each gzipped FASTQ is transferred (HTTP byte range,
# resumable), sized from ENA's read count and file size with a 1.5x margin and enlarged if too short.
# Needs internet (login node). Restartable: a mate is done when OUTDIR/<run>_<mate>.ok exists.
# A mate is accepted only when it holds min(N, ENA read_count) reads. Runs are fetched P at a time (default 2).
# Usage: fetch_reads.sh SELECTION_TSV OUTDIR [N_PAIRS] [P]
set -uo pipefail
SEL=$1; OUT=$2; N=${3:-10000000}; PAR=${4:-2}
mkdir -p "$OUT"
fetch_one() {
  local r=$1 OUT=$2 N=$3 info urls bytes_all rc exp m u fb want n attempt have ok=1
  [ -e "$OUT/$r.done" ] && return 0
  # filereport columns: run_accession, fastq_ftp, fastq_bytes, read_count
  info=$(curl -s "https://www.ebi.ac.uk/ena/portal/api/filereport?accession=$r&result=read_run&fields=fastq_ftp,fastq_bytes,read_count&format=tsv" | tail -1)
  urls=$(echo "$info" | cut -f2); bytes_all=$(echo "$info" | cut -f3); rc=$(echo "$info" | cut -f4)
  exp=$(( rc < N ? rc : N ))
  for m in 1 2; do
    [ -s "$OUT/${r}_${m}.ok" ] && continue
    u=$(echo "$urls" | tr ';' '\n' | grep "_${m}.fastq.gz")
    fb=$(echo "$bytes_all" | tr ';' '\n' | sed -n "${m}p")
    want=$(python3 -c "print(min($fb, int(1.5*$fb*$exp/$rc)+1))")
    for attempt in 1 2 3 4 5 6 7 8; do
      have=$(stat -c %s "$OUT/${r}_${m}.part.gz" 2>/dev/null || echo 0)
      # resume by hand (curl cannot combine --continue-at with --range); no curl --retry, which would append
      # a restarted transfer to the same output: the attempt loop resumes from the current size instead
      [ "$have" -lt "$want" ] && curl -sS --max-time 3600 -r "$have-$((want-1))" "https://$u" \
        >> "$OUT/${r}_${m}.part.gz" 2>>"$OUT/curl_errors.log"
      zcat "$OUT/${r}_${m}.part.gz" 2>/dev/null | head -n $((exp*4)) | gzip -1 > "$OUT/${r}_${m}.fq.gz"
      n=$(( $(zcat "$OUT/${r}_${m}.fq.gz" | wc -l) / 4 ))
      echo -e "$r\t$m\thttps://$u\t$n\t$exp\t$(stat -c %s "$OUT/${r}_${m}.part.gz")\t$(date -I)" >> "$OUT/fetch_log.tsv"
      # whole file transferred: ENA read_count can count both mates, so accept what the file holds
      if [ "$n" -lt "$exp" ] && [ "$(stat -c %s "$OUT/${r}_${m}.part.gz")" -ge "$fb" ]; then exp=$n; fi
      if [ "$n" -eq "$exp" ]; then echo "$n" > "$OUT/${r}_${m}.ok"; rm -f "$OUT/${r}_${m}.part.gz"; break; fi
      # short: if the partial file is complete, ask for more bytes; otherwise the resume continues it
      [ "$(stat -c %s "$OUT/${r}_${m}.part.gz")" -ge "$want" ] && want=$(python3 -c "print(min($fb, int($want*1.5)))")
    done
    [ -s "$OUT/${r}_${m}.ok" ] || ok=0
  done
  if [ $ok = 1 ]; then date -I > "$OUT/$r.done"; echo "ok $r $exp pairs"; else echo "FAILED $r"; fi
}
export -f fetch_one
awk -F'\t' 'NR>1 && $9=="yes"{print $1}' "$SEL" | xargs -P "$PAR" -I{} bash -c 'fetch_one "$@"' _ {} "$OUT" "$N"
echo "ALL DONE"

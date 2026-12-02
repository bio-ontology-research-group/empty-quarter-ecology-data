#!/bin/bash
# Part 2: read recruitment of independent hot-desert metagenomes against
#   arm A: the external desert genome collections, dereplicated at 95% ANI (skani triangle + greedy, larger genome first)
#   arm B: arm A plus the catalogue representatives that have no 95% counterpart (AF >= 30% of the shorter genome)
#          among the arm A representatives (i.e. A and the catalogue dereplicated together, external genome kept)
# Mapping: minimap2 -x sr with base-level alignment (-c), primary alignments only, each mate mapped as a single read,
# one merged multi-part index (--split-prefix). A read counts as recruited when its primary alignment has
# >= 95% identity (PAF matches / alignment block length) over >= 50% of the read length. Same settings in both arms.
# Usage: sbatch --account=<acct> recruit.sbatch ENV_FILE
#   ENV_FILE defines WORK, SKANI_SIF, SCRIPTS (this folder), READS (fetch_reads.sh output), MAPPING_ACTIVATE,
#   optionally WRAP (command that makes the mapping environment visible, re-executes this script under it)
#SBATCH --partition=workq
#SBATCH --job-name=nov-recruit
#SBATCH --nodes=1
#SBATCH --time=12:00:00
set -euo pipefail
source "$1"
# minimap2 runs inside the mapping environment (WRAP, if set, makes it visible); skani runs from its Singularity
# image outside that wrapper (Singularity cannot mount inside it). Python steps use the system python3.
mm() { ${WRAP:-} bash -c "$MAPPING_ACTIVATE; minimap2 \"\$@\"" _ "$@"; }
T=$(nproc)
R=$WORK/recruit; mkdir -p "$R/tmp"; cd "$R"; export TMPDIR=$R/tmp
module load singularity >/dev/null 2>&1 || true
SK="singularity exec -B $WORK $SKANI_SIF skani"
mm --version > versions.txt; $SK --version >> versions.txt

# 1. external desert genomes (arm A input)
/usr/bin/python3 -I - "$SCRIPTS/inputs/desert_set_sources.tsv" "$WORK/lists" > A_all.txt <<'EOF'
import sys, os, csv
src, lists = sys.argv[1:3]
sub = {r["genome"]: r["subcollection"] for r in csv.DictReader(open(src), delimiter="\t")}
keep = {"leung_survey", "tengger", "negev_crust", "spire_hot_desert_soil"}
def stem(p):
    b = os.path.basename(p)
    for e in (".gz", ".fa", ".fna", ".fasta"):
        b = b[:-len(e)] if b.endswith(e) else b
    return b
for l in open(os.path.join(lists, "desert.txt")):
    l = l.strip(); s = stem(l)
    alt = s.replace("GCF_", "GCA_")
    if sub.get(s, sub.get(alt)) in keep:
        print(l)
for c in ("qaidam", "li2026"):
    for l in open(os.path.join(lists, c + ".txt")):
        if l.strip():
            print(l.strip())
EOF
echo "arm A input genomes: $(wc -l < A_all.txt)"
# genome lengths (FASTA files are uncompressed here), in parallel
[ -s sizes.tsv ] || cat A_all.txt "$WORK/lists/ours.txt" | tr '\n' '\0' | \
  xargs -0 -P "$T" -n 50 awk '!/^>/{n[FILENAME]+=length($0)} END{for(f in n) print f "\t" n[f]}' > sizes.tsv
echo "sizes: $(wc -l < sizes.tsv)"

# 2. dereplicate arm A at 95%
[ -s A_triangle.tsv ] || $SK triangle -t "$T" -l A_all.txt -E --min-af 5 -o A_triangle.tsv
/usr/bin/python3 -I "$SCRIPTS/derep_reference.py" A_triangle.tsv A_all.txt sizes.tsv A_reps.txt --min-af 30

# 3. catalogue genomes without a counterpart among arm A representatives
[ -s ours_vs_A.tsv ] || $SK dist -t "$T" --ql "$WORK/lists/ours.txt" --rl A_reps.txt --min-af 5 -o ours_vs_A.tsv
awk -F'\t' 'NR>1 && $3>=95 && ($4>=30 || $5>=30){print $2}' ours_vs_A.tsv | sort -u > ours_matched_A.txt
grep -vxF -f ours_matched_A.txt "$WORK/lists/ours.txt" > ours_novel_vs_A.txt || true
cat A_reps.txt ours_novel_vs_A.txt > B_reps.txt
echo "arm A reps: $(wc -l < A_reps.txt); catalogue genomes added in arm B: $(wc -l < ours_novel_vs_A.txt)"

# 4. references with genome-prefixed contig names, and minimap2 indexes
for arm in A B; do
  [ -s ref_$arm.mmi ] && continue
  /usr/bin/python3 -I - ${arm}_reps.txt "$WORK/lists/ours.txt" ref_$arm.contig2genome.tsv > ref_$arm.fa <<'EOF'
import sys, gzip, os
reps, ours, c2g = sys.argv[1:4]
ours = set(l.strip() for l in open(ours))
out = open(c2g, "w")
for i, f in enumerate(l.strip() for l in open(reps)):
    if not f:
        continue
    origin = "catalogue" if f in ours else "external"
    op = gzip.open if f.endswith(".gz") else open
    for l in op(f, "rt"):
        if l.startswith(">"):
            name = "g%d__%s" % (i, l[1:].split()[0])
            out.write(name + "\t" + f + "\t" + origin + "\n")
            sys.stdout.write(">" + name + "\n")
        else:
            sys.stdout.write(l)
EOF
  mm -x sr -I 64G -t "$T" -d ref_$arm.mmi ref_$arm.fa
  rm -f ref_$arm.fa
done

# 5. map each run and mate (only runs whose fetch finished: READS/<run>.done)
for fq in "$READS"/*_1.fq.gz; do b=$(basename "$fq" _1.fq.gz); [ -e "$READS/$b.done" ] || { echo "run $b not complete"; exit 1; }; done
printf "run\tmate\treads\tarm\trecruited\trecruited_to_catalogue_genomes\n" > recruitment_counts.tsv.part
for fq in "$READS"/*_1.fq.gz "$READS"/*_2.fq.gz; do
  b=$(basename "$fq" .fq.gz); run=${b%_*}; mate=${b##*_}
  n=$(( $(zcat "$fq" | wc -l) / 4 ))
  for arm in A B; do
    mm -x sr -c --secondary=no -t "$T" --split-prefix "$TMPDIR/sp_${b}_$arm" ref_$arm.mmi "$fq" 2>/dev/null \
      | awk -F'\t' '$10/$11>=0.95 && ($4-$3)/$2>=0.5 {print $1"\t"$6}' | sort -u -k1,1 > hits.tmp
    tot=$(wc -l < hits.tmp)
    cat_n=$(awk -F'\t' 'NR==FNR{if($3=="catalogue")c[$1]=1;next} ($2 in c)' ref_$arm.contig2genome.tsv hits.tmp | wc -l)
    printf "%s\t%s\t%s\t%s\t%s\t%s\n" "$run" "$mate" "$n" "$arm" "$tot" "$cat_n" >> recruitment_counts.tsv.part
  done
done
mv recruitment_counts.tsv.part recruitment_counts.tsv
rm -f hits.tmp
cat recruitment_counts.tsv

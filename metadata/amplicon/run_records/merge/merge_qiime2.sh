#!/bin/bash
#SBATCH --job-name=qiime2-merge
#SBATCH --cpus-per-task=4
#SBATCH --time=02:00:00
#SBATCH --mem=32Gb
#SBATCH --partition=batch

module load qiime/2.0/qiime2-2024.10

# Paths
MASTER_DIR='/ibex/scratch/projects/c2014/EmptyQuarter_Data/soil/amplicon_16S/novaseq_14_07_25/final_analysis/tables'
MASTER_REPS='/ibex/scratch/projects/c2014/EmptyQuarter_Data/soil/amplicon_16S/novaseq_14_07_25/final_analysis/qiime2_working_directory/1_prelim_filtering/rep-seqs.qza'
TRIP5_DIR='/ibex/scratch/projects/c2014/EmptyQuarter_Data/soil/amplicon_16S/Trip5/analysis/ampliseq/results_trip5_fixed/qiime2/input'
MERGE_DIR='/ibex/scratch/projects/c2014/EmptyQuarter_Data/soil/amplicon_16S/Trip5/analysis/ampliseq/merged_qiime2'

mkdir -p $MERGE_DIR

echo 'Merging Tables...'
qiime feature-table merge \
  --i-tables $MASTER_DIR/table-decontam-filtered-clean.qza \
  --i-tables $TRIP5_DIR/table.qza \
  --o-merged-table $MERGE_DIR/merged-table.qza

echo 'Merging Sequences...'
qiime feature-table merge-seqs \
  --i-data $MASTER_REPS \
  --i-data $TRIP5_DIR/rep-seqs.qza \
  --o-merged-data $MERGE_DIR/merged-rep-seqs.qza

echo 'Merging Taxonomy...'
qiime feature-table merge-taxa \
  --i-data $MASTER_DIR/taxonomy.qza \
  --i-data $TRIP5_DIR/taxonomy.qza \
  --o-merged-data $MERGE_DIR/merged-taxonomy.qza

echo 'Exporting Results...'
# Export Table
qiime tools export \
  --input-path $MERGE_DIR/merged-table.qza \
  --output-path $MERGE_DIR/exported_table

biom convert \
  -i $MERGE_DIR/exported_table/feature-table.biom \
  -o $MERGE_DIR/feature-table.tsv \
  --to-tsv

# Export Sequences
qiime tools export \
  --input-path $MERGE_DIR/merged-rep-seqs.qza \
  --output-path $MERGE_DIR/exported_seqs

# Export Taxonomy
qiime tools export \
  --input-path $MERGE_DIR/merged-taxonomy.qza \
  --output-path $MERGE_DIR/exported_taxonomy

mv $MERGE_DIR/exported_seqs/dna-sequences.fasta $MERGE_DIR/ASV_seqs.fasta
mv $MERGE_DIR/exported_taxonomy/taxonomy.tsv $MERGE_DIR/taxonomy.tsv

echo 'Cleanup...'
rm -rf $MERGE_DIR/exported_table $MERGE_DIR/exported_seqs $MERGE_DIR/exported_taxonomy

echo 'Done.'

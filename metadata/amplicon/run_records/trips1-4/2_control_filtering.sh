################# Decontamination ##################

echo "Contamination identification from control samples..."

# Step 1: Identify contaminants using all controls
qiime quality-control decontam-identify \
    --i-table ../1_prelim_filtering/tax_filtered-table.qza \
    --m-metadata-file ../metadata.tsv \
    --p-method 'prevalence' \
    --p-prev-control-column 'control' \
    --p-prev-control-indicator 'yes' \
    --o-decontam-scores decontam-scores-0.52.qza \
    --verbose

echo "Decontam identification complete. Creating visualization..."

# Step 2: Visualize the decontam scores
qiime quality-control decontam-score-viz \
    --i-decontam-scores decontam-scores-0.52.qza \
    --i-table ../1_prelim_filtering/tax_filtered-table.qza \
    --p-threshold 0.52 \
    --o-visualization decontam-viz-0.52.qzv

echo "Decontam visualization created: decontam-viz-0.52.qzv"
echo "Review this file to choose appropriate threshold (default: 0.1)"

# Step 3: Filter out contaminants
qiime feature-table filter-features \
  --i-table ../1_prelim_filtering/tax_filtered-table.qza \
  --m-metadata-file decontam-scores-0.52.qza \
  --p-where '"p" >= 0.52' \
  --o-filtered-table table-decontam-0.52.qza

# # Step 3.1: Contaminants table
# qiime feature-table filter-features \
#   --i-table tax_filtered-table.qza \
#   --m-metadata-file decontam-scores-0.52.qza \
#   --p-where '"p" < 0.52' \
#   --o-filtered-table contaminants-0.52.qza

# Step 4: Summarize tables
qiime feature-table summarize \
  --i-table table-decontam-0.52.qza \
  --o-visualization table-decontam-0.52.qzv \
  --m-sample-metadata-file ../metadata.tsv

qiime feature-table summarize \
  --i-table contaminants-0.52.qza \
  --o-visualization contaminants-0.52.qzv \
  --m-sample-metadata-file ../metadata.tsv
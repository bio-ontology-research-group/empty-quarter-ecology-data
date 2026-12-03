################# Secondary Filtering ##################
# Remove very rare (frequency < 5) / low-prevalence (samples < 2) ASVs
qiime feature-table filter-features \
	--i-table ../2_control_filtering/table-decontam-0.52.qza \
	--p-min-frequency 5 \
	--p-min-samples 2 \
	--o-filtered-table table-decontam-0.52-filtered.qza

# Filter the table to exclude samples where control='yes' OR type='T' (Tiannyu's samples)
qiime feature-table filter-samples \
  --i-table table-decontam-0.52-filtered.qza \
  --m-metadata-file ../metadata.tsv \
  --p-where "control!='yes' AND type!='T' AND type!='control'" \
  --o-filtered-table table-decontam-0.52-filtered-clean.qza

# Check how many samples remain
qiime feature-table summarize \
  --i-table table-decontam-0.52-filtered-clean.qza \
  --m-sample-metadata-file ../metadata.tsv \
  --o-visualization table-decontam-0.52-filtered-clean.qzv

# Export decontaminated, filtered feature table to readable formats (TSV, BIOM)
qiime tools export \
	--input-path table-decontam-0.52-filtered-clean.qza \
	--output-path decontam_filtered_table

biom convert \
	-i decontam_filtered_table/feature-table.biom \
	-o decontam_filtered_table/feature-table.tsv \
	--to-tsv

cp decontam_filtered_table/feature-table.tsv decontam-filtered-clean-table.tsv

# Filter Qiime2 feature table
qiime feature-table filter-seqs \
	--i-data ../1_prelim_filtering/rep-seqs.qza \
	--i-table table-decontam-0.52-filtered-clean.qza \
	--o-filtered-data decontam-filtered-clean-sequences.qza

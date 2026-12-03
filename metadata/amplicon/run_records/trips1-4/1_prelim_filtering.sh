################# ASV Filtering ##################

# Convert ASV sequence table to biom format
sed '/^# Constructed from biom file/d' ASV_table.tsv > biom-table.txt

biom convert \
	-i biom-table.txt \
	-o table.biom \
	--table-type="OTU table" \
	--to-hdf5

# Import converted biom table to Qiime2 feature table
qiime tools import \
	--input-path table.biom \
	--type 'FeatureTable[Frequency]' \
	--input-format BIOMV210Format \
	--output-path table.qza

# Convert ASV sequences to Qiime2 represntative sequences file
qiime tools import \
	--input-path ASV_seqs.fasta \
	--type 'FeatureData[Sequence]' \
	--output-path rep-seqs.qza

# Convert DADA2 taxonomy table into Qiime2 taxon table
Rscript parse_dada2_taxonomy.R ASV_seqs.tsv

qiime tools import \
	--type 'FeatureData[Taxonomy]' \
	--input-format HeaderlessTSVTaxonomyFormat \
	--input-path tax.tsv \
	--output-path taxonomy.qza

# Filter out assignments starting with "mitochondira" and "chloroplast"
qiime taxa filter-table \
	--i-table table.qza \
	--i-taxonomy taxonomy.qza \
	--p-exclude "mitochondria,chloroplast" \
	--p-mode contains \
	--o-filtered-table tax_filtered-table.qza
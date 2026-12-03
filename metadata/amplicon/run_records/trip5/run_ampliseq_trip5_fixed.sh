#!/bin/bash
#SBATCH --job-name=nf-ampliseq-trip5-fixed
#SBATCH --cpus-per-task=2
#SBATCH --time=5-00:00:00
#SBATCH --mem=16Gb
#SBATCH --partition=batch

module load nextflow
module load singularity

nextflow run nf-core/ampliseq \
  -profile kaust \
  -c ibex_dada2.config \
  --FW_primer CCTACGGGNGGCWGCAG \
  --RV_primer GGACTACNVGGGTWTCTAAT \
  --input samplesheet.tsv \
  --outdir results_trip5_fixed \
  --illumina_novaseq \
  -r 2.14.0 \
  -w work_fixed \
  -resume

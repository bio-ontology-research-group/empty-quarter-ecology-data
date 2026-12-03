#!/bin/sh
#SBATCH --job-name=nf-ampliseq
#SBATCH --cpus-per-task=2
#SBATCH --time=20:00:00
#SBATCH --mem=8Gb

module load nextflow
module load singularity


nextflow run nf-core/ampliseq \
  -profile kaust \
  -c custom.config \
  --FW_primer CCTACGGGNGGCWGCAG \
  --RV_primer GGACTACNVGGGTWTCTAAT \
  --input samplesheet_abderahmane.tsv \
  --outdir results_abderahmane \
  --illumina_novaseq \
  -r 2.14.0


#!/bin/bash
# Record of a round-5 check run (Shaheen III, Nov 2026). Site-specific locations are
# environment variables without defaults; submit from the folder that should receive the log.
#SBATCH --job-name=r5d-genecall
#SBATCH --account=k10018
#SBATCH --partition=workq
#SBATCH --nodes=1
#SBATCH --time=06:00:00
#SBATCH --output=%x-%j.log
set -euo pipefail
W=${R5_GENECALL_WORK:?working folder}
"${EQ_PYRODIGAL_PYTHON:?Python with pyrodigal 3.7.1}" "$(dirname "$0")/genecall_compare.py" $W/out ${LIMIT:-0}

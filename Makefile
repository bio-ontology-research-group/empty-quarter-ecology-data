SHELL := /usr/bin/env bash
PYTHON ?= python3
VENV ?= .venv
# Python of the locked environment (make env); every test, number and figure
# target runs with it.
VENV_PYTHON ?= $(VENV)/bin/python
MAMBA ?= micromamba
CONDA_ENV ?= .conda-env
SOURCE_DATE_EPOCH ?= 1785888000
# Manuscript checkout that sync-paper copies from (default: sibling folder).
MANUSCRIPT_DIR ?= ../empty-quarter-data-current

# Tests that need only files tracked in Git (plus the bootstrap layout).
TEST_FILES := \
	workflow/tests/test_capture_source_snapshot.py \
	workflow/tests/test_control_analysis_inputs.py \
	workflow/tests/test_core_kg_wiring.py \
	workflow/tests/test_data_paper_figure_wiring.py \
	workflow/tests/test_ecology_workflow_wiring.py \
	workflow/tests/test_environment_lock_alignment.py \
	workflow/tests/test_release_dictionary.py \
	tests/test_kg301_paper_release.py \
	tests/test_ph_trip4_specimens.py \
	tests/test_assay_tables.py \
	tests/test_mag_metadata.py \
	tests/test_cohort_product_manifest.py \
	tests/test_cohort_manifest_regeneration.py \
	$(wildcard tests/test_run_profile_crosswalk.py tests/test_genome_bridge.py)

# Tests marked @pytest.mark.bulk(...) need files installed by
# scripts/release/download_bulk_artifacts.sh; `make test` deselects them and
# `make test-bulk` runs them, skipping (with the missing file named) any whose
# input is not installed.
PYTEST := $(VENV_PYTHON) -m pytest -q -p no:cacheprovider

DESCRIPTOR_FIGURES := fig1_assay_completeness.py fig2_genome_quality.py \
	fig3_read_recruitment.py fig4_novelty_accumulation.py make_captions.py

.PHONY: all bootstrap env env-linux-exact check-env manifest verify test test-bulk \
	numbers figures paper sync-paper evidence-stub clean

all: check-env verify test numbers figures paper

bootstrap:
	bash scripts/release/bootstrap_package_layout.sh .

env:
	uv venv --python 3.11 $(VENV)
	uv pip sync --python $(VENV)/bin/python environment/requirements.lock.txt

env-linux-exact:
	$(MAMBA) create --yes --prefix "$(CURDIR)/$(CONDA_ENV)" \
		--file environment/conda-linux-64.lock
	"$(CURDIR)/$(CONDA_ENV)/bin/python" -m pip install \
		--no-deps --require-hashes -r environment/pip-overlay.lock.txt

# Fails with an instruction when the locked Python environment is missing.
check-env:
	@if [[ ! -x "$(VENV_PYTHON)" ]]; then \
		echo "The locked Python environment is missing ($(VENV_PYTHON))." >&2; \
		echo "Create it first with 'make env' (needs uv; installs environment/requirements.lock.txt)," >&2; \
		echo "or point VENV=... / VENV_PYTHON=... at an existing environment built from that lock file." >&2; \
		exit 2; \
	fi
	@"$(VENV_PYTHON)" -c "import biom, matplotlib, numpy, pandas, pytest, rdflib, scipy" 2>/dev/null || { \
		echo "$(VENV_PYTHON) lacks packages of environment/requirements.lock.txt; rerun 'make env'." >&2; \
		exit 2; }

manifest: bootstrap
	$(PYTHON) scripts/release/build_repository_manifest.py . --write

verify: bootstrap
	$(PYTHON) scripts/release/verify_repository.py .

test: check-env bootstrap
	$(VENV_PYTHON) scripts/manuscript/test_manuscript_consistency.py
	$(PYTEST) -m "not bulk" $(TEST_FILES)

test-bulk: check-env bootstrap
	$(PYTEST) -rs -m bulk $(TEST_FILES)

# Numbers of the manuscript in paper/ against the package; exits non-zero on a
# mismatch. Another manuscript folder: make numbers NUMBERS_ARGS="--paper-dir <dir>".
numbers: check-env bootstrap
	$(VENV_PYTHON) scripts/manuscript/check_manuscript_numbers.py $(NUMBERS_ARGS)

# Descriptor figures from the committed result tables, copied to
# paper/figures/descriptor. The technical-variation figure needs the bulk
# feature table (analysis/amplicon_technical_variation/README.md); its
# committed PDF is copied unchanged.
figures: check-env
	cd analysis/descriptor_checks/scripts && for script in $(DESCRIPTOR_FIGURES); do \
		SOURCE_DATE_EPOCH=$(SOURCE_DATE_EPOCH) MPLBACKEND=Agg "$(abspath $(VENV_PYTHON))" $$script || exit 1; \
	done
	mkdir -p paper/figures/descriptor
	cp analysis/descriptor_checks/figures/F[1-4]_*.pdf \
		analysis/amplicon_technical_variation/figures/technical_variation_genus_rarefied.pdf \
		paper/figures/descriptor/

paper:
	cd paper && for document in sn-article sn-supplement; do \
		SOURCE_DATE_EPOCH=$(SOURCE_DATE_EPOCH) FORCE_SOURCE_DATE=1 \
		latexmk -pdf -interaction=nonstopmode -halt-on-error $$document.tex || exit 1; \
	done

# Copy the authoritative manuscript sources into paper/ (see the script header).
sync-paper:
	$(PYTHON) scripts/manuscript/sync_paper_sources.py "$(MANUSCRIPT_DIR)" paper

evidence-stub: bootstrap
	@echo "Stub only: a wiring check, not a knowledge-graph build (REPRODUCE.md, step 4)."
	workflow/bin/bootstrap_nextflow.sh run workflow/main.nf \
		-profile bare,test -stub-run \
		--project_root "$(CURDIR)" \
		--ecology_paper "$(CURDIR)/../ecology/empty-quarter-amplicon" \
		--stage evidence \
		--outdir "$(CURDIR)/results/evidence-stub"

clean:
	cd paper && latexmk -C sn-article.tex && latexmk -C sn-supplement.tex

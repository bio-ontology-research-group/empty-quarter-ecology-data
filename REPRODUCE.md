# Reproducing the data descriptor

KG v3.0.1 is publicly archived at https://doi.org/10.5281/zenodo.23134168.
Its sixteen modules, asserted export and rebuild kit have a checksum-pinned
reproduction path described in [the release guide](docs/KG_V3_0_1_RELEASE.md).

The broader analytical repository contains scientific producer inputs and
historical acquisition tables. Current companion-analysis climate packages
are selected by `metadata/climate/current_analysis_inputs.json` and match the
ecology repository's corrected inputs. Frozen KG observations retain their
published module hashes. Small and medium files are committed; larger inputs
are listed with byte counts and SHA-256 in `BULK_ARTIFACTS.tsv`.
Raw-read-to-table reconstruction still requires public sequencing access and
complete upstream processing records.

## 1. Checkout and install the bulk inputs

The GitHub repository and release assets are public; the downloader uses `gh`
when it is installed and anonymous HTTPS otherwise:

```bash
git clone https://github.com/bio-ontology-research-group/empty-quarter-ecology-data.git
cd empty-quarter-ecology-data
bash scripts/release/download_bulk_artifacts.sh
bash scripts/release/bootstrap_package_layout.sh .
python3 scripts/release/verify_repository.py .
```

The downloader uses the pinned pre-release `v0.6.0-rc32`, expands the
compressed tables, sequence file and ontology snapshots, and verifies every
installed byte stream. It never accepts an existing file with the wrong size
or digest.

## 2. Recreate the software environment

The reviewed figures and complete workflow use an exact Linux/x86-64 Conda
environment. Its explicit lock names every package build and archive digest,
including Matplotlib and FreeType, whose font metrics affect PDF bytes:

```bash
make env-linux-exact
export PATH="$PWD/.conda-env/bin:$PATH"
```

This creates the compiled environment from
`environment/conda-linux-64.lock`, then installs the two pip-only packages
from `environment/pip-overlay.lock.txt` with hashes and `--no-deps`. The latter
guard prevents pip from replacing Conda's compiled numerical and graphics
libraries.

For the shorter Python-only regression path, the CPython 3.11 environment is
also hash-locked:

```bash
uv venv --python 3.11 .venv
uv pip sync --python .venv/bin/python environment/requirements.lock.txt
```

`environment/environment.yml` is the editable cross-platform recipe and pins
Java, Groovy, R, MAFFT, FastTree, Matplotlib, and FreeType. The explicit Linux
lock above is the authoritative byte-level runtime for the reviewed release.
Raptor
`rapper` `2.0.16` is built separately from its checksum-pinned upstream source:

```bash
bash workflow/bin/bootstrap_raptor.sh
export PATH="$PWD/workflow/.raptor-bin/bin:$PATH"
```

An executed workflow records the actual tool versions and container identity;
the environment files alone are not treated as proof of execution.

## 3. Run the regression tests, number checks and paper build

```bash
make env          # hash-locked Python environment in .venv (needs uv); first step
make test         # tests that need only files tracked in Git
make test-bulk    # tests that need the bulk downloads of step 1
make numbers      # numbers of the manuscript in paper/ against the package
make figures      # data figures of the descriptor from the released tables
make paper        # paper/sn-article.pdf and paper/sn-supplement.pdf
make all          # environment check, verify, test, numbers, figures, paper
```

Every target after `make env` stops with an instruction if `.venv` is missing
(another environment built from `environment/requirements.lock.txt` can be
given with `VENV=...`). `make test` runs the manuscript consistency checks and
the cohort/product manifest, metadata, package and workflow-wiring tests; it
also checks that `scripts/release/build_cohort_product_manifest.py` reproduces
the committed cohort tables and product manifest. A test that needs a bulk
input is marked as such, is left out of `make test`, and under `make test-bulk`
is reported as skipped, with the missing file named, when the input is not
installed. `make numbers` reruns the descriptor recounts
(`analysis/descriptor_checks/`), regenerates the assay tables and the pH
overlap counts, prints every number it locates in `paper/*.tex` next to the
package value with file and line, and exits non-zero on a mismatch.

`paper/` holds a copy of the authoritative manuscript sources;
`make sync-paper MANUSCRIPT_DIR=<manuscript checkout>` refreshes it
(`scripts/manuscript/sync_paper_sources.py`). The build fixes
`SOURCE_DATE_EPOCH` and `FORCE_SOURCE_DATE` so its PDF bytes repeat in the
pinned TeX environment. None of these targets generates a KG; the generator
and semantic-validation suite run in the next step.

## 4. Rebuild the broader scientific workflow

For the exact published v3.0.1 asserted union, use its release kit above.
The producer workflow below covers the broader scientific sources and retains
its own historical output manifests.

A knowledge-graph build needs a Linux/x86-64 host with the resources that
`workflow/nextflow.config` requests: up to 4 CPUs, 24 GB of memory and 6 hours
for the core-module task, and 16 GB and 4 hours for the XRF audit. Clone the
exact repository revision on that host, install the checksum-pinned bulk
inputs, recreate the environment, and run the workflow there. The evidence
stage regenerates the environmental table, figure, tractable RDF modules,
release ledger, XRF audit and archived competency query:

```bash
git clone https://github.com/bio-ontology-research-group/empty-quarter-data-paper.git
cd empty-quarter-data-paper
bash scripts/release/download_bulk_artifacts.sh
bash scripts/release/bootstrap_package_layout.sh .
bash workflow/bin/bootstrap_raptor.sh
export PATH="$PWD/workflow/.raptor-bin/bin:$PATH"
.venv/bin/python -m pytest -q tests workflow/tests
workflow/bin/bootstrap_nextflow.sh run workflow/main.nf \
  -profile bare \
  --project_root "$PWD" \
  --ecology_paper /absolute/path/to/empty-quarter-ecology-reproducibility/empty-quarter-amplicon \
  --stage evidence \
  --outdir "$PWD/results/data-evidence-$(date -u +%Y%m%dT%H%M%SZ)"
```

Add `--run_kg true` on the same host to rebuild the corrected taxonomy mapping and the full
taxonomy ABox and to run the non-live validation suite. That path requires the
bulk feature table and NCBI Taxonomy snapshot; the ABox step requests 48 GB of
memory with a 32-GB Java heap and needs scratch space for the 6.7-GB ABox:

```bash
workflow/bin/bootstrap_nextflow.sh run workflow/main.nf \
  -profile bare \
  --project_root "$PWD" \
  --ecology_paper /absolute/path/to/empty-quarter-ecology-reproducibility/empty-quarter-amplicon \
  --stage evidence \
  --run_kg true \
  --taxonomy_source_taxonomy "$PWD/metadata/taxonomy/taxonomy-trips1-5.tsv" \
  --taxonomy_feature_table "$PWD/metadata/taxonomy/feature-table-trips1-5.tsv" \
  --taxonomy_canonical_mapping "$PWD/ontology/mapped_taxonomy.tsv" \
  --taxonomy_ncbi_owl "$PWD/data/ontologies/ncbitaxon.owl" \
  --taxonomy_sra_sheet "$PWD/metadata/sra-submissions/submission-sheet.tsv" \
  --outdir "$PWD/results/full-kg-$(date -u +%Y%m%dT%H%M%SZ)"
```

The workflow writes isolated outputs, checksums, source snapshots, execution
records, Nextflow trace/report/timeline files and validation reports. Do not use
`-resume` after changing any source, input or manuscript byte stream.

Copy the completed report directory back without changing it, then
verify its manifest before archiving it as release evidence. A local
`-stub-run` is permitted only to check workflow wiring; it is not KG validation.

## 5. Scope of reproducibility

The package supports:

- deterministic regeneration and byte comparison of every tractable RDF module;
- fresh taxonomy mapping and taxonomy-ABox generation from the canonical table;
- ShEx/OWL/project-invariant checks, a streaming full-ABox audit and archived
  competency-query replay;
- recreation of the manuscript figure and tables; and
- clean builds of the data descriptor and supplement.

Public module and analytical release downloads are available. Reconstruction of
the canonical amplicon, shotgun and PMA inputs from raw reads remains incomplete. Those are release
and accession gates, not silently filled provenance steps.

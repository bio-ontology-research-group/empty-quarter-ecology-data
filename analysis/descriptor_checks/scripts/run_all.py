"""Run all descriptor checks and figures; merge results into results/descriptor_numbers.json.

Usage (from the repository root):
  python analysis/descriptor_checks/scripts/run_all.py [--rel-abund-matrix NPZ [--mag-index TSV]]
         [--lab-derived DIR] [--manuscript-dir DIR] [--skip-bulk]

Inputs outside the repository (all optional):
  --rel-abund-matrix  sample_by_mag_coverm_relative_abundance.npz of EQ-COVERM-REL-ABUND-v1.0.0 (sha256 checked
                      against metadata/cohorts/cohort_product_manifest.json); its column order is mag_index.tsv
                      next to it (or --mag-index). Needed for item 7 (accumulation, F4c) and the GUNC abundance shares.
  --lab-derived       folder with amplicon_fastq_headers.tsv and specimen_assay_outcomes.tsv (laboratory-record
                      derivatives): adds 16S flow cells from FASTQ headers (item 4) and laboratory-record extracts (item 6).
  --manuscript-dir    manuscript folder: marks the controls named in tab:control_outcomes (item 9).
  --skip-bulk         ignore the three options above and run on repository files only.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import PARTS, RESULTS, ROOT  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rel-abund-matrix", type=Path)
    ap.add_argument("--mag-index", type=Path)
    ap.add_argument("--lab-derived", type=Path)
    ap.add_argument("--manuscript-dir", type=Path)
    ap.add_argument("--skip-bulk", action="store_true")
    a = ap.parse_args()
    if a.skip_bulk:
        a.rel_abund_matrix = a.mag_index = a.lab_derived = a.manuscript_dir = None
    mat = (["--rel-abund-matrix", str(a.rel_abund_matrix.resolve())] if a.rel_abund_matrix else []) + \
          (["--mag-index", str(a.mag_index.resolve())] if a.mag_index else [])
    lab = ["--lab-derived", str(a.lab_derived.resolve())] if a.lab_derived else []
    man = ["--manuscript-dir", str(a.manuscript_dir.resolve())] if a.manuscript_dir else []
    if PARTS.exists():
        for p in PARTS.glob("*.json"):
            p.unlink()
    acc = RESULTS / "species_accumulation_core546.tsv"
    if not a.rel_abund_matrix and acc.exists():
        acc.unlink()
    steps = [("n01_genome_quality.py", []), ("n02_read_recruitment.py", mat), ("n03_xrf_agreement.py", []),
             ("n04_16s_runs.py", lab), ("n05_shotgun_runs.py", []), ("n06_assay_survival.py", lab),
             ("n07_accumulation.py", mat), ("n08_taxonomic_novelty.py", []), ("n09_controls.py", man),
             ("fig1_assay_completeness.py", []), ("fig2_genome_quality.py", []), ("fig3_read_recruitment.py", []),
             ("fig4_novelty_accumulation.py", []), ("make_captions.py", [])]
    for script, args in steps:
        print(f"== {script}", flush=True)
        subprocess.run([sys.executable, str(HERE / script), *args], check=True, cwd=HERE)
    merged = {"generated_by": "analysis/descriptor_checks/scripts/run_all.py",
              "options": {"rel_abund_matrix": bool(a.rel_abund_matrix), "lab_derived": bool(a.lab_derived),
                          "manuscript_dir": bool(a.manuscript_dir)},
              "items": {}}
    for p in sorted(PARTS.glob("*.json")):
        d = json.loads(p.read_text())
        merged["items"][d["item"]] = {"sources": d["sources"], "entries": d["entries"]}
    (RESULTS / "descriptor_numbers.json").write_text(json.dumps(merged, indent=1, ensure_ascii=False) + "\n")
    print("wrote", (RESULTS / "descriptor_numbers.json").relative_to(ROOT))


if __name__ == "__main__":
    main()

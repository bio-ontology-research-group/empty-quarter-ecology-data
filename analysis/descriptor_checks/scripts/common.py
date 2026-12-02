"""Shared helpers for the descriptor checks (paths relative to the repository root)."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BASE = HERE.parent  # analysis/descriptor_checks
ROOT = BASE.parent.parent  # repository root
RESULTS = BASE / "results"
PARTS = RESULTS / "parts"
FIGURES = BASE / "figures"

TRIP_PREFIX = {"": 1, "T": 2, "F": 3, "S": 4, "V": 5}
SPEC_RE = re.compile(r"^(T|F|S|V)?(\d+)(PR|S|D)r(\d)$")
COMP_CODE = {"PR": "Root-adjacent", "D": "Subsurface", "S": "Surface"}
COMP_FROM_SHEET = {"Rhizosphere": "Root-adjacent", "Deep": "Subsurface", "Surface": "Surface",
                   "RootAdjacent": "Root-adjacent", "root-adjacent": "Root-adjacent",
                   "shallow subsurface": "Subsurface", "surface": "Surface"}
COMP_ORDER = ["Surface", "Subsurface", "Root-adjacent"]


def rel(path: Path) -> str:
    """Repository-relative path for provenance fields."""
    try:
        return str(Path(path).resolve().relative_to(ROOT))
    except ValueError:
        return f"<external:{Path(path).name}>"


def read_tsv(relpath: str, **kw) -> pd.DataFrame:
    return pd.read_csv(ROOT / relpath, sep="\t", **kw)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def parse_specimen(sid: str):
    """Return (trip, site, compartment, replicate) for a soil specimen id, else None."""
    m = SPEC_RE.match(str(sid))
    if not m:
        return None
    return TRIP_PREFIX[m.group(1) or ""], int(m.group(2)), COMP_CODE[m.group(3)], int(m.group(4))


def profile_to_specimen(profile: str) -> str:
    """16S profile id -> specimen id (strip eNNNN_ prefix and re-run suffixes)."""
    s = re.sub(r"^e\d+_", "", str(profile))
    return re.sub(r"(O|T|R|RE)$", "", s)


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if np.isnan(o) else round(float(o), 6)
    if isinstance(o, float):
        return None if np.isnan(o) else round(o, 6)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def write_part(name: str, entries: dict, sources: list[str]):
    """Write one item's results: {entry_name: {value..., 'sources': [...]}}."""
    PARTS.mkdir(parents=True, exist_ok=True)
    out = {"item": name, "sources": sorted(set(sources)), "entries": _clean(entries)}
    (PARTS / f"{name}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    return out


def write_tsv(df: pd.DataFrame, name: str):
    RESULTS.mkdir(parents=True, exist_ok=True)
    df.to_csv(RESULTS / name, sep="\t", index=False)


def median_iqr(v) -> dict:
    v = np.asarray(pd.Series(v).dropna(), dtype=float)
    if len(v) == 0:
        return {"n": 0}
    q1, med, q3 = np.percentile(v, [25, 50, 75])
    return {"n": int(len(v)), "median": float(med), "q1": float(q1), "q3": float(q3),
            "min": float(v.min()), "max": float(v.max())}


def load_relabund(npz: Path | None, mag_index: Path | None, verify: bool = True):
    """Load the EQ-COVERM-REL-ABUND-v1.0.0 matrix (573 x 5438 CSR) with row and column labels.

    Rows follow metadata/cohorts/source/shotgun_mapping_qc_source.tsv (sample_index); columns
    follow the external mag_index.tsv that accompanies the matrix. Returns None if not given."""
    if npz is None or not Path(npz).exists():
        return None
    import scipy.sparse as sp
    manifest = json.loads((ROOT / "metadata/cohorts/cohort_product_manifest.json").read_text())
    prod = next(v for v in manifest.values() if isinstance(v, dict) and "EQ-COVERM-REL-ABUND-v1.0.0" in v)
    prod = prod["EQ-COVERM-REL-ABUND-v1.0.0"]
    digest = sha256(Path(npz))
    if verify and digest != prod["matrix_sha256"]:
        raise SystemExit(f"matrix sha256 {digest} does not match manifest {prod['matrix_sha256']}")
    z = np.load(npz)
    M = sp.csr_matrix((z["data"], z["indices"], z["indptr"]), shape=tuple(z["shape"]))
    q = read_tsv("metadata/cohorts/source/shotgun_mapping_qc_source.tsv")
    assert (q.sample_index.values == np.arange(len(q))).all() and len(q) == M.shape[0]
    assert (np.diff(M.indptr) == q.nonzero_representatives.values).all()
    if mag_index is None:
        mag_index = Path(npz).with_name("mag_index.tsv")
    mi = pd.read_csv(mag_index, sep="\t")
    mags = mi.sort_values("mag_index").mag_id.tolist()
    reps = set(read_tsv("metadata/metagenome/canonical/refined_representatives.tsv").mag)
    assert len(mags) == M.shape[1] and set(mags) == reps
    return {"M": M, "rows": q.sample_id.tolist(), "cols": mags, "qc": q,
            "matrix_sha256": digest, "mag_index_sha256": sha256(Path(mag_index)),
            "matrix_path": rel(Path(npz)), "mag_index_path": rel(Path(mag_index))}

"""Shared helpers for the amplicon technical-variation analyses.

Paths are always passed in by the caller; nothing here points at a machine.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp

CANONICAL_SHA256 = "129f47d8f0db8d9afd6f8c67b8d80b5bead90155d8c91d2f43ea6a4139b0cb12"
REPO = Path(__file__).resolve().parents[3]


def sha256_file(path: Path, chunk: int = 1 << 24) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def load_feature_table(table: Path, cache_dir: Path, verify: bool = True):
    """Return (counts CSC matrix features x profiles, feature ids, profile ids, sha256).

    The TSV is parsed once and cached as a sparse .npz next to the cache_dir.
    """
    table = Path(table)
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    stat = table.stat()
    key = f"{table.name}.{stat.st_size}.{int(stat.st_mtime)}"
    npz = cache_dir / f"{key}.npz"
    ids = cache_dir / f"{key}.ids.npz"
    shafile = cache_dir / f"{key}.sha256"
    if verify:
        if shafile.exists():
            digest = shafile.read_text().strip()
        else:
            digest = sha256_file(table)
            shafile.write_text(digest + "\n")
        if digest != CANONICAL_SHA256:
            raise SystemExit(f"checksum mismatch: {digest} != {CANONICAL_SHA256}")
    else:
        digest = "not-verified"
    if npz.exists() and ids.exists():
        m = sp.load_npz(npz).tocsc()
        d = np.load(ids, allow_pickle=True)
        return m, list(d["features"]), list(d["profiles"]), digest

    with open(table) as fh:
        first = fh.readline()
        header = fh.readline().rstrip("\n").split("\t")
    assert first.startswith("#"), "expected BIOM-derived TSV with a comment line"
    profiles = header[1:]
    blocks, features = [], []
    reader = pd.read_csv(table, sep="\t", skiprows=1, header=0, index_col=0,
                         chunksize=4000, dtype={c: np.float32 for c in profiles})
    for chunk in reader:
        vals = chunk.to_numpy()
        if not np.all(vals == np.round(vals)):
            raise SystemExit("non-integer counts in feature table")
        blocks.append(sp.csr_matrix(vals.astype(np.int32)))
        features.extend(chunk.index.astype(str))
    m = sp.vstack(blocks).tocsc()
    sp.save_npz(npz, m)
    np.savez(ids, features=np.array(features, dtype=object), profiles=np.array(profiles, dtype=object))
    return m, features, profiles, digest


def load_taxonomy_genus(taxonomy: Path, features: list[str]) -> np.ndarray:
    """Genus key for each feature.

    Key = the lineage domain..genus.  When the genus field is empty or 'NA', the
    key is the deepest named rank plus '|unassigned_genus', so unclassified
    variants are pooled per family/order rather than into one bin.
    """
    tax = pd.read_csv(taxonomy, sep="\t", dtype=str, usecols=[0, 1]).fillna("")
    tax.columns = ["feature", "taxon"]
    tax = tax.drop_duplicates("feature").set_index("feature")["taxon"]

    def key(t: str) -> str:
        parts = [p.strip() for p in t.split(";")][:6]
        parts += [""] * (6 - len(parts))
        named = [p if p not in ("", "NA") else "" for p in parts]
        if named[5]:
            return ";".join(named[:6])
        depth = max([i for i, p in enumerate(named) if p] or [-1])
        if depth < 0:
            return "unassigned"
        return ";".join(named[: depth + 1]) + "|unassigned_genus"

    keys = tax.reindex(features).fillna("").map(key).to_numpy()
    return keys


COMPARTMENT = {"D": "Deep", "PR": "Rhizosphere", "S": "Surface"}
TRIP_PREFIX = {"": 1, "T": 2, "F": 3, "S": 4, "V": 5}
NAME_RE = re.compile(r"^(?P<prefix>[A-Z]?)(?P<site>\d+)(?P<comp>D|PR|S)r(?P<tube>\d+)(?P<suffix>O|T|RE|R)?$")


def parse_specimen(profile: str) -> dict:
    """Parse a profile column name into specimen fields (None if not a field profile)."""
    name = re.sub(r"^e\d+_", "", profile)
    m = NAME_RE.match(name)
    if not m:
        return {}
    d = m.groupdict()
    suffix = d["suffix"] or ""
    specimen = name[: len(name) - len(suffix)] if suffix else name
    return {
        "specimen": specimen,
        "campaign": TRIP_PREFIX[d["prefix"]],
        "site": int(d["site"]),
        "compartment": COMPARTMENT[d["comp"]],
        "tube": int(d["tube"]),
        "aliquot_suffix": suffix,
    }


def control_roles_from_registry(repo: Path = REPO) -> dict:
    """Map Trip 5 16S control names (EB*, Negative*) to their registered role."""
    reg = pd.read_csv(repo / "metadata/controls/control_entity_registry.tsv", sep="\t", dtype=str, header=None)
    material = {}
    for _, r in reg.iterrows():
        if r[1] == "control_material" and str(r[3]).startswith("trip5_16S|"):
            material[r[0]] = str(r[3]).split("|")[1]
    out = {}
    for _, r in reg.iterrows():
        if r[1] == "control_role":
            iri, _, role = str(r[3]).partition("|")
            if iri in material:
                out[material[iri]] = role
    return out


def build_profile_metadata(profiles: list[str], depths: np.ndarray, repo: Path = REPO) -> pd.DataFrame:
    """One row per profile: role, specimen, campaign, site, compartment, preparation, batch."""
    bm = pd.read_csv(repo / "evidence/batch-adjacency-20261004/batch_meta.tsv", sep="\t", dtype=str)
    bm = bm.set_index("profile")
    t5 = pd.read_csv(repo / "evidence/control-audit/trip5_removal_fraction_by_profile.tsv", sep="\t", dtype=str)
    eb_link = t5.set_index("profile_id")["extraction_blank"].fillna("")
    roles = control_roles_from_registry(repo)
    rows = []
    for p, dep in zip(profiles, depths):
        r = {"profile_id": p, "reads": int(dep)}
        if re.match(r"^EB\d+$", p) or p.startswith("Negative"):
            # role as registered for the Trip 5 16S control material in control_entity_registry.tsv
            reg_role = roles.get(p, "")
            role = {"extraction_blank": "extraction_blank", "pcr_blank": "no_template_control"}.get(reg_role, "unregistered_control")
            r.update(role=role, registry_role=reg_role, campaign=5)
        else:
            d = parse_specimen(p)
            if not d:
                r.update(role="unparsed")
            else:
                r.update(role="biological", **d)
        lib = bm["lib_series"].get(p, "") if p in bm.index else ""
        lib = "" if pd.isna(lib) else lib
        r["lib_series"] = lib
        r["extraction_blank"] = eb_link.get(p, "") if r.get("role") == "biological" else ""
        rows.append(r)
    md = pd.DataFrame(rows)
    # preparation: 2023-2024 preparation (HVJY5DRX3 run, library series M-23 / pre-2025 e6xx-e7xx Trip 2
    # libraries) versus the 2025 preparations (July 2025 run M-25, Trip 5 run).
    def prep(r):
        if r["role"] != "biological":
            return "trip5_run" if r.get("campaign") == 5 else ""
        if r["campaign"] == 5:
            return "trip5_run"
        if r["lib_series"] == "JUL_M23":
            return "prep_2023_2024"
        if r["lib_series"] == "JUL_M25":
            return "prep_2025_july"
        # Not in batch_meta.tsv (the 10 profiles under 1,000 reads and 15 Trip 2 profiles).
        # Trips 1 and 4 are entirely JUL_M25 in batch_meta.tsv; Trip 2 profiles with a three-digit
        # e-number without leading zero (e6xx/e7xx) carry no M-25 library number and belong to the
        # 2023-2024 preparation; Trip 3 e8xxx numbers are the M-23 series.
        m = re.match(r"^e(\d+)_", r["profile_id"])
        if r["campaign"] in (1, 4):
            return "prep_2025_july"
        if m and r["campaign"] == 2 and len(m.group(1)) == 3:
            return "prep_2023_2024"
        if m and r["campaign"] == 3 and int(m.group(1)) >= 8000:
            return "prep_2023_2024"
        return "unknown"
    md["preparation"] = md.apply(prep, axis=1)
    md["preparation_source"] = np.where(md["lib_series"] != "", "batch_meta.lib_series", "inferred_from_library_number")
    return md

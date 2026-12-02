#!/usr/bin/env python3
"""Download external genome collections for the catalogue-novelty comparison.

Runs on a machine with internet access (on Shaheen: a login node, not a compute node).
Restartable: finished files are skipped after their MD5 (Zenodo) or zip check (NCBI).
Keeps archives packed; unpacking happens in prepare_genomes.sbatch.

Usage: download_external.py OUTDIR [collection ...]
  collections: qaidam smag mfd li2026   (default: all)
Writes OUTDIR/<collection>/... and appends one line per file to OUTDIR/download_log.tsv
(collection, file, url, bytes, md5, date).
Set SHARD=k/n to run n parallel workers on one Zenodo collection (worker k takes every n-th file).
Standard library only (Python >= 3.6).
"""
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import zipfile

ZENODO = {
    # collection: (record id, regex of file names to fetch)
    "qaidam": ("15743210", r"^1773mMAGs\.zip$"),           # Liu et al. 2025 Sci Data
    "smag": ("8223844", r"^mag\.tar\.gz\.[a-z]{2}$"),        # Ma et al. 2023 Nat Commun (all 40,039 MAGs, split archive)
    "mfd": ("15524854", r"^MFD\.ilm_mag\.tar\.gz$"),         # Microflora Danica MQ MAGs
}
NCBI_BIOPROJECT = {"li2026": "PRJNA1532915"}                  # Li et al. 2026 Sci Data (NW China deserts)


def md5sum(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def log(outdir, *fields):
    with open(os.path.join(outdir, "download_log.tsv"), "a") as f:
        f.write("\t".join(str(x) for x in fields + (datetime.date.today().isoformat(),)) + "\n")


def get_json(url):
    for k in range(5):
        try:
            return json.load(urllib.request.urlopen(url, timeout=120))
        except Exception as e:  # noqa: BLE001 - retry any network error
            print("retry", url, e, flush=True)
            time.sleep(10 * (k + 1))
    raise RuntimeError("failed " + url)


def curl(url, dest, extra=()):
    cmd = ["curl", "-sS", "-L", "--retry", "8", "--retry-delay", "20", "-C", "-", "-o", dest] + list(extra) + [url]
    return subprocess.call(cmd)


def zenodo(outdir, coll):
    rec, pat = ZENODO[coll]
    d = get_json("https://zenodo.org/api/records/%s" % rec)
    od = os.path.join(outdir, coll)
    os.makedirs(od, exist_ok=True)
    files = sorted((f for f in d["files"] if re.match(pat, f["key"])), key=lambda f: f["key"])
    print(coll, len(files), "files", sum(f["size"] for f in files), "bytes", flush=True)
    k, n = (int(x) for x in os.environ.get("SHARD", "0/1").split("/"))  # SHARD=k/n: this worker takes every n-th file
    for i, f in enumerate(files):
        if i % n != k:
            continue
        dest = os.path.join(od, f["key"])
        want = f["checksum"].split(":", 1)[1]
        if os.path.exists(dest + ".ok"):
            continue
        for attempt in range(4):
            if os.path.exists(dest) and os.path.getsize(dest) > f["size"]:
                os.remove(dest)
            curl(f["links"]["self"], dest)
            if os.path.exists(dest) and os.path.getsize(dest) == f["size"] and md5sum(dest) == want:
                open(dest + ".ok", "w").write(want + "\n")
                log(outdir, coll, f["key"], f["links"]["self"], f["size"], want)
                print("ok", f["key"], flush=True)
                break
            print("bad, retry", f["key"], flush=True)
            if os.path.exists(dest):
                os.remove(dest)
        else:
            print("FAILED", f["key"], flush=True)


def ncbi(outdir, coll):
    bp = NCBI_BIOPROJECT[coll]
    od = os.path.join(outdir, coll)
    os.makedirs(od, exist_ok=True)
    acc_file = os.path.join(od, "assemblies.tsv")
    if not os.path.exists(acc_file):
        rows, tok = [], None
        while True:
            u = "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/bioproject/%s/dataset_report?page_size=1000" % bp
            if tok:
                u += "&page_token=" + tok
            d = get_json(u)
            for r in d.get("reports", []):
                rows.append((r["accession"], r["organism"].get("infraspecific_names", {}).get("isolate", ""),
                             r["organism"].get("organism_name", ""), r["assembly_info"].get("release_date", "")))
            tok = d.get("next_page_token")
            if not tok:
                break
        with open(acc_file + ".part", "w") as f:
            f.write("accession\tisolate\torganism\trelease_date\n")
            for r in rows:
                f.write("\t".join(r) + "\n")
        os.rename(acc_file + ".part", acc_file)
    accs = [l.split("\t")[0] for l in open(acc_file).read().splitlines()[1:]]
    B = 200
    for i in range(0, len(accs), B):
        z = os.path.join(od, "batch_%04d.zip" % (i // B))
        if os.path.exists(z) and zipfile.is_zipfile(z):
            continue
        body = json.dumps({"accessions": accs[i:i + B], "include_annotation_type": ["GENOME_FASTA"]})
        for k in range(4):
            subprocess.call(["curl", "-sS", "-m", "3600", "-X", "POST", "-H", "Content-Type: application/json",
                             "-d", body, "-o", z, "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/download"])
            if zipfile.is_zipfile(z):
                break
            time.sleep(30)
        if zipfile.is_zipfile(z):
            log(outdir, coll, os.path.basename(z), "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/download",
                os.path.getsize(z), md5sum(z))
            print("ok", z, flush=True)
        else:
            print("FAILED", z, flush=True)


def main():
    outdir = os.path.abspath(sys.argv[1])
    colls = sys.argv[2:] or ["qaidam", "li2026", "mfd", "smag"]
    os.makedirs(outdir, exist_ok=True)
    for c in colls:
        (zenodo if c in ZENODO else ncbi)(outdir, c)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()

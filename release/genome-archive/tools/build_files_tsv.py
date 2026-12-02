#!/usr/bin/env python3
"""FILES.tsv of the genome-archive deposit from the Shaheen checksum listing and the description table.

Usage: build_files_tsv.py FILE_DESCRIPTIONS.tsv CHECKSUMS.tsv OUT_FILES.tsv
  CHECKSUMS.tsv  name, bytes, sha256, folder (base = v1.0.0 staging set on /project, extra = v1.1.0 additions);
                 written by stage_deposit.sbatch. A name present in both folders is taken from 'extra'.
Every described file must have a checksum and every checksummed file a description.
"""
import csv, sys

desc, sums, out = sys.argv[1:4]
D = {r["path"]: r for r in csv.DictReader(open(desc), delimiter="\t")}
S = {}
for name, size, sha, folder in csv.reader(open(sums), delimiter="\t"):
    if name in S and S[name][2] == "extra" and folder == "base":
        continue
    S[name] = (size, sha, folder, S.get(name))
missing_sum = sorted(set(D) - set(S)); missing_desc = sorted(set(S) - set(D))
assert not missing_sum and not missing_desc, (missing_sum, missing_desc)
cols = ["path", "bytes", "sha256", "description", "licence", "product", "companion_papers", "status", "source"]
with open(out, "w") as fo:
    fo.write("\t".join(cols) + "\n")
    for p in sorted(D, key=lambda p: (D[p]["source"] == "extra", p)):
        size, sha, folder, prev = S[p]
        assert folder == D[p]["source"], (p, folder)
        status = "unchanged from v1.0.0" if folder == "base" else ("replaced in v1.1.0" if prev else "added in v1.1.0")
        fo.write("\t".join([p, size, sha, D[p]["description"], D[p]["licence"], D[p]["product"],
                            D[p]["companions"], status, folder]) + "\n")
print(len(D), "files;", sum(int(S[p][0]) for p in D), "bytes")

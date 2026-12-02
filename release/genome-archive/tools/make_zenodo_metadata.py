#!/usr/bin/env python3
"""Zenodo metadata draft for the genome archive, creators taken from the manuscript.

Usage: make_zenodo_metadata.py SN_ARTICLE.tex BASE_METADATA.json OUT.json
  SN_ARTICLE.tex      manuscript main file: \\author[aff]{\\fnm{..} \\sur{..}} lines, \\affil[n]{...} lines and
                      the ORCID comment block ("%%   Name   0000-....")
  BASE_METADATA.json  release/zenodo-mag-v1.0.0/zenodo_metadata.json (title, description, keywords reused)
Only ORCIDs written in the manuscript comments are used; creators without one get none.
"""
import json, re, sys

tex, base, out = sys.argv[1:4]
src = open(tex, encoding="utf-8").read()


def detex(s):
    s = s.replace('\\"u', "ü").replace('\\"o', "ö").replace('\\"a', "ä").replace("\\&", "&")
    s = re.sub(r"\\[a-zA-Z]+\{([^{}]*)\}", r"\1", s)
    return re.sub(r"\s+", " ", s.replace("{", "").replace("}", "")).strip()


affil = {}
for m in re.finditer(r"^\\affil\[(\d+)\]\{(.*)\}\s*$", src, re.M):
    parts = re.findall(r"\\(orgdiv|orgname|city|postcode|country)\{([^{}]*)\}", m.group(2))
    vals = [detex(v) for k, v in parts if k != "postcode"]
    affil[m.group(1)] = ", ".join(vals)
orcid = {}
for m in re.finditer(r"^%%\s+(\S.*?\S)\s{2,}(\d{4}-\d{4}-\d{4}-\d{3}[\dX])", src, re.M):
    orcid[detex(m.group(1))] = m.group(2)
creators = []
for m in re.finditer(r"^\\author\*?\[([\d,]+)\]\{\\fnm\{([^}]*)\}\s*\\sur\{([^}]*)\}\}", src, re.M):
    fnm, sur = detex(m.group(2)), detex(m.group(3))
    c = {"name": f"{sur}, {fnm}", "affiliation": "; ".join(affil[a] for a in m.group(1).split(","))}
    if f"{fnm} {sur}" in orcid:
        c["orcid"] = orcid[f"{fnm} {sur}"]
    creators.append(c)
assert len(creators) == 19, len(creators)
md = json.load(open(base))["metadata"]
md["creators"] = creators
md["version"] = "1.1.0"
md["description"] = md["description"].replace(
    "and CoverM coverage profiles of all 551 libraries.",
    "CoverM coverage profiles of all 551 libraries, the genome relative-abundance matrix of the companion "
    "analyses as a plain table, the Pyrodigal protein set and the earlier genome-by-KO matrix used by the "
    "companion studies.")
md["related_identifiers"] = [
    {"identifier": "10.5281/zenodo.23134168", "relation": "isSupplementTo", "scheme": "doi"},
    {"identifier": "https://www.ebi.ac.uk/ena/browser/view/PRJEB125153", "relation": "isDerivedFrom", "scheme": "url"},
    {"identifier": "https://www.ebi.ac.uk/ena/browser/view/PRJEB106069", "relation": "isDerivedFrom", "scheme": "url"},
    {"identifier": "https://github.com/bio-ontology-research-group/empty-quarter-ecology-data",
     "relation": "isSupplementedBy", "scheme": "url"},
]
md["license"] = "cc-by-4.0"
md["access_right"] = "open"
md["upload_type"] = "dataset"
md["prereserve_doi"] = True
json.dump({"metadata": md}, open(out, "w"), indent=1, ensure_ascii=False)
open(out, "a").write("\n")
missing = [c["name"] for c in creators if "orcid" not in c]
print(len(creators), "creators;", len(creators) - len(missing), "with ORCID; without:", "; ".join(missing))

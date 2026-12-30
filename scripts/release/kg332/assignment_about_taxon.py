#!/usr/bin/env python3
"""Module correction of KG 3.3.2, applied to the frozen amplicon module of KG 3.3.1.

  python assignment_about_taxon.py --source <scientific of 3.3.1> --out <dir>

The read count and the relative abundance are attributes of the taxonomic assignment alone. The assignment is about
the sequence dataset and the taxon. Streaming edit of the N-Triples-style file; for every assignment the taxon and the
dataset come from its own two qualities, which must agree with each other and with the dataset it is already about.
"""
import argparse, hashlib, json
from pathlib import Path

KB, SIO, OBO = "https://rubalkhali.science/kb/RAK_", "http://semanticscience.org/resource/SIO_", "http://purl.obolibrary.org/obo/"
MODULE, ASSIGNMENTS = "rubalkhali_taxonomy_abox.ttl", 1488723
# id -> new definition
DEFINITIONS = {
    "RAK_0000081": "An information content entity stating that sequence reads of a FASTQ dataset were assigned to a taxon at "
                   "a given rank. It is about the dataset and the taxon, carries the taxonomic lineage, and has the read "
                   "count and the relative abundance as attributes.",
}


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest()


def correct_ontology(g):
    """New wording of the definition of a taxonomic assignment; returns the changed term ids."""
    from rdflib import Literal, URIRef
    from rdflib.namespace import SKOS
    for i, text in DEFINITIONS.items():
        t = URIRef(KB + i[4:])
        for p in (URIRef(OBO + "IAO_0000115"), SKOS.definition):
            old = list(g.objects(t, p))
            if len(old) != 1:
                raise SystemExit(f"{i}: {len(old)} definitions")
            g.remove((t, p, None))
            g.add((t, p, Literal(text, lang=old[0].language)))
    return sorted(DEFINITIONS)


def edit(src, out):
    """Write the corrected module; returns the counts of the edit."""
    q_, ta_ = f"<{KB}Q", f"<{KB}TA"
    about, attr, attr_of = (f"<{SIO}{n}>" for n in ("000332", "000008", "000011"))
    fastq_ = f"<{KB}779"
    taxon, fastq = {}, {}
    c = dict(assignments=0, links_of_qualities_to_taxa_and_datasets_removed=0,
             links_of_taxa_and_datasets_to_qualities_removed=0, links_of_qualities_to_assignments=0)
    with src.open(encoding="utf-8") as f, out.open("x", encoding="utf-8", buffering=1 << 22) as w:
        for line in f:
            if attr_of in line and line.startswith(q_):
                s, p, o = line[:-3].split(" ", 2)
                if p == attr_of:
                    q = int(s[len(q_):-1])
                    if o == f"{ta_}{(q + 1) // 2:08d}>":
                        c["links_of_qualities_to_assignments"] += 1
                        w.write(line)
                        continue
                    seen = fastq if o.startswith(fastq_) else taxon
                    if q in seen:
                        raise SystemExit("quality with two taxa or two datasets: " + line)
                    seen[q] = o
                    c["links_of_qualities_to_taxa_and_datasets_removed"] += 1
                    continue
            elif about in line and line.startswith(ta_):
                s, p, o = line[:-3].split(" ", 2)
                if p == about:
                    n = 2 * int(s[len(ta_):-1])
                    if not taxon[n] == taxon[n - 1] or not fastq[n] == fastq[n - 1] == o:
                        raise SystemExit("the two qualities disagree with each other or the assignment: " + line)
                    w.write(line)
                    w.write(f"{s} {about} {taxon[n]} .\n")
                    c["assignments"] += 1
                    continue
            elif attr in line and not line.startswith(ta_):
                s, p, o = line[:-3].split(" ", 2)
                if p == attr:
                    q = int(o[len(q_):-1])
                    if s != taxon.get(q) and s != fastq.get(q):
                        raise SystemExit("attribute of an unexpected bearer: " + line)
                    c["links_of_taxa_and_datasets_to_qualities_removed"] += 1
                    continue
            w.write(line)
    c["taxa"], c["datasets"] = len(set(taxon.values())), len(set(fastq.values()))
    return c


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--source", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args()
    record = next(r for r in json.loads((a.source / "manifest.json").read_text())["records"] if r["file"] == MODULE)
    if sha(a.source / MODULE) != record["sha256"]:
        raise SystemExit("not the amplicon module of release 3.3.1")
    a.out.mkdir(parents=True, exist_ok=True)
    c = edit(a.source / MODULE, a.out / MODULE)
    n = c["assignments"]
    if not (n == ASSIGNMENTS and c["links_of_qualities_to_assignments"] == 2 * n and c["datasets"] == 1246
            and c["links_of_qualities_to_taxa_and_datasets_removed"] == 4 * n
            and c["links_of_taxa_and_datasets_to_qualities_removed"] == 4 * n):
        raise SystemExit(f"unexpected number of edits: {c}")
    c.update(sha256=sha(a.out / MODULE), bytes=(a.out / MODULE).stat().st_size)
    (a.out / "correction-332.json").write_text(json.dumps({MODULE: c}, indent=2) + "\n")
    print(json.dumps(c, indent=2))


if __name__ == "__main__":
    main()

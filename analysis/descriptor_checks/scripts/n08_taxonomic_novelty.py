"""Item 8: representatives without a GTDB R232 name at each rank, bacteria and archaea separately."""
import re

import pandas as pd

from common import read_tsv, write_part, write_tsv

SRC = ["metadata/metagenome/canonical/refined_representatives.tsv"]
PLACEHOLDER = re.compile(r"\d|^[A-Z][A-Z0-9-]+(_[A-Z])?$|^[A-Z][A-Z0-9-]+(_[A-Z])? ")


def is_placeholder(name: str) -> bool:
    """GTDB placeholder (alphanumeric, e.g. UBA1234, JAAXYZ01, CSP1-1; species 'X sp012345') vs Latin name."""
    return bool(PLACEHOLDER.search(name))


RANKS = ["domain", "phylum", "class", "order", "family", "genus", "species"]


def main():
    r = read_tsv(SRC[0])
    t = r.gtdb_r232_classification.str.split(";", expand=True)
    t.columns = RANKS
    for k in RANKS:
        assert t[k].str.match(rf"^{k[0]}__").all(), k
    t["dom"] = t.domain.str.replace("d__", "")
    rows = []
    for dom, sub in [("All", t)] + list(t.groupby("dom")):
        for k in RANKS[1:]:
            unnamed = int((sub[k].str.len() == 3).sum())
            named = sub.loc[sub[k].str.len() > 3, k].str[3:]
            placeholder = int(named.map(is_placeholder).sum())
            rows.append({"domain": dom, "rank": k, "representatives": len(sub), "unnamed": unnamed,
                         "named": len(sub) - unnamed, "unnamed_pct": round(100 * unnamed / len(sub), 1),
                         "distinct_named_taxa": int(sub.loc[sub[k].str.len() > 3, k].nunique()),
                         "named_with_placeholder": placeholder,
                         "without_latin_name": unnamed + placeholder,
                         "without_latin_name_pct": round(100 * (unnamed + placeholder) / len(sub), 1)})
    out = pd.DataFrame(rows)
    write_tsv(out, "taxonomic_novelty_by_rank.tsv")
    E = {"taxonomic_novelty": {f"{r.domain}::{r.rank}": {"unnamed": r.unnamed, "of": r.representatives,
                                                         "pct": r.unnamed_pct, "distinct_named": r.distinct_named_taxa,
                                                         "named_with_placeholder": r.named_with_placeholder,
                                                         "without_latin_name": r.without_latin_name}
                               for r in out.itertuples()},
         "domains": t.dom.value_counts().to_dict(),
         "phyla": {"all": int(t.phylum.nunique()), **t.groupby("dom").phylum.nunique().to_dict()}}
    write_part("n08_taxonomic_novelty", E, SRC)


if __name__ == "__main__":
    main()

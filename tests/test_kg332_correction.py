"""The streaming edit of KG 3.3.2 on one assignment: the abundances keep the assignment as their only bearer."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/release/kg332"))
from assignment_about_taxon import KB, SIO, edit  # noqa: E402

T, NI = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>", "<http://www.w3.org/2002/07/owl#NamedIndividual>"
TAXON, FASTQ, TA = "<http://purl.obolibrary.org/obo/NCBITaxon_2>", f"<{KB}7791009>", f"<{KB}TA00000001>"
Q = [f"<{KB}Q0000000{i}>" for i in (1, 2)]
ATTR, ATTR_OF, ABOUT = (f"<{SIO}{n}>" for n in ("000008", "000011", "000332"))


def source(second_taxon=TAXON):
    lines = [f"{q} {ATTR_OF} {b} ." for q, t in zip(Q, (TAXON, second_taxon)) for b in (t, FASTQ, TA)]
    lines += [f"{TA} {ABOUT} {FASTQ} ."] + [f"{TA} {ATTR} {q} ." for q in Q]
    lines += [x for b, t in ((TAXON, second_taxon), (FASTQ, FASTQ))
              for x in (f"{b} {T} {NI} .", f"{b} {ATTR} {Q[0]} .", f"{t} {ATTR} {Q[1]} .")]
    return "\n".join(lines) + "\n"


def test_edit(tmp_path):
    (tmp_path / "in").write_text(source())
    counts = edit(tmp_path / "in", tmp_path / "out")
    assert set((tmp_path / "out").read_text().splitlines()) == {
        *(f"{q} {ATTR_OF} {TA} ." for q in Q), *(f"{TA} {ATTR} {q} ." for q in Q),
        f"{TA} {ABOUT} {FASTQ} .", f"{TA} {ABOUT} {TAXON} .", f"{TAXON} {T} {NI} .", f"{FASTQ} {T} {NI} ."}
    assert counts["assignments"] == 1
    assert counts["links_of_qualities_to_taxa_and_datasets_removed"] == 4
    assert counts["links_of_taxa_and_datasets_to_qualities_removed"] == 4


def test_edit_stops_when_count_and_fraction_name_different_taxa(tmp_path):
    (tmp_path / "in").write_text(source("<http://purl.obolibrary.org/obo/NCBITaxon_2157>"))
    with pytest.raises(SystemExit):
        edit(tmp_path / "in", tmp_path / "out")

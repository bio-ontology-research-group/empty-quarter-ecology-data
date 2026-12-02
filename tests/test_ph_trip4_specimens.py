"""The released pH tables link every Trip 4 value to the confirmed physical specimen.

Source of truth: metadata/samples/ph/versions/EQ-PH-SHARED-v1.0.1/
trip4_specimen_reconciliation.tsv (laboratory confirmation of 10 Sep 2026:
field replicate 2 was used for every Trip 4 assay). Stdlib only.
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECON = ROOT / "metadata/samples/ph/versions/EQ-PH-SHARED-v1.0.1/trip4_specimen_reconciliation.tsv"


def rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def reconciliation():
    return {(r["source_sheet"], r["source_row"]): r for r in rows(RECON)}


def test_all_156_accepted_trip4_rows_point_at_confirmed_specimen():
    recon = reconciliation()
    accepted = rows(ROOT / "metadata/ph/ph_accepted_measurements.tsv")
    assert len(accepted) == 712
    trip4 = [r for r in accepted if r["trip"] == "4"]
    assert len(trip4) == 156
    for row in trip4:
        item = recon[(row["source_sheet"], row["source_row"])]
        assert item["application_status"] == "assay_specimen_confirmed"
        assert row["sample_id"] == item["confirmed_sample_id"]
        assert row["specimen_iri"] == item["confirmed_specimen_iri"]
        assert row["replicate"] == item["confirmed_replicate"] == "2"
        assert row["workbook_sample_id"] == item["sample_id"]
        assert row["workbook_specimen_iri"] == item["recorded_specimen_iri"]
        assert row["workbook_replicate"] == item["recorded_replicate"]
    changed = sum(r["specimen_iri"] != r["workbook_specimen_iri"] for r in trip4)
    assert changed == 155
    assert len({r["specimen_iri"] for r in accepted}) == len(accepted)  # one value per tube


def test_audit_table_trip4_links_follow_reconciliation():
    recon = reconciliation()
    audit = [r for r in rows(ROOT / "metadata/ph/ph_observation_audit.tsv") if r["trip"] == "4"]
    assert len(audit) == 177
    for row in audit:
        item = recon[(row["source_sheet"], row["source_row"])]
        if item["application_status"] == "assay_specimen_confirmed":
            assert row["specimen_iri"] == item["confirmed_specimen_iri"]
            assert row["sample_id"] == item["confirmed_sample_id"]
        else:  # two unassayed rows keep the workbook link
            assert row["specimen_iri"] == item["recorded_specimen_iri"]
            assert row["sample_id"] == item["sample_id"]


def test_other_campaigns_keep_workbook_identity():
    for row in rows(ROOT / "metadata/ph/ph_accepted_measurements.tsv"):
        if row["trip"] != "4":
            assert row["sample_id"] == row["workbook_sample_id"]
            assert row["specimen_iri"] == row["workbook_specimen_iri"]
            assert row["specimen_link_status"] == "as_recorded_in_workbook"

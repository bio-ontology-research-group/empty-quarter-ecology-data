"""Item 9: control ledger per assay and campaign: positive standards and negative controls, from the
sample-sheet control rows to the canonical table and the manuscript outcomes table.

One row per sequenced control library (16S: metadata/controls/control_sequence_occurrences.tsv with roles
from control_roles.tsv; shotgun: control rows of shotgun_mapping_qc_source.tsv and the round-5 control
mapping), plus the control rows of the sample sheets (sample_ledger.tsv) counted per campaign and type.
Optional --manuscript-dir: the folder with 05_validation.tex, to mark which controls the outcomes table
(tab:control_outcomes) names."""
import argparse
import re
from pathlib import Path

import pandas as pd

from common import ROOT, read_tsv, write_part, write_tsv

SRC = ["metadata/controls/control_sequence_occurrences.tsv", "metadata/controls/control_aliases.tsv",
       "metadata/controls/control_roles.tsv",
       "evidence/controls/source_snapshots/ibex_20250714_qiime2/controls-metadata.tsv",
       "evidence/controls/control_inventory.tsv", "evidence/control-audit/positive_control_profiles.tsv",
       "evidence/contaminant-screen/removal_fraction_by_sample.tsv",
       "metadata/amplicon/combined_samplesheet_accessions.tsv",
       "metadata/cohorts/source/shotgun_mapping_qc_source.tsv",
       "evidence/round5-20261124/shotgun_control_mapping.txt",
       "evidence/mag-catalogue-20261024/source/ena_deposit/wgs_runs.tsv",
       "evidence/controls/control_ground_truth.tsv"]

ROLE_LABEL = {"positive_microbiome_control": "positive standard",
              "negative_microbiome_control": "negative (UV-treated soil or unresolved)",
              "extraction_blank": "extraction blank", "pcr_blank": "PCR blank / no-template control"}


def label_of(row) -> str:
    if isinstance(row.facility_run_id, str) and row.facility_run_id.startswith("IBEX:"):
        return row.facility_run_id[5:]
    m = re.search(r"M-\d\d-\d+_([^_]+)_", str(row.read_1_file).rsplit("/", 1)[-1])
    return m.group(1) if m else ""


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--manuscript-dir", type=Path, default=None)
    a = ap.parse_args(argv)
    occ = read_tsv(SRC[0], dtype=str)
    ali = read_tsv(SRC[1], dtype=str)
    rol = read_tsv(SRC[2], dtype=str)
    cm = read_tsv(SRC[3], dtype=str).set_index("sampleID")
    inv = read_tsv(SRC[4], dtype=str).fillna("")
    pos = read_tsv(SRC[5], dtype=str).set_index("profile_id")
    canon = set(read_tsv(SRC[6]).profile)
    ena16 = read_tsv(SRC[7], dtype=str).fillna("")
    ena16_ids = set(ena16["sampleID"])

    occ["label"] = [label_of(r) for r in occ.itertuples()]
    occ["sheet"] = occ.source_snapshot_id.str.rsplit("/", n=1).str[-1]
    ali["sheet"] = ali.source_snapshot_id.str.rsplit("/", n=1).str[-1]
    ar = ali.merge(rol, left_on="entity_id", right_on="bearer_material_id", how="left")
    role = {}
    for r in ar.itertuples():
        role[(r.alias, "trip5" if "trip5" in str(r.sheet) else ("trip4" if "FourthTrip" in str(r.sheet) else "ibex"))] = r.role_type
    rows = []
    for r in occ.itertuples():
        lab = r.label
        if lab.startswith("Trip4_"):
            camp, key = 4, (lab.replace("Trip4_", ""), "trip4")
        elif lab in cm.index:
            camp, key = int(cm.loc[lab, "trip"]), (lab, "ibex")
        elif str(r.facility_run_id).startswith("IBEX:") and re.match(r"^e8\d{3}_F", lab):
            # not in the archived controls-metadata.tsv; M-23 submission, F (Trip 3) label
            camp, key = 3, (lab, "ibex")
        else:
            camp, key = 5, (lab, "trip5")
        rt = role.get(key, "")
        deposited = bool(isinstance(r.run_accession, str) and r.run_accession) or lab in ena16_ids
        rows.append({"assay": "16S", "campaign": camp, "control": lab, "role": ROLE_LABEL.get(rt, rt or "unknown"),
                     "sequenced": True, "deposited_ENA": deposited, "in_canonical_table": lab in canon,
                     "reads": int(pos.loc[lab, "reads"]) if lab in pos.index else None,
                     "expected_genera_recovered": (f"{pos.loc[lab, 'expected_bacterial_genera_recovered']} of "
                                                   f"{pos.loc[lab, 'expected_bacterial_genera']}") if lab in pos.index else ""})
    # deposited Trip 2 negatives under other names (T_Neg_Ctrl1/2) - not linked by identifier in the package
    for r in ena16[ena16.sampleID.str.startswith("T_Neg_Ctrl")].itertuples():
        rows.append({"assay": "16S", "campaign": 2, "control": r.sampleID, "role": "negative (deposited label)",
                     "sequenced": True, "deposited_ENA": True, "in_canonical_table": r.sampleID in canon,
                     "reads": None, "expected_genera_recovered": "",
                     "note": "ENA run " + r.run + "; no identifier link to e0870/e0871 Neg_Ctrl_1/2_Trip2 in the package"})
    # shotgun controls
    q = read_tsv(SRC[8], dtype=str)
    wgs = set(read_tsv(SRC[10]).sample_id)
    txt = (ROOT / SRC[9]).read_text()
    shot = {"SPositive": ("4 (run HCV25DSXY)", "positive (product not recorded)"), "SNTC": ("4 (run HCV25DSXY)", "PCR blank / no-template control"),
            "P34": ("X run 10 (Trips 1 and 4)", "positive (product not recorded)"),
            "T5pos": (5, "positive standard")}
    for lab, (camp, rl) in shot.items():
        m = re.search(rf"== {lab} pairs: (\d+)", txt)
        rows.append({"assay": "shotgun", "campaign": camp, "control": lab, "role": rl, "sequenced": True,
                     "deposited_ENA": lab in wgs, "in_canonical_table": False,
                     "in_relabund_matrix_rows": lab in set(q.sample_id),
                     "reads": int(m.group(1)) if m else None, "expected_genera_recovered": "",
                     "note": "read pairs analysed (subsample)"})
    L = pd.DataFrame(rows)
    L["campaign"] = L.campaign.astype(str)
    if a.manuscript_dir is not None:
        tex = (a.manuscript_dir / "05_validation.tex").read_text()
        tab = tex[tex.find(r"\label{tab:control_outcomes}"):]
        tab = tab[:tab.find(r"\end{table}")]
        names = set(re.findall(r"\\texttt\{([^}]+)\}", tab))
        names = {n.replace("\\_", "_") for n in names}
        L["in_outcomes_table"] = [any(c == n or c.endswith("_" + n) for n in names) or
                                  (c.startswith("EB") and "EB1" in names and r_camp == "5") or
                                  (c == "T5pos" and "Trip~5 standard" in tab) or
                                  (c.startswith("Negative") and "Six no-template controls" in tab) or
                                  (r_camp == "4" and c.startswith("Trip4_EB") and "Six extraction blanks" in tab) or
                                  (c == "e0929_Extraction_Ctrl_Pro_Trip1" and "PowerSoil Pro blank" in tab)
                                  for c, r_camp in zip(L.control, L.campaign)]
    write_tsv(L, "control_ledger_libraries.tsv")
    # sample-sheet control rows
    led = inv[inv.source == "sample_ledger"].copy()
    led["type"] = led.identifier.map(lambda s: "positive (=+ Ctrl)" if s.startswith("=+") else
                                     ("negative (- Ctrl n)" if re.match(r"^- Ctrl \d", s) else
                                      ("PCR control" if "PCR" in s else ("extraction control" if "Extraction" in s else s))))
    sheet = pd.crosstab(led.campaign, led.type)
    E = {"sample_sheet_control_rows": sheet.to_dict(orient="index"),
         "sample_sheet_control_rows_total": len(led)}
    summ = L.groupby(["assay", "campaign", "role"]).agg(
        sequenced=("sequenced", "sum"), deposited_ENA=("deposited_ENA", "sum"),
        in_canonical_table=("in_canonical_table", "sum"),
        **({"in_outcomes_table": ("in_outcomes_table", "sum")} if "in_outcomes_table" in L else {}),
        controls=("control", lambda s: ", ".join(s))).reset_index()
    write_tsv(summ, "control_ledger_summary.tsv")
    E["ledger"] = summ.drop(columns="controls").to_dict("records")
    p16 = L[(L.assay == "16S") & (L.role == "positive standard")]
    E["positive_standards_16S_sequenced_by_campaign"] = p16.groupby("campaign").control.apply(list).to_dict()
    gt = read_tsv(SRC[11], dtype=str)
    E["positive_products_by_campaign"] = {r.control_scope: r.material_or_product for r in gt.itertuples()
                                          if "positive-control design" in r.control_scope}
    write_part("n09_controls", E, SRC + (["<external:05_validation.tex>"] if a.manuscript_dir else []))


if __name__ == "__main__":
    main()

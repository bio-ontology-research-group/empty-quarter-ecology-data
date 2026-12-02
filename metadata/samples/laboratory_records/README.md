# Laboratory status records (16S workflow)

`amplicon_laboratory_status.tsv` holds, for every specimen row of the laboratory
workbooks, only the DNA-extraction status and the 16S PCR/library status as written
in the workbook. It is the laboratory input of
`metadata/samples/specimen_assay_outcomes.tsv` (column `amplicon_workflow_exit`) and,
through it, of the manuscript tables of assay coverage and 16S workflow outcome
(`scripts/manuscript/generate_assay_tables.py`).

Origin: the laboratory workbooks kept by the project (not part of this repository),
in the versions used for the manuscript tables on 23-24 November 2026. Their SHA-256
checksums are in `amplicon_laboratory_status.sources.json`.

| workbook | sheet | specimen column | `dna_status_raw` | `amplicon_status_raw` |
|---|---|---|---|---|
| `EmptyQuarterSamples_All.xlsx` (laboratory book, Trips 1-3) | Trip1, Trip2, Trip3 | Sample | DNA extraction | 16S library |
| `Copy_of_Sample_Mastersheet.xlsx` (Trip 4) | Sheet12 | Name (the `S` prefix is added) | DNA | 16S Sequencing |
| `EQ_Fifth_trip_Oct2025.xlsx` (Trip 5 extraction and PCR workbook) | All Samples | Sample | DNA | Gel electrophoresis |

Columns: `specimen_id`, `trip`, `record_order` (order of reading; if a specimen
appeared twice the later record would win, none does), `source_workbook`,
`source_sheet`, `source_row` (spreadsheet row number), the two raw status cells, and
`amplicon_status_column` (name of the workbook column). Rows whose identifier is not a
specimen identifier (blanks, extraction blanks, NTC, empty rows) are not copied.
Trip 5 cells are copied without trimming white space, as they were read for the
manuscript.

Rebuild: `python scripts/metadata/extract_laboratory_records.py --labbook <..> --mastersheet <..> --trip5 <..> --output metadata/samples/laboratory_records/amplicon_laboratory_status.tsv`.

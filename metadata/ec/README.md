# Soil electrical conductivity: tables (EQ-EC-SHARED-v1.0.0)

Electrical conductivity of 1:5 soil-to-water extracts (EC 1:5) of soil of the
fifth campaign, surface and shallow-subsurface layer. Built by

    python scripts/rdf/generate_ec_dataset.py \
        --version-dir metadata/samples/ec/versions/EQ-EC-SHARED-v1.0.0 --output-dir <dir>

from the laboratory workbook and the specimen link table of that version (see
`metadata/samples/ec/README.md`). The version is frozen: all 60 sites are
measured in both layers, every specimen link is confirmed by the laboratory,
and every used meter range has a passing independent check standard.

| file | rows | content |
|---|---:|---|
| `ec_accepted_measurements.tsv` | 140 | admitted sample readings (60 sites, 123 samples) |
| `ec_observation_audit.tsv` | 177 | every row of the workbook's `Samples` sheet with its disposition |
| `ec_measurement_sessions.tsv` | 13 | measurement batches with blank and check-standard result |
| `ec_entity_registry.tsv` | 439 | keys of the minted identifiers |

## Admission

A sample reading (`S`) or duplicate extract (`DUP`) is admitted when

1. the method blank of its batch reads 5 µS/cm or less,
2. every continuing check standard of its batch (1,413 µS/cm) reads within 3%,
3. the meter range of the reading has no failed independent check standard
   (limit 2%),
4. the extract has 5 mL of water per gram of soil (within 1%) and a recorded
   soil preparation, and
5. its workbook identifier resolves to one sample of the sample ledger and of
   the sample module.

Dispositions: `ADMITTED_MEASUREMENT` (140); `QC_METHOD_BLANK` (14),
`QC_CHECK_STANDARD` (17) and `QC_REFERENCE_SOIL` (6) for the quality-control
rows. A reading that fails a criterion stays in the audit table with its value
and reason and is absent from the graph.

Meter ranges: 0.2-2 mS/cm (16 readings), 2-20 mS/cm (18) and above 20 mS/cm
(5) each have an independent standard within 2%. The range 20-200 µS/cm (101
readings) rests on a 0.001 M KCl standard prepared by weight on 13 December
2026, which read 99.4% of nominal; the standard of 9 December 2026 prepared
by volumetric dilution is named in the manifest as set aside. The meter
is calibrated at 1,413 µS/cm on every measuring day.

Several readings of one sample are separate rows and separate measurements; none is
averaged. `row_type` `DUP` marks a second extract of the same tube and soil
preparation; `duplicate_of` names the first. `preparation` gives the soil
preparation as recorded (`As is`, `Sieved 2 mm`, `Dried 40 °C, crushed and
mixed`, `Dried 40 °C, crushed, sieved and mixed`) and `protocol_key` the
protocol individual of the graph. Identifiers with `-r2-` are extracts of the
second field replicate, a different sample of the same site and layer.

## Columns (accepted and audit tables)

| column | content |
|---|---|
| `source_sheet`, `source_row` | position in the workbook |
| `batch`, `measurement_date`, `run_order` | batch identifier, date (ISO 8601), order of measurement |
| `workbook_id`, `row_type`, `duplicate_of` | identifier and type as recorded (`S`, `DUP`, `BLK`, `REF`, `CCV`, `ICV`) |
| `trip`, `site`, `compartment` | campaign, site number, `Surface` or `Deep` (shallow subsurface) |
| `depth_label_workbook` | depth label of the workbook, kept as recorded |
| `sample_id`, `replicate`, `specimen_iri` | sample of the catalogue and its graph identifier |
| `preparation`, `protocol_key` | soil preparation as recorded; protocol of the measurement |
| `specimen_link_status`, `specimen_link_evidence` | `confirmed_by_laboratory` (or `provisional_replicate_unconfirmed` in a draft), with the evidence identifier |
| `soil_mass_g`, `water_ml` | extraction: soil mass (g), water volume (mL) |
| `temperature_c`, `temperature_in_protocol_range` | temperature of the extract at reading (°C); whether it lies in 20-25 °C. Informative, not an admission criterion: the meter reports at 25 °C |
| `reading`, `reading_unit`, `meter_range` | value and unit shown by the meter; meter range (`r1` to `r5`) |
| `ec_us_cm`, `ec_ds_m` | conductivity in µS/cm and in dS/m (1 dS/m = 1,000 µS/cm) |
| `batch_blank_us_cm`, `batch_blank_pass` | highest method blank of the batch and its result |
| `batch_ccv_max_deviation`, `batch_ccv_pass` | largest relative deviation of the batch's check standards and its result |
| `meter_range_check` | `passed`, `failed`, `not_checked` or `check_standard_set_aside` for the meter range |
| `notes` | note of the workbook, as recorded |
| `disposition`, `kg_eligible`, `reason_codes` | outcome of the audit |

Missing values are empty cells. The graph module is
`ontology/rubalkhali_ec_eq_ec_shared_v1_0_0.ttl`; its shape schema is
`shex/ec_measurements.shex`; the model is described in `docs/EC_MEASUREMENTS.md`.

# Archived-soil pH: released tables (EQ-PH-SHARED-v1.0.1)

Built by `python scripts/metadata/build_ph_release_tables.py --work-dir <scratch>`
from the frozen workbook and the Trip 4 specimen reconciliation under
`metadata/samples/ph/versions/EQ-PH-SHARED-v1.0.1/` (see the README there).

| file | rows | content |
|---|---:|---|
| `ph_accepted_measurements.tsv` | 712 | admitted measurements |
| `ph_observation_audit.tsv` | 1,168 | every workbook row with its disposition |
| `ph_measurement_sessions.tsv` | 29 | reconstructed measurement sessions |
| `ph_entity_registry.tsv` | 2,168 | keys of the minted measurement IRIs |

Specimen columns (accepted and audit tables):

- `sample_id`, `replicate`, `specimen_iri`: the physical tube that was measured.
  For Trip 4 this is field replicate 2, as confirmed by the laboratory on
  10 September 2026; for the other campaigns it is the tube named in the workbook.
- `workbook_sample_id`, `workbook_replicate`, `workbook_specimen_iri`: the
  identifier exactly as recorded in the workbook (Trip 4: replicate 1).
- `specimen_link_status`: `confirmed_replicate_2_laboratory_record` (Trip 4,
  measured), `not_assayed_workbook_link_kept` (two unmeasured Trip 4 rows of the
  audit table) or `as_recorded_in_workbook`.
- `specimen_link_evidence`: identifier of the laboratory confirmation.
- `compartment` keeps the generator's term (`Surface`, `Deep`, `Rhizosphere`);
  `compartment_code` and `compartment_label` follow
  `metadata/samples/compartment_vocabulary.tsv`.

`ph_entity_registry.tsv` keys each measurement IRI on the workbook identifier
(`sample_id` there is the workbook identifier); the IRIs are therefore the same in
v1.0.0 and v1.0.1.

Consequence for joins: in Trip 4 the extracted, profiled and sequenced tube is
replicate 1 of each site and compartment, and the pH tube is replicate 2. After
the correction only one Trip 4 pH value (`S28Dr2`) is on a tube with a retained
amplicon profile; `python scripts/metadata/ph_profile_overlap.py` gives the counts
per campaign. Use a site-campaign-compartment join, not a tube join, to relate
Trip 4 pH to the amplicon or shotgun data.

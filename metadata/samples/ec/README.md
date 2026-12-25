# Soil electrical-conductivity dataset versions

Current version: `EQ-EC-SHARED-v1.0.0` (13 December 2026), frozen. It
supersedes `EQ-EC-SHARED-v0.2.0-draft` (11 December 2026, 59 sites) and
`EQ-EC-SHARED-v0.1.0-draft` (9 December 2026, 43 sites), which the
group keeps unchanged outside this public package.

The version directory holds the laboratory workbook exactly as received
(`soil_ec_workbook.xlsx`), the laboratory's procedure as performed
(`laboratory_procedure_20261209.pdf`), a summary of the statements used as
evidence (`correspondence.json`, including the laboratory's statement of 13
December 2026; the original answer sheet of 8 December is held by the group),
the specimen link table (`specimen_links.tsv`) and the
manifest with checksums.

Content: all 60 sites, surface and shallow-subsurface layer, 140 sample
readings of 123 samples. Sites 41, 45 and 59 have a second extract of every
sample and, for the shallow-subsurface layer, two extracts of a dried portion
of the second field replicate. Three low-conductivity samples (sites 6 and 12)
have two extracts of a dried portion.

- **Specimen links.** The laboratory confirmed on 9 and 13 December 2026 that
  every sample was measured from field replicate 1, except 12D (replicate 2),
  site 52 (replicate 3) and the dried repeats of 41D, 45D, 59D and 12D
  (replicate 2, named in the identifier).
- **Check standards.** Every used meter range has a passing independent
  standard. The range 20-200 µS/cm rests on 0.001 M KCl prepared by weight on
  13 December 2026 (99.4%); the standard of 9 December 2026 prepared by
  volumetric dilution (111%) is listed under `check_standards_set_aside`.
- **Site 17** was measured on 13 December 2026 (batch B13); the measurement
  campaign is closed.

The compartment is taken from the workbook identifier (`-S`, `-D`); `-D` is
the shallow-subsurface sample of the catalogue (nominal 5-10 cm). The depth
label of the workbook is kept in the audit table as `depth_label_workbook`.

Measurement identifiers depend on the workbook identifier, the measurement
date and the protocol, not on the workbook hash or the specimen link. An
unchanged reading keeps its identifier in later versions: the 81 measurements
of the first draft have the same identifiers here. A corrected reading
requires a new version; no version directory is overwritten.

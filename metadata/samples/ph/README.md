# Soil-pH dataset versions

Current version: `EQ-PH-SHARED-v1.0.1` (frozen 10 September 2026). It has the
same workbook as v1.0.0 and changes only the physical specimen of the Trip 4
values: the laboratory confirmed that field replicate 2 was used for every
Trip 4 assay because replicate 1 was depleted (`confirmation.json`,
`trip4_specimen_reconciliation.tsv`). 155 of the 156 admitted Trip 4 values
move from a replicate-1 to the replicate-2 tube (`S28Dr2` was already
replicate 2); no value, date or quality decision changes. Knowledge graph
v3.0.1 loads this version.

The released flat tables under `metadata/ph/` are built from v1.0.1 by
`scripts/metadata/build_ph_release_tables.py` (2 December 2026). Until then
they were the normalized output of v1.0.0 and linked the Trip 4 values to
replicate 1. The normalized tables of each version are kept under
`versions/<version>/normalized/`: for v1.0.0 the tables formerly released in
`metadata/ph/`, for v1.0.1 the unmodified output of
`scripts/rdf/generate_ph_dataset.py`, whose Turtle output is byte-identical to
the pH module of knowledge graph v3.0.1.

`EQ-PH-SHARED-v1.0.0` was the frozen source used by both the amplicon ecology
paper and the Scientific Data descriptor until 10 September 2026. It contains every measurement that
was available when the measurement campaign closed on 3 August 2026. The
source is complete as available, not complete for every listed specimen:
missing, depleted, date-ambiguous and QC-incomplete rows remain explicit in the
audit table and are not imputed.

`EQ-PH-ECOLOGY-v1.0.0` is a retained predecessor snapshot. It supported the
initial ecology-paper sensitivity analysis but has been superseded for both
manuscripts at the author's request. Its workbook, normalized outputs and
analysis remain immutable provenance records and cannot be compiled into the
current papers.

Measurement IRIs depend on the specimen, measurement date and protocol rather
than on a workbook hash. An unchanged observation can therefore retain its IRI
across versions. A corrected value must be recorded as a revision with explicit
provenance; no released source snapshot or normalized table may be overwritten.

Every successor requires a cross-version comparison. Existing observations
must remain unchanged unless an explicit source correction is documented, and
the two manuscripts must identify the same current version. Future corrections
or recovered measurements require a new version rather than replacement of a
frozen source.

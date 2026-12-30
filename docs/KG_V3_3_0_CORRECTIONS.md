# Modelling corrections of KG 3.3.0

Source: co-author review of 23 December 2026, checked against SIO 1.64.

| Subject | 3.2.0 | 3.3.0 |
|---|---|---|
| Workflow runs | 1,246 amplicon runs typed as the workflow; assembly, binning and read-mapping runs a kind of workflow | `RAK_0000080` / `RAK_0000602` / `RAK_0000603` / `RAK_0000609`, kinds of `RAK_0000079` bioinformatic workflow run (procedure execution); `RAK_L000012` is the workflow |
| DNA extraction, PCR, pH and conductivity sessions | experiment (`SIO_000994`) | procedure execution (`SIO_000999`) |
| Lineage | on 2,977,446 values, next to the number | on 1,488,723 taxonomic assignments (`RAK_0000081`), each about one FASTQ dataset, with the count and the fraction as attributes; since 3.3.2 the assignment is also about the taxon and is the only bearer of both abundances (`KG_V3_3_2_RELEASE.md`) |
| Read counts | `xsd:double` | `xsd:integer`, `SIO_000794` count |
| XRF error; start and end of an interval | kinds of "has value" (functional) | properties of their own |
| Element contents, GC content | concentration | proportion (`PATO_0001470`) |
| Read length, read number | dimensional quantity with a unit | count without a unit |
| pH value | unit "pH" | no unit: SIO pH is dimensionless |
| Time of a visit | text | `xsd:dateTime` |
| Temperature at a visit | attribute of the site, "Surface temperature." | attribute of the air about 1 m above the ground (`RAK_0000082`), which is located in the site |
| Processes at a site | "has target" the site (14,853) | "is located in" the site |
| Samples | "is derived from" the site (2,516) | no such link; the sampling process that yields the sample is located in the site |
| Measured things (DNA, pH, conductivity; 1,845 processes) | "has target" | "has input" |
| Control extractions (31) | "has target" | unchanged: extraction changes the material |
| Two chains from a measurement to "is attribute of" | present | removed; every link they derive is recorded, and they put the graph outside OWL 2 DL with SIO 1.64 |
| Chain "part of" then "has target" | present | removed; it is outside OWL 2 DL with SIO 1.64 |
| Domains | 14 data properties had the property "has value" as domain | measurement value |

Open points:

- XRF values carry no unit in 3.3.0; release 3.3.1 records percent on every value (`KG_V3_3_1_RELEASE.md`).
- Read lengths are the mean length reported by MultiQC; all 1,094 are 257 bases.
- Humidity and pressure at a visit stay attributes of the site.
- The optional genome-detection module describes 551 mapping runs with `RAK_0000609`; its records need no change.
- Module files keep the names of 3.2.0. Their contents are identified by the checksums of the 3.3.0 manifest.

The amplicon check reports five numbering messages. They are one gap, run `RAK_P290707` and its records, withdrawn in
release 3.1.0 (`KG_V3_1_0_RELEASE.md`). Every record check passes.

Finding the samples of a site:

    ?process a rak:RAK_0000024 ; sio:SIO_000061 ?site ; sio:SIO_000229 ?collection .
    ?collection sio:SIO_000059 ?sample .

Tests: `scripts/release/kg330/README.md`. The migration of the 3.2.0 modules and the corrected generators give the same
graph for the measurement, DNA, sequencing-quality and conductivity modules and for the amplicon test fixture.

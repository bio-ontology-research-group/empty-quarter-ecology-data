# Soil electrical conductivity in the knowledge graph

Soil electrical conductivity is measured on 1:5 soil-to-water extracts
(EC 1:5) and reported at 25 °C. The module follows the four-individual
measurement pattern of `MEASUREMENT_PATTERN.md` and has the same structure as
the soil-pH module.

## Pattern

```
sample --SIO_000008 has attribute--> quality --SIO_000216 has measurement value--> value
process --SIO_000230 has input--> sample
process --SIO_000229 has output--> value
process --SIO_000339--> protocol      process --SIO_000132--> device
process --SIO_000068 is part of--> session (one per measurement batch)
```

Every link between sample, quality, value and process is asserted in both
directions.

A sample can carry several measurements: a second extract of the same tube and
an extract of a dried portion are separate measuring processes with their own
value, date and protocol. A second field replicate of a site and layer is a
different sample. No reading is averaged in the graph.

| Individual | Type | Content |
|---|---|---|
| Measuring process | `sio:SIO_001054` | date, identifier, sample, value, protocol, device, session, source dataset |
| Measurement value | `sio:SIO_000070`, `rak:RAK_0000331` | number (`sio:SIO_000300`, `xsd:double`) in the unit `rak:RAK_0000332` (`sio:SIO_000221`) |
| Quality | `rak:RAK_0000330` | inheres in the sample |
| Session | `sio:SIO_000999` (procedure execution) | batch, date, method blank and check-standard result |
| Protocol | `sio:SIO_001043` | 1:5 extraction and reading conditions; one individual per soil preparation (as collected; sieved to 2 mm; dried at 40 °C; dried and sieved) |
| Device | `sio:SIO_000956` | conductivity meter |
| Source | `dcat:Dataset` | workbook snapshot with version and checksum |

## Terms

| Term | Parent | Use |
|---|---|---|
| `rak:RAK_0000330` electrical conductivity of a 1:5 soil-to-water extract | `PATO_0001757` electrical conductivity | quality |
| `rak:RAK_0000331` soil-extract electrical conductivity measurement value | `SIO_000070` measurement value | value |
| `rak:RAK_0000332` decisiemens per metre | `UO_0000262` electrical conduction unit | unit; `skos:exactMatch` `http://qudt.org/vocab/unit/DeciS-PER-M` |

The quality is a subclass of the PATO term because the reading depends on the
extraction ratio: a 1:5 extract, a saturated-paste extract and bulk soil give
different conductivities for the same sample. The Units Ontology contains
units of conductance (siemens, millisiemens) and no unit of conductivity, so
the unit is a project term mapped to QUDT. All values are stored in dS/m
(1 dS/m = 1 mS/cm = 1,000 µS/cm). The terms are declared in
`ontology-src/ec_terms.ttl` and enter the project terminology in the release
build. MIxS has no conductivity term in its soil checklist; the MIxS table of
the release is unchanged.

## Identifiers

Instance identifiers are `RAK_EC_{PROCESS,QUALITY,VALUE,SESSION,PROTOCOL,DEVICE,SOURCE}_<sha256>`.
The hash is taken over `ec-measurement-v1|<role>|<key>`; the key of a
measurement is `<workbook identifier>|<date>|<protocol key>`. The identifiers
are listed in `metadata/ec/ec_entity_registry.tsv` and are never allocated by
hand. Classes use the range `RAK_0000330`-`RAK_0000339`.

## Build and validation

```sh
python scripts/rdf/generate_ec_dataset.py \
    --version-dir metadata/samples/ec/versions/<version> --output-dir <build>
python scripts/validation/validate_ec.py --build <build> --evidence <evidence dir>
pytest tests/test_ec_shared.py
```

The generator audits every workbook row (`metadata/ec/README.md` gives the
admission rule) and writes the tables and the module in Turtle and RDF/XML;
two builds give identical files. The validator checks the structure against
the accepted table, validates every measuring process against
`shex/ec_measurements.shex`, and confirms that a graph lacking the unit of one
value is rejected. Records of the current build are in `evidence/ec/`.

## Example query

Conductivity of every measured sample with its site, in dS/m:

```sparql
PREFIX sio: <http://semanticscience.org/resource/>
PREFIX rak: <https://rubalkhali.science/kb/>
PREFIX dc:  <http://purl.org/dc/elements/1.1/>
SELECT ?sample ?ec WHERE {
  ?value a rak:RAK_0000331 ; sio:SIO_000300 ?ec ; sio:SIO_000215 ?quality .
  ?quality sio:SIO_000011 ?specimen .
  ?specimen dc:identifier ?sample .
} ORDER BY DESC(?ec)
```

Readings by soil preparation:

```sparql
PREFIX sio: <http://semanticscience.org/resource/>
PREFIX rak: <https://rubalkhali.science/kb/>
PREFIX dcterms: <http://purl.org/dc/terms/>
SELECT ?protocol (COUNT(?value) AS ?n) WHERE {
  ?value a rak:RAK_0000331 ; sio:SIO_000232 ?process .
  ?process sio:SIO_000339 ?p . ?p dcterms:identifier ?protocol .
} GROUP BY ?protocol
```

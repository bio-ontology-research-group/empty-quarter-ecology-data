# Rub al-Khali KG 3.2.0 (in preparation)

Release 3.2.0 holds eighteen RDF modules in one asserted graph
(https://rubalkhali.science/graph/asserted/3.2.0): the seventeen modules of
release 3.1.0 (doi:10.5281/zenodo.24823583) and the soil
electrical-conductivity module.

Content relative to 3.1.0:

- Soil electrical conductivity of 1:5 soil-to-water extracts: measuring
  processes, values in decisiemens per metre, measurement batches, protocol,
  device and sample links (`docs/EC_MEASUREMENTS.md` in the source repository).
- The ontology includes the three terms of the conductivity module
  (RAK_0000330 to RAK_0000332), each with a definition.
- The two study individuals (RAK_E000010, RAK_E000011) are typed sio:SIO_001066
  (study); release 3.1.0 typed them sio:SIO_001080, which is "vocabulary" in SIO.
- Fifteen modules are byte-identical to 3.1.0; the script stops if one differs.

Every identifier of release 3.1.0 keeps its meaning.

## Steps

`release320.py` runs, in order, `ontology`, `inputs`, `stage`, `load`,
`export`, `checks`, `archive`, `rakpr`, `package`, with `EQ_KG_ROOT` naming a
new directory and `EQ_EC_MODULE` the file name of the conductivity module.

    ontology --source <rubalkhali.owl of 3.1.0> --extra-terms ontology-src/ec_terms.ttl
    inputs   --modules <inputs/scientific of 3.1.0> --ec-module <module> --previous-manifest <manifest.json of 3.1.0>
    stage ; load
    checks   --crosswalk metadata/amplicon/run_profile_crosswalk.tsv --ec-accepted metadata/ec/ec_accepted_measurements.tsv

`checks` asks the release conditions of 3.1.0 and, for conductivity: every
admitted reading of the accepted table is in the graph with its value, unit,
quality, protocol, batch and sample; no value lacks its unit; the three terms
carry a definition; the module is a frozen version.

## Staging

`EQ_KG_STAGING=1` builds a test graph from a draft conductivity module in a
directory `kg-3.2.0-staging-<label>` and a container of its own
(`eq_kg_3_2_0_staging`, loopback port 18899). A staging build runs `ontology`,
`inputs`, `stage`, `load` and `checks`; `export` refuses it. A release build
refuses a draft module.

Before the release build, review `archive`, `rakpr` and `package` for the
texts of the deposit, which still follow 3.1.0.

Project RDF and terms: CC BY 4.0. Software: MIT. Imported terms retain their
licences, listed in THIRD_PARTY_ATTRIBUTIONS.json.

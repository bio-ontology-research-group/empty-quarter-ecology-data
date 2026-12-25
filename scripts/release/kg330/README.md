# Rub al-Khali KG 3.3.0

Build code of release 3.3.0 (https://doi.org/10.5281/zenodo.25635592). The scientific modules are derived from the
modules of release 3.2.0, which was served on the portal, by a deterministic migration to SIO 1.64; every record
identifier is kept. Modelling patterns and test results are in `docs/KG_V3_3_0_CORRECTIONS.md` of the repository
https://github.com/bio-ontology-research-group/empty-quarter-ecology-data.

## Steps

    migrate_sio164.py small    --source <inputs/scientific of 3.2.0> --sio <sio-release.owl 1.64> --out <corrected>
    migrate_sio164.py taxonomy --source <inputs/scientific of 3.2.0> --out <corrected>

Copy the conductivity module of `ontology/` over the migrated one: same graph,
bytes of the generator. Then `release330.py`, with `EQ_KG_ROOT` naming a new directory:

    ontology --source <rubalkhali.owl of 3.2.0>
    inputs   --modules <inputs/scientific of 3.2.0> --corrected <corrected> --previous-manifest <manifest.json of 3.2.0>
    stage ; load
    checks   --crosswalk metadata/amplicon/run_profile_crosswalk.tsv --ec-accepted metadata/ec/ec_accepted_measurements.tsv
    export ; archive ; rakpr ; package

`EQ_KG_STAGING=1` builds a test graph in `kg-3.3.0-staging-<label>` and stops after `checks`.
`package` writes the files of the deposit, with their checksums, to `deposit/`.

## Tests

    check_consistency.py [--combined]   HermiT on representative records of every module, with a control per fault
    check_shapes.py                     ShEx on every record of the corrected modules
    ../../validation/validate_taxonomy_abox_streaming.py   every record of the amplicon module

SIO is pinned by commit (36eb02dd700c79c9f39a372a8851c3cec2625fec): the versioned addresses at semanticscience.org
all lead to the latest release.

Project RDF and terms: CC BY 4.0. Software: MIT. Imported terms retain their
licences, listed in THIRD_PARTY_ATTRIBUTIONS.json.

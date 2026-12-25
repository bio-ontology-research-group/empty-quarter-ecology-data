# Rub al-Khali KG 3.3.1

Build code of release 3.3.1 (https://doi.org/10.5281/zenodo.25639436). Release 3.3.1 is release 3.3.0
(https://doi.org/10.5281/zenodo.25635592) with the unit percent on every X-ray fluorescence (XRF) value. The other
sixteen data and reference modules are byte-identical, and every identifier is kept. The evidence for the unit is in
`docs/XRF_ACQUISITION.md` of the repository
https://github.com/bio-ontology-research-group/empty-quarter-ecology-data.

## Steps

    add_xrf_unit.py --source <inputs/scientific of 3.3.0> --out <corrected>

The script first checks that the 71 field sessions add up to 100 and that silica and silicon follow the mass ratio
in all records but one.
Then `release331.py`, with `EQ_KG_ROOT` naming a new directory:

    ontology --source <rubalkhali.owl of 3.3.0>
    inputs   --modules <inputs/scientific of 3.3.0> --corrected <corrected> --previous-manifest <manifest.json of 3.3.0>
    stage ; load
    checks   --crosswalk metadata/amplicon/run_profile_crosswalk.tsv --ec-accepted metadata/ec/ec_accepted_measurements.tsv
    export ; archive ; package

`EQ_KG_STAGING=1` builds a test graph in `kg-3.3.1-staging-<label>` and stops after `checks`.
`package` writes the files of the deposit, with their checksums, to `deposit/`. The step `rakpr` loads the pangenome
graph RAK-PR 1.0.1, which has its own deposit, in a second named graph of the served database.

## Tests

    check_consistency.py [--combined]   HermiT on representative records of every module, with a control per fault
    check_shapes.py                     ShEx on every record of the corrected modules of 3.3.0 and 3.3.1
    ../../validation/validate_taxonomy_abox_streaming.py   every record of the amplicon module (unchanged since 3.3.0)

SIO is pinned by commit (36eb02dd700c79c9f39a372a8851c3cec2625fec): the versioned addresses at semanticscience.org
all lead to the latest release.

Project RDF and terms: CC BY 4.0. Software: MIT. Imported terms retain their
licences, listed in THIRD_PARTY_ATTRIBUTIONS.json.

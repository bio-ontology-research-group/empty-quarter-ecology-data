# Rub al-Khali KG 3.3.2

Build code of release 3.3.2 (https://doi.org/10.5281/zenodo.25793294). Release 3.3.2 is release 3.3.1
(https://doi.org/10.5281/zenodo.25639436) with one modelling correction of the amplicon profiles: the read count and the
relative abundance are attributes of the taxonomic assignment alone, and the assignment is about its FASTQ dataset and
its taxon. The other sixteen data and reference modules are byte-identical, and every identifier is kept.

## Steps

    assignment_about_taxon.py --source <inputs/scientific of 3.3.1> --out <corrected>

The script takes the taxon and the dataset of every assignment from its two abundance qualities and stops if they
disagree with each other or with the dataset the assignment is already about.
Then `release332.py`, with `EQ_KG_ROOT` naming a new directory:

    ontology --source <rubalkhali.owl of 3.3.1>
    inputs   --modules <inputs/scientific of 3.3.1> --corrected <corrected> --previous-manifest <manifest.json of 3.3.1>
    stage ; load
    checks   --crosswalk metadata/amplicon/run_profile_crosswalk.tsv --ec-accepted metadata/ec/ec_accepted_measurements.tsv
    export ; archive ; package

`EQ_KG_STAGING=1` builds a test graph in `kg-3.3.2-staging-<label>` and stops after `checks`.
`package` writes the files of the deposit, with their checksums, to `deposit/`. The step `rakpr` loads the pangenome
graph RAK-PR 1.0.1, which has its own deposit, in a second named graph of the served database.

## Tests

    check_consistency.py [--combined]   HermiT on representative records of every module, with a control per fault
    check_shapes.py                     ShEx on every record of the smaller modules and one amplicon profile
    ../../validation/validate_taxonomy_abox_streaming.py   every record of the amplicon module

SIO is pinned by commit (36eb02dd700c79c9f39a372a8851c3cec2625fec): the versioned addresses at semanticscience.org
all lead to the latest release.

Project RDF and terms: CC BY 4.0. Software: MIT. Imported terms retain their
licences, listed in THIRD_PARTY_ATTRIBUTIONS.json.

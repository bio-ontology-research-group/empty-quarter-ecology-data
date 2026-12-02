# Genome bridge module v1.0.0 (supplementary to KG v3.0.1)

`rubalkhali_genome_bridge_v1.0.0.ttl` is a supplementary RDF module, generated from the released
package tables by `scripts/rdf/generate_genome_bridge.py`. It connects the shotgun metagenomic data and
the genome catalogue to the specimens of the knowledge graph. **It is not part of the archived KG v3.0.1**
(doi:10.5281/zenodo.23134168, 16 modules, 45,707,660 triples) **and is not loaded in the public endpoint**
https://rubalkhali.science/sparql.

## Content

| What | Count | Modelled as |
|---|---|---|
| shotgun libraries | 551 | `rak:0000600` shotgun metagenomic library, output of a `rak:0000065` library preparation process |
| sequencing runs | 554 | `rak:0000066` sequencing process with output `rak:0000063` FASTQ dataset (run accession, instrument, flow cell, lanes) |
| primary assemblies | 549 | `rak:0000601` metagenome assembly, output of `rak:0000602` metagenome assembly process |
| representative genomes | 5,438 (4,847 bacterial, 591 archaeal) | `rak:0000604` metagenome-assembled genome, output of a `rak:0000603` binning process whose input is the assembly of its source library |

Each genome carries: source assembly (`sio:000244`), binning strategy, refined-subset flag, CheckM2
completeness and contamination (SIO quality/value pattern, unit percent), contig count, length, MIMAG
tier (126 high), GUNC status (4,319 pass, 837 flagged, 282 unscored), GTDB R232 lineage
(`rak:2000025`), lowest named rank and taxon, probable-laboratory-contaminant flag, and its GCA accession
(binned-metagenome ERZ accession for `48Dr2__self_SemiBin_25`, which has no GCA). Libraries carry the
BioSample, post-QC read count and membership in the seven shotgun cohorts (551, 550, 546, 545, 442, 441,
150; `rak:0000613`, `sio:000059 has member`).

Links into KG v3.0.1 use the existing IRIs only: each library preparation takes as input the DNA extract
individual of the specimen (536 libraries) or, where KG v3.0.1 has no extract individual, the specimen
itself (15 libraries); each library is also linked to its specimen with `sio:000244 is derived from`.
No specimen IRI is minted.

New terms (15 classes `RAK_0000600`-`RAK_0000614`, 17 properties `RAK_2000100`-`RAK_2000116`) are
defined with label and definition in `ontology-src/genome_bridge_terms.ttl` and copied into the module.
New individuals use ranges unused in KG v3.0.1 (checked against the endpoint): processes `RAK_P51xxxx`
to `RAK_P55xxxx`, libraries `RAK_651xxxx`, datasets `RAK_781xxxx`-`RAK_786xxxx`, quality values
`RAK_46xxxxx`/`RAK_56xxxxx`, protocols `RAK_L5000xx`, kits and instruments `RAK_D5000xx`/`RAK_D6000xx`,
study `RAK_E500001`, detection values `RAK_GV########`/`RAK_GQ########`.

## Files and checksums

| File | Triples | SHA-256 |
|---|---|---|
| `rubalkhali_genome_bridge_v1.0.0.ttl` (7,580,779 bytes) | 210,071 | `85d81e804ba7b52cf8fbb8df620c5d1b9afa5b68ddd4ec868e5cb6c97cfbd5fb` |
| `rubalkhali_genome_bridge_detection_v1.0.0.ttl.gz` (optional, not in the package) | 3,299,638 | gz `d1cab8ebdc67f0287a2eff21578b156e7208062420946106ace22133108780f6` |

`generation_report.json` records all counts and the checksum; the triple counts were confirmed by parsing
both files with rdflib 7.1.4.

**Detection is optional and is not built from the package.** Genome detection per library (relative
abundance > 0 in the CoverM 0.7.0 relative-abundance product `EQ-COVERM-REL-ABUND-v1.0.0`) needs the
sample x genome matrix, which is not in this package. When its long form (columns `sample`, `genome`,
`relative_abundance_fraction`) is supplied, the generator writes the detection file: 470,825 detections
in 550 of the 551 libraries (F5Dr1 has none), 3,299,638 triples, too large for the main module. The long
table used (SHA-256 `80e21bc5...2a3b305`) equals the registered matrix
(`sample_by_mag_coverm_relative_abundance.npz`, SHA-256 `7878362692a1...5336110`, 476,190 non-zero
entries, none differing).

## Rebuild

```bash
python scripts/rdf/generate_genome_bridge.py                       # main module + generation_report.json
python scripts/rdf/generate_genome_bridge.py --detection sample_by_genome_relative_abundance.tsv.gz \
    --out-dir OUT                                                   # also the detection file
python -m pytest tests/test_genome_bridge.py                       # fast checks (seconds)
GENOME_BRIDGE_FULL=1 GENOME_BRIDGE_DETECTION=sample_by_genome_relative_abundance.tsv.gz \
    python -m pytest tests/test_genome_bridge.py                   # all 551 libraries (minutes, cluster)
```

## Loading next to KG v3.0.1

Load the 16 KG v3.0.1 modules as described in `docs/KG_V3_0_1_RELEASE.md`, then load
`rubalkhali_genome_bridge_v1.0.0.ttl` (and, optionally, the detection file) into the same store, ideally
into a separate named graph such as `https://rubalkhali.science/graph/genome-bridge/1.0.0` so that the
asserted v3.0.1 graph stays distinguishable. The module uses the KG v3.0.1 namespace
`https://rubalkhali.science/kb/RAK_`.

## Competency queries (`sparql/genome_bridge/`)

Expected results are in `expected/`; each answer equals the answer computed from the tables by an
independent join in `tests/test_genome_bridge.py`.

- `counts.rq`: the entity counts above.
- `cq_a_specimen_to_genome.rq` (needs detection): specimen 10Dr2 -> amplicon run ERR16062320 -> shotgun run
  ERR17796560 -> assembly ERZ30552869 -> most abundant genome `10Dr2__single_SemiBin_6`
  (Micromonosporaceae, no named genus), completeness 97.1%, contamination 3.4%, chimerism screen pass,
  GCA_990080536; the worked example of the descriptor.
- `cq_b_root_adjacent_quality_by_campaign.rq`: genomes passing the chimerism screen with completeness >= 90%
  and contamination < 5% assembled from root-adjacent specimens, per campaign: Trip 1 530, Trip 2 56,
  Trip 3 288, Trip 4 149, Trip 5 285.
- `cq_c_detected_in_alkaline_profiled_specimens.rq` (needs detection) and
  `cq_c_reduced_assembled_from_alkaline_profiled_specimens.rq`: genomes detected in (or assembled from) the
  libraries of specimens with accepted pH > 8.5 that also have an amplicon profile. The answer is empty by
  graph and by table: the three admitted pH values above 8.5 belong to F60Sr1 and to the Trip 4
  replicate-2 tubes S58Sr2 and S60PRr2, none of which has a shotgun library. The test repeats both queries
  at pH > 8.0 so that the join is exercised: 78 specimens with a library and an amplicon profile, 4,883
  genomes detected in their libraries, 1,175 genomes assembled from them (files `*_ph_gt_8.0.tsv`).

The triple patterns are written in join order, and type checks after the first pattern are written as
`?x a ?tN ... FILTER(?tN = C)`; both only help rdflib (whose reordering must be switched off as in
`tests/test_genome_bridge.py`) and give the same results in any SPARQL 1.1 engine.

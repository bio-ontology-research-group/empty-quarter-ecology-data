# Manuscript sources: Rub' al-Khali Data Descriptor

`sn-article.tex` (article) and `sn-supplement.tex` (Supplementary Information)
are the manuscript roots; the other TeX files, tables under `updated_tables/`
and figures under `figures/` are included from those roots.
`AUTHORITATIVE_MANUSCRIPT.md` describes the sources.

This folder is a copy of the authoritative manuscript checkout. Refresh it from
the repository root with

```bash
make sync-paper MANUSCRIPT_DIR=/path/to/manuscript-checkout
```

(`scripts/manuscript/sync_paper_sources.py` copies the roots, every file they
input or include, the bibliography, class and style files, `figures/` and
`updated_tables/`, and prints the manuscript commit it copied.) Build both
documents from the repository root with `make paper`, or from this directory with:

```bash
latexmk -pdf -interaction=nonstopmode -halt-on-error sn-article.tex
latexmk -pdf -interaction=nonstopmode -halt-on-error sn-supplement.tex
```

`make numbers` checks the numbers of these sources against the package.

The Springer Nature class and bibliography styles are included unmodified for
compilation convenience and retain their original terms.

## Data Foundation & Release Products

- **Representative Genomes**: 5,438 species representatives (126 high-quality, 5,311 strict medium-quality, 1 boundary representative at 10.0% contamination).
- **Knowledge Graph**: KG v3.0.1 (45,707,660 triples across 16 RDF modules), archived at Zenodo (10.5281/zenodo.23134168).
- **Gene Calling & Annotations**: Bakta/eggNOG release (`EQ-PROT-BAKTA-v1.0.0`, 19,186,792 proteins) and companion Pyrodigal representative proteins (`EQ-PROT-PYRODIGAL-REP-v1.0.0`, 20,451,986 proteins).
- **Genome-Resolved Traits**: microTrait profile product `EQ-MICROTRAIT-REP-v1.0.0` covering all 5,438 representative genomes with fresh Prodigal v2.6.3 calls, 37/100/189-category trait matrices, continuous predictions, rule and model matrices, and safe-interpretation flags for assayed models (distinguishing missing aphA/phoN models). Distributed through institutional bulk storage alongside compact reproducibility tables; separate from KG v3.0.1 without repository deposition claim.

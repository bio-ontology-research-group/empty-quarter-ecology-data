# Manuscript sources: Rub' al-Khali Data Descriptor

`sn-article.tex` is the manuscript root; the other TeX files are included from it.

Build the document from this directory with:

```bash
latexmk -pdf -interaction=nonstopmode -halt-on-error sn-article.tex
```

The Springer Nature class and bibliography styles are included unmodified for
compilation convenience and retain their original terms.

## Data Foundation & Release Products

- **Representative Genomes**: 5,438 species representatives (126 high-quality, 5,311 strict medium-quality, 1 boundary representative at 10.0% contamination).
- **Knowledge Graph**: KG v3.3.0 (56,550,960 triples in 18 RDF modules), archived at Zenodo (10.5281/zenodo.25635592).
- **Gene Calling & Annotations**: Bakta/eggNOG release (`EQ-PROT-BAKTA-v1.0.0`, 19,186,792 proteins) and companion Pyrodigal representative proteins (`EQ-PROT-PYRODIGAL-REP-v1.0.0`, 20,451,986 proteins).
- **Genome-Resolved Traits**: microTrait profile product `EQ-MICROTRAIT-REP-v1.0.0` covering all 5,438 representative genomes with fresh Prodigal v2.6.3 calls, 37/100/189-category trait matrices, continuous predictions, rule and model matrices, and safe-interpretation flags for assayed models (distinguishing missing aphA/phoN models). Distributed through institutional bulk storage alongside compact reproducibility tables; separate from the knowledge graph.

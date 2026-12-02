#!/usr/bin/env python3
"""Gene-level crosswalk between the Pyrodigal protein product (EQ-PROT-PYRODIGAL-REP-v1.0.0) and the release
Bakta/eggNOG annotation (EQ-PROT-BAKTA-v1.0.0) of the 5,438 representative genomes.
Contigs are matched through the original contig identifier that Bakta records for each renamed contig.
Match classes: exact (same contig, strand, start and end), same_stop (same contig, strand and stop codon position,
different start), overlap (no shared stop; at least half of the gene overlaps a Bakta CDS), none.
Usage: xwalk.py MASTER_DIR ANNOT_DIR OUT NPROC"""
import sys, os, gzip, glob, json, collections, bisect, multiprocessing as mp
MASTER, ANN, OUT, NP = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
CL = ['exact', 'same_stop', 'overlap', 'none', 'genome_without_annotation']
def load_genome(g):
    b = f'{ANN}/{g}/bakta/{g}'
    if not os.path.exists(b + '.json'): return None
    d = json.load(open(b + '.json'))
    cmap = {s['id']: s.get('orig_id') or s['id'] for s in d['sequences']}
    cds = collections.defaultdict(dict); stop = collections.defaultdict(dict); iv = collections.defaultdict(list); n = 0
    for f in d['features']:
        if f.get('type') != 'cds': continue
        c = cmap.get(f.get('sequence'), f.get('sequence')); a, e, st = int(f['start']), int(f['stop']), f['strand']
        loc = f.get('locus') or f.get('id'); prod = (f.get('product') or '-')[:80]; n += 1
        cds[c][(a, e, st)] = (loc, prod); stop[c][(e if st == '+' else a, st)] = (loc, prod); iv[c].append((a, e, loc, prod))
    for c in iv: iv[c].sort()
    egg = {}
    p = f'{ANN}/{g}/eggnog/{g}.emapper.annotations'
    if os.path.exists(p):
        for l in open(p):
            if l[0] == '#': continue
            f = l.rstrip('\n').split('\t')
            if len(f) < 21: continue
            egg[f[0]] = (f[4].split(',')[0].split('@')[0] if f[4] != '-' else '-', f[6], f[11], f[20], f[7][:80])
    return cds, stop, iv, egg, n
def one(fn):
    s = os.path.basename(fn)[:-7]
    rows = collections.defaultdict(list)
    for l in gzip.open(fn, 'rt'):
        f = l.rstrip('\n').split('\t'); rows[f[0]].append(f)
    cnt = collections.Counter(); nt = collections.Counter(); fam = collections.Counter(); stats = []
    with gzip.open(f'{OUT}/crosswalk/{s}.tsv.gz', 'wt', compresslevel=4) as fo:
        for g, genes in rows.items():
            G = load_genome(g)
            used = set(); ne = 0
            for f in genes:
                c, a, e, st = f[1], int(f[3]), int(f[4]), f[5]; L = e - a + 1; hit = None
                if G is None: cl = 'genome_without_annotation'
                else:
                    cds, stop, iv, egg, nb = G
                    hit = cds.get(c, {}).get((a, e, st))
                    if hit: cl = 'exact'
                    else:
                        hit = stop.get(c, {}).get((e if st == '+' else a, st))
                        if hit: cl = 'same_stop'
                        else:
                            cl = 'none'; v = iv.get(c, ())
                            i = bisect.bisect_left(v, (a,)); j = i
                            for k in range(max(0, i - 8), min(len(v), i + 8)):
                                o = min(e, v[k][1]) - max(a, v[k][0]) + 1
                                if o >= 0.5 * L: cl = 'overlap'; hit = None; break
                if hit:
                    used.add(hit[0]); x = egg.get(hit[0]); ne += x is not None
                    x = x or ('-', '-', '-', '-', '-'); loc, prod = hit
                else: x = ('-', '-', '-', '-', '-'); loc, prod = '-', '-'
                has = 'egg' if (hit and x[0:5] != ('-', '-', '-', '-', '-')) or (hit and egg.get(hit[0])) else 'noegg'
                cnt[(cl, has)] += 1; nt[(cl, has)] += L
                fam[(f[7], cl, x[1], x[2].split(',')[0])] += 1
                fo.write('\t'.join([f[6], g, c, f[3], f[4], st, f[7], f[8], cl, loc, prod, *x]) + '\n')
            stats.append((g, len(genes), G[4] if G else 0, len(used), len(G[3]) if G else 0))
    with gzip.open(f'{OUT}/parts/{s}.tsv.gz', 'wt', compresslevel=3) as fo:
        for (r, cl, cg, ko), n in fam.items(): fo.write(f'{r}\t{cl}\t{cg}\t{ko}\t{n}\n')
    return s, cnt, nt, stats
if __name__ == '__main__':
    for d in ('crosswalk', 'parts'): os.makedirs(f'{OUT}/{d}', exist_ok=True)
    files = sorted(glob.glob(f'{MASTER}/*.tsv.gz'))
    T = collections.Counter(); N = collections.Counter()
    with mp.Pool(NP) as p, open(f'{OUT}/crosswalk_by_genome.tsv', 'w') as fg:
        fg.write('genome\tpyrodigal_genes\tbakta_cds\tbakta_cds_matched\teggnog_records\n')
        for s, cnt, nt, stats in p.imap_unordered(one, files, chunksize=1):
            T.update(cnt); N.update(nt)
            for x in stats: fg.write('\t'.join(map(str, x)) + '\n')
    tot = sum(T.values())
    import pandas as pd
    G = pd.read_csv(f'{OUT}/crosswalk_by_genome.tsv', sep='\t')
    with open(f'{OUT}/crosswalk_summary.txt', 'w') as fo:
        fo.write(f'genomes {len(G)}; Pyrodigal genes {tot}; Bakta CDS {G.bakta_cds.sum()}; Bakta CDS matched to a Pyrodigal gene {G.bakta_cds_matched.sum()}; eggNOG records {G.eggnog_records.sum()}; genomes without annotation {(G.bakta_cds == 0).sum()}\n')
        fo.write('match_class\teggnog_record\tgenes\tshare\tmean_length_nt\n')
        for k in sorted(T, key=lambda k: (CL.index(k[0]), k[1])):
            fo.write(f'{k[0]}\t{k[1]}\t{T[k]}\t{T[k]/tot:.4f}\t{N[k]/T[k]:.0f}\n')
    print(open(f'{OUT}/crosswalk_summary.txt').read(), flush=True)
    P = pd.concat([pd.read_csv(x, sep='\t', header=None, names=['og', 'cls', 'cog', 'ko', 'n'], dtype={'cog': str, 'ko': str}, keep_default_na=False) for x in sorted(glob.glob(f'{OUT}/parts/*.tsv.gz'))], ignore_index=True)
    P = P.groupby(['og', 'cls', 'cog', 'ko'], sort=False).n.sum().reset_index()
    P.to_csv(f'{OUT}/family_annotation_long.tsv.gz', sep='\t', index=False)
    print('done', len(P))

#!/usr/bin/env python3
"""Write a sparse or dense .npz matrix as a plain gzipped TSV.

Usage: npz_to_tsv.py MATRIX.npz ROW_INDEX.tsv COL_INDEX.tsv OUT.tsv.gz {wide|long} [VALUE_NAME]
  ROW_INDEX / COL_INDEX: one label per row/column, in matrix order (first column; a header line is skipped
  when its first field is not a label of the matrix, i.e. when the file has one more line than the axis).
wide: header 'row_label<TAB>col1<TAB>...', one line per row, every cell written (%.10g).
long: 'row<TAB>col<TAB>value' for non-zero cells only.
"""
import gzip, sys
import numpy as np

npz, ri, ci, out, mode = sys.argv[1:6]
val = sys.argv[6] if len(sys.argv) > 6 else "value"
try:
    import scipy.sparse as sp
    M = sp.load_npz(npz).tocsr()
except Exception:
    z = np.load(npz, allow_pickle=False)
    M = z[z.files[0]]
    print("dense arrays in npz:", z.files)


def labels(fn, n):
    ls = [l.rstrip("\n").split("\t") for l in open(fn) if l.strip()]
    col = 0
    if len(ls) == n + 1:
        print(fn, "header:", ls[0][:3])
        if ls[0][0].endswith("_index"):  # e.g. 'sample_index<TAB>sample_id': label is the second column
            col = 1
            assert [int(l[0]) for l in ls[1:]] == list(range(n)), fn
        ls = ls[1:]
    assert len(ls) == n, (fn, len(ls), n)
    return [l[col] for l in ls], ls


R, _ = labels(ri, M.shape[0]); C, _ = labels(ci, M.shape[1])
print("shape", M.shape, "type", type(M).__name__)
with gzip.open(out, "wt", compresslevel=6) as fo:
    if mode == "wide":
        fo.write("\t".join(["row"] + C) + "\n")
        for i in range(M.shape[0]):
            row = M[i].toarray().ravel() if hasattr(M, "toarray") else np.asarray(M[i]).ravel()
            fo.write(R[i] + "\t" + "\t".join("%.10g" % x for x in row) + "\n")
    else:
        fo.write(f"row\tcolumn\t{val}\n")
        Mc = M.tocoo() if hasattr(M, "tocoo") else None
        if Mc is not None:
            for i, j, x in sorted(zip(Mc.row, Mc.col, Mc.data)):
                if x:
                    fo.write(f"{R[i]}\t{C[j]}\t{x:.10g}\n")
        else:
            for i, j in zip(*np.nonzero(M)):
                fo.write(f"{R[i]}\t{C[j]}\t{M[i, j]:.10g}\n")
print("wrote", out)

#!/usr/bin/env bash
# Create an UNPUBLISHED Zenodo draft of the genome archive (v1.1.0) and upload every file listed in FILES.tsv.
# Extends ../zenodo-mag-v1.0.0/upload_to_zenodo.sh: same API calls, but the file list comes from FILES.tsv,
# files are taken from two folders (the v1.0.0 staging set on /project and the v1.1.0 additions on scratch),
# and every file is checked against the SHA-256 in FILES.tsv before anything is sent.
#
# Usage (Shaheen login node, which has internet access):
#   ZENODO_TOKEN=<token with deposit:write> bash upload_genome_archive.sh --yes-deposit \
#       --base <folder of the v1.0.0 staging set> --extra <folder of the v1.1.0 additions>
#   (the two folders on Shaheen are named in CHECKLIST.md)
# Without --yes-deposit it only verifies the files (dry run) and sends nothing.
# Nothing is published: review and publish the draft at https://zenodo.org/deposit by hand.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=
extra=
go=0
while (($#)); do
    case "$1" in
        --yes-deposit) go=1 ;;
        --base) base=$2; shift ;;
        --extra) extra=$2; shift ;;
        *) echo "unknown argument $1" >&2; exit 64 ;;
    esac
    shift
done
[[ -d "$base" && -d "$extra" ]] || { echo "give --base and --extra folders (see CHECKLIST.md)" >&2; exit 64; }
api=${ZENODO_API:-https://zenodo.org/api}

# 1. locate and verify every file (column 1 path in deposit, 3 sha256, 9 source folder: base|extra)
manifest=$(mktemp); trap 'rm -f "$manifest"' EXIT
fail=0
while IFS=$'\t' read -r path bytes sha desc lic product companions status source; do
    [[ "$path" == path ]] && continue
    case "$source" in base) f="$base/$path" ;; extra) f="$extra/$path" ;; *) echo "bad source $source for $path" >&2; exit 65 ;; esac
    if [[ ! -s "$f" ]]; then echo "MISSING $f" >&2; fail=1; continue; fi
    if [[ "$sha" == pending ]]; then echo "NO CHECKSUM YET $path" >&2; fail=1; continue; fi
    got=$(sha256sum "$f" | cut -d' ' -f1)
    if [[ "$got" != "$sha" ]]; then echo "CHECKSUM MISMATCH $path" >&2; fail=1; continue; fi
    printf '%s\t%s\n' "$path" "$f" >> "$manifest"
done < "$here/FILES.tsv"
((fail == 0)) || { echo "verification failed; nothing uploaded" >&2; exit 1; }
echo "verified $(wc -l < "$manifest") files"

if ((go == 0)); then
    echo "dry run: add --yes-deposit (and set ZENODO_TOKEN) to create the draft and upload"
    exit 0
fi
: "${ZENODO_TOKEN:?set ZENODO_TOKEN to a token with deposit:write (read from the environment only)}"

# 2. draft with reserved DOI, then upload into its bucket (no publish call)
draft=$(curl -fsS -H "Authorization: Bearer $ZENODO_TOKEN" -H "Content-Type: application/json" \
    -X POST "$api/deposit/depositions" --data @"$here/zenodo_metadata.json")
bucket=$(printf '%s' "$draft" | python3 -c 'import json,sys; print(json.load(sys.stdin)["links"]["bucket"])')
printf '%s' "$draft" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("draft", d["id"], "reserved DOI", d["metadata"]["prereserve_doi"]["doi"])'
while IFS=$'\t' read -r path f; do
    echo "uploading $path"
    curl -fsS -H "Authorization: Bearer $ZENODO_TOKEN" --upload-file "$f" "$bucket/$path" > /dev/null
done < "$manifest"
echo "uploaded; review and publish the draft at https://zenodo.org/deposit"

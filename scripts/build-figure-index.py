#!/usr/bin/env python3
"""Build the figure-image index: DOI (and folder slug) -> paper folder with figures.

The figure images live on the literature share, one folder per paper:

    <share>/literature_external/papers/RAG_corpus/upserted_library/
        <slug>/doi.txt
        <slug>/ocr_latest            (Mac "XSym" link file -> ocr_YYMMDD)
        <slug>/ocr_YYMMDD/figure_001/figure.png

The Qdrant figure points carry `doi` / `doc_uid` and `figure_id` but no path,
so the MCP server needs this index to return an image path for each hit.
Re-run after every corpus update, then copy the JSON to the server's /data.

Usage:
    python scripts/build-figure-index.py <upserted_library dir> [out.json]
    e.g. python scripts/build-figure-index.py X:/literature_external/papers/RAG_corpus/upserted_library figure_index.json
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

# Path of upserted_library relative to the share root (WW1/public). Clients
# prepend their own mount point (X:\ on Windows, /Volumes/WW1/public on Mac).
REL_ROOT = "literature_external/papers/RAG_corpus/upserted_library"


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def _ocr_dir(folder: str) -> str:
    """Resolve ocr_latest (Mac XSym link file or real symlink) to the ocr_* dir name."""
    link = os.path.join(folder, "ocr_latest")
    if os.path.islink(link):
        return os.path.basename(os.readlink(link))
    text = _read(link)
    if text.startswith("XSym"):
        # XSym\n<len>\n<md5>\n<target>\n<padding>
        lines = text.split("\n")
        if len(lines) > 3 and lines[3].strip().startswith("ocr_"):
            return lines[3].strip()
    # Fallback: newest ocr_* directory (names are ocr_YYMMDD)
    try:
        cands = sorted(e.name for e in os.scandir(folder)
                       if e.is_dir() and e.name.startswith("ocr_"))
    except OSError:
        return ""
    return cands[-1] if cands else ""


def _scan(root: str, slug: str):
    folder = os.path.join(root, slug)
    ocr = _ocr_dir(folder)
    if not ocr:
        return None
    doi = _read(os.path.join(folder, "doi.txt")).strip().lower()
    return slug, ocr, doi


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    root = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "figure_index.json"

    slugs = [e.name for e in os.scandir(root) if e.is_dir()]
    print(f"{len(slugs)} paper folders", flush=True)

    by_slug, by_doi = {}, {}
    with ThreadPoolExecutor(max_workers=32) as pool:
        for i, res in enumerate(pool.map(lambda s: _scan(root, s), slugs), 1):
            if res:
                slug, ocr, doi = res
                by_slug[slug] = ocr
                # Same DOI in several folders (e.g. "<slug>_2"): keep the newest OCR run.
                if doi and (doi not in by_doi or ocr > by_slug[by_doi[doi]]):
                    by_doi[doi] = slug
            if i % 5000 == 0:
                print(f"  {i}/{len(slugs)}", flush=True)

    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"rel_root": REL_ROOT, "by_slug": by_slug, "by_doi": by_doi}, fh,
                  ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {out}: {len(by_slug)} folders with figures dir, {len(by_doi)} DOIs", flush=True)


if __name__ == "__main__":
    main()

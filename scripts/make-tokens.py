#!/usr/bin/env python3
"""Add (or top up) a per-user API token in the member list.

Reads a CSV that has at least a "Name" column (the faculty export
DisplayName,Name works as-is), or an Excel workbook with one tab per group
(WW1, WW2, WW3, ...) each with a "Name" column, and ensures every row has a
random, unguessable value in a "Token" column. Existing tokens are LEFT
UNTOUCHED, so you can re-run this after adding new people without invalidating
anyone.

    python3 scripts/make-tokens.py [path/to/members.csv | members.xlsx]

Default path: Mitglieder_detail.csv (in the repo root).

The resulting file is your MASTER KEY LIST — keep it secret (it is git-ignored),
hand each person only their own token, and point the server at it with
MCP_AUTH_TOKENS_FILE (see docs/10).
"""
import csv
import os
import secrets
import sys
import tempfile


def _fill_xlsx(path: str) -> int:
    """Excel variant: fill blank Token cells on every tab, keep everything else."""
    import io
    import openpyxl

    # Load from memory: on Windows an open handle would block the os.replace below.
    with open(path, "rb") as fh:
        wb = openpyxl.load_workbook(io.BytesIO(fh.read()))
    added = kept = 0
    for ws in wb.worksheets:
        header = [str(c.value or "").strip().lower() for c in ws[1]]
        if "name" not in header:
            print(f"skip tab {ws.title!r}: no 'Name' column")
            continue
        if "token" not in header:
            ws.cell(row=1, column=len(header) + 1, value="Token")
            header.append("token")
        name_col, tok_col = header.index("name") + 1, header.index("token") + 1
        for r in range(2, ws.max_row + 1):
            if not str(ws.cell(r, name_col).value or "").strip():
                continue
            cell = ws.cell(r, tok_col)
            if str(cell.value or "").strip():
                kept += 1
            else:
                cell.value = secrets.token_hex(24)  # 48 hex chars, ~192 bits
                added += 1
            cell.number_format = "@"  # text: Excel must never turn a token into a number

    # Render in memory and write the bytes ourselves (same atomic pattern as the
    # CSV path); on Windows, replacing a file openpyxl saved directly was denied.
    buf = io.BytesIO()
    wb.save(buf)
    d = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".tokens-", suffix=".xlsx", dir=d)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(buf.getvalue())
        os.replace(tmp, path)
    except BaseException:
        os.path.exists(tmp) and os.remove(tmp)
        raise

    print(f"{path}: added {added} new token(s), kept {kept} existing.")
    print("This file is a secret key list — do not share it whole or commit it.")
    return 0


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "Mitglieder_detail.csv"
    if not os.path.isfile(path):
        print(f"error: file not found: {path}", file=sys.stderr)
        return 1
    with open(path, "rb") as fh:
        is_xlsx = fh.read(2) == b"PK"  # .xlsx is a zip archive
    if is_xlsx:  # outside the with: Windows can't replace a file that is still open
        return _fill_xlsx(path)

    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        rows = list(reader)
    if not rows:
        print("error: file is empty", file=sys.stderr)
        return 1

    header = rows[0]
    lowered = [h.strip().lower() for h in header]
    if "name" not in lowered:
        print("error: no 'Name' column found in the header", file=sys.stderr)
        return 1

    # Find or create the Token column.
    if "token" in lowered:
        tok_idx = lowered.index("token")
    else:
        tok_idx = len(header)
        header.append("Token")

    added = kept = 0
    out = [header]
    for row in rows[1:]:
        if not any(cell.strip() for cell in row):
            continue  # skip blank lines
        # pad short rows so the token slot exists
        while len(row) <= tok_idx:
            row.append("")
        if row[tok_idx].strip():
            kept += 1
        else:
            row[tok_idx] = secrets.token_hex(24)  # 48 hex chars, ~192 bits
            added += 1
        out.append(row)

    # Atomic write next to the original so a crash can't corrupt the list.
    d = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".tokens-", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerows(out)
        os.replace(tmp, path)
    except BaseException:
        os.path.exists(tmp) and os.remove(tmp)
        raise

    try:  # best-effort tighten permissions (POSIX only)
        os.chmod(path, 0o600)
    except OSError:
        pass

    print(f"{path}: added {added} new token(s), kept {kept} existing.")
    print("This file is a secret key list — do not share it whole or commit it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

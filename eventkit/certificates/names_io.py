"""Reading people from .txt, .csv or .xlsx files."""

import csv
import datetime


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, (datetime.datetime, datetime.date)):
        return "%s %d, %d" % (v.strftime("%B"), v.day, v.year)
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def read_table(path):
    """-> list of rows (each a list of strings). Fully empty rows are dropped.
    .txt: one row per line (split on tabs); .csv: csv rows; .xlsx: first sheet."""
    p = path.lower()
    if p.endswith(".xlsx"):
        import openpyxl  # optional dependency
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            rows = [[_cell(c) for c in r] for r in wb.active.iter_rows(values_only=True)]
        finally:
            wb.close()
    else:
        with open(path, encoding="utf-8-sig", newline="") as f:
            if p.endswith(".csv"):
                rows = [[c.strip() for c in r] for r in csv.reader(f)]
            else:
                rows = [[c.strip() for c in ln.rstrip("\r\n").split("\t")] for ln in f]
    rows = [r for r in rows if any(c for c in r)]
    for r in rows:  # trim trailing empty cells
        while r and not r[-1]:
            r.pop()
    return rows


def read_names(path):
    """First column only (kept for simple callers/tests)."""
    return [r[0] for r in read_table(path) if r and r[0]]

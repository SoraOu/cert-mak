"""People (the recipients): one row per certificate, optionally overriding
certificate details (training title, dates, venue, 'given' line...) per person.

A certificate's people are stored as
    {"visible": [column keys shown in the table],
     "rows": [{"name": "Ana Reyes", "dates": "Dec 1, 2026", ...}, ...]}
Row dicts only hold non-empty values; a missing value means "use the
certificate's own value".
"""

import re

GIVEN_COLUMNS = (("given_day", "Given: day"),
                 ("given_month_year", "Given: month, year"),
                 ("given_place", "Given: place"))

NAME_HEADERS = {"name", "fullname", "participant", "participantname", "nameofparticipant",
                "awardee", "recipient", "attendee", "pangalan"}


def available_columns(cert):
    """[(key, label)] of everything a person can override for this certificate."""
    return [(f["key"], f["label"]) for f in cert["fields"]] + list(GIVEN_COLUMNS)


def empty():
    return {"visible": [], "rows": []}


def from_text(text):
    """Old-style plain list (one name per line) -> people."""
    return {"visible": [], "rows": [{"name": ln.strip()} for ln in str(text).splitlines() if ln.strip()]}


def persons(people, cert):
    """-> [(name, extras)]; rows without a name are skipped, extras keep only known, non-empty keys."""
    keys = {k for k, _ in available_columns(cert)}
    out = []
    for r in people.get("rows", []):
        name = str(r.get("name") or "").strip()
        if name:
            out.append((name, {k: str(v).strip() for k, v in r.items() if k in keys and str(v).strip()}))
    return out


# ------------------------------------------------------------ importing
def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _lookup(cert):
    out = {}
    for key, label in available_columns(cert):
        out[norm(key)] = key
        out[norm(label)] = key
    return out


def guess_header(rows, cert):
    """Does the first row look like column headings we recognise?"""
    if not rows:
        return False
    look = _lookup(cert)
    return any(norm(c) in NAME_HEADERS or norm(c) in look for c in rows[0] if str(c).strip())


def guess_mapping(cells, cert):
    """Header cells (or [''] * n) -> list of 'name' | field key | None, one per file column."""
    look = _lookup(cert)
    mapping, used, have_name = [], set(), False
    for c in cells:
        n = norm(c)
        m = None
        if n in NAME_HEADERS and not have_name:
            m, have_name = "name", True
        elif n in look and look[n] not in used:
            m = look[n]
            used.add(m)
        mapping.append(m)
    if not have_name and mapping:
        for i, m in enumerate(mapping):
            if m is None:
                mapping[i] = "name"
                break
        else:
            mapping[0] = "name"
    return mapping


def rows_to_people(rows, mapping, header):
    """File rows + column mapping -> list of row dicts (people rows)."""
    out = []
    for r in rows[1 if header else 0:]:
        d = {}
        for i, m in enumerate(mapping):
            if m and i < len(r):
                v = str(r[i]).strip()
                if v:
                    d[m] = v
        if d.get("name"):
            out.append(d)
    return out

"""Load/save the user's certificate edits, names and UI preferences (JSON)."""

import copy
import json
import os

from .. import paths
from . import people as P
from .defaults import CERT_TYPES, UI_KEYS
from .engine.text import normalize_text_boxes


def merge_fields(default_fields, saved_fields):
    """Keep the code's field list/labels; take saved values by key."""
    saved = {f.get("key"): f.get("value", "") for f in saved_fields or []}
    out = copy.deepcopy(default_fields)
    for f in out:
        if f["key"] in saved:
            f["value"] = saved[f["key"]]
    return out


def _read():
    for p in (paths.settings_file(), paths.legacy_settings_file()):  # legacy = old script's file
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                continue
    return {}


def load_settings():
    """-> (certs, people_by_cert, active_name, ui_prefs)"""
    certs = {n: copy.deepcopy(c) for n, c in CERT_TYPES.items()}
    people = {n: P.empty() for n in certs}
    first = next(iter(CERT_TYPES))
    active = first
    saved = _read()

    if "certs" in saved:
        for n, d in saved["certs"].items():
            if not isinstance(d, dict):
                continue
            if n in CERT_TYPES:
                c = certs[n]
            else:
                base = d.get("base") if d.get("base") in CERT_TYPES else first
                c = copy.deepcopy(CERT_TYPES[base])
                c["base"] = base
                certs[n] = c
                people.setdefault(n, P.empty())
            for k in UI_KEYS:
                if k not in d:
                    continue
                if k == "fields":
                    c["fields"] = merge_fields(c["fields"], d["fields"])
                elif k == "text_boxes":
                    c["text_boxes"] = normalize_text_boxes(d["text_boxes"])
                else:
                    c[k] = d[k]
        if saved.get("active") in certs:
            active = saved["active"]
    elif "cfg" in saved:  # the very first single-certificate version
        old, c = saved["cfg"], certs[first]
        for f in c["fields"]:
            if f["key"] in old:
                f["value"] = old[f["key"]]
        for k in ("given_day", "given_month_year", "given_place", "signatories"):
            if k in old:
                c[k] = old[k]
        people[first] = P.from_text(saved.get("names", ""))

    if isinstance(saved.get("people"), dict):  # current format
        for n, d in saved["people"].items():
            if n in certs and isinstance(d, dict):
                people[n] = {"visible": [v for v in d.get("visible", []) if isinstance(v, str)],
                             "rows": [r for r in d.get("rows", []) if isinstance(r, dict)]}
    elif isinstance(saved.get("names"), dict):  # v2/v3: one plain text list per certificate
        for n, v in saved["names"].items():
            if n in certs and isinstance(v, str):
                people[n] = P.from_text(v)

    for c in certs.values():
        c.setdefault("text_boxes", [])
    for c in certs.values():  # always offer 3 signatory rows
        sigs = [dict(name=s.get("name", ""), title=s.get("title", "")) for s in c["signatories"]]
        while len(sigs) < 3:
            sigs.append({"name": "", "title": ""})
        c["signatories"] = sigs

    ui = {"dark": False, "last_dir": ""}
    if isinstance(saved.get("ui"), dict):
        ui.update(saved["ui"])
    return certs, people, active, ui


def save_settings(certs, people, active, ui):
    out = {"version": 4, "active": active, "certs": {}, "people": people, "ui": ui}
    for n, c in certs.items():
        d = {k: c[k] for k in UI_KEYS if k in c}
        if n not in CERT_TYPES:
            d["base"] = c.get("base", next(iter(CERT_TYPES)))
        out["certs"][n] = d
    tmp = paths.settings_file() + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, ensure_ascii=False)
        os.replace(tmp, paths.settings_file())  # atomic: never leaves a half-written file
    except OSError:
        pass

"""Font discovery and text measuring."""

import glob
import os

from ... import paths
from .pdf import fitz

STYLE_WORDS = ("bold", "italic", "oblique", "semi", "extra", "black", "thin", "light", "medium")

_state = {}
_font_cache = {}


def _norm(path):
    return os.path.basename(path).lower().replace(" ", "").replace("-", "").replace("_", "")


def find_font(include, exclude=()):
    """Find a .ttf/.otf by name fragments in the fonts folders."""
    for d in paths.search_dirs("fonts"):
        for f in sorted(glob.glob(os.path.join(d, "*"))):
            n = _norm(f)
            if n.endswith((".ttf", ".otf")) and all(i in n for i in include) \
                    and not any(x in n for x in exclude):
                return f
    return None


def discover():
    """(Re)scan for the default fonts. A 'face' is (alias, file_or_None);
    None means a built-in PDF font is used instead."""
    body = find_font(["helveticaworld"], STYLE_WORDS)
    body_bold = find_font(["helveticaworld", "bold"], ("italic", "oblique", "semi", "extra", "black"))
    mbold = find_font(["montserrat", "bold"], ("semi", "extra", "italic", "black"))
    mreg = find_font(["montserrat", "regular"]) or find_font(["montserrat"], STYLE_WORDS)
    name = find_font(["alexbrush"])
    _state["name_path"] = name
    _state["body"] = ("hworld", body) if body else ("helv", None)
    _state["body_bold"] = ("hworldb", body_bold) if body_bold else ("hebo", None)
    _state["sig_name"] = ("montb", mbold) if mbold else ("hebo", None)
    _state["sig_title"] = ("montr", mreg) if mreg else ("helv", None)
    missing = []
    if not name:
        missing.append("Alex Brush")
    if not body:
        missing.append("Helvetica World")
    if not body_bold:
        missing.append("Helvetica World Bold")
    if not mbold:
        missing.append("Montserrat Bold")
    if not mreg:
        missing.append("Montserrat Regular")
    _state["missing"] = missing


def get(key):
    return _state[key]


def missing_fonts():
    return list(_state["missing"])


def name_face(cert):
    p = paths.resolve_file(cert.get("name_font"), "fonts") or _state["name_path"]
    return ("namefont", p) if p else ("tiit", None)  # built-in Times Italic fallback


def cert_faces(cert):
    """-> (body_face, bold_face) honoring the certificate's font choices."""
    bp = paths.resolve_file(cert.get("body_font"), "fonts")
    bbp = paths.resolve_file(cert.get("body_bold_font"), "fonts")
    body = ("bodyf", bp) if bp else _state["body"]
    if bbp:
        bold = ("bodyfb", bbp)
    elif bp:
        bold = ("hebo", None)  # custom body font without a bold file -> built-in Helvetica Bold
    else:
        bold = _state["body_bold"]
    return body, bold


def list_fonts():
    out = set()
    for d in paths.search_dirs("fonts"):
        for f in glob.glob(os.path.join(d, "*")):
            if f.lower().endswith((".ttf", ".otf")):
                out.add(os.path.basename(f))
    return sorted(out, key=str.lower)


def tlen(text, face, size):
    alias, path = face
    if path:
        if path not in _font_cache:
            _font_cache[path] = fitz.Font(fontfile=path)
        return _font_cache[path].text_length(text, fontsize=size)
    return fitz.get_text_length(text, fontname=alias, fontsize=size)


discover()

"""Text helpers: colors, body template filling, word wrapping with **bold** runs."""

import re

from .fonts import tlen


def rgb(hexstr):
    h = str(hexstr).strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    try:
        if len(h) != 6:
            raise ValueError
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return (0, 0, 0)


def valid_hex(s):
    return bool(re.fullmatch(r"#?[0-9a-fA-F]{6}", str(s).strip()))


def normalize_hex(s):
    s = str(s).strip()
    return (s if s.startswith("#") else "#" + s).upper()


def fill_body(cert):
    vals = {f["key"]: f["value"].strip() for f in cert["fields"]}
    return re.sub(r"\{(\w+)\}", lambda m: vals.get(m.group(1), m.group(0)), cert["body"].strip())


def ordinal_suffix(n):
    n = int(n)
    if 10 <= n % 100 <= 20:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def parse_words(text):
    """'a **b** c' -> [[('a', False)], [('b', True)], [('c', False)]]  (punctuation stays attached)"""
    runs = [(p, i % 2 == 1) for i, p in enumerate(text.split("**")) if p]
    words = [[]]
    for t, b in runs:
        for piece in re.split(r"(\s+)", t):
            if not piece:
                continue
            if piece.isspace():
                if words[-1]:
                    words.append([])
            else:
                words[-1].append((piece, b))
    return [w for w in words if w]


def wrap_runs(text, face, bold_face, size, max_w):
    """-> (lines, space_width); a line is (list_of_words, width)."""
    space = tlen(" ", face, size)

    def wlen(w):
        return sum(tlen(t, bold_face if b else face, size) for t, b in w)

    lines, cur, cur_w = [], [], 0.0
    for w in parse_words(text):
        ww = wlen(w)
        if cur and cur_w + space + ww > max_w:
            lines.append((cur, cur_w))
            cur, cur_w = [w], ww
        else:
            cur_w = ww if not cur else cur_w + space + ww
            cur.append(w)
    if cur:
        lines.append((cur, cur_w))
    return lines, space


GIVEN_KEYS = ("given_day", "given_month_year", "given_place")


def apply_overrides(cert, extras):
    """Certificate for one person: their non-empty values replace the certificate's own."""
    if not extras:
        return cert
    c = dict(cert)
    if any(f["key"] in extras for f in cert["fields"]):
        c["fields"] = [dict(f, value=extras.get(f["key"], f["value"])) for f in cert["fields"]]
    for k in GIVEN_KEYS:
        if extras.get(k):
            c[k] = extras[k]
    return c

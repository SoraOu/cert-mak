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

# ------------------------------------------------------------ text boxes
ALIGNS = ("center", "left", "right")
TEXT_BOX_LINE_SPACING = 1.45   # line height = font size x this


def new_text_box(cert, **kw):
    """A fresh box: centered on the certificate, body-sized, body-colored."""
    box = {"text": "New text", "x": float(cert.get("center_x", 421.0)), "y": 120.0,
           "width": float(cert.get("body_max_width", 520)), "size": float(cert.get("body_size", 12.5)),
           "align": "center", "color": ""}
    box.update(kw)
    return normalize_text_box(box)


def normalize_text_box(d):
    """Saved/edited box -> clean dict (bad or missing values get safe defaults).

    x is the anchor for the alignment (left edge, center or right edge), y is the
    baseline of the first line, width is where lines wrap. color "" = body color."""
    d = d if isinstance(d, dict) else {}

    def num(key, default, lo, hi):
        try:
            v = float(d.get(key, default))
        except (TypeError, ValueError):
            v = default
        return min(max(v, lo), hi)

    color = str(d.get("color") or "").strip()
    return {"text": str(d.get("text", "")),
            "x": num("x", 421.0, 0, 5000), "y": num("y", 120.0, 0, 5000),
            "width": num("width", 520.0, 20, 5000), "size": num("size", 12.5, 4, 200),
            "align": d.get("align") if d.get("align") in ALIGNS else "center",
            "color": normalize_hex(color) if valid_hex(color) else ""}


def normalize_text_boxes(boxes):
    return [normalize_text_box(b) for b in boxes] if isinstance(boxes, list) else []


def fill_placeholders(text, cert, name=""):
    """{field_key} -> the certificate's (or person's) value, {name} -> the person's name.
    Unknown {words} are left as typed."""
    vals = {f["key"]: f["value"].strip() for f in cert["fields"]}
    vals["name"] = name
    return re.sub(r"\{(\w+)\}", lambda m: vals.get(m.group(1), m.group(0)), text)


def layout_text_box(box, cert, name, face, bold_face):
    """-> (lines, space, line_height); lines are (words, width) like wrap_runs, or
    None for a blank line. Each typed line break starts a new paragraph line."""
    size = box["size"]
    lines = []
    for para in fill_placeholders(box["text"], cert, name).split("\n"):
        if not para.strip():
            lines.append(None)
            continue
        wrapped, _ = wrap_runs(para, face, bold_face, size, box["width"])
        lines.extend(wrapped)
    while lines and lines[-1] is None:      # trailing blank lines draw nothing
        lines.pop()
    return lines, tlen(" ", face, size), size * TEXT_BOX_LINE_SPACING


def line_start_x(box, width):
    """Left x of a line of `width` points, honoring the box alignment."""
    if box["align"] == "left":
        return box["x"]
    if box["align"] == "right":
        return box["x"] - width
    return box["x"] - width / 2


def text_box_bounds(box, n_lines, line_height):
    """(left, top, width, height) of the area a box covers, in points (for the preview guide)."""
    left = line_start_x(box, box["width"])
    top = box["y"] - box["size"]
    height = box["size"] * 1.25 + max(n_lines - 1, 0) * line_height
    return left, top, box["width"], height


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

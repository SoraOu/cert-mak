"""Certificate rendering: draws one page per person onto the template PDF."""

import os
import re

from . import fonts as F
from .pdf import fitz
from .text import (apply_overrides, fill_body, layout_text_box, line_start_x, normalize_text_boxes,
                   ordinal_suffix, rgb, text_box_bounds, wrap_runs)


class Cancelled(Exception):
    """Raised inside an export when the user pressed Cancel."""


# ---------------------------------------------------------------- drawing
def draw_runs_line(page, cx, y, words, total, space, face, bold_face, size, color):
    draw_runs_at(page, cx - total / 2, y, words, space, face, bold_face, size, color)


def draw_runs_at(page, x, y, words, space, face, bold_face, size, color):
    """Draw one wrapped line (words with **bold** runs) starting at x."""
    for i, w in enumerate(words):
        if i:
            x += space
        for t, b in w:
            f = bold_face if b else face
            page.insert_text((x, y), t, fontname=f[0], fontsize=size, color=color)
            x += F.tlen(t, f, size)


def draw_centered(page, cx, y, text, font, size, color):
    w = F.tlen(text, font, size)
    page.insert_text((cx - w / 2, y), text, fontname=font[0], fontsize=size, color=color)


def draw_given_line(page, cx, y, cert, face, bold_face):
    day = str(cert["given_day"]).strip()
    suf = ordinal_suffix(day) if day.isdigit() else ""
    color = rgb(cert["body_color"])
    style = cert.get("given_style", "Regular")
    tail = "%s at %s." % (cert["given_month_year"], cert["given_place"])

    def build(sz):
        sup, rise = sz * 0.6, sz * 0.35
        if style == "Bold details":  # "Given this" and "of" stay regular
            return [("Given this ", sz, 0, False), (day, sz, 0, True), (suf, sup, rise, True),
                    (" day", sz, 0, True), (" of ", sz, 0, False), (tail, sz, 0, True)]
        bold = style == "Bold"
        return [("Given this " + day, sz, 0, bold), (suf, sup, rise, bold),
                (" day of " + tail, sz, 0, bold)]

    def f(bold):
        return bold_face if bold else face

    size = cert["body_size"]
    parts = build(size)
    total = sum(F.tlen(t, f(b), s) for t, s, _, b in parts)
    while total > cert["body_max_width"] and size > 8:  # shrink long lines to fit
        size -= 0.5
        parts = build(size)
        total = sum(F.tlen(t, f(b), s) for t, s, _, b in parts)
    x = cx - total / 2
    for t, s, rise, b in parts:
        if t:
            page.insert_text((x, y - rise), t, fontname=f(b)[0], fontsize=s, color=color)
            x += F.tlen(t, f(b), s)


def draw_sig_line(page, cx, y, half, color, style, width):
    x1, x2 = cx - half, cx + half
    r = max(width * 1.8, 2.2)  # end-marker size
    if style == "Fade ends":
        n = 28
        seg = (x2 - x1) / n
        for i in range(n):
            t = min(1.0, (min(i, n - 1 - i) + 1) / (n * 0.4))
            page.draw_line((x1 + i * seg, y), (x1 + (i + 1) * seg + 0.6, y), color=color, width=width,
                           stroke_opacity=0.2 + 0.8 * t)
        return
    if style == "Double line":
        off = width * 1.2
        for dy in (-off, off):
            page.draw_line((x1, y + dy), (x2, y + dy), color=color, width=width * 0.55)
        return
    page.draw_line((x1, y), (x2, y), color=color, width=width)
    for x in (x1, x2):
        if style == "Dots":
            page.draw_circle((x, y), r, color=color, fill=color, width=0)
        elif style == "Diamonds":
            d = r * 1.5
            page.draw_polyline([(x - d, y), (x, y - d), (x + d, y), (x, y + d)], color=color,
                               fill=color, width=0, closePath=True)
        elif style == "End bars":
            page.draw_line((x, y - r * 1.8), (x, y + r * 1.8), color=color, width=width)


def draw_signatory(page, cx, line_y, sig, cert):
    name_face, title_face = F.get("sig_name"), F.get("sig_title")
    draw_sig_line(page, cx, line_y, cert["sig_line_half"], rgb(cert["sig_line_color"]),
                  cert.get("sig_style", "Plain"), cert.get("sig_width", 2.2))
    color = rgb(cert["body_color"])
    name, title = sig["name"].strip(), sig["title"].strip()
    size = cert["sig_name_size"]
    while F.tlen(name, name_face, size) > cert["sig_max_width"] and size > 6:
        size -= 0.5
    draw_centered(page, cx, line_y + 15, name, name_face, size, color)
    tsize = cert["sig_title_size"]
    while F.tlen(title, title_face, tsize) > cert["sig_max_width"] and tsize > 4:
        tsize -= 0.3
    draw_centered(page, cx, line_y + cert["sig_title_dy"], title, title_face, tsize, color)


def draw_text_box(page, box, cert, name, face, bold_face):
    """An extra text box: wrapped lines from its baseline down, aligned on box['x']."""
    color = rgb(box["color"] or cert["body_color"])
    lines, space, line_height = layout_text_box(box, cert, name, face, bold_face)
    y = box["y"]
    for line in lines:
        if line is not None:
            words, total = line
            draw_runs_at(page, line_start_x(box, total), y, words, space, face, bold_face, box["size"], color)
        y += line_height


# ------------------------------------------------------------------- pages
def fit_name(name, cert):
    """-> (font_size, fits). The name shrinks (down to 20pt) until it fits name_max_width."""
    face = F.name_face(cert)
    size = cert["name_size"]
    w = F.tlen(name, face, size)
    while w > cert["name_max_width"] and size > 20:
        size -= 1
        w = F.tlen(name, face, size)
    return size, w <= cert["name_max_width"]


def split_person(p):
    """A person is either a plain name or (name, {field_key: value, ...})."""
    return (p, {}) if isinstance(p, str) else (p[0], p[1] or {})


def render_page(doc, template, person, cert):
    """Append one finished certificate page to `doc`."""
    name, extras = split_person(person)
    cert = apply_overrides(cert, extras)
    src = fitz.open(template)
    try:
        page = src[0]
        nface = F.name_face(cert)
        body_face, bold_face = F.cert_faces(cert)
        for alias, path in (nface, body_face, bold_face, F.get("sig_name"), F.get("sig_title")):
            if path:
                page.insert_font(fontname=alias, fontfile=path)

        # name
        size, _ = fit_name(name, cert)
        w = F.tlen(name, nface, size)
        page.insert_text((cert["name_x"] - w / 2, cert["name_y"]), name, fontname=nface[0],
                         fontsize=size, color=rgb(cert["name_color"]))

        # body
        cx = cert["center_x"]
        body_color = rgb(cert["body_color"])
        y = cert["body_first_baseline"]
        lines, space = wrap_runs(fill_body(cert), body_face, bold_face, cert["body_size"],
                                 cert["body_max_width"])
        for words, total in lines:
            draw_runs_line(page, cx, y, words, total, space, body_face, bold_face,
                           cert["body_size"], body_color)
            y += cert["body_line_height"]
        draw_given_line(page, cx, max(cert["given_min"], y + cert["given_gap"]), cert, body_face, bold_face)

        # extra text boxes (second paragraph, labels, ...)
        for box in normalize_text_boxes(cert.get("text_boxes")):
            if box["text"].strip():
                draw_text_box(page, box, cert, name, body_face, bold_face)

        # signatories
        sigs = [g for g in cert["signatories"] if g["name"].strip()]
        for (sx, ly), sig in zip(cert["sig_layouts"].get(len(sigs), []), sigs):
            draw_signatory(page, sx, ly, sig, cert)

        doc.insert_pdf(src, from_page=0, to_page=0)
    finally:
        src.close()


# ------------------------------------------------------------------ outputs
def _check(cancelled):
    if cancelled and cancelled():
        raise Cancelled()


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def build_pdf(people, cert, template, out_path, progress=None, cancelled=None):
    """One combined PDF, one page per person. Written to a temp file first, so a
    cancel or error never leaves a half-written or clobbered file behind."""
    doc = fitz.open()
    tmp = out_path + ".part"
    try:
        for i, p in enumerate(people, 1):
            _check(cancelled)
            render_page(doc, template, p, cert)
            if progress:
                progress(i, len(people))
        _check(cancelled)
        doc.save(tmp)
        doc.close()
        os.replace(tmp, out_path)
    except BaseException:
        _remove(tmp)
        raise
    finally:
        if not doc.is_closed:
            doc.close()


def safe_filename(name):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name).strip(" .")
    return s or "certificate"


def plan_individual(people, out_dir, conflict="overwrite"):
    """-> [(person, final_path)]. People with the same name get 'Name (2).pdf', 'Name (3).pdf'...
    With conflict='rename' names already present in `out_dir` are avoided too."""
    used, plan = set(), []
    for p in people:
        base = safe_filename(split_person(p)[0])
        fname, k = base, 2
        while True:
            path = os.path.join(out_dir, fname + ".pdf")
            if fname.lower() not in used and not (conflict == "rename" and os.path.exists(path)):
                break
            fname = "%s (%d)" % (base, k)
            k += 1
        used.add(fname.lower())
        plan.append((p, path))
    return plan


def existing_conflicts(people, out_dir):
    """File names an individual export would overwrite."""
    return [os.path.basename(path) for _, path in plan_individual(people, out_dir) if os.path.exists(path)]


def build_individual(people, cert, template, out_dir, progress=None, cancelled=None, conflict="overwrite"):
    """One PDF per person in `out_dir`. Everything is rendered to temp files first and only
    moved into place once all succeed, so cancelling leaves the folder untouched.
    conflict: 'overwrite' replaces existing files, 'rename' keeps them and numbers the new ones.
    Returns the list of files written."""
    os.makedirs(out_dir, exist_ok=True)
    plan = plan_individual(people, out_dir, conflict)
    parts = []
    try:
        for i, (p, path) in enumerate(plan, 1):
            _check(cancelled)
            doc = fitz.open()
            try:
                render_page(doc, template, p, cert)
                tmp = path + ".part"
                parts.append(tmp)
                doc.save(tmp)
            finally:
                doc.close()
            if progress:
                progress(i, len(plan))
        _check(cancelled)
        for tmp, (_, path) in zip(parts, plan):
            os.replace(tmp, path)
    except BaseException:
        for tmp in parts:
            _remove(tmp)
        raise
    return [path for _, path in plan]


def text_box_areas(person, cert):
    """[(x, y, left, top, w, h), ...]: where each text box sits for this person,
    in points (anchor + covered area), for the preview's outlines."""
    name, extras = split_person(person)
    cert = apply_overrides(cert, extras)
    face, bold_face = F.cert_faces(cert)
    out = []
    for box in normalize_text_boxes(cert.get("text_boxes")):
        lines, _space, line_height = layout_text_box(box, cert, name, face, bold_face)
        out.append((box["x"], box["y"]) + text_box_bounds(box, max(len(lines), 1), line_height))
    return out


def render_preview(person, cert, template, scale=2.0):
    """-> (rgb_bytes, px_w, px_h, stride, page_w_pt, page_h_pt) for one certificate."""
    doc = fitz.open()
    try:
        render_page(doc, template, person, cert)
        page = doc[0]
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        return bytes(pix.samples), pix.width, pix.height, pix.stride, page.rect.width, page.rect.height
    finally:
        doc.close()

import json
import os

from eventkit import paths
from eventkit.certificates import settings
from eventkit.certificates.engine import fonts as F
from eventkit.certificates.engine import render as R
from eventkit.certificates.engine.pdf import fitz
from eventkit.certificates.engine.text import (fill_placeholders, layout_text_box, line_start_x, new_text_box,
                                               normalize_text_box, normalize_text_boxes, text_box_bounds)
from conftest import page_texts


def _words(pdf_path):
    """[(x0, y0, x1, y1, word), ...] on the first page."""
    doc = fitz.open(pdf_path)
    try:
        return [(w[0], w[1], w[2], w[3], w[4]) for w in doc[0].get_text("words")]
    finally:
        doc.close()


def _build(tmp_path, template, cert, people=("Ana Cruz",)):
    out = str(tmp_path / "out.pdf")
    R.build_pdf(list(people), cert, template, out)
    return out


def test_normalize_fills_defaults_and_rejects_bad_values():
    b = normalize_text_box({"text": 5, "x": "abc", "size": 999, "align": "diagonal", "color": "red"})
    assert b == {"text": "5", "x": 421.0, "y": 120.0, "width": 520.0, "size": 200.0,
                 "align": "center", "color": ""}
    assert normalize_text_box({"color": "ff0000"})["color"] == "#FF0000"
    assert normalize_text_boxes("nope") == []
    assert normalize_text_boxes([{}, None])[1]["text"] == ""


def test_new_box_follows_certificate(cert):
    b = new_text_box(cert, text="Hi")
    assert (b["x"], b["width"], b["size"], b["text"]) == (cert["center_x"], cert["body_max_width"],
                                                          cert["body_size"], "Hi")


def test_placeholders(cert):
    assert fill_placeholders("{name} - {venue} - {nope}", cert, "Ana") == \
        "Ana - Hinadharan, Mogpog, Marinduque Barangay Hall - {nope}"


def test_layout_wraps_and_keeps_paragraphs(cert):
    face, bold = F.get("body"), F.get("body_bold")
    box = new_text_box(cert, text="word " * 40 + "\n\nSecond paragraph\n\n", width=200, size=10)
    lines, _space, lh = layout_text_box(box, cert, "", face, bold)
    assert lh == 10 * 1.45
    blank = lines.index(None)
    assert blank > 1                                  # first paragraph wrapped to several lines
    assert lines[blank + 1][0] == [[("Second", False)], [("paragraph", False)]]
    assert lines[-1] is not None                      # trailing blank lines dropped
    assert all(w <= 200 + 0.01 for line in lines if line for _, w in [line])


def test_alignment_anchor():
    box = normalize_text_box({"x": 400, "width": 100, "align": "left"})
    assert line_start_x(box, 60) == 400
    assert line_start_x(dict(box, align="right"), 60) == 340
    assert line_start_x(dict(box, align="center"), 60) == 370
    assert text_box_bounds(dict(box, align="center"), 1, 18)[0] == 350


def test_boxes_render_on_the_page(tmp_path, template, cert):
    cert["text_boxes"] = [
        new_text_box(cert, text="Second paragraph for {name} at {venue}.", y=380),
        new_text_box(cert, text="Certificate No. 0042", x=60, y=40, align="left", size=9),
        new_text_box(cert, text="PAGE LABEL", x=800, y=40, align="right", size=9),
        new_text_box(cert, text="   ", y=200),        # blank boxes draw nothing
    ]
    out = _build(tmp_path, template, cert)
    text = page_texts(out)[0]
    assert "Second paragraph for Ana Cruz at Hinadharan" in text
    assert "Certificate No. 0042" in text and "PAGE LABEL" in text
    words = _words(out)
    cert_no = next(w for w in words if w[4] == "Certificate")
    label = next(w for w in words if w[4] == "LABEL")
    assert abs(cert_no[0] - 60) < 1.5                 # left-aligned box starts at x
    assert abs(label[2] - 800) < 1.5                  # right-aligned box ends at x


def test_box_uses_each_persons_values(tmp_path, template, cert):
    cert["text_boxes"] = [new_text_box(cert, text="Held at {venue}", y=380)]
    out = _build(tmp_path, template, cert, people=[("Ana", {"venue": "Boac"}), "Ben"])
    first, second = page_texts(out)
    assert "Held at Boac" in first
    assert "Held at Hinadharan" in second


def test_bold_and_color(tmp_path, template, cert):
    cert["text_boxes"] = [new_text_box(cert, text="plain **strong**", y=380, color="#00FF00")]
    out = _build(tmp_path, template, cert)
    doc = fitz.open(out)
    try:
        spans = [s for b in doc[0].get_text("dict")["blocks"] for line in b.get("lines", [])
                 for s in line["spans"] if s["text"].strip() in ("plain", "strong")]
    finally:
        doc.close()
    assert {s["color"] for s in spans} == {0x00FF00}
    fonts = {s["text"].strip(): s["font"] for s in spans}
    assert fonts["plain"] != fonts["strong"]          # **strong** used the bold face


def test_boxes_saved_and_loaded(tmp_path, monkeypatch, cert):
    f = tmp_path / "settings.json"
    monkeypatch.setattr(paths, "settings_file", lambda: str(f))
    monkeypatch.setattr(paths, "legacy_settings_file", lambda: str(tmp_path / "nope.json"))
    certs, people, active, ui = settings.load_settings()
    assert all(c["text_boxes"] == [] for c in certs.values())   # old settings: no boxes
    certs[active]["text_boxes"] = [new_text_box(cert, text="Label", align="left")]
    settings.save_settings(certs, people, active, ui)
    saved = json.loads(f.read_text(encoding="utf-8"))
    assert saved["certs"][active]["text_boxes"][0]["text"] == "Label"
    saved["certs"][active]["text_boxes"].append({"text": "x", "size": "huge"})  # hand-edited junk
    f.write_text(json.dumps(saved), encoding="utf-8")
    boxes = settings.load_settings()[0][active]["text_boxes"]
    assert [b["text"] for b in boxes] == ["Label", "x"] and boxes[1]["size"] == 12.5
    assert os.path.exists(f)


def test_preview_areas_grow_with_lines(cert):
    cert["text_boxes"] = [new_text_box(cert, text="One line", y=300, size=10),
                          new_text_box(cert, text="a\nb\nc", y=300, size=10)]
    (x1, y1, _l1, top1, w1, h1), (_x, _y, _l, _t, _w, h3) = R.text_box_areas("Ana", cert)
    assert (x1, y1, top1, w1) == (cert["center_x"], 300, 290, cert["body_max_width"])
    assert h3 == h1 + 2 * 10 * 1.45

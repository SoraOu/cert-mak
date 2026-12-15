import os

import pytest

from eventkit.certificates.engine import render as R
from eventkit.certificates.engine.text import apply_overrides, ordinal_suffix, parse_words, rgb, valid_hex, wrap_runs
from eventkit.certificates.engine import fonts as F
from conftest import page_texts


def test_ordinals():
    assert [ordinal_suffix(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 30)] == \
        ["st", "nd", "rd", "th", "th", "th", "th", "st", "nd", "rd", "th"]


def test_colors():
    assert rgb("#FF0000") == (1.0, 0.0, 0.0)
    assert rgb("f00") == (1.0, 0.0, 0.0)
    assert rgb("nonsense") == (0, 0, 0)
    assert valid_hex("#a1B2c3") and not valid_hex("#12345")


def test_bold_markup_and_wrapping():
    assert parse_words("a **b c** d") == [[("a", False)], [("b", True)], [("c", True)], [("d", False)]]
    face, bold = F.get("body"), F.get("body_bold")
    lines, _ = wrap_runs("word " * 60, face, bold, 12.5, 300)
    assert len(lines) > 1 and all(w <= 300 + 0.01 for _, w in lines)


def test_overrides_do_not_mutate_cert(cert):
    out = apply_overrides(cert, {"dates": "X", "given_day": "9"})
    assert [f["value"] for f in out["fields"] if f["key"] == "dates"] == ["X"]
    assert out["given_day"] == "9"
    assert cert["given_day"] == "20" and cert["fields"][1]["value"].startswith("November")
    assert apply_overrides(cert, {}) is cert


def test_fit_name_shrinks_then_reports(cert):
    assert R.fit_name("Ana", cert) == (cert["name_size"], True)
    size, fits = R.fit_name("An Extremely Long Name " * 4, cert)
    assert size == 20 and not fits


def test_per_person_text_reaches_the_pdf(tmp_path, template, cert):
    out = str(tmp_path / "o.pdf")
    people = [("Ana Reyes", {}), ("Pedro", {"venue": "Boac Gym", "dates": "Dec 1, 2026"})]
    R.build_pdf(people, cert, template, out)
    t = page_texts(out)
    assert len(t) == 2
    assert "Hinadharan" in t[0] and "Boac Gym" not in t[0]
    assert "Boac Gym" in t[1] and "Dec 1, 2026" in t[1] and "Hinadharan" not in t[1]
    assert not os.path.exists(out + ".part")


def test_individual_names_and_conflicts(tmp_path, template, cert):
    d = str(tmp_path / "out")
    people = ["Ana Reyes", "Ana Reyes", "Bad/Name:?"]
    assert [os.path.basename(p) for _, p in R.plan_individual(people, d)] == \
        ["Ana Reyes.pdf", "Ana Reyes (2).pdf", "Bad_Name_.pdf"]
    R.build_individual(people, cert, template, d)
    assert sorted(os.listdir(d)) == ["Ana Reyes (2).pdf", "Ana Reyes.pdf", "Bad_Name_.pdf"]
    assert len(R.existing_conflicts(people, d)) == 3
    before = open(os.path.join(d, "Ana Reyes.pdf"), "rb").read()
    R.build_individual(people, cert, template, d, conflict="rename")
    assert open(os.path.join(d, "Ana Reyes.pdf"), "rb").read() == before  # kept
    assert len(os.listdir(d)) == 6


def test_cancel_leaves_nothing_behind(tmp_path, template, cert):
    d = str(tmp_path / "out")
    calls = {"n": 0}

    def stop():
        calls["n"] += 1
        return calls["n"] > 2

    with pytest.raises(R.Cancelled):
        R.build_individual(["A", "B", "C", "D"], cert, template, d, cancelled=stop)
    assert os.listdir(d) == []
    combined = str(tmp_path / "c.pdf")
    with pytest.raises(R.Cancelled):
        R.build_pdf(["A", "B"], cert, template, combined, cancelled=lambda: True)
    assert not os.path.exists(combined) and not os.path.exists(combined + ".part")


def test_render_preview_returns_pixels(template, cert):
    raw, w, h, stride, pw, ph = R.render_preview(("Ana", {}), cert, template, 1.0)
    assert (w, h) == (842, 595) or abs(w - pw) <= 1
    assert len(raw) == stride * h

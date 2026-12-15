import json

from eventkit import paths
from eventkit.certificates import people as P, settings
from eventkit.certificates.names_io import read_table


def test_guess_header_and_mapping(cert):
    rows = [["Participant", "Training title", "Venue", "Notes"], ["Ana", "X", "Y", "z"], ["", "", "", ""]]
    assert P.guess_header(rows, cert)
    assert P.guess_mapping(rows[0], cert) == ["name", "training", "venue", None]
    assert P.guess_mapping(["", ""], cert) == ["name", None]          # no headings: first column = name
    assert not P.guess_header([["Ana", "Boac"]], cert)


def test_rows_to_people_skips_blank_names(cert):
    rows = [["Name", "Venue"], ["Ana", "Boac"], ["", "x"], ["Pedro", ""]]
    out = P.rows_to_people(rows, ["name", "venue"], True)
    assert out == [{"name": "Ana", "venue": "Boac"}, {"name": "Pedro"}]


def test_persons_ignores_unknown_and_empty(cert):
    people = {"rows": [{"name": " Ana ", "venue": "Boac", "bogus": "x", "dates": "  "}, {"venue": "orphan"}]}
    assert P.persons(people, cert) == [("Ana", {"venue": "Boac"})]


def test_settings_migrate_and_round_trip(tmp_path, monkeypatch):
    f = tmp_path / "settings.json"
    monkeypatch.setattr(paths, "settings_file", lambda: str(f))
    monkeypatch.setattr(paths, "legacy_settings_file", lambda: str(tmp_path / "nope.json"))
    f.write_text(json.dumps({"version": 3, "active": "NIEM Training", "certs": {},
                             "names": {"MNIYCF Training": "A\nB\n\nC"}}))
    certs, people, active, ui = settings.load_settings()
    assert [r["name"] for r in people["MNIYCF Training"]["rows"]] == ["A", "B", "C"]
    assert active == "NIEM Training"
    people["NIEM Training"] = {"visible": ["dates"], "rows": [{"name": "Zed", "dates": "Jan 5"}]}
    settings.save_settings(certs, people, active, ui)
    saved = json.loads(f.read_text())
    assert saved["version"] == 4 and "names" not in saved
    assert settings.load_settings()[1]["NIEM Training"] == people["NIEM Training"]


def test_read_table_csv_and_txt(tmp_path):
    c = tmp_path / "a.csv"
    c.write_text('Name,Dates\n"Dela Cruz, Juan","Dec 1, 2026"\n,\nAna,\n', encoding="utf-8-sig")
    assert read_table(str(c)) == [["Name", "Dates"], ["Dela Cruz, Juan", "Dec 1, 2026"], ["Ana"]]
    t = tmp_path / "a.txt"
    t.write_text("Dela Cruz, Juan\n\n  Ana  \n")
    assert read_table(str(t)) == [["Dela Cruz, Juan"], ["Ana"]]


def test_read_table_xlsx(tmp_path):
    import datetime
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Name", "Date", "Day"])
    ws.append(["Maria", datetime.date(2026, 12, 5), 5.0])
    p = tmp_path / "a.xlsx"
    wb.save(str(p))
    assert read_table(str(p)) == [["Name", "Date", "Day"], ["Maria", "December 5, 2026", "5"]]

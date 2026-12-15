# Certificate Maker (PySide6)

Bulk certificate generation for MNO Mogpog. Pick a certificate type, edit its
details, add names, preview, and export one combined PDF or one PDF per person.

## Run

    pip install -r requirements.txt
    python main.py

## First-time setup

The app looks for template PDFs and fonts in its **data folder**
(*File > Open data folder*), under `templates/` and `fonts/`. You can also:

- **drag a PDF** onto the window to set the current certificate's template
- **drag a .ttf/.otf** onto the window to add a font
- **drag a .txt/.csv/.xlsx** onto the window to load names

Files sitting next to the app (or in its `templates/` / `fonts/` folders) are
found too, so the old setup keeps working. Your old
`certificate_settings.json` is picked up automatically on first launch.

Fonts used when present: `AlexBrush-Regular.ttf` (names), Helvetica World
(body), Montserrat Bold/Regular (signatories). Missing ones fall back to
built-in PDF fonts, and the status bar tells you which.

## Using it

- Drag the blue **name guide** on the preview (Shift = vertical only), or click
  the page to jump it there. Mouse wheel zooms, middle-button drags to pan,
  Ctrl+0 fits the page.
- **Ctrl+E** exports one PDF; **Ctrl+Shift+E** exports one PDF per person.
  Exports run in the background with a progress bar and a Cancel button.
  Files are written to temporary names and moved into place only when
  everything succeeded, so cancelling never leaves partial or half-replaced
  files. If files with the same names already exist you can **Replace** them
  or **Keep both** (new files get `(2)`, `(3)`...).

## People table

The **People** panel (bottom) is a spreadsheet-like list, one row per
certificate:

- Type names, or **paste** from Excel / Google Sheets (Ctrl+V keeps columns).
  Ctrl+C copies; Delete clears the selected cells.
- **Columns** lets you set certificate details *per person*: training title,
  dates, venue, and the "Given on / at" line. Greyed italic text shows what
  will print when a cell is left empty (the certificate's own value).
- **Import...** (or drag a file onto the window) reads `.csv` / `.xlsx` /
  `.txt`. A plain list of names loads straight away; a file with several
  columns opens a mapping dialog that recognises headings such as
  "Participant" or "Venue" automatically.
- Selecting a row previews that person; **Alt+Left / Alt+Right** step through
  the list. The panel warns about names that get shrunk, don't fit, or are
  duplicated.
- Changes autosave. Settings live in the data folder (`settings.json`).

## Project layout

    main.py                  entry point
    tests/                   pytest suite (engine, people, settings, file reading)
    certmaker/
      paths.py               app / bundled / per-user folders, file lookup
      defaults.py            built-in certificate types and layout values
      settings.py            load / save settings (atomic writes, migrations)
      people.py              per-person data model, import column mapping
      names_io.py            read people from txt / csv / xlsx
      engine/                PDF rendering (no GUI code)
        fonts.py  text.py  render.py  pdf.py
      ui/                    PySide6 interface
        main_window.py       window, menus, toolbar, export, drag & drop
        preview.py           zoom/pan canvas + draggable name guide
        properties.py        tabbed editor (right)
        sidebar.py           certificate list + template (left)
        names_panel.py       people table (bottom)
        import_dialog.py     column-mapping dialog for imports
        widgets.py theme.py icons.py app_icon.py worker.py

## Tests

    pip install pytest
    python -m pytest tests

## Build an .exe (Windows)

    build_windows.bat

(Uses PyInstaller; output in `dist\CertificateMaker\`. Not yet tested on a
Windows machine, so check the first build.)

## Not done yet (roadmap)

- Layout values (body position, signature positions) still live in
  `defaults.py`; next step is per-template JSON edited visually on the canvas.
- Undo / redo, serial numbers / QR codes, a template manager, an installer,
  and code signing.

# Event Toolkit (PySide6)

Two tools for events, in one app. A navigation rail on the left switches
between **Home** (Ctrl+1), **Certificates** (Ctrl+2) and **Watermark** (Ctrl+3);
Ctrl+Shift+H also goes back Home. The Home screen shows a card per tool (the
last one you used is marked) and a few counts: certificate types, people on
the current certificate, and watermark profiles.

- **Certificates**: pick a certificate type, edit its details, add names,
  preview, and export one combined PDF or one PDF per person.
- **Photo Watermark**: put an office header and the event-title banner on a
  whole folder of event photos at once.

**Dark** (bottom of the rail) switches the whole app to dark mode. The accent color is teal.

## Run

    pip install -r requirements.txt
    python main.py

## Data folder

Settings, imported templates and fonts, and watermark profiles live in the
app's **data folder** (**Data** at the bottom of the rail), e.g.
`%LOCALAPPDATA%\EventToolkit` on Windows.

Coming from **Certificate Maker**? On first launch the app copies everything
from the old `CertificateMaker` data folder into the new one (only files that
aren't there yet; the old folder is left untouched).

## Certificates

### First-time setup

The app looks for template PDFs and fonts in its data folder, under
`templates/` and `fonts/`. You can also:

- **drag a PDF** onto the window to set the current certificate's template
- **drag a .ttf/.otf** onto the window to add a font
- **drag a .txt/.csv/.xlsx** onto the window to load names

Files sitting next to the app (or in its `templates/` / `fonts/` folders) are
found too, so the old setup keeps working. Your old
`certificate_settings.json` is picked up automatically on first launch.

Fonts used when present: `AlexBrush-Regular.ttf` (names), Helvetica World
(body), Montserrat Bold/Regular (signatories). Missing ones fall back to
built-in PDF fonts, and the status bar tells you which.

### Using it

- Drag the blue **name guide** on the preview (Shift = vertical only), or click
  the page to jump it there. **Guides** (toolbar above the preview) hides the
  name guide and text box outlines. Mouse wheel zooms, middle-button drags to pan,
  Ctrl+0 fits the page.
- **Ctrl+E** exports one PDF; **Ctrl+Shift+E** exports one PDF per person.
  Exports run in the background with a progress bar and a Cancel button.
  Files are written to temporary names and moved into place only when
  everything succeeded, so cancelling never leaves partial or half-replaced
  files. If files with the same names already exist you can **Replace** them
  or **Keep both** (new files get `(2)`, `(3)`...).

### Text boxes

The **Text boxes** tab (Properties panel) adds extra text to a certificate:
a second paragraph, labels, a certificate number, and so on. Each certificate
type has its own boxes.

- **Add** a box, type its text, then drag its blue outline on the preview
  (Shift = vertical only) or type X / baseline Y. Click an outline to edit
  that box. Duplicate, Delete and the arrows manage the list.
- Press Enter for a new line or paragraph; long lines wrap at the box's wrap
  width. `{name}` inserts the person's name and `{training}`, `{dates}`,
  `{venue}`... insert details (each person's own values when they have
  them). `**double asterisks**` make bold.
- Align left, center or right: X is the box's left edge, center or right
  edge to match. Font size and color are per box (color defaults to the body
  text color); boxes use the certificate's body fonts.
- Boxes don't push other text around: place them where there's room (for
  example between the body and the "Given this…" line).

### People table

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

## Photo Watermark

Ported from the stand-alone *upload-templater* (NutritionWatermark) tool.

1. Pick a **profile** (one office's header + banner artwork).
2. Type the **captions**: the event title, plus any others the profile has
   (e.g. a date). Press Enter for a second line; each caption shrinks to fit
   its own box on the banner. Leave a caption empty to skip it.
3. Pick the **photos folder** (Browse, or drag the folder onto the window).
   Output goes to a `watermarked` folder inside it unless you choose another.
4. **Preview 1 photo** shows the result on the right; **Apply watermark** does
   the whole folder with a progress bar and Cancel button.

Each photo gets the landscape or portrait artwork to match its shape (phone
photos are turned upright first, using their EXIF rotation); photos
whose shape the profile doesn't cover are skipped and listed in the log.
Optionally shrink large photos to a max width. Originals are never changed,
and you're warned before files in the output folder get overwritten.
iPhone `.HEIC` photos need `pillow-heif` (in `requirements.txt`) and are saved
as `.jpg`.

**Manage profiles…** (Ctrl+P) creates and deletes profiles, uploads each
orientation's header and banner (transparent PNGs), and sets up the profile's
**captions**. Every profile starts with *Event title*; **Add…** more (Date,
Venue, Photographer…), rename, delete or reorder them, and give each one an
alignment (left, center or right inside its box). Select a caption, then drag
on the banner to draw its box (click a box to select its caption). Each
orientation has its own boxes; **Save boxes** keeps them. A caption with no box
in an orientation doesn't appear on those photos. The live preview uses sample
text you can change per caption. Ctrl + mouse wheel zooms at the cursor;
Shift + wheel scrolls sideways. Profiles from before captions existed keep
working: their one box becomes the Event title box.

The *Municipal Nutrition Office* profile ships with the app. To bring over
profiles from the old tool, use **Profiles > Import profiles from old tool…**
and choose the old tool's folder (the one with `NutritionWatermark.pyw` and
`profiles.json`).

## Project layout

    main.py                  entry point
    tests/                   pytest suite (certificates engine, people, settings,
                             file reading, watermark engine)
    fonts/                   bundled fonts (LiberationSerif for watermark titles)
    watermark_profiles/      profiles shipped with the app (copied to the data
                             folder on first use)
    eventkit/
      paths.py               app / bundled / per-user folders, data migration
      prefs.py               app-wide preferences (theme, last tool)
      ui/                    shared: theme (+ dark-mode hub), icons, widgets
      shell/                 home screen + the main window that hosts the tools
      certificates/
        defaults.py          built-in certificate types and layout values
        settings.py          load / save settings (atomic writes, migrations)
        people.py            per-person data model, import column mapping
        names_io.py          read people from txt / csv / xlsx
        engine/              PDF rendering (no GUI code)
          fonts.py  text.py  render.py  pdf.py
        ui/
          window.py          certificates window: menus, toolbar, export, drag & drop
          preview.py         zoom/pan canvas + draggable name guide
          properties.py      tabbed editor (right)
          sidebar.py         certificate list + template (left)
          names_panel.py     people table (bottom)
          import_dialog.py   column-mapping dialog for imports
          worker.py          background export
      watermark/
        core.py              watermark engine (no GUI code): profiles, text fit, batch
        ui/
          window.py          photo watermark window
          profile_editor.py  profiles, artwork upload, caption boxes
          worker.py          background preview / batch

## Tests

    pip install -r requirements-dev.txt
    python -m pytest tests

## Build an .exe and installer (Windows)

    build_windows.bat

- PyInstaller builds `dist\EventToolkit\EventToolkit.exe` (with `assets/`,
  `fonts/` and `watermark_profiles/` bundled, and the app icon).
- If Inno Setup 6 is installed (`winget install JRSoftware.InnoSetup`), it then
  builds `dist\EventToolkit-Setup-<version>.exe` from `installer\EventToolkit.iss`.
  The version comes from `eventkit/__init__.py`.

The installer needs no admin rights: it installs for the current user into
`%LOCALAPPDATA%\Programs\Event Toolkit`, adds a Start menu shortcut (and an
optional desktop one) and an uninstaller in Settings > Apps. Running a newer
setup upgrades in place. Uninstalling keeps the user's data folder. The app
isn't code-signed, so Windows SmartScreen shows "Windows protected your PC"
the first time: More info > Run anyway.

The app icon is drawn by `tools/make_icon.py` (writes `assets/app.ico` and
`assets/app.png`).

## Not done yet (roadmap)

- Layout values (body position, signature positions) still live in
  `defaults.py`; next step is per-template JSON edited visually on the canvas.
- Undo / redo, serial numbers / QR codes, a template manager, and code signing.

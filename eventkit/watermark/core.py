"""Photo watermark engine: header + event-title banner on every photo.

Ported from upload-templater's watermark_core.py. No GUI code here on purpose,
so it can be tested and reused on its own.

PROFILES
--------
A "profile" is one department/office's own set of overlay artwork:
    <data>/profiles/<profile_id>/overlays/header_landscape.png   (optional)
    <data>/profiles/<profile_id>/overlays/banner_landscape.png   (optional)
    <data>/profiles/<profile_id>/overlays/header_portrait.png    (optional)
    <data>/profiles/<profile_id>/overlays/banner_portrait.png    (optional)
    <data>/profiles/<profile_id>/zones.json   (where each caption goes, per orientation)

A profile can be landscape-only, portrait-only, or both. <data>/profiles.json
is the registry of all profiles and which one was last used.

CAPTIONS
--------
A profile has one or more captions (e.g. "Event title" and "Date"), shared by
both orientations. Each caption has its own box per orientation, in banner
image pixels, and an alignment inside that box. zones.json looks like
    {"landscape": {"title": [l, t, r, b], "date": [l, t, r, b]}, ...}
Older files with one box per orientation ({"landscape": [l, t, r, b]}) are read
as the "title" caption, so existing profiles keep working.

<data> is the "watermark" folder inside the app's data folder. On first use
it is seeded with the profiles shipped in the app's watermark_profiles/ folder.
"""

import json
import os
import re
import shutil
import tempfile

from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
    HEIC_SUPPORTED = True
except ImportError:  # pragma: no cover - depends on the machine
    HEIC_SUPPORTED = False

FONT_FILE = "LiberationSerif-Bold.ttf"

BUILTIN_PROFILE_ID = "municipal_nutrition_office"

# The original MNO ribbon's measured safe zone - used as the fallback
# default ONLY for the built-in MNO profile (other/new profiles get a
# generic relative fallback computed from their own image size instead,
# since we have no idea where a brand new department's ribbon sits).
DEFAULT_RIBBON_SAFE_BOX = {
    "landscape": (1400, 1860, 2664, 2035),
    "portrait": (500, 3555, 1755, 3715),
}

# generic fallback safe-zone for brand new profiles with no saved zone yet,
# expressed as fractions of the banner image's own width/height
GENERIC_FALLBACK_RATIO = (0.20, 0.84, 0.80, 0.94)  # left, top, right, bottom

TEXT_COLOR = (255, 255, 255, 255)       # white
SHADOW_COLOR = (40, 70, 55, 160)        # soft dark green shadow
SHADOW_OFFSET = (3, 3)

ORIENTATIONS = ("landscape", "portrait")
HEIC_EXTS = (".heic", ".heif")
SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif"}

DEFAULT_SETTINGS = {
    "last_event_title": "52nd Nutrition Month Celebration\nCulminating Activity",
    "last_input_dir": "",
    "last_output_dir": "",
    "resize_enabled": False,
    "max_width": 1920,
    "last_profile_id": None,
    "caption_texts": {},       # {caption_id: text}; the title also stays in last_event_title
}


class Cancelled(Exception):
    """Raised by run_batch when should_stop() returns True."""


# ----------------------------------------------------------------------
# Where files live (overridable for tests)
# ----------------------------------------------------------------------
_config = {"data_dir": None, "font_path": None, "seed_dir": None}


def configure(data_dir=None, font_path=None, seed_dir=None):
    """Point the engine at other folders (tests use a temp dir). None = default."""
    _config.update(data_dir=data_dir, font_path=font_path, seed_dir=seed_dir)


def data_dir():
    d = _config["data_dir"]
    if d is None:
        from .. import paths
        d = paths.user_dir("watermark")
    os.makedirs(d, exist_ok=True)
    return d


def font_path():
    """The title font, or None if it can't be found."""
    if _config["font_path"]:
        return _config["font_path"]
    from .. import paths
    return paths.resolve_file(FONT_FILE, "fonts")


def _seed_dir():
    if _config["seed_dir"] is not None:
        return _config["seed_dir"]
    from .. import paths
    return paths.bundled_path("watermark_profiles")


def _settings_path():
    return os.path.join(data_dir(), "settings.json")


def _registry_path():
    return os.path.join(data_dir(), "profiles.json")


def _profiles_dir():
    return os.path.join(data_dir(), "profiles")


def _write_json(path, data):
    """Atomic JSON write: a crash mid-save never leaves a half-written file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


# ----------------------------------------------------------------------
# App settings persistence (event title / folders / resize option)
# ----------------------------------------------------------------------
def load_settings():
    merged = DEFAULT_SETTINGS.copy()
    data = _read_json(_settings_path(), {})
    if isinstance(data, dict):
        merged.update(data)
    return merged


def save_settings(settings):
    try:
        _write_json(_settings_path(), settings)
    except OSError:
        pass


def missing_required_files():
    """Only the shared font is truly required up front."""
    return [] if font_path() else [FONT_FILE]


# ----------------------------------------------------------------------
# Profile registry
# ----------------------------------------------------------------------
def slugify(name):
    s = re.sub(r"[^a-zA-Z0-9]+", "_", name.strip()).strip("_").lower()
    return s or "profile"


def _unique_profile_id(base_id, existing_ids):
    if base_id not in existing_ids:
        return base_id
    i = 2
    while f"{base_id}_{i}" in existing_ids:
        i += 1
    return f"{base_id}_{i}"


def _read_registry(path):
    data = _read_json(path, {})
    if not isinstance(data, dict):
        data = {}
    data.setdefault("profiles", {})
    data.setdefault("last_used", None)
    return data


def load_profiles_registry():
    return _seed_if_needed()


def save_profiles_registry(reg):
    try:
        _write_json(_registry_path(), reg)
    except OSError:
        pass


def _seed_if_needed():
    """First use: copy the profiles shipped with the app into the data folder."""
    if os.path.exists(_registry_path()):
        return _read_registry(_registry_path())
    seed = _seed_dir()
    reg = {"profiles": {}, "last_used": None}
    if seed and os.path.isdir(seed):
        for pid in sorted(os.listdir(seed)):
            src = os.path.join(seed, pid)
            if not os.path.isdir(src):
                continue
            dest = _profile_dir(pid)
            if not os.path.exists(dest):
                shutil.copytree(src, dest)
            orientations = [o for o in ORIENTATIONS
                            if os.path.isfile(_profile_overlay_file(pid, "header", o))
                            and os.path.isfile(_profile_overlay_file(pid, "banner", o))]
            name = "Municipal Nutrition Office" if pid == BUILTIN_PROFILE_ID else pid.replace("_", " ").title()
            reg["profiles"][pid] = {"name": name, "orientations": orientations}
        if reg["profiles"]:
            reg["last_used"] = next(iter(reg["profiles"]))
    save_profiles_registry(reg)
    return reg


def list_profiles():
    """Returns [(profile_id, name, [orientations]), ...]"""
    reg = _seed_if_needed()
    return [(pid, info.get("name", pid), info.get("orientations", []))
            for pid, info in reg["profiles"].items()]


def get_last_used_profile_id():
    reg = _seed_if_needed()
    last_used = reg.get("last_used")
    if last_used and last_used in reg["profiles"]:
        return last_used
    remaining = list(reg["profiles"].keys())
    return remaining[0] if remaining else None


def set_last_used_profile(profile_id):
    reg = load_profiles_registry()
    reg["last_used"] = profile_id
    save_profiles_registry(reg)


def profile_name(profile_id):
    reg = load_profiles_registry()
    return reg["profiles"].get(profile_id, {}).get("name", profile_id)


def profile_orientations(profile_id):
    reg = load_profiles_registry()
    return reg["profiles"].get(profile_id, {}).get("orientations", [])


def create_profile(name, orientations):
    """orientations: list containing 'landscape' and/or 'portrait'.
    Returns the new profile_id. Does NOT set overlay images yet - call
    set_profile_overlay() for each orientation/part afterward."""
    reg = _seed_if_needed()
    profile_id = _unique_profile_id(slugify(name), set(reg["profiles"].keys()))
    os.makedirs(_profile_overlay_dir(profile_id), exist_ok=True)
    reg["profiles"][profile_id] = {"name": name, "orientations": list(orientations)}
    reg["last_used"] = profile_id
    save_profiles_registry(reg)
    return profile_id


def add_orientation_to_profile(profile_id, orientation):
    reg = load_profiles_registry()
    prof = reg["profiles"].setdefault(profile_id, {"name": profile_id, "orientations": []})
    if orientation not in prof["orientations"]:
        prof["orientations"].append(orientation)
    save_profiles_registry(reg)


def delete_profile(profile_id):
    reg = load_profiles_registry()
    reg["profiles"].pop(profile_id, None)
    if reg.get("last_used") == profile_id:
        remaining = list(reg["profiles"].keys())
        reg["last_used"] = remaining[0] if remaining else None
    save_profiles_registry(reg)
    d = _profile_dir(profile_id)
    if os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)


def has_any_usable_profile():
    for profile_id, _name, orientations in list_profiles():
        if any(profile_has_usable_orientation(profile_id, o) for o in orientations):
            return True
    return False


def usable_orientations(profile_id):
    return [o for o in profile_orientations(profile_id) if profile_has_usable_orientation(profile_id, o)]


def describe_orientations(orientations):
    if set(orientations) == {"landscape", "portrait"}:
        return "Landscape + Portrait"
    if list(orientations) == ["landscape"]:
        return "Landscape only"
    if list(orientations) == ["portrait"]:
        return "Portrait only"
    return ", ".join(orientations) if orientations else "no overlays yet"


# ----------------------------------------------------------------------
# Importing profiles from the old stand-alone tool's folder
# ----------------------------------------------------------------------
def legacy_profiles_in(folder):
    """Profiles found in an old upload-templater folder: [(id, name, orientations)].

    Looks for <folder>/profiles.json + <folder>/profiles/<id>/. Profiles listed
    in profiles.json without a folder on disk are ignored."""
    reg = _read_registry(os.path.join(folder, "profiles.json"))
    out = []
    for pid, info in reg["profiles"].items():
        if os.path.isdir(os.path.join(folder, "profiles", pid)):
            out.append((pid, info.get("name", pid), list(info.get("orientations", []))))
    return out


def import_legacy_profiles(folder, replace_existing=False):
    """Copy profiles from an old upload-templater folder into the data folder.

    A profile whose id already exists is replaced only if replace_existing,
    otherwise skipped. Returns (imported_names, skipped_names)."""
    reg = _seed_if_needed()
    imported, skipped = [], []
    for pid, name, orientations in legacy_profiles_in(folder):
        if pid in reg["profiles"] and not replace_existing:
            skipped.append(name)
            continue
        dest = _profile_dir(pid)
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        shutil.copytree(os.path.join(folder, "profiles", pid), dest)
        reg["profiles"][pid] = {"name": name, "orientations": orientations}
        imported.append(name)
    save_profiles_registry(reg)
    return imported, skipped


# ----------------------------------------------------------------------
# Per-profile paths
# ----------------------------------------------------------------------
def _profile_dir(profile_id):
    return os.path.join(_profiles_dir(), profile_id)


def _profile_overlay_dir(profile_id):
    return os.path.join(_profile_dir(profile_id), "overlays")


def _profile_zones_path(profile_id):
    return os.path.join(_profile_dir(profile_id), "zones.json")


def _profile_overlay_file(profile_id, part, orientation):
    return os.path.join(_profile_overlay_dir(profile_id), f"{part}_{orientation}.png")


def profile_has_usable_orientation(profile_id, orientation):
    if orientation not in profile_orientations(profile_id):
        return False
    h = _profile_overlay_file(profile_id, "header", orientation)
    b = _profile_overlay_file(profile_id, "banner", orientation)
    return os.path.isfile(h) and os.path.isfile(b)


def profile_overlay_path(profile_id, part, orientation):
    """Public accessor for a profile's header/banner file path."""
    return _profile_overlay_file(profile_id, part, orientation)


def set_profile_overlay(profile_id, orientation, part, src_path):
    """Copies src_path into this profile's overlays folder. Resets the
    saved text zone if replacing a banner, since new artwork likely has
    the ribbon in a different spot."""
    os.makedirs(_profile_overlay_dir(profile_id), exist_ok=True)
    dest = _profile_overlay_file(profile_id, part, orientation)
    shutil.copyfile(src_path, dest)
    if part == "banner":
        profile_reset_zone(profile_id, orientation)   # all captions: the ribbon likely moved
    return dest


def has_transparency(path):
    """True if the image looks like it has real transparency.
    Used to warn (not block) when someone uploads a flattened PNG that
    would cover the whole photo instead of just showing a ribbon shape."""
    try:
        with Image.open(path) as img:
            if img.mode != "RGBA":
                return False
            return img.getchannel("A").getextrema()[0] < 255
    except Exception:
        return True  # unknown - don't block on a read error


# ----------------------------------------------------------------------
# Captions (named text boxes) per profile
# ----------------------------------------------------------------------
TITLE_ID = "title"
ALIGNS = ("center", "left", "right")


def _default_captions():
    return [{"id": TITLE_ID, "label": "Event title", "align": "center"}]


def _clean_captions(raw):
    out, seen = [], set()
    for c in raw if isinstance(raw, list) else []:
        if not isinstance(c, dict) or not c.get("id") or c["id"] in seen:
            continue
        seen.add(c["id"])
        out.append({"id": str(c["id"]), "label": str(c.get("label") or c["id"]),
                    "align": c.get("align") if c.get("align") in ALIGNS else "center"})
    return out or _default_captions()


def profile_captions(profile_id):
    """[{"id", "label", "align"}, ...] in display order (always at least one)."""
    reg = load_profiles_registry()
    return _clean_captions(reg["profiles"].get(profile_id, {}).get("captions"))


def _save_captions(profile_id, captions):
    reg = load_profiles_registry()
    reg["profiles"].setdefault(profile_id, {"name": profile_id, "orientations": []})["captions"] = captions
    save_profiles_registry(reg)


def add_caption(profile_id, label, align="center"):
    """Adds a caption at the end; returns its id."""
    caps = profile_captions(profile_id)
    cid = _unique_profile_id(slugify(label), {c["id"] for c in caps})
    caps.append({"id": cid, "label": label.strip() or cid, "align": align if align in ALIGNS else "center"})
    _save_captions(profile_id, caps)
    return cid


def rename_caption(profile_id, caption_id, label):
    caps = profile_captions(profile_id)
    for c in caps:
        if c["id"] == caption_id and label.strip():
            c["label"] = label.strip()
    _save_captions(profile_id, caps)


def set_caption_align(profile_id, caption_id, align):
    caps = profile_captions(profile_id)
    for c in caps:
        if c["id"] == caption_id and align in ALIGNS:
            c["align"] = align
    _save_captions(profile_id, caps)


def reorder_captions(profile_id, caption_ids):
    """Put captions in the given id order (unknown ids ignored, missing ones kept at the end)."""
    caps = profile_captions(profile_id)
    by_id = {c["id"]: c for c in caps}
    ordered = [by_id.pop(cid) for cid in caption_ids if cid in by_id]
    _save_captions(profile_id, ordered + [c for c in caps if c["id"] in by_id])


def delete_caption(profile_id, caption_id):
    """Removes a caption and its boxes. A profile always keeps at least one."""
    caps = [c for c in profile_captions(profile_id) if c["id"] != caption_id]
    if not caps:
        raise ValueError("A profile needs at least one caption.")
    _save_captions(profile_id, caps)
    zones = profile_load_zones(profile_id)
    for boxes in zones.values():
        boxes.pop(caption_id, None)
    _write_zones(profile_id, zones)


# ----------------------------------------------------------------------
# Per-profile caption box persistence
# ----------------------------------------------------------------------
def _box(v):
    try:
        box = tuple(int(x) for x in v)
        return box if len(box) == 4 else None
    except (TypeError, ValueError):
        return None


def profile_load_zones(profile_id):
    """{orientation: {caption_id: (l, t, r, b)}} - old one-box files read as the title."""
    raw = _read_json(_profile_zones_path(profile_id), {})
    out = {}
    for orientation, v in (raw.items() if isinstance(raw, dict) else ()):
        if isinstance(v, list):                       # old format: the one event-title box
            box = _box(v)
            out[orientation] = {TITLE_ID: box} if box else {}
        elif isinstance(v, dict):
            out[orientation] = {cid: b for cid, b in ((k, _box(x)) for k, x in v.items()) if b}
    return out


def _write_zones(profile_id, zones):
    try:
        _write_json(_profile_zones_path(profile_id),
                    {o: {cid: list(b) for cid, b in boxes.items()} for o, boxes in zones.items()})
        return True
    except OSError:
        return False


def profile_save_zone(profile_id, orientation, box, caption_id=TITLE_ID):
    zones = profile_load_zones(profile_id)
    zones.setdefault(orientation, {})[caption_id] = tuple(int(v) for v in box)
    return _write_zones(profile_id, zones)


def profile_save_zones(profile_id, orientation, boxes):
    """Replace every caption box of one orientation: boxes = {caption_id: box}."""
    zones = profile_load_zones(profile_id)
    zones[orientation] = {cid: tuple(int(v) for v in b) for cid, b in boxes.items() if b}
    return _write_zones(profile_id, zones)


def profile_reset_zone(profile_id, orientation, caption_id=None):
    """Forget saved boxes for one orientation (one caption, or all of them)."""
    zones = profile_load_zones(profile_id)
    if orientation not in zones:
        return
    if caption_id is None:
        del zones[orientation]
    else:
        zones[orientation].pop(caption_id, None)
    _write_zones(profile_id, zones)


def profile_get_zone(profile_id, orientation, image_size=None, caption_id=TITLE_ID):
    """The caption's saved box, or a default. Only the event title has a default
    position (other captions show nothing until a box is drawn for them).
    image_size (banner's own w,h) is used for the generic fallback."""
    saved = profile_load_zones(profile_id).get(orientation, {})
    if caption_id in saved:
        return saved[caption_id]
    if caption_id == TITLE_ID:
        return profile_default_zone(profile_id, orientation, image_size)
    return None


def profile_default_zone(profile_id, orientation, image_size=None):
    """The zone 'Reset to Default' should revert to - the built-in MNO
    measurements for that profile, or the generic relative fallback for
    any other profile."""
    if profile_id == BUILTIN_PROFILE_ID and orientation in DEFAULT_RIBBON_SAFE_BOX:
        return DEFAULT_RIBBON_SAFE_BOX[orientation]
    if image_size:
        w, h = image_size
        l, t, r, b = GENERIC_FALLBACK_RATIO
        return (int(w * l), int(h * t), int(w * r), int(h * b))
    return None


# ----------------------------------------------------------------------
# File helpers
# ----------------------------------------------------------------------
def list_supported_files(input_dir):
    return sorted(
        f for f in os.listdir(input_dir)
        if os.path.splitext(f)[1].lower() in SUPPORTED_EXTS
        and os.path.isfile(os.path.join(input_dir, f))
    )


def compute_output_filename(fname):
    """HEIC/HEIF inputs are always saved out as .jpg; everything else
    keeps its original filename."""
    if os.path.splitext(fname)[1].lower() in HEIC_EXTS:
        return os.path.splitext(fname)[0] + ".jpg"
    return fname


def find_existing_conflicts(input_dir, output_dir):
    """Returns the list of output filenames that would be overwritten
    if a batch were run right now."""
    if not os.path.isdir(output_dir):
        return []
    return [compute_output_filename(f) for f in list_supported_files(input_dir)
            if os.path.isfile(os.path.join(output_dir, compute_output_filename(f)))]


def get_orientation(img_size):
    w, h = img_size
    return "landscape" if w >= h else "portrait"


EXIF_ORIENTATION = 0x0112
_SIDEWAYS = (5, 6, 7, 8)   # EXIF orientations that turn the picture 90 degrees


def upright_size(im):
    """(w, h) of a photo as it should be shown: phones often store the pixels
    sideways and put the rotation in EXIF. Cheap - doesn't decode the pixels."""
    try:
        sideways = im.getexif().get(EXIF_ORIENTATION) in _SIDEWAYS
    except Exception:
        sideways = False
    w, h = im.size
    return (h, w) if sideways else (w, h)


def photo_orientation(path):
    with Image.open(path) as im:
        return get_orientation(upright_size(im))


# ----------------------------------------------------------------------
# Core image logic
# ----------------------------------------------------------------------
def load_overlay(path):
    with Image.open(path) as im:
        return im.convert("RGBA")


def fit_lines_to_box(lines, box_w, box_h, font_file,
                     max_size=200, min_size=16, line_spacing=1.25):
    """Find the largest font size where every line fits box_w and the
    whole text block fits box_h. Returns (font, line_height)."""
    draw = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    for size in range(max_size, min_size - 1, -2):
        font = ImageFont.truetype(font_file, size)
        line_height = int(size * line_spacing)
        total_h = line_height * len(lines)
        max_line_w = 0
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font)
            max_line_w = max(max_line_w, bbox[2] - bbox[0])
        if max_line_w <= box_w and total_h <= box_h:
            return font, line_height
    return ImageFont.truetype(font_file, min_size), int(min_size * line_spacing)


def _draw_caption(draw, safe_box, lines, font_file, align="center"):
    """Text auto-sized to fit safe_box, vertically centered, aligned inside it."""
    left, top, right, bottom = safe_box
    box_w, box_h = right - left, bottom - top
    lines = [ln.strip() for ln in lines if ln.strip()]
    if not lines or box_w <= 0 or box_h <= 0:
        return
    font, line_height = fit_lines_to_box(lines, box_w, box_h, font_file)
    y = top + (box_h - line_height * len(lines)) // 2
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_w = bbox[2] - bbox[0]
        if align == "left":
            x = left - bbox[0]
        elif align == "right":
            x = right - line_w - bbox[0]
        else:
            x = left + (box_w - line_w) // 2
        sx, sy = SHADOW_OFFSET
        draw.text((x + sx, y + sy), line, font=font, fill=SHADOW_COLOR)
        draw.text((x, y), line, font=font, fill=TEXT_COLOR)
        y += line_height


def render_banner_with_text(banner_overlay, safe_box, event_lines, font_file=None, align="center"):
    """Returns a NEW banner image (copy) with the event title text drawn
    inside the ribbon's safe box. Text is auto-sized so it can never
    overflow outside safe_box."""
    return render_captions(banner_overlay, [(safe_box, event_lines, align)], font_file)


def render_captions(banner_overlay, placements, font_file=None):
    """NEW banner image with every caption drawn: placements = [(box, lines, align), ...]."""
    font_file = font_file or font_path()
    banner = banner_overlay.copy()
    draw = ImageDraw.Draw(banner)
    for box, lines, align in placements:
        if box:
            _draw_caption(draw, box, lines, font_file, align)
    return banner


def caption_texts(texts):
    """Accepts {caption_id: text-or-lines}, or plain title lines/text (older
    callers) -> {caption_id: [lines]}."""
    if isinstance(texts, dict):
        items = texts.items()
    else:
        items = [(TITLE_ID, texts)]
    out = {}
    for cid, v in items:
        lines = v.split("\n") if isinstance(v, str) else list(v or [])
        out[cid] = [str(ln) for ln in lines]
    return out


def caption_placements(profile_id, orientation, texts, image_size):
    """[(box, lines, align), ...] for every caption that has text and a box."""
    texts = caption_texts(texts)
    out = []
    for cap in profile_captions(profile_id):
        lines = [ln for ln in texts.get(cap["id"], []) if ln.strip()]
        box = profile_get_zone(profile_id, orientation, image_size=image_size, caption_id=cap["id"])
        if lines and box:
            out.append((box, lines, cap["align"]))
    return out


def scaled_overlay(overlay, target_width):
    scale = target_width / overlay.width
    return overlay.resize((target_width, max(1, round(overlay.height * scale))), Image.LANCZOS)


def apply_overlays(photo_path, overlay_sets, output_path, jpeg_quality=95, max_width=None):
    with Image.open(photo_path) as im:
        base = ImageOps.exif_transpose(im).convert("RGBA")   # apply the phone's rotation
    w, h = base.size
    orientation = get_orientation((w, h))
    if orientation not in overlay_sets:
        raise ValueError(f"active profile has no {orientation} overlay")

    header_overlay, banner_overlay = overlay_sets[orientation]
    if header_overlay is not None:
        base.alpha_composite(scaled_overlay(header_overlay, w), (0, 0))
    if banner_overlay is not None:
        banner = scaled_overlay(banner_overlay, w)
        base.alpha_composite(banner, (0, h - banner.height))

    if max_width and base.width > max_width:
        scale = max_width / base.width
        base = base.resize((max_width, max(1, round(base.height * scale))), Image.LANCZOS)

    ext = os.path.splitext(output_path)[1].lower()
    if ext in (".jpg", ".jpeg") + HEIC_EXTS:
        if ext in HEIC_EXTS:
            output_path = os.path.splitext(output_path)[0] + ".jpg"
        base.convert("RGB").save(output_path, quality=jpeg_quality)
    else:
        base.save(output_path)
    return output_path


def build_overlay_sets(texts, profile_id):
    """Loads header/banner overlays for whichever orientations this profile
    actually has, and bakes every caption into each banner. texts is
    {caption_id: text} (or just the event-title lines). Orientations the
    profile doesn't support simply aren't included in the returned dict."""
    sets = {}
    for orientation in usable_orientations(profile_id):
        header = load_overlay(_profile_overlay_file(profile_id, "header", orientation))
        banner_raw = load_overlay(_profile_overlay_file(profile_id, "banner", orientation))
        placements = caption_placements(profile_id, orientation, texts, banner_raw.size)
        sets[orientation] = (header, render_captions(banner_raw, placements))
    return sets


def _usable_files(input_dir):
    files = list_supported_files(input_dir)
    if not HEIC_SUPPORTED:
        files = [f for f in files if os.path.splitext(f)[1].lower() not in HEIC_EXTS]
    return files


def generate_preview(input_dir, texts, profile_id, max_width=None):
    """Watermarks the FIRST photo in input_dir whose orientation this
    profile actually supports, into a temp file.
    Returns (temp_path, source_file_name), or (None, None) if nothing usable."""
    files = _usable_files(input_dir)
    if not files:
        return None, None
    overlay_sets = build_overlay_sets(texts, profile_id)
    if not overlay_sets:
        return None, None
    for fname in files:
        try:
            orientation = photo_orientation(os.path.join(input_dir, fname))
        except Exception:
            continue
        if orientation in overlay_sets:
            out_path = os.path.join(tempfile.gettempdir(), "eventkit_preview_" + compute_output_filename(fname))
            return apply_overlays(os.path.join(input_dir, fname), overlay_sets, out_path,
                                  max_width=max_width), fname
    return None, None


def run_batch(input_dir, output_dir, texts, profile_id, log=print,
              progress_callback=None, max_width=None, should_stop=None):
    """Watermark every supported photo in input_dir into output_dir.

    Returns (ok, skipped, failed) counts. Raises Cancelled if should_stop()
    turns True, and ValueError when there is nothing it can do (the message
    says why). Originals are never modified. texts: {caption_id: text}."""
    overlay_sets = build_overlay_sets(texts, profile_id)
    if not overlay_sets:
        raise ValueError("The selected profile has no usable overlay images yet. "
                         "Add header and banner images for it in Manage profiles.")

    files = list_supported_files(input_dir)
    heic_files = [f for f in files if os.path.splitext(f)[1].lower() in HEIC_EXTS]
    if heic_files and not HEIC_SUPPORTED:
        log(f"Found {len(heic_files)} HEIC file(s), but HEIC support (pillow-heif) is not installed; "
            "skipping them.")
        files = [f for f in files if f not in heic_files]
    if not files:
        raise ValueError("No supported image files found in that folder.")

    os.makedirs(output_dir, exist_ok=True)
    supported_orientations = set(overlay_sets)
    total = len(files)
    log(f"Found {total} photo(s). Processing...")
    ok = skipped = failed = 0
    for i, fname in enumerate(files, start=1):
        if should_stop and should_stop():
            log(f"Cancelled. {ok} watermarked before stopping.")
            raise Cancelled()
        if progress_callback:
            progress_callback(i, total, fname)
        in_path = os.path.join(input_dir, fname)
        try:
            orientation = photo_orientation(in_path)
            if orientation not in supported_orientations:
                log(f"  skipped: {fname} (active profile has no {orientation} overlay)")
                skipped += 1
                continue
            apply_overlays(in_path, overlay_sets, os.path.join(output_dir, fname), max_width=max_width)
            log(f"  done: {fname}")
            ok += 1
        except Exception as e:
            log(f"  FAILED: {fname} ({e})")
            failed += 1

    log(f"Finished. {ok} watermarked, {skipped} skipped, {failed} failed.")
    log(f"Saved to: {output_dir}")
    return ok, skipped, failed

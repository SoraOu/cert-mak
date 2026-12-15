import json
import os

import pytest
from PIL import Image

from eventkit.watermark import core

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = os.path.join(ROOT, "fonts", core.FONT_FILE)
SEED = os.path.join(ROOT, "watermark_profiles")


@pytest.fixture()
def wm(tmp_path):
    """Engine pointed at a temp data folder, seeded with the shipped profiles."""
    core.configure(data_dir=str(tmp_path / "data"), font_path=FONT, seed_dir=SEED)
    yield tmp_path
    core.configure()


def _overlay(path, size, box=None):
    """Transparent PNG with an opaque stripe (stands in for real artwork)."""
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    if box:
        im.paste((20, 120, 60, 255), box)
    im.save(path)
    return str(path)


def _photo(path, size, color=(200, 200, 200)):
    Image.new("RGB", size, color).save(path)
    return str(path)


def _simple_profile(tmp_path, orientations=("landscape",)):
    pid = core.create_profile("Test Office", list(orientations))
    for o in orientations:
        size = (400, 200) if o == "landscape" else (200, 400)
        w, h = size
        core.set_profile_overlay(pid, o, "header", _overlay(tmp_path / f"h_{o}.png", size, (0, 0, w, h // 8)))
        core.set_profile_overlay(pid, o, "banner", _overlay(tmp_path / f"b_{o}.png", size, (0, h - h // 6, w, h)))
    return pid


def test_seeded_profile_is_usable(wm):
    profiles = core.list_profiles()
    assert [p[0] for p in profiles] == [core.BUILTIN_PROFILE_ID]
    assert core.usable_orientations(core.BUILTIN_PROFILE_ID) == ["landscape", "portrait"]
    assert core.get_last_used_profile_id() == core.BUILTIN_PROFILE_ID
    # the shipped calibrated zone wins over the built-in fallback
    assert core.profile_get_zone(core.BUILTIN_PROFILE_ID, "landscape") == (1377, 1843, 2686, 2050)


def test_engine_seeds_without_listing_first(wm):
    # build_overlay_sets is the first call: it must still see the shipped profile
    assert set(core.build_overlay_sets(["E"], core.BUILTIN_PROFILE_ID)) == {"landscape", "portrait"}


def test_orientation_and_output_names():
    assert core.get_orientation((300, 200)) == "landscape"
    assert core.get_orientation((200, 200)) == "landscape"
    assert core.get_orientation((200, 300)) == "portrait"
    assert core.compute_output_filename("IMG_1.HEIC") == "IMG_1.jpg"
    assert core.compute_output_filename("a.png") == "a.png"
    assert core.describe_orientations(["portrait", "landscape"]) == "Landscape + Portrait"


def test_fit_lines_shrinks_long_titles():
    _, big = core.fit_lines_to_box(["Hi"], 2000, 400, FONT)
    font, small = core.fit_lines_to_box(["A much longer event title than the box allows"], 600, 400, FONT)
    assert small < big
    left, _, right, _ = font.getbbox("A much longer event title than the box allows")
    assert right - left <= 600


def test_profile_lifecycle(wm):
    pid = core.create_profile("Municipal Health Office", ["portrait"])
    assert pid == "municipal_health_office"
    assert core.create_profile("Municipal Health Office", ["portrait"]) == "municipal_health_office_2"
    assert core.usable_orientations(pid) == []           # no artwork yet
    zone = core.profile_get_zone(pid, "portrait", image_size=(1000, 2000))
    assert zone == (200, 1680, 800, 1880)                 # generic fallback
    assert core.profile_save_zone(pid, "portrait", (1, 2, 3, 4))
    assert core.profile_get_zone(pid, "portrait") == (1, 2, 3, 4)
    core.delete_profile(pid)
    assert pid not in [p[0] for p in core.list_profiles()]


def test_new_banner_resets_saved_zone(wm):
    pid = _simple_profile(wm)
    core.profile_save_zone(pid, "landscape", (10, 10, 50, 50))
    core.set_profile_overlay(pid, "landscape", "banner", _overlay(wm / "nb.png", (400, 200)))
    assert core.profile_get_zone(pid, "landscape", image_size=(400, 200)) == (80, 168, 320, 188)


def test_batch_watermarks_and_skips(wm):
    pid = _simple_profile(wm)                         # landscape only
    src = wm / "photos"
    src.mkdir()
    _photo(src / "a.jpg", (800, 400))
    _photo(src / "b.png", (400, 800))                 # portrait -> skipped
    (src / "notes.txt").write_text("not a photo")
    out = wm / "out"
    logs = []
    ok, skipped, failed = core.run_batch(str(src), str(out), ["Event"], pid, log=logs.append, max_width=600)
    assert (ok, skipped, failed) == (1, 1, 0)
    with Image.open(out / "a.jpg") as im:
        assert im.size == (600, 300)                  # resized to max width
        assert im.getpixel((300, 5))[1] > 100         # header stripe at the top
        assert im.getpixel((300, 295))[1] > 100       # banner stripe at the bottom
    assert not (out / "b.png").exists()
    assert core.find_existing_conflicts(str(src), str(out)) == ["a.jpg"]
    assert (src / "a.jpg").stat().st_size > 0         # original untouched


def _phone_photo(path, stored_size, orientation):
    """JPEG whose pixels are stored as stored_size, with an EXIF rotation tag."""
    im = Image.new("RGB", stored_size, (200, 200, 200))
    im.paste((255, 0, 0), (380, 0, 420, 40))        # red mark at the stored top edge, middle
    exif = Image.Exif()
    exif[core.EXIF_ORIENTATION] = orientation
    im.save(path, exif=exif)
    return str(path)


def test_exif_rotated_phone_photo_is_upright(wm):
    pid = _simple_profile(wm, ("landscape", "portrait"))
    src = wm / "photos"
    src.mkdir()
    # stored 800x400 (landscape) but tagged "rotate 90 CW": shows as a 400x800 portrait
    _phone_photo(src / "phone.jpg", (800, 400), 6)
    assert core.photo_orientation(str(src / "phone.jpg")) == "portrait"
    out = wm / "out"
    assert core.run_batch(str(src), str(out), ["E"], pid, log=lambda m: None) == (1, 0, 0)
    with Image.open(out / "phone.jpg") as im:
        assert im.size == (400, 800)                  # upright portrait
        assert core.EXIF_ORIENTATION not in im.getexif()   # no tag left to rotate it twice
        r, g, b = im.getpixel((380, 400))[:3]         # rotated clockwise: top edge -> right edge
        assert r > 200 and g < 80


def test_exif_rotated_photo_skipped_when_profile_lacks_its_shape(wm):
    pid = _simple_profile(wm, ("landscape",))
    src = wm / "photos"
    src.mkdir()
    _phone_photo(src / "phone.jpg", (800, 400), 8)    # shows as portrait
    assert core.run_batch(str(src), str(wm / "out"), ["E"], pid, log=lambda m: None) == (0, 1, 0)
    path, name = core.generate_preview(str(src), ["E"], pid)
    assert path is None and name is None


def test_batch_cancel(wm):
    pid = _simple_profile(wm)
    src = wm / "photos"
    src.mkdir()
    _photo(src / "a.jpg", (800, 400))
    with pytest.raises(core.Cancelled):
        core.run_batch(str(src), str(wm / "out"), ["E"], pid, log=lambda m: None, should_stop=lambda: True)


def test_batch_without_artwork_explains(wm):
    pid = core.create_profile("Empty", ["landscape"])
    src = wm / "photos"
    src.mkdir()
    with pytest.raises(ValueError, match="no usable overlay"):
        core.run_batch(str(src), str(wm / "out"), ["E"], pid, log=lambda m: None)


def test_preview_picks_matching_orientation(wm):
    pid = _simple_profile(wm)
    src = wm / "photos"
    src.mkdir()
    _photo(src / "1_portrait.jpg", (400, 800))
    _photo(src / "2_landscape.jpg", (800, 400))
    path, name = core.generate_preview(str(src), ["E"], pid)
    assert name == "2_landscape.jpg" and os.path.isfile(path)


def test_import_legacy_profiles(wm):
    old = wm / "old_tool"
    (old / "profiles" / "sb" / "overlays").mkdir(parents=True)
    (old / "profiles.json").write_text(json.dumps({"profiles": {
        "sb": {"name": "SB", "orientations": ["landscape"]},
        "ghost": {"name": "Ghost", "orientations": []},          # no folder -> ignored
        core.BUILTIN_PROFILE_ID: {"name": "MNO", "orientations": []}}}))
    (old / "profiles" / core.BUILTIN_PROFILE_ID).mkdir()
    imported, skipped = core.import_legacy_profiles(str(old))
    assert imported == ["SB"] and skipped == ["MNO"]
    assert core.profile_name("sb") == "SB"
    assert os.path.isdir(os.path.join(core.data_dir(), "profiles", "sb", "overlays"))


def test_settings_round_trip(wm):
    s = core.load_settings()
    assert s["max_width"] == 1920
    s["last_event_title"] = "Line 1\nLine 2"
    core.save_settings(s)
    assert core.load_settings()["last_event_title"] == "Line 1\nLine 2"


def test_has_transparency(wm):
    assert core.has_transparency(_overlay(wm / "t.png", (10, 10)))
    flat = wm / "flat.png"
    Image.new("RGB", (10, 10)).save(flat)
    assert not core.has_transparency(str(flat))


# ------------------------------------------------------------------ captions
def _text_columns(img, box):
    """x positions (inside box) of pixels the text drew in white."""
    l, t, r, b = box
    px = img.load()
    return [x for x in range(l, r) for y in range(t, b) if px[x, y][:3] == core.TEXT_COLOR[:3]]


def test_old_single_box_profiles_read_as_title(wm):
    pid = _simple_profile(wm)
    with open(core._profile_zones_path(pid), "w") as f:
        json.dump({"landscape": [10, 160, 390, 195]}, f)          # the old file format
    assert core.profile_captions(pid) == [{"id": "title", "label": "Event title", "align": "center"}]
    assert core.profile_get_zone(pid, "landscape") == (10, 160, 390, 195)
    assert core.profile_get_zone(pid, "landscape", caption_id="date") is None
    # the shipped profile's zones.json is the old format too
    assert core.profile_get_zone(core.BUILTIN_PROFILE_ID, "landscape", caption_id="title") == (1377, 1843, 2686, 2050)


def test_caption_crud(wm):
    pid = _simple_profile(wm)
    date = core.add_caption(pid, "Date", "right")
    venue = core.add_caption(pid, "Date")                          # same name -> unique id
    assert date == "date" and venue != date
    core.rename_caption(pid, venue, "Venue")
    core.set_caption_align(pid, venue, "left")
    core.set_caption_align(pid, venue, "diagonal")                 # ignored
    core.reorder_captions(pid, [venue, "title"])
    assert [(c["id"], c["label"], c["align"]) for c in core.profile_captions(pid)] == \
        [(venue, "Venue", "left"), ("title", "Event title", "center"), ("date", "Date", "right")]
    core.profile_save_zones(pid, "landscape", {"title": (0, 160, 200, 195), "date": (200, 160, 400, 195)})
    core.delete_caption(pid, "date")
    assert "date" not in core.profile_load_zones(pid)["landscape"]
    assert core.profile_get_zone(pid, "landscape") == (0, 160, 200, 195)
    core.delete_caption(pid, venue)
    with pytest.raises(ValueError):
        core.delete_caption(pid, "title")                          # always keep one


def test_title_left_date_right(wm):
    pid = _simple_profile(wm)
    core.add_caption(pid, "Date", "right")
    core.set_caption_align(pid, "title", "left")
    left_box, right_box = (5, 160, 200, 198), (200, 160, 395, 198)
    core.profile_save_zones(pid, "landscape", {"title": left_box, "date": right_box})
    sets = core.build_overlay_sets({"title": "Nutrition Month", "date": "Jul 5"}, pid)
    banner = sets["landscape"][1]
    title_x = _text_columns(banner, left_box)
    date_x = _text_columns(banner, right_box)
    assert title_x and date_x
    assert min(title_x) < left_box[0] + 8                         # title hugs the left edge of its box
    assert max(date_x) > right_box[2] - 8                         # date hugs the right edge of its box
    # an empty caption draws nothing; plain title lines still work (older callers)
    only_title = core.build_overlay_sets({"title": "Nutrition Month", "date": ""}, pid)["landscape"][1]
    assert not _text_columns(only_title, right_box)
    assert _text_columns(core.build_overlay_sets(["Nutrition Month"], pid)["landscape"][1], left_box)


def test_caption_without_box_is_skipped(wm, tmp_path):
    pid = _simple_profile(wm)
    core.add_caption(pid, "Date")                                  # no box drawn yet
    photos = tmp_path / "in"
    photos.mkdir()
    _photo(photos / "a.jpg", (800, 400))
    ok, skipped, failed = core.run_batch(str(photos), str(tmp_path / "out"),
                                         {"title": "Event", "date": "Jul 5"}, pid, log=lambda m: None)
    assert (ok, skipped, failed) == (1, 0, 0)


def test_settings_keep_caption_texts(wm):
    s = core.load_settings()
    s["caption_texts"] = {"title": "A", "date": "B"}
    core.save_settings(s)
    assert core.load_settings()["caption_texts"] == {"title": "A", "date": "B"}

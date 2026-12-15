"""Built-in certificate types.

Everything that differs between certificates lives here. Editable in the UI
(saved to settings.json): see UI_KEYS. Everything else is layout (points,
top-left origin) and comes from this file.

`body` is the sentence under the name; {key} is replaced by the matching entry
in `fields`. Wrap words in **double asterisks** to make them bold.
Font values: "" = default, otherwise a .ttf/.otf name (fonts folder) or path.

(Next step on the roadmap: move this layout data into per-template JSON files
edited visually, so no code changes are needed to add a certificate.)
"""

REF_W = 842.25   # A4 landscape, points
REF_H = 595.0

SAMPLE_NAME = "Juan A. Dela Cruz"

GIVEN_STYLES = ("Regular", "Bold", "Bold details")
SIG_STYLES = ("Plain", "Dots", "Diamonds", "End bars", "Double line", "Fade ends")

UI_KEYS = ("template", "name_x", "name_y", "name_size", "name_color", "name_font",
           "body_font", "body_bold_font", "body_color",
           "sig_line_color", "sig_style", "sig_width", "given_style", "body", "fields",
           "given_day", "given_month_year", "given_place", "signatories", "text_boxes")

CERT_TYPES = {
    "MNIYCF Training": {
        "template": "CERTIFICATE.pdf",
        "name_color": "#D00081",
        "name_font": "",
        "body_font": "",
        "body_bold_font": "",
        "name_x": 424.5,
        "name_y": 300,
        "name_size": 46,
        "name_max_width": 452,
        "body": "for having successfully completed the {training} on {dates} at {venue}.",
        "fields": [
            {"key": "training", "label": "Training title",
             "value": "Training on Maternal Nutrition, Infant and Young Child Feeding (MNIYCF)"},
            {"key": "dates", "label": "Date(s) of training", "value": "November 18 to 20, 2026"},
            {"key": "venue", "label": "Venue",
             "value": "Hinadharan, Mogpog, Marinduque Barangay Hall"},
        ],
        "given_day": "20",
        "given_month_year": "November, 2026",
        "given_place": "Mogpog, Marinduque",
        "given_style": "Regular",
        "signatories": [
            {"name": "RAYMOND P. MEDINA, RND", "title": "MUNICIPAL NUTRITION ACTION OFFICER"},
            {"name": "EDZEL L. MUHI, MD, PHSAE", "title": "MUNICIPAL HEALTH OFFICER"},
            {"name": "HON. SENEN M. LIVELO JR.", "title": "MUNICIPAL MAYOR"},
        ],
        # layout
        "center_x": 424.5,
        "body_color": "#E8198C",
        "body_size": 12.5,
        "body_max_width": 520,
        "body_first_baseline": 341,
        "body_line_height": 18,
        "given_min": 403,
        "given_gap": 8,
        "sig_line_color": "#FF73BF",
        "sig_style": "Plain",
        "sig_width": 2.2,
        "sig_line_half": 79,
        "sig_max_width": 178,
        "sig_name_size": 10.5,
        "sig_title_size": 6.8,
        "sig_title_dy": 23.5,
        "sig_layouts": {
            1: [(421.0, 480.0)],
            2: [(187.0, 464.5), (651.0, 463.5)],
            3: [(187.0, 464.5), (651.0, 463.5), (421.0, 510.5)],
        },
    },
    "NIEM Training": {
        "template": "CERTIFICATE_-_NIEM.pdf",
        "name_color": "#0A4D0A",
        "name_font": "",
        "body_font": "",
        "body_bold_font": "",
        "name_x": 420.6,
        "name_y": 278,
        "name_size": 46,
        "name_max_width": 437,
        "body": ("for successfully completing the {training} conducted from {dates}, and for "
                 "demonstrating commitment to strengthening knowledge and skills in the planning "
                 "and implementation of nutrition programs and the delivery of nutrition services "
                 "during emergencies."),
        "fields": [
            {"key": "training", "label": "Training title",
             "value": "Three-Day Nutrition in Emergencies (NiE) Training"},
            {"key": "dates", "label": "Date(s) of training", "value": "September 30 to October 2, 2026"},
        ],
        "given_day": "2",
        "given_month_year": "October 2026",
        "given_place": "Banto, Mogpog, Marinduque, Barangay Hall",
        "given_style": "Bold details",
        "signatories": [
            {"name": "Raymond P. Medina, RND", "title": "Municipal Nutrition Action Officer"},
            {"name": "Hon. Senen M. Livelo Jr.", "title": "Municipal Mayor"},
            {"name": "", "title": ""},
        ],
        # layout
        "center_x": 421.0,
        "body_color": "#0B500B",
        "body_size": 12.5,
        "body_max_width": 560,
        "body_first_baseline": 336,
        "body_line_height": 19.4,
        "given_min": 0,
        "given_gap": 3,
        "sig_line_color": "#0B500B",
        "sig_style": "Dots",
        "sig_width": 1.4,
        "sig_line_half": 65,
        "sig_max_width": 175,
        "sig_name_size": 11,
        "sig_title_size": 7.5,
        "sig_title_dy": 29,
        "sig_layouts": {
            1: [(421.0, 483.0)],
            2: [(230.6, 483.0), (618.0, 483.0)],
            3: [(230.6, 483.0), (618.0, 483.0), (421.0, 530.0)],
        },
    },
}

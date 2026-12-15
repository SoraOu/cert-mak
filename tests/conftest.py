import copy
import os
import sys
import warnings

import pytest

warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eventkit.certificates import defaults  # noqa: E402
from eventkit.certificates.engine.pdf import fitz  # noqa: E402


@pytest.fixture(scope="session")
def template(tmp_path_factory):
    """A blank A4-landscape page standing in for a real template."""
    path = str(tmp_path_factory.mktemp("tmpl") / "template.pdf")
    doc = fitz.open()
    doc.new_page(width=842.25, height=595)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture()
def cert():
    return copy.deepcopy(defaults.CERT_TYPES["MNIYCF Training"])


def page_texts(pdf_path):
    doc = fitz.open(pdf_path)
    try:
        return [p.get_text().replace("\n", " ") for p in doc]
    finally:
        doc.close()

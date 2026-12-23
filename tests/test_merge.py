import pytest
from PIL import Image

from radialdrop.models import ConflictPolicy as P
from radialdrop.services import merger
from radialdrop.services.common import Progress
from radialdrop.services.external import Tools

PR, TOOLS = Progress(), Tools()


def img(p, size=(300, 200)):
    Image.effect_noise(size, 40).convert("RGB").save(p)
    return p


def test_merge_images_to_pdf_and_order(tmp_path):
    fitz = pytest.importorskip("fitz")
    a, b, c = (img(tmp_path / n, s) for n, s in (("a.png", (200, 100)), ("b.jpg", (300, 300)), ("c.png", (100, 400))))
    dest = merger.plan_output([a, b, c], "pdf", None, "hasil")
    r = merger.merge_files([c, a, b], "pdf", dest, P.RENAME, PR, TOOLS)
    assert r.ok_count == 1, r.details()
    with fitz.open(str(dest)) as d:
        assert d.page_count == 3
        assert round(d[0].rect.height) > round(d[0].rect.width)   # halaman 1 = c.png (portrait)


def test_merge_pdf_plus_image_and_pptx_docx(tmp_path):
    fitz = pytest.importorskip("fitz")
    from pptx import Presentation
    a, b = img(tmp_path / "1.png"), img(tmp_path / "2.png")
    d1 = merger.plan_output([a], "pdf", None, "m1")
    merger.merge_files([a, b], "pdf", d1, P.RENAME, PR, TOOLS)
    d2 = tmp_path / "all.pdf"
    r = merger.merge_files([d1, a], "pdf", d2, P.RENAME, PR, TOOLS)
    assert r.ok_count == 1 and fitz.open(str(d2)).page_count == 3
    dp = tmp_path / "s.pptx"
    assert merger.merge_files([a, b], "pptx", dp, P.RENAME, PR, TOOLS).ok_count == 1
    assert len(Presentation(str(dp)).slides) == 2
    assert merger.merge_files([a, b], "docx", tmp_path / "s.docx", P.RENAME, PR, TOOLS).ok_count == 1


def test_merge_txt_natural_sort_and_validation(tmp_path):
    fs = []
    for n in ("f10.txt", "f2.txt", "f1.txt"):
        (tmp_path / n).write_text(n)
        fs.append(tmp_path / n)
    ordered = sorted(fs, key=merger.natural_key)
    assert [p.name for p in ordered] == ["f1.txt", "f2.txt", "f10.txt"]
    dest = tmp_path / "m.txt"
    assert merger.merge_files(ordered, "txt", dest, P.RENAME, PR, TOOLS).ok_count == 1
    assert dest.read_text().index("f1.txt") < dest.read_text().index("f10.txt")
    assert merger.merge_files(ordered[:1], "txt", tmp_path / "x.txt", P.RENAME, PR, TOOLS).failed_count == 1
    assert not merger.mergeable(tmp_path / "f1.txt", "pdf")

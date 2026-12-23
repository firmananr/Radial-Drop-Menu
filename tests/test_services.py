import os
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from radialdrop.models import ConflictPolicy as P
from radialdrop.services import compressor, converter, deleter, transfer
from radialdrop.services.common import Progress, find_conflicts, unique_path
from radialdrop.services.external import Tools

PR = Progress()
TOOLS = Tools()


def mkimg(p: Path, mode="RGB", size=(300, 200)):
    Image.effect_noise(size, 40).convert(mode).save(p)
    return p


def test_unique_path(tmp_path):
    f = tmp_path / "a.txt"; f.write_text("x")
    assert unique_path(f).name == "a (1).txt"


def test_copy_conflict_policies(tmp_path):
    a = tmp_path / "src"; b = tmp_path / "dst"; a.mkdir(); b.mkdir()
    (a / "f.txt").write_text("new"); (b / "f.txt").write_text("old")
    pairs = transfer.plan([a / "f.txt"], b)
    assert len(find_conflicts(pairs)) == 1
    r = transfer.copy_items(pairs, P.SKIP, PR); assert r.skipped_count == 1
    assert (b / "f.txt").read_text() == "old"
    r = transfer.copy_items(pairs, P.RENAME, PR, trash=False); assert (b / "f (1).txt").read_text() == "new"
    r = transfer.copy_items(pairs, P.OVERWRITE, PR, trash=False); assert (b / "f.txt").read_text() == "new"


def test_move_file_and_folder(tmp_path):
    a = tmp_path / "src"; b = tmp_path / "dst"; (a / "d" / "x").mkdir(parents=True); b.mkdir()
    (a / "one.txt").write_text("1"); (a / "d" / "x" / "two.txt").write_text("2")
    r = transfer.move_items(transfer.plan([a / "one.txt", a / "d"], b), P.RENAME, PR)
    assert r.ok_count == 2 and not (a / "one.txt").exists()
    assert (b / "d" / "x" / "two.txt").read_text() == "2"


def test_move_same_folder_skipped_and_self_copy_rejected(tmp_path):
    f = tmp_path / "a.txt"; f.write_text("x")
    assert transfer.move_items(transfer.plan([f], tmp_path), P.RENAME, PR).skipped_count == 1
    d = tmp_path / "d"; d.mkdir()
    assert transfer.copy_items(transfer.plan([d], d), P.RENAME, PR).failed_count == 1
    r = transfer.copy_items(transfer.plan([f], tmp_path), P.RENAME, PR)
    assert (tmp_path / "a (1).txt").exists() and r.ok_count == 1


def test_delete_permanent_and_protected(tmp_path):
    d = tmp_path / "d"; d.mkdir(); (d / "f").write_text("x")
    assert deleter.delete_paths([d], True, PR).ok_count == 1 and not d.exists()
    assert deleter.delete_paths([Path.home()], True, PR).failed_count == 1
    assert deleter.delete_paths([tmp_path / "nope"], True, PR).failed_count == 1


def test_delete_recycle(tmp_path):
    pytest.importorskip("send2trash")
    f = tmp_path / "t.txt"; f.write_text("x")
    r = deleter.delete_paths([f], False, PR)
    # di Linux headless trash bisa tidak ada; yang penting tidak crash
    assert r.ok_count + r.failed_count == 1


def test_zip_and_7z(tmp_path):
    d = tmp_path / "folder"; (d / "sub").mkdir(parents=True); (d / "sub" / "a.txt").write_text("hello" * 100)
    (tmp_path / "b.txt").write_text("b")
    dest = compressor.plan_archive([d, tmp_path / "b.txt"], "zip")
    r = compressor.compress_archive([d, tmp_path / "b.txt"], "zip", dest, P.RENAME, PR)
    assert r.ok_count == 1
    assert set(zipfile.ZipFile(dest).namelist()) == {"folder/sub/a.txt", "b.txt"}
    dest7 = compressor.plan_archive([d], "7z")
    assert compressor.compress_archive([d], "7z", dest7, P.RENAME, PR).ok_count == 1 and dest7.exists()


def test_image_convert_all_targets(tmp_path):
    png = mkimg(tmp_path / "p.png", "RGBA")
    for t in ("jpg", "webp", "pdf"):
        r = converter.convert_all([png], t, None, P.RENAME, PR, TOOLS)
        assert r.ok_count == 1, r.details()
        assert (tmp_path / f"p.{t}").exists()
    assert converter.convert_all([png], "png", None, P.RENAME, PR, TOOLS).skipped_count == 1


def test_pdf_routes(tmp_path):
    pytest.importorskip("fitz")
    png = mkimg(tmp_path / "p.png")
    converter.convert_all([png], "pdf", None, P.RENAME, PR, TOOLS)
    pdf = tmp_path / "p.pdf"
    assert converter.convert_all([pdf], "jpg", None, P.RENAME, PR, TOOLS).ok_count == 1
    assert (tmp_path / "p.jpg").exists()
    assert converter.convert_all([pdf], "pptx", None, P.RENAME, PR, TOOLS).ok_count == 1
    assert converter.convert_all([pdf], "docx", None, P.RENAME, PR, TOOLS).ok_count == 1


def test_office_without_libreoffice_gives_clear_error(tmp_path):
    f = tmp_path / "r.docx"; f.write_bytes(b"x")
    r = converter.convert_all([f], "pdf", None, P.RENAME, PR, TOOLS)
    assert r.failed_count == 1 and "LibreOffice" in r.items[0].message


def test_image_compress(tmp_path):
    jpg = tmp_path / "a.jpg"; Image.effect_noise((800, 600), 60).convert("RGB").save(jpg, quality=98)
    r = compressor.compress_files([jpg], "img_lossy", None, P.RENAME, PR, TOOLS, {"image_quality": 50})
    assert r.ok_count == 1 and (tmp_path / "a_compressed.jpg").stat().st_size < jpg.stat().st_size
    r = compressor.compress_files([jpg], "img_lossless", None, P.RENAME, PR, TOOLS)
    assert r.items[0].status in ("ok", "skipped")
    txt = tmp_path / "x.txt"; txt.write_text("x")
    assert compressor.compress_files([txt], "img_lossy", None, P.RENAME, PR, TOOLS).skipped_count == 1


def test_pdf_compress(tmp_path):
    pytest.importorskip("fitz")
    imgs = [mkimg(tmp_path / f"{i}.png", size=(1200, 900)) for i in range(2)]
    converter.convert_all(imgs[:1], "pdf", None, P.RENAME, PR, TOOLS)
    r = compressor.compress_files([tmp_path / "0.pdf"], "pdf", None, P.RENAME, PR, TOOLS)
    assert r.items[0].status in ("ok", "skipped") and r.failed_count == 0

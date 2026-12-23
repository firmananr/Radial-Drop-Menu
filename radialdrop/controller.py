"""Penghubung UI <-> services: membangun menu, meminta konfirmasi, menjalankan job, menampilkan hasil."""
from __future__ import annotations

import logging
import struct
import traceback
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QByteArray, QMimeData, QObject, QPoint, QTimer, QUrl
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QFileDialog

from . import winshell
from .config import Config
from .models import ConflictPolicy, MenuItem, TaskResult
from .services import compressor, converter, deleter, merger, transfer
from .services.buffer import buffer
from .services.common import Progress, find_conflicts
from .services.external import Tools
from .ui.dialogs import ConfirmDeleteDialog, ConflictDialog, MergeDialog
from .ui.radial_menu import RadialMenu
from .ui.toast import ToastManager
from .worker import JobThread

log = logging.getLogger(__name__)
M = MenuItem


class Controller(QObject):
    def __init__(self, config: Config, toasts: ToastManager):
        super().__init__()
        self.cfg = config
        self.toasts = toasts
        self.menu = RadialMenu(config.get("accent"))
        self.menu.itemChosen.connect(self.on_item)
        self._jobs: set = set()
        self._click_pt = (0, 0)
        self._click_pos = QPoint()
        self._tries = 0
        self._warned_pywin32 = False

    # ------------------------------------------------------------ pintu masuk
    def open_for_drag(self, paths: list, pos: QPoint) -> None:
        if paths:
            self.menu.popup(self.root_items(), paths, pos, "drag")

    def open_for_files(self, paths: list, pos: Optional[QPoint] = None) -> None:
        if not paths:
            self.toasts.message("Tidak ada file", "Tidak ada file yang bisa diproses.", "warning")
            return
        self.menu.popup(self.root_items(), paths, pos or QCursor.pos(), "click")

    def open_for_clipboard(self) -> None:
        paths = self.clipboard_paths()
        if not paths:
            self.toasts.message("Clipboard kosong", "Salin file di Explorer (Ctrl+C) lalu tekan hotkey lagi.", "info")
            return
        self.open_for_files(paths)

    def open_for_paste(self) -> None:
        paths = buffer.valid() or self.clipboard_paths()
        if not paths:
            self.toasts.message("Buffer kosong", "Gunakan Salin > Clipboard dulu, atau Ctrl+C di Explorer.", "info")
            return
        items = [M("paste:pick", "Pilih folder...")] + self._folder_items("paste")
        self.menu.popup(items, paths, QCursor.pos(), "click", title="Paste")

    # ------------------------------------------------------------ pemicu mouse (Ctrl+klik)
    def handle_mouse_down(self, _x: int, _y: int) -> None:
        """Klik di luar donat saat donat terbuka (mode klik) = tutup."""
        m = self.menu
        if m.isVisible() and m.mode == "click" and not m.contains_global(QCursor.pos()):
            m.cancel()

    def handle_trigger_click(self, x: int, y: int) -> None:
        root = winshell.root_window_at(x, y)
        if not winshell.is_explorer_window(root):
            return
        self._root, self._click_pos, self._tries = root, QCursor.pos(), 0
        QTimer.singleShot(170, self._query_selection)   # beri waktu Explorer memperbarui pilihan

    def _query_selection(self) -> None:
        try:
            paths = winshell.selected_paths(self._root)
        except ImportError:
            if not self._warned_pywin32:
                self._warned_pywin32 = True
                self.toasts.message("pywin32 belum terpasang", "Jalankan: pip install pywin32", "error")
            return
        except Exception:
            log.exception("Gagal membaca pilihan Explorer")
            return
        if not paths:
            self._tries += 1
            if self._tries < 3:
                QTimer.singleShot(120, self._query_selection)
            return
        self.open_for_files(paths, self._click_pos)

    # ------------------------------------------------------------ menu
    def quick_folders(self) -> list:
        out, seen = [], set()
        home = Path.home()
        cands = [Path(f) for f in self.cfg.get("favorites")] + [home / n for n in ("Desktop", "Documents", "Downloads", "Pictures")]
        for p in cands:
            if p.is_dir() and str(p).lower() not in seen:
                seen.add(str(p).lower())
                out.append(p)
            if len(out) >= 5:
                break
        return out

    def _folder_items(self, prefix: str) -> list:
        return [M(f"{prefix}:dir", p.name or str(p), str(p.parent)[-14:], payload={"dest": str(p)})
                for p in self.quick_folders()]

    def root_items(self) -> list:
        convert = M("convert", "Convert", "ubah format", children=[
            M("convert:png", "PNG"), M("convert:jpg", "JPG"), M("convert:webp", "WEBP"),
            M("convert:pdf", "PDF"), M("convert:docx", "DOCX", "butuh LibreOffice"), M("convert:pptx", "PPTX")])
        merge = M("merge", "Gabung", "jadi satu file", children=[
            M("merge:pdf", "PDF", "foto, pdf, office"), M("merge:pptx", "PPTX", "tiap halaman = slide"),
            M("merge:docx", "DOCX", "tiap halaman"), M("merge:txt", "Teks", "txt, md, csv")])
        compress = M("compress", "Kompres", "zip, 7z, gambar", children=[
            M("compress:zip", "ZIP"), M("compress:7z", "7z"),
            M("compress:img_lossy", "Gambar", "lossy"), M("compress:img_lossless", "Gambar", "lossless"),
            M("compress:pdf", "PDF")])
        copy = M("copy", "Salin", "clipboard / folder", children=[
            M("copy:buffer", "Clipboard", "buffer + Ctrl+V"), M("copy:pick", "Pilih folder...")]
            + self._folder_items("copy"))
        move = M("move", "Pindah", "ke folder", children=[M("move:pick", "Pilih folder...")]
                 + self._folder_items("move"))
        delete = M("delete", "Hapus", "Recycle Bin", children=[
            M("delete:recycle", "Recycle Bin", "aman"), M("delete:permanent", "Permanen", "tak bisa undo")])
        return [convert, merge, compress, copy, move, delete]

    # ------------------------------------------------------------ dispatch
    def on_item(self, item: MenuItem, paths: list) -> None:
        action, _, arg = item.key.partition(":")
        try:
            if action == "convert":
                self._convert(paths, arg)
            elif action == "merge":
                self._merge(paths, arg)
            elif action == "compress":
                self._compress(paths, arg)
            elif action == "delete":
                self._delete(paths, arg == "permanent")
            elif action in ("copy", "move", "paste"):
                if arg == "buffer":
                    self._copy_to_buffer(paths)
                    return
                dest = item.payload.get("dest") if arg == "dir" else self._pick_folder(
                    {"copy": "Salin ke folder", "move": "Pindah ke folder", "paste": "Paste ke folder"}[action])
                if dest:
                    self._transfer(paths, "move" if action == "move" else "copy", Path(dest))
        except Exception as e:
            log.exception("Aksi %s gagal", item.key)
            self.toasts.message("Terjadi error", f"{type(e).__name__}: {e}", "error", traceback.format_exc())

    # ------------------------------------------------------------ helper
    def clipboard_paths(self) -> list:
        md = QGuiApplication.clipboard().mimeData()
        if md and md.hasUrls():
            return [Path(u.toLocalFile()) for u in md.urls() if u.isLocalFile() and Path(u.toLocalFile()).exists()]
        return []

    def _set_system_clipboard(self, paths: list) -> None:
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
        md.setData('application/x-qt-windows-mime;value="Preferred DropEffect"', QByteArray(struct.pack("<I", 1)))
        QGuiApplication.clipboard().setMimeData(md)

    def _out_dir(self) -> Optional[Path]:
        d = self.cfg.get("output_dir")
        return Path(d) if d and Path(d).is_dir() else None

    def _opts(self) -> dict:
        return {"image_quality": self.cfg.get("image_quality"), "pdf_quality": self.cfg.get("pdf_quality"),
                "render_dpi": self.cfg.get("render_dpi"), "trash_overwritten": self.cfg.get("trash_overwritten")}

    def _pick_folder(self, title: str) -> Optional[str]:
        start = self.cfg.get("last_dir") or str(Path.home())
        d = QFileDialog.getExistingDirectory(None, title, start)
        if d:
            self.cfg.set("last_dir", d)
        return d or None

    def _ask_policy(self, pairs: list) -> Optional[ConflictPolicy]:
        conflicts = find_conflicts(pairs)
        if not conflicts:
            return ConflictPolicy.RENAME
        dlg = ConflictDialog(conflicts, bool(self.cfg.get("trash_overwritten")))
        return dlg.policy if dlg.exec() else None

    # ------------------------------------------------------------ aksi
    def _convert(self, paths: list, fmt: str) -> None:
        pairs = converter.plan_convert(paths, fmt, self._out_dir())
        if not pairs:
            self.toasts.message("Tidak ada yang bisa dikonversi", f"Tidak ada file yang bisa diubah ke {fmt.upper()}.", "warning")
            return
        policy = self._ask_policy(pairs)
        if policy is None:
            return
        tools, opts, out = Tools.from_config(self.cfg), self._opts(), self._out_dir()
        self._run(f"Convert ke {fmt.upper()}",
                  lambda prog: converter.convert_all(paths, fmt, out, policy, prog, tools, opts))

    def _merge(self, paths: list, fmt: str) -> None:
        ok = sorted([Path(p) for p in paths if merger.mergeable(Path(p), fmt)], key=merger.natural_key)
        if len(ok) < 2:
            self.toasts.message("Gabung butuh 2 file", f"Pilih minimal 2 file yang cocok untuk {fmt.upper()}.", "warning")
            return
        dlg = MergeDialog(ok, fmt, merger.default_name(ok))
        if not dlg.exec():
            return
        ordered = dlg.ordered()
        dest = merger.plan_output(ordered, fmt, self._out_dir(), dlg.name())
        policy = self._ask_policy([(ordered[0], dest)])
        if policy is None:
            return
        tools, opts = Tools.from_config(self.cfg), self._opts()
        self._run(f"Gabung ke {fmt.upper()}",
                  lambda prog: merger.merge_files(ordered, fmt, dest, policy, prog, tools, opts))

    def _compress(self, paths: list, mode: str) -> None:
        out, opts, tools = self._out_dir(), self._opts(), Tools.from_config(self.cfg)
        if mode in ("zip", "7z"):
            dest = compressor.plan_archive(paths, mode, out)
            policy = self._ask_policy([(paths[0], dest)])
            if policy is None:
                return
            self._run(f"Kompres ke {mode.upper()}",
                      lambda prog: compressor.compress_archive(paths, mode, dest, policy, prog, opts))
        else:
            pairs = compressor.plan_compress_each(paths, mode, out)
            if not pairs:
                self.toasts.message("Tidak cocok", "Tidak ada file dengan tipe yang sesuai (JPG/PNG/WEBP atau PDF).", "warning")
                return
            policy = self._ask_policy(pairs)
            if policy is None:
                return
            self._run("Kompres", lambda prog: compressor.compress_files(paths, mode, out, policy, prog, tools, opts))

    def _delete(self, paths: list, permanent: bool) -> None:
        if (permanent or self.cfg.get("confirm_recycle")) and not ConfirmDeleteDialog(paths, permanent).exec():
            return
        self._run("Hapus permanen" if permanent else "Ke Recycle Bin",
                  lambda prog: deleter.delete_paths(paths, permanent, prog))

    def _copy_to_buffer(self, paths: list) -> None:
        buffer.set(paths)
        self._set_system_clipboard(paths)
        self.toasts.message("Disalin ke clipboard", f"{len(paths)} item. Ctrl+V di Explorer, atau "
                            f"{self.cfg.get('hotkey_paste')} untuk paste ke folder pilihan.", "success")

    def _transfer(self, paths: list, action: str, dest_dir: Path) -> None:
        if not dest_dir.is_dir():
            self.toasts.message("Folder tujuan tidak ada", str(dest_dir), "error")
            return
        pairs = transfer.plan(paths, dest_dir)
        policy = self._ask_policy(pairs)
        if policy is None:
            return
        trash = bool(self.cfg.get("trash_overwritten"))
        fn = transfer.move_items if action == "move" else transfer.copy_items
        self._run(("Pindah ke " if action == "move" else "Salin ke ") + (dest_dir.name or str(dest_dir)),
                  lambda prog: fn(pairs, policy, prog, trash))

    # ------------------------------------------------------------ job
    def _run(self, title: str, func: Callable[[Progress], TaskResult]) -> None:
        job = JobThread(title, func)
        toast = self.toasts.progress(title, job.cancel)
        job.progress.connect(toast.set_progress)
        job.done.connect(lambda r: self._finished(toast, r))
        job.crashed.connect(lambda tb: toast.finish("error", title, "Job berhenti karena error tak terduga. Lihat log.", tb))
        job.finished.connect(lambda: (self._jobs.discard(job), job.deleteLater()))
        self._jobs.add(job)
        job.start()

    def _finished(self, toast, r: TaskResult) -> None:
        for i in r.items:
            (log.error if i.status == "failed" else log.info)("%s | %s | %s | %s", r.title, i.status, i.source, i.message)
        if r.failed_count and not r.ok_count:
            kind = "error"
        elif r.failed_count or r.cancelled or (r.skipped_count and not r.ok_count):
            kind = "warning"
        else:
            kind = "success"
        first_fail = next((i for i in r.items if i.status == "failed"), None)
        text = r.summary + (f"\n{Path(first_fail.source).name}: {first_fail.message}" if first_fail else "")
        if not r.failed_count and len(r.items) == 1 and r.items[0].message:
            text += f"\n{r.items[0].message}"
        toast.finish(kind, r.title, text, r.details(), r.open_dir if r.ok_count else None)

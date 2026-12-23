"""Dialog: konfirmasi hapus, konflik nama file, urutan gabung, pengaturan."""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from .. import autostart
from ..models import ConflictPolicy
from ..services.common import human_size
from ..services.external import Tools, dependency_report


def _top(dlg: QDialog) -> None:
    dlg.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)


class ConfirmDeleteDialog(QDialog):
    def __init__(self, paths: list, permanent: bool):
        super().__init__()
        _top(self)
        self.setWindowTitle("Hapus permanen?" if permanent else "Pindahkan ke Recycle Bin?")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        dirs = sum(1 for p in paths if Path(p).is_dir())
        lay.addWidget(QLabel(f"<b>{len(paths)} item</b> ({dirs} folder, {len(paths) - dirs} file)"))
        lst = QListWidget()
        for p in paths[:200]:
            p = Path(p)
            try:
                extra = "folder" if p.is_dir() else human_size(p.stat().st_size)
            except OSError:
                extra = "?"
            lst.addItem(f"{p.name}   -   {extra}")
        if len(paths) > 200:
            lst.addItem(f"... dan {len(paths) - 200} item lainnya")
        lst.setMaximumHeight(160)
        lay.addWidget(lst)
        self.check = None
        if permanent:
            warn = QLabel("<b>Penghapusan permanen tidak bisa dibatalkan</b> dan tidak melewati Recycle Bin.")
            warn.setWordWrap(True)
            warn.setStyleSheet("color:#FF5C6C;")
            lay.addWidget(warn)
            self.check = QCheckBox("Saya mengerti dan ingin menghapus permanen")
            lay.addWidget(self.check)
        else:
            lay.addWidget(QLabel("File bisa dipulihkan dari Recycle Bin."))
        bb = QDialogButtonBox()
        self.ok = bb.addButton("Hapus permanen" if permanent else "Pindahkan ke Recycle Bin",
                               QDialogButtonBox.ButtonRole.AcceptRole)
        cancel = bb.addButton("Batal", QDialogButtonBox.ButtonRole.RejectRole)
        cancel.setDefault(True)           # default = aman
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        if self.check:
            self.ok.setEnabled(False)
            self.check.toggled.connect(self.ok.setEnabled)
            self.ok.setStyleSheet("QPushButton:enabled{background:#C0392B;color:white;}")


class ConflictDialog(QDialog):
    """Pratinjau nama tujuan + pilihan Overwrite / Rename / Skip (berlaku untuk semua konflik)."""

    def __init__(self, conflicts: list, trash_on_overwrite: bool = True):
        super().__init__()
        _top(self)
        self.setWindowTitle("Konflik nama file")
        self.resize(640, 340)
        self.policy = None
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<b>{len(conflicts)} item</b> sudah ada di tujuan. Pilih tindakan untuk semuanya:"))
        t = QTableWidget(len(conflicts[:300]), 3)
        t.setHorizontalHeaderLabels(["Item sumber", "Sudah ada di tujuan", "Jika Rename, jadi"])
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for r, c in enumerate(conflicts[:300]):
            t.setItem(r, 0, QTableWidgetItem(c.src.name))
            t.setItem(r, 1, QTableWidgetItem(str(c.dest)))
            t.setItem(r, 2, QTableWidgetItem(c.rename_to.name))
        lay.addWidget(t)
        lay.addWidget(QLabel("File lama akan dikirim ke Recycle Bin sebelum ditimpa." if trash_on_overwrite
                             else "File lama akan ditimpa permanen."))
        row = QHBoxLayout()
        for text, pol, style in (("Rename (aman)", ConflictPolicy.RENAME, ""),
                                 ("Timpa semua", ConflictPolicy.OVERWRITE, "background:#C0392B;color:white;"),
                                 ("Lewati", ConflictPolicy.SKIP, "")):
            b = QPushButton(text)
            if style:
                b.setStyleSheet(style)
            b.clicked.connect(lambda _=False, p=pol: self._pick(p))
            if pol == ConflictPolicy.RENAME:
                b.setDefault(True)
            row.addWidget(b)
        cancel = QPushButton("Batal")
        cancel.clicked.connect(self.reject)
        row.addStretch(1)
        row.addWidget(cancel)
        lay.addLayout(row)

    def _pick(self, pol) -> None:
        self.policy = pol
        self.accept()


class MergeDialog(QDialog):
    """Atur urutan file (urutan = urutan halaman/slide) dan nama hasil gabungan."""

    def __init__(self, paths: list, fmt: str, default_name: str):
        super().__init__()
        _top(self)
        self.fmt = fmt
        self.setWindowTitle(f"Gabung ke {fmt.upper()}")
        self.resize(420, 360)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Urutan file = urutan halaman/slide. Seret, atau pakai tombol Naik/Turun."))
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        for p in paths:
            it = QListWidgetItem(Path(p).name)
            it.setData(Qt.ItemDataRole.UserRole, str(p))
            self.list.addItem(it)
        self.list.setCurrentRow(0)
        lay.addWidget(self.list, 1)
        mv = QHBoxLayout()
        up, down = QPushButton("Naik"), QPushButton("Turun")
        up.clicked.connect(lambda: self._move(-1))
        down.clicked.connect(lambda: self._move(1))
        mv.addWidget(up)
        mv.addWidget(down)
        mv.addStretch(1)
        lay.addLayout(mv)
        row = QHBoxLayout()
        row.addWidget(QLabel("Nama hasil:"))
        self.name_edit = QLineEdit(default_name)
        row.addWidget(self.name_edit, 1)
        row.addWidget(QLabel(f".{fmt}"))
        lay.addLayout(row)
        bb = QDialogButtonBox()
        ok = bb.addButton("Gabung", QDialogButtonBox.ButtonRole.AcceptRole)
        ok.setDefault(True)
        bb.addButton("Batal", QDialogButtonBox.ButtonRole.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _move(self, d: int) -> None:
        r = self.list.currentRow()
        n = r + d
        if r < 0 or not (0 <= n < self.list.count()):
            return
        it = self.list.takeItem(r)
        self.list.insertItem(n, it)
        self.list.setCurrentRow(n)

    def ordered(self) -> list:
        return [Path(self.list.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.list.count())]

    def name(self) -> str:
        n = re.sub(r'[<>:"/\\|?*]+', "_", self.name_edit.text().strip()).strip(" .")
        return n or "gabungan"


class SettingsDialog(QDialog):
    def __init__(self, config):
        super().__init__()
        _top(self)
        self.cfg = config
        self.setWindowTitle("Pengaturan RadialDrop")
        self.setMinimumWidth(500)
        form = QFormLayout()
        self.mouse = QLineEdit(config.get("mouse_trigger"))
        self.mouse.setPlaceholderText("Ctrl  (kosong = nonaktif; contoh: Ctrl+Shift atau Alt)")
        form.addRow("Pemicu mouse (modifier + klik kiri)", self.mouse)
        self.hk_menu = QLineEdit(config.get("hotkey_menu"))
        self.hk_paste = QLineEdit(config.get("hotkey_paste"))
        form.addRow("Hotkey menu (file di clipboard)", self.hk_menu)
        form.addRow("Hotkey paste buffer", self.hk_paste)
        self.orb = QCheckBox("Tampilkan orb pemicu")
        self.orb.setChecked(bool(config.get("show_orb")))
        form.addRow(self.orb)
        self.auto = QCheckBox("Jalankan otomatis saat login Windows")
        self.auto.setChecked(autostart.is_enabled())
        form.addRow(self.auto)
        self.out = QLineEdit(config.get("output_dir"))
        b = QPushButton("...")
        b.clicked.connect(lambda: self._browse(self.out))
        r = QHBoxLayout()
        r.addWidget(self.out)
        r.addWidget(b)
        form.addRow("Folder output (kosong = folder sumber)", r)
        self.q = QSpinBox()
        self.q.setRange(10, 100)
        self.q.setValue(int(config.get("image_quality")))
        form.addRow("Kualitas kompres gambar (lossy)", self.q)
        self.pdfq = QComboBox()
        self.pdfq.addItems(["screen", "ebook", "printer"])
        self.pdfq.setCurrentText(str(config.get("pdf_quality")))
        form.addRow("Preset kompres PDF (Ghostscript)", self.pdfq)
        self.trash = QCheckBox("Kirim file yang ditimpa ke Recycle Bin dulu")
        self.trash.setChecked(bool(config.get("trash_overwritten")))
        form.addRow(self.trash)
        self.conf = QCheckBox("Konfirmasi sebelum ke Recycle Bin")
        self.conf.setChecked(bool(config.get("confirm_recycle")))
        form.addRow(self.conf)
        self.soffice = QLineEdit(config.get("soffice_path"))
        self.soffice.setPlaceholderText("otomatis")
        self.gs = QLineEdit(config.get("ghostscript_path"))
        self.gs.setPlaceholderText("otomatis")
        form.addRow("Path soffice.exe", self.soffice)
        form.addRow("Path gswin64c.exe", self.gs)
        self.favs = QListWidget()
        for f in config.get("favorites"):
            self.favs.addItem(f)
        self.favs.setMaximumHeight(90)
        fb = QHBoxLayout()
        add = QPushButton("Tambah folder...")
        add.clicked.connect(self._add_fav)
        rm = QPushButton("Hapus terpilih")
        rm.clicked.connect(lambda: [self.favs.takeItem(self.favs.row(i)) for i in self.favs.selectedItems()])
        fb.addWidget(add)
        fb.addWidget(rm)
        fb.addStretch(1)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(QLabel("Folder favorit (muncul di menu Salin/Pindah/Paste):"))
        lay.addWidget(self.favs)
        lay.addLayout(fb)
        self.dep = QLabel()
        self.dep.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.dep)
        self._refresh_deps()
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _refresh_deps(self) -> None:
        tools = Tools.from_config(self.cfg)
        rows = "".join(f"<tr><td><b>{'OK' if ok else 'X'}</b></td><td>{n}</td><td><i>{d}</i></td></tr>"
                       for n, ok, d in dependency_report(tools))
        self.dep.setText(f"<b>Status dependensi</b><table>{rows}</table>")

    def _browse(self, edit: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(self, "Pilih folder", edit.text() or str(Path.home()))
        if d:
            edit.setText(d)

    def _add_fav(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Pilih folder favorit", str(Path.home()))
        if d and d not in [self.favs.item(i).text() for i in range(self.favs.count())]:
            self.favs.addItem(d)

    def _save(self) -> None:
        c = self.cfg
        c.data.update({
            "mouse_trigger": self.mouse.text().strip(),
            "hotkey_menu": self.hk_menu.text().strip(), "hotkey_paste": self.hk_paste.text().strip(),
            "show_orb": self.orb.isChecked(), "output_dir": self.out.text().strip(),
            "image_quality": self.q.value(), "pdf_quality": self.pdfq.currentText(),
            "trash_overwritten": self.trash.isChecked(), "confirm_recycle": self.conf.isChecked(),
            "soffice_path": self.soffice.text().strip(), "ghostscript_path": self.gs.text().strip(),
            "favorites": [self.favs.item(i).text() for i in range(self.favs.count())],
        })
        c.save()
        try:
            autostart.set_enabled(self.auto.isChecked())
        except Exception:
            pass
        self.accept()

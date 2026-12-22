# Radial-Drop-Menu Windows 10/11
Aplikasi untuk mengolah file dengan cepat: drop file ke dropzone, lalu pilih aksinya lewat menu melingkar (radial menu).
Pilih file di Explorer lalu **Ctrl + klik kiri** (atau drag file ke orb, atau hotkey) -> muncul **donat 6 slot**
di kursor: **Convert, Gabung, Kompres, Salin, Pindah, Hapus**. Tengah donat = batal.
Slot bertanda `>` membuka submenu (mis. Gabung > PDF / PPTX / DOCX / Teks).

## 1. Arsitektur & stack
Berikut ini arsitektur & stack yang digunakan serta bagaimanan alur aplikasinya
## Arsitektur & Stack

| Komponen | Teknologi |
|---|---|
| Bahasa | Python 3.10-3.13 (64-bit) |
| Antarmuka | PySide6 (Qt 6) + QPainter |
| Gambar | Pillow |
| PDF & dokumen | PyMuPDF, pdf2docx, python-pptx |
| Arsip | zipfile (bawaan), py7zr |
| Recycle Bin | send2trash |
| Integrasi Windows | pywin32 |
| Opsional | LibreOffice, Ghostscript |

### Alur Aplikasi

```text
Ctrl+klik di Explorer ──┐
Drag file ke orb ───────┼──> RadialMenu ──> Controller ──> JobThread ──> Services
Hotkey + clipboard ─────┘                                                   │
                              Toast / Dialog <───────── TaskResult <────────┘
```

- `ui/` hanya mengurus tampilan.
- `services/` berisi logika file, tidak bergantung pada Qt, dan dites dengan pytest.


### Pemicu mouse (Ctrl + klik kiri)
- Hook mouse global (WH_MOUSE_LL) mendeteksi Ctrl + klik tanpa drag, lalu membaca file terpilih lewat `Shell.Application` (pywin32). Klik tetap diteruskan ke Explorer (tidak ditelan).
- **Bentrok:** Ctrl+klik di Explorer juga dipakai untuk memilih banyak file. Tiap Ctrl+klik akan memunculkan donat untuk pilihan saat itu. Untuk memilih banyak file lebih nyaman, ganti pemicu di Pengaturan (mis. `Alt`, `Ctrl+Alt`) atau kosongkan untuk menonaktifkan.
- Hanya jendela **Explorer** (bukan Desktop). Win11 bertab: diambil tab pertama yang punya pilihan.
- Antivirus ketat kadang memblokir hook mouse; bila gagal muncul toast peringatan, gunakan hotkey/orb.
 
### Batasan konversi & gabung
| Sumber -> Target | Mesin | Catatan |
|---|---|---|
| Gambar -> PNG/JPG/WEBP/PDF | Pillow | Transparansi diratakan ke putih saat ke JPG |
| PDF -> PNG/JPG/WEBP | PyMuPDF | >1 halaman -> folder `nama_png\page_001.png` |
| PDF -> DOCX | pdf2docx | Bukan OCR (PDF scan tidak jadi teks) |
| PDF -> PPTX | PyMuPDF + python-pptx | Slide berisi gambar halaman (tidak bisa diedit sebagai teks) |
| DOCX/PPTX/XLSX/ODT... -> PDF | LibreOffice | **Wajib terpasang** |
| **Gabung** PDF/PPTX/DOCX | PyMuPDF (+ LibreOffice untuk file Office) | Masukan: foto, PDF, dokumen Office. Urutan diatur di dialog |
| **Gabung** Teks | bawaan | txt, md, csv, log, json; diberi header nama file |

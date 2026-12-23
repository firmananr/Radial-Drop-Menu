# RadialDrop - Radial Drop Menu untuk Windows 10/11

Aplikasi untuk mengolah file dengan cepat: pilih file di Explorer, lalu
**Ctrl + klik kiri** (atau tekan hotkey, atau drag file ke orb yang opsional)
dan pilih aksinya lewat menu melingkar (donat) 6 slot: **Convert, Gabung,
Kompres, Salin, Pindah, Hapus**. Tengah donat = batal. Slot bertanda `>`
membuka submenu (mis. Gabung > PDF / PPTX / DOCX / Teks).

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

## 2. Struktur folder
```text
radialdrop_project/
|-- radialdrop/
|   |-- services/
|   |   |-- __init__.py
|   |   |-- buffer.py
|   |   |-- common.py
|   |   |-- compressor.py
|   |   |-- converter.py
|   |   |-- deleter.py
|   |   |-- external.py
|   |   |-- merger.py
|   |   `-- transfer.py
|   |-- ui/
|   |   |-- __init__.py
|   |   |-- dialogs.py
|   |   |-- orb.py
|   |   |-- radial_menu.py
|   |   |-- theme.py
|   |   `-- toast.py
|   |-- __init__.py
|   |-- app.py
|   |-- autostart.py
|   |-- config.py
|   |-- controller.py
|   |-- hotkey.py
|   |-- logging_setup.py
|   |-- models.py
|   |-- mousehook.py
|   |-- winshell.py
|   `-- worker.py
|-- scripts/
|   |-- autostart.ps1
|   `-- create_shortcut.ps1
|-- tests/
|   |-- __init__.py
|   |-- test_merge.py
|   `-- test_services.py
|-- build_exe.bat
|-- main.py
|-- NOTICE.md
|-- README.md
|-- requirements-dev.txt
|-- requirements.txt
|-- run.bat
|-- run_silent.bat
`-- setup.bat
```
 
## 3. Instalasi
1. Python 3.10-3.13 **64-bit** (centang Add python.exe to PATH; `py --version` harus jalan).
2. Opsional: LibreOffice (DOCX/PPTX -> PDF dan gabung file Office), Ghostscript (kompres PDF lebih kuat).
3. Dobel-klik `setup.bat` (membuat `.venv`, memasang dependensi termasuk pywin32).
4. Jalankan `run_silent.bat` (tanpa console) atau `run.bat` (untuk debug).
5. Shortcut: `powershell -ExecutionPolicy Bypass -File scripts\create_shortcut.ps1`
6. Autostart: `powershell -ExecutionPolicy Bypass -File scripts\autostart.ps1` (atau centang di Pengaturan).
7. Cek dependensi: klik kanan ikon tray > Cek dependensi.
 
## 4. Cara pakai & tes
- **Ctrl+klik** file di Explorer -> donat muncul di kursor. Klik slot (atau tekan 1-6), Esc/klik di luar = tutup.
- **Convert**: foto.png -> JPG. **Gabung**: pilih beberapa foto -> Ctrl+klik -> Gabung > PDF -> atur urutan & nama -> Gabung.
- **Kompres**: beberapa file -> ZIP; folder -> 7z; JPG -> Gambar lossy.
- **Hapus**: Recycle Bin (konfirmasi); Permanen (wajib centang pengertian).
- **Salin**: Clipboard lalu Ctrl+V di Explorer, atau `Ctrl+Alt+V` untuk pilih folder. **Pindah**: Pilih folder; coba nama bentrok.
- Tes logika: `pip install pytest` lalu `python -m pytest -q tests`.

## 5. Troubleshooting
- **Ctrl+klik tidak memunculkan donat**: pastikan jendelanya Explorer (bukan Desktop), pywin32 terpasang (`pip install pywin32`), dan Pemicu mouse tidak kosong di Pengaturan. Aplikasi sumber yang dijalankan sebagai admin tidak bisa dibaca dari proses non-admin (UIPI): jalankan RadialDrop sebagai admin juga.
- **Donat muncul tiap Ctrl+klik saat memilih banyak file**: ganti pemicu ke `Alt` atau `Ctrl+Alt`.
- **Donat tidak muncul saat drag ke orb**: UIPI (lihat atas) atau aplikasi layar penuh eksklusif. Pakai hotkey.
- **DPI scaling**: Qt6 per-monitor DPI aware. Bila buram/bergeser: Properties exe > Compatibility > Change high DPI settings.
- **Hotkey gagal**: kombinasi dipakai aplikasi lain; ubah di Pengaturan.
- **LibreOffice tidak ditemukan**: install atau isi path soffice.exe di Pengaturan. Konversi pertama bisa 10-30 detik.
- **Dialog pilih folder di belakang**: alt-tab; terjadi bila fokus dicuri aplikasi lain.
- **Gagal ke Recycle Bin**: drive jaringan/USB sering tak punya; pakai hapus permanen (dengan konfirmasi).
- Log: tray > Buka file log (`%APPDATA%\RadialDrop\logs\radialdrop.log`).
 
## Lisensi & disclaimer
- Lisensi proyek: karena memakai PyMuPDF dan pdf2docx. Daftar pihak ketiga ada di `NOTICE.md`.
- Perangkat lunak ini diberikan **apa adanya, tanpa jaminan apa pun**. Hapus permanen, timpa, dan pindah file dapat menyebabkan
  kehilangan data. Gunakan salinan file untuk mencoba dan tanggung sendiri risikonya.
- Tidak ada pengumpulan atau pengiriman data: aplikasi tidak memiliki kode jaringan. Hook mouse hanya mendeteksi
  modifier + klik di Explorer dan bukan keylogger; kodenya terbuka untuk diperiksa.
- Proyek eksperimental; belum diuji luas di Windows.

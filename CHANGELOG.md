# Catatan perubahan

## v0.2.1

**Perbaikan izin berkas di macOS (App Sandbox)**
- Izin tulis folder output dan lokasi vault diperiksa **sebelum** memproses, sehingga berkas besar tidak lagi
  selesai diproses lalu gagal disimpan dengan "Operation not permitted".
- Berkas yang isinya tidak dapat dibaca ditandai "Tidak ada izin" di antrean, dengan peringatan dan solusi.
- Folder output dapat diseret dari Finder (jalur izin alternatif bila jendela pemilih bermasalah).
- Galat izin ditampilkan sebagai pesan berbahasa Indonesia yang menjelaskan langkah perbaikan.

**Lainnya**
- Dialog peringatan terbaca di mode gelap macOS (palet terang tetap; sebelumnya teks abu-abu di latar gelap).
- Folder kerja sementara hanya dibuat bila perlu dan dibersihkan, termasuk sisa sesi yang dipaksa keluar.
- CI: uji macOS arm64 cukup di Python 3.12 (antrean runner arm64 GitHub sering penuh).

## v0.2.0

**Aplikasi desktop (PySide6)** — alur Berkas → Profil → Tinjau → Simpan & vault → Laporan, plus Pulihkan,
Model NER, dan Keamanan jaringan. Tema SADASA Academy. Proses berat berjalan di latar belakang dengan progres
dan tombol batal.

**Inventaris field & field manual**
- Tab Field: per kolom — kategori, teknik, sumber keputusan, persen terisi/unik, contoh tersamar.
- Peringatan kolom berpotensi pengenal (nilai ≥ 90% unik berbentuk kode, tidak dianonimkan).
- Field manual (nama kolom, header, regex), pola nilai, aturan teks bebas per kategori.
- Rencana YAML (`--rencana`, `--tulis-rencana`, `--kolom`, `--abaikan-kolom`) dan templat otomatis berdasarkan
  sidik header.

**Kategori baru**: `pengenal_investor` (SID/SRE/RDN — umum, pseudonim) dan `pengenal_lain`.

**Perbaikan**
- Masking menyamarkan semua huruf & angka kecuali 4 karakter terakhir (sebelumnya huruf tetap terlihat).
- Excel: shared string disalin per sel saat diubah, sehingga nilai sama di kolom yang dibiarkan tidak ikut berubah.
- CSV: sel yang tidak diubah ditulis byte demi byte (termasuk gaya `="0812…"`).
- Header "Nama Investor", "Alamat 1", "No. Telp. 2" dikenali; label "Nama" wajib diikuti ":".
- Kinerja: segmen dibuat malas dan hasil deteksi nilai berulang di-cache.

**Packaging**: `.app` dengan App Sandbox tanpa entitlement jaringan (ad-hoc signing), `.dmg` arm64 & x86_64 lewat
GitHub Actions, checksum SHA-256 dan tanda tangan Sigstore.

## v0.1.0

Mesin inti, profil UU PDP (48 jenis) & ISO/IEC 27001:2022, adapter DOCX/XLSX/CSV/TXT/JSON level XML, vault
AES-256-GCM + Argon2id, verifier, laporan audit tanpa PII, kill switch jaringan, CLI berbahasa Indonesia.

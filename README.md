# sadasanonim

**Anonimisasi dokumen berbasis UU PDP dan ISO/IEC 27001 — offline, format tetap terjaga.**

sadasanonim memindai dokumen Word, Excel, CSV, teks, dan JSON untuk menemukan data pribadi dan
informasi sensitif, lalu menggantinya tanpa merusak format: tebal-miring, tabel, rumus, sheet
tersembunyi, grafik, dan struktur berkas tetap seperti aslinya.

> Status: **v0.1 — mesin inti & CLI**. Aplikasi desktop (GUI) sedang dikembangkan. [English summary](README.en.md)

---

## Prinsip

| | |
|---|---|
| **100% offline** | Tidak ada koneksi jaringan. Kill switch di dalam proses memblokir TCP/UDP; di macOS, App Sandbox tanpa izin jaringan menambah lapisan di level sistem operasi. |
| **Format dijaga** | Berkas Office diolah langsung di level XML. Hanya teks yang diganti; bagian lain disalin byte demi byte. |
| **Berkas asli tidak pernah ditimpa** | Hasil selalu berkas baru berakhiran `_anon`. |
| **Jujur soal status hukum** | Pseudonimisasi (dengan vault pemulihan) ≠ anonimisasi. Laporan audit menandai hasil pseudonim sebagai tetap Data Pribadi. |
| **Laporan tanpa data pribadi** | Laporan dan log audit hanya memuat jenis, jumlah, lokasi struktural, dan hash. |

## Yang dideteksi

**Profil UU PDP** — 48 jenis data pribadi (inventarisasi operasional) + tanggal lahir dan NPWP,
dengan klasifikasi *umum* dan *spesifik* (Pasal 4). 18 jenis spesifik (kesehatan, biometrik,
genetika, catatan kejahatan, data anak, keuangan pribadi) dikunci ke teknik yang tidak dapat dipulihkan.

**Profil ISO/IEC 27001:2022** — PII inti (A.5.34) ditambah kredensial & secret, hostname/IP internal,
URL internal, ID karyawan/CIF/nomor kontrak, label klasifikasi (A.5.12), dan kata kunci kustom.

Kedua profil bisa dipakai sendiri-sendiri atau digabung. Lihat semua kategori:

```bash
sadasanonim profil
```

### Cara deteksi

| Sinyal | Contoh | Confidence |
|---|---|---|
| Label eksplisit | `NIK: …`, `Nama Lengkap: …`, `Agama: …` | 0,90–0,98 |
| Pola + validator | NIK (kode wilayah + tanggal lahir), Luhn kartu/IMEI, format NPWP | 0,80–0,95 |
| Header kolom | Kolom "No. HP" → seluruh isi sel nomor telepon | 0,85–0,97 |
| Kamus + kapitalisasi | Nama umum Indonesia, istilah medis/hukum | 0,45–0,75 |
| Model NER (opsional, v0.2) | Nama & lokasi di teks bebas | — |

Temuan di bawah ambang (default 0,60) tidak diproses otomatis dan muncul sebagai "perlu ditinjau".

### Teknik

`redaksi` · `masking` (sisakan 4 digit terakhir) · `generalisasi` (tanggal lahir → dekade, alamat → kota,
saldo → rentang) · `pseudonim` (`[NAMA_001]`, konsisten antarberkas) · `sintetis` · `hmac` · `biarkan`

## Format

| Format | Cakupan |
|---|---|
| **DOCX** | Isi, tabel (header tabel jadi konteks), kotak teks, header/footer, catatan kaki, komentar, tracked changes, kode field, hyperlink, judul dokumen, label grafik, objek tertanam |
| **XLSX** | Semua sheet (termasuk tersembunyi), shared/inline strings, angka panjang (NIK sebagai angka), tanggal lahir, komentar & threaded comments, header/footer cetak, teks shape, cache pivot, label grafik, hyperlink |
| **CSV/TSV** | Pemisah, encoding, BOM, dan akhir baris dipertahankan |
| **TXT/MD** | Encoding & akhir baris dipertahankan |
| **JSON/JSONL** | Struktur & urutan kunci dipertahankan; nama kunci jadi konteks |
| `.doc/.xls/.rtf/.odt/.ods` | Dikonversi lewat LibreOffice (bila terpasang) |

Metadata yang dibersihkan: penulis, pengubah terakhir, perusahaan, manajer, properti kustom, thumbnail,
nama penulis komentar/revisi, path templat. Gambar tertanam diganti placeholder berukuran sama.

## Instalasi

```bash
pipx install sadasanonim            # setelah rilis di PyPI
# atau dari source:
git clone <repo> && cd sadasanonim
pip install -e ".[dev]"
```

Python ≥ 3.10. Berjalan di macOS (Apple Silicon & Intel), Windows, dan Linux.

## Pemakaian (CLI)

```bash
# 1. Pindai — tampilkan temuan (nilai selalu tersamar)
sadasanonim pindai laporan.docx data_nasabah.xlsx

# 2. Anonimkan — dengan vault pemulihan dan laporan audit
sadasanonim anonimkan laporan.docx data_nasabah.xlsx -o hasil/ \
    --vault /Volumes/USB-AMAN/sesi.snvault --laporan keduanya \
    --whitelist "PT Bank Contoh Tbk" --kata-kunci "Proyek Garuda"

# 3. Pulihkan nilai asli (hanya kategori yang reversible)
sadasanonim pulihkan hasil/data_nasabah_anon.xlsx --vault /Volumes/USB-AMAN/sesi.snvault -o pulih/

# Lain-lain
sadasanonim profil --profil uu_pdp          # daftar kategori
sadasanonim uji-jaringan                    # self-test: koneksi harus diblokir
sadasanonim anonimkan … --teknik nama_lengkap=sintetis --ambang 0.7 --preset preset.yaml
```

Contoh preset: [`examples/preset_kirim_ke_vendor.yaml`](examples/preset_kirim_ke_vendor.yaml).

## Vault pemulihan

- Berkas `.snvault`: AES-256-GCM, kunci diturunkan dengan Argon2id (64 MiB, 3 iterasi) dari password
  (minimal 12 karakter). Password tidak pernah disimpan.
- Header vault diautentikasi; perubahan sekecil apa pun membuat vault ditolak.
- Vault diikat ke hash SHA-256 berkas hasil; pemulihan memberi peringatan bila berkas sudah berubah.
- Kredensial/secret tidak pernah masuk vault. Data spesifik tidak reversible kecuali dibuka
  kuncinya secara eksplisit, dan hal itu tercatat di laporan.
- **Simpan vault terpisah dari berkas hasil**, dan kelola seperti data pribadi spesifik.

## Batasan yang perlu diketahui

- Deteksi otomatis tidak pernah 100%. Gunakan langkah tinjau (GUI) atau `pindai` sebelum berbagi berkas.
- Tanpa model NER, nama di teks bebas hanya terdeteksi bila diawali label/sapaan atau cocok dengan kamus.
- Isi gambar tidak dianalisis; gambar hanya bisa dihapus/diganti seluruhnya. Gambar vektor (EMF/WMF) dilaporkan untuk ditinjau.
- Kode makro VBA tidak dipindai (dilaporkan).
- Nama sheet Excel tidak diubah (mengubahnya dapat merusak rumus).
- CSV ditulis ulang dengan kutipan minimal; isi sel tidak berubah selain yang dianonimkan.
- Nilai cache rumus Excel dihapus agar tidak membocorkan data lama; Excel menghitung ulang saat dibuka.
- Alat ini membantu kepatuhan, tetapi tidak menggantikan dasar pemrosesan yang sah, DPIA, dan tata kelola data.

## Struktur

```
sadasanonim/
├── profiles/       uu_pdp.yaml, iso27001.yaml — kategori, teknik default, alias header kolom
├── detectors/      rules.py (regex + validator + kamus), header.py, validators.py
├── dictionaries/   kamus nama, istilah medis/hukum, wilayah (lihat SUMBER.md)
├── adapters/       docx.py, xlsx.py (level XML), text.py (TXT/CSV/JSON), ooxml.py
├── transform.py    teknik anonimisasi
├── vault.py        vault pemulihan terenkripsi
├── engine.py       pindai → anonimkan → verifikasi → pulihkan
├── report.py       laporan audit HTML/JSON & log audit
├── network.py      kill switch jaringan + self-test
└── cli.py
```

## Peta jalan

- [x] v0.1 — Mesin inti, profil UU PDP & ISO 27001, DOCX/XLSX/CSV/TXT/JSON, vault, verifier, laporan, CLI
- [ ] v0.2 — Aplikasi desktop (PySide6): tinjau temuan, panel keamanan jaringan, .dmg arm64 & x86_64
- [ ] v0.2 — Modul NER opsional (ONNX, diunduh terpisah, diverifikasi SHA-256 + Sigstore)
- [ ] v0.3 — PDF & PPTX, Windows & Linux (Flatpak tanpa jaringan), analisis k-anonymity

## Kontribusi

Lihat [CONTRIBUTING.md](CONTRIBUTING.md). **Jangan pernah melampirkan dokumen berisi data nyata** di
issue atau pull request — gunakan data sintetis. Laporkan kerentanan secara privat: [SECURITY.md](SECURITY.md).

## Lisensi

[Apache License 2.0](LICENSE).

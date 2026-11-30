# sadasanonim

Aplikasi *offline* untuk mendeteksi dan menyamarkan data pribadi pada dokumen kerja (DOCX, XLSX, CSV, teks, dan JSON) mengacu pada UU Pelindungan Data Pribadi (UU No. 27 Tahun 2022) dan kendali privasi ISO/IEC 27001:2022.

Berkas Word dan Excel diolah langsung di level XML. Tabel, rumus, *sheet* tersembunyi, grafik, dan tata letak tetap utuh seperti dokumen aslinya.

Rilis saat ini: **v0.2** (aplikasi desktop macOS dan CLI). Ringkasan dalam bahasa Inggris tersedia di [README.en.md](README.en.md).

![Demo alur kerja aplikasi desktop sadasanonim](docs/media/demo.gif)

*Alur kerja lengkap di aplikasi desktop: pilih berkas, atur profil UU PDP & ISO 27001, tinjau deteksi per kolom, simpan hasil, hingga laporan audit tanpa PII.*

## Prinsip keamanan dan rancangan

| Prinsip | Penerapan |
|---|---|
| **Sepenuhnya *offline*** | Aplikasi tidak membuka koneksi jaringan. *Kill switch* di level proses memblokir panggilan TCP/UDP, sementara di macOS App Sandbox ikut mengunci akses jaringan dari sistem operasi. |
| **Format berkas tetap utuh** | Dokumen Office disunting langsung di level XML. Hanya teks sensitif yang diubah; tabel, rumus, gaya huruf, dan komponen biner disalin *byte* demi *byte*. |
| **Berkas asli tidak pernah ditimpa** | Hasil pemrosesan selalu disimpan sebagai berkas baru berakhiran `_anon`. |
| **Status hukum dinyatakan jelas** | Pseudonimisasi yang disertai *vault* pemulihan berbeda dari anonimisasi permanen. Laporan audit tetap menandai hasil pseudonim sebagai Data Pribadi sesuai UU PDP. |
| **Laporan dan log tanpa data pribadi** | Laporan audit dan catatan riwayat hanya memuat kategori, jumlah temuan, lokasi struktural, dan *hash* berkas, tanpa menyalin isi data pribadi yang dipindai. |

## Profil regulasi dan kategori data

**Profil UU PDP** mencakup 48 kategori data pribadi dari inventarisasi operasional, ditambah tanggal lahir dan NPWP. Seluruhnya dibagi ke dalam data umum dan data spesifik sesuai Pasal 4 UU No. 27/2022. Sebanyak 18 kategori data spesifik (antara lain catatan kesehatan, data biometrik, catatan kejahatan, data anak, dan data keuangan pribadi) secara bawaan dikunci ke teknik penyamaran permanen agar tidak bisa dipulihkan kembali.

**Profil ISO/IEC 27001:2022** mencakup data identitas pribadi inti (A.5.34), kredensial dan *secret*, IP atau *hostname* internal, URL intranet, nomor ID karyawan/CIF/kontrak, label klasifikasi informasi (A.5.12), serta kata kunci kustom.

Kedua profil bisa dipakai terpisah atau digabungkan. Untuk melihat daftar lengkapnya lewat terminal:

```bash
sadasanonim profil
```

### Cara deteksi

| Sinyal | Contoh | Tingkat keyakinan |
|---|---|---|
| Label eksplisit | `NIK: ...`, `Nama Lengkap: ...`, `Agama: ...` | 0,90–0,98 |
| Pola dan validator | NIK (kode wilayah dan tanggal lahir), cek Luhn kartu bank/IMEI, format NPWP | 0,80–0,95 |
| *Header* kolom tabel | Kolom "No. HP" menandai seluruh isi sel di bawahnya | 0,85–0,97 |
| Kamus dan kapitalisasi | Daftar nama umum Indonesia, istilah medis, istilah hukum | 0,45–0,75 |
| Model NER (opsional) | Nama orang dan lokasi di dalam paragraf bebas | Belum aktif |

Temuan dengan skor di bawah ambang bawaan (0,60) tidak diubah otomatis, melainkan masuk ke daftar tinjauan manual.

### Teknik penyamaran

| Teknik | Cara kerja |
|---|---|
| `redaksi` | Menghapus teks atau menggantinya dengan label penanda, seperti `[DIREDAKSI]`. |
| `masking` | Menyamarkan sebagian karakter dan menyisakan empat karakter terakhir. |
| `generalisasi` | Menurunkan ketelitian nilai (tanggal lahir jadi dekade, alamat jalan jadi kota, saldo jadi rentang nominal). |
| `pseudonim` | Mengganti nilai dengan kode samaran yang konsisten lintas berkas, seperti `[NAMA_001]`. |
| `sintetis` | Mengganti nilai asli dengan data tiruan yang tampak realistis. |
| `hmac` | Menyamarkan nilai memakai *hash* kriptografis berbasis kunci rahasia. |
| `biarkan` | Mempertahankan nilai asli tanpa diubah. |

## Format berkas yang didukung

| Format | Komponen yang diproses |
|---|---|
| **DOCX** | Paragraf, tabel (*header* tabel dibaca sebagai konteks), kotak teks, *header* dan *footer*, catatan kaki, komentar, *tracked changes*, *field code*, tautan, judul dokumen, label grafik, dan objek tertanam. |
| **XLSX** | Seluruh *sheet* (termasuk *sheet* tersembunyi), *shared string* dan *inline string*, angka panjang (seperti NIK berformat angka), tanggal lahir, komentar dan *threaded comments*, *header* dan *footer* cetak, teks di *shape*, *cache* tabel *pivot*, label grafik, dan tautan. |
| **CSV / TSV** | Pemisah kolom, *encoding*, BOM, dan akhiran baris dipertahankan. |
| **TXT / MD** | *Encoding* dan akhiran baris dipertahankan. |
| **JSON / JSONL** | Struktur bersarang dan urutan kunci tetap utuh; nama kunci dibaca sebagai konteks kategori. |
| **Format lama** (`.doc`, `.xls`, `.rtf`, `.odt`, `.ods`) | Dikonversi otomatis lewat LibreOffice jika sudah terpasang di komputer. |

Metadata dokumen ikut dibersihkan: penulis, penyunting terakhir, nama perusahaan, manajer, properti kustom, *thumbnail*, nama penulis komentar atau revisi, serta *path* templat. Gambar yang tertanam di dalam dokumen diganti gambar polos berukuran sama agar tata letak halaman tidak bergeser.

## Cara memasang

### Aplikasi desktop macOS

Unduh berkas `.dmg` dari halaman [Releases](https://github.com/Sadasa-Academy/sadasanonim/releases):
- Mac Apple Silicon (M1–M4): `sadasanonim-<versi>-macos-arm64.dmg`
- Mac Intel: `sadasanonim-<versi>-macos-x86_64.dmg`

Buka berkas `.dmg`, lalu seret ikon `sadasanonim` ke folder **Applications**.

Karena proyek sumber terbuka ini belum memakai sertifikat berbayar Apple Developer (*notarization*), macOS akan memblokir aplikasi saat pertama kali dibuka:
1. Buka `sadasanonim` sampai peringatan macOS muncul, lalu tutup dialognya.
2. Masuk ke **System Settings** > **Privacy & Security**.
3. Gulir ke bawah sampai terlihat keterangan `sadasanonim`, lalu klik **Open Anyway**.
4. Konfirmasi sekali. Setelah itu aplikasi bisa dibuka seperti biasa.

Untuk lingkungan kerja dengan aturan kepatuhan ketat, verifikasi dulu keaslian paketnya:

```bash
shasum -a 256 -c SHA256SUMS.txt --ignore-missing
python -m pip install sigstore
python -m sigstore verify github --cert-identity-regexp "https://github.com/Sadasa-Academy/sadasanonim/.*" \
    --bundle sadasanonim-0.2.1-macos-arm64.dmg.sigstore.json sadasanonim-0.2.1-macos-arm64.dmg
```

### Dari kode sumber

Bisa dijalankan di macOS, Windows, dan Linux dengan Python 3.10 atau lebih baru:

```bash
git clone https://github.com/Sadasa-Academy/sadasanonim
cd sadasanonim
python -m venv .venv
```

Aktifkan lingkungan virtual:
- macOS dan Linux: `source .venv/bin/activate`
- Windows: `.venv\Scripts\activate`

Pasang dependensi dan jalankan pengujian:

```bash
python -m pip install -e ".[gui,dev]"
python -m pytest -q          # pastikan semua pengujian lulus
sadasanonim-gui              # buka aplikasi desktop
sadasanonim --help           # lihat perintah CLI
```

Di macOS, paket installer `.dmg` mandiri bisa dibangun lewat skrip `bash packaging/macos/build_dmg.sh`.

### Izin berkas di macOS

Versi `.app` berjalan di dalam App Sandbox tanpa izin jaringan. Aplikasi hanya bisa membaca dan menulis berkas di folder yang dipilih langsung lewat Finder atau lewat seret-lepas (*drag and drop*):

- Berkas masukan: klik **Pilih berkas…** atau seret dokumen langsung dari Finder.
- Folder *output*: klik **Ganti…** atau seret folder tujuan dari Finder ke kolom folder *output*.
- Izin baca dan tulis dicek sebelum pemrosesan dimulai. Berkas yang belum punya izin akan ditandai `"Tidak ada izin"`.

Jika muncul pesan `"Operation not permitted"`, biasanya jendela pemilih berkas gagal memuat *sidebar* Finder setelah aplikasi sempat ditutup paksa. Cara mengatasinya:
- Seret berkas atau folder langsung dari Finder ke jendela aplikasi, atau
- Tutup aplikasi, hentikan proses `openAndSavePanelService` lewat Activity Monitor (atau mulai ulang Mac), lalu buka `sadasanonim` lagi.

Menjalankan aplikasi langsung dari kode sumber (`sadasanonim-gui`) tidak terkena pembatasan App Sandbox ini.

## Penggunaan aplikasi desktop

Alur kerja di aplikasi desktop dibagi menjadi lima langkah: **Berkas**, **Profil & kategori**, **Tinjau deteksi**, **Simpan & vault**, dan **Laporan audit**. Di bilah samping juga tersedia menu **Pulihkan** untuk mengembalikan data asli, **Model NER**, dan **Keamanan jaringan**.

Fitur utama di tahap peninjauan:
- **Tab Field** (tampilan bawaan untuk CSV dan Excel) menampilkan daftar kolom lengkap dengan kategori, teknik penyamaran, persentase nilai unik, dan contoh hasil samar. Pengguna bisa memilih kolom mana yang diproses, mengganti tekniknya, klik kanan untuk menerapkan aturan ke semua kolom sekaligus, atau menambahkan definisi kolom manual dan pola *regex*. Kolom yang terlihat seperti pengenal unik tetapi belum disamarkan akan diberi tanda peringatan.
- **Tab Temuan** (tampilan bawaan untuk Word dan teks) menampilkan tiap temuan di dalam konteks kalimatnya. Pengguna bisa menerima atau menolak per temuan, melihat pratinjau teks yang disorot, serta menandai teks secara manual.
- **Templat struktur berkas** menyimpan aturan kolom yang sudah disusun. Jika ada berkas lain dengan susunan kolom yang sama persis, aturan tersebut langsung dipakai otomatis.
- **Keamanan jaringan** menampilkan status App Sandbox, *kill switch*, *firewall* macOS, deteksi aplikasi pemantau jaringan (seperti LuLu atau Little Snitch), serta tombol uji mandiri (*self-test*).

### Tangkapan layar

| Profil & kategori — Identitas (UU PDP) | Profil & kategori — Data spesifik & ISO/IEC 27001 |
|---|---|
| ![Profil dan kategori identitas UU PDP](docs/media/profil-uu-pdp.jpg) | ![Profil data spesifik keuangan dan ISO 27001](docs/media/profil-iso27001.jpg) |

**Laporan audit & pemeriksaan keamanan (tanpa menyalin data pribadi):**

![Laporan audit sadasanonim](docs/media/laporan-audit.jpg)

## Rencana penyamaran berbasis YAML

Pengaturan pemrosesan kolom bisa disimpan dan dibagikan lewat berkas rencana berformat YAML, baik untuk CLI maupun aplikasi desktop:

```bash
# 1. Pindai dan tampilkan inventaris kolom
sadasanonim pindai data.csv

# 2. Simpan inventaris ke berkas rencana yang bisa diedit
sadasanonim pindai data.csv --tulis-rencana rencana.yaml

# 3. Jalankan penyamaran memakai berkas rencana
sadasanonim anonimkan data.csv -o hasil/ --rencana rencana.yaml

# 4. Alternatif tanpa berkas rencana: tentukan aturan kolom langsung di perintah
sadasanonim anonimkan data.csv -o hasil/ \
    --kolom "Nomor SID=pengenal_investor" \
    --abaikan-kolom "Kewarganegaraan"

# 5. Simpan struktur berkas sebagai templat
sadasanonim pindai data.csv --simpan-templat "KSEI - Daftar Pemegang Rekening"
```

Contoh isi `rencana.yaml`:

```yaml
field:
  "Nama Investor":   {kategori: nama_lengkap, teknik: pseudonim}
  "Nomor SID":       {kategori: pengenal_investor, teknik: pseudonim}
  "Kewarganegaraan": biarkan
  "re:^Catatan":     {kategori: pengenal_lain, teknik: redaksi}
teks_bebas:
  riwayat_penyakit: redaksi
pola_nilai:
  - {regex: "IDD\\w{10,}", kategori: pengenal_investor}
```

Urutan prioritas aturan saat pemrosesan:
1. Pilihan manual pengguna per temuan.
2. Aturan kolom spesifik di berkas rencana (`field`).
3. Aturan teks bebas (`teks_bebas`).
4. Hasil deteksi otomatis sistem.

## Penggunaan lewat CLI

```bash
# 1. Pindai dokumen dan tampilkan ringkasan temuan (nilai di layar tetap disamarkan)
sadasanonim pindai laporan.docx data_nasabah.xlsx

# 2. Anonimkan berkas disertai vault pemulihan dan laporan audit
sadasanonim anonimkan laporan.docx data_nasabah.xlsx -o hasil/ \
    --vault /Volumes/USB-AMAN/sesi.snvault --laporan keduanya \
    --whitelist "PT Bank Contoh Tbk" --kata-kunci "Proyek Garuda"

# 3. Pulihkan nilai asli dari dokumen tersamar (khusus kategori yang bisa dipulihkan)
sadasanonim pulihkan hasil/data_nasabah_anon.xlsx \
    --vault /Volumes/USB-AMAN/sesi.snvault -o pulih/

# Perintah lain
sadasanonim profil --profil uu_pdp          # tampilkan daftar kategori regulasi
sadasanonim uji-jaringan                    # uji mandiri isolasi jaringan (koneksi wajib diblokir)
sadasanonim anonimkan data.csv -o hasil/ \
    --teknik nama_lengkap=sintetis --ambang 0.7 --preset preset.yaml
```

Contoh berkas preset tersedia di [`examples/preset_kirim_ke_vendor.yaml`](examples/preset_kirim_ke_vendor.yaml).

## *Vault* pemulihan

Jika nilai asli masih perlu dikembalikan di kemudian hari, pemetaan data disimpan dalam berkas `.snvault`.

- Berkas `.snvault` dienkripsi memakai **AES-256-GCM**, dengan kunci turunan **Argon2id** (memori 64 MiB, 3 iterasi) dari kata sandi minimal 12 karakter. Kata sandi tidak pernah disimpan di dalam berkas maupun di sistem.
- *Header* *vault* diautentikasi secara kriptografis. Perubahan sekecil apa pun pada berkas membuat proses pembukaan ditolak.
- *Vault* diikat ke *hash* SHA-256 dari berkas hasil penyamaran. Jika isi dokumen hasil sudah disunting setelah diproses, pemulihan akan menampilkan peringatan ketidakcocokan.
- Kredensial dan *secret* tidak pernah masuk ke *vault*. Data pribadi spesifik juga tidak bisa dipulihkan secara bawaan, kecuali pengunciannya sengaja dibuka lewat pengaturan khusus dan dicatat di laporan audit.
- Simpan *vault* di media terpisah dari berkas hasil penyamaran, dan kelola hak aksesnya seketat pengelolaan data pribadi spesifik.

## Batasan teknis

- Deteksi otomatis tidak mungkin 100% tanpa celah. Periksa hasilnya lewat tahap peninjauan di aplikasi desktop atau jalankan `sadasanonim pindai` sebelum membagikan berkas ke pihak luar.
- Tanpa model NER tambahan, nama orang di paragraf bebas hanya terdeteksi jika didahului sapaan atau label, atau terdaftar di kamus nama.
- Isi gambar tidak dipindai dengan OCR. Gambar di dalam dokumen hanya bisa dibiarkan atau diganti seluruhnya dengan gambar polos berukuran sama. Gambar vektor (EMF atau WMF) dicatat di laporan audit untuk diperiksa manual.
- Kode makro VBA tidak dipindai isinya, tetapi keberadaannya tetap dicatat di laporan audit.
- Nama *sheet* Excel tidak diubah supaya rumus antar-*sheet* tidak rusak.
- Berkas CSV ditulis ulang dengan aturan tanda kutip minimal; isi sel di luar data yang disamarkan tidak diubah.
- *Cache* hasil hitung rumus di berkas Excel dibersihkan agar tidak membocorkan nilai lama. Excel akan menghitung ulang nilainya saat berkas dibuka kembali.
- Alat ini membantu sisi teknis pelindungan data. Tanggung jawab atas dasar hukum pemrosesan, Analisis Dampak Pelindungan Data (DPIA), dan tata kelola kepatuhan organisasi tetap berada pada pengguna.

## Struktur kode

```
sadasanonim/
├── profiles/       uu_pdp.yaml, iso27001.yaml (kategori, teknik bawaan, alias header kolom)
├── detectors/      rules.py (regex, validator, kamus), header.py, validators.py
├── dictionaries/   kamus nama, istilah medis, istilah hukum, wilayah (lihat SUMBER.md)
├── adapters/       docx.py, xlsx.py (edit level XML), text.py (TXT/CSV/JSON), ooxml.py
├── transform.py    implementasi teknik penyamaran
├── vault.py        enkripsi dan pengelolaan vault pemulihan
├── engine.py       alur utama: pindai, tinjau, anonimkan, verifikasi, pulihkan
├── report.py       pembuatan laporan audit HTML/JSON dan log audit
├── network.py      kill switch jaringan dan uji mandiri
└── cli.py          antarmuka CLI
```

## Peta jalan

- [x] **v0.1**: Mesin inti, profil UU PDP dan ISO 27001, dukungan DOCX/XLSX/CSV/TXT/JSON, *vault* pemulihan, verifikasi ulang, laporan audit, dan CLI.
- [x] **v0.2**: Aplikasi desktop PySide6, inventaris kolom, aturan kolom manual, rencana YAML dan templat, kategori SID pasar modal, serta paket `.dmg` macOS (Apple Silicon dan Intel).
- [ ] **v0.2.x**: Modul NER opsional berbasis ONNX (diunduh terpisah, diverifikasi dengan SHA-256 dan Sigstore).
- [ ] **v0.3**: Dukungan PDF dan PPTX, paket installer Windows dan Linux (Flatpak tanpa jaringan), serta analisis *k-anonymity*.

## Kontribusi

Panduan kontribusi tersedia di [CONTRIBUTING.md](CONTRIBUTING.md). Saat membuka *issue* atau mengirim *pull request*, gunakan data tiruan atau sintetis saja. Jangan pernah melampirkan dokumen yang memuat data pribadi atau rahasia kerja sungguhan.

Jika menemukan celah keamanan, laporkan secara privat mengikuti petunjuk di [SECURITY.md](SECURITY.md).

## Lisensi

Kode sumber proyek ini berlisensi [Apache License 2.0](LICENSE).

- *Font* **Montserrat** dan **IBM Plex Mono** disertakan di bawah SIL Open Font License 1.1 (`sadasanonim/gui/assets/fonts/OFL-*.txt`). *Font* komersial (Gotham Narrow) tidak dibundel di repositori ini; aplikasi hanya memakainya jika sudah terpasang di sistem pengguna.
- Nama dan logo **SADASA Academy** merupakan merek dagang milik PT Sadasa Akademi Indonesia dan tidak termasuk dalam lisensi Apache-2.0. Pihak yang mendistribusikan ulang *fork* repositori ini sebaiknya mengganti logo dan aset merek tersebut.

<div align="center">

<img src="sadasanonim/gui/assets/sadasa-mark-red.png" alt="Logo sadasanonim" width="76" />

# sadasanonim

**Aplikasi *offline* untuk deteksi, anonimisasi, dan pseudonimisasi dokumen kerja**<br/>
**mengacu pada UU Pelindungan Data Pribadi (UU No. 27/2022) dan ISO/IEC 27001:2022.**

<p>
  <a href="https://github.com/Sadasa-Academy/sadasanonim/releases">
    <img src="https://img.shields.io/github/v/release/Sadasa-Academy/sadasanonim?style=flat-square&color=C40000&label=Rilis" alt="Rilis Terbaru" />
  </a>
  <a href="https://github.com/Sadasa-Academy/sadasanonim/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/Sadasa-Academy/sadasanonim/ci.yml?branch=main&style=flat-square&label=CI" alt="Status CI" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/Lisensi-Apache--2.0-350908?style=flat-square" alt="Lisensi Apache-2.0" />
  </a>
  <img src="https://img.shields.io/badge/Python-%E2%89%A5%203.10-231C1B?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Jaringan-100%25%20Offline-26844A?style=flat-square" alt="100% Offline" />
</p>

<p>
  <a href="#prinsip-keamanan-dan-rancangan">Keamanan</a> &middot;
  <a href="#profil-regulasi-dan-kategori-data">Regulasi &amp; Deteksi</a> &middot;
  <a href="#pemasangan">Pemasangan</a> &middot;
  <a href="#aplikasi-desktop">Aplikasi Desktop</a> &middot;
  <a href="#penggunaan-cli-dan-rencana-yaml">CLI &amp; YAML</a> &middot;
  <a href="#vault-pemulihan">Vault</a> &middot;
  <a href="#kontribusi-dan-kolaborasi">Kontribusi</a> &middot;
  <a href="README.en.md">English</a>
</p>

<br/>

<img src="docs/media/demo.gif" alt="Demo alur kerja aplikasi desktop sadasanonim" width="900" />

<br/>
<sub>Alur kerja lengkap pada aplikasi desktop: pilih berkas, atur profil UU PDP &amp; ISO/IEC 27001, tinjau deteksi per kolom, simpan hasil, hingga laporan audit tanpa PII.</sub>

</div>

---

## Ringkasan Eksekutif

Organisasi sering perlu membagikan dokumen kerja (Word, Excel, CSV, teks, atau JSON) kepada vendor, auditor, mitra riset, maupun layanan analitik, sementara dokumen tersebut masih memuat data pribadi dan informasi rahasia. **`sadasanonim`** menyelesaikan kebutuhan ini sepenuhnya secara lokal di perangkat pengguna — tanpa unggah ke *cloud*, tanpa merusak tata letak maupun rumus dokumen, serta menghasilkan bukti audit yang siap dipertanggungjawabkan.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Sepenuhnya <em>Offline</em> &amp; Terisolasi</strong><br/>
      <em>Kill switch</em> di level proses memblokir panggilan TCP/UDP. Pada macOS, paket <code>.app</code> berjalan di dalam App Sandbox tanpa <em>entitlement</em> jaringan.
    </td>
    <td width="50%" valign="top">
      <strong>Integritas Dokumen Terjaga</strong><br/>
      Berkas DOCX dan XLSX disunting langsung di level XML. Tabel, rumus, grafik, gaya huruf, dan <em>sheet</em> tersembunyi tetap utuh. Berkas asli tidak pernah ditimpa.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Kepatuhan UU PDP &amp; ISO/IEC 27001</strong><br/>
      Mencakup 58 kategori data pribadi dan keamanan informasi. Sebanyak 18 kategori data spesifik (Pasal 4 ayat 2 UU PDP) dikunci ke penyamaran permanen secara bawaan.
    </td>
    <td width="50%" valign="top">
      <strong>Auditabilitas Penuh Tanpa PII</strong><br/>
      Dilengkapi verifikasi ulang otomatis, laporan audit HTML/JSON/PDF bebas data pribadi, serta <em>vault</em> pemulihan terenkripsi <code>AES-256-GCM</code> + <code>Argon2id</code>.
    </td>
  </tr>
</table>

---

## Prinsip Keamanan dan Rancangan

| Prinsip | Penerapan Teknis |
|---|---|
| **Isolasi jaringan penuh** | Tidak ada telemetri, pembaruan otomatis, atau panggilan API eksternal. *Kill switch* jaringan aktif sejak inisialisasi proses dan dapat diuji mandiri melalui `sadasanonim uji-jaringan` maupun menu GUI. |
| **Penyuntingan XML presisi** | Hanya *node* teks sensitif pada dokumen Office yang diganti; rumus, format sel, tabel, dan komponen biner disalin *byte* demi *byte*. *Cache* nilai rumus Excel dibersihkan agar tidak menyisakan nilai lama. |
| **Berkas asli tidak tersentuh** | Hasil pemrosesan selalu ditulis ke berkas baru berakhiran `_anon` di folder tujuan terpisah. |
| **Kejelasan status hukum** | Memisahkan secara tegas antara **pseudonimisasi** (dengan *vault*) dan **anonimisasi permanen** (tanpa *vault*), serta mencatat statusnya pada laporan audit. |
| **Laporan dan log bebas PII** | Laporan audit, catatan riwayat, dan pesan galat hanya memuat kategori, jumlah temuan, lokasi struktural, dan *hash* `SHA-256` berkas — tidak pernah menyalin isi data pribadi yang dipindai. |

> [!IMPORTANT]
> **Catatan kepatuhan UU PDP:** Selama berkas *vault* pemulihan (`.snvault`) masih disimpan, hasil penyamaran berstatus **pseudonim** dan secara hukum tetap merupakan Data Pribadi. Untuk status **anonimisasi permanen**, jalankan pemrosesan tanpa *vault*.

---

## Profil Regulasi dan Kategori Data

| Profil | Ruang Lingkup | Pengendalian Bawaan |
|---|---|---|
| **UU PDP (UU No. 27/2022)** | 48 kategori data pribadi operasional, ditambah tanggal lahir, NPWP, dan pengenal investor pasar modal (SID/SRE/RDN). | Dibagi ke Data Umum dan Data Spesifik (Pasal 4). **18 kategori Data Spesifik** (kesehatan, biometrik, genetika, catatan kejahatan, data anak, keuangan pribadi) dikunci permanen agar tidak masuk ke *vault*. |
| **ISO/IEC 27001:2022** | Data identitas inti (A.5.34), kredensial &amp; *secret*, IP/hostname internal, URL intranet, ID karyawan/CIF/kontrak, label klasifikasi informasi (A.5.12), serta kata kunci kustom. | Kredensial dan *secret* tidak pernah disimpan di *vault* pemulihan. Pembersihan metadata dan verifikasi ulang mengikuti kendali A.8.10 dan A.8.11. |

Kedua profil dapat dipakai secara terpisah maupun digabungkan. Untuk memeriksa daftar lengkap kategori melalui terminal:

```bash
sadasanonim profil
```

### Mekanisme Deteksi

| Sinyal Deteksi | Contoh | Skor Keyakinan |
|---|---|---|
| **Label eksplisit** | `NIK: ...`, `Nama Lengkap: ...`, `Agama: ...` | `0,90 – 0,98` |
| **Pola &amp; validator struktural** | Validasi kode wilayah &amp; tanggal lahir NIK, cek Luhn kartu bank/IMEI, format NPWP | `0,80 – 0,95` |
| ***Header* kolom tabel** | Kolom `"No. HP"` atau `"Nama Investor"` menandai seluruh sel di bawahnya | `0,85 – 0,97` |
| **Kamus lokal &amp; kapitalisasi** | Kamus nama umum Indonesia, wilayah administratif, istilah medis, istilah hukum | `0,45 – 0,75` |
| **Model NER (opsional)** | Deteksi entitas nama orang dan lokasi pada paragraf bebas | *Peta jalan v0.2.x* |

Temuan di bawah ambang bawaan (`0,60`) tidak diubah secara otomatis, melainkan diarahkan ke daftar tinjauan manual.

### Teknik Penyamaran

| Teknik | Cara Kerja | Contoh Transformasi *(Data Fiktif)* |
|---|---|---|
| `redaksi` | Menghapus teks atau menggantinya dengan penanda kategori. | `Budi Santoso` &rarr; `[DIREDAKSI]` |
| `masking` | Menyamarkan huruf/angka dan menyisakan 4 karakter terakhir. | `3273011205900001` &rarr; `************0001` |
| `generalisasi` | Menurunkan granularitas nilai (tanggal &rarr; dekade, alamat &rarr; kota, saldo &rarr; rentang). | `Rp 45.000.000` &rarr; `Rp 10–50 juta` |
| `pseudonim` | Mengganti nilai dengan token konsisten lintas dokumen. | `Budi Santoso` &rarr; `[NAMA_001]` |
| `sintetis` | Mengganti nilai asli dengan data tiruan yang realistis. | `Budi Santoso` &rarr; `Andi Pratama` |
| `hmac` | Menyamarkan nilai memakai *hash* kriptografis berbasis kunci rahasia. | `ID-8821` &rarr; `a9f3c1e8...` |
| `biarkan` | Mempertahankan nilai asli tanpa modifikasi. | `WNI` &rarr; `WNI` |

### Format Berkas yang Didukung

| Format | Komponen yang Diproses |
|---|---|
| **DOCX** | Paragraf, tabel (*header* tabel dibaca sebagai konteks), kotak teks, *header* &amp; *footer*, catatan kaki, komentar, *tracked changes*, *field code*, tautan, judul dokumen, label grafik, dan objek tertanam. |
| **XLSX** | Seluruh *sheet* (termasuk *sheet* tersembunyi), *shared string* &amp; *inline string*, angka panjang (seperti NIK numerik), tanggal lahir, komentar &amp; *threaded comments*, *header*/*footer* cetak, teks di *shape*, *cache* tabel *pivot*, label grafik, dan tautan. |
| **CSV / TSV** | Pemisah kolom, *encoding*, BOM, dan akhiran baris dipertahankan; sel yang tidak diubah disalin persis apa adanya. |
| **TXT / MD** | *Encoding* dan akhiran baris dipertahankan. |
| **JSON / JSONL** | Struktur bersarang dan urutan kunci tetap utuh; nama kunci dibaca sebagai konteks kategori. |
| **Format lama** (`.doc`, `.xls`, `.rtf`, `.odt`, `.ods`) | Dikonversi otomatis melalui LibreOffice apabila terpasang pada perangkat. |

**Pembersihan artefak tersembunyi:** Metadata dokumen (penulis, penyunting terakhir, perusahaan, manajer, properti kustom, *thumbnail*, nama penulis komentar/revisi, serta *path* templat) turut dibersihkan. Gambar tertanam dapat diganti dengan gambar polos berukuran identik agar tata letak halaman tidak bergeser.

---

## Pemasangan

### 1. Aplikasi Desktop macOS (`.dmg`)

Unduh paket rilis terbaru dari halaman [GitHub Releases](https://github.com/Sadasa-Academy/sadasanonim/releases):
- **Apple Silicon (M1–M4):** `sadasanonim-<versi>-macos-arm64.dmg`
- **Intel:** `sadasanonim-<versi>-macos-x86_64.dmg`

Buka berkas `.dmg`, kemudian seret ikon **`sadasanonim`** ke folder **Applications**.

<details>
<summary><strong>Verifikasi integritas paket (SHA-256 &amp; Sigstore) — disarankan untuk lingkungan korporat</strong></summary>

```bash
shasum -a 256 -c SHA256SUMS.txt --ignore-missing
python -m pip install sigstore
python -m sigstore verify github \
    --cert-identity-regexp "https://github.com/Sadasa-Academy/sadasanonim/.*" \
    --bundle sadasanonim-0.2.1-macos-arm64.dmg.sigstore.json \
    sadasanonim-0.2.1-macos-arm64.dmg
```

</details>

<details>
<summary><strong>Membuka aplikasi pertama kali di macOS (Gatekeeper)</strong></summary>

Karena proyek sumber terbuka ini belum menggunakan sertifikat berbayar Apple Developer (*notarization*), macOS akan memblokir aplikasi saat pertama kali dijalankan:

1. Buka `sadasanonim` hingga dialog peringatan macOS muncul, lalu tutup dialog tersebut.
2. Buka **System Settings** &rarr; **Privacy &amp; Security**.
3. Gulir ke bawah hingga terlihat keterangan `sadasanonim`, lalu klik **Open Anyway**.
4. Konfirmasi satu kali. Setelah itu aplikasi dapat dijalankan seperti biasa.

</details>

<details>
<summary><strong>Izin berkas &amp; App Sandbox macOS</strong></summary>

Paket `.app` berjalan di dalam App Sandbox tanpa izin jaringan. Aplikasi hanya dapat mengakses berkas dan folder yang dipilih langsung oleh pengguna melalui Finder atau seret-lepas (*drag and drop*):

- **Berkas masukan:** klik **Pilih berkas…** atau seret dokumen dari Finder.
- **Folder *output*:** klik **Ganti…** atau seret folder tujuan dari Finder ke kolom folder *output*.
- Izin baca/tulis diverifikasi sebelum pemrosesan dimulai; berkas tanpa izin ditandai `"Tidak ada izin"`.

Apabila muncul pesan `"Operation not permitted"` setelah aplikasi sempat ditutup paksa, seret berkas/folder langsung dari Finder ke jendela aplikasi, atau hentikan proses `openAndSavePanelService` melalui Activity Monitor lalu buka `sadasanonim` kembali. Menjalankan aplikasi dari kode sumber (`sadasanonim-gui`) tidak terkena pembatasan App Sandbox ini.

</details>

### 2. Dari Kode Sumber (Windows, macOS, Linux)

Membutuhkan **Python 3.10 atau lebih baru**:

```bash
git clone https://github.com/Sadasa-Academy/sadasanonim.git
cd sadasanonim
python -m venv .venv
```

Aktifkan lingkungan virtual:
- **macOS / Linux:** `source .venv/bin/activate`
- **Windows (PowerShell/CMD):** `.venv\Scripts\activate`

Pasang dependensi, jalankan rangkaian pengujian, lalu buka aplikasi:

```bash
python -m pip install -e ".[gui,dev]"
python -m pytest -q          # verifikasi seluruh pengujian lulus
sadasanonim-gui              # jalankan aplikasi desktop
sadasanonim --help           # lihat daftar perintah CLI
```

> Untuk membangun paket installer `.dmg` mandiri di macOS: `bash packaging/macos/build_dmg.sh`.

---

## Aplikasi Desktop

Alur kerja aplikasi desktop (`sadasanonim-gui`) disusun dalam lima tahap berurutan: **`01 Berkas`** &rarr; **`02 Profil & kategori`** &rarr; **`03 Tinjau deteksi`** &rarr; **`04 Simpan & vault`** &rarr; **`05 Laporan audit`**, disertai utilitas **`Pulihkan`**, **`Model NER`**, dan **`Keamanan jaringan`** pada bilah samping.

- **Tab Field (CSV &amp; XLSX):** Menampilkan inventaris kolom lengkap dengan kategori, teknik penyamaran, persentase nilai unik, serta contoh nilai tersamar. Mendukung aturan kolom manual, pola *regex*, dan peringatan otomatis untuk kolom mirip pengenal unik yang belum disamarkan.
- **Tab Temuan (DOCX &amp; Teks):** Menampilkan setiap temuan di dalam konteks kalimatnya untuk diterima/ditolak satu per satu atau ditandai secara manual.
- **Templat struktur berkas:** Menyimpan susunan aturan kolom berdasarkan sidik *header* sehingga berkas rutin dengan struktur identik langsung mengikuti aturan yang sama.
- **Keamanan jaringan:** Menampilkan status App Sandbox, *kill switch*, *firewall* sistem, deteksi pemantau jaringan (seperti LuLu/Little Snitch), serta tombol uji mandiri.

### Tangkapan Layar

| Profil &amp; Kategori — Identitas (UU PDP) | Profil &amp; Kategori — Data Spesifik &amp; ISO/IEC 27001 |
|---|---|
| ![Profil dan kategori identitas UU PDP](docs/media/profil-uu-pdp.jpg) | ![Profil data spesifik keuangan dan ISO 27001](docs/media/profil-iso27001.jpg) |

**Laporan Audit &amp; Pemeriksaan Keamanan (Zero-PII):**

![Laporan audit sadasanonim](docs/media/laporan-audit.jpg)

---

## Penggunaan CLI dan Rencana YAML

Seluruh kapabilitas mesin inti tersedia melalui CLI (`sadasanonim`) untuk integrasi ke alur kerja operasional maupun skrip internal.

### Perintah Utama CLI

```bash
# 1. Pindai dokumen dan tampilkan ringkasan temuan (nilai pada terminal tetap disamarkan)
sadasanonim pindai laporan.docx data_nasabah.xlsx

# 2. Anonimkan berkas disertai vault pemulihan dan laporan audit (HTML + JSON)
sadasanonim anonimkan laporan.docx data_nasabah.xlsx -o hasil/ \
    --vault /Volumes/USB-AMAN/sesi.snvault --laporan keduanya \
    --whitelist "PT Bank Contoh Tbk" --kata-kunci "Proyek Garuda"

# 3. Pulihkan nilai asli dari dokumen tersamar (khusus kategori yang dapat dipulihkan)
sadasanonim pulihkan hasil/data_nasabah_anon.xlsx \
    --vault /Volumes/USB-AMAN/sesi.snvault -o pulih/

# Perintah utilitas tambahan
sadasanonim profil --profil uu_pdp          # daftar kategori regulasi
sadasanonim uji-jaringan                    # uji mandiri isolasi jaringan (koneksi wajib diblokir)
sadasanonim anonimkan data.csv -o hasil/ \
    --teknik nama_lengkap=sintetis --ambang 0.7 --preset examples/preset_kirim_ke_vendor.yaml
```

### Rencana Penyamaran Berbasis YAML

Aturan pemrosesan kolom dapat diekspor, ditinjau lintas tim, dan dipakai ulang pada CLI maupun aplikasi desktop:

```bash
# Hasilkan draf rencana dari inventaris kolom berkas
sadasanonim pindai data.csv --tulis-rencana rencana.yaml

# Jalankan penyamaran menggunakan berkas rencana
sadasanonim anonimkan data.csv -o hasil/ --rencana rencana.yaml

# Atau tentukan aturan kolom langsung melalui argumen CLI
sadasanonim anonimkan data.csv -o hasil/ \
    --kolom "Nomor SID=pengenal_investor" \
    --abaikan-kolom "Kewarganegaraan"

# Simpan struktur berkas sebagai templat otomatis
sadasanonim pindai data.csv --simpan-templat "KSEI - Daftar Pemegang Rekening"
```

```yaml
# Contoh rencana.yaml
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

**Prioritas evaluasi aturan:** *(1)* Keputusan manual per temuan &rarr; *(2)* Aturan kolom spesifik (`field`) &rarr; *(3)* Aturan teks bebas (`teks_bebas`) &rarr; *(4)* Deteksi otomatis sistem. Contoh preset siap pakai tersedia di [`examples/preset_kirim_ke_vendor.yaml`](examples/preset_kirim_ke_vendor.yaml).

---

## *Vault* Pemulihan

Apabila dokumen tersamar perlu dikembalikan ke nilai aslinya di kemudian hari, pemetaan nilai disimpan di dalam berkas **`.snvault`**.

- **Kriptografi modern:** Dienkripsi dengan **AES-256-GCM** dan derivasi kunci **Argon2id** (memori 64 MiB, 3 iterasi) dari kata sandi minimal 12 karakter. Kata sandi tidak pernah disimpan di dalam berkas maupun pada sistem.
- **Integritas terautentikasi:** *Header* *vault* diautentikasi secara kriptografis sehingga modifikasi sekecil apa pun langsung ditolak saat dibuka.
- **Terikat *hash* berkas:** *Vault* menyimpan *hash* `SHA-256` dari dokumen hasil penyamaran dan memberi peringatan apabila berkas hasil telah disunting sebelum proses pemulihan.
- **Pembatasan data sensitif:** Kredensial/*secret* tidak pernah masuk ke *vault*. Data pribadi spesifik terkunci secara bawaan dan hanya dapat dibuka melalui pengaturan khusus yang dicatat secara eksplisit dalam laporan audit.
- **Praktik operasional:** Simpan berkas `.snvault` pada media terpisah dari dokumen `_anon` dan terapkan kendali akses setara data pribadi spesifik.

---

## Batasan Teknis dan Ruang Lingkup

- **Verifikasi manusia tetap diperlukan:** Deteksi otomatis tidak dapat menjamin cakupan 100%. Lakukan pemeriksaan pada tahap *Tinjau deteksi* atau jalankan `sadasanonim pindai` sebelum mendistribusikan dokumen ke pihak eksternal.
- **Teks bebas tanpa NER:** Tanpa modul NER opsional, nama orang di dalam paragraf bebas terdeteksi bila diawali label/sapaan atau terdaftar dalam kamus lokal.
- **Gambar dan objek vektor:** Tidak melakukan OCR pada isi gambar. Gambar tertanam dapat dibiarkan atau diganti gambar polos berukuran sama; gambar vektor (EMF/WMF) dicatat di laporan audit untuk tinjauan manual.
- **Makro VBA &amp; nama *sheet*:** Isi makro VBA tidak dipindai namun keberadaannya dicatat di laporan audit. Nama *sheet* Excel tidak diubah agar referensi rumus antar-*sheet* tetap valid.
- **Tanggung jawab kepatuhan:** `sadasanonim` merupakan alat bantu pengendalian teknis. Penentuan dasar hukum pemrosesan, Analisis Dampak Pelindungan Data (DPIA), dan tata kelola kepatuhan organisasi tetap menjadi tanggung jawab pengendali data.

---

## Arsitektur Kode dan Peta Jalan

```text
sadasanonim/
├── profiles/       Definisi regulasi (uu_pdp.yaml, iso27001.yaml) & alias header kolom
├── detectors/      Aturan regex, validator (NIK/Luhn/NPWP), detektor header, & kamus
├── dictionaries/   Kamus nama, wilayah, istilah medis, dan istilah hukum (lihat SUMBER.md)
├── adapters/       Pembaca & penulis level XML (docx.py, xlsx.py, ooxml.py) serta text.py
├── gui/            Antarmuka desktop PySide6 (tema, layar alur kerja, worker latar belakang)
├── engine.py       Orkestrasi sesi: pindai, evaluasi rencana, anonimkan, verifikasi, pulihkan
├── plan.py         Rencana YAML, aturan field manual, dan templat struktur berkas
├── transform.py    Implementasi 7 teknik penyamaran
├── vault.py        Enkripsi dan validasi integritas berkas .snvault
├── report.py       Pembuatan laporan audit HTML/JSON/PDF bebas PII
├── network.py      Kill switch jaringan level proses & uji isolasi mandiri
├── access.py       Pemeriksaan izin baca/tulis berkas (termasuk App Sandbox macOS)
└── cli.py          Antarmuka baris perintah (CLI)
```

### Peta Jalan

| Versi | Status | Lingkup Utama |
|---|---|---|
| **v0.1** | Selesai | Mesin inti, profil UU PDP &amp; ISO 27001, dukungan DOCX/XLSX/CSV/TXT/JSON, *vault* pemulihan, verifikasi ulang, laporan audit, dan CLI. |
| **v0.2** | Selesai | Aplikasi desktop PySide6, inventaris &amp; aturan kolom manual, rencana YAML &amp; templat, kategori SID pasar modal, serta paket `.dmg` macOS (Apple Silicon &amp; Intel) bertanda tangan Sigstore. |
| **v0.2.x** | Direncanakan | Modul NER opsional berbasis ONNX (diunduh terpisah dengan verifikasi `SHA-256` &amp; Sigstore). |
| **v0.3** | Direncanakan | Dukungan format PDF &amp; PPTX, paket installer Windows &amp; Linux (Flatpak tanpa jaringan), serta analisis *k-anonymity*. |

Riwayat rilis lengkap tercatat di [CHANGELOG.md](CHANGELOG.md).

---

## Kontribusi dan Kolaborasi

`sadasanonim` dikembangkan secara terbuka untuk membangun ekosistem perangkat pelindungan data yang transparan dan dapat diaudit bersama di Indonesia. Kontribusi terbuka bagi pengembang, praktisi data, peneliti keamanan, maupun kontributor non-teknis — dokumentasi dan diskusi menggunakan **Bahasa Indonesia** sebagai bahasa utama (bahasa Inggris juga diterima).

| Area Kontribusi | Lokasi | Kebutuhan Teknis |
|---|---|---|
| **Kategori &amp; alias *header* kolom** | `sadasanonim/profiles/*.yaml` | Tanpa perlu menulis kode |
| **Kamus lokal Indonesia** | `sadasanonim/dictionaries/*.txt` | Tanpa kode (wajib catat sumber di `SUMBER.md`) |
| **Profil regulasi baru** *(mis. GDPR)* | `sadasanonim/profiles/<id>.yaml` | Konfigurasi YAML |
| **Detektor &amp; validator baru** | `sadasanonim/detectors/rules.py` | Python + uji positif &amp; negatif |
| **Adapter format baru** *(PDF, PPTX)* | `sadasanonim/adapters/` | Python + pemeliharaan struktur dokumen |
| **Audit keamanan &amp; pelaporan *bug*** | GitHub Issues / Pull Requests | Reproduksi memakai data sintetis |

> [!CAUTION]
> **Aturan mutlak kontribusi — tanpa data nyata:** Jangan pernah melampirkan dokumen, tangkapan layar, log, atau potongan teks yang berisi data pribadi maupun rahasia kerja sungguhan di *issue*, *pull request*, atau *commit*. Gunakan data sintetis sepenuhnya (lihat `tests/conftest.py`).

- Panduan kontribusi &amp; standar CI: [CONTRIBUTING.md](CONTRIBUTING.md)
- Kode etik komunitas: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- Pelaporan celah keamanan secara privat: [SECURITY.md](SECURITY.md)

---

## Lisensi dan Merek Dagang

Kode sumber proyek ini dirilis di bawah lisensi **[Apache License 2.0](LICENSE)**.

- *Font* **Montserrat** dan **IBM Plex Mono** disertakan di bawah SIL Open Font License 1.1 (`sadasanonim/gui/assets/fonts/OFL-*.txt`). *Font* komersial (Gotham Narrow) tidak dibundel dalam repositori ini dan hanya digunakan apabila telah terpasang di sistem pengguna.
- Nama dan logo **SADASA Academy** merupakan merek dagang milik **PT Sadasa Akademi Indonesia** dan tidak tercakup dalam lisensi Apache-2.0. Pihak yang mendistribusikan ulang *fork* proyek ini diharapkan mengganti logo dan aset merek tersebut.

---

<div align="center">
  <sub>Dikembangkan dan dibuka sebagai proyek sumber terbuka oleh <strong>SADASA Academy</strong></sub>
</div>

# Panduan kontribusi

Terima kasih ingin berkontribusi ke sadasanonim. Dokumentasi, issue, dan diskusi memakai **Bahasa
Indonesia** sebagai bahasa utama; bahasa Inggris juga diterima.

## Aturan paling penting: tanpa data nyata

- **Jangan pernah** melampirkan dokumen, tangkapan layar, log, atau potongan teks yang berisi data
  pribadi nyata (nasabah, pasien, pegawai, dsb.) di issue, pull request, atau commit.
- Untuk melaporkan bug, buat ulang dengan data sintetis. Contoh pembuatan dokumen uji ada di
  `tests/conftest.py`.
- Nomor NIK contoh harus fiktif (strukturnya boleh valid, tapi bukan milik orang sungguhan).

## Menyiapkan lingkungan

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check sadasanonim tests
```

## Area kontribusi

| Area | Di mana | Catatan |
|---|---|---|
| Kategori & alias header kolom | `sadasanonim/profiles/*.yaml` | Tanpa perlu menulis kode |
| Kamus | `sadasanonim/dictionaries/*.txt` | Wajib mencatat sumber & lisensi di `SUMBER.md` |
| Detektor baru | `sadasanonim/detectors/rules.py` | Daftarkan dengan `@register("nama")`, tambahkan uji |
| Format baru | `sadasanonim/adapters/` | Turunkan dari `Adapter`; jangan membuang bagian berkas yang tidak dikenal |
| Profil regulasi lain | `profiles/<id>.yaml` | Mis. GDPR — boleh `sertakan` kategori dari profil lain |

## Standar

- Setiap detektor baru wajib disertai uji **positif** dan **negatif** (teks mirip yang tidak boleh terdeteksi).
- Pull request tidak boleh menurunkan hasil uji yang sudah ada.
- Komentar dan docstring dalam Bahasa Indonesia; nama variabel/fungsi dalam bahasa Inggris.
- Tidak ada dependensi yang membuka koneksi jaringan saat runtime.
- Laporan, log, dan pesan galat tidak boleh memuat nilai data pribadi.

## Alur

1. Buka issue untuk perubahan besar sebelum mulai menulis kode.
2. Fork, buat branch, tulis uji, kirim pull request.
3. Setiap PR diperiksa CI (ruff + pytest di macOS, Linux, Windows).

Dengan berkontribusi, Anda setuju kontribusi Anda dirilis di bawah lisensi Apache-2.0 dan mematuhi
[Kode Etik](CODE_OF_CONDUCT.md).

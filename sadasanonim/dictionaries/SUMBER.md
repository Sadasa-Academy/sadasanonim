# Sumber kamus

Semua kamus di folder ini disusun manual oleh kontributor sadasanonim dan dirilis di bawah
lisensi Apache-2.0 bersama kode.

| Berkas | Isi | Sumber |
|---|---|---|
| `nama_depan.txt` | Nama orang yang umum di Indonesia | Disusun manual; tidak berasal dari data nyata |
| `istilah_medis.txt` | Istilah kesehatan | Disusun manual |
| `istilah_hukum.txt` | Istilah pemidanaan | Disusun manual |
| `wilayah.txt` | Provinsi & kota besar | Nama wilayah administratif (fakta publik) |

## Aturan kontribusi kamus

1. **Jangan pernah** memasukkan data dari dokumen nyata (nama nasabah, pasien, dsb.).
2. Setiap kamus baru wajib mencantumkan asal dan lisensinya di tabel ini, dan lisensinya harus
   kompatibel dengan Apache-2.0.
3. Kamus adalah **sinyal**, bukan bukti tunggal. Detektor menggabungkan kamus dengan label,
   kapitalisasi, dan header kolom untuk menghitung confidence.

## Rencana

- Kode & nama wilayah lengkap (provinsi–kelurahan) dari data publik Kemendagri, sebagai berkas
  terpisah agar paket inti tetap kecil.

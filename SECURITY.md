# Kebijakan keamanan

sadasanonim memproses data pribadi, sehingga kerentanan ditangani dengan prioritas tinggi.

## Melaporkan kerentanan

**Jangan membuka issue publik untuk kerentanan keamanan.** Gunakan fitur *Private vulnerability
reporting* di tab Security repositori GitHub ini, atau hubungi pengelola repositori secara privat.

Sertakan:
- versi sadasanonim dan sistem operasi,
- langkah reproduksi dengan **data sintetis**,
- dampak yang Anda perkirakan.

Kami berupaya menanggapi dalam 5 hari kerja dan merilis perbaikan untuk kerentanan kritis secepat mungkin.

## Yang termasuk lingkup

- Data pribadi lolos dari anonimisasi pada format yang didukung (kebocoran lewat bagian berkas yang tidak dipindai).
- Data pribadi tercatat di laporan, log, atau pesan galat.
- Kelemahan kriptografi atau format vault `.snvault`.
- Koneksi jaringan yang lolos dari kill switch atau sandbox.
- Kerentanan parsing (XML entity, zip bomb, path traversal) dari berkas masukan.

## Model ancaman singkat

- Berkas masukan dianggap **tidak tepercaya**: XML diurai tanpa resolusi entity dan tanpa akses jaringan;
  ukuran dan rasio kompresi ZIP dibatasi.
- Vault dianggap bisa dicuri: isinya terenkripsi AES-256-GCM dengan kunci Argon2id dari password pengguna.
- Mesin pengguna dianggap tepercaya; sadasanonim tidak melindungi dari malware di mesin yang sama.

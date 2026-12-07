# Aplikasi Cek Alamat IP — DEVASC Kelompok 3

Aplikasi Python untuk melihat informasi alamat IPv4/IPv6 lewat REST API
(ipinfo.io). Dibuat untuk Project Activity 3 (Social Coding) dan
dilanjutkan di Activity 4 (pengujian otomatis + CI/CD).

## Anggota tim

- Andhika Wijaya Kusuma — facilitator / scrum leader, konfigurasi
- Evodia Maribet Kristina Manalu — recorder, coding dan testing
- Revaldo — anggota tim, konfigurasi, kabar progres, bantu yang lain

## Cara menjalankan

Tidak butuh kunci API dan tidak butuh paket tambahan (hanya pustaka
standar Python 3).

```bash
python3 ip_check.py              # cek IP sendiri
python3 ip_check.py 8.8.8.8      # cek satu alamat IP
python3 ip_check.py 2001:4860:4860::8888   # cek IPv6
python3 ip_check.py --save hasil.csv 8.8.8.8   # simpan hasil ke CSV
```

## Cara menjalankan test

```bash
python3 -m unittest test_ip_check.py -v
```

Test memakai mock, jadi jalan tanpa internet dan tanpa kena rate limit API.

## API yang dipakai dan hasil pengujian (7 Des 2026)

| Layanan | Hasil uji |
| --- | --- |
| ipinfo.io (HTTPS, tanpa kunci) | Dipakai. Berhasil untuk IPv4, IPv6, dan IP sendiri. IP tidak valid ditolak HTTP 404. |
| ipapi.co | Kena rate limit dari IP bersama, jadi tidak dipakai. |
| ip-api.com | Versi HTTPS butuh kunci berbayar; versi HTTP jalan, tapi tidak dipakai karena aplikasi ini memakai HTTPS. |
| api.ipify.org / api64.ipify.org | Jalan, tapi hanya mengembalikan alamat IP saja, tanpa kota/negara/penyedia. |

## Backlog

| ID | Pekerjaan | Prioritas | Status |
| --- | --- | --- | --- |
| PB-01 | Riset endpoint dan uji respons API | Tinggi | Selesai (Activity 3) |
| PB-02 | Tampilkan respons API dalam format mudah dibaca | Tinggi | Selesai (Activity 3) |
| PB-03 | Validasi input dan penanganan error | Tinggi | Selesai (Activity 3) |
| PB-04 | Tampilan tabel yang rapi | Sedang | Selesai (Activity 3) |
| PB-05 | Simpan hasil lookup ke file CSV | Sedang | Selesai (Activity 4) |
| PB-06 | Cek beberapa IP sekaligus (batch) | Rendah | Backlog |

## Pipeline CI/CD (Activity 4)

Setiap push ke GitHub menjalankan GitHub Actions
(`.github/workflows/ci.yml`): install Python, jalankan unit test.
Jenkins disebut di panduan sebagai contoh; tim memakai GitHub Actions
karena pipeline-nya langsung jalan di repositori GitHub tanpa server
Jenkins sendiri — alternatif ini perlu dikonfirmasi ke dosen.

# Netbot — Chatbot Otomasi Jaringan (DEVASC Kelompok 3, Activity 5)

Chatbot teks sederhana untuk engineer support Level 1. Selama ini permintaan
perubahan konfigurasi jaringan harus diteruskan ke network engineer, lalu
dikerjakan manual lewat CLI — lambat dan rawan salah ketik. Netbot
mempercepat alur itu: support L1 mengetik perintah yang diizinkan, chatbot
meminta konfirmasi, lalu menjalankan perubahannya lewat NETCONF, memeriksa
hasilnya di running-config, dan mengirim ringkasan ke ruang Webex.

## Tiga perubahan yang dijalankan

Panduan tidak menetapkan jenis perubahannya, jadi tim memilih tiga yang
aman, relevan, dan gampang diverifikasi di CSR1000V lab:

| # | Perubahan | Kenapa dipilih |
| --- | --- | --- |
| 1 | Deskripsi GigabitEthernet1 jadi `NETBOT-LAB-UPLINK` | Paling ringan; kelihatan langsung di running-config, tanpa mengubah lalu lintas |
| 2 | Interface Loopback100 baru, alamat `10.100.100.1/32` | Interface baru yang tidak mengganggu interface yang sudah ada; alamatnya jadi next-hop perubahan ke-3 |
| 3 | Static route `192.168.100.0/24` lewat `10.100.100.1` | Latihan routing yang nyata tapi tidak mengubah route yang sudah jalan |

Yang sengaja tidak dilakukan: mematikan interface, mengubah interface
manajemen, dan mengubah route yang sedang dipakai. Ketiga perubahan ini
**masih perlu persetujuan dosen** sebelum dijalankan di perangkat nyata.

Teknologi: Python, NETCONF (paket `ncclient`), model data YANG
(`ietf-interfaces`, `ietf-ip`, `ietf-routing`, `ietf-ipv4-unicast-routing`),
dan Webex Teams API (`requests`).

## Cara instalasi

Di VM DEVASC (butuh Python 3.11 atau yang lebih baru):

```bash
pip install -r requirements.txt
```

atau langsung:

```bash
pip install ncclient requests
```

## Cara mengisi kredensial dengan aman

Kredensial tidak ditulis di kode. Isi lewat environment variable, atau salin
`.env.example` menjadi `.env` lalu isi nilainya:

```bash
cp .env.example .env
```

Isi `.env`:

```ini
NETBOT_HOST=192.168.1.1
NETBOT_PORT=830
NETBOT_USER=admin
NETBOT_PASS=...
WEBEX_TOKEN=...
WEBEX_ROOM_ID=...
```

`NETBOT_HOST` adalah alamat perangkat CSR1000V di lab. `WEBEX_TOKEN` diambil
dari developer.webex.com, dan `WEBEX_ROOM_ID` adalah ID ruang Webex tim
support. File `.env` sudah masuk `.gitignore`, jadi tidak ikut ter-commit.
Jangan pernah menulis token atau password ke dalam kode.

## Cara menjalankan

```bash
python3 netbot.py
```

Perintah yang diterima chatbot:

```text
bantuan             - tampilkan daftar perintah
status              - lihat status koneksi dan perubahan
lihat config        - tampilkan running-config saat ini
jalankan perubahan  - ajukan tiga perubahan (minta konfirmasi dulu)
YA                  - setujui dan jalankan perubahan yang diajukan
BATAL               - batalkan pengajuan perubahan
keluar              - tutup chatbot
```

Perintah lain ditolak. Perubahan hanya jalan setelah pengguna mengetik `YA`.
Alurnya: ambil running-config awal → kirim tiga payload `edit-config` →
ambil running-config akhir → verifikasi ketiga perubahan → kirim ringkasan
ke Webex.

Kalau terjadi kesalahan, ada rencana pemulihan: payload rollback di
`netbot.py` (`payload_rollback()`) menghapus Loopback100, menghapus static
route, dan menghapus deskripsi yang dipasang — jalankan dari Python dengan
`terapkan_rollback(perangkat)` setelah koneksi NETCONF terbuka.

## Cara menjalankan test

Test memakai mock saja, jadi jalan tanpa perangkat dan tanpa internet:

```bash
python3 -m unittest test_netbot.py -v
```

Hasil terakhir: **17 dari 17 test lolos** (7 Desember 2026). Yang diuji:
perintah yang tidak diizinkan ditolak, konfirmasi wajib sebelum perubahan,
ketiga payload XML terbentuk benar, verifikasi mendeteksi perubahan yang
hilang, pesan Webex terbentuk benar, dan alur end-to-end dengan mock.

## Simulasi (tanpa perangkat nyata)

```bash
python3 netbot.py --simulasi
```

Simulasi memakai perangkat tiruan (`MockPerangkat`) dan pengirim Webex
tiruan. Hasilnya 7 Desember 2026:

```text
> jalankan perubahan
Tiga perubahan ini akan dijalankan:
  - 1. Deskripsi interface: GigabitEthernet1 diberi deskripsi NETBOT-LAB-UPLINK.
  - 2. Loopback baru: Loopback100 dibuat dengan alamat 10.100.100.1/32.
  - 3. Static route baru: Route 192.168.100.0/24 lewat next-hop 10.100.100.1.

Ketik YA untuk lanjut, atau BATAL untuk berhenti.

> YA
Perubahan selesai. Hasil verifikasi:
  - 1. Deskripsi interface: OK
  - 2. Loopback baru: OK
  - 3. Static route baru: OK
Ringkasan sudah terkirim ke Webex.
```

Pesan Webex yang disusun simulasi:

```text
**Netbot — ringkasan perubahan konfigurasi**

Perangkat: 192.168.1.1 (simulasi)

- 1. Deskripsi interface: terverifikasi
- 2. Loopback baru: terverifikasi
- 3. Static route baru: terverifikasi

Semua perubahan terverifikasi di running-config.

DEVASC Kelompok 3 — Activity 5
```

Running-config sebelum dan sesudah dari simulasi tersimpan di
`simulasi/running-config-sebelum.txt` dan
`simulasi/running-config-sesudah.txt`. Perbedaan yang bisa dicek:
sebelumnya deskripsi GigabitEthernet1 masih `UPLINK-KE-ISP`, tidak ada
Loopback100, dan tidak ada static route; sesudahnya deskripsi jadi
`NETBOT-LAB-UPLINK`, Loopback100 ada dengan alamat `10.100.100.1`, dan
route `192.168.100.0/24` lewat `10.100.100.1` sudah masuk.

## Batasan yang diketahui

- **Belum diuji di perangkat nyata.** Semua pengujian di atas memakai mock.
  Yang harus dijalankan di VM DEVASC: isi kredensial, jalankan
  `python3 netbot.py`, lalu bandingkan running-config sebelum dan sesudah
  dengan bukti di folder `simulasi/`.
- **Butuh persetujuan dosen** untuk ketiga perubahan sebelum diuji di
  perangkat lab.
- **Butuh ruang Webex dan token.** Tanpa token dan room ID yang benar,
  ringkasan tidak terkirim — chatbot akan memberi tahu kalau pengiriman
  gagal.
- **Perangkat dan model YANG harus dicek dulu.** Payload ditulis untuk
  CSR1000V dengan `ietf-interfaces` dan `ietf-routing`. Kalau lab memakai
  perangkat lain, nama interface dan dukungan modelnya harus disesuaikan.
- **Kode ini belum di-push ke GitHub.** Rencananya masuk ke repo yang sama
  dengan Activity 3 dan 4 (`devasc-kelompok3-ip-check`) setelah tim
  menyetujuinya.

## Anggota tim

- Andhika Wijaya Kusuma (2456301005) — facilitator / scrum leader
- Evodia Maribet Kristina Manalu (2456301015) — recorder, coding dan testing
- Revaldo (2456301048) — anggota tim

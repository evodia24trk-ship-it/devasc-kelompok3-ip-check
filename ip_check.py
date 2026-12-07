"""Aplikasi Cek Alamat IP - DEVASC Kelompok 3 (Activity 3).

Mengambil informasi alamat IPv4/IPv6 lewat REST API ipinfo.io.
Tidak butuh kunci API dan tidak butuh paket tambahan (hanya pustaka
standar Python), jadi bisa langsung dijalankan di mana saja.

Cara pakai:
    python3 ip_check.py              # cek IP sendiri
    python3 ip_check.py 8.8.8.8      # cek satu alamat IP
    python3 ip_check.py --save hasil.csv 8.8.8.8   # simpan hasil ke CSV (fitur Activity 4)

Anggota Kelompok 3: Andhika Wijaya Kusuma (facilitator/scrum leader),
Evodia Maribet Kristina Manalu (recorder), Revaldo (anggota tim).
"""

import argparse
import csv
import ipaddress
import json
import sys
import urllib.error
import urllib.request

# Endpoint utama. Dipilih setelah diuji 7 Des 2026: ipinfo.io bisa dipakai
# lewat HTTPS tanpa kunci, untuk IPv4 dan IPv6, dan menolak IP yang
# tidak valid dengan HTTP 404. ipapi.co waktu itu kena rate limit dari
# IP bersama, dan ip-api.com versi HTTPS-nya butuh kunci berbayar.
API_BASE = "https://ipinfo.io"
TIMEOUT = 15  # detik

# Kolom yang ditampilkan, sesuai urutan di tabel hasil.
FIELDS = ["ip", "hostname", "city", "region", "country", "loc", "org", "timezone"]
LABELS = {
    "ip": "Alamat IP",
    "hostname": "Hostname",
    "city": "Kota",
    "region": "Provinsi/Negara bagian",
    "country": "Kode negara",
    "loc": "Koordinat",
    "org": "Penyedia (org)",
    "timezone": "Zona waktu",
}


def valid_ip(value):
    """Cek apakah teks yang dimasukkan benar-benar alamat IP.

    Mengembalikan True untuk IPv4 maupun IPv6, False untuk yang lain.
    """
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def fetch_info(address=None):
    """Ambil info IP dari API.

    Kalau address kosong, API mengembalikan IP pemanggil sendiri.
    Mengembalikan dict hasil, atau melempar ValueError / ConnectionError
    dengan pesan yang bisa langsung ditampilkan ke pengguna.
    """
    if address is not None and not valid_ip(address):
        raise ValueError(f"'{address}' bukan alamat IP yang valid.")
    url = f"{API_BASE}/{address}/json" if address else f"{API_BASE}/json"
    request = urllib.request.Request(url, headers={"User-Agent": "devasc-kelompok3-ip-check"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise ValueError(f"API menolak alamat '{address}': IP tidak ditemukan.")
        if error.code == 429:
            raise ConnectionError("API membatasi permintaan (rate limit). Coba lagi nanti.")
        raise ConnectionError(f"API mengembalikan HTTP {error.code}.")
    except urllib.error.URLError as error:
        raise ConnectionError(f"Tidak bisa terhubung ke API: {error.reason}")
    if isinstance(data, dict) and "error" in data:
        raise ValueError(f"API mengembalikan galat: {data['error']}")
    return data


def format_table(data):
    """Susun hasil jadi tabel teks yang mudah dibaca."""
    rows = [(LABELS[field], data.get(field, "-") or "-") for field in FIELDS]
    width = max(len(label) for label, _ in rows)
    lines = ["Informasi alamat IP", "-" * 40]
    lines += [f"{label:<{width}} : {value}" for label, value in rows]
    return "\n".join(lines)


def save_csv(data, path):
    """Simpan satu hasil lookup ke file CSV (fitur baru Activity 4).

    Kalau file belum ada, tulis baris judul dulu. Kalau sudah ada,
    hasil baru ditambahkan sebagai baris baru.
    """
    import os
    exists = os.path.exists(path) and os.path.getsize(path) > 0
    with open(path, "a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow({field: data.get(field, "") or "" for field in FIELDS})
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Cek informasi alamat IPv4/IPv6 lewat REST API ipinfo.io.")
    parser.add_argument("address", nargs="?", help="Alamat IPv4/IPv6 yang dicek (kosong = IP sendiri)")
    parser.add_argument("--save", metavar="FILE", help="Simpan hasil ke file CSV")
    args = parser.parse_args(argv)
    try:
        data = fetch_info(args.address)
    except (ValueError, ConnectionError) as error:
        print(f"Galat: {error}", file=sys.stderr)
        return 1
    print(format_table(data))
    if args.save:
        save_csv(data, args.save)
        print(f"\nHasil disimpan ke {args.save}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

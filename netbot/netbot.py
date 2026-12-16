"""Netbot — chatbot otomasi jaringan untuk DEVASC Kelompok 3, Activity 5.

Chatbot teks sederhana (CLI) untuk engineer support Level 1. Chatbot hanya
menerima perintah yang diizinkan, selalu meminta konfirmasi sebelum mengubah
apa pun, lalu menjalankan tepat tiga perubahan konfigurasi lewat NETCONF,
memverifikasi ketiganya dari running-config, dan mengirim ringkasannya ke
ruang Webex.

Tiga perubahan yang dijalankan (dipilih tim, masih perlu persetujuan dosen
sebelum diuji di perangkat nyata):
  1. Ubah deskripsi interface GigabitEthernet1 menjadi NETBOT-LAB-UPLINK.
  2. Tambah interface Loopback100 dengan alamat 10.100.100.1/32.
  3. Tambah static route 192.168.100.0/24 lewat 10.100.100.1.

Ketiganya aman untuk lab: tidak ada interface yang dimatikan, interface
manajemen tidak disentuh, dan tidak ada perubahan yang memutus koneksi.

Kredensial TIDAK ditulis di kode. Dibaca dari environment variable
(NETBOT_HOST, NETBOT_PORT, NETBOT_USER, NETBOT_PASS, WEBEX_TOKEN,
WEBEX_ROOM_ID) atau dari file .env lokal yang tidak ikut di-commit.

Jalankan di VM DEVASC:
    pip install ncclient requests
    python3 netbot.py

Jalankan simulasi (tanpa perangkat, tanpa internet):
    python3 netbot.py --simulasi
"""

import argparse
import os
import sys
import xml.etree.ElementTree as ET

import requests

# ---------------------------------------------------------------------------
# Konfigurasi dan konstanta
# ---------------------------------------------------------------------------

NS_NETCONF = "urn:ietf:params:xml:ns:netconf:base:1.0"
NS_IF = "urn:ietf:params:xml:ns:yang:ietf-interfaces"
NS_IP = "urn:ietf:params:xml:ns:yang:ietf-ip"
NS_RT = "urn:ietf:params:xml:ns:yang:ietf-routing"
NS_V4 = "urn:ietf:params:xml:ns:yang:ietf-ipv4-unicast-routing"

WEBEX_URL = "https://webexapis.com/v1/messages"

DESKRIPSI_BARU = "NETBOT-LAB-UPLINK"
LOOPBACK_NAMA = "Loopback100"
LOOPBACK_IP = "10.100.100.1"
LOOPBACK_NETMASK = "255.255.255.255"
ROUTE_TUJUAN = "192.168.100.0/24"
ROUTE_NEXTHOP = "10.100.100.1"

VARIABEL_WAJIB = [
    "NETBOT_HOST",
    "NETBOT_USER",
    "NETBOT_PASS",
    "WEBEX_TOKEN",
    "WEBEX_ROOM_ID",
]


def _nama_lokal(tag):
    """Ambil nama elemen tanpa namespace, misal '{ns}interface' -> 'interface'."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


# ---------------------------------------------------------------------------
# Payload XML NETCONF untuk ketiga perubahan
# ---------------------------------------------------------------------------

PAYLOAD_DESKRIPSI = f"""<config xmlns="{NS_NETCONF}">
  <interfaces xmlns="{NS_IF}">
    <interface>
      <name>GigabitEthernet1</name>
      <description>{DESKRIPSI_BARU}</description>
    </interface>
  </interfaces>
</config>"""

PAYLOAD_LOOPBACK = f"""<config xmlns="{NS_NETCONF}">
  <interfaces xmlns="{NS_IF}">
    <interface>
      <name>{LOOPBACK_NAMA}</name>
      <description>NETBOT-LAB-LOOPBACK</description>
      <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">ianaift:softwareLoopback</type>
      <enabled>true</enabled>
      <ipv4 xmlns="{NS_IP}">
        <address>
          <ip>{LOOPBACK_IP}</ip>
          <netmask>{LOOPBACK_NETMASK}</netmask>
        </address>
      </ipv4>
    </interface>
  </interfaces>
</config>"""

PAYLOAD_ROUTE = f"""<config xmlns="{NS_NETCONF}">
  <routing xmlns="{NS_RT}">
    <routing-instance>
      <name>default</name>
      <routing-protocols>
        <routing-protocol>
          <type xmlns:rt="{NS_RT}">rt:static</type>
          <name>NETBOT-STATIC</name>
          <static-routes>
            <ipv4 xmlns="{NS_V4}">
              <route>
                <destination-prefix>{ROUTE_TUJUAN}</destination-prefix>
                <next-hop>
                  <next-hop-address>{ROUTE_NEXTHOP}</next-hop-address>
                </next-hop>
              </route>
            </ipv4>
          </static-routes>
        </routing-protocol>
      </routing-protocols>
    </routing-instance>
  </routing>
</config>"""

# Payload pemulihan (rollback): hapus Loopback100, hapus static route, dan
# hapus deskripsi yang tadi dipasang di GigabitEthernet1.
PAYLOAD_ROLLBACK = f"""<config xmlns="{NS_NETCONF}" xmlns:nc="{NS_NETCONF}">
  <interfaces xmlns="{NS_IF}">
    <interface nc:operation="delete">
      <name>{LOOPBACK_NAMA}</name>
    </interface>
    <interface>
      <name>GigabitEthernet1</name>
      <description nc:operation="delete">{DESKRIPSI_BARU}</description>
    </interface>
  </interfaces>
  <routing xmlns="{NS_RT}">
    <routing-instance>
      <name>default</name>
      <routing-protocols>
        <routing-protocol>
          <type xmlns:rt="{NS_RT}">rt:static</type>
          <name>NETBOT-STATIC</name>
          <static-routes>
            <ipv4 xmlns="{NS_V4}">
              <route nc:operation="delete">
                <destination-prefix>{ROUTE_TUJUAN}</destination-prefix>
              </route>
            </ipv4>
          </static-routes>
        </routing-protocol>
      </routing-protocols>
    </routing-instance>
  </routing>
</config>"""

PERUBAHAN = [
    (
        "1. Deskripsi interface",
        "GigabitEthernet1 diberi deskripsi NETBOT-LAB-UPLINK.",
        PAYLOAD_DESKRIPSI,
    ),
    (
        "2. Loopback baru",
        "Loopback100 dibuat dengan alamat 10.100.100.1/32.",
        PAYLOAD_LOOPBACK,
    ),
    (
        "3. Static route baru",
        "Route 192.168.100.0/24 lewat next-hop 10.100.100.1.",
        PAYLOAD_ROUTE,
    ),
]


def daftar_payload():
    """Kembalikan daftar (nama, penjelasan, xml) untuk ketiga perubahan."""
    return list(PERUBAHAN)


def payload_rollback():
    """Kembalikan payload XML untuk membatalkan ketiga perubahan."""
    return PAYLOAD_ROLLBACK


# ---------------------------------------------------------------------------
# Kredensial dan koneksi
# ---------------------------------------------------------------------------

def muat_dotenv(jalur=".env"):
    """Baca file .env lokal (KEY=VALUE) ke environment, tanpa menimpa yang ada.

    File .env tidak boleh di-commit. Kalau file tidak ada, fungsi ini diam saja.
    """
    if not os.path.exists(jalur):
        return
    with open(jalur, encoding="utf-8") as berkas:
        for baris in berkas:
            baris = baris.strip()
            if not baris or baris.startswith("#") or "=" not in baris:
                continue
            kunci, nilai = baris.split("=", 1)
            os.environ.setdefault(kunci.strip(), nilai.strip().strip("\"'"))


def baca_konfigurasi(lingkungan=None):
    """Baca kredensial dari environment. Kurang satu saja -> ValueError."""
    lingkungan = os.environ if lingkungan is None else lingkungan
    hilang = [nama for nama in VARIABEL_WAJIB if not lingkungan.get(nama)]
    if hilang:
        raise ValueError(
            "Variabel ini belum diisi: " + ", ".join(hilang)
            + ". Isi lewat environment variable atau file .env (lihat .env.example)."
        )
    return {
        "host": lingkungan["NETBOT_HOST"],
        "port": int(lingkungan.get("NETBOT_PORT", "830")),
        "username": lingkungan["NETBOT_USER"],
        "password": lingkungan["NETBOT_PASS"],
        "webex_token": lingkungan["WEBEX_TOKEN"],
        "webex_room_id": lingkungan["WEBEX_ROOM_ID"],
    }


def buat_koneksi(konfigurasi):
    """Buka sesi NETCONF ke perangkat. ncclient diimpor di sini supaya unit
    test yang memakai mock tidak butuh ncclient terpasang."""
    from ncclient import manager

    return manager.connect(
        host=konfigurasi["host"],
        port=konfigurasi["port"],
        username=konfigurasi["username"],
        password=konfigurasi["password"],
        hostkey_verify=False,
        device_params={"name": "csr"},
        timeout=30,
    )


# ---------------------------------------------------------------------------
# NETCONF: baca config, terapkan perubahan, verifikasi
# ---------------------------------------------------------------------------

def ambil_running_config(perangkat):
    """Ambil running-config sebagai teks XML."""
    return perangkat.get_config(source="running").data_xml


def terapkan_perubahan(perangkat):
    """Kirim ketiga payload lewat edit-config, sesuai urutan PERUBAHAN."""
    for _nama, _penjelasan, xml in PERUBAHAN:
        perangkat.edit_config(target="running", config=xml)


def terapkan_rollback(perangkat):
    """Batalkan ketiga perubahan dengan payload rollback."""
    perangkat.edit_config(target="running", config=PAYLOAD_ROLLBACK)


def _cari_interface(root, nama):
    for elemen in root.iter():
        if _nama_lokal(elemen.tag) != "interface":
            continue
        for anak in elemen:
            if _nama_lokal(anak.tag) == "name" and (anak.text or "").strip() == nama:
                return elemen
    return None


def _teks_anak(elemen, nama_dicari):
    for anak in elemen:
        if _nama_lokal(anak.tag) == nama_dicari:
            return (anak.text or "").strip()
    return ""


def verifikasi_perubahan(config_xml):
    """Periksa apakah ketiga perubahan ada di running-config.

    Kembalikan list (nama perubahan, True/False). Kalau XML-nya rusak,
    semua hasil False dan tidak ada exception yang dilempar ke pemanggil.
    """
    hasil = []
    try:
        root = ET.fromstring(config_xml)
    except ET.ParseError:
        return [(nama, False) for nama, _penjelasan, _xml in PERUBAHAN]

    gi1 = _cari_interface(root, "GigabitEthernet1")
    hasil.append((
        PERUBAHAN[0][0],
        gi1 is not None and _teks_anak(gi1, "description") == DESKRIPSI_BARU,
    ))

    loopback = _cari_interface(root, LOOPBACK_NAMA)
    ip_ketemu = ""
    if loopback is not None:
        for elemen in loopback.iter():
            if _nama_lokal(elemen.tag) == "ip":
                ip_ketemu = (elemen.text or "").strip()
    hasil.append((PERUBAHAN[1][0], ip_ketemu == LOOPBACK_IP))

    tujuan_ketemu = False
    for elemen in root.iter():
        if _nama_lokal(elemen.tag) == "destination-prefix":
            if (elemen.text or "").strip() == ROUTE_TUJUAN:
                tujuan_ketemu = True
    hasil.append((PERUBAHAN[2][0], tujuan_ketemu))
    return hasil


# ---------------------------------------------------------------------------
# Webex
# ---------------------------------------------------------------------------

def susun_pesan_webex(hasil_verifikasi, host):
    """Susun isi pesan Webex: ringkasan tiga perubahan + hasil verifikasi."""
    baris = [
        "**Netbot — ringkasan perubahan konfigurasi**",
        "",
        f"Perangkat: {host}",
        "",
    ]
    for (nama, _penjelasan, _xml), (_nama2, lolos) in zip(PERUBAHAN, hasil_verifikasi):
        baris.append(f"- {nama}: {'terverifikasi' if lolos else 'TIDAK KETEMU di running-config'}")
    semua_lolos = all(lolos for _nama, lolos in hasil_verifikasi)
    baris.append("")
    baris.append(
        "Semua perubahan terverifikasi di running-config."
        if semua_lolos
        else "Ada perubahan yang tidak ketemu — periksa perangkat sebelum lanjut."
    )
    baris.append("")
    baris.append("DEVASC Kelompok 3 — Activity 5")
    return "\n".join(baris)


def kirim_webex(token, room_id, pesan):
    """Kirim pesan ke ruang Webex. Kembalikan True kalau terkirim (HTTP 200)."""
    jawaban = requests.post(
        WEBEX_URL,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json={"roomId": room_id, "markdown": pesan},
        timeout=30,
    )
    return jawaban.status_code == 200


# ---------------------------------------------------------------------------
# Chatbot
# ---------------------------------------------------------------------------

TEKS_BANTUAN = """Perintah yang bisa dipakai:
  bantuan            - tampilkan daftar perintah ini
  status             - lihat status koneksi dan perubahan
  lihat config       - tampilkan running-config saat ini
  jalankan perubahan - ajukan tiga perubahan konfigurasi (minta konfirmasi dulu)
  YA                 - setujui dan jalankan perubahan yang diajukan
  BATAL              - batalkan pengajuan perubahan
  keluar             - tutup chatbot"""

PERINTAH_DIIZINKAN = {
    "bantuan", "status", "lihat config", "jalankan perubahan",
    "ya", "batal", "keluar",
}


class Chatbot:
    """Chatbot teks: hanya menerima perintah yang diizinkan, dan perubahan
    hanya jalan setelah pengguna mengetik YA."""

    def __init__(self, perangkat, konfigurasi, pengirim_webex=None):
        self.perangkat = perangkat
        self.konfigurasi = konfigurasi
        self.pengirim_webex = pengirim_webex or kirim_webex
        self.menunggu_konfirmasi = False
        self.sudah_dijalankan = False
        self.config_sebelum = ""
        self.config_sesudah = ""
        self.hasil_verifikasi = []

    # -- alur utama ---------------------------------------------------------
    def jalankan_alur(self):
        """Satu alur penuh: config awal -> tiga perubahan -> config akhir ->
        verifikasi -> kirim ringkasan ke Webex. Kembalikan teks ringkasan."""
        self.config_sebelum = ambil_running_config(self.perangkat)
        terapkan_perubahan(self.perangkat)
        self.config_sesudah = ambil_running_config(self.perangkat)
        self.hasil_verifikasi = verifikasi_perubahan(self.config_sesudah)
        self.sudah_dijalankan = True

        pesan = susun_pesan_webex(
            self.hasil_verifikasi, self.konfigurasi.get("host", "?")
        )
        terkirim = self.pengirim_webex(
            self.konfigurasi.get("webex_token", ""),
            self.konfigurasi.get("webex_room_id", ""),
            pesan,
        )
        ringkasan = ["Perubahan selesai. Hasil verifikasi:"]
        for nama, lolos in self.hasil_verifikasi:
            ringkasan.append(f"  - {nama}: {'OK' if lolos else 'GAGAL'}")
        ringkasan.append(
            "Ringkasan sudah terkirim ke Webex."
            if terkirim
            else "Ringkasan GAGAL terkirim ke Webex — periksa token dan room ID."
        )
        return "\n".join(ringkasan)

    def _pengajuan(self):
        baris = ["Tiga perubahan ini akan dijalankan:"]
        for nama, penjelasan, _xml in PERUBAHAN:
            baris.append(f"  - {nama}: {penjelasan}")
        baris.append("")
        baris.append("Ketik YA untuk lanjut, atau BATAL untuk berhenti.")
        return "\n".join(baris)

    # -- penanganan perintah -------------------------------------------------
    def tangani(self, teks):
        """Tangani satu perintah. Kembalikan (jawaban, masih_jalan)."""
        perintah = " ".join(teks.strip().lower().split())
        if perintah not in PERINTAH_DIIZINKAN:
            return (
                "Perintah tidak dikenali. Ketik 'bantuan' untuk melihat "
                "perintah yang bisa dipakai.",
                True,
            )
        if perintah == "keluar":
            return "Sampai jumpa.", False
        if perintah == "bantuan":
            return TEKS_BANTUAN, True
        if perintah == "status":
            if self.sudah_dijalankan:
                status = "Tiga perubahan sudah dijalankan dan diverifikasi."
            elif self.menunggu_konfirmasi:
                status = "Menunggu konfirmasi: ketik YA untuk lanjut, BATAL untuk berhenti."
            else:
                status = "Belum ada perubahan yang dijalankan."
            return f"Status: {status}", True
        if perintah == "lihat config":
            return ambil_running_config(self.perangkat), True
        if perintah == "jalankan perubahan":
            if self.sudah_dijalankan:
                return "Tiga perubahan sudah dijalankan sebelumnya.", True
            self.menunggu_konfirmasi = True
            return self._pengajuan(), True
        if perintah == "ya":
            if not self.menunggu_konfirmasi:
                return "Tidak ada perubahan yang menunggu konfirmasi.", True
            self.menunggu_konfirmasi = False
            return self.jalankan_alur(), True
        if perintah == "batal":
            self.menunggu_konfirmasi = False
            return "Pengajuan perubahan dibatalkan.", True
        return "Perintah tidak dikenali.", True


# ---------------------------------------------------------------------------
# Perangkat simulasi (mock) — dipakai --simulasi dan unit test
# ---------------------------------------------------------------------------

class _Balasan:
    """Balasan tiruan dari perangkat, meniru objek balasan ncclient."""

    def __init__(self, xml):
        self.data_xml = xml


class MockPerangkat:
    """Perangkat tiruan: menyimpan interface dan route di memori, dan
    merender running-config sebagai XML setiap kali diminta."""

    def __init__(self):
        self.interfaces = {
            "GigabitEthernet1": {
                "description": "UPLINK-KE-ISP",
                "type": "iana-if-type:ethernetCsmacd",
                "ipv4": [{"ip": "192.168.1.2", "netmask": "255.255.255.0"}],
            },
        }
        self.routes = []

    # -- render running-config ----------------------------------------------
    def _render(self):
        bagian_if = []
        for nama, data in self.interfaces.items():
            alamat = "".join(
                f"<address><ip>{a['ip']}</ip><netmask>{a['netmask']}</netmask></address>"
                for a in data.get("ipv4", [])
            )
            ipv4 = f"<ipv4 xmlns=\"{NS_IP}\">{alamat}</ipv4>" if alamat else ""
            deskripsi = (
                f"<description>{data['description']}</description>"
                if data.get("description") else ""
            )
            bagian_if.append(
                f"<interface><name>{nama}</name>{deskripsi}"
                f"<type xmlns:ianaift=\"urn:ietf:params:xml:ns:yang:iana-if-type\">"
                f"{data.get('type', 'ianaift:ethernetCsmacd')}</type>"
                f"<enabled>true</enabled>{ipv4}</interface>"
            )
        bagian_route = "".join(
            f"<route><destination-prefix>{r['tujuan']}</destination-prefix>"
            f"<next-hop><next-hop-address>{r['nexthop']}</next-hop-address>"
            f"</next-hop></route>"
            for r in self.routes
        )
        routing = ""
        if bagian_route:
            routing = (
                f"<routing xmlns=\"{NS_RT}\"><routing-instance><name>default</name>"
                f"<routing-protocols><routing-protocol>"
                f"<type xmlns:rt=\"{NS_RT}\">rt:static</type><name>NETBOT-STATIC</name>"
                f"<static-routes><ipv4 xmlns=\"{NS_V4}\">{bagian_route}</ipv4>"
                f"</static-routes></routing-protocol></routing-protocols>"
                f"</routing-instance></routing>"
            )
        return (
            f"<data xmlns=\"{NS_NETCONF}\">"
            f"<interfaces xmlns=\"{NS_IF}\">{''.join(bagian_if)}</interfaces>"
            f"{routing}</data>"
        )

    # -- operasi NETCONF tiruan ----------------------------------------------
    def get_config(self, source="running"):
        return _Balasan(self._render())

    def edit_config(self, target="running", config=""):
        root = ET.fromstring(config)
        for elemen in root.iter():
            nama = _nama_lokal(elemen.tag)
            operasi = elemen.attrib.get(
                f"{{{NS_NETCONF}}}operation", ""
            ) or elemen.attrib.get("operation", "")
            if nama == "interface":
                nama_if = _teks_anak(elemen, "name")
                if operasi == "delete":
                    self.interfaces.pop(nama_if, None)
                    continue
                data = self.interfaces.setdefault(nama_if, {})
                for anak in elemen:
                    anak_nama = _nama_lokal(anak.tag)
                    if anak_nama == "description":
                        operasi_anak = anak.attrib.get(
                            f"{{{NS_NETCONF}}}operation", ""
                        ) or anak.attrib.get("operation", "")
                        if operasi == "delete" or operasi_anak == "delete":
                            data.pop("description", None)
                        else:
                            data["description"] = (anak.text or "").strip()
                    elif anak_nama == "type":
                        data["type"] = (anak.text or "").strip()
                    elif anak_nama == "ipv4":
                        alamat = []
                        for addr in anak.iter():
                            if _nama_lokal(addr.tag) == "address":
                                alamat.append({
                                    "ip": _teks_anak(addr, "ip"),
                                    "netmask": _teks_anak(addr, "netmask"),
                                })
                        if alamat:
                            data["ipv4"] = alamat
            elif nama == "route":
                tujuan = _teks_anak(elemen, "destination-prefix")
                if operasi == "delete":
                    self.routes = [r for r in self.routes if r["tujuan"] != tujuan]
                    continue
                nexthop = ""
                for anak in elemen.iter():
                    if _nama_lokal(anak.tag) == "next-hop-address":
                        nexthop = (anak.text or "").strip()
                if tujuan and not any(r["tujuan"] == tujuan for r in self.routes):
                    self.routes.append({"tujuan": tujuan, "nexthop": nexthop})
        return _Balasan("<ok/>")

    def close(self):
        pass


# ---------------------------------------------------------------------------
# Simulasi dan CLI
# ---------------------------------------------------------------------------

def simulasi(kirim_webex_asli=False):
    """Jalankan alur chatbot end-to-end dengan perangkat tiruan. Simpan
    running-config sebelum/sesudah sebagai bukti. Bila kirim_webex_asli,
    ringkasannya benar-benar dikirim ke ruang Webex memakai token dan room
    ID dari .env, dengan keterangan perangkat masih simulasi."""
    perangkat = MockPerangkat()
    terkirim = []

    def pengirim_tiruan(token, room_id, pesan):
        terkirim.append({"room_id": room_id, "pesan": pesan})
        return True

    if kirim_webex_asli:
        muat_dotenv()
        token = os.environ.get("WEBEX_TOKEN", "").strip()
        room_id = os.environ.get("WEBEX_ROOM_ID", "").strip()
        if not token or not room_id:
            print("Galat: isi WEBEX_TOKEN dan WEBEX_ROOM_ID di file .env dulu.",
                  file=sys.stderr)
            return 1
        konfigurasi = {
            "host": "192.168.1.1 (simulasi perangkat, pesan Webex asli)",
            "webex_token": token,
            "webex_room_id": room_id,
        }
        bot = Chatbot(perangkat, konfigurasi)
    else:
        konfigurasi = {
            "host": "192.168.1.1 (simulasi)",
            "webex_token": "SIMULASI",
            "webex_room_id": "SIMULASI",
        }
        bot = Chatbot(perangkat, konfigurasi, pengirim_webex=pengirim_tiruan)

    for perintah in ["bantuan", "status", "lihat config", "jalankan perubahan", "YA"]:
        jawaban, _lanjut = bot.tangani(perintah)
        print(f"> {perintah}\n{jawaban}\n")

    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "simulasi")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "running-config-sebelum.txt"), "w", encoding="utf-8") as f:
        f.write(bot.config_sebelum)
    with open(os.path.join(folder, "running-config-sesudah.txt"), "w", encoding="utf-8") as f:
        f.write(bot.config_sesudah)
    print("Running-config sebelum/sesudah tersimpan di folder simulasi/.")
    print()
    if kirim_webex_asli:
        print("Ringkasan di atas sudah dikirim ke ruang Webex asli. "
              "Perangkatnya masih simulasi.")
    else:
        print("Pesan Webex yang akan dikirim (simulasi, belum benar-benar terkirim):")
        print(terkirim[0]["pesan"] if terkirim else "(tidak ada pesan)")
    return 0


def daftar_ruang():
    """Tampilkan ruang Webex milik token di .env, untuk mengambil room ID."""
    muat_dotenv()
    token = os.environ.get("WEBEX_TOKEN", "").strip()
    if not token:
        print("Galat: isi WEBEX_TOKEN di file .env dulu.", file=sys.stderr)
        return 1
    jawaban = requests.get(
        "https://webexapis.com/v1/rooms",
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    if jawaban.status_code != 200:
        print(f"Galat: Webex menolak permintaan (HTTP {jawaban.status_code}). "
              "Periksa tokennya, mungkin sudah kedaluwarsa.", file=sys.stderr)
        return 1
    for ruang in jawaban.json().get("items", []):
        print(f"{ruang.get('title', '(tanpa nama)')}")
        print(f"  WEBEX_ROOM_ID={ruang.get('id', '')}")
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Netbot — chatbot otomasi jaringan (NETCONF + Webex)."
    )
    parser.add_argument(
        "--simulasi",
        action="store_true",
        help="jalankan alur dengan perangkat tiruan",
    )
    parser.add_argument(
        "--kirim-webex",
        action="store_true",
        help="bersama --simulasi: kirim ringkasan ke ruang Webex asli",
    )
    parser.add_argument(
        "--daftar-ruang",
        action="store_true",
        help="tampilkan ruang Webex dan room ID-nya dari token di .env",
    )
    args = parser.parse_args()

    if args.daftar_ruang:
        return daftar_ruang()
    if args.simulasi:
        return simulasi(kirim_webex_asli=args.kirim_webex)

    muat_dotenv()
    try:
        konfigurasi = baca_konfigurasi()
    except ValueError as galat:
        print(f"Galat: {galat}", file=sys.stderr)
        return 1

    print("Menghubungkan ke perangkat lewat NETCONF...")
    try:
        perangkat = buat_koneksi(konfigurasi)
    except Exception as galat:  # noqa: BLE001 — tampilkan apa adanya ke pengguna
        print(f"Galat: tidak bisa terhubung ke {konfigurasi['host']}: {galat}",
              file=sys.stderr)
        return 1

    print(f"Terhubung ke {konfigurasi['host']}. Ketik 'bantuan' untuk mulai.")
    bot = Chatbot(perangkat, konfigurasi)
    try:
        while True:
            try:
                teks = input("netbot> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            jawaban, lanjut = bot.tangani(teks)
            print(jawaban)
            if not lanjut:
                break
    finally:
        try:
            perangkat.close()
        except Exception:  # noqa: BLE001 — tutup saja, jangan crash saat keluar
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

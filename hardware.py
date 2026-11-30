"""Lapisan hardware: 4 motor DC 4WD (2 modul MX1508) dan 2 push button.

Empat roda digerakkan semua (skid-steer). Sisi kiri dan sisi kanan selalu diberi
duty yang sama, jadi kontrol tetap dua angka: (kiri, kanan).


Dua implementasi:
  Hardware     -> Raspberry Pi + gpiozero
  FakeHardware -> merekam semua aksi, dipakai tes dan mode --dry-run

Tombol dibaca lewat event (antrean), bukan polling, supaya tekanan singkat tidak
hilang walau loop sedang sibuk memproses frame. Dengan saklar latching
(``C.PB_LATCHING``), perubahan ke dua arah dihitung satu perintah — lihat
komentar di ``Hardware.__init__``.
"""

from collections import deque
import os

import config as C

LEPAS = "_lepas"          # akhiran event saat saklar latching dimatikan


class Hardware:
    def __init__(self):
        from gpiozero import Button, Motor

        self.kiri_depan = Motor(forward=C.PIN_MOTOR_KIRI_DEPAN_MAJU,
                                backward=C.PIN_MOTOR_KIRI_DEPAN_MUNDUR)
        self.kiri_belakang = Motor(forward=C.PIN_MOTOR_KIRI_BELAKANG_MAJU,
                                   backward=C.PIN_MOTOR_KIRI_BELAKANG_MUNDUR)
        self.kanan_depan = Motor(forward=C.PIN_MOTOR_KANAN_DEPAN_MAJU,
                                 backward=C.PIN_MOTOR_KANAN_DEPAN_MUNDUR)
        self.kanan_belakang = Motor(forward=C.PIN_MOTOR_KANAN_BELAKANG_MAJU,
                                    backward=C.PIN_MOTOR_KANAN_BELAKANG_MUNDUR)
        self._antrian = deque()
        self.pb = {}
        for nama, pin in (("teh", C.PIN_PB_TEH), ("fanta", C.PIN_PB_FANTA)):
            tombol = Button(pin, pull_up=True, bounce_time=C.BOUNCE_S)
            tombol.when_pressed = (lambda n=nama: self._antrian.append(n))
            if C.PB_LATCHING:
                # Saklar latching: posisi = perintah. ON (terkunci) = cari botol
                # itu, OFF (dilepas) = berhenti. Pelepasan dikirim sebagai
                # "<nama>" + LEPAS supaya main.py bisa membedakannya.
                tombol.when_released = (lambda n=nama: self._antrian.append(n + LEPAS))
            self.pb[nama] = tombol

    def tombol_aktif(self):
        """Nama saklar yang sedang ON (berguna untuk latching saat program mulai)."""
        return [n for n, t in self.pb.items() if t.is_pressed]

    # ------------------------------------------------------------------ tombol
    def read_button(self):
        """Nama tombol yang ditekan sejak pembacaan terakhir, atau None."""
        return self._antrian.popleft() if self._antrian else None

    # ------------------------------------------------------------------- motor
    def drive(self, kiri, kanan):
        k = C.clamp(kiri, -1.0, 1.0)
        n = C.clamp(kanan, -1.0, 1.0)
        self.kiri_depan.value = k
        self.kiri_belakang.value = k
        self.kanan_depan.value = n
        self.kanan_belakang.value = n

    def stop(self):
        for roda in (self.kiri_depan, self.kiri_belakang,
                     self.kanan_depan, self.kanan_belakang):
            roda.value = 0.0

    def close(self):
        self.stop()
        for tombol in self.pb.values():
            tombol.close()


class FakeHardware:
    """Tanpa GPIO. Semua aksi dicatat di ``aksi`` supaya bisa diperiksa tes."""

    def __init__(self):
        self._antrian = deque()
        self.aksi = []
        self.drive_terakhir = (0.0, 0.0)
        self.ditutup = False

    # Tes / dry-run memanggil ini untuk meniru jari menekan tombol.
    def tekan(self, nama):
        self._antrian.append(nama)

    # Meniru saklar latching dimatikan (kontak terbuka lagi).
    def lepas(self, nama):
        self._antrian.append(nama + LEPAS)

    def tombol_aktif(self):
        return []

    def read_button(self):
        return self._antrian.popleft() if self._antrian else None

    def drive(self, kiri, kanan):
        self.drive_terakhir = (round(C.clamp(kiri, -1.0, 1.0), 3),
                               round(C.clamp(kanan, -1.0, 1.0), 3))
        self.aksi.append(("drive",) + self.drive_terakhir)

    def stop(self):
        self.drive_terakhir = (0.0, 0.0)
        self.aksi.append(("stop",))

    def close(self):
        self.ditutup = True
        self.stop()


def make():
    """Hardware asli kecuali ROBOT_DRY=1."""
    if os.environ.get("ROBOT_DRY") == "1":
        return FakeHardware()
    return Hardware()

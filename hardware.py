"""Lapisan hardware: 4 motor DC 4WD (2 modul MX1508), 2 push button, 1 ultrasonik.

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
import time

import config as C

LEPAS = "_lepas"          # akhiran event saat saklar latching dimatikan


def _ultrasonik():
    """HC-SR04 lewat gpiozero, diukur di thread milik gpiozero.

    Dua jebakan DistanceSensor bawaan yang ditutup di sini:
      - partial=False (bawaan) membuat .distance MENUNGGU antrean penuh; tanpa
        pantulan antrean tak pernah penuh -> loop robot macet. Maka partial=True.
      - pembacaan gagal dibuang, angka lama tetap di antrean -> t_valid dicatat
        supaya jarak_cm() bisa menolak data basi.
    """
    import warnings
    from gpiozero import DistanceSensor

    class _US(DistanceSensor):
        t_valid = -1e9

        def _read(self):
            v = super()._read()
            if v is not None:
                self.t_valid = time.monotonic()
            return v

    warnings.filterwarnings("ignore", module="gpiozero")   # spam "no echo"
    return _US(echo=C.PIN_US_ECHO, trigger=C.PIN_US_TRIG, queue_len=3,
               partial=True, max_distance=C.US_JARAK_MAKS_CM / 100.0)


class Hardware:
    def __init__(self):
        try:
            from gpiozero import Button, Motor
        except ImportError:                 # laptop: paket GPIO memang tidak ada
            raise RuntimeError(
                "gpiozero tidak terpasang — ini mode Pi. Di laptop pakai "
                "--no-motor (kamera asli, motor palsu) atau --dry-run")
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

        self.us = _ultrasonik() if C.US_AKTIF else None

    def jarak_cm(self):
        """Jarak ke depan (cm), atau None kalau sensor mati / tidak ada pantulan."""
        if self.us is None:
            return None
        # Pembacaan valid terakhir harus baru: tanpa ini angka lama (mis. 15 cm)
        # tetap terbaca selamanya setelah kabel ECHO lepas.
        if time.monotonic() - self.us.t_valid > C.US_BASI_S:
            return None
        cm = self.us.distance * 100.0
        return cm if 0.0 < cm < C.US_JARAK_MAKS_CM - 1.0 else None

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
        if self.us is not None:
            self.us.close()


class FakeHardware:
    """Tanpa GPIO. Semua aksi dicatat di ``aksi`` supaya bisa diperiksa tes."""

    def __init__(self):
        self._antrian = deque()
        self.aksi = []
        self.drive_terakhir = (0.0, 0.0)
        self.ditutup = False
        self.jarak = None          # tes mengisi ini untuk meniru ultrasonik

    def jarak_cm(self):
        return self.jarak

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

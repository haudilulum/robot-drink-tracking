"""Uji integrasi: dunia sintetis closed-loop -> Robot (tanpa HSV, tanpa model).

Botol bergeser ke tengah saat robot berbelok dan membesar saat robot maju.
Detektornya menggantikan model YOLO: ia membaca keadaan dunia langsung, jadi
yang teruji adalah loop kendali — bukan akurasi model.

Dijalankan dua kali: tanpa ultrasonik (berhenti dari lebar kotak) dan dengan
ultrasonik palsu yang jaraknya mengikuti ukuran botol (jarak ~ 1/ukuran).
"""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import cv2
import numpy as np

import config as C
import hardware as hw_mod
import vision
from main import Robot


def bgr(h, s=200, v=150):
    return tuple(int(x) for x in cv2.cvtColor(np.uint8([[[h, s, v]]]), cv2.COLOR_HSV2BGR)[0, 0])


class Dunia:
    """cx 0..1 posisi botol di frame, u = ukuran botol dalam piksel."""

    def __init__(self, h=12, cx=0.80, u=60):
        self.h, self.cx, self.u = h, cx, u

    def frame(self, kiri, kanan):
        # berbelok menggeser botol di frame; maju mendekatkan.
        # (Dulu cx juga ditarik ke tengah tiap frame — itu membuat botol
        # "merapat sendiri" sehingga robot bisa lulus tanpa pernah berbelok.)
        self.cx += (kanan - kiri) * 0.12
        self.cx = float(np.clip(self.cx, 0.05, 0.95))
        if (kiri + kanan) > 0:
            self.u = min(420.0, self.u + 6.0 * (kiri + kanan))
        img = np.full((C.FRAME_H, C.FRAME_W, 3), bgr(0, 0, 30), np.uint8)
        x = int(self.cx * C.FRAME_W - self.u / 2)
        y = int(240 - self.u / 2)
        cv2.rectangle(img, (x, y), (x + int(self.u), y + int(self.u)), bgr(self.h), -1)
        return img


class DetektorDunia:
    """Pengganti model YOLO: kotak diambil dari keadaan dunia, bukan dari piksel."""

    def __init__(self, dunia, hw, label="teh"):
        self.dunia, self.hw, self.label = dunia, hw, label
        self.generasi = 0

    def read(self):
        kiri, kanan = self.hw.drive_terakhir
        self.dunia.frame(kiri, kanan)      # botol bergeser sesuai gerak robot
        return self.dunia

    def detect(self, dunia):
        self.generasi += 1                 # tiap panggilan = deteksi baru
        u = dunia.u / C.FRAME_W
        return [vision.Deteksi(self.label, dunia.cx, 0.5, u, u, 0.90)]

    def close(self):
        pass


class Jam:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def maju(self, dt):
        self.t += dt


class HwUltrasonik(hw_mod.FakeHardware):
    """FakeHardware + jarak dari dunia. Kamera nyata (f ~ 554 px, botol 6,5 cm):
    w = W_BERHENTI (0,18) ~ 31 cm, dan jarak berbanding terbalik dengan ukuran."""

    def __init__(self, dunia):
        super().__init__()
        self.dunia = dunia

    def jarak_cm(self):
        return 31.0 * (C.W_BERHENTI * C.FRAME_W) / self.dunia.u


def jalankan(label, cx_awal, hue=12, ultrasonik=False):
    dunia = Dunia(h=hue, cx=cx_awal)
    hw = HwUltrasonik(dunia) if ultrasonik else hw_mod.FakeHardware()
    det = DetektorDunia(dunia, hw, label=label)
    jam = Jam()
    r = Robot(hw=hw, det=det, verbose=False, jam=jam, tidur=lambda _s: None)

    hw.tekan(label)
    jejak = []
    for i in range(400):
        r.step(det.read())
        jejak.append((i, r.state, hw.drive_terakhir, round(dunia.cx, 2), round(dunia.u)))
        jam.maju(0.05)
        if r.state == "IDLE" and i > 10:
            break

    masalah = []
    if ("stop",) not in hw.aksi:
        masalah.append("motor tidak pernah dihentikan")
    if r.state != "IDLE":
        masalah.append(f"state akhir {r.state}")
    if hw.drive_terakhir != (0.0, 0.0):
        masalah.append("motor tidak berhenti")
    if abs(dunia.cx - 0.5) > 0.15:
        masalah.append(f"berhenti saat botol tidak di tengah (cx={dunia.cx:.2f})")

    if ultrasonik and hw.jarak_cm() > C.JARAK_BERHENTI_CM + 2:
        masalah.append(f"berhenti terlalu jauh ({hw.jarak_cm():.0f} cm)")

    arah_awal = "kanan" if cx_awal > 0.5 else "kiri"
    belok = [d for _, st, d, _, _ in jejak if st == "DEKATI"]
    if arah_awal == "kanan" and not any(d[0] > d[1] for d in belok):
        masalah.append("tidak berbelok kanan")
    if arah_awal == "kiri" and not any(d[1] > d[0] for d in belok):
        masalah.append("tidak berbelok kiri")

    sensor = "ultrasonik" if ultrasonik else "lebar kotak"
    jarak = f" jarak_akhir={hw.jarak_cm():.0f}cm" if ultrasonik else ""
    print(f"{label} [{sensor}]: langkah={len(jejak)} cx_akhir={dunia.cx:.2f}{jarak} "
          f"-> {'LULUS' if not masalah else 'GAGAL: ' + '; '.join(masalah)}")
    return not masalah


def main():
    ok = True
    ok &= jalankan("teh", 0.80)     # botol di kanan
    ok &= jalankan("fanta", 0.15, hue=55)   # botol hijau di kiri
    ok &= jalankan("teh", 0.80, ultrasonik=True)
    ok &= jalankan("fanta", 0.15, hue=55, ultrasonik=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

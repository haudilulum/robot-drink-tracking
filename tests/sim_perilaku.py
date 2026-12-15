"""Simulasi tertutup: robot mendekati botol dengan latensi deteksi ~1 s.

Dipakai untuk membandingkan perilaku kendali sebelum/sesudah perbaikan.
Bukan bagian unit test; jalankan manual:  python tests/sim_perilaku.py
"""
import math
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR))

import config as C  # noqa: E402
import main as M  # noqa: E402
import vision  # noqa: E402

FOV = 60.0                 # derajat, horizontal
BOTOL_M = 0.065            # lebar botol (m)
V_PER_DUTY = 0.45          # m/s per satuan duty
W_PER_DUTY = 85.0          # derajat/s per satuan selisih duty
DT = 0.05


class Sim:
    def __init__(self, bx=0.0, by=2.0):
        self.t = 0.0
        self.x, self.y, self.th = 0.0, 0.0, 0.0
        self.bx, self.by = bx, by
        self.duty = (0.0, 0.0)
        self.jejak = []

    # --- kamera -----------------------------------------------------
    def lihat(self):
        dx, dy = self.bx - self.x, self.by - self.y
        z = math.hypot(dx, dy)
        bearing = math.degrees(math.atan2(dy, dx)) - self.th
        bearing = (bearing + 180) % 360 - 180
        if abs(bearing) > FOV / 2 or z <= 0.05:
            return None
        # cx: gambar y ke bawah, target di kiri sumbu -> cx < 0,5
        cx = 0.5 - (math.tan(math.radians(bearing)) / math.tan(math.radians(FOV / 2))) * 0.5
        w = BOTOL_M / (2 * z * math.tan(math.radians(FOV / 2)))
        return cx, w

    def jarak(self):
        return math.hypot(self.bx - self.x, self.by - self.y) * 100

    def maju(self, dt):
        kiri, kanan = self.duty
        v = (kiri + kanan) / 2 * V_PER_DUTY
        w = (kanan - kiri) * W_PER_DUTY
        self.th += w * dt
        self.x += v * math.cos(math.radians(self.th)) * dt
        self.y += v * math.sin(math.radians(self.th)) * dt
        self.t += dt


class SimHW:
    def __init__(self, sim):
        self.sim = sim

    def read_button(self):
        return None

    def drive(self, kiri, kanan):
        self.sim.duty = (kiri, kanan)
        self.sim.jejak.append((self.sim.t, kiri, kanan))

    def stop(self):
        self.drive(0.0, 0.0)

    def jarak_cm(self):
        return self.sim.jarak()

    def tombol_aktif(self):
        return []

    def close(self):
        pass


class SimDet:
    """Deteksi dengan latensi: hasil diambil dari pose LATENCY s yang lalu."""

    def __init__(self, sim, latency=1.0, siklus=0.35):
        self.sim = sim
        self.latency = latency
        self.siklus = siklus
        self.target = None
        self.generasi = 0
        self._hist = []          # (t, cx, w)
        self._berikut = 0.0
        self._hasil = []         # cache antar-inferensi, seperti AsyncDetector

    def set_target(self, label):
        self.target = label

    def read(self):
        return None

    def detect(self, _frame):
        t = self.sim.t
        hasil = self.sim.lihat()
        if hasil is not None:
            self._hist.append((t, hasil[0], hasil[1]))
        self._hist = [(tt, cx, w) for tt, cx, w in self._hist if tt > t - 3.0]
        if t < self._berikut:
            return list(self._hasil)
        self._berikut = t + self.siklus
        lalu = t - self.latency
        cocok = [h for h in self._hist if h[0] <= lalu]
        if self.target is not None and cocok:
            _, cx, w = cocok[-1]
            self._hasil = [vision.Deteksi(self.target, cx, 0.5, w, w * 1.2, 0.9)]
        else:
            self._hasil = []
        if self._hasil:
            self.generasi += 1
        return list(self._hasil)

    def close(self):
        pass


def jalankan(botol=(0.0, 2.0), batas=25.0, verbose=False, latency=1.0):
    sim = Sim(bx=botol[0], by=botol[1])
    hw = SimHW(sim)
    det = SimDet(sim, latency=latency)
    robot = M.Robot(hw=hw, det=det, verbose=verbose, jam=lambda: sim.t,
                    tidur=lambda s: None)
    robot.mulai("teh")
    belok_arah = []
    t_dekati = None
    while sim.t < batas:
        robot.step(None)
        if robot.state == "DEKATI" and t_dekati is None:
            t_dekati = sim.t
        if robot.state in ("IDLE",):
            if t_dekati is not None:
                break
        sim.maju(DT)
        kiri, kanan = sim.duty
        if abs(kiri - kanan) > 1e-6:
            belok_arah.append(1 if kiri > kanan else -1)
        if robot.state == "IDLE" and t_dekati is None and sim.t > 12:
            break

    flips = sum(1 for a, b in zip(belok_arah, belok_arah[1:]) if a != b)
    return {
        "berhenti": robot.state == "IDLE" and t_dekati is not None,
        "t_total": round(sim.t, 2),
        "t_dekati": None if t_dekati is None else round(t_dekati, 2),
        "jarak_akhir_cm": round(sim.jarak(), 1),
        "putaran_total_deg": round(abs(sim.th), 1),
        "balik_arah_belok": flips,
        "langkah_belok": len(belok_arah),
    }


if __name__ == "__main__":
    if "--lama" in sys.argv:            # bandingkan kendali P kontinu lama
        C.PULSA_BELOK = False
        print("mode: P kontinu 20 Hz (lama)")
    lat = 1.0
    if "--latency" in sys.argv:
        lat = float(sys.argv[sys.argv.index("--latency") + 1])
    print(f"latensi deteksi {lat:.1f} s")
    for nama, pos in (("depan 2,0 m", (2.0, 0.0)),
                      ("geser 0,6 m", (2.0, 0.6)),
                      ("geser -0,9 m", (1.8, -0.9)),
                      ("geser 1,2 m", (1.6, 1.2))):
        print(nama, jalankan(pos, batas=40.0, verbose=False, latency=lat))

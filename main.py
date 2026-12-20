"""State machine robot teh-fanta.

Alur:
    IDLE --PB1/PB2--> CARI (putar-periksa) --target stabil--> DEKATI --cukup dekat--> SAMPAI
    CARI --timeout--> GAGAL
    DEKATI --target hilang > GRACE--> CARI
    Jarak berhenti dari ultrasonik; lebar kotak hanya cadangan bila sensor
    tidak memberi pantulan (atau tidak ada, mis. di laptop).
    Tombol momentary (PB_LATCHING=False): tekan = mulai; tombol yang sama
    ditekan lagi saat robot bergerak = berhenti; tombol lain = ganti target.
    Latching (PB_LATCHING=True): saklar ON = cari, OFF = berhenti.

Jalan di Pi        : .venv/bin/python main.py
Laptop, webcam     : python main.py --no-motor --debug foto/debug
Laptop, satu foto  : python main.py --foto botol.jpg --foto-keluar hasil.jpg
Tanpa apa pun      : python main.py --dry-run --seconds 20
"""

import argparse
import collections
import csv
import os
import sys
import time

import config as C
import hardware
import vision


class Robot:
    def __init__(self, hw=None, det=None, verbose=True, jam=None, tidur=None):
        self.hw = hw if hw is not None else hardware.make()
        self.det = det if det is not None else vision.make()
        self.verbose = verbose
        self.jam = jam if jam is not None else time.monotonic
        self.tidur = tidur if tidur is not None else time.sleep

        self.state = "IDLE"
        self.target = None

        self.t_mulai = 0.0          # masuk state sekarang
        self.t_lihat = 0.0          # terakhir target terlihat
        self.t_fase = 0.0           # masuk fase putar/periksa
        self.stabil = 0
        self.fase = "periksa"
        self.arah = 1               # +1 kiri, -1 kanan
        self.langkah = 0
        self.perintah_ingat = (0.0, 0.0)   # duty terakhir saat maju ke target
        self.generasi_stabil = -1          # generasi hasil deteksi yang dihitung
        self.lebar_riwayat = collections.deque(maxlen=C.W_FILTER_N)
        self.jeda_awal = False             # True: masih diam setelah tombol ditekan
        self.gen_dekati = -1               # generasi deteksi terakhir yang dipakai
        self.pulsa = None                  # (t_selesai, arah) koreksi arah aktif
        self.d_terakhir = None             # deteksi terakhir (untuk log CSV)
        self.duty_terakhir = (0.0, 0.0)    # duty roda terakhir (untuk log CSV)

    # ---------------------------------------------------------------- utilitas
    def log(self, *a):
        if self.verbose:
            print(f"[{self.state:6}]", *a, flush=True)

    def ke(self, state):
        self.state = state
        self.t_mulai = self.jam()

    def mulai(self, target):
        if self.state != "IDLE":
            self._diam()
        self.target = target
        if hasattr(self.det, "set_target"):
            self.det.set_target(target)
        self.ke("CARI")
        self.stabil = 0
        self.arah = 1
        self.langkah = 0
        self.fase = "periksa"
        self.t_fase = self.jam()
        self.jeda_awal = True
        self.perintah_ingat = (0.0, 0.0)
        self.generasi_stabil = -1
        self.gen_dekati = -1
        self.pulsa = None
        self.lebar_riwayat.clear()
        self.log(f"tombol {target} -> mulai mencari")

    def berhenti(self, alasan=""):
        self._diam()
        self.target = None
        if hasattr(self.det, "set_target"):
            self.det.set_target(None)
        self.ke("IDLE")
        self.log("berhenti", alasan)

    def sampai(self):
        self._diam()
        self.log(f"sampai di {self.target}")
        self.tidur(C.PAUSE_SAMPAI_S)
        self.berhenti("(sampai)")

    def gagal(self, alasan):
        self._diam()
        self.log(f"menyerah: {alasan}")
        self.target = None
        if hasattr(self.det, "set_target"):
            self.det.set_target(None)
        self.ke("IDLE")

    def _duty(self, nilai):
        """Duty satu roda: 0 kalau kecil (deadband), selain itu minimal SPEED_MIN."""
        if abs(nilai) < 0.05:
            return 0.0
        tanda = 1.0 if nilai > 0 else -1.0
        return tanda * max(abs(nilai), C.SPEED_MIN)

    def _gerak(self, kiri, kanan):
        """Perintah motor + catat duty untuk log CSV."""
        self.duty_terakhir = (kiri, kanan)
        self.hw.drive(kiri, kanan)

    def _diam(self):
        self.duty_terakhir = (0.0, 0.0)
        self.hw.stop()

    # ------------------------------------------------------------------- loop
    def _tombol(self, pb):
        """Satu event tombol -> perintah.

        Momentary : tekan = mulai; tombol sama ditekan lagi = berhenti.
        Latching  : saklar ON = cari botol itu; OFF = berhenti. Kalau saklar
                    yang lain masih ON, robot pindah ke target itu.
        """
        if pb.endswith(hardware.LEPAS):                 # saklar latching dimatikan
            nama = pb[: -len(hardware.LEPAS)]
            if self.state == "IDLE" or nama != self.target:
                return                                  # mis. OFF setelah sampai
            lain = [n for n in self.hw.tombol_aktif() if n != nama]
            if lain:
                self.mulai(lain[0])
            else:
                self.berhenti(f"(saklar {nama} OFF)")
            return
        if self.state != "IDLE" and pb == self.target:
            if not C.PB_LATCHING:
                self.berhenti("(tombol sama ditekan lagi)")
            return                                      # latching: sudah jalan
        self.mulai(pb)                                  # tombol lain = ganti target

    def step(self, frame):
        t = self.jam()

        pb = self.hw.read_button()
        if pb:
            self._tombol(pb)
            return

        if self.state == "IDLE":
            self._diam()
            return

        if self.state == "CARI":
            self._cari(frame, t)
            return

        if self.state == "DEKATI":
            self._dekati(frame, t)

    # ------------------------------------------------------------ cari target
    def _cari(self, frame, t):
        if t - self.t_mulai > C.TIMEOUT_CARI_S:
            self.gagal(f"{C.TIMEOUT_CARI_S:.0f} s tidak menemukan {self.target}")
            return

        if self.fase == "putar":
            self._gerak(C.SPEED_PUTAR * self.arah, -C.SPEED_PUTAR * self.arah)
            if t - self.t_fase >= self._durasi_putar():
                self._diam()
                self.fase = "periksa"
                self.t_fase = t
            return

        # fase periksa: chassis diam dulu, baru kamera dipercaya
        self._diam()
        d = vision.pilih_target(self.det.detect(frame), self.target)
        if d is not None:
            # Dengan detektor async, detect() mengembalikan hasil cache yang sama
            # berkali-kali; tanpa cek generasi, satu deteksi bisa langsung
            # dianggap "3 frame stabil".
            generasi = getattr(self.det, "generasi", None)
            baru = generasi is None or generasi != self.generasi_stabil
            if baru:
                self.stabil += 1
                self.generasi_stabil = generasi
            self.t_lihat = t
            self.t_fase = t
            if self.stabil >= C.FRAME_STABIL:
                self.ke("DEKATI")
                self.log(f"target {d} -> dekati")
            return

        self.stabil = 0
        if self.jeda_awal:
            if t - self.t_mulai < C.JEDA_AWAL_S:
                return
            self.jeda_awal = False
            self.t_fase = t
        if t - self.t_fase < C.JEDA_PERIKSA_S:
            return
        self._langkah_berikut()

    def _durasi_putar(self):
        return max(C.MIN_PUTAR_S, C.SUDUT_LANGKAH / float(C.DERAJAT_PER_DETIK))

    def _langkah_berikut(self):
        self.langkah += 1
        if self.langkah >= C.LANGKAH_PER_ARAH:
            self.langkah = 0
            self.arah *= -1                   # sudah 360 derajat, balik arah
        self.fase = "putar"
        self.t_fase = self.jam()

    # -------------------------------------------------------------- mendekati
    def _dekati(self, frame, t):
        d = vision.pilih_target(self.det.detect(frame), self.target)
        self.d_terakhir = d
        jarak = self.hw.jarak_cm()

        if d is None:
            # Terlalu dekat, kamera kehilangan botol (memenuhi frame / di bawah
            # pandangan) tapi sensor melihat sesuatu tepat di depan: itu botolnya.
            if jarak is not None and jarak <= C.JARAK_BERHENTI_CM:
                self.log(f"botol hilang dari kamera, ultrasonik {jarak:.0f} cm -> sampai")
                self.sampai()
                return
            # Deteksi putus sesaat bukan alasan berhenti — tapi juga bukan
            # alasan maju buta. Kalau kamera tidak melihat botol DAN sensor
            # tidak memantul, robot sedang dekat tanpa satu pun yang tahu
            # posisinya: tahan, jangan teruskan perintah terakhir (dulu robot
            # menabrak karena buta di kedua kanal). Saat masih jauh (sensor
            # > JARAK_MULAI_PELAN_CM) perintah terakhir boleh diteruskan.
            if jarak is None or jarak <= C.JARAK_MULAI_PELAN_CM:
                self._diam()
                self.pulsa = None
            else:
                self._gerak(*self.perintah_ingat)
            if t - self.t_lihat > C.GRACE_HILANG_S:
                self.log("target hilang -> cari ulang")
                self.ke("CARI")
                self.stabil = 0
                self.fase = "periksa"
                self.t_fase = t
            return

        self.t_lihat = t

        # Ultrasonik: botol di tengah frame = pantulan sensor berasal dari botol.
        # Kalau botol di samping tapi ada benda sedekat itu di depan, itu
        # rintangan; berhenti juga, jangan menabrak.
        if jarak is not None and jarak <= C.JARAK_BERHENTI_CM:
            if abs(d.cx - 0.5) <= C.US_TENGAH:
                self.log(f"ultrasonik {jarak:.0f} cm -> sampai")
                self.sampai()
            else:
                self.gagal(f"rintangan {jarak:.0f} cm di depan, botol di samping")
            return

        # Cadangan dari lebar kotak (w = f * LEBAR_BOTOL / Z). Dua penjaga:
        #  - kotak menyentuh tepi kiri/kanan = botol lebih lebar dari frame,
        #    lebarnya terpotong sehingga angkanya justru terlalu kecil;
        #  - nilai antar deteksi diratakan median supaya satu frame yang
        #    kebetulan besar tidak membuat robot berhenti.
        menyentuh_tepi = ((d.cx - d.w / 2) <= C.TEPI_FRAME or
                          (d.cx + d.w / 2) >= 1.0 - C.TEPI_FRAME)
        if menyentuh_tepi and d.w >= C.W_BERHENTI * 0.8:
            self.log(f"botol memenuhi frame (w={d.w:.2f}) -> sampai")
            self.sampai()
            return
        if not menyentuh_tepi:
            self.lebar_riwayat.append(d.w)
        urut = sorted(self.lebar_riwayat)
        lebar = urut[len(urut) // 2] if urut else d.w

        # Lebar kotak sebagai cadangan: sensor tidak memberi pantulan, ATAU
        # sensor melapor jauh padahal kotak sudah besar (pancaran meleset dari
        # botol dan memantul dari dinding di belakangnya).
        # Jangan menyatakan "sampai" kalau botol masih jauh dari tengah: lebar
        # kotak bisa mencapai ambang saat robot berbelok (badan miring), dan
        # berhenti di posisi menyamping berarti botol tidak di depan sensor.
        if (lebar >= C.W_BERHENTI and abs(d.cx - 0.5) <= C.US_TENGAH
                and (jarak is None or jarak > C.JARAK_MULAI_PELAN_CM)):
            self.sampai()
            return

        if t - self.t_mulai > C.TIMEOUT_DEKATI_S:
            self.gagal(f"{C.TIMEOUT_DEKATI_S:.0f} s tidak sampai (tersangkut?)")
            return

        # gas: penuh saat jauh, turun linier saat mendekat (anti-tabrak).
        # f = 0 jauh .. 1 di titik berhenti; dari sensor kalau ada, lebar kalau tidak.
        if jarak is not None and jarak <= C.JARAK_MULAI_PELAN_CM:
            f = ((C.JARAK_MULAI_PELAN_CM - jarak) /
                 (C.JARAK_MULAI_PELAN_CM - C.JARAK_BERHENTI_CM))
        else:
            f = ((lebar - C.W_MULAI_PELAN) /
                 (C.W_BERHENTI - C.W_MULAI_PELAN))
        dasar = C.SPEED_MAJU + (C.SPEED_MIN - C.SPEED_MAJU) * C.clamp(f, 0, 1)

        # --- koreksi arah ---------------------------------------------
        # Satu deteksi baru = satu pulsa belok berdurasi terbatas. Selama
        # menunggu deteksi berikutnya (0,5-1,2 s) perintah yang sama TIDAK
        # diulang, jadi sudut yang ditempuh tidak melebihi galat arah saat
        # deteksi itu datang.
        error = d.cx - 0.5                    # >0 berarti target di kanan
        # Sudah dekat? Jangan maju lagi kalau botol belum di tengah: di jarak
        # ini sinar ultrasonik (berkas sempit) tidak lagi mengenai botol yang
        # menyamping, dan kamera bisa kehilangan botol karena terlalu dekat.
        # Robot berputar di tempat dulu sampai botol masuk pita tengah.
        dekat = ((jarak is not None and jarak <= C.JARAK_MULAI_PELAN_CM) or
                 lebar >= C.W_MULAI_PELAN)
        putar_tempat = bool(C.PUSATKAN_DEKAT and dekat and
                            abs(error) > C.CX_TOLERANSI)
        belok = 0.0
        if C.PULSA_BELOK:
            generasi = getattr(self.det, "generasi", None)
            if generasi is None or generasi != self.gen_dekati:
                self.gen_dekati = generasi
                if abs(error) > C.CX_TOLERANSI:
                    belok = C.clamp(C.KP_BELOK * error,
                                    -C.KOREKSI_MAKS, C.KOREKSI_MAKS)
                    sudut = min(abs(error) * C.FOV_DEG,
                                C.BELOK_MAKS_DERAJAT)
                    # laju putar sebanding duty belok; acuan: SPEED_PUTAR
                    # menghasilkan DERAJAT_PER_DETIK. Saat berputar di tempat
                    # seluruh duty pergi ke putaran, jadi laju = DERAJAT_PER_DETIK.
                    if putar_tempat:
                        laju = C.DERAJAT_PER_DETIK
                    else:
                        laju = (C.DERAJAT_PER_DETIK *
                                max(abs(belok), C.SPEED_MIN) / C.SPEED_PUTAR)
                    lama = C.clamp(sudut / max(laju, 1e-6),
                                   C.BELOK_MIN_S, C.BELOK_MAKS_S)
                    self.pulsa = (t + lama, belok)
                else:
                    self.pulsa = None
            if self.pulsa is not None:
                selesai, belok = self.pulsa
                if t >= selesai:
                    self.pulsa = None
                    belok = 0.0

        if C.PULSA_BELOK and putar_tempat:
            # poros: kiri maju, kanan mundur (atau sebaliknya), tanpa maju
            if belok != 0.0:
                arah = 1.0 if belok > 0 else -1.0
                kiri = arah * C.SPEED_BELOK
                kanan = -arah * C.SPEED_BELOK
            else:
                kiri = kanan = 0.0
        elif C.PULSA_BELOK:
            kiri, kanan = self._duty(dasar + belok), self._duty(dasar - belok)
        else:                                  # kendali P kontinu (lama)
            belok = C.clamp(C.KP_BELOK * error, -C.KOREKSI_MAKS, C.KOREKSI_MAKS)
            kiri, kanan = self._duty(dasar + belok), self._duty(dasar - belok)
        self.perintah_ingat = (kiri, kanan)   # target statis: dipakai saat deteksi putus
        self._gerak(kiri, kanan)


# ---------------------------------------------------------------------- CLI
def _jadwal_dry_run(hw, t_mulai, saat=1.0, tombol="teh"):
    """Suntik satu tekanan tombol pada mode --dry-run."""
    if hasattr(hw, "tekan") and time.monotonic() - t_mulai > saat:
        hw.tekan(tombol)
        return True
    return False


def uji_foto(path, keluar=None):
    """Jalankan model pada satu gambar. Untuk laptop: cek model tanpa kamera/GPIO."""
    frame = vision.cv2.imread(path)
    if frame is None:
        print(f"gambar tidak bisa dibaca: {path}")
        return 2
    if os.environ.get("VISION_BACKEND", C.VISION_BACKEND) == "warna":
        det = vision.WarnaDetector()
        saran = "  tidak ada kotak: cek warna.json / ambang hue hasil kalibrasi"
    else:
        det = vision.YoloDetector()
        saran = ("  tidak ada kotak: cek CONF_MIN, YOLO_IMGSZ, "
                 "atau versi OpenCV (harus 5.x)")
    daftar = det.detect(frame)
    print(f"{path}: {len(daftar)} deteksi (CONF_MIN={C.CONF_MIN})")
    for d in daftar:
        print(f"  {d}  <- w={d.w:.2f} (berhenti di {C.W_BERHENTI:.2f})")
    if not daftar:
        print(saran)
    if keluar:
        vision.cv2.imwrite(keluar, vision.gambar_debug(frame, daftar))
        print(f"gambar beranotasi -> {keluar}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Robot pencari teh/fanta (Pi 3B+)")
    ap.add_argument("--dry-run", action="store_true",
                    help="tanpa GPIO dan kamera (hardware + visi palsu)")
    ap.add_argument("--no-motor", action="store_true",
                    help="kamera + model sungguhan, motor/GPIO dipalsukan (mode laptop)")
    ap.add_argument("--kamera", type=int, default=None,
                    help="indeks kamera (laptop sering bukan 0)")
    ap.add_argument("--foto", metavar="FILE", default=None,
                    help="uji model pada satu gambar lalu keluar")
    ap.add_argument("--foto-keluar", metavar="FILE", default=None,
                    help="simpan hasil --foto sebagai gambar beranotasi")
    ap.add_argument("--seconds", type=float, default=0, help="batas waktu uji (detik)")
    ap.add_argument("--vision", default=None,
                    choices=["yolo", "warna", "fake"],
                    help="backend visi (menimpa config); warna = baseline HSV")
    ap.add_argument("--warna", metavar="JSON", default=None,
                    help="ambang warna baseline (untuk --vision warna)")
    ap.add_argument("--debug", metavar="DIR", default=None,
                    help="simpan frame beranotasi tiap N frame")
    ap.add_argument("--debug-setiap", type=int, default=15)
    ap.add_argument("--tombol-uji", default="teh",
                    choices=["teh", "fanta"], help="tombol yang disuntik saat --dry-run")
    ap.add_argument("--diam", action="store_true", help="log hanya perpindahan state")
    ap.add_argument("--log", metavar="CSV", default=None,
                    help="tulis log per frame (t_s,state,target,label,cx,cy,w,conf,"
                         "jarak_cm,pwm_kiri,pwm_kanan) untuk data uji")
    args = ap.parse_args(argv)

    if args.kamera is not None:
        os.environ["KAMERA_INDEKS"] = str(args.kamera)
    if args.vision:
        os.environ["VISION_BACKEND"] = args.vision
    if args.warna:
        os.environ["WARNA_JSON"] = args.warna
    if args.foto:
        return uji_foto(args.foto, args.foto_keluar)
    if args.dry_run:
        os.environ["ROBOT_DRY"] = "1"
        os.environ["VISION_BACKEND"] = "fake"
    if args.no_motor:
        os.environ["ROBOT_DRY"] = "1"          # GPIO palsu, kamera + model tetap asli
    dry = os.environ.get("ROBOT_DRY") == "1"

    if args.debug:
        os.makedirs(args.debug, exist_ok=True)

    try:
        robot = Robot(verbose=not args.diam)
    except RuntimeError as e:                   # kamera/model/OpenCV belum siap
        print(f"!! {e}")
        return 1
    mode = "tanpa motor" if args.no_motor else ("dry-run" if args.dry_run else "Pi")
    jarak = robot.hw.jarak_cm()
    us = (f"{jarak:.0f} cm" if jarak is not None else
          "tidak ada pantulan (pakai lebar kotak)" if C.US_AKTIF and not dry
          else "tidak dipakai")
    print(f"mode={mode} visi={os.environ.get('VISION_BACKEND', C.VISION_BACKEND)} "
          f"berhenti_di={C.JARAK_BERHENTI_CM:.0f}cm/w={C.W_BERHENTI:.2f} ultrasonik={us}")
    print("siap — PB1 = teh, PB2 = fanta. Ctrl-C untuk keluar.")
    if C.PB_LATCHING:
        # Saklar yang sudah ON saat program mulai TIDAK menggerakkan robot:
        # setelah boot/crash robot tidak boleh langsung jalan sendiri.
        for nama in robot.hw.tombol_aktif():
            print(f"!! saklar {nama} sudah ON saat mulai — matikan lalu nyalakan lagi")

    t0 = time.monotonic()
    periode = 1.0 / max(1, C.LOOP_HZ)
    sudah_disuntik = False
    nomor = 0
    log = penulis = None
    if args.log:
        folder = os.path.dirname(os.path.abspath(args.log))
        os.makedirs(folder, exist_ok=True)
        log = open(args.log, "w", newline="", encoding="utf-8")
        penulis = csv.writer(log)
        penulis.writerow(["t_s", "state", "target", "label", "cx", "cy", "w", "conf",
                          "jarak_cm", "pwm_kiri", "pwm_kanan"])
    try:
        while True:
            frame = robot.det.read()
            if not sudah_disuntik and (args.dry_run or args.no_motor):
                # tanpa tombol fisik: tekan --tombol-uji otomatis setelah 1 s
                sudah_disuntik = _jadwal_dry_run(robot.hw, t0, 1.0, args.tombol_uji)
            robot.step(frame)

            if penulis is not None:
                d = robot.d_terakhir
                jarak = robot.hw.jarak_cm()
                penulis.writerow([
                    f"{time.monotonic() - t0:.3f}", robot.state, robot.target or "",
                    getattr(d, "label", ""), f"{d.cx:.4f}" if d else "",
                    f"{d.cy:.4f}" if d else "", f"{d.w:.4f}" if d else "",
                    f"{d.conf:.3f}" if d else "",
                    "" if jarak is None else f"{jarak:.1f}",
                    f"{robot.duty_terakhir[0]:.3f}", f"{robot.duty_terakhir[1]:.3f}"])

            if args.debug and hasattr(frame, "shape"):
                nomor += 1
                if nomor % max(1, args.debug_setiap) == 0:
                    daftar = robot.det.detect(frame)
                    berkas = os.path.join(args.debug, f"frame_{nomor:06d}.jpg")
                    vision.cv2.imwrite(berkas, vision.gambar_debug(frame, daftar))

            if args.seconds and time.monotonic() - t0 > args.seconds:
                print(f"--- uji {args.seconds:.0f} s selesai, state={robot.state}")
                break
            time.sleep(periode)
    except KeyboardInterrupt:
        print("\ninterupsi")
    finally:
        if log is not None:
            log.close()
        robot.hw.close()
        robot.det.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

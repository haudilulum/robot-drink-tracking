"""Visi: mengubah frame kamera menjadi daftar kandidat target.

Setiap deteksi: (label, cx, cy, w, h, conf) dengan semua nilai ternormalisasi 0..1
terhadap ukuran frame. ``w`` adalah cadangan ukuran jarak (makin lebar kotak,
makin dekat botolnya) saat ultrasonik tidak memberi pantulan.

Backend yang tersedia (pilih di config.VISION_BACKEND atau --vision):
  yolo    : model 2 kelas ONNX lewat cv2.dnn, dijalankan di thread terpisah
            (tanpa torch; async karena satu deteksi jauh lebih lama dari satu
            putaran loop 20 Hz)
  fake    : simulasi untuk menguji state machine tanpa kamera
"""

import os
import sys
import threading
import time

import config as C

try:
    import cv2
    import numpy as np
    ADA_CV = True
except Exception:                       # pragma: no cover - board tanpa opencv
    ADA_CV = False

# Jangan arahkan ke python3-opencv dari apt: versi 4.10 memuat model tanpa error
# tetapi deteksinya selalu kosong.
PESAN_TANPA_CV = ("opencv belum terpasang: Pi -> bash scripts/install_pi.sh, "
                  "laptop -> pip install -r requirements.txt")


# --------------------------------------------------------------------- kamera
class Kamera:
    """Webcam UVC dengan pengaturan yang benar untuk Pi 3B+ (MJPG + bufer kecil)."""

    def __init__(self, indeks=None, lebar=None, tinggi=None):
        if not ADA_CV:
            raise RuntimeError(PESAN_TANPA_CV)
        if indeks is None:
            # --kamera di CLI (laptop sering bukan indeks 0)
            indeks = int(os.environ.get("KAMERA_INDEKS", C.KAMERA_INDEKS))
        self.indeks = indeks
        self.lebar = C.FRAME_W if lebar is None else lebar
        self.tinggi = C.FRAME_H if tinggi is None else tinggi
        self.cap = cv2.VideoCapture(self.indeks)
        if not self.cap.isOpened():
            raise RuntimeError(f"kamera {self.indeks} tidak bisa dibuka (cek /dev/video*)")
        if C.KAMERA_MJPG:
            self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.lebar)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.tinggi)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, C.KAMERA_BUFFER)
        for _ in range(C.WARMUP_FRAME):
            self.cap.read()

    def baca(self):
        ok, frame = self.cap.read()
        return frame if ok else None

    def tutup(self):
        self.cap.release()


# ------------------------------------------------------------------- deteksi
class Deteksi:
    __slots__ = ("label", "cx", "cy", "w", "h", "conf")

    def __init__(self, label, cx, cy, w, h, conf):
        self.label = label
        self.cx = cx
        self.cy = cy
        self.w = w
        self.h = h
        self.conf = conf

    def __repr__(self):
        return (f"{self.label}(cx={self.cx:.2f}, cy={self.cy:.2f}, "
                f"w={self.w:.2f}, h={self.h:.2f}, c={self.conf:.2f})")


def pilih_target(daftar, target):
    """Kandidat paling dekat (kotak terlebar) untuk label yang diminta."""
    kandidat = [d for d in daftar
                if d.label == target and d.conf >= C.CONF_MIN]
    return max(kandidat, key=lambda d: d.w) if kandidat else None


class DetektorKamera:
    """Dasar untuk backend yang membaca dari kamera.

    ``kamera=None`` berarti detektor ini tidak memegang kamera sama sekali —
    dipakai tes yang menyuntikkan frame sendiri lewat ``detect(frame)``.
    """

    def __init__(self, kamera=None):
        self.kamera = kamera

    def read(self):
        if self.kamera is None:
            raise RuntimeError("detektor dibuat tanpa kamera; gunakan detect(frame)")
        return self.kamera.baca()

    def close(self):
        if self.kamera is not None:
            self.kamera.tutup()

    def detect(self, frame):                                # pragma: no cover
        raise NotImplementedError

# ------------------------------------------------------------------ backend yolo
class YoloDetector(DetektorKamera):
    """YOLO (v8/v11) ONNX lewat cv2.dnn. Butuh model hasil latih sendiri (2 kelas).

    Keluaran mentahnya tensor (1, 4+nc, N): 4 baris pertama cx,cy,w,h
    dalam piksel input, sisanya skor per kelas. Tidak perlu torch/ultralytics.
    """

    aspek_min = 0.0               # 0 = tanpa saringan; diisi C.YOLO_ASPEK_MIN

    def __init__(self, kamera=None, path=None, aspek_min=None):
        super().__init__(kamera)
        self.aspek_min = (C.YOLO_ASPEK_MIN if aspek_min is None
                          else float(aspek_min))
        if not ADA_CV:
            raise RuntimeError(PESAN_TANPA_CV)
        path = path or C.YOLO_MODEL_PATH
        if not os.path.exists(path):
            raise RuntimeError(f"model YOLO tidak ada: {path}")
        self.net = cv2.dnn.readNetFromONNX(path)
        self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)

    def detect(self, frame):
        if frame is None:
            return []
        h, w = frame.shape[:2]
        blob = cv2.dnn.blobFromImage(frame, 1 / 255.0, (C.YOLO_IMGSZ, C.YOLO_IMGSZ),
                                     swapRB=True, crop=False)
        self.net.setInput(blob)
        keluar = self.net.forward()[0]                # (4+nc, N)
        keluar = keluar.T                             # (N, 4+nc)

        kotak, skor, kelas = [], [], []
        for baris in keluar:
            nilai = baris[4:]
            idx = int(nilai.argmax())
            s = float(nilai[idx])
            if s < C.CONF_MIN or idx >= len(C.YOLO_KELAS):
                continue
            cx, cy, bw, bh = (float(v) for v in baris[:4])
            kotak.append([cx - bw / 2, cy - bh / 2, bw, bh])
            skor.append(s)
            kelas.append(idx)
        if not kotak:
            return []

        simpan = cv2.dnn.NMSBoxes(kotak, skor, C.CONF_MIN, C.YOLO_NMS)
        hasil = []
        for i in np.array(simpan).flatten():
            x, y, bw, bh = kotak[int(i)]           # NMSBoxes butuh pojok kiri-atas,
            if self.aspek_min and bw > 0 and bh / bw < self.aspek_min:
                continue                           # melebar-pendek: bayangan/pantulan
            hasil.append(Deteksi(C.YOLO_KELAS[kelas[int(i)]],   # Deteksi butuh titik tengah
                                 C.clamp((x + bw / 2) / C.YOLO_IMGSZ, 0, 1),
                                 C.clamp((y + bh / 2) / C.YOLO_IMGSZ, 0, 1),
                                 C.clamp(bw / C.YOLO_IMGSZ, 0, 1),
                                 C.clamp(bh / C.YOLO_IMGSZ, 0, 1),
                                 skor[int(i)]))
        return hasil


# ---------------------------------------------------------- backend warna (baseline)
class WarnaDetector(DetektorKamera):
    """Baseline HSV (`scripts/baseline_warna.py`) dengan antarmuka Deteksi.

    Dipakai untuk uji robot-level metode pembanding: `main.py --vision warna`.
    `conf` = kepenuhan kotak terhadap konturnya (0..1), sesuai skor baseline.
    """

    def __init__(self, kamera=None, warna_path=None):
        super().__init__(kamera)
        if not ADA_CV:
            raise RuntimeError(PESAN_TANPA_CV)
        scripts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import baseline_warna
        self._bw = baseline_warna
        self.warna_path = warna_path or os.environ.get("WARNA_JSON", C.WARNA_PATH)
        if not os.path.exists(self.warna_path):
            raise RuntimeError(
                f"ambang warna baseline belum ada: {self.warna_path}\n"
                "jalankan baseline_warna.py kalibrasi (dari sesi latih) dulu")
        self.warna = baseline_warna.muat_warna(self.warna_path)

    def detect(self, frame):
        if frame is None:
            return []
        tinggi, lebar = frame.shape[:2]
        hasil = []
        for k in self._bw.deteksi(frame, self.warna):
            x1, y1, x2, y2 = k["x1"], k["y1"], k["x2"], k["y2"]
            hasil.append(Deteksi(k["label"], (x1 + x2) / 2 / lebar,
                                 (y1 + y2) / 2 / tinggi,
                                 (x2 - x1) / lebar, (y2 - y1) / tinggi,
                                 float(k["skor"])))
        return hasil


# ------------------------------------------------------------------ backend fake
class FakeDetector:
    """Botol target muncul setelah jeda, lalu membesar seolah didekati."""

    def __init__(self, jeda_s=0.5, langkah=0.035):
        self.target = None
        self.jeda_s = jeda_s
        self.langkah = langkah
        self.t0 = None
        self.w = 0.10
        self.cx = 0.30
        self.cy = 0.5

    def set_target(self, label):
        if label != self.target:
            self.target = label
            self.t0 = None
            self.w = 0.10
            self.cx = 0.30

    def read(self):
        return object()                     # frame dummy, isinya tidak dipakai

    def detect(self, _frame):
        if self.target is None:
            return []
        if self.t0 is None:
            self.t0 = time.monotonic()
        if time.monotonic() - self.t0 < self.jeda_s:
            return []
        self.w = min(0.95, self.w + self.langkah)
        self.cx += (0.5 - self.cx) * 0.5    # makin ke tengah saat robot membelok
        return [Deteksi(self.target, self.cx, self.cy, self.w, self.w * 0.8, 0.90)]

    def close(self):
        pass


class AsyncDetector:
    """Jalankan deteksi mahal (YOLO) di thread terpisah.

    Loop kendali tetap berjalan 20 Hz: ``detect(frame)`` hanya menyerahkan frame
    terbaru ke thread pekerja, lalu langsung mengembalikan hasil terakhir — tidak
    pernah menunggu. Tanpa ini, robot berhenti selama satu deteksi YOLO
    (ratusan ms di Pi 3B+) setiap kali memeriksa gambar, dan gerak tersendat.

    Hasil yang lebih tua dari ``batas_usang_s`` sengaja dibuang (dianggap target
    hilang) supaya robot tidak mengejar posisi botol yang sudah tidak berlaku.
    """

    def __init__(self, dalam, jeda_s=None, batas_usang_s=None):
        self.dalam = dalam
        self.jeda_s = C.YOLO_ASYNC_JEDA_S if jeda_s is None else jeda_s
        self.batas_usang_s = C.ASYNC_BASI_S if batas_usang_s is None else batas_usang_s
        self._frame = None
        self._nomor = 0
        self._diproses = 0
        self._hasil = []
        self._waktu = 0.0
        self.generasi = 0
        self._kunci = threading.Lock()
        self._bangun = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._kerja, name="deteksi-async", daemon=True)
        self._thread.start()

    def read(self):
        return self.dalam.read()

    def detect(self, frame):
        if frame is not None:
            with self._kunci:
                self._frame = frame
                self._nomor += 1
            self._bangun.set()
        with self._kunci:
            if self._hasil and time.monotonic() - self._waktu > self.batas_usang_s:
                return []
            return list(self._hasil)

    def close(self):
        self._stop.set()
        self._bangun.set()
        self._thread.join(timeout=2.0)
        self.dalam.close()

    def _kerja(self):
        while not self._stop.is_set():
            if not self._bangun.wait(timeout=0.2):
                continue
            self._bangun.clear()
            with self._kunci:
                if self._frame is None or self._nomor == self._diproses:
                    continue
                frame, nomor = self._frame, self._nomor
            mulai = time.monotonic()
            try:
                hasil = self.dalam.detect(frame)
            except Exception:                    # jangan biarkan thread mati diam-diam
                hasil = []
            with self._kunci:
                self._diproses = nomor
                self._hasil = hasil
                self._waktu = time.monotonic()
                self.generasi += 1          # tanda: ada hasil deteksi baru
            sisa = self.jeda_s - (time.monotonic() - mulai)
            if sisa > 0:
                self._stop.wait(sisa)


class AlurDetector:
    """Geser SEMUA kotak deteksi antar-inferensi dengan optical flow (Lucas-Kanade).

    Satu deteksi YOLO di Pi 3B+ butuh ratusan ms, jadi kotak yang dibiarkan diam
    akan tertinggal dari botol begitu robot berbelok. Optical flow hanya ~5 ms/frame,
    sehingga kotak tetap menempel pada setiap frame kamera; YOLO dipakai untuk
    mengunci ulang posisi + label, bukan untuk setiap frame.

    Semua kotak dilacak, bukan hanya yang pertama: pada frame dengan dua botol
    (teh dan fanta) kotak kelas lain tidak boleh hilang sampai inferensi
    berikutnya.

    Bila titik fitur sebuah kotak habis (botol tertutup, frame buram), kotak itu
    dilepas; bila semua habis, detektor mengembalikan daftar kosong — state
    machine akan menanganinya sebagai target hilang, bukan mengejar posisi palsu.
    """

    def __init__(self, dalam, aktif=True, titik_maks=40):
        self.dalam = dalam
        self.aktif = bool(aktif) and ADA_CV
        self.titik_maks = titik_maks
        self._abu = None
        self._kotak = []          # [[Deteksi, titik], ...]
        self._masuk = None

    @property
    def generasi(self):
        return getattr(self.dalam, "generasi", None)

    def read(self):
        return self.dalam.read()

    def close(self):
        self.dalam.close()

    def detect(self, frame):
        masuk = self.dalam.detect(frame)
        if not self.aktif or frame is None:
            return masuk
        abu = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if masuk and masuk != self._masuk:                 # deteksi baru: kunci ulang
            self._masuk = masuk
            self._kotak = []
            for d in masuk:
                titik = self._benih(abu, d)
                if titik is not None:
                    self._kotak.append([d, titik])
            self._abu = abu
            return masuk
        self._masuk = masuk
        if not self._kotak or self._abu is None:
            self._abu = abu
            return masuk

        tinggi, lebar = abu.shape[:2]
        dilacak = []
        for d, titik in self._kotak:
            baru, status, _ = cv2.calcOpticalFlowPyrLK(
                self._abu, abu, titik, None, winSize=(15, 15), maxLevel=2)
            if baru is None or status is None:
                continue
            baik = status.reshape(-1) == 1
            if int(baik.sum()) < 4:
                continue
            geser = (baru[baik] - titik[baik]).reshape(-1, 2)
            dx, dy = float(np.median(geser[:, 0])), float(np.median(geser[:, 1]))
            kotak = Deteksi(d.label,
                            C.clamp(d.cx + dx / lebar, 0, 1),
                            C.clamp(d.cy + dy / tinggi, 0, 1),
                            d.w, d.h, d.conf)
            sisa = baru[baik].reshape(-1, 1, 2).astype("float32")
            if len(sisa) < 8:                              # fitur menipis: isi ulang
                tambahan = self._benih(abu, kotak)
                if tambahan is not None:
                    sisa = tambahan
            dilacak.append([kotak, sisa])

        self._abu = abu
        self._kotak = dilacak
        return [d for d, _ in dilacak]

    def _lepas(self):
        self._kotak = []

    def _benih(self, abu, d):
        tinggi, lebar = abu.shape[:2]
        x0 = int(max(0, (d.cx - d.w / 2) * lebar))
        x1 = int(min(lebar - 1, (d.cx + d.w / 2) * lebar))
        y0 = int(max(0, (d.cy - d.h / 2) * tinggi))
        y1 = int(min(tinggi - 1, (d.cy + d.h / 2) * tinggi))
        if x1 - x0 < 10 or y1 - y0 < 10:
            return None
        roi = abu[y0:y1, x0:x1]
        titik = cv2.goodFeaturesToTrack(roi, maxCorners=self.titik_maks,
                                        qualityLevel=0.01, minDistance=4)
        if titik is None:
            return None
        titik = titik.reshape(-1, 2) + np.array([x0, y0], dtype="float32")
        return titik.reshape(-1, 1, 2).astype("float32")


# -------------------------------------------------------------------- pabrik
def make(backend=None, kamera=None):
    backend = backend or os.environ.get("VISION_BACKEND", C.VISION_BACKEND)
    if backend == "fake":
        return FakeDetector()
    if backend == "warna":
        return WarnaDetector(kamera if kamera is not None else Kamera())
    if backend != "yolo":
        raise ValueError(f"backend visi tidak dikenal: {backend}")
    if not ADA_CV:
        raise RuntimeError(PESAN_TANPA_CV)
    # Periksa model DULU: di instalasi baru yang paling sering kurang adalah model,
    # bukan kamera. Pesan "kamera tidak bisa dibuka" hanya menyesatkan.
    if not os.path.exists(C.YOLO_MODEL_PATH):
        raise RuntimeError(
            f"model YOLO belum ada: {C.YOLO_MODEL_PATH}\n"
            "latih dulu di Roboflow/Colab lalu taruh berkas ONNX di models/")
    kamera = kamera if kamera is not None else Kamera()
    # YOLO selalu async: loop kendali tidak boleh menunggu deteksi.
    return AlurDetector(AsyncDetector(YoloDetector(kamera)), aktif=C.YOLO_ALUR)


# --------------------------------------------------------------------- debug
def gambar_debug(frame, daftar):
    """Kotak + label untuk disimpan/dilihat saat menyetel."""
    if frame is None or not ADA_CV:
        return frame
    tinggi, lebar = frame.shape[:2]
    for d in daftar:
        x0 = int((d.cx - d.w / 2) * lebar)
        y0 = int((d.cy - d.h / 2) * tinggi)
        x1 = int((d.cx + d.w / 2) * lebar)
        y1 = int((d.cy + d.h / 2) * tinggi)
        warna = (0, 140, 255) if d.label == "fanta" else (0, 200, 0)   # fanta oranye, teh hijau
        cv2.rectangle(frame, (x0, y0), (x1, y1), warna, 2)
        cv2.putText(frame, f"{d.label} {d.conf:.2f}", (x0, max(12, y0 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, warna, 1, cv2.LINE_AA)
    cv2.line(frame, (lebar // 2, 0), (lebar // 2, tinggi), (255, 255, 0), 1)
    return frame

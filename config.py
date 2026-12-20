"""Konfigurasi robot teh-fanta: PB1 -> cari & dekati teh, PB2 -> cari & dekati fanta.

Semua angka yang biasanya perlu disetel ada di file ini, jangan disebar ke file lain.
Pin memakai penomoran BCM (bukan nomor fisik header).

Target: botol teh dan botol fanta, kondisi penuh. Keduanya beda bentuk, label, dan
warna isi; dibedakan oleh model, bukan ambang warna.
Jalur yang dipakai: model YOLO hasil training (Roboflow/Colab) diekspor ke ONNX.
Tidak ada ambang warna di proyek ini; tidak ada yang perlu dikalibrasi HSV.
"""

# ---------------------------------------------------------------- Pin (BCM)
# 4WD skid-steer: 4 motor, 4 kanal, tiap motor punya kanal sendiri (tidak ada yang
# diparalel). Dua modul MX1508 x 2 kanal, delapan pin total.
#
#   driver 1 kanal A -> roda kiri depan    : IN1=5  (PWM), IN2=6
#   driver 1 kanal B -> roda kiri belakang : IN3=13 (PWM), IN4=19
#   driver 2 kanal A -> roda kanan depan   : IN1=20 (PWM), IN2=21
#   driver 2 kanal B -> roda kanan belakang: IN3=16 (PWM), IN4=26
#
# 2 pin per motor sudah cukup karena MX1508 tidak punya ENA/ENB: PWM masuk ke pin
# IN, arah ditentukan pin pasangannya (IN1 PWM + IN2 rendah = maju, dibalik =
# mundur). Pasangan kiri/kanan selalu diberi duty yang sama oleh lapisan hardware.
PIN_MOTOR_KIRI_DEPAN_MAJU = 5
PIN_MOTOR_KIRI_DEPAN_MUNDUR = 6
PIN_MOTOR_KIRI_BELAKANG_MAJU = 13
PIN_MOTOR_KIRI_BELAKANG_MUNDUR = 19
PIN_MOTOR_KANAN_DEPAN_MAJU = 20
PIN_MOTOR_KANAN_DEPAN_MUNDUR = 21
PIN_MOTOR_KANAN_BELAKANG_MAJU = 16
PIN_MOTOR_KANAN_BELAKANG_MUNDUR = 26

PIN_PB_TEH = 27              # PB1, tombol ke GND, pull-up internal, tanpa resistor
PIN_PB_FANTA = 17            # PB2

PIN_US_TRIG = 23             # ultrasonik HC-SR04: TRIG langsung ke GPIO
PIN_US_ECHO = 24             # ECHO 5 V -> pembagi 1k/2k -> 3,3 V ke GPIO (WAJIB)

# ---------------------------------------------------------------- Tombol
BOUNCE_S = 0.06             # debounce gpiozero; event-driven, tidak ada press yang hilang
# Jenis tombol PB1/PB2:
#   False = momentary (tekan-lepas): tekan = mulai, tekan tombol sama lagi = berhenti
#   True  = latching (tekan-kunci): ON = cari botol itu, OFF = berhenti
PB_LATCHING = False         # tombol yang terpasang: push button biasa (momentary)

# ---------------------------------------------------------------- Motor (duty 0..1)
SPEED_MAJU = 0.55           # kecepatan dasar saat mendekat
SPEED_MIN = 0.35            # batas bawah yang masih menggerakkan roda (kalibrasi!)
KOREKSI_MAKS = 0.45         # batas koreksi belok (dipakai hanya bila PULSA_BELOK=False)
KP_BELOK = 0.55             # P-gain; dipakai sebagai duty pulsa dan kendali lama

# --- Koreksi arah model pulsa (default) --------------------------------
# Satu deteksi = satu pulsa belok. Deteksi di Pi butuh 0,5-1,2 s; kendali P
# kontinu 20 Hz mengulang perintah yang sama ~20x per deteksi sehingga robot
# menyeberang melewati botol lalu berbalik (osilasi). Dengan pulsa, sudut yang
# ditempuh dibatasi galat arah saat deteksi itu datang.
PULSA_BELOK = True
FOV_DEG = 60.0              # sudut pandang horizontal kamera (derajat)
CX_TOLERANSI = 0.10         # |cx-0.5| di bawah ini = sudah cukup tengah
BELOK_MAKS_DERAJAT = 10.0   # sudut maksimum satu koreksi (uji sim: 20 too much)
BELOK_MIN_S = 0.15          # pulsa terpendek agar motor mengalahkan gesekan
BELOK_MAKS_S = 0.60         # pulsa terpanjang
SPEED_BELOK = 0.35          # duty saat memutar badan (poros) untuk koreksi
PUSATKAN_DEKAT = True       # <= JARAK_MULAI_PELAN_CM / dekat: putar di tempat dulu
                            # sampai |cx-0,5| <= CX_TOLERANSI, baru maju lagi.
                            # Tanpa ini robot maju miring: botol di samping ->
                            # berkas ultrasonik tidak mengenainya -> menabrak.
SPEED_PUTAR = 0.42          # duty saat memutar badan untuk mencari (pelan = tidak blur)
W_MULAI_PELAN = 0.11        # lebar bbox / lebar frame saat mulai mengurangi gas
W_BERHENTI = 0.18           # lebar bbox / lebar frame -> anggap sudah sampai
                            # Dari dataset v3: botol berdiri setinggi ~4,8x lebarnya;
                            # di w=0.18 tinggi kotak sudah ~0.9 frame. Di atas itu
                            # botol keluar frame atas-bawah dan kamera hampir menabrak.
                            # lebar kotak = f * LEBAR_BOTOL / Z (Z = jarak), jadi
                            # ambang ini setara jarak berhenti tertentu: ukur
                            # sekali di lantai, catat w dari log --debug.
W_FILTER_N = 3              # median lebar N deteksi terakhir (tekan jitter)
TEPI_FRAME = 0.02           # kotak lebih dekat dari ini ke tepi = terpotong

# ---------------------------------------------------------------- Ultrasonik
# Kalau sensor memberi pantulan, jarak berhenti & gas diambil dari sensor.
# Lebar kotak (W_*) hanya dipakai saat sensor tidak memberi pantulan.
US_AKTIF = True
JARAK_BERHENTI_CM = 20.0    # berhenti saat jarak ke depan <= ini. Webcam ~60 derajat:
                            # botol 6,5 cm di 20 cm -> w ~0,28, di 31 cm -> w ~0,18
JARAK_MULAI_PELAN_CM = 40.0 # mulai mengurangi gas di bawah jarak ini
US_JARAK_MAKS_CM = 200.0    # >= ini = tidak ada pantulan -> pakai lebar kotak
US_BASI_S = 0.4             # pantulan valid terakhir lebih tua dari ini = tidak ada
US_TENGAH = 0.20            # |cx-0.5| <= ini: botol dianggap tepat di depan sensor

# ---------------------------------------------------------------- Pencarian (putar-periksa)
SUDUT_LANGKAH = 30          # derajat per langkah putar
DERAJAT_PER_DETIK = 72      # laju putar pada SPEED_PUTAR 0,42: 60 x 0,42/0,35.
                            # Naik linier terhadap duty (asumsi); ukur ulang di lantai:
                            # 360 derajat / detik yang dibutuhkan untuk satu putaran.
MIN_PUTAR_S = 0.18          # kompensasi deadband motor saat mulai berputar
JEDA_AWAL_S = 2.0           # setelah tombol ditekan: diam dulu, kamera melihat ke depan
JEDA_PERIKSA_S = 3.0        # diam di tiap posisi: frame sesudah gerak masih blur,
                            # jadi butuh > 1 siklus deteksi (Pi 0,5-1,2 s). Repo sebelah
                            # terukur: 3,5 s belum cukup, 5,0 s baru cukup; 3,0 = minimum aman.
LANGKAH_PER_ARAH = 12       # setelah 12 langkah (360 derajat) balik arah putar
FRAME_STABIL = 3            # butuh N frame berturut-turut sebelum target dipercaya

# ---------------------------------------------------------------- Waktu
TIMEOUT_CARI_S = 60.0       # menyerah kalau target tak ketemu (satu putaran 12x3,5 = 42 s)
TIMEOUT_DEKATI_S = 30.0     # menyerah kalau sudah dekat tapi tak pernah sampai
GRACE_HILANG_S = 1.0        # toleransi target hilang sesaat saat mendekat
LOOP_HZ = 20
PAUSE_SAMPAI_S = 0.25       # jeda sebelum kembali IDLE setelah sampai

# ---------------------------------------------------------------- Kamera
KAMERA_INDEKS = 0
FRAME_W, FRAME_H = 640, 480
KAMERA_MJPG = True          # wajib di Pi 3B+: tanpa MJPG frame drop jadi ~5 FPS
KAMERA_BUFFER = 1           # selalu ambil frame terbaru, jangan antre frame lama
WARMUP_FRAME = 10           # buang frame awal (kamera masih gelap/AE belum stabil)

# ---------------------------------------------------------------- Visi
# Satu jalur identifikasi: model YOLO 2 kelas (teh, fanta) hasil training sendiri,
# diekspor ke ONNX. Tidak ada ambang warna di proyek ini.
#   "yolo" : model di thread terpisah + kotak dirapatkan optical flow
#   "fake" : pengganti saat --dry-run (tanpa kamera, tanpa model)
VISION_BACKEND = "yolo"

# Nama berkas bebas selama sama dengan isi models/. Yang wajib cocok adalah
# YOLO_IMGSZ dengan ukuran input saat ekspor dan YOLO_KELAS dengan urutan kelas.
# Arsitektur yang aman: YOLO11 nano/small (keluaran sama seperti YOLOv8).
YOLO_MODEL_PATH = "models/teh_fanta.onnx"
# Ambang HSV baseline (steps/scripts/baseline_warna.py kalibrasi) untuk
# uji robot-level metode pembanding lewat `main.py --vision warna`.
WARNA_PATH = "data/uji/baseline/warna.json"
YOLO_KELAS = ["fanta", "teh"]     # = names di data.yaml Roboflow (indeks 0 = fanta)
YOLO_IMGSZ = 320                 # 320 cukup; 640 terlalu berat untuk Pi 3B+
YOLO_NMS = 0.45
# Tolak kotak yang jelas bukan botol: botol berdiri berarti kotak lebih tinggi
# dari lebar. Bayangan/pantulan di lantai muncul sebagai kotak melebar-pendek
# (h/w ~0,4) dan dulu dihitung false positive (~1 per frame di sesi terang).
# 0 = tanpa saringan. Dipakai juga oleh baseline_warna (ASPEK_MIN).
YOLO_ASPEK_MIN = 1.15
CONF_MIN = 0.35                  # ambang keyakinan deteksi
YOLO_ALUR = True                # geser kotak dengan optical flow di antara deteksi
YOLO_ASYNC_JEDA_S = 0.35        # jarak antar pemeriksaan; 0 = secepat thread mampu
ASYNC_BASI_S = 1.5              # hasil deteksi lebih tua dari ini dianggap hilang

def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v

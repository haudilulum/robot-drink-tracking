# Hasil dan Pembahasan (draf)

Angka dari pengujian akhir: Fase A (deteksi, 451 frame), Fase B (50 trial
kendali AI), Fase C (komputasi di Raspberry Pi 3B+). Tabel lengkap:
`ringkasan_statistik.md`, `tabel_deteksi.csv`, `tabel_kendali.csv`.

## Hasil

### Deteksi (Fase A)

Model YOLO dua kelas (teh, fanta) diuji pada 451 frame / 630 kotak GT dari
lima sesi. Ambang HSV baseline dikalibrasi hanya dari sesi latih S1+S2
(120 frame).

| Sesi | AI P / R / F1 | Baseline P / R / F1 |
|---|---|---|
| S1 terang (1 botol) | 1,000 / 0,989 / 0,995 | 0,000 / 0,000 / 0,000 |
| S2 redup (1 botol) | 1,000 / 1,000 / 1,000 | 0,000 / 0,000 / 0,000 |
| S3 jarak 1–3 m | 0,989 / 0,978 / 0,983 | 0,385 / 0,689 / 0,494 |
| S4 dua botol | 1,000 / 0,989 / 0,994 | 0,000 / 0,000 / 0,000 |
| S5 gangguan orang | 1,000 / 0,978 / 0,989 | 0,425 / 0,739 / 0,540 |
| **Total** | **0,998 / 0,986 / 0,992** (621 TP, 1 FP, 9 FN) | **0,262 / 0,310 / 0,284** (195 TP, 548 FP, 435 FN) |

Sembilan FN AI tersisa sebagian besar di `frame_0001` tiap sesi (botol belum
masuk pandangan) ditambah satu kotak bergeser di S3 `frame_0023` (IoU < 0,5).

### Kendali robot (Fase B)

50 trial, 10 per skenario, batas waktu 60 s per trial.

| Sesi | n | Sukses | Rate (CI 95%) | RMSE cx | SD | dekati (s) | total (s) |
|---|---|---|---|---|---|---|---|
| S1 | 10 | 5 | 50% (24–76%) | 0,1470 | 0,0738 | 13,3 | 60,0 |
| S2 | 10 | 3 | 30% (11–60%) | 0,2223 | 0,1407 | 17,0 | 60,0 |
| S3 | 10 | 4 | 40% (17–69%) | 0,1752 | 0,0603 | 8,1 | 60,0 |
| S4 | 10 | 2 | 20% (6–51%) | 0,0773 | 0,0378 | 4,0 | 60,0 |
| S5 | 10 | 8 | 80% (49–94%) | 0,1261 | 0,0675 | 4,9 | 60,0 |
| **Semua** | 50 | **22** | **44% (31–58%)** | **0,1526** | **0,0943** | 9,4 | 60,0 |

Rincian 28 kegagalan (dari kolom `catatan`):

| Penyebab | Jumlah |
|---|---|
| Berhenti palsu (robot berhenti saat botol 26–103 cm) | 18 |
| Diputus tombol oleh operator saat `DEKATI` | 4 |
| Waktu habis 60 s (berakhir di `DEKATI` 2, `CARI` 1) | 3 |
| Tidak pernah `DEKATI` | 2 |
| Timeout 30 s di `DEKATI` | 1 |

### Komputasi (Fase C)

| Besaran | Nilai |
|---|---|
| Latensi inferensi (30 frame, input 320, cv2.dnn) | 3,70 s median (rentang 3,39–4,12 s) |
| Throughput | 0,27 fps |
| Model | `teh_fanta.onnx` 11 MB, keluaran (1, 6, 2100) |
| CPU saat robot berjalan | 318–400% (4 core penuh) |
| RSS | 80 MB (8,5% dari 920 MB) |
| Memori terpakai / swap | 286 MB terpakai, swap 0 |
| Suhu | 43,5 °C |
| `vcgencmd get_throttled` | 0x50000 (pernah undervoltage dan soft temp limit, bukan throttle aktif) |

### Perbandingan deteksi kedua metode (frame-level, 451 frame)

| Metrik | Baseline (HSV) | AI usulan (YOLO) |
|---|---|---|
| Precision | 0,262 | 0,998 |
| Recall | 0,310 | 0,986 |
| F1 | 0,284 | 0,992 |
| Latency deteksi (ms) | 258 | 3703 |
| FPS | 3,9 | 0,27 |
| CPU (%) | 123 | 400 |
| RAM (MB) | 48 | 80 |

Latency/FPS keduanya diukur di Raspberry Pi 3B+ dengan cv2 5.1.0: baseline
91 frame S1 (`baseline_warna.deteksi`, median per frame), AI median 5
inferensi ONNX input 320. CPU baseline dari `getrusage` (≈1 core), AI dari dua
cuplikan `top` (318–400%, 4 core penuh).

### Ringkasan evaluasi kendali (metode usulan, 50 trial)

| Metrik | Nilai | Sumber |
|---|---|---|
| RMSE | 0,1526 ± 0,0943 | 50 trial, `tabel_kendali.csv` |
| Success rate (%) | 44 (22/50; CI 95% 31–58) | 50 trial |
| Latency (ms) | 3703 | pengukuran terisolasi Fase C |
| FPS | 0,27 | Fase C |
| CPU (%) | 400 | Fase C |
| RAM (MB) | 80 | Fase C |

Baseline tidak dijalankan sebagai pengendali robot, sehingga RMSE kendali dan
success rate-nya tidak didefinisikan; perbandingan kedua metode disajikan pada
metrik deteksi di atas. Struktur ini sama dengan laporan robot human-tracking
(baseline HOG+SVM hanya di tabel deteksi, tidak di tabel trial robot).

## Pembahasan

**Visi bukan penyebab kegagalan kendali.** Presisi 0,998, recall 0,986, F1
0,992 pada 630 kotak GT — termasuk sesi redup (S2) dan dua botol (S4) yang
masing-masing F1 ≥ 0,994. Baseline HSV gagal secara struktural: kedua botol
berlabel merah, sehingga kelas fanta dan teh berebut rentang hue yang sama
(konfusi fanta→teh: S3 52, S4 87, S5 78); pada S1/S2 kontur label merah
terlalu kecil dan ditolak filter luas/aspek, sehingga TP 0. Karena itu
perbandingan metode di laporan ini bukan soal akurasi model, melainkan bukti
bahwa HSV tidak layak untuk kedua botol tersebut.

**Latensi inferensi membatasi loop kendali.** Satu inferensi memerlukan 3,70 s
pada Pi 3B+ (0,27 fps), dengan CPU 4 core penuh. Selama itu robot tetap
bergerak memakai `cx` terakhir; pada duty 0,55 besaran gerak antar-frame jauh
melebihi lebar toleransi kendali (`CX_TOLERANSI` 0,10 = ±10% lebar frame).
Akibatnya RMSE `cx` saat `DEKATI` 0,1526 dan robot sering melewati titik
belok/berhenti sebelum deteksi baru datang. Angka 44% success rate harus
dibaca sebagai batas sistem pada 0,27 fps, bukan batas akurasi YOLO. Dua
perbaikan yang layak diuji berikutnya: model lebih kecil dengan input
160/192, atau skema berhenti–lihat–maju (deteksi hanya saat robot diam).

**Kegagalan dominan adalah berhenti palsu.** 18 dari 28 kegagalan terjadi
karena robot memanggil `sampai()` saat botol masih 26–103 cm (contoh S4-05
85,6 cm, S4-06 103,3 cm, S3-03 64,0 cm). Jalurnya: kamera kehilangan botol
sesaat (`d is None`) lalu satu bacaan ultrasonik ≤ 20 cm langsung memicu
`sampai()` tanpa konfirmasi. HC-SR04 dengan `partial=True` sesekali memberi
pantulan salah; satu bacaan saja sudah cukup untuk menghentikan robot.
Perbaikannya: median tiga bacaan berturut-turut, syarat bacaan bertahan
beberapa frame, dan kewajiban botol terlihat di tengah frame. Karena
mekanisme ini, 18 kegagalan tersebut adalah kegagalan logika berhenti, bukan
kegagalan pencarian atau deteksi.

**Empat trial diputus operator.** Pada S4-09, S3-02, S3-08, dan S5-04 robot
dihentikan dengan menekan tombol yang sama saat `DEKATI` (jeda `DEKATI`→`IDLE`
< 0,15 s, berbeda dengan `sampai()` yang diselingi `PAUSE_SAMPAI_S` 0,25 s).
Trial ini dihitung gagal, tetapi penyebabnya campur tangan operator, bukan
sistem; di laporan sebaiknya dilaporkan terpisah (22/50 sukses, 4/50 dihentikan
operator, 24/50 gagal sistem).

**Perbedaan antar skenario.** Rentang 20–80% (S4 terendah, S5 tertinggi),
tetapi dengan n = 10 per sel dan CI Wilson yang tumpang tindih lebar
(mis. S4 6–51% vs S1 24–76%) urutan antar sesi belum dapat diklaim signifikan
tanpa uji tambahan atau ulangan lebih banyak. Yang tampak konsisten: RMSE `cx`
terbaik di S4 (0,0773) dan terburuk di S2 (0,2223) — deteksi S2 tetap benar
(F1 1,000) tetapi posisi kotak lebih berisik pada pencahayaan redup. Untuk S4
success rate rendah padahal RMSE terbaik, log menunjukkan mayoritas
kegagalannya juga berhenti palsu (5 dari 8), sehingga tidak bisa dikaitkan
dengan akurasi posisi.

**Keterbatasan.** (1) n = 10 per sesi, sehingga interval kepercayaan lebar;
(2) tidak ada verifikasi video untuk tabrakan fisik — kriteria sukses
berbasis log (jarak henti ≤ 25 cm dengan botol di tengah); (3) kecepatan
lantai dan `DERAJAT_PER_DETIK` belum dikalibrasi; (4) `throttled=0x50000`
menunjukkan pernah terjadi undervoltage, yang dapat menurunkan frekuensi CPU
dan memperlambat inferensi saat motor aktif; (5) seluruh pengujian kendali
memakai satu model dan satu setelan PID (Kp 35, Ki 20, Kd 1,2).

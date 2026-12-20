# Prosedur pengujian data (UAS Sistem Kendali Robotik)

Dokumen ini adalah langkah operasional pengambilan data untuk robot
`robot-drink-tracking`, disusun mengikuti ketentuan tugas: minimal lima
skenario, 10 ulangan independen per skenario per metode, data mentah tiap
trial disimpan (termasuk kegagalan), lalu dianalisis dengan statistik.

## 1. Matriks trial (100 baris)

| Metode | Bentuk uji | Jumlah | Metrik utama |
|---|---|---|---|
| AI: YOLO11n ONNX + kendali proporsional | trial robot bergerak (robot-level) | 5 skenario × 10 = **50** | RMSE `cx`, success rate, waktu selesai, deteksi per frame |
| Baseline: deteksi konvensional (warna + rasio aspek) | evaluasi frame-level pada rekaman yang sama | 5 skenario × 10 blok frame = **50** | precision, recall, F1, latency offline |

Total **100 trial**. Baseline tidak mengendalikan robot karena laju deteksinya
jauh di bawah kebutuhan kendali; ini dilaporkan sebagai temuan (sama seperti
justifikasi pada laporan), bukan disembunyikan. Baris trial memakai skema
kolom Tabel 2 ketentuan; kolom RMSE baseline diisi `n/a`. Bila tabel memang
harus berisi nilai robot-level untuk kedua metode, baseline bisa dijalankan
dengan loop kendali yang sama lewat `--vision warna` — lihat §11.

## 2. Skenario

| Kode | Skenario | Variabel yang diubah | Kriteria sukses |
|---|---|---|---|
| S1 | Pencahayaan terang | lux ruang ≥ 300 | berhenti ≤ 25 cm dari botol tanpa menyentuh |
| S2 | Pencahayaan redup | lux 30–80 | idem |
| S3 | Variasi jarak awal | 1 m / 2 m / 3 m (diacak) | idem, waktu selesai dicatat |
| S4 | Dua botol bersamaan | teh + fanta dalam satu pandangan | robot memilih botol sesuai tombol |
| S5 | Gangguan | orang melintas / botol digeser 30 cm | target tidak tertukar, tidak menabrak |

Aturan umum: lantai datar, lintasan bebas, jarak awal ditandai lakban, botol
kondisi penuh (sesuai dataset), satu operator memegang sakelar daya.

## 3. Persiapan (sekali di awal, wajib dibekukan)

```bash
cd ~/robot-drink-tracking
sha256sum models/teh_fanta.onnx config.py | tee data/uji/manifest.txt
python3 -c "import cv2, numpy; print('opencv', cv2.__version__, 'numpy', numpy.__version__)"
```

Catat: tanggal, versi Raspberry Pi OS, model kamera, tegangan baterai awal,
dan nama operator. Jika satu parameter `config.py` diubah, **seluruh data
diulang** — jangan mencampur data dari dua konfigurasi.

## 4. Fase A — dataset dan evaluasi deteksi (frame-level)

1. Rekam 5 sesi video kamera diam, satu per skenario, 60–180 detik
   (simpan sebagai `data/uji/video/S1.mp4` … `S5.mp4`).
2. Ekstrak frame dengan interval tetap (mis. 2 detik):
   ```bash
   .venv/bin/python scripts/potong_frame.py --video data/uji/video/S1.mp4 \
       --out data/uji/frame/S1 --interval 2
   ```
   Jangan mengubah `--interval` setelah anotasi dimulai.
3. Anotasi kotak botol (format YOLO, kelas `fanta`=0, `teh`=1) untuk
   **semua** botol dalam frame, simpan ke `data/uji/label/<sesi>/`. Draf boleh
   dibuat `scripts/label_otomatis.py` (satu perintah untuk S1..S5:
   `.venv/bin/python scripts/label_otomatis.py --pratinjau`), tetapi
   **setiap frame wajib diperiksa dan dikoreksi manual** di labelImg; label mentah model tidak boleh dipakai
   sebagai ground truth (bias: model dinilai dengan jawabannya sendiri).
   Catat di laporan bahwa anotasi = pre-label model + koreksi manual.
4. Kalibrasi ambang warna baseline **hanya dari sesi latih** (S1–S2), lalu
   jalankan baseline pada semua sesi:
   ```bash
   .venv/bin/python scripts/baseline_warna.py kalibrasi \
       --frames data/uji/frame/S1 --label data/uji/label/S1
   .venv/bin/python scripts/baseline_warna.py deteksi \
       --frames data/uji/frame/S3 --out data/uji/baseline/pred_S3.csv
   ```
5. Prediksi AI pada frame yang sama:
   ```bash
   .venv/bin/python scripts/deteksi_yolo.py --frames data/uji/frame/S3 \
       --out data/uji/ai/pred_S3.csv
   ```
6. Hitung TP/FP/FN (IoU ≥ 0,5), precision/recall/F1 per sesi per metode;
   `--blok 10` menghasilkan 10 baris trial per sesi (total 50 baris baseline):
   ```bash
   .venv/bin/python scripts/hitung_deteksi.py --frames data/uji/frame/S3 \
       --label data/uji/label/S3 \
       --pred baseline=data/uji/baseline/pred_S3.csv \
       --pred ai=data/uji/ai/pred_S3.csv \
       --blok 10 --out data/uji/tabel_deteksi.csv \
       --out-trial data/uji/trial_deteksi.csv
   ```
   Ulangi untuk S1–S5 (data S1–S2 hanya untuk kalibrasi, tetap dievaluasi
   agar laporan punya angka pembanding).

## 5. Fase B — trial kendali robot (AI)

Siapkan kerangka 50 trial lebih dulu (urutan blok sesi diacak, jarak awal S3
dibagi 1/2/3 m secara acak, perintah tiap kode tercetak):

```bash
cd ~/robot-drink-tracking
.venv/bin/python scripts/siapkan_trial.py
cat data/uji/urutan_trial.txt
```

Untuk setiap skenario, 10 ulangan. Satu trial:

```bash
cd ~/robot-drink-tracking
.venv/bin/python main.py --log data/uji/S1-01.csv --seconds 60
```

Langkah per trial:
1. Letakkan botol pada jarak awal skenario; nyalakan robot, tunggu 3 detik.
2. Tekan PB1 (teh) atau PB2 (fanta) sesuai target skenario.
3. Biarkan robot bekerja maksimum 60 detik atau sampai state `IDLE`.
4. Hentikan program (Ctrl-C), pastikan `data/uji/S1-01.csv` tersimpan.
5. Catat hasil pada `data/uji/hasil_trial.csv` (kolom trial, skenario, metode,
   sukses 0/1, waktu_s, jarak_m — sudah diisi untuk S3 —, catatan kegagalan).

Kolom CSV dari `--log`:

| Kolom | Arti |
|---|---|
| `t_s` | waktu sejak program mulai (detik) |
| `state` | IDLE / CARI / DEKATI |
| `target` | label yang dicari (`teh` / `fanta`) |
| `label`, `cx`, `cy`, `w`, `conf` | deteksi terakhir yang dipakai; kosong = tidak ada deteksi |
| `jarak_cm` | ultrasonik; kosong = tidak ada pantulan |
| `pwm_kiri`, `pwm_kanan` | duty roda yang diperintahkan |

Aturan: trial gagal tetap disimpan dan dicatat (jangan dihapus); trial yang
salah prosedur diulang dengan kode yang sama (CSV ditimpa); acak urutan
ulangan antar skenario agar tidak ada efek urutan/baterai.

Kode penamaan: `S1-01` … `S1-10`, `S2-01` … `S5-10`.

## 6. Metrik dan cara menghitungnya

Kendali (dari CSV `--log`, hanya baris state `DEKATI`):

- RMSE arah: `sqrt(mean((cx - 0.5)^2))` per trial, lalu dirata-rata per skenario.
- Success rate: proporsi trial sukses (definisi di §2), laporkan dengan
  interval Wilson 95 % (n = 10 per sel).
- Waktu penyelesaian: `t_s` saat state berpindah ke `IDLE` setelah `SAMPAI`.
- Semua metrik di atas dihitung otomatis dari CSV trial:
  ```bash
  .venv/bin/python scripts/hitung_trial.py --dir data/uji \
      --hasil data/uji/hasil_trial.csv --out data/uji/tabel_kendali.csv
  ```
  Isi `hasil_trial.csv` dengan kolom `trial,sukses` (1/0) setelah menonton
  rekaman; kolom lain bebas.

Deteksi (Fase A): precision, recall, F1 (IoU 0,5), per sesi per metode.

Komputasi:

- Latency inferensi dan FPS: ukur model pada frame rekaman, 30 frame, dua kali
  (satu untuk pemanasan, satu untuk data):
  ```bash
  python3 - <<'PY'
  import time, cv2, config as C
  net = cv2.dnn.readNetFromONNX(C.YOLO_MODEL_PATH)
  frame = cv2.imread("data/uji/frame/S1/frame_0001.jpg")
  blob = cv2.dnn.blobFromImage(frame, 1/255.0, (C.YOLO_IMGSZ, C.YOLO_IMGSZ), swapRB=True)
  net.setInput(blob); net.forward()
  t = []
  for _ in range(30):
      s = time.perf_counter(); net.setInput(blob); net.forward(); t.append(time.perf_counter()-s)
  t.sort(); print(f"median {t[15]*1000:.1f} ms  fps {1/ (sum(t)/30):.2f}")
  PY
  ```
- CPU dan RAM: `top -b -n 1 -p $(pgrep -f main.py)` atau `ps -o %cpu,rss -p PID`
  selama 10 detik di tengah trial; catat rata-rata.
- Simpan ke `data/uji/komputasi.csv` (metode, imgsz, latency, fps, cpu, ram).

## 7. Analisis statistik

1. Deskriptif: mean ± SD per sel (metode × skenario).
2. Interval ketidakpastian: bootstrap 10.000× untuk RMSE/latency; Wilson untuk
   proporsi sukses.
3. Normalitas: Shapiro–Wilk (n = 10 per sel).
4. Uji: AI vs baseline → Mann–Whitney U (data tidak berpasangan);
   antar skenario berpasangan → Wilcoxon signed-rank; α = 0,05.
5. Effect size: rank-biserial / Cliff's delta.
6. Grafik wajib: boxplot RMSE per skenario, kurva `cx` terhadap waktu untuk
   satu trial, bar latency 320 vs 640, success rate + CI.

## 8. Luaran data yang harus dikumpulkan

- [ ] `data/uji/manifest.txt` (hash model & config, versi library)
- [ ] `data/uji/video/`, `frame/`, `label/` (dataset + anotasi)
- [ ] `data/uji/baseline/pred_*.csv` dan `tabel_deteksi.csv`
- [ ] `data/uji/S*-*.csv` (50 trial mentah, termasuk yang gagal)
- [ ] `data/uji/hasil_trial.csv` (ringkasan 100 baris)
- [ ] `data/uji/komputasi.csv`
- [ ] skrip analisis (`scripts/analisis_uji.py`) + grafik
- [ ] video demonstrasi MP4

## 9. Skrip yang dipakai

| Skrip | Fungsi |
|---|---|
| `scripts/potong_frame.py` | potong video sesi jadi frame .jpg interval tetap |
| `scripts/label_otomatis.py` | draf label YOLO dari model (wajib dikoreksi manual) + `_periksa.csv` |
| `scripts/baseline_warna.py` | baseline konvensional: `kalibrasi` ambang HSV dari anotasi, lalu `deteksi` |
| `scripts/deteksi_yolo.py` | jalankan model ONNX pada folder frame → CSV prediksi |
| `scripts/hitung_deteksi.py` | precision/recall/F1 per sesi & per blok (IoU 0,5) |
| `scripts/hitung_trial.py` | RMSE `cx`, waktu DEKATI, success rate dari CSV `--log` |

## 10. Perkiraan waktu

Fase A (rekam + ekstrak + anotasi) ±4 jam; Fase B 50 trial ±2 jam termasuk
penataan ulang antar skenario; analisis ±1 jam.

## 11. Uji baseline di level robot (opsional)

Bagian ini hanya perlu bila tabel hasil wajib memuat RMSE dan success rate
untuk baseline (bukan `n/a`). Loop kendali sama dipakai, detektornya diganti
HSV: `main.py --vision warna` (kelas `vision.WarnaDetector`, ambang dari
`baseline_warna.py`).

1. Pastikan `data/uji/baseline/warna.json` ada di Pi (kalau belum, salin dari
   laptop):

   ```bash
   scp hasil_pi/data/uji/baseline/warna.json \
       pi@10.203.219.208:~/robot-drink-tracking/data/uji/baseline/
   ```

2. Siapkan kerangka trial di folder **terpisah** supaya log AI tidak tertimpa:

   ```bash
   .venv/bin/python scripts/siapkan_trial.py --dir data/uji/warna --vision warna
   ```

   `urutan_trial.txt` yang dihasilkan sudah memuat `--vision warna` pada tiap
   perintah. Jangan pakai `data/uji/` (itu log AI).

3. Jalankan 50 trial seperti Fase B (satu perintah per trial, tekan tombol,
   jarak awal sesuai `urutan_trial.txt`).

4. Tarik ke laptop lalu olah:

   ```bash
   python3 scripts/ambil_data.py --host raspberrypi.local --user pi --log
   D=hasil_pi/data/uji/warna
   .venv/bin/python scripts/isi_hasil_trial.py --dir $D --tulis --timpa
   .venv/bin/python scripts/hitung_trial.py --dir $D --hasil $D/hasil_trial.csv \
       --out $D/tabel_kendali.csv
   .venv/bin/python scripts/statistik.py --dir $D
   ```

5. Isi Tabel 2 baris baseline dari `$D/hasil_trial.csv`; latency/FPS per trial
   boleh memakai hasil pengukuran detektor (median 258 ms / 3,9 fps di Pi) karena
   itu sifat detektornya, bukan per trial.

Catatan: ambang warna tidak berubah (kalibrasi S1–S2). Karena recall baseline
hanya 0,310 (TP 0 di S1, S2, S4), banyak trial diharapkan berakhir di `CARI`
sampai 60 s (sukses 0) — itu hasil yang sah, bukan kegagalan prosedur.

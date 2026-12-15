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
kolom Tabel 2 ketentuan; kolom RMSE baseline diisi `n/a`.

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

1. Rekam 5 sesi video kamera diam, satu per skenario, 60–180 detik:
   ```bash
   python3 -m vision  # (opsional) cek kamera hidup
   # rekam dengan alat perekam yang sama untuk semua sesi; simpan sebagai
   # data/uji/video/S1.mp4 ... S5.mp4
   ```
2. Ekstrak frame tetap, mis. satu frame tiap 2 detik, simpan ke
   `data/uji/frame/<sesi>/` (jangan mengubah interval setelah anotasi dimulai).
3. Anotasi manual kotak botol (format YOLO, kelas `fanta`=0, `teh`=1) untuk
   **semua** botol dalam frame. Simpan ke `data/uji/label/<sesi>/`.
4. Pisahkan data per sesi: S1–S2 latih/validasi (bila model dilatih ulang),
   S3–S5 uji. Model yang dipakai saat ini sudah dilatih sebelumnya; evaluasi
   cukup memakai seluruh frame uji, tanpa data dari sesi uji masuk pelatihan
   (hindari kebocoran).
5. Baseline konvensional: jalankan detektor warna + rasio aspek pada frame
   yang sama, simpan hasil ke `data/uji/baseline/pred_<sesi>.csv`
   (kolom: `frame,x1,y1,x2,y2,label,skor`). Skrip baseline belum ada di repo —
   ini prasyarat yang harus dibuat sebelum Fase A dijalankan.
6. Hitung TP/FP/FN (IoU ≥ 0,5) dan precision/recall/F1 per sesi per metode,
   tulis ke `data/uji/tabel_deteksi.csv`. Bagi frame tiap sesi menjadi 10 blok
   berurutan yang tidak saling tumpang tindih → 50 baris trial baseline.

## 5. Fase B — trial kendali robot (AI)

Untuk setiap skenario, 10 ulangan. Satu trial:

```bash
cd ~/robot-drink-tracking
python3 main.py --log data/uji/S1-01.csv --seconds 60
```

Langkah per trial:
1. Letakkan botol pada jarak awal skenario; nyalakan robot, tunggu 3 detik.
2. Tekan PB1 (teh) atau PB2 (fanta) sesuai target skenario.
3. Biarkan robot bekerja maksimum 60 detik atau sampai state `IDLE`.
4. Hentikan program (Ctrl-C), pastikan `data/uji/S1-01.csv` tersimpan.
5. Catat hasil pada `data/uji/hasil_trial.csv` (kode trial, skenario, metode,
   sukses 0/1, waktu selesai, catatan kegagalan).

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

## 9. Perkiraan waktu

Fase A (rekam + ekstrak + anotasi) ±4 jam; Fase B 50 trial ±2 jam termasuk
penataan ulang antar skenario; analisis ±1 jam.

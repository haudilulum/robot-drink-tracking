# Robot Drink Tracking

Robot 4WD pengantar minuman: tekan tombol, robot memutar badan mencari botol yang
diminta, mendekatinya, lalu berhenti di depannya.

- **PB1 → teh**, **PB2 → fanta** — push button **momentary** (tekan-lepas):
  tekan = mulai, tekan tombol yang sama lagi saat robot bergerak = berhenti.
- Botol dikenali model **YOLO11n** hasil latih sendiri (`models/teh_fanta.onnx`,
  input 320, sudah ada di repo), dijalankan dengan `cv2.dnn`.
- Jarak berhenti diukur **sensor ultrasonik HC-SR04**; lebar kotak deteksi dipakai
  sebagai cadangan saat sensor tidak memberi pantulan (botol pendek, permukaan
  menyerap, atau di laptop yang tidak punya sensor).
- Perangkat: Raspberry Pi 3B+, Raspberry Pi OS 32-bit (Trixie), webcam USB,
  2× MX1508, 4 motor DC gearbox, HC-SR04.

```
IDLE ──PB1/PB2──▶ CARI (diam 2 s → putar 30° → diam 3 s + periksa, ulangi) ──target stabil──▶ DEKATI
DEKATI ──ultrasonik ≤ 20 cm (botol di tengah)──▶ SAMPAI (stop) ──▶ IDLE
DEKATI ──tanpa pantulan, kotak ≥ W_BERHENTI──▶ SAMPAI (stop) ──▶ IDLE
DEKATI ──ultrasonik ≤ 20 cm tapi botol di samping──▶ GAGAL (rintangan)
DEKATI ──target hilang > 1 s──▶ CARI
CARI   ──60 s tanpa target──▶ GAGAL ──▶ IDLE
DEKATI ──30 s tak pernah sampai──▶ GAGAL ──▶ IDLE
tombol yang sama ditekan lagi saat bergerak ──▶ berhenti seketika
tombol lain ditekan saat bergerak ──▶ ganti target, mulai cari lagi
```

## Mode menjalankan

| Perintah | Kamera | Model | Motor/GPIO | Dipakai di |
|---|---|---|---|---|
| `main.py` | asli | asli | asli | Pi (robot) |
| `main.py --no-motor` | asli | asli | palsu | laptop atau Pi |
| `main.py --foto gambar.jpg` | — | asli | — | laptop atau Pi |
| `main.py --dry-run` | palsu | palsu | palsu | di mana saja |

Opsi tambahan: `--kamera N` (indeks webcam), `--tombol-uji teh|fanta` (tombol yang
ditekan otomatis pada `--no-motor`/`--dry-run`), `--debug DIR` (simpan frame
berkotak), `--seconds N` (berhenti sendiri), `--diam` (log hanya perpindahan state),
`--log FILE.csv` (catat tiap frame: state, deteksi, jarak, duty roda — dipakai
untuk data pengujian; langkah lengkapnya di `PROSEDUR_PENGUJIAN.md`).

---

## Coba di laptop (Windows / macOS / Linux)

Butuh Python 3.9+ dan git. Tidak butuh GPIO, Pi, maupun motor.

**Linux / macOS**

```bash
git clone https://github.com/haudilulum/robot-drink-tracking
cd robot-drink-tracking
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/haudilulum/robot-drink-tracking
cd robot-drink-tracking
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Di Windows ganti `.venv/bin/python` di bawah dengan `.venv\Scripts\python`.

**1. Uji model pada satu foto**

```bash
.venv/bin/python main.py --foto botol.jpg --foto-keluar hasil.jpg
```

```
botol.jpg: 1 deteksi (CONF_MIN=0.35)
  fanta(cx=0.41, cy=0.82, w=0.27, h=0.32, c=0.84)  <- w=0.27 (berhenti di 0.18)
gambar beranotasi -> hasil.jpg
```

Buka `hasil.jpg`: kotak oranye = fanta, hijau = teh, garis tegak = tengah frame.

**2. Webcam laptop, motor dipalsukan**

```bash
.venv/bin/python main.py --no-motor --tombol-uji fanta --debug foto/debug
```

Satu detik setelah mulai, tombol fanta "ditekan" otomatis. Arahkan botol ke
webcam: log menunjukkan state berpindah `CARI → DEKATI → SAMPAI` seperti di robot,
dan `foto/debug/` berisi frame berkotak. Webcam bukan indeks 0? Tambah `--kamera 1`.
Hentikan dengan Ctrl-C.

**3. Tanpa kamera sama sekali**

```bash
.venv/bin/python main.py --dry-run --seconds 6 --tombol-uji teh
```

---

## Di robot

## 1. Siapkan barang

| Bagian | Jumlah | Catatan |
|---|---|---|
| Raspberry Pi 3B+ | 1 | 1 GB RAM; 4/5 boleh, tapi angka di repo ini diukur untuk 3B+ |
| microSD 16 GB+ | 1 | Raspberry Pi OS **32-bit** (Debian 13, Trixie) |
| Webcam USB (UVC) | 1 | yang mendukung **MJPG** 640×480 @30 FPS |
| Modul driver MX1508 | 2 | 4 kanal terpakai, **satu motor satu kanal**; jangan diparalel (batas ±1,2–1,5 A/kanal) |
| Motor DC gearbox + roda | 4 set | motor "TT" kuning sudah cukup; 4 roda digerakkan semua |
| Baterai 2S (7,4 V) | 1 | 2× 18650 + holder, atau LiPo 2S; **maksimal 10 V** ke MX1508 |
| Saklar on/off | 1 | pemutus daya baterai |
| Push button momentary | 2 | tekan-lepas biasa, 2 kaki, tidak perlu modul |
| Sensor ultrasonik HC-SR04 | 1 | + resistor 1 kΩ dan 2 kΩ untuk pembagi tegangan ECHO |
| Bodi | 1 | akrilik/3D print; kamera dipasang tetap di depan bodi |

Yang **tidak** dibutuhkan: roda bebas/castor, layar, keyboard. Karena keempat
roda digerakkan (skid-steer), bodi tidak butuh titik tumpu ketiga — castor hanya
dipakai pada robot 2WD. Robot sepenuhnya dikendalikan dua tombol.

## 2. Rakit dan kabel

### Peta pin (BCM, bukan nomor fisik header)

| Fungsi | GPIO | Keterangan |
|---|---|---|
| driver 1 kanal A → **kiri depan** | 5 (IN1) / 6 (IN2) | OUT1/OUT2 ke motor kiri depan |
| driver 1 kanal B → **kiri belakang** | 13 (IN3) / 19 (IN4) | OUT3/OUT4 ke motor kiri belakang |
| driver 2 kanal A → **kanan depan** | 20 (IN1) / 21 (IN2) | OUT1/OUT2 ke motor kanan depan |
| driver 2 kanal B → **kanan belakang** | 16 (IN3) / 26 (IN4) | OUT3/OUT4 ke motor kanan belakang |
| PB1 (teh) | 27 | tombol ke GND, pull-up internal, tanpa resistor |
| PB2 (fanta) | 17 | idem |
| HC-SR04 TRIG | 23 | langsung ke GPIO |
| HC-SR04 ECHO | 24 | **lewat pembagi tegangan**, jangan langsung |

### Cara pakai tombol momentary

| Aksi | Hasil |
|---|---|
| Tekan **PB1** (teh) | robot mencari teh lalu mendekat |
| Tekan tombol yang sama lagi saat robot bergerak | robot berhenti seketika |
| Tekan **PB2** (fanta) saat robot bergerak | target pindah ke fanta |
| Robot sudah sampai | robot diam; tekan tombol lagi untuk pesanan berikutnya |

Kalau nanti diganti saklar latching (tekan-kunci), ubah `PB_LATCHING = True`
di `config.py`: ON = cari botol itu, OFF = berhenti.

### Sensor ultrasonik HC-SR04

HC-SR04 bekerja pada **5 V** dan pin ECHO-nya mengeluarkan **5 V**, sedangkan GPIO
Pi hanya tahan 3,3 V. ECHO **wajib** lewat pembagi tegangan dua resistor:

```
 HC-SR04                            Raspberry Pi
  VCC  ─────────────────────────────  5 V (pin 2/4)
  TRIG ─────────────────────────────  GPIO23
  ECHO ───┬── R1 1 kΩ ──┬─────────── GPIO24
          │             │
          │          R2 2 kΩ
          │             │
  GND  ───┴─────────────┴───────────  GND
```

ECHO 5 V × 2 kΩ / (1 kΩ + 2 kΩ) = **3,33 V** di GPIO24. Nilai lain yang setara
boleh (mis. 1,5 kΩ + 3,3 kΩ), yang penting rasionya ±1:2 dan totalnya 1–10 kΩ.

Kalau sensornya tipe **HC-SR04P** atau **RCWL-1601**, sensor itu sudah 3,3 V dan
ECHO boleh langsung ke GPIO24 tanpa resistor (VCC ke 3,3 V).

Pemasangan: sensor menghadap depan, **setinggi badan botol** (±8–12 cm dari
lantai), jangan menunduk — pancarannya melebar ±15° dan akan memantul dari lantai.
Pancaran HC-SR04 tidak andal di bawah ±3 cm, karena itu `JARAK_BERHENTI_CM = 20`.

Kalau sensor tidak dipasang, set `US_AKTIF = False` di `config.py`; robot kembali
berhenti berdasarkan lebar kotak deteksi saja.

### Empat kanal, delapan pin

MX1508 tidak punya pin **ENA/ENB** seperti L298N. PWM masuk langsung ke pin **IN**,
dan arah ditentukan pin pasangannya:

| IN maju | IN mundur | Keluaran |
|---|---|---|
| PWM | 0 | maju, kecepatan = duty |
| 0 | PWM | mundur, kecepatan = duty |
| 0 | 0 | motor diam (rem) |

Jadi satu motor butuh **2 pin**, bukan 3. Empat motor = 8 pin = empat kanal, dua
kanal per modul. Semua kanal dipakai; tidak ada motor yang diparalel.

```
Driver 1 (sisi kiri)               Driver 2 (sisi kanan)
 kanal A (kiri depan)               kanal A (kanan depan)
   IN1 ── GPIO5  (PWM)                IN1 ── GPIO20 (PWM)
   IN2 ── GPIO6                       IN2 ── GPIO21
   OUT1/OUT2 ── motor LD              OUT1/OUT2 ── motor KnD
 kanal B (kiri belakang)            kanal B (kanan belakang)
   IN3 ── GPIO13 (PWM)                IN3 ── GPIO16 (PWM)
   IN4 ── GPIO19                      IN4 ── GPIO26
   OUT3/OUT4 ── motor LB              OUT3/OUT4 ── motor KnB
 VM  ── +7,4 V                      VM  ── +7,4 V
 GND ── GND baterai/Pi              GND ── GND baterai/Pi
```

Sisi kiri (GPIO 5/6/13/19) dan sisi kanan (20/21/16/26) selalu diberi duty yang
sama oleh `hardware.drive(kiri, kanan)` — jadi kontrolnya tetap dua angka, tapi
torsi dibagi empat roda dan tiap kanal hanya menanggung satu motor (±0,6 A saat
maju biasa, jauh dari batas 1,2–1,5 A).

Yang **tidak** boleh: memparalel OUT1/OUT2 dua modul ke satu motor (dua jembatan H
saling melawan), atau menaruh dua motor pada satu kanal (arus dobel, dan dua motor
yang tidak identik akan saling menyeret).

### Konsekuensi mekanik 4WD

- **Tidak ada castor.** Keempat roda menopang bodi sekaligus menggerakkan, jadi
  tidak ada roda yang cuma "ikut".
- **Belok = mengerem sisi dalam.** Karena tidak ada kemudi, robot berbelok dengan
  membuat roda kiri dan kanan berlawanan. Pada bodi kaku, empat roda akan sedikit
  menyeret (skid) saat berbelok — di lantai keramik/licin tidak terasa, di karpet
  tebal butuh duty belok lebih tinggi (`SPEED_PUTAR`).
- **Diameter roda harus sama.** Satu roda lebih kecil membuat robot menarik ke
  sisi itu terus-menerus; kalau terjadi, `KP_BELOK` akan terus mengoreksi dan
  gerak jadi mengayun.

### Daya

- Baterai 2S → **VM** MX1508 lewat saklar, GND baterai–Pi–driver **disatukan**. GND yang tidak
  disatukan adalah penyebab paling sering "motor diam padahal duty 0,5".
- Jangan mengambil daya motor dari 5 V Pi. Jangan memasang beban motor langsung ke
  pin GPIO tanpa driver.
- Buck converter 5 V 3 A untuk Pi kalau baterai 2S; webcam ikut ke 5 V itu.

### Pemasangan kamera

Kamera dipasang **tetap** di depan bodi, menghadap arah gerak, menunduk
±10–20°, tinggi 15–20 cm dari lantai. Syarat praktis: botol yang berjarak 1 m
harus masuk frame dengan ukuran kotak minimal ±5% lebar frame. Kalau botol di 1 m
sudah menyentuh tepi frame, kemiringannya terlalu tajam — target akan terpotong
tepat saat robot mendekat.

## 3. Pasang di Raspberry Pi

Tulis **Raspberry Pi OS (32-bit)** (Trixie, Desktop boleh) dengan Raspberry Pi
Imager, aktifkan SSH, lalu dari SSH:

```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/haudilulum/robot-drink-tracking
cd robot-drink-tracking
bash scripts/install_pi.sh
```

Installer membuat `.venv`, memasang OpenCV 5.x dari piwheels, mengecek kamera dan
GPIO, lalu mendaftarkan service (belum dijalankan). Di akhir harus terlihat
`opencv 5.x | dnn: True`, `backend: LGPIOPinFactory` (bukan `None`), dan
`kamera 640 x 480 @ 30 fps frame=ada`.

OpenCV sengaja **tidak** dari apt: versi apt (4.10) memuat model tanpa error tapi
hasilnya salah, sehingga deteksi selalu kosong. Karena itu semua perintah di
bawah memakai `.venv/bin/python`.

Robot tidak butuh layar. Kalau RAM sesak, matikan desktop (±250 MB):
`sudo raspi-config` → System Options → Boot / Auto Login → Console autologin.

**Memperbarui kode** setelah ada perubahan di GitHub:

```bash
cd ~/robot-drink-tracking
git pull
sudo systemctl restart robot-drink-tracking
```

## 4. Cek roda, tombol, kamera

### Arah roda

Angkat robot supaya roda tidak menyentuh lantai, lalu:

```bash
# tiap roda sendiri-sendiri, 1,5 s
.venv/bin/python - <<'PY'
import hardware, time
hw = hardware.make()
for nama in ("kiri_depan", "kiri_belakang", "kanan_depan", "kanan_belakang"):
    print(nama, "-> maju")
    getattr(hw, nama).value = 0.4
    time.sleep(1.5)
    getattr(hw, nama).value = 0.0
    time.sleep(0.4)
hw.stop()
PY

# berbelok di tempat: kiri maju, kanan mundur
.venv/bin/python -c "import hardware,time;hw=hardware.make();hw.drive(0.45,-0.45);time.sleep(1.5);hw.stop()"
```

Periksa satu per satu: keempat roda harus berputar **maju** (menuju depan bodi).
Kalau satu roda terbalik, tukar pin maju/mundur motor itu di `config.py` — jangan
tukar kabel di driver secara asal, karena urutan pin juga dipakai saat memutar
badan. Uji belok terakhir memastikan kedua sisi melawan arah dengan benar; kalau
robot justru maju lurus, salah satu sisi masih terbalik.

Kedua tombol (tanpa menggerakkan motor) — tekan PB1 harus mencetak `teh`,
tekan PB2 mencetak `fanta`:

```bash
.venv/bin/python -c "import hardware;hw=hardware.make();print('tekan-lepas tombol (Ctrl-C keluar)');[print('  ->',hw.read_button()) or __import__('time').sleep(0.1) for _ in iter(int,1)]"
```

### Ultrasonik

```bash
.venv/bin/python -c "import hardware,time;hw=hardware.make();[print(f'  {hw.jarak_cm()}') or time.sleep(0.3) for _ in range(20)]"
```

Letakkan botol di 50 cm, 30 cm, lalu 20 cm — angkanya harus mengikuti (±2 cm).
`None` terus-menerus berarti tidak ada pantulan: cek pembagi tegangan ECHO, VCC
5 V, dan arah hadap sensor. Angka yang melompat-lompat biasanya karena sensor
menunduk ke lantai atau kabel ECHO terlalu panjang/tidak di-ground.

## 5. Uji deteksi tanpa motor

```bash
.venv/bin/python main.py --no-motor --tombol-uji teh --debug foto/debug
```

Taruh botol di depan robot, biarkan 10–20 detik, Ctrl-C, lalu cek `foto/debug/`:
kotak harus menempel pada botol dengan label yang benar. Angka `w=` di log adalah
lebar kotak (0..1), dipakai sebagai cadangan jarak bila ultrasonik tidak memberi
pantulan. Baris pertama program mencetak status sensor, mis.
`ultrasonik=97 cm` atau `ultrasonik=tidak ada pantulan (pakai lebar kotak)`.

## 6. Kalibrasi di lantai

Semua angka ada di `config.py`. Nilai bawaan adalah titik awal, bukan hasil ukur.

**a. `SPEED_MIN` (0,35)** — duty terendah yang masih memutar roda dari diam.
Naikkan 0,05 tiap percobaan sampai robot bergerak mulus tanpa bergetar.
Motor TT + 2S biasanya 0,30–0,40.

**b. `JARAK_BERHENTI_CM` (20) dan `JARAK_MULAI_PELAN_CM` (40)** — jarak berhenti
dari ultrasonik, dalam cm, jadi bisa langsung diukur dengan penggaris. Robot
berhenti saat sensor melapor ≤ 20 cm **dan** botol ada di tengah frame. Kalau
sensor melapor ≤ 20 cm tapi botol di samping, itu dianggap rintangan dan robot
berhenti dengan status GAGAL (daripada menabrak).

**b2. `W_BERHENTI` (0,18) dan `W_MULAI_PELAN` (0,11)** — cadangan jarak dari lebar
kotak, dipakai hanya saat sensor tidak memberi pantulan.
Angka awal diambil dari dataset: botol berdiri ±4,8× lebih tinggi dari lebarnya,
jadi saat `w` = 0,18 botol sudah mengisi ±90% tinggi frame.
Letakkan botol pada jarak yang Anda inginkan (mis. 35 cm dari kamera), jalankan
`.venv/bin/python main.py --debug foto/debug`, baca `w=` saat kotak menempel di botol, lalu
set `W_BERHENTI` ke angka itu dan `W_MULAI_PELAN` ≈ 0,6 × `W_BERHENTI`.

**c. `SPEED_PUTAR` (0,42) dan `DERAJAT_PER_DETIK` (72)** — kecepatan putar saat
mencari. Kalau `SPEED_PUTAR` diubah, ukur ulang `DERAJAT_PER_DETIK`: jalankan mode
cari, hitung berapa detik robot berputar sampai 360° (12 langkah × 30°), lalu
`DERAJAT_PER_DETIK = 360 / detik`. Menyapu lebih cepat dari ±45°/s membuat botol
terlewat di antara dua deteksi yang berjarak ±1 s.

**c2. `JEDA_AWAL_S` (2,0) dan `JEDA_PERIKSA_S` (3,0)** — lama robot berdiri diam:
2 detik pertama setelah tombol ditekan (biar kamera melihat lurus ke depan dulu),
lalu 3 detik di setiap posisi berhenti. `JEDA_PERIKSA_S` harus **lebih lama dari
satu siklus deteksi + waktu frame tajam setelah gerak** — frame pertama sesudah
berputar masih blur. Ukur dari selisih waktu antar baris log `--debug`/
`journalctl`; kalau deteksi baru muncul 2,5 s sekali, naikkan ke 3,5–5.
Konsekuensinya satu putaran 12 × (0,5 + 3,0) ≈ 42 s, jadi `TIMEOUT_CARI_S` 60 s.

**d. `KP_BELOK` (0,55) dan `BELOK_MAKS_DERAJAT` (10°)** — koreksi arah model
**pulsa** (`PULSA_BELOK=True`): satu deteksi baru = satu pulsa belok, sudutnya
dibatasi `BELOK_MAKS_DERAJAT` dan lamanya dihitung dari laju putar
(`DERAJAT_PER_DETIK`), jadi robot tidak mengulang perintah belok yang sama
selama menunggu deteksi berikutnya (0,5–1,2 s). `CX_TOLERANSI` 0,10 = pita
tengah frame. Set `PULSA_BELOK=False` untuk kembali ke kendali P kontinu lama
(`KOREKSI_MAKS` 0,45) — hanya untuk pembanding.

**e. `PUSATKAN_DEKAT = True` — pusatkan dulu sebelum maju (khusus dekat).**
Begitu botol sudah dekat (`<= JARAK_MULAI_PELAN_CM` atau `w >= W_MULAI_PELAN`)
dan posisinya masih di luar pita tengah, robot **berputar di tempat** (poros,
kiri maju-kanan mundur) sampai botol masuk `CX_TOLERANSI`, baru maju lagi.
Alasannya: berkas ultrasonik HC-SR04 sempit — kalau botol menyamping, pantulan
tidak kembali, jadi robot tidak tahu sedang dekat; dulu robot tetap maju miring
dan menabrak. Periode pulsa habis tapi botol belum tengah = robot diam menunggu
deteksi berikutnya, bukan maju.
Saat kamera kehilangan botol **dan** sensor tidak memberi pantulan, robot juga
tahan (tidak meneruskan perintah maju terakhir). Perintah terakhir hanya
diteruskan kalau sensor masih melaporkan > `JARAK_MULAI_PELAN_CM`.

Setelah angka-angka ini benar, robot sudah memenuhi konsep: tekan tombol,
menyapu mencari, mendekat, berhenti.

Tandanya hanya gerak: **sampai** = robot diam tepat di depan botol, **gagal** =
robot diam tanpa pernah mendekat (sebabnya ada di log).

## 7. Menjalankan di Pi

Ada dua cara. **Jangan jalankan keduanya sekaligus**: GPIO dan kamera hanya
bisa dipakai satu proses.

| | Manual | Autostart (service) |
|---|---|---|
| Kapan | uji, kalibrasi, melihat log langsung | demo / pemakaian harian |
| Mulai | ketik perintah lewat SSH | otomatis saat Pi dinyalakan |
| Berhenti | Ctrl-C (atau SSH terputus) | `sudo systemctl stop ...` |
| Log | langsung di terminal | `journalctl` |

### 7a. Manual

`install_pi.sh` sudah mengaktifkan autostart, jadi setelah boot service sudah
berjalan. Hentikan dulu, lalu jalankan dari folder repo:

```bash
sudo systemctl stop robot-drink-tracking
cd ~/robot-drink-tracking
.venv/bin/python main.py
```

Yang terlihat:

```
mode=Pi visi=yolo berhenti_di_w=0.18
siap — PB1 = teh, PB2 = fanta. Ctrl-C untuk keluar.
[CARI  ] tombol teh -> mulai mencari
[DEKATI] target teh(cx=0.48, cy=0.60, w=0.09, h=0.42, c=0.81) -> dekati
[DEKATI] sampai di teh
```

Tekan PB1/PB2 di robot untuk memulai; tekan tombol yang sama lagi untuk
berhenti. Ctrl-C menghentikan program dan motor.

Opsi yang berguna saat manual:

```bash
.venv/bin/python main.py --debug foto/debug        # simpan frame berkotak tiap 15 frame
.venv/bin/python main.py --diam                    # log hanya perpindahan state
.venv/bin/python main.py --no-motor --tombol-uji teh   # roda diam, tombol otomatis
```

Program manual ikut mati kalau SSH terputus. Selesai uji, nyalakan lagi
autostart dengan `sudo systemctl start robot-drink-tracking` (atau cukup reboot).

### 7b. Autostart (service)

```bash
sudo systemctl start robot-drink-tracking      # jalankan sekarang
sudo systemctl stop robot-drink-tracking       # hentikan
sudo systemctl restart robot-drink-tracking    # setelah git pull / ubah config.py
systemctl status robot-drink-tracking          # sedang jalan atau tidak
journalctl -u robot-drink-tracking -f          # log langsung (Ctrl-C keluar log saja)
```

Service hidup sendiri setiap boot dan menyala ulang otomatis kalau program
crash. Untuk mematikan / menghidupkan **autostart saat boot**:

```bash
sudo systemctl disable robot-drink-tracking    # boot berikutnya tidak jalan sendiri
sudo systemctl enable robot-drink-tracking     # aktifkan lagi
```

Kalau ada masalah, kirim keluaran `journalctl -u robot-drink-tracking -n 50`.

---

## 8. Ambil data pengujian (UAS)

Data yang dikumpulkan: **100 baris trial** = 50 trial kendali robot (AI) +
50 baris deteksi frame-level (baseline), ditambah data komputasi. Semua hasil
masuk ke `data/uji/` (tidak ikut repo). Aturan lengkap skenario & statistik ada
di [`PROSEDUR_PENGUJIAN.md`](PROSEDUR_PENGUJIAN.md); di bawah ini urutan
pengambilannya satu per satu.

### Fase 0 — Bekukan kondisi (sekali, sebelum data pertama)

```bash
cd ~/robot-drink-tracking && git pull
sha256sum models/teh_fanta.onnx config.py | tee data/uji/manifest.txt
python3 -c "import cv2, numpy; print(cv2.__version__, numpy.__version__)"
```

Catat juga: tanggal, ruangan, jenis lampu, operator, tegangan baterai awal.
`config.py` **tidak boleh diubah** sampai semua trial selesai — kalau berubah,
seluruh data diulang.

### Fase A — Data deteksi (frame-level)

**A1. Rekam 5 video, satu per skenario** (kamera di posisi final, tidak diubah):

```bash
ffmpeg -f v4l2 -input_format mjpeg -video_size 640x480 -framerate 15 \
  -i /dev/video0 -t 180 -c:v copy data/uji/video/S1.mp4
```

| Sesi | Isi rekaman |
|---|---|
| S1 | lampu penuh (≥300 lux), botol teh di depan, jarak 1,5 m |
| S2 | redup 30–80 lux (ukur dengan luxmeter HP) |
| S3 | botol dipindah bertahap 1 m → 2 m → 3 m |
| S4 | botol teh dan fanta berdampingan, keduanya di frame |
| S5 | orang melintas 2–3 kali, botol digeser ±30 cm |

**A2. Potong jadi frame** (interval sama untuk semua sesi, jangan diubah
setelah anotasi dimulai):

```bash
.venv/bin/python scripts/potong_frame.py --video data/uji/video/S1.mp4 \
  --out data/uji/frame/S1 --interval 2
```

180 detik → ±90 frame per sesi (±450 frame total).

**A3. Anotasi** (format YOLO) ke `data/uji/label/<sesi>/`. Supaya cepat, buat
**draf otomatis** dulu dengan model, lalu koreksi manual di labelImg:

```bash
# semua sesi (S1..S5) sekaligus, satu perintah
.venv/bin/python scripts/label_otomatis.py --pratinjau
```

Tanpa `--frames`, skrip memakai `data/uji/frame` (atau
`hasil_pi/data/uji/frame` di laptop) dan memproses semua subfolder sesi;
tanpa `--out`, keluarannya `data/uji/label/S1..S5` (kata `frame` diganti
`label`). Satu sesi saja: `--frames data/uji/frame/S3 --out
data/uji/label/S3`.

> **Interpreter.** OpenCV hanya ada di `.venv` repo. Kalau terlanjur memakai
> `python3` biasa, skrip `scripts/` otomatis menjalankan ulang dirinya dengan
> `.venv/bin/python` (Windows: `.venv\Scripts\python.exe`) lewat
> `scripts/_interp.py`. Di laptop yang belum punya `.venv`, skrip membuat
> `.venv` dan memasang `requirements.txt` sendiri (butuh internet, sekali);
> di Pi langkah itu dilewati — pasang dengan `bash scripts/install_pi.sh`.

**Mengerjakan langkah ini di laptop** (kalau OpenCV di Pi belum siap): tarik
dulu frame-nya lalu jalankan skrip yang sama di laptop.

```bash
# di laptop, dari folder repo
python3 scripts/ambil_data.py --host raspberrypi.local --user pi
# frame ada di hasil_pi/data/uji/frame/<sesi>/
.venv/bin/python scripts/label_otomatis.py --pratinjau
# -> hasil_pi/data/uji/label/S1..S5
# Windows: .venv\Scripts\python.exe scripts\label_otomatis.py --pratinjau
```

Label hasil koreksi di laptop tetap bisa dipakai untuk evaluasi di laptop juga
(`hitung_deteksi.py` tidak butuh Pi). Kalau ingin dipakai robot/di Pi, kirim
balik foldernya ke `~/robot-drink-tracking/data/uji/label/<sesi>/` lewat
`scp -r` atau `rsync`.

Skrip menulis satu `.txt` per frame (frame tanpa botol = berkas kosong),
`classes.txt` (0 = fanta, 1 = teh) untuk labelImg, `_pratinjau/` (gambar
berkotak), dan `_periksa.csv`: frame berstatus `PERIKSA` (kosong, skor
< 0,50, atau kotak menyentuh tepi) dibuka lebih dulu. Label yang sudah ada
**tidak ditimpa** — skrip aman dijalankan ulang setelah sebagian dikoreksi
(`--timpa` untuk mengulang dari awal). Opsi: `--conf` (default 0,25, sengaja di
bawah `CONF_MIN` robot agar botol samar tetap muncul untuk dinilai),
`--periksa`, `--imgsz`, `--model`.

> **Wajib dikoreksi semua.** Draf dibuat oleh model yang sama dengan yang
> dinilai; kalau dipakai mentah sebagai ground truth, kesalahan model ikut
> jadi "kunci jawaban" dan precision/recall AI menjadi terlalu tinggi. Buka
> labelImg → *Open Dir* `data/uji/frame/<sesi>`, *Change Save Dir*
> `data/uji/label/<sesi>`, pilih format **YOLO**, lalu periksa setiap frame:
> tambah botol yang terlewat, hapus kotak salah, rapatkan kotak, perbaiki kelas.

**A3b. Cek label sebelum lanjut** (format, kelas, koordinat, kotak dobel):

```bash
.venv/bin/python scripts/cek_label.py
```

Ringkasan per sesi + TOTAL; ada `GALAT` berarti keluar kode 1 — perbaiki dulu.
Peringatan (kotak kecil, kotak keluar frame, kotak dobel, frame tanpa `.txt`)
boleh dianggap wajar asal sudah dilihat.

Aturan anotasi:

- kelas **0 = fanta**, **1 = teh** (harus sama dengan `YOLO_KELAS` di config);
- anotasi **semua** botol di frame, bukan hanya target;
- kotak rapat ke tepi botol; botol terpotong >50 % tinggi tidak dianotasi;
- nama berkas label = nama frame (`frame_0001.txt`).

**A4. Kalibrasi baseline warna** — hanya dari sesi latih (S1, S2):

```bash
.venv/bin/python scripts/baseline_warna.py kalibrasi \
  --frames data/uji/frame/S1 --label data/uji/label/S1 \
  --out data/uji/baseline/warna.json
```

`--frames`/`--label` boleh berisi beberapa sesi latih sekaligus (mis.
`--frames data/uji/frame/S1 data/uji/frame/S2 --label data/uji/label/S1 data/uji/label/S2`)
supaya ambang tidak terlalu sempit ke kondisi satu pencahayaan — tetap **jangan**
masukkan S3–S5 (data uji). Ini penting kalau S2 (redup) gagal total: ambang dari
S1 (terang) punya `V>=52` yang membuang botol di S2.

Skrip mencetak rentang hue yang dipilih, mis. `teh: hue 9-21 | S>=212 V>=230`.
Rentang hue harus **sempit** (±20–40 derajat). Kalau keluar angka seperti
`0-176` berarti kalibrasinya salah — di versi lama persentil 5–95 ikut
mengambil kedua ujung hue yang melingkar (merah di 0 dan 179), sehingga
"teh" cocok dengan semua warna dan baseline menandai seluruh latar.

**A5. Jalankan baseline di semua sesi:** (`--warna` wajib disebut kalau data
tidak di `data/uji`, mis. `--warna hasil_pi/data/uji/baseline/warna.json`; kalau
berkasnya tidak ada, skrip memakai ambang bawaan dan hasilnya tidak sah.)

```bash
for s in S1 S2 S3 S4 S5; do
  .venv/bin/python scripts/baseline_warna.py deteksi --frames data/uji/frame/$s \
    --warna data/uji/baseline/warna.json \
    --out data/uji/baseline/pred_$s.csv
done
```

**A6. Jalankan AI pada frame yang sama:** (`deteksi_yolo.py` membuang kotak
melebar-pendek `h/w < YOLO_ASPEK_MIN` (1,15) — botol berdiri selalu lebih
tinggi daripada lebar, sedangkan bayangan/pantulannya muncul sebagai kotak
pendek-melebar. Pakai `--aspek-min 0` untuk melihat hasil model mentah tanpa
saringan, misalnya sebagai pembanding di laporan.)

```bash
for s in S1 S2 S3 S4 S5; do
  .venv/bin/python scripts/deteksi_yolo.py --frames data/uji/frame/$s \
    --out data/uji/ai/pred_$s.csv
done
```

**A7. Hitung metrik** (IoU ≥ 0,5; `--blok 10` → 10 baris trial per sesi =
50 baris baseline). Tulis nama skripnya **eksplisit** (`hitung_deteksi.py`),
jangan `hitung_*.py`: wildcard itu ikut mengambil `hitung_trial.py` sehingga
muncul `error: unrecognized arguments: scripts/hitung_trial.py`:

```bash
for s in S1 S2 S3 S4 S5; do
  .venv/bin/python scripts/hitung_deteksi.py --frames data/uji/frame/$s \
    --label data/uji/label/$s \
    --pred baseline=data/uji/baseline/pred_$s.csv \
    --pred ai=data/uji/ai/pred_$s.csv \
    --blok 10 --out data/uji/tabel_deteksi.csv \
    --out-trial data/uji/trial_deteksi.csv
done
```

**A8. Rinci kesalahan** (opsional, untuk pembahasan Fase D):

```bash
.venv/bin/python scripts/analisis_*.py
```

Memecah FP jadi `kelas_beda` (kotak benar, kelas salah), `dobel` (satu botol
dua kotak), `latar`; dan FN jadi `kelas_beda`, `kotak_tidak_cocok` (kotak ada
tapi IoU < 0,5), `terlewat`. Juga mencetak matriks konfusi GT→prediksi.
Pakai ini sebelum menyimpulkan "model kurang akurat": precision 0,5 bisa
berarti semua kotaknya benar tetapi kelasnya dobel, bukan model buta.

### Fase B — Trial kendali robot (50 trial AI)

> Kalau laporan menuntut RMSE/success rate untuk baseline juga, jalankan loop
> yang sama dengan `--vision warna` ke folder log terpisah — lihat
> `PROSEDUR_PENGUJIAN.md` §11 (jangan pakai `data/uji/` supaya log AI aman).

Siapkan dulu kerangka 50 trial: urutan blok sesi diacak (seed tetap), jarak
awal S3 dibagi 1/2/3 m secara acak-berimbang, dan perintah `main.py` per kode
trial sudah dituliskan:

```bash
.venv/bin/python scripts/siapkan_trial.py
```

Menghasilkan `data/uji/hasil_trial.csv` (50 baris: trial, skenario, metode,
sukses, waktu_s, jarak_m, catatan — kolom sukses/waktu/catatan diisi manual)
dan `data/uji/urutan_trial.txt` (urutan blok + perintah siap-salin). Kalau
`hasil_trial.csv` sudah berisi data, berkas tidak ditimpa; pakai `--timpa`
untuk mengulang dari nol.

Sebelum tiap trial: lantai datar, lintasan bersih, jarak awal ditandai lakban,
botol penuh, baterai dicek, robot di titik start menghadap botol.

Satu trial = satu perintah, lalu tekan tombol:

```bash
.venv/bin/python main.py --log data/uji/S1-01.csv --seconds 60
```

1. Tekan PB1 (teh) atau PB2 (fanta) sesuai skenario.
2. Robot diam 2 detik (jeda awal `JEDA_AWAL_S`), lalu menyapu; tiap posisi
   berhenti 3 detik (`JEDA_PERIKSA_S`) memberi waktu deteksi.
3. Tunggu sampai state `SAMPAI` (berhenti sendiri) atau maksimum 60 detik.
4. Ctrl-C, pastikan CSV tersimpan.

Catat hasil manual di `data/uji/hasil_trial.csv`:

```
trial,skenario,metode,sukses,waktu_s,jarak_m,catatan
S1-01,S1,ai,1,18.4,,berhenti 21 cm
S1-02,S1,ai,0,60.0,,tidak menemukan botol
S3-01,S3,ai,1,15.0,2,jarak awal 2 m
```

`sukses` = 1 bila berhenti ≤ 25 cm dari botol yang benar tanpa menabrak.
Kode trial: `S1-01` … `S5-10` (50 berkas). Urutan ulangan diacak; trial gagal
**tetap disimpan**; salah prosedur diulang dengan kode yang sama; untuk S5
catat bila target tertukar.

Kolom `sukses`/`waktu_s` bisa diisi otomatis dari CSV log sebagai **draf**
(aturannya mengikuti jalur berhenti `main.py`; "nabrak/tidak" tetap harus
diverifikasi dengan rekaman):

```bash
.venv/bin/python scripts/isi_hasil_trial.py            # pratinjau
.venv/bin/python scripts/isi_hasil_trial.py --tulis    # simpan
```

Hitung metrik otomatis:

```bash
.venv/bin/python scripts/hitung_trial.py --dir data/uji \
  --hasil data/uji/hasil_trial.csv --out data/uji/tabel_kendali.csv
```

RMSE dihitung dari baris `state=DEKATI`: `sqrt(mean((cx-0.5)^2))`.

### Fase C — Data komputasi

Latency/FPS model (30 frame, frame pertama untuk pemanasan):

```bash
python3 - <<'PY'
import time, cv2, config as C
net = cv2.dnn.readNetFromONNX(C.YOLO_MODEL_PATH)
f = cv2.imread("data/uji/frame/S1/frame_0001.jpg")
blob = cv2.dnn.blobFromImage(f, 1/255.0, (C.YOLO_IMGSZ, C.YOLO_IMGSZ), swapRB=True)
net.setInput(blob); net.forward()
t = []
for _ in range(30):
    s = time.perf_counter(); net.setInput(blob); net.forward()
    t.append(time.perf_counter() - s)
t.sort(); print(f"median {t[15]*1000:.1f} ms, fps {30/sum(t):.2f}")
PY
```

CPU/RAM saat robot berjalan: `top -b -n 1 -p $(pgrep -f main.py)` di tengah
trial. Simpan ke `data/uji/komputasi.csv`; ulangi dengan `imgsz 640` sebagai
pembanding.

### Fase D — Analisis & arsip

Statistik (success rate + CI Wilson, RMSE mean/SD + CI bootstrap 95%, rincian
penyebab kegagalan, tabel deteksi) — menulis `ringkasan_statistik.md`:

```bash
.venv/bin/python scripts/statistik.py --dir $D
```

1. Deskriptif mean ± SD per sel (metode × skenario).
2. CI 95 %: bootstrap 10.000× untuk RMSE/latency; Wilson untuk success rate
   (n = 10 per sel).
3. Shapiro–Wilk; bila tidak normal → Mann–Whitney U (AI vs baseline) dan
   Wilcoxon antar skenario; laporkan effect size (rank-biserial/Cliff's delta).
4. Grafik (SVG, tanpa matplotlib): success rate + CI, boxplot RMSE per sesi,
   F1 AI vs baseline, jejak `cx` vs `t` satu trial (`--contoh S4-03`):

   ```bash
   .venv/bin/python scripts/grafik.py --dir $D
   ```

   Hasil di `$D/grafik/*.svg` — bisa dibuka di browser atau disisipkan ke Word.
5. Arsip: `tar czf uas_data_$(date +%F).tgz data/uji` (di Pi), atau tarik
   langsung ke laptop dengan `scripts/ambil_data.py` (lihat di bawah).

### Ambil data dari Pi ke laptop

Jalankan **di laptop** (bukan di Pi), dari folder repo hasil `git clone`. Cukup
Python 3 + `ssh` (Windows 10/11 sudah punya OpenSSH; tidak perlu rsync/scp):

```bash
python3 scripts/ambil_data.py --host raspberrypi.local --user pi
```

Windows: `py scripts\ambil_data.py --host raspberrypi.local --user pi`.
Ganti `pi` dengan user yang dibuat di Raspberry Pi Imager; kalau
`raspberrypi.local` tidak ketemu, pakai IP Pi (`hostname -I` di Pi).

Hasilnya selalu ke folder yang sama, `hasil_pi/data` — dijalankan ulang
akan menimpa berkas yang sama (data di Pi tidak dihapus):

```
hasil_pi/data/
├── uji/...             # salinan persis data/uji dari Pi (CSV --log, video, frame, ...)
├── journal.txt         # hanya kalau --log
└── ringkasan.txt       # jumlah berkas, ukuran, sha256 tiap berkas
```

| Opsi | Guna |
|---|---|
| `--log` | ikut ambil `journalctl` service robot (log 2000 baris terakhir) |
| `--juga foto/debug` | ikut ambil folder lain (relatif ke repo di Pi) |
| `--dir ~/robot-drink-tracking` | lokasi repo di Pi kalau beda |
| `--keluar hasil_pi/data` | folder tujuan di laptop |
| `--port 22`, `-i kunci` | SSH port / kunci khusus |

Pesan galat: `folder ... tidak ada di Pi` → cek `--dir`; `tidak ada data di
Pi` → belum ada trial yang direkam ke `data/uji/`; `SSH gagal` → cek host,
user, dan laptop satu jaringan dengan Pi. Simpan `ringkasan.txt` bersama data
laporan: sha256 di dalamnya membuktikan berkas tidak berubah sejak diambil.

### Rekap jumlah data & waktu

| Fase | Hasil | Perkiraan waktu |
|---|---|---|
| A | ±450 frame berlabel → 50 baris baseline + 50 baris AI | ±4 jam |
| B | 50 CSV `--log` + 50 baris `hasil_trial.csv` | ±2 jam |
| C | 2 set pengukuran (320 & 640) | ±20 menit |
| D | tabel + grafik + arsip | ±1 jam |

## Lampiran

### Kenapa lebar kotak tetap dipakai walau ada ultrasonik

Ultrasonik mengukur jarak ke **benda apa pun** di depan, bukan ke botol; kamera
tahu botol yang mana, tapi tidak tahu jaraknya. Keduanya dipakai bersama:
sensor menentukan jarak, kamera menentukan bahwa yang di depan itu benar botolnya
(`US_TENGAH`).

Lebar kotak tetap ada sebagai cadangan karena HC-SR04 bisa gagal: permukaan
plastik melengkung memantulkan pancaran ke samping, botol bisa lebih pendek dari
garis sensor, dan di laptop sensornya memang tidak ada. Perhitungannya memakai
geometri kamera biasa:

```
lebar_piksel = f × LEBAR_BOTOL / Z          (f = fokus dalam piksel, Z = jarak)
```

Jadi `w` berbanding terbalik dengan jarak: dua kali lebih dekat = kotak dua kali
lebih lebar. `W_BERHENTI` karena itu **adalah** jarak berhenti, hanya dinyatakan
dalam satuan `w` — Anda tidak perlu tahu `f`. Dengan botol ±6,5 cm dan webcam
±60°, `w` = 0,18 setara ±31 cm, sedikit lebih jauh dari ambang sensor 20 cm —
jadi kalau sensor bekerja, sensorlah yang menghentikan robot.

Ketelitiannya: galat jarak ≈ galat lebar. Kotak bergetar 10% berarti jarak meleset
10%; pada jarak berhenti 35 cm itu ±3,5 cm. Dua penjaga di `main.py`:

- lebar diratakan **median 3 deteksi terakhir** (`W_FILTER_N`), supaya satu frame
  yang kebetulan besar tidak membuat robot berhenti terlalu awal;
- kotak besar **tidak** menghentikan robot kalau sensor melapor jarak masih di
  atas `JARAK_MULAI_PELAN_CM` — sensor lebih dipercaya di jarak dekat;
- kotak yang **menyentuh tepi frame** dianggap terpotong. Lebarnya justru terukur
  lebih kecil dari aslinya, jadi kalau `w` sudah ≥ 80% `W_BERHENTI` robot langsung
  berhenti — tanpa ini ia akan terus maju menabrak botol yang memenuhi pandangan.

Batasnya: cara ini mengasumsikan lebar botol tetap. Botol teh dan fanta beda
bentuk, jadi pada jarak yang sama lebar kotaknya sedikit berbeda dan robot
berhenti di jarak yang sedikit berbeda pula. Setel `W_BERHENTI` dengan botol yang
**lebih ramping**: botol yang lebih gemuk akan berhenti sedikit lebih jauh, bukan
menabrak.

### Berkas

| Berkas | Isi |
|---|---|
| `config.py` | pin, ambang, gain, setelan model & gerak — semua angka di satu tempat |
| `main.py` | state machine + CLI (mode Pi / `--no-motor` / `--foto` / `--dry-run`) |
| `vision.py` | kamera, `YoloDetector`, `AsyncDetector`, `AlurDetector`, `FakeDetector` |
| `hardware.py` | 4 motor + 2 tombol + ultrasonik, dan versi palsunya |
| `models/teh_fanta.onnx` | YOLO11n, kelas `["fanta","teh"]`, input 320 |
| `scripts/install_pi.sh` | venv + OpenCV 5.x + cek + unit systemd |
| `scripts/potong_frame.py` | potong video sesi → frame .jpg interval tetap |
| `scripts/baseline_warna.py` | baseline deteksi warna (`kalibrasi` / `deteksi`) |
| `scripts/deteksi_yolo.py` | prediksi model ONNX per frame → CSV |
| `scripts/hitung_deteksi.py` | precision/recall/F1 per sesi dan per blok |
| `scripts/diagnosa_baseline.py` | diagnosa baseline: `cov` warna, luas kontur, aspek per kotak GT |
| `scripts/siapkan_trial.py` | Fase B: `hasil_trial.csv` 50 baris + `urutan_trial.txt` (blok acak, jarak S3 acak) |
| `scripts/isi_hasil_trial.py` | isi `sukses`/`waktu_s` hasil_trial.csv dari CSV log (draf, verifikasi manual) |
| `scripts/grafik.py` | grafik SVG Fase D (sukses+CI, boxplot RMSE, F1, cx vs t) |
| `scripts/statistik.py` | ringkasan Fase D: rate+CI Wilson, RMSE+CI bootstrap, penyebab gagal, tabel deteksi |
| `scripts/lihat_trial.py` | ringkas segmen state satu CSV log (untuk melihat kapan/kenapa berhenti) |
| `scripts/hitung_trial.py` | RMSE `cx`, waktu, success rate dari CSV trial |
| `scripts/label_otomatis.py` | draf label YOLO dari model + daftar frame yang perlu diperiksa |
| `scripts/cek_label.py` | validasi label hasil koreksi: format, kelas, koordinat, kotak dobel |
| `scripts/ambil_data.py` | (di laptop) tarik `data/uji` dari Pi lewat SSH + sha256 |
| `PROSEDUR_PENGUJIAN.md` | langkah pengambilan data sesuai ketentuan UAS |
| `tests/` | 74 unit test + `uji_integrasi_dunia.py` (loop tertutup) + `sim_perilaku.py` (simulasi latensi deteksi) |

Tes dijalankan setelah mengubah kode:

```bash
.venv/bin/python -m unittest discover -s tests
.venv/bin/python tests/uji_integrasi_dunia.py
```

### Kalau bermasalah

- **Deteksi selalu kosong** — `.venv/bin/python -c "import cv2;print(cv2.__version__)"`
  harus 5.x. Kalau 4.x, jalankan ulang `bash scripts/install_pi.sh`.
- **`kamera N tidak bisa dibuka`** — cek `ls /dev/video*`; di laptop coba `--kamera 1`.
- **`w=` tidak pernah mencapai `W_BERHENTI`** — kotak terpotong tepi frame: kamera
  terlalu menunduk.
- **`ultrasonik=tidak ada pantulan` terus** — cek pembagi tegangan ECHO (1 kΩ/2 kΩ),
  VCC harus 5 V (bukan 3,3 V, kecuali tipe HC-SR04P), dan sensor menghadap lurus
  ke depan. Robot tetap jalan memakai lebar kotak.
- **Robot berhenti terlalu jauh / terlalu dekat** — ukur dengan penggaris lalu set
  `JARAK_BERHENTI_CM`. Di bawah 3 cm HC-SR04 tidak andal; jangan set di bawah itu.
- **Robot berhenti dengan "rintangan ... di depan"** — ada benda lain lebih dekat
  dari botol, atau sensor memantul dari lantai (sensor menunduk / terlalu rendah).
- **Berhenti mendadak di tengah ruangan** — pancaran sensor menangkap kaki meja
  atau dinding samping; naikkan sensor dan pastikan menghadap lurus.
- **Robot berhenti-maju berulang** — deteksi sering putus; naikkan `GRACE_HILANG_S`
  atau turunkan `CONF_MIN`.
- **Robot berputar terus, botol tidak pernah terdeteksi** — putaran lebih cepat
  dari deteksi. Naikkan `JEDA_PERIKSA_S` (mis. 4–5) dan/atau turunkan
  `SPEED_PUTAR` ke 0,30; setelah `SPEED_PUTAR` diubah, ukur ulang
  `DERAJAT_PER_DETIK` (bagian 6c). Kalau tetap kosong, cek `--debug foto/debug`:
  botol terlihat tapi tidak ada kotak → cahaya/label/`CONF_MIN`, bukan kecepatan.
- **Setelah tombol ditekan robot langsung berputar** — `JEDA_AWAL_S` membuatnya
  diam 2 s dulu; kalau masih kurang, naikkan.
- **`no pin factory found`** — `ls /dev/gpiochip*` harus ada; pastikan
  `python3-lgpio` terpasang, lalu reboot.
- **Robot tidak bergerak walau duty 0,4** — deadband motor atau baterai drop; ukur
  tegangan VM saat motor jalan.
- **Robot menarik ke satu sisi** — diameter roda tidak sama atau satu motor lebih
  lemah; tukar posisi roda kiri/kanan untuk memastikan.
- **Belok tersendat / roda berdecit** — wajar pada 4WD (roda menyeret); naikkan
  `SPEED_PUTAR`.
- **Kamera 5 FPS / gelap** — mode MJPG belum berlaku; cek baris kamera pada
  keluaran installer.

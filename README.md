# Robot Drink Tracking

Robot 4WD pengantar minuman: tekan tombol, robot memutar badan mencari botol yang
diminta, mendekatinya, lalu berhenti di depannya.

- **PB1 → teh**, **PB2 → fanta** — saklar **latching** (tekan-kunci): ON = cari
  botol itu, OFF = berhenti.
- Botol dikenali model **YOLO11n** hasil latih sendiri (`models/teh_fanta.onnx`,
  input 320, sudah ada di repo), dijalankan dengan `cv2.dnn`.
- Perangkat: Raspberry Pi 3B+, Raspberry Pi OS 32-bit (Trixie), webcam USB,
  2× MX1508, 4 motor DC gearbox.

```
IDLE ──PB1/PB2──▶ CARI (putar 30°, diam, periksa, ulangi) ──target stabil──▶ DEKATI
DEKATI ──botol cukup besar──▶ SAMPAI (stop) ──▶ IDLE
DEKATI ──target hilang > 1 s──▶ CARI
CARI   ──20 s tanpa target──▶ GAGAL ──▶ IDLE
DEKATI ──30 s tak pernah sampai──▶ GAGAL ──▶ IDLE
saklar dimatikan (OFF) saat bergerak ──▶ berhenti seketika
saklar lain dinyalakan saat bergerak ──▶ ganti target, mulai cari lagi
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
berkotak), `--seconds N` (berhenti sendiri), `--diam` (log hanya perpindahan state).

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
| Push button latching | 2 | tekan-kunci (self-lock), 2 kaki, tidak perlu modul |
| Bodi | 1 | akrilik/3D print; kamera dipasang tetap di depan bodi |

Yang **tidak** dibutuhkan: roda bebas/castor, sensor jarak, layar, keyboard. Karena keempat roda digerakkan (skid-steer), bodi tidak butuh titik
tumpu ketiga — castor hanya dipakai pada robot 2WD. Robot sepenuhnya dikendalikan
dua tombol, dan jarak ditebak dari ukuran kotak deteksi.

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

### Cara pakai saklar latching

| Aksi | Hasil |
|---|---|
| Saklar teh **ON** | robot mencari teh lalu mendekat |
| Saklar teh **OFF** saat robot bergerak | robot berhenti seketika |
| Robot sudah sampai | robot diam; saklar teh masih ON — **matikan dulu**, nyalakan lagi untuk pesanan berikutnya |
| Saklar fanta ON saat teh masih ON | target pindah ke fanta |
| Fanta lalu OFF, teh masih ON | target kembali ke teh |
| Saklar sudah ON saat Pi menyala | **diabaikan** (robot tidak jalan sendiri setelah boot); log mencetak `!! saklar ... sudah ON` |

Kalau nanti diganti tombol tekan-lepas biasa (momentary), ubah
`PB_LATCHING = False` di `config.py`: tekan = mulai, tekan tombol yang sama lagi
= berhenti.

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

Kedua saklar (tanpa menggerakkan motor) — PB1 ON harus mencetak `teh`, OFF
mencetak `teh_lepas`; PB2 sama dengan `fanta`:

```bash
.venv/bin/python -c "import hardware;hw=hardware.make();print('ON/OFF-kan saklar (Ctrl-C keluar)');[print('  ->',hw.read_button()) or __import__('time').sleep(0.1) for _ in iter(int,1)]"
```

## 5. Uji deteksi tanpa motor

```bash
.venv/bin/python main.py --no-motor --tombol-uji teh --debug foto/debug
```

Taruh botol di depan robot, biarkan 10–20 detik, Ctrl-C, lalu cek `foto/debug/`:
kotak harus menempel pada botol dengan label yang benar. Angka `w=` di log adalah
lebar kotak (0..1) — ukuran jarak yang dipakai untuk berhenti.

## 6. Kalibrasi empat angka di lantai

Semua angka ada di `config.py`. Nilai bawaan adalah titik awal, bukan hasil ukur.

**a. `SPEED_MIN` (0,35)** — duty terendah yang masih memutar roda dari diam.
Naikkan 0,05 tiap percobaan sampai robot bergerak mulus tanpa bergetar.
Motor TT + 2S biasanya 0,30–0,40.

**b. `W_BERHENTI` (0,18) dan `W_MULAI_PELAN` (0,11)** — jarak berhenti.
Angka awal diambil dari dataset: botol berdiri ±4,8× lebih tinggi dari lebarnya,
jadi saat `w` = 0,18 botol sudah mengisi ±90% tinggi frame.
Letakkan botol pada jarak yang Anda inginkan (mis. 35 cm dari kamera), jalankan
`.venv/bin/python main.py --debug foto/debug`, baca `w=` saat kotak menempel di botol, lalu
set `W_BERHENTI` ke angka itu dan `W_MULAI_PELAN` ≈ 0,6 × `W_BERHENTI`.

**c. `DERAJAT_PER_DETIK` (90)** — kecepatan putar sebenarnya. Jalankan mode cari,
hitung berapa detik robot berputar sampai 360° (12 langkah × 30°), lalu
`DERAJAT_PER_DETIK = 360 / detik`. Menyapu lebih cepat dari ±45°/s membuat botol
terlewat di antara dua deteksi yang berjarak ±1 s.

**d. `KP_BELOK` (0,85)** — koreksi belok. Terlalu besar: robot mengayun
kiri-kanan. Terlalu kecil: botol keluar frame sebelum sempat dikoreksi.

Setelah empat angka ini benar, robot sudah memenuhi konsep: tekan tombol,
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

Nyalakan saklar PB1/PB2 di robot; matikan untuk berhenti. Ctrl-C menghentikan
program dan motor.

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

## Lampiran

### Kenapa jarak dari lebar kotak

Tidak ada sensor jarak di proyek ini. Lebar kotak deteksi cukup karena geometri
kamera biasa:

```
lebar_piksel = f × LEBAR_BOTOL / Z          (f = fokus dalam piksel, Z = jarak)
```

Jadi `w` berbanding terbalik dengan jarak: dua kali lebih dekat = kotak dua kali
lebih lebar. `W_BERHENTI` karena itu **adalah** jarak berhenti, hanya dinyatakan
dalam satuan `w` — Anda tidak perlu tahu `f`.

Ketelitiannya: galat jarak ≈ galat lebar. Kotak bergetar 10% berarti jarak meleset
10%; pada jarak berhenti 35 cm itu ±3,5 cm. Dua penjaga di `main.py`:

- lebar diratakan **median 3 deteksi terakhir** (`W_FILTER_N`), supaya satu frame
  yang kebetulan besar tidak membuat robot berhenti terlalu awal;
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
| `hardware.py` | 4 motor + 2 tombol, dan versi palsunya |
| `models/teh_fanta.onnx` | YOLO11n, kelas `["fanta","teh"]`, input 320 |
| `scripts/install_pi.sh` | venv + OpenCV 5.x + cek + unit systemd |
| `tests/` | 65 unit test + `uji_integrasi_dunia.py` (loop tertutup sintetis) |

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
- **Robot berhenti-maju berulang** — deteksi sering putus; naikkan `GRACE_HILANG_S`
  atau turunkan `CONF_MIN`.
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

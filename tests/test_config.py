"""Tes kewarasan konfigurasi: pin bentrok, ambang terbalik, rentang HSV salah.

Kesalahan di sini paling mahal: pin bentrok baru ketahuan setelah kabel disolder,
ambang terbalik membuat robot never berhenti atau langsung berhenti.
"""

import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config as C


def semua_pin():
    return {
        "kiri depan maju": C.PIN_MOTOR_KIRI_DEPAN_MAJU,
        "kiri depan mundur": C.PIN_MOTOR_KIRI_DEPAN_MUNDUR,
        "kiri belakang maju": C.PIN_MOTOR_KIRI_BELAKANG_MAJU,
        "kiri belakang mundur": C.PIN_MOTOR_KIRI_BELAKANG_MUNDUR,
        "kanan depan maju": C.PIN_MOTOR_KANAN_DEPAN_MAJU,
        "kanan depan mundur": C.PIN_MOTOR_KANAN_DEPAN_MUNDUR,
        "kanan belakang maju": C.PIN_MOTOR_KANAN_BELAKANG_MAJU,
        "kanan belakang mundur": C.PIN_MOTOR_KANAN_BELAKANG_MUNDUR,
        "pb teh": C.PIN_PB_TEH,
        "pb fanta": C.PIN_PB_FANTA,
        "ultrasonik trig": C.PIN_US_TRIG,
        "ultrasonik echo": C.PIN_US_ECHO,
    }


class TesPin(unittest.TestCase):
    def test_tidak_ada_pin_dipakai_dua_kali(self):
        hitung = Counter(semua_pin().values())
        bentrok = {pin: n for pin, n in hitung.items() if n > 1}
        self.assertEqual(bentrok, {}, f"pin bentrok: {bentrok}")

    def test_pin_dalam_rentang_bcm_yang_ada(self):
        for nama, pin in semua_pin().items():
            self.assertTrue(0 <= pin <= 27, f"{nama} di GPIO{pin} tidak ada di header")

    def test_pin_sisa_tidak_dipakai(self):
        # setelah peta pin v2 (driver 5/6/13/19 + 20/21/16/26, PB 27/17),
        # ultrasonik 23/24, yang tersisa bebas: 12, 18, 22, 25
        terpakai = set(semua_pin().values())
        for pin in (12, 18, 22, 25):
            self.assertNotIn(pin, terpakai, f"GPIO{pin} mestinya kosong")

    def test_peta_pin_sesuai_kabel(self):
        # kabel yang sudah terpasang di robot; ubah tes ini HANYA bila kabel dipindah
        self.assertEqual(
            [C.PIN_MOTOR_KIRI_DEPAN_MAJU, C.PIN_MOTOR_KIRI_DEPAN_MUNDUR,
             C.PIN_MOTOR_KIRI_BELAKANG_MAJU, C.PIN_MOTOR_KIRI_BELAKANG_MUNDUR],
            [5, 6, 13, 19], "driver 1 IN1..IN4")
        self.assertEqual(
            [C.PIN_MOTOR_KANAN_DEPAN_MAJU, C.PIN_MOTOR_KANAN_DEPAN_MUNDUR,
             C.PIN_MOTOR_KANAN_BELAKANG_MAJU, C.PIN_MOTOR_KANAN_BELAKANG_MUNDUR],
            [20, 21, 16, 26], "driver 2 IN1..IN4")
        self.assertEqual((C.PIN_PB_TEH, C.PIN_PB_FANTA), (27, 17), "PB1, PB2")
        self.assertEqual((C.PIN_US_TRIG, C.PIN_US_ECHO), (23, 24), "TRIG, ECHO")

    def test_pin_i2c_dan_uart_tidak_dipakai(self):
        # 0/1 = ID_SD/ID_SC (EEPROM), 14/15 = UART serial konsol
        terpakai = set(semua_pin().values())
        self.assertFalse(terpakai & {0, 1, 14, 15}, "jangan pakai pin khusus ini")


class TesPenggerak(unittest.TestCase):
    def test_empat_roda_tiap_motor_kanal_sendiri(self):
        # 4 motor butuh 8 pin: tidak ada yang diparalel
        motor = [k for k in semua_pin() if k.startswith(("kiri", "kanan"))]
        self.assertEqual(len(motor), 8, motor)

    def test_lapisan_hardware_mendrive_empat_motor(self):
        import inspect
        import hardware
        kode = inspect.getsource(hardware.Hardware.drive)
        for roda in ("kiri_depan", "kiri_belakang", "kanan_depan", "kanan_belakang"):
            self.assertIn(roda, kode)


class TesAmbang(unittest.TestCase):
    def test_kecepatan_berurutan(self):
        self.assertGreater(C.SPEED_MIN, 0)
        self.assertLess(C.SPEED_MIN, C.SPEED_MAJU)
        self.assertLessEqual(C.SPEED_MAJU, 1.0)
        self.assertLessEqual(C.SPEED_PUTAR, 1.0)

    def test_ambang_jarak_berurutan(self):
        self.assertLess(C.W_MULAI_PELAN, C.W_BERHENTI)
        self.assertLessEqual(C.W_BERHENTI, 1.0)

    def test_ambang_ultrasonik_berurutan(self):
        # HC-SR04 tidak andal di bawah ±3 cm
        self.assertGreaterEqual(C.JARAK_BERHENTI_CM, 3)
        self.assertLess(C.JARAK_BERHENTI_CM, C.JARAK_MULAI_PELAN_CM)
        self.assertLess(C.JARAK_MULAI_PELAN_CM, C.US_JARAK_MAKS_CM)
        self.assertTrue(0 < C.US_TENGAH < 0.5)

    def test_waktu_positif(self):
        for nama in ("TIMEOUT_CARI_S", "TIMEOUT_DEKATI_S", "GRACE_HILANG_S",
                     "JEDA_PERIKSA_S", "MIN_PUTAR_S", "PAUSE_SAMPAI_S"):
            self.assertGreater(getattr(C, nama), 0, nama)

    def test_satu_putaran_penuh(self):
        self.assertAlmostEqual(C.LANGKAH_PER_ARAH * C.SUDUT_LANGKAH, 360)


class TesJalurVisi(unittest.TestCase):
    def test_backend_dikenal(self):
        self.assertEqual(C.VISION_BACKEND, "yolo")

    def test_dua_kelas_sesuai_urutan_training(self):
        self.assertEqual(C.YOLO_KELAS, ["fanta", "teh"])

    def test_input_model_masuk_akal(self):
        self.assertIn(C.YOLO_IMGSZ, (320, 416, 640))
        self.assertLessEqual(C.YOLO_IMGSZ, 640)

    def test_ambang_keyakinan_wajar(self):
        self.assertGreater(C.CONF_MIN, 0.0)
        self.assertLess(C.CONF_MIN, 1.0)
        self.assertGreater(C.YOLO_NMS, 0.0)
        self.assertLess(C.YOLO_NMS, 1.0)

    def test_batas_hasil_basi_wajar(self):
        # deteksi lama tidak boleh dipercaya selamanya (YOLO ~1 s/frame)
        self.assertGreater(C.ASYNC_BASI_S, C.ASYNC_BASI_S * 0.0)
        self.assertLess(C.ASYNC_BASI_S, 10.0)


if __name__ == "__main__":
    unittest.main()

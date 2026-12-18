"""Tes scripts/_interp.py: pencarian interpreter .venv (Pi & laptop)."""
import sys
import tempfile
import unittest
from pathlib import Path

AKAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AKAR / "scripts"))

import _interp  # noqa: E402


class TesInterp(unittest.TestCase):
    def test_kandidat_mencakup_linux_dan_windows(self):
        akar = Path(tempfile.gettempdir()) / "repo_uji"
        calon = [p.as_posix() for p in _interp.calon_venv(akar)]
        self.assertIn((akar / ".venv/bin/python").as_posix(), calon)
        self.assertIn((akar / ".venv/Scripts/python.exe").as_posix(), calon)

    def test_venv_linux_dicari_dulu(self):
        calon = _interp.calon_venv(Path("/r"))
        self.assertEqual(calon[0], Path("/r/.venv/bin/python"))

    def test_pi_tidak_dipasang_otomatis(self):
        self.assertIn("armv7l", _interp.PINDAI)


if __name__ == "__main__":
    unittest.main()

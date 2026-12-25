"""Corte pelo rosto: a conta da posição, sem precisar do OpenCV."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bot"))
import rosto  # noqa: E402

FEED, MARCA = (1080, 880), rosto.MARCA["feed"]
AREAS = {"feed": FEED, "story": (1080, 960), "quadrado": (1080, 1080)}


class Rosto(unittest.TestCase):
    def test_rosto_no_canto_entra_inteiro(self):
        tam, r = (3000, 1200), [(2600, 300, 300, 380)]
        self.assertGreater(rosto.medir(r, tam, FEED, MARCA, (.5, .5))[0], .9)
        pos = rosto.sugerir(r, tam, FEED, MARCA)
        self.assertEqual(rosto.medir(r, tam, FEED, MARCA, pos), (0, 0))

    def test_foge_da_marca(self):
        tam, r = (1200, 2400), [(300, 500, 300, 380)]
        self.assertEqual(rosto.medir(r, tam, FEED, MARCA, rosto.sugerir(r, tam, FEED, MARCA))[1], 0)

    def test_dois_rostos_cabem_juntos(self):
        tam, r = (2600, 1200), [(200, 300, 260, 330), (1100, 320, 260, 330)]
        self.assertEqual(rosto.medir(r, tam, FEED, MARCA, rosto.sugerir(r, tam, FEED, MARCA))[0], 0)

    def test_avisa_quando_a_posicao_pedida_corta(self):
        im = Image.new("RGB", (3000, 1200))
        with patch.object(rosto, "achar", lambda im: [(2600, 300, 300, 380)]):
            a = rosto.avaliar(im, AREAS, (0.0, 0.5))
            self.assertIn("feed: rosto cortado", a["avisos"][0])
            self.assertEqual(rosto.avaliar(im, AREAS)["avisos"], [])
        with patch.object(rosto, "achar", lambda im: []):
            self.assertEqual(rosto.avaliar(im, AREAS), {})

    def test_sem_opencv_nao_quebra(self):
        with patch.dict(sys.modules, {"cv2": None}):
            self.assertEqual(rosto.achar(Image.new("RGB", (50, 50))), [])


if __name__ == "__main__":
    unittest.main()

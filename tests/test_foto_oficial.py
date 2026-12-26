"""Busca de foto oficial com páginas de mentira, no formato visto em 25/12/2026. Sem rede."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bot"))
import foto_oficial as fo  # noqa: E402
import sondar  # noqa: E402

PAG = "https://www.flickr.com/photos/agenciasenado/557/"
ITEM = {"title": "Sessão do Congresso", "link": PAG, "date_taken": "2026-12-23T13:29:14-08:00", "tags": "brasil",
        "description": "&lt;p&gt;Presidente do Senado, Davi Alcolumbre.&lt;br /&gt;Foto: Carolina Curi/Agência Senado&lt;/p&gt;"}
HTML = ('<a href="https://creativecommons.org/licenses/by-sa/4.0/deed.en">Some rights reserved</a>'
        '<meta content="https://live.staticflickr.com/65535/557_aaa1_b.jpg">'
        '{"displayUrl":"\\/\\/live.staticflickr.com\\/65535\\/557_bbb2_k.jpg"} live.staticflickr.com/65535/999_ccc3_o.jpg')
GALERIA = ('<h3>Plenário – Sessão Deliberativa</h3><img src="/internet/bancoimagem/banco/2026/12/img20261221142330725PEQ.jpg" alt="Votação. Dep. Erika Kokay (PT-DF)">'
           '<img src="/logo.png" alt="Erika Kokay">')


def pegar(u):
    if "gne" in u:
        senado = "49143546" in u and "tags=" not in u
        return SimpleNamespace(text=json.dumps({"items": [ITEM] if senado else []}))
    return SimpleNamespace(text=GALERIA if "camara" in u else HTML)


class FotoOficial(unittest.TestCase):
    def test_senado_com_credito_licenca_e_tamanho_grande(self):
        fotos, erros, resumo = fo.buscar("Davi Alcolumbre", pegar)
        self.assertEqual(erros, [])
        self.assertEqual(resumo["Agência Senado"], {"vistas": 1, "combinam": 1})
        self.assertEqual(resumo["Banco de Imagens da Câmara"], {"vistas": 1, "combinam": 0})
        self.assertEqual(len(fotos), 1)
        self.assertEqual(fotos[0]["credito"], "Foto: Carolina Curi/Agência Senado (CC BY-SA 4.0)")
        self.assertEqual(fotos[0]["urls"], ["https://live.staticflickr.com/65535/557_bbb2_k.jpg"])

    def test_camara_usa_o_arquivo_grande(self):
        f = fo.buscar("Erika Kokay", pegar)[0][0]
        self.assertEqual(f["urls"][0], "https://www.camara.leg.br/internet/bancoimagem/banco/2026/12/img20261221142330725.jpg")
        self.assertEqual(f["feita_em"], "2026-12-21")

    def test_camara_acha_pelo_evento(self):
        self.assertEqual(fo.buscar("plenário", pegar)[0][0]["legenda"][:8], "Plenário")

    def test_conta_a_que_caiu_por_licenca(self):
        fechada = lambda u: SimpleNamespace(text="All rights reserved") if u == PAG else pegar(u)  # noqa: E731
        fotos, _, resumo = fo.buscar("Davi Alcolumbre", fechada)
        self.assertEqual((fotos, resumo["Agência Senado"]["sem licença livre"]), ([], 1))

    def test_nome_parecido_nao_serve(self):
        self.assertEqual(fo.buscar("Davi Souza", pegar)[0], [])
        self.assertFalse(fo.combina("Ana", "Mariana Lima"))
        self.assertFalse(fo.combina("", "qualquer"))

    def test_licenca(self):
        def link(e):
            return f'<a title="x" href="{e}" rel="license">Some rights reserved</a>'
        todas = '{"url":"https://creativecommons.org/licenses/by-nc-nd/2.0/"},{"url":"https://creativecommons.org/licenses/by-nd/4.0/"}'
        for texto, espera in ((link("https://creativecommons.org/licenses/by/2.0/"), "CC BY 2.0"),
                              (link("https://creativecommons.org/licenses/by-sa/4.0/deed.en") + todas, "CC BY-SA 4.0"),
                              (link("https://creativecommons.org/licenses/by-nd/2.0/"), None),
                              (link("https://creativecommons.org/licenses/by-nc-sa/2.0/"), None),
                              (link("https://creativecommons.org/publicdomain/mark/1.0/"), "domínio público"),
                              (link("https://creativecommons.org/licenses/by/2.0/") + link("https://creativecommons.org/licenses/by-nd/2.0/"), None),
                              ('{"license":12}' + todas, "CC BY-SA 4.0"), ('{"license":"6"}', None), ('{"license":4},{"license":6}', None),
                              (todas, None), ("All rights reserved", None)):
            self.assertEqual(fo.licenca(texto), espera, texto)

    def test_fonte_fora_do_ar_nao_derruba_as_outras(self):
        def cai(u):
            if "flickr" in u:
                raise TimeoutError
            return pegar(u)
        fotos, erros, _ = fo.buscar("Erika Kokay", cai)
        self.assertEqual((len(fotos), len(erros)), (1, 3))

    def test_autor_gravado_no_arquivo(self):
        im = Image.new("RGB", (10, 10))
        ex = Image.Exif()
        ex[315] = "Bruno Spada/Camara dos Deputados"
        b = io.BytesIO()
        im.save(b, "JPEG", exif=ex)
        self.assertEqual(fo.autor_no_arquivo(Image.open(b)), "Bruno Spada")
        utf8 = SimpleNamespace(getexif=lambda: {315: "Kayo Magalhães".encode().decode("latin-1")})
        self.assertEqual(fo.autor_no_arquivo(utf8), "Kayo Magalhães")
        self.assertEqual(fo.autor_no_arquivo(im), "")

    def test_sondar_grava_credito_e_poe_a_oficial_primeiro(self):
        def medir(url, referer):
            if "bbb2" in url:
                return {"url": url, "largura": 2048, "altura": 1365, "bytes": 1, "_im": Image.new("RGB", (2048, 1365))}
            if "jornal" in url:
                return {"url": url, "largura": 4000, "altura": 3000, "bytes": 1, "_im": Image.new("RGB", (4000, 3000))}
            return None

        def get(u, **k):
            r = SimpleNamespace(headers={"content-type": "image/jpeg" if "jornal" in u else "text/html"}, raise_for_status=lambda: None)
            r.text = "" if "jornal" in u else pegar(u).text
            return r
        with tempfile.TemporaryDirectory() as d, patch.object(sondar, "medir", medir), \
                patch.object(sondar.requests, "get", get), contextlib.redirect_stdout(io.StringIO()):
            p = Path(d)
            (p / "sondar.json").write_text(json.dumps(
                {"status": "sondar", "oficial": "Davi Alcolumbre", "urls": ["https://jornal.example/foto.jpg"]}))
            sondar.sondar(p)
            c = json.loads((p / "fotos.json").read_text())["candidatas"]
        self.assertEqual([x["origem"] for x in c], ["oficial", "direta"])
        self.assertEqual(c[0]["licenca"], "CC BY-SA 4.0")
        self.assertNotIn("urls", c[0])


if __name__ == "__main__":
    unittest.main()

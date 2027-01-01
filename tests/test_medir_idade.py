"""Medida por idade com a API de mentira: sem token, sem rede, sem tocar no registro real."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bot"))
import medir_idade as m  # noqa: E402

AGORA = datetime(2026, 12, 25, 18, 0, tzinfo=timezone.utc)


def post(i, horas, formato="reels"):
    return {"id": i, "media_id": f"m-{i}", "formato": formato, "editoria": "politica",
            "quando": (AGORA - timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M:%SZ")}


class Relogio(datetime):
    @classmethod
    def now(cls, tz=None):
        return AGORA


class MedidaPorIdade(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)
        (self.r / "registro").mkdir()
        self.falha = {}
        self.pedidos = []
        for alvo, nome, valor in ((m, "RAIZ", self.r), (m, "SAIDA", self.r / "registro/metricas.jsonl"),
                                  (m, "CONTA", self.r / "registro/conta.jsonl"), (m, "REGISTRO", self.r / "registro/posts.jsonl"),
                                  (m, "chamar", self.api), (m, "datetime", Relogio)):
            x = patch.object(alvo, nome, valor)
            x.start()
            self.addCleanup(x.stop)

    def api(self, metodo, caminho, **k):
        self.pedidos.append((caminho, k["metric"]))
        if k["metric"] in self.falha:
            raise m.ErroAPI(self.falha[k["metric"]])
        if k.get("breakdown"):
            return {"data": [{"total_value": {"value": 10, "breakdowns": [{"results": [
                {"dimension_values": ["FOLLOWER"], "value": 3}, {"dimension_values": ["NON_FOLLOWER"], "value": 7}]}]}}]}
        return {"data": [{"values": [{"value": 5}]}]}

    def grava(self, posts):
        (self.r / "registro/posts.jsonl").write_text("\n".join(map(json.dumps, posts)), encoding="utf-8")

    def linhas(self, nome="metricas"):
        return m.ler_linhas(self.r / f"registro/{nome}.jsonl")

    def test_so_mede_na_idade_certa_e_uma_vez(self):
        self.grava([post("novo", 5), post("dia", 25), post("meio", 50), post("tres", 73), post("velho", 200)])
        m.main()
        m.main()
        self.assertEqual([(x["id"], x["idade_h"]) for x in self.linhas()], [("dia", 24), ("tres", 72)])

    def test_metrica_que_falha_nao_derruba_as_outras(self):
        self.falha = {"reels_skip_rate": "100/0: métrica indisponível"}
        self.grava([post("a", 72.5)])
        m.main()
        l = self.linhas()[0]
        self.assertEqual((l["reach"], l["reposts"]), (5, 5))
        self.assertIn("reels_skip_rate", l["erros"])

    def test_api_fora_nao_grava_e_tenta_depois(self):
        self.falha = {k: "fora do ar" for k in m.METRICAS + m.SO_REELS}
        self.grava([post("a", 24.5)])
        m.main()
        self.assertEqual(self.linhas(), [])
        self.falha = {}
        m.main()
        self.assertEqual(len(self.linhas()), 1)

    def test_feed_nao_pede_metrica_de_reels(self):
        self.grava([post("a", 24.5, "feed")])
        m.main()
        self.assertNotIn("reels_skip_rate", [x for _, x in self.pedidos])

    def test_lado_do_experimento_vai_junto(self):
        self.grava([post("a", 24.5)])
        (self.r / "fila/a").mkdir(parents=True)
        (self.r / "fila/a/post.json").write_text(json.dumps({"experimento": {"id": "t1", "lado": "b"}, "tipo_conteudo": "placar"}))
        m.main()
        self.assertEqual((self.linhas()[0]["experimento"]["lado"], self.linhas()[0]["tipo_conteudo"]), ("b", "placar"))

    def test_conta_uma_linha_por_dia_de_ontem(self):
        self.grava([])
        m.main()
        m.main()
        c = self.linhas("conta")
        self.assertEqual((len(c), c[0]["dia"], c[0]["reach"]), (1, "2026-12-24", {"total": 10, "follower": 3, "non_follower": 7}))


if __name__ == "__main__":
    unittest.main()

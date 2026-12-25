"""DIEESE, IBGE e Banco Central com respostas no formato visto em 25/12/2026. Sem rede."""
import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bot"))
import dados_bolso as db  # noqa: E402

TABELA = ("<table><tr><th>Período</th><th>Salário mínimo nominal</th><th>Salário mínimo necessário</th></tr><tr><td>2026</td></tr>"
          "<tr><td>Novembro</td><td>R$ 1.621,00</td><td>R$ 8.556,34</td></tr>"
          "<tr><td>Outubro</td><td>R$ 1.621,00</td><td>R$ 7.992,47</td></tr><tr><td>2025</td></tr></table>")


def resposta(texto="", dados=None):
    return SimpleNamespace(text=texto, apparent_encoding="utf-8", json=lambda: dados)


class Dados(unittest.TestCase):
    def test_dieese(self):
        d = db.do_dieese(lambda u: resposta(TABELA))["minimo_necessario"]
        self.assertEqual((d["valor"], d["periodo"], d["anterior"], d["vezes_o_minimo"]), (8556.34, "novembro de 2026", 7992.47, 5.28))

    def test_dieese_mudou_de_formato(self):
        for ruim in ("<p>em manutenção</p>", TABELA.replace("8.556,34", "85,34")):
            with self.assertRaises(ValueError):
                db.do_dieese(lambda u: resposta(ruim))

    def test_ibge_e_bc(self):
        d = db.do_ibge(lambda u: resposta(dados=[{"resultados": [{"series": [{"serie": {"202609": "5.2", "202610": "5.1"}}]}]}]))
        self.assertEqual((d["desemprego"]["valor"], d["desemprego"]["periodo"]), (5.1, "trimestre encerrado em outubro de 2026"))
        b = db.do_bc(lambda u: resposta(dados=[{"data": "01/10/2026", "valor": "1.2"}, {"data": "01/11/2026", "valor": "2.5"}]))
        self.assertEqual((b["ipca_mes"]["periodo"], b["selic"]["periodo"]), ("novembro de 2026", "em vigor"))
        with self.assertRaises(ValueError):
            db.do_bc(lambda u: resposta(dados=[{"data": "01/11/2026", "valor": "250"}]))

    def test_so_e_novo_quando_muda(self):
        def n(valor, periodo):
            return {"x": db.item("X", valor, "%", periodo, "f", "l")}
        d = db.juntar({}, n(1, "a"), "T1")
        self.assertEqual(d["x"]["novo_desde"], "")
        d = db.juntar(d, n(1, "a"), "T2")
        self.assertEqual(d["x"]["novo_desde"], "")
        d = db.juntar(d, n(2, "b"), "T3")
        self.assertEqual(d["x"]["novo_desde"], "T3")
        self.assertEqual(db.juntar(d, {}, "T4")["x"]["novo_desde"], "T3")

    def test_numero_em_portugues(self):
        from rodada_curta import em_portugues
        self.assertEqual([em_portugues(8556.34, "R$"), em_portugues(5.1, "%"), em_portugues(None, "%")],
                         ["R$ 8.556,34", "5,1%", "sem registro"])

    def test_agenda(self):
        d = {"items": [{"titulo": "PNAD", "data_divulgacao": "30/12/2026 12:00:00"}, {"titulo": "Leite", "data_divulgacao": "23/03/2027 12:00:00"}]}
        self.assertEqual(db.agenda(date(2026, 12, 25), lambda u: resposta(dados=d)), [{"dia": "2026-12-30", "o_que": "PNAD"}])


if __name__ == "__main__":
    unittest.main()

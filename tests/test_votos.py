"""Votações nominais, com respostas no formato real da Câmara e do Senado. Sem rede."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bot"))
import votos as vt  # noqa: E402


def dep(nome, partido, voto):
    return {"tipoVoto": voto, "deputado_": {"id": 1, "nome": nome, "siglaPartido": partido, "siglaUf": "SP"}}


def camara(url, params=None):
    if url.endswith("/votacoes"):
        if params["dataInicio"][:4] == "2027":
            return {"dados": []}
        return {"dados": [
            {"id": "1-2", "siglaOrgao": "PLEN", "data": "2026-12-30", "descricao": "Aprovada. Sim: 2; Não: 1; Total: 3."},
            {"id": "1-3", "siglaOrgao": "PLEN", "data": "2026-12-30", "descricao": "Aprovado o requerimento."},
            {"id": "1-4", "siglaOrgao": "CCJC", "data": "2026-12-30", "descricao": "Aprovada. Sim: 2; Não: 1."}]}
    if url.endswith("/votos"):
        return {"dados": [dep("A", "PT", "Sim"), dep("B", "PL", "Não"), dep("C", "PL", "Sim"), dep("D", "PL", "Artigo 17")]}
    return {"dados": {"descUltimaAberturaVotacao": "Votação da emenda.",
                      "proposicoesAfetadas": [{"siglaTipo": "PL", "numero": 6461, "ano": 2019, "ementa": "Aprendiz"}]}}


def senado(url, params=None):
    def v(cod, dia, secreta="N", votos=("Sim", "Não", "AP")):
        return {"codigoSessaoVotacao": cod, "dataSessao": dia, "votacaoSecreta": secreta, "identificacao": "PLP 14/2026",
                "resultadoVotacao": "A", "votos": [{"nomeParlamentar": "X", "siglaPartidoParlamentar": "PT",
                                                  "siglaUFParlamentar": "AC", "siglaVotoParlamentar": s} for s in votos]}
    return [v(1, "2026-12-30"), v(2, "2026-02-25"), v(3, "2026-12-30", "S"), v(4, "2026-12-30", votos=("Votou",))] \
        if params["ano"] == 2026 else []


class Votos(unittest.TestCase):
    INI, FIM = date(2026, 12, 28), date(2027, 1, 3)

    def test_camara_so_nominal_do_plenario_na_virada_do_ano(self):
        r = vt.da_camara(self.INI, self.FIM, camara)
        self.assertEqual([x["id"] for x in r], ["camara-1-2"])
        self.assertEqual(r[0]["total"], {"sim": 2, "nao": 1})
        self.assertTrue(r[0]["total_confere"])
        self.assertEqual(r[0]["outros"], {"Artigo 17": 1})
        self.assertEqual(r[0]["por_partido"]["PL"], {"sim": 1, "nao": 1, "outros": 1})
        self.assertEqual(r[0]["materia"], "PL 6461/2019")

    def test_senado_fora_da_janela_e_secreta_nao_entram(self):
        r = vt.do_senado(self.INI, self.FIM, senado)
        self.assertEqual([x["id"] for x in r], ["senado-1"])
        self.assertEqual((r[0]["total"], r[0]["outros"]), ({"sim": 1, "nao": 1}, {"AP": 1}))

    def test_gravar_mantem_o_que_foi_conferido_e_limpa_o_velho(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            vt.gravar(vt.da_camara(self.INI, self.FIM, camara), p, self.FIM)
            arq = p / "camara-1-2.json"
            v = json.loads(arq.read_text(encoding="utf-8"))
            self.assertEqual((v["sentido"], v["conferido"], len(v["votos"])), ("", False, 4))
            v.update(sentido="Sim amplia o direito", conferido=True)
            arq.write_text(json.dumps(v), encoding="utf-8")
            vt.gravar(vt.da_camara(self.INI, self.FIM, camara) + vt.do_senado(self.INI, self.FIM, senado), p, self.FIM)
            self.assertEqual(json.loads(arq.read_text(encoding="utf-8"))["sentido"], "Sim amplia o direito")
            indice = vt.gravar([], p, date(2027, 6, 1))
            self.assertEqual([x["id"] for x in indice], ["camara-1-2"])


if __name__ == "__main__":
    unittest.main()

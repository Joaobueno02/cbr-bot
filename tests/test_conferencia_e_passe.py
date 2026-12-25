"""Conferência da apuração e formato das entregas. Sem rede, sem fila real."""
import copy
import json
import sys
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bot"))
import experimento  # noqa: E402
import passe  # noqa: E402
import reabrir  # noqa: E402
from conferir_apuracao import aspas, conferir, numeros, sensivel  # noqa: E402

POST = {
    "formato": "unico", "editoria": "economia", "chapeu": "No bolso", "foto_url": "https://x.test/f.jpg", "alt": "feira",
    "titulo": "Cesta básica de SP leva *R$ 1.018* do novo mínimo de R$ 1.743",
    "subtitulo": "Decreto sobe o piso em 7,5%",
    "legenda": "O mínimo de R$ 1.743 vale a partir de 1º de janeiro, alta de 7,53%.\n\n"
               "Pra nós, o aumento é conquista e tem que continuar.\n\n"
               "Segundo O Povo, a cesta de Fortaleza custa R$ 879,88. \"A comida subiu mais que o salário\", disse Maria Silva.\n\n"
               "Manda pra quem faz a feira.\n\nFontes: Dieese, O Povo (dez/2026).",
    "hashtags": ["#a", "#b", "#c", "#d", "#ComunaBrasileira"],
    "fontes": [{"veiculo": "Dieese", "url": "https://dieese.test/1"}, {"veiculo": "O Povo", "url": "https://opovo.test/2"}],
    "apuracao": {
        "versoes": [{"veiculo": "Dieese", "url": "https://dieese.test/1", "resumo": "cesta de SP a R$ 1.018,49"},
                    {"veiculo": "O Povo", "url": "https://opovo.test/2",
                     "resumo": "Fortaleza R$ 879,88; Maria Silva: a comida subiu mais que o salário"}],
        "em_comum": ["mínimo de R$ 1.743, alta de 7,53%", "cesta de SP: R$ 1.018,49"],
        "divergencias": [], "so_numa_versao": ["Fortaleza R$ 879,88"], "fonte_primaria": None},
}


class Conferencia(unittest.TestCase):
    def setUp(self):
        self.p = copy.deepcopy(POST)

    def graves(self):
        return " | ".join(conferir(self.p)["graves"])

    def avisos(self):
        return " | ".join(conferir(self.p)["avisos"])

    def test_post_certo_passa_limpo(self):
        self.assertEqual(conferir(self.p), {"graves": [], "avisos": []})

    def test_numero_inventado_no_titulo_e_grave(self):
        self.p["titulo"] = "Cesta básica de SP leva *R$ 1.108* do mínimo"
        self.assertIn("R$ 1.108", self.graves())

    def test_porcentagem_inventada_na_legenda_e_grave(self):
        self.p["legenda"] = self.p["legenda"].replace("7,53%", "9,53%")
        self.assertIn("9,53%", self.graves())

    def test_arredondar_pode_trocar_a_ordem_de_grandeza_nao(self):
        self.p["apuracao"]["em_comum"].append("fraude de R$ 708,4 milhões")
        self.p["titulo"] = "Fraude de *R$ 708 milhões* no INSS"
        self.assertEqual(self.graves(), "")
        self.p["titulo"] = "Fraude de *R$ 708 bilhões* no INSS"
        self.assertIn("708 bilhões", self.graves())

    def test_dado_de_uma_versao_so_no_titulo_avisa(self):
        self.p["titulo"] = "Cesta de Fortaleza chega a *R$ 879,88*"
        self.assertIn("em_comum", self.avisos())

    def test_uma_versao_so_sem_segundo_quem_avisa(self):
        self.p["legenda"] = self.p["legenda"].replace("Segundo O Povo, a", "A").replace(", disse Maria Silva", "")
        self.assertIn("segundo quem", self.avisos())

    def test_aspa_que_ninguem_registrou_avisa(self):
        self.p["legenda"] = self.p["legenda"].replace("A comida subiu mais que o salário", "Ninguém aguenta mais pagar isso")
        self.assertIn("não está registrada", self.avisos())

    def test_crime_como_fato_no_titulo_e_grave_e_com_fase_passa(self):
        self.p["titulo"] = "Deputado desviou *R$ 1.743* da merenda"
        self.assertIn("afirma crime", self.graves())
        self.p["titulo"] = "PF apura se deputado desviou *R$ 1.743* da merenda"
        self.assertNotIn("afirma crime", self.graves())

    def test_uma_fonte_so_sem_primaria_e_grave(self):
        self.p["apuracao"]["versoes"].pop()
        self.assertIn("menos de 2 versões", self.graves())

    def test_posicionamento_tarde_avisa(self):
        self.p["legenda"] = "Um.\nDois.\nTrês.\nPra nós, é conquista.\nFontes: Dieese, O Povo."
        self.assertIn("4º parágrafo", self.avisos())

    def test_escala_dia_e_lei_nao_sao_dado(self):
        nomes = [n[3] for n in numeros("fim da 6x1 no dia 16, Emenda Constitucional 143, ligue 180, 13º salário") if not n[5]]
        self.assertEqual(nomes, [])

    def test_aspas_retas_nao_pegam_o_texto_do_meio(self):
        self.assertEqual(aspas('Ele falou em "paz" e depois saiu da sala com pressa dizendo "não volto aqui nunca mais".'),
                         ["não volto aqui nunca mais"])

    def test_fonte_primaria_nao_libera_dado_de_outra_versao(self):
        self.p["apuracao"]["fonte_primaria"] = "https://dieese.test/1"
        self.p["titulo"] = "Cesta de Fortaleza chega a *R$ 879,88*"
        self.assertIn("em_comum", self.avisos())
        self.p["apuracao"]["fonte_primaria"] = "https://opovo.test/2"
        self.assertNotIn("titulo", self.avisos())

    def test_slide_do_carrossel_tambem_e_conferido(self):
        self.p["slides"] = [{"titulo": "Cesta a *R$ 1.018*"}, {"titulo": "O aumento", "texto": 'Foi "uma vergonha para todo o país", disse ele.'},
                            {"titulo": "Subiu *99,9%*"}]
        self.assertIn("99,9%", self.graves())
        self.assertIn("uma vergonha", self.avisos())

    def test_post_vazio_nao_quebra(self):
        self.assertTrue(conferir({})["graves"])


class Passe(unittest.TestCase):
    def test_aprovado_entre_aspas_nao_vale(self):
        self.assertTrue(passe.revisao({"aprovado": "false", "problemas": [], "correcoes": [], "nao_conferido": []}))
        self.assertTrue(passe.revisao({"aprovado": "true", "problemas": [], "correcoes": [], "nao_conferido": []}))

    def test_revisao_certa_e_reprovacao_sem_motivo(self):
        ok = {"aprovado": True, "problemas": [], "correcoes": [], "nao_conferido": []}
        self.assertEqual(passe.revisao(ok), [])
        self.assertTrue(passe.revisao({**ok, "aprovado": False}))

    def test_json_dentro_de_texto_e_lido_e_texto_solto_nao(self):
        self.assertEqual(passe.ler('Segue:\n```json\n{"aprovado": true}\n```'), {"aprovado": True})
        with self.assertRaises(ValueError):
            passe.ler("Aprovado, pode publicar!")

    def test_porteiro(self):
        d = {"manchete": "Governo publica novo salário mínimo", "destino": "apurar", "motivo": "afeta milhões", "sensivel": False}
        self.assertEqual(passe.porteiro({"decisoes": [d]}), [])
        self.assertEqual(passe.porteiro({"decisoes": []}), [])
        self.assertTrue(passe.porteiro({"decisoes": [d, d, d]}))
        self.assertTrue(passe.porteiro({"decisoes": [{**d, "destino": "adiar"}]}))
        self.assertTrue(passe.porteiro({"decisoes": [{**d, "sensivel": "não"}]}))

    def test_porteiro_precisa_responder_todos_os_itens(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "p.json"
            f.write_text(json.dumps({"decisoes": [{"manchete": "Governo publica novo mínimo", "destino": "descartar",
                                                   "motivo": "já saiu hoje", "sensivel": False}]}), encoding="utf-8")
            self.assertEqual(passe.main(["porteiro", str(f), "1"]), 0)
            self.assertEqual(passe.main(["porteiro", str(f), "19"]), 1)

    def test_capa_de_carrossel_sem_foto(self):
        c = {**POST, "formato": "carrossel", "slides": [{"titulo": "Capa", "foto_url": "https://x.test/f.jpg", "alt": "x"}] + [{"titulo": "a"}] * 3}
        self.assertEqual(passe.post(c), [])
        c["slides"] = [{"titulo": "Capa"}] * 4
        self.assertTrue(passe.post(c))

    def test_post(self):
        self.assertEqual(passe.post(POST), [])
        self.assertTrue(passe.post({**POST, "hashtags": ["#a"]}))
        self.assertTrue(passe.post({**POST, "revisao": {"aprovado": "false"}}))
        self.assertTrue(passe.post({**POST, "tipo_conteudo": "fofoca"}))

    def test_serie(self):
        self.assertTrue(passe.post({**POST, "tipo_conteudo": "placar"}))
        self.assertTrue(passe.post({**POST, "tipo_conteudo": "placar", "serie": {"nome": "Placar", "numero": "1"}}))
        self.assertEqual(passe.post({**POST, "tipo_conteudo": "placar", "serie": {"nome": "Placar", "numero": 1}}), [])


class PublicadorConfere(unittest.TestCase):
    """A trava do publicador, sem depender de a rodada ter rodado os scripts."""

    def recusa(self, **k):
        from bot import publicar
        try:
            publicar.conferir_texto({**copy.deepcopy(POST), **k})
        except ValueError as e:
            return str(e)
        return ""

    def test_post_bom_passa(self):
        self.assertEqual(self.recusa(), "")

    def test_numero_sem_apuracao_e_aprovado_entre_aspas_nao_passam(self):
        self.assertIn("9.999", self.recusa(titulo="Cesta básica leva *R$ 9.999* do mínimo"))
        self.assertIn("aprovado", self.recusa(revisao={"aprovado": "false"}))

    def test_sensivel_exige_o_revisor_certo(self):
        t = "PF indicia: deputado é investigado por fraude de *R$ 1.743*"
        self.assertEqual(sensivel({**POST, "titulo": t}), ["acusação ou processo"])
        self.assertIn("sem o revisor", self.recusa(titulo=t, revisao={"aprovado": True, "revisor": "noticia"}))
        self.assertEqual(self.recusa(titulo=t, revisao={"aprovado": True, "revisor": "sensivel"}), "")

    def test_nasce_desligada(self):
        from bot import publicar
        self.assertFalse(publicar.CONFIG.get("exigir_conferencia"))


class Reabrir(unittest.TestCase):
    def test_so_o_que_caiu_por_arte_ou_acesso_e_ainda_nao_voltou(self):
        casos = {"20261220-0900-arte": {"motivo": "arte: marca ilegível"},
                 "20261220-0901-acesso": {"motivo_descarte": "as fontes não abriram", "revisao": {"aprovado": False}},
                 "20261220-0902-texto": {"motivo": "revisor reprovou o texto na 2ª passada"},
                 "20261220-0903-arte-e-texto": {"motivo": "limite de renders", "revisao": {"aprovado": False}},
                 "20261220-0904-voltou": {"motivo": "arte"}, "20261220-1000-voltou": {"status": "publicado"},
                 "20261218-0900-velho": {"motivo": "arte"}}
        with tempfile.TemporaryDirectory() as t:
            for i, p in casos.items():
                f = Path(t) / "fila" / i / "post.json"
                f.parent.mkdir(parents=True)
                f.write_text(json.dumps({"status": "descartado", **p}), encoding="utf-8")
            r = reabrir.candidatos(Path(t), datetime(2026, 12, 20, 18, tzinfo=timezone.utc))
        self.assertEqual([(i, k) for i, k, _ in r], [("20261220-0900-arte", "arte"), ("20261220-0901-acesso", "acesso")])


class Experimento(unittest.TestCase):
    EXP = {"id": "t1", "lados": {"a": "como hoje", "b": "novo"}, "editorias": ["economia"]}

    def test_com_experimento_aberto_post_sem_lado_e_barrado(self):
        with patch.object(passe, "aberto", return_value=self.EXP):
            self.assertIn("de que lado", " ".join(passe.post(POST)))
            self.assertTrue(passe.post({**POST, "experimento": {"id": "t1", "lado": "c"}}))
            self.assertEqual(passe.post({**POST, "experimento": {"id": "t1", "lado": "b"}}), [])
            self.assertEqual(passe.post({**POST, "editoria": "politica"}), [])

    def test_lados_ficam_equilibrados(self):
        posts = []
        for i in range(61):
            posts.append({"experimento": {"id": "t1", "lado": experimento.escolher(self.EXP, f"pasta-{i}", posts)}})
        n = Counter(p["experimento"]["lado"] for p in posts)
        self.assertLessEqual(abs(n["a"] - n["b"]), 1)

    def test_repositorio_nasce_sem_experimento_aberto(self):
        self.assertIsNone(experimento.aberto())


if __name__ == "__main__":
    unittest.main()

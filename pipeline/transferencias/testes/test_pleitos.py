"""Invariantes do anexo A (três pleitos): valores, proporções e estilo dos textos gerados.
  python3 -m unittest discover -s pipeline/transferencias/testes -v"""

import json
import re
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ / "pipeline" / "transferencias"))
DADOS = RAIZ / "data" / "transferencias"
ARQS = (DADOS / "oportunidades-vitoria.json", DADOS / "recursos-proprios-vitoria.json", DADOS / "index.json")


@unittest.skipUnless(all(a.exists() for a in ARQS), "gere os JSONs do levantamento")
class TestPleitos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pleitos
        cls.pl = pleitos
        cls.d = json.loads(ARQS[0].read_text(encoding="utf-8"))
        cls.rp = json.loads(ARQS[1].read_text(encoding="utf-8"))
        cls.P = pleitos.monta(cls.d, cls.rp, str(DADOS), pleitos.VALORES)

    def test_valores_somam_e_cabem_no_pedido_central(self):
        P = self.P
        self.assertAlmostEqual(P["total"], sum(x["valor"] for x in P["pleitos"]))
        central = self.d["cenarios"]["fluxo"][1]["pedido"] / 1e6
        self.assertLess(P["total"], central)
        self.assertAlmostEqual(P["parcela_do_central"], P["total"] / central, places=6)

    def test_valores_coincidem_com_o_cardapio_do_relatorio(self):
        import relatorio_oportunidades as RO
        m = dict(RO.MONTAGEM)
        self.assertEqual(self.pl.VALORES, {"orla": m["Requalificação de orla ou eixo urbano (um trecho)"], "vias": m["Drenagem e pavimentação de bairros, em lotes"], "fundo": m["Fundo Cidades, plano de aplicação"]})

    def test_dotacao_e_proporcoes_sao_plausiveis(self):
        P = self.P
        self.assertGreater(P["sedurb"]["ploa_2027"], 0)
        self.assertGreater(P["fundo"]["ploa_2027"], 0)
        self.assertTrue(0 < P["sedurb_parcela_da_ploa"] < 1 and 0 < P["fundo_parcela_da_ploa"] < 1)
        self.assertAlmostEqual(P["sedurb_2027_pedido"], (P["pleitos"][0]["valor"] + P["pleitos"][1]["valor"]) * 1e6 * P["parte_2027"])

    def test_textos_sem_travessao_e_sem_frase_longa(self):
        for t in self.pl.todos_os_textos(self.P) + self.pl.oficio_governador(self.P, self.d):
            self.assertIsNone(re.search("[\u2013\u2014]", t), t[:60])
            for fr in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ\[])", t):
                self.assertLessEqual(len(fr.split()), 40, fr[:80])

    def test_campos_pendentes_estao_listados(self):
        texto = " ".join(self.pl.todos_os_textos(self.P))
        achados = set(re.findall(r"\[[A-ZÁÉÍÓÚÃÕÇ ]+\]", texto))
        self.assertEqual(achados, set(self.P["pendencias"]))


if __name__ == "__main__":
    unittest.main()

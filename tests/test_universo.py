"""Universo pelo site da B3: um ativo por fundo listado, com ticker do detalhe e ISIN da base de ISIN."""
import unittest

from cadastro_listados import b3, cvm, universo
from cadastro_listados.universo import AVISO, IMPEDIMENTO

CFG = {"tipos_cvm": ["FIIM"]}
ISINS = b3.BaseIsin("2026-12-10", {"BOVA": ["BRBOVACTF003"], "T10R": ["BRT10RCTF003"], "MARG": ["BRMARGCTF012"],
                                   "DUPL": ["BRDUPLCTF001", "BRDUPLCTF019"]})


def _listado(cnpj="10406511000161", ticker="", nota="", tipo="ETF") -> dict:
    return {"cnpj": cnpj, "nome": "FUNDO", "pregao": "PREGAO", "tipo": tipo, "ticker": ticker, "nota_ticker": nota,
            "detalhe_em": "2026-12-10"}


def _ocorrencias(ativo, gravidade: str) -> dict[str, str]:
    return {o.titulo: o.motivo for o in ativo.ocorrencias if o.gravidade == gravidade}


class Montar(unittest.TestCase):
    def montar(self, listados, isins=ISINS, registro=None):
        return {a.sigla: a for a in universo.montar("ETF", CFG, listados, isins, registro, None)}

    def test_todo_fundo_da_lista_entra_com_ticker_e_isin_do_site(self):
        ativos = self.montar({"BOVA": _listado(ticker="BOVA11")}, registro=cvm.Registro(data="2026-12-10"))
        bova = ativos["BOVA"]
        self.assertEqual((bova.ticker, bova.isin, bova.cnpj_b3, bova.tipo_b3), ("BOVA11", "BRBOVACTF003", "10406511000161", "ETF"))
        self.assertNotIn("Sem ticker", _ocorrencias(bova, IMPEDIMENTO))
        self.assertNotIn("Sem ISIN", _ocorrencias(bova, IMPEDIMENTO))
        self.assertIn("Fora do cadastro da CVM", _ocorrencias(bova, IMPEDIMENTO))  # registro vazio

    def test_sem_ticker_no_detalhe_impede_com_o_motivo_do_site(self):
        nota = "o detalhe do fundo não traz o código de negociação"
        marg = self.montar({"MARG": _listado(nota=nota)})["MARG"]
        self.assertEqual(marg.ticker, "")
        self.assertEqual(marg.isin, "BRMARGCTF012")
        self.assertEqual(_ocorrencias(marg, IMPEDIMENTO)["Sem ticker"], f"{nota} (sigla MARG)")

    def test_ticker_dos_demais_codigos_avisa(self):
        nota = "o código de negociação do detalhe é T10R0, fora da forma sigla + 2 dígitos; vale T10R11, dos demais códigos"
        t10r = self.montar({"T10R": _listado(ticker="T10R11", nota=nota)})["T10R"]
        self.assertEqual(t10r.ticker, "T10R11")
        self.assertEqual(_ocorrencias(t10r, AVISO)["Código de negociação fora do padrão"], nota)
        self.assertNotIn("Sem ticker", _ocorrencias(t10r, IMPEDIMENTO))

    def test_isin_ausente_duplicado_ou_sem_base(self):
        ativos = self.montar({"NOVO": _listado(ticker="NOVO11"), "DUPL": _listado(ticker="DUPL11")})
        self.assertIn("de 10/12/2026 não tem ISIN de cota ativo do emissor NOVO", _ocorrencias(ativos["NOVO"], IMPEDIMENTO)["Sem ISIN"])
        self.assertIn("BRDUPLCTF001, BRDUPLCTF019", _ocorrencias(ativos["DUPL"], IMPEDIMENTO)["ISIN não identificado"])
        self.assertEqual(ativos["DUPL"].isin, "")
        sem_base = self.montar({"BOVA": _listado(ticker="BOVA11")}, isins=None)["BOVA"]
        fontes = {o.campo: o.titulo for o in sem_base.ocorrencias if o.gravidade == IMPEDIMENTO}
        self.assertEqual(fontes["isin"], "Fonte indisponível")

    def test_sem_cnpj_no_detalhe_impede(self):
        bova = self.montar({"BOVA": _listado(cnpj="", ticker="BOVA11")}, registro=cvm.Registro(data="2026-12-10"))["BOVA"]
        self.assertIn("CNPJ não identificado", _ocorrencias(bova, IMPEDIMENTO))
        self.assertNotIn("Fora do cadastro da CVM", _ocorrencias(bova, IMPEDIMENTO))

    def test_cnpjs_procurados_sao_so_os_do_site_sem_cvm(self):
        listados = {"BOVA": _listado(), "MARG": _listado(cnpj="59172415000195"), "NOVA": _listado(cnpj="")}
        self.assertEqual(universo.cnpjs_procurados(listados, None), {"10406511000161", "59172415000195"})


if __name__ == "__main__":
    unittest.main()

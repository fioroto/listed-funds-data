"""Filtro do ativo-base a vista no arquivo de instrumentos da B3 (formatos medidos no arquivo de 11/11/2026)."""
import unittest

from cadastro_listados import b3

CATEGORIAS = {"ETF EQUITIES", "ETF FOREIGN INDEX", "FUNDS"}


def instrumento(**campos) -> dict:
    base = {"TckrSymb": "BOVA11", "Asst": "BOVA", "ISIN": "BRBOVACTF003", "SctyCtgyNm": "ETF EQUITIES", "SgmtNm": "CASH",
            "MktNm": "EQUITY-CASH", "SpcfctnCd": "CI", "TradgStartDt": "2008-12-02"}
    base.update(campos)
    return base


class Classificar(unittest.TestCase):
    def classe(self, renda_fixa_t1=True, **campos) -> str:
        return b3.classificar(instrumento(**campos), CATEGORIAS, renda_fixa_t1)

    def test_cota_a_vista(self):
        self.assertEqual(self.classe(), "base")

    def test_final_do_ticker_nao_decide(self):
        # SUPF12 e cota; CDHY15 e recibo com ISIN de cota
        self.assertEqual(self.classe(TckrSymb="SUPF12", SctyCtgyNm="FUNDS", ISIN="BRSUPFCTF012"), "base")
        self.assertEqual(self.classe(TckrSymb="CDHY15", SctyCtgyNm="FUNDS", ISIN="BRCDHYCTF005", SpcfctnCd="REC"), "recibo")

    def test_fora_do_cadastro(self):
        self.assertEqual(self.classe(SctyCtgyNm="RIGHTS"), "direito")
        self.assertEqual(self.classe(SgmtNm="EQUITY BLOCK"), "lote de bloco")
        self.assertEqual(self.classe(SgmtNm="ODD LOT"), "fracionário")
        self.assertEqual(self.classe(SctyCtgyNm="ETF PRIMARY MARKET"), "mercado primário")
        self.assertEqual(self.classe(ISIN="BRBOVAACNOR1"), "ISIN que não é de cota")

    def test_etf_de_renda_fixa_no_mercado_t1(self):
        t1 = {"SctyCtgyNm": b3.T1, "SgmtNm": "FORWARD", "MktNm": "FIXED INCOME", "ISIN": "BRIMABCTF008"}
        self.assertEqual(self.classe(**t1), "base")
        self.assertEqual(self.classe(renda_fixa_t1=False, **t1), "outro segmento")


class AtivosBase(unittest.TestCase):
    def test_separa_e_conta_por_motivo(self):
        base, fora = b3.ativos_base([instrumento(), instrumento(TckrSymb="BOVA11F", SgmtNm="ODD LOT"),
                                     instrumento(TckrSymb="BOVA12", SpcfctnCd="REC")], CATEGORIAS, True)
        self.assertEqual([b["ticker"] for b in base], ["BOVA11"])
        self.assertEqual(sum(fora.values()), 2)


if __name__ == "__main__":
    unittest.main()

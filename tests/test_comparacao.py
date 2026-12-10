"""Desativacao por ausencia na B3, so pelo site: lista de fundos e base de ISIN."""
import tomllib
import unittest
from pathlib import Path

from cadastro_listados import comparacao, internos
from cadastro_listados.comparacao import CONFERIR, DESATIVAR
from cadastro_listados.regras import Regras

REGRAS = Regras(tomllib.loads((Path(__file__).resolve().parent.parent / "regras.toml").read_text(encoding="utf-8")))


def _cadastrado(ticker: str, isin: str, cnpj: str) -> dict:
    return {"fundo_tipo_produto": "ETF", "ticker": ticker, "isin": isin, "classe_cnpj": cnpj, "fundo_cnpj": cnpj,
            "classe_razao_social": f"FUNDO {ticker}", "administrador": "", "gestora": ""}


# Em 10/12/2026, USDB11 negociava fora da lista de fundos do site da B3, com o ISIN ativo na base de ISIN.
USDB = _cadastrado("USDB11", "BRUSDBCTF000", "11111111000111")
SAIU = _cadastrado("SAIU11", "BRSAIUCTF002", "22222222000122")
OUTROS = [_cadastrado(f"ETF{n:02d}11", f"BRET{n:02d}CTF00{n % 10}", f"3333333300{n:04d}") for n in range(40)]


def _acoes(sobras: list[dict], **evidencias) -> dict[str, dict]:
    base = internos.Base("arquivo", linhas=sobras + OUTROS)
    padrao = {"tickers_b3": {"BOVA11"}, "isins_b3": {"BRBOVACTF003", "BRUSDBCTF000"}, "siglas_listadas": {"BOVA"},
              "dia_da_b3": "2026-12-10", "por_ausencia": True}
    resultado = comparacao.Resultado()
    comparacao._desativar(resultado, sobras, base, comparacao.Evidencias(**{**padrao, **evidencias}), REGRAS, 0.10)
    return {acao["ticker"]: acao for acao in resultado.acoes}


class AusenciaNaB3(unittest.TestCase):
    def test_isin_ativo_segura_em_conferir(self):
        acao = _acoes([USDB])["USDB11"]
        self.assertEqual(acao["acao"], CONFERIR)
        self.assertIn("base de ISIN", acao["motivo"])

    def test_fora_da_lista_e_da_base_de_isin_desativa(self):
        acao = _acoes([SAIU])["SAIU11"]
        self.assertEqual((acao["acao"], acao["data"]), (DESATIVAR, "2026-12-10"))
        self.assertEqual(acao["evidencia"], "B3, site: fundos listados e base de ISIN")

    def test_sem_base_de_isin_de_hoje_a_ausencia_nao_vale(self):
        acao = _acoes([SAIU], por_ausencia=False, sem_ausencia="a base de ISIN da B3 não foi baixada hoje")["SAIU11"]
        self.assertEqual(acao["acao"], CONFERIR)
        self.assertIn("a base de ISIN da B3 não foi baixada hoje", acao["motivo"])


if __name__ == "__main__":
    unittest.main()

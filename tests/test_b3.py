"""B3 so pelo site: ticker do detalhe do fundo, lista de fundos listados com cache e base de ISIN.

Os formatos copiam o que o sistemaswebb3-listados devolvia em 10/12/2026.
"""
import base64
import io
import json
import tempfile
import unittest
import zipfile
from datetime import date, timedelta
from pathlib import Path

from apoio import RedeFalsa

from cadastro_listados import b3
from cadastro_listados.rede import FonteIndisponivel, Resposta

HOJE = date(2026, 12, 10)


class TickerDoDetalhe(unittest.TestCase):
    def test_codigo_na_forma_sigla_mais_dois_digitos(self):
        self.assertEqual(b3.ticker_do_detalhe("BOVA", "BOVA11", "BOVA11T, BOVAA1, BOVAX995"), ("BOVA11", ""))

    def test_codigo_fora_da_forma_usa_o_unico_dos_demais(self):
        # T10R em 10/12/2026: tradingCode T10R0, tradingCodeOthers "T10R11, T10RETF11".
        ticker, nota = b3.ticker_do_detalhe("T10R", "T10R0", "T10R11, T10RETF11")
        self.assertEqual(ticker, "T10R11")
        self.assertIn("T10R0", nota)

    def test_sem_codigo_fica_vazio_com_o_motivo(self):
        # EETH e MARG em 10/12/2026: sem tradingCode nem tradingCodeOthers.
        self.assertEqual(b3.ticker_do_detalhe("MARG", None, None), ("", "o detalhe do fundo não traz o código de negociação"))
        ticker, nota = b3.ticker_do_detalhe("T10R", "T10R0", None)
        self.assertEqual(ticker, "")
        self.assertIn("fora da forma", nota)

    def test_mais_de_um_candidato_nao_escolhe(self):
        ticker, nota = b3.ticker_do_detalhe("ABCD", "", "ABCD11, ABCD12")
        self.assertEqual(ticker, "")
        self.assertIn("ABCD11, ABCD12", nota)


def _lista(*fundos) -> dict:
    return {"page": {"totalPages": 1}, "results": [{"acronym": s, "id": i, "fundName": f"FUNDO {s}", "tradingName": f"PREGAO {s}"}
                                                   for s, i in fundos]}


def _detalhe(cnpj, codigo, outros=None) -> dict:
    return {"detailFund": {"cnpj": cnpj, "tradingCode": codigo, "tradingCodeOthers": outros}}


def _operacao(pedido: dict) -> tuple[str, dict]:
    """(operacao, parametros) de um pedido a API de fundos listados."""
    operacao, parametros = pedido["url"].removeprefix(b3.URL_LISTADOS).split("/", 1)
    return operacao, json.loads(base64.b64decode(parametros))


class FundosListados(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())

    def listar(self, rede, hoje=HOJE):
        return b3.fundos_listados(rede, self.pasta, ["ETF"], hoje, validade=7, validade_detalhe=30)

    def test_cnpj_e_ticker_do_detalhe_sem_criterio_de_negociacao(self):
        rede = RedeFalsa(_lista(("BOVA", 990), ("MARG", 17448)), _detalhe("10.406.511/0001-61", "BOVA11", "BOVA11T"),
                         _detalhe("59172415000195", None))
        fundos = self.listar(rede)
        self.assertEqual([_operacao(p)[0] for p in rede.pedidos], ["GetListFunds", "GetDetailFund", "GetDetailFund"])
        self.assertEqual(fundos["BOVA"]["cnpj"], "10406511000161")
        self.assertEqual((fundos["BOVA"]["ticker"], fundos["BOVA"]["tipo"]), ("BOVA11", "ETF"))
        self.assertEqual((fundos["MARG"]["ticker"], fundos["MARG"]["nota_ticker"]),
                         ("", "o detalhe do fundo não traz o código de negociação"))

    def test_segunda_execucao_no_prazo_nao_chama_o_site(self):
        self.listar(RedeFalsa(_lista(("BOVA", 990)), _detalhe("10406511000161", "BOVA11")))
        self.assertEqual(self.listar(RedeFalsa())["BOVA"]["ticker"], "BOVA11")  # RedeFalsa vazia falha em qualquer pedido

    def test_lista_nova_repede_so_o_detalhe_sem_ticker(self):
        self.listar(RedeFalsa(_lista(("BOVA", 990), ("MARG", 17448)), _detalhe("10406511000161", "BOVA11"),
                              _detalhe("59172415000195", None)))
        rede = RedeFalsa(_lista(("BOVA", 990), ("MARG", 17448)), _detalhe("59172415000195", "MARG11"))
        fundos = self.listar(rede, HOJE + timedelta(days=8))
        self.assertEqual([_operacao(p) for p in rede.pedidos][1][1]["idCEM"], "MARG")
        self.assertEqual(len(rede.pedidos), 2)
        self.assertEqual(fundos["MARG"]["ticker"], "MARG11")

    def test_sigla_que_saiu_da_lista_sai_do_universo(self):
        self.listar(RedeFalsa(_lista(("BOVA", 990), ("XBOV", 1)), _detalhe("10406511000161", "BOVA11"),
                              _detalhe("11111111000111", "XBOV11")))
        fundos = self.listar(RedeFalsa(_lista(("BOVA", 990))), HOJE + timedelta(days=8))
        self.assertEqual(sorted(fundos), ["BOVA"])

    def test_lista_gravada_sem_ticker_e_refeita_no_mesmo_dia(self):
        # listados.json de antes de 10/12/2026: CNPJ sem ticker nem data do detalhe.
        (self.pasta / "listados.json").write_text(json.dumps(
            {"tipos": {"ETF": HOJE.isoformat()}, "fundos": {"BOVA": {"cnpj": "10406511000161", "tipo": "ETF"}}}), encoding="utf-8")
        rede = RedeFalsa(_lista(("BOVA", 990)), _detalhe("10406511000161", "BOVA11"))
        self.assertEqual(self.listar(rede)["BOVA"]["ticker"], "BOVA11")
        self.assertEqual(len(rede.pedidos), 2)


def _linha_isin(isin: str, emissor: str, acao: str = "A", situacao: str = "A") -> str:
    campos = [""] * 45
    campos[0], campos[1], campos[2], campos[3], campos[4], campos[5] = "20261210", acao, isin, emissor, "CEOGMU", "COTAS"
    campos[19], campos[20], campos[42], campos[44] = "BR", isin[6:9], situacao, "B3"
    return ",".join(f'"{c}"' for c in campos)


def _zip_da_base(*linhas: str) -> bytes:
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as pacote:
        pacote.writestr("NUMERACA.TXT", ("\r\n".join(linhas) + "\r\n").encode("latin-1"))
        pacote.writestr("EMISSOR.TXT", b"")
    return saida.getvalue()


BASE = _zip_da_base(
    _linha_isin("BRBOVACTF003", "BOVA"),
    _linha_isin("BRT10RCTF003", "T10R"),
    _linha_isin("BRVELHCTF001", "VELH", situacao="I"),   # ISIN inativo
    _linha_isin("BRSAIUCTF002", "SAIU", acao="D"),       # inativado nesta geracao
    _linha_isin("BRPETRACNOR9", "PETR"),                 # acao, nao cota
)


class BaseDeIsin(unittest.TestCase):
    def test_so_cota_ativa_por_emissor(self):
        caminho = Path(tempfile.mkdtemp()) / "isin-2026-12-10.zip"
        caminho.write_bytes(BASE)
        base = b3.ler_base_de_isin(caminho)
        self.assertEqual(base.data, "2026-12-10")
        self.assertEqual(base.por_emissor, {"BOVA": ["BRBOVACTF003"], "T10R": ["BRT10RCTF003"]})
        self.assertEqual(base.da_sigla("bova"), ["BRBOVACTF003"])
        self.assertEqual(base.isins, {"BRBOVACTF003", "BRT10RCTF003"})


class _SiteDaBaseDeIsin:
    """Responde GetTextDownload e entrega o zip em `baixar`, como o site da B3."""

    def __init__(self, conteudo: bytes = BASE):
        self.conteudo, self.baixados = conteudo, []

    def pedir(self, metodo, url, **opcoes):
        assert url == b3.URL_ISIN + "GetTextDownload/", url
        corpo = {"geralPt": {"id": 103781, "dataGeracao": "2026-12-10T03:00:21-0300"}}
        return Resposta(200, {}, json.dumps(corpo).encode("utf-8"))

    def baixar(self, url, destino, *, validar=None, **opcoes):
        self.baixados.append(url)
        destino.write_bytes(self.conteudo)
        motivo = validar(destino) if validar else None
        if motivo:
            destino.unlink()
            raise FonteIndisponivel(motivo)
        return destino


class BaixarBaseDeIsin(unittest.TestCase):
    def test_baixa_uma_vez_por_geracao_e_guarda_duas(self):
        pasta = Path(tempfile.mkdtemp())
        for dia in ("2026-12-01", "2026-12-05"):
            (pasta / f"isin-{dia}.zip").write_bytes(BASE)
        rede = _SiteDaBaseDeIsin()
        caminho = b3.baixar_base_de_isin(rede, pasta)
        self.assertEqual(caminho.name, "isin-2026-12-10.zip")
        self.assertEqual(rede.baixados, [b3.URL_ISIN + "GetFileDownload/" + base64.b64encode(b"103781").decode()])
        self.assertEqual(sorted(p.name for p in pasta.glob("isin-*.zip")), ["isin-2026-12-05.zip", "isin-2026-12-10.zip"])
        b3.baixar_base_de_isin(rede, pasta)
        self.assertEqual(len(rede.baixados), 1)
        self.assertEqual(b3.base_de_isin_em_disco(pasta).name, "isin-2026-12-10.zip")

    def test_pagina_de_erro_no_lugar_do_zip_e_recusada(self):
        with self.assertRaisesRegex(FonteIndisponivel, "zip"):
            b3.baixar_base_de_isin(_SiteDaBaseDeIsin(b"<html>erro</html>"), Path(tempfile.mkdtemp()))


if __name__ == "__main__":
    unittest.main()

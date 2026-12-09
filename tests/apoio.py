"""Montagem de amostras para os testes: ativo, taxa da ANBIMA, leitura do cache, cliente e rede falsos.

Nada aqui abre conexao: a rede falsa so devolve o que o teste enfileirou e
falha em qualquer pedido a mais.
"""
from __future__ import annotations

import json
from pathlib import Path

from cadastro_listados.regulamento import Documento
from cadastro_listados.rede import Resposta
from cadastro_listados.universo import Ativo

CNPJ = "11111111000111"
LEITOR = "leitura automática (anthropic, modelo-falso)"

# Paginas como saem de `regulamento.limpar`: uma linha por pagina, espacos colapsados.
PAGINAS = [
    "REGULAMENTO DO TESTE FUNDO DE ÍNDICE. Capítulo I. Do fundo e da classe.",
    "5.1. TAXA GLOBAL Valor da Taxa: 0,30% (trinta centésimos por cento) ao ano (base 252 dias) "
    "Base de Cálculo: patrimônio líquido da Classe.",
    "Taxa de Administração 0,04% a.a. Taxa de Gestão 0,23% a.a. Taxa Máxima de Custódia 0,03% a.a. TOTAL 0,30% a.a. "
    "A Taxa Máxima Global é de 0,50% ao ano.",
    "Taxas % Administração 0,008 Gestão 0,192 Total 0,20",
    "A Taxa Máxima Global corresponde à soma da taxa máxima de administração de 0,02% e da taxa máxima de gestão "
    "de 0,1455% ao ano.",
]
TRECHO_GLOBAL = "Valor da Taxa: 0,30% (trinta centésimos por cento) ao ano"
TRECHO_PARCELAS = "Taxa de Administração 0,04% a.a. Taxa de Gestão 0,23% a.a. Taxa Máxima de Custódia 0,03% a.a."
TRECHO_MAXIMA = "A Taxa Máxima Global é de 0,50% ao ano."


def taxa_anbima(valor=0.3, maxima=None, faixas=None, tipo="Global", inicio="2025-01-01", **extra) -> dict:
    return {"tipo_taxa": tipo, "valor_percentual": valor, "valor_percentual_taxa_maxima": maxima,
            "data_inicio_vigencia": inicio, "faixas_escalonamento": faixas or [], **extra}


def ativo(cnpj: str = CNPJ, ticker: str = "TEST11", taxas: list | None = None, na_anbima: bool = True,
          vigencia: str = "", indicador: str = "", benchmark: str = "") -> Ativo:
    """ETF de uma classe. `taxas`: itens de taxas_classe da ANBIMA; `vigencia`: data do regulamento que a ANBIMA publica."""
    classe = {"CNPJ_Classe": cnpj, "Denominacao_Social": "TESTE FUNDO DE ÍNDICE", "Indicador_Desempenho": indicador}
    anb_classe = None
    if na_anbima:
        anb_classe = {"taxas_classe": taxas or []}
        if benchmark:
            anb_classe["indices_benchmark"] = [{"benchmark": benchmark}]
    anb_fundo = {"documentos": [{"tipo_documento": "Regulamento", "url": "https://exemplo.invalid/reg.pdf",
                                 "data_vigencia": vigencia}]} if vigencia else {}
    return Ativo(produto="ETF", ticker=ticker, sigla=ticker[:4], cnpj_b3=cnpj, classe=classe, anb_fundo=anb_fundo,
                 anb_classe=anb_classe)


def leitura_taxa(**campos) -> dict:
    base = {"cnpj": CNPJ, "ticker": "TEST11", "resultado": "encontrado", "taxa_global": "0,30", "taxa_global_maxima": "",
            "taxa_administracao": "", "taxa_gestao": "", "taxa_custodia": "", "escalonada": "não", "pagina": "2",
            "trecho": TRECHO_GLOBAL, "documento": "123", "data_documento": "2026-05-01", "fonte_documento": "Fundos.NET",
            "lido_por": LEITOR, "lido_em": "2026-12-08", "observacao": ""}
    base.update(campos)
    return base


def leitura_indice(**campos) -> dict:
    base = {"cnpj": CNPJ, "ticker": "TEST11", "resultado": "encontrado", "indice": "Ibovespa B3", "provedor": "B3",
            "pagina": "2", "trecho": "o índice de referência é o Ibovespa B3", "so_no_nome": "não", "documento": "123",
            "data_documento": "2026-05-01", "fonte_documento": "Fundos.NET", "lido_por": LEITOR, "lido_em": "2026-12-08",
            "observacao": ""}
    base.update(campos)
    return base


def documento() -> Documento:
    return Documento(caminho=Path("regulamento.pdf"), fonte="Fundos.NET", identificador="123", data="2026-05-01")


class ClienteFalso:
    """Faz o papel de `llm.Cliente` em `regulamento.perguntar`: devolve as respostas na ordem e guarda as perguntas."""

    nome = "anthropic, modelo-falso"

    def __init__(self, *respostas, reserva: str = ""):
        self.respostas = list(respostas)
        self.perguntas: list[tuple[str, str]] = []
        self.reserva = reserva

    def perguntar(self, sistema: str, texto: str) -> str:
        self.perguntas.append((sistema, texto))
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta if isinstance(resposta, str) else "```json\n" + json.dumps(resposta, ensure_ascii=False) + "\n```"


class RedeFalsa:
    """Faz o papel de `rede.Rede` para o cliente do LLM: cada pedido consome uma resposta enfileirada (dict ou excecao)."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.pedidos: list[dict] = []

    def pedir(self, metodo: str, url: str, **opcoes):
        if not self.respostas:
            raise AssertionError(f"pedido inesperado: {metodo} {url}")
        self.pedidos.append({"metodo": metodo, "url": url, **opcoes})
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return Resposta(200, {"Content-Type": "application/json"}, json.dumps(resposta).encode("utf-8"))

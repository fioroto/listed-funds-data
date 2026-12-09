"""Leitura de planilha .xlsx por titulo de coluna e gravacao que nao perde a execucao.

Toda planilha de entrada e lida pelo titulo, nunca pela posicao: a pessoa pode
inserir, tirar e reordenar colunas sem quebrar a leitura.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import Workbook, load_workbook

from cadastro_listados import util

LINHAS_PARA_ACHAR_O_CABECALHO = 30


class PlanilhaInvalida(Exception):
    pass


@dataclass
class Tabela:
    aba: str
    cabecalho: list[str] = field(default_factory=list)   # titulos como estao na planilha
    linhas: list[list] = field(default_factory=list)     # valores na ordem do cabecalho


def ler_tabela(caminho: Path, conhecidos: set[str], aba: str = "", preferidas: tuple[str, ...] = (), minimo: int = 1) -> Tabela:
    """A tabela da aba: o cabecalho e a linha, entre as primeiras, com mais titulos conhecidos.

    `conhecidos` sao titulos na forma de `util.compacto` (so letras e digitos:
    "Ticker B3", "ticker_b3" e "TICKER-B3" sao o mesmo titulo). Linhas de titulo,
    nota e bloco acima do cabecalho (como nas planilhas que este sistema gera)
    sao puladas porque reconhecem menos titulos.
    """
    try:
        livro = load_workbook(caminho, read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - arquivo corrompido, senha, formato antigo: tudo vira a mesma mensagem
        raise PlanilhaInvalida(f"não consegui abrir {caminho.name} ({type(exc).__name__})") from exc
    try:
        if aba:
            if aba not in livro.sheetnames:
                raise PlanilhaInvalida(f"{caminho.name} não tem a aba {aba!r}; tem {livro.sheetnames}")
            nome = aba
        else:
            nome = next((p for p in preferidas if p in livro.sheetnames), livro.sheetnames[0])
        linhas = [list(linha) for linha in livro[nome].iter_rows(values_only=True)]
    finally:
        livro.close()
    melhor, pontos = -1, 0
    for indice, linha in enumerate(linhas[:LINHAS_PARA_ACHAR_O_CABECALHO]):
        achados = sum(1 for celula in linha if celula is not None and util.compacto(celula) in conhecidos)
        if achados > pontos:
            melhor, pontos = indice, achados
    if pontos < minimo:
        raise PlanilhaInvalida(f"{caminho.name}, aba {nome!r}: não achei a linha de títulos nas primeiras "
                               f"{LINHAS_PARA_ACHAR_O_CABECALHO} linhas")
    cabecalho = [util.texto(c) for c in linhas[melhor]]
    while cabecalho and not cabecalho[-1]:
        cabecalho.pop()
    dados = []
    for linha in linhas[melhor + 1:]:
        linha = (linha + [None] * len(cabecalho))[:len(cabecalho)]
        if any(util.texto(c) for c in linha):
            dados.append(linha)
    return Tabela(nome, cabecalho, dados)


def coluna(tabela: Tabela, *titulos: str) -> int | None:
    """A posicao da primeira coluna com um dos titulos (sem caixa, acento nem pontuacao)."""
    procurados = {util.compacto(t) for t in titulos}
    return next((i for i, titulo in enumerate(tabela.cabecalho) if util.compacto(titulo) in procurados), None)


def salvar(livro: Workbook, caminho: Path) -> Path:
    """Grava a planilha; se o Excel estiver com o arquivo aberto, grava ao lado com outro nome.

    O Excel trava o arquivo aberto para escrita. Uma execucao de varios minutos
    nao pode terminar sem planilha por isso: quem chama recebe o caminho que de
    fato existe.
    """
    caminho.parent.mkdir(parents=True, exist_ok=True)
    try:
        livro.save(caminho)
        return caminho
    except PermissionError:
        for sufixo in range(2, 10):
            alternativo = caminho.with_name(f"{caminho.stem}-{sufixo}{caminho.suffix}")
            try:
                livro.save(alternativo)
                return alternativo
            except PermissionError:
                continue
        raise

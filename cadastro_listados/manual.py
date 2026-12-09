"""Classificacoes da casa: Classificacao XP e Risco Genio, e a Classificacao Patrimonial quando a casa troca a da regra.

E o unico input manual do processo. A Classificacao Patrimonial (fator de risco) ja sai da regra
em regras.toml; aqui ela so entra para trocar a de um ativo, e a diferenca vira aviso. A pessoa preenche
`entrada/classificacoes.xlsx` (o modelo sai pronto em
`saidas/modelo-classificacoes.xlsx` a cada execucao) e o arquivo e so lido,
nunca reescrito.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from cadastro_listados import layout, util, xlsx

# Titulos aceitos para cada chave de busca; vale a primeira chave que achar a linha.
TITULOS = {"ticker": ("Ticker B3", "Ticker"), "isin": ("ISIN",), "cnpj": ("CNPJ da Classe", "CNPJ Classe", "CNPJ")}


@dataclass
class Classificacoes:
    origem: str = ""
    linhas: int = 0
    repetidas: int = 0
    _por_chave: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)

    def de(self, ticker: str, isin: str, cnpj_classe: str) -> dict[str, str]:
        """As classificacoes do ativo: pelo ticker, depois pelo ISIN, depois pelo CNPJ da classe."""
        for tipo, valor in (("ticker", util.texto(ticker).upper()), ("isin", util.texto(isin).upper()),
                            ("cnpj", util.cnpj(cnpj_classe))):
            if valor and (tipo, valor) in self._por_chave:
                return self._por_chave[(tipo, valor)]
        return {}


def ler(caminho: Path) -> Classificacoes | None:
    """As classificacoes do arquivo, ou None se ele nao existe. Arquivo invalido levanta PlanilhaInvalida."""
    if not caminho.is_file():
        return None
    da_casa = {util.compacto(layout.POR_CHAVE[c].titulo): c for c in layout.DA_CASA}
    conhecidos = set(da_casa) | {util.compacto(t) for titulos in TITULOS.values() for t in titulos}
    tabela = xlsx.ler_tabela(caminho, conhecidos, minimo=2)
    chaves = {tipo: xlsx.coluna(tabela, *titulos) for tipo, titulos in TITULOS.items()}
    campos = {campo: xlsx.coluna(tabela, layout.POR_CHAVE[campo].titulo) for campo in layout.DA_CASA}
    if all(v is None for v in chaves.values()) or all(v is None for v in campos.values()):
        raise xlsx.PlanilhaInvalida(f"{caminho.name}: preciso de Ticker B3, ISIN ou CNPJ da Classe e de ao menos uma coluna "
                                    "de classificação (use saidas/modelo-classificacoes.xlsx)")
    lidas = Classificacoes(origem=str(caminho))
    for linha in tabela.linhas:
        valores = {campo: util.texto(linha[i]) for campo, i in campos.items() if i is not None and util.texto(linha[i])}
        if not valores:
            continue
        lidas.linhas += 1
        for tipo, i in chaves.items():
            if i is None:
                continue
            valor = util.cnpj(linha[i]) if tipo == "cnpj" else util.texto(linha[i]).upper()
            if not valor:
                continue
            if lidas._por_chave.get((tipo, valor), valores) != valores:
                lidas.repetidas += 1  # a mesma chave com classificacoes diferentes: vale a ultima linha
            lidas._por_chave[(tipo, valor)] = valores
    return lidas

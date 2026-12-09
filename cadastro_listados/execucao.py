"""O resultado de uma execucao, na forma que as planilhas e o relatorio consomem.

`recortar` separa os fundos em que a XP e administradora ou gestora: eles saem
em arquivo proprio, porque seguem outro fluxo de conferencia antes de subir.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime

from cadastro_listados import internos, layout, util
from cadastro_listados.comparacao import ALTERAR_TICKER, CONFERIR, DESATIVAR, Resultado
from cadastro_listados.montagem import Linha
from cadastro_listados.universo import IMPEDIMENTO

OK = "ok"
PARCIAL = "parcial"
INDISPONIVEL = "indisponível"
DESLIGADA = "desligada"
AUSENTE = "ausente"          # arquivo opcional de entrada que nao existe


@dataclass
class Fonte:
    nome: str
    entrega: str
    data: str = ""       # data do dado, AAAA-MM-DD
    status: str = OK
    detalhe: str = ""
    link: str = ""


@dataclass
class Produto:
    nome: str
    rotulo: str
    etapas: list[tuple[str, int]] = field(default_factory=list)   # o funil, em ordem
    ignorados: Counter = field(default_factory=Counter)           # o que ficou fora, por motivo


@dataclass
class Execucao:
    gerado_em: datetime
    funcionalidades: dict
    fontes: list[Fonte]
    produtos: list[Produto]
    linhas: list[Linha]
    resultado: Resultado
    prestadores: list[internos.Item] = field(default_factory=list)
    benchmarks: list[internos.Item] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    leitura: dict | None = None      # leitura por LLM, quando rodou: {assuntos: {rotulo: resumo}, modelo, uso}
    recorte: str = ""                # "" = todos os fundos; senao "fundos XP" ou "sem os fundos XP"
    fundos_xp: int | None = None     # no recorte, quantos fundos XP ha na execucao inteira

    # --- recorte XP ------------------------------------------------------------------------------

    def recortar(self, xp: bool) -> "Execucao":
        """A mesma execucao so com os fundos XP (`xp=True`) ou sem eles."""
        linhas = [l for l in self.linhas if bool(l.xp) == xp]
        do_recorte = {id(l) for l in linhas}
        r = self.resultado
        resultado = replace(
            r, novos=[l for l in r.novos if id(l) in do_recorte], impedidos=[l for l in r.impedidos if id(l) in do_recorte],
            cadastrados=[l for l in r.cadastrados if id(l) in do_recorte],
            atualizacoes=[a for a in r.atualizacoes if bool(a.get("xp")) == xp], acoes=[a for a in r.acoes if bool(a.get("xp")) == xp])
        rotulos = {l.rotulo for l in linhas}

        def itens(lista: list[internos.Item]) -> list[internos.Item]:
            return [replace(i, tickers=[t for t in i.tickers if t in rotulos]) for i in lista if rotulos & set(i.tickers)]

        return replace(self, linhas=linhas, resultado=resultado, prestadores=itens(self.prestadores),
                       benchmarks=itens(self.benchmarks), recorte="fundos XP" if xp else "sem os fundos XP",
                       fundos_xp=sum(1 for l in self.linhas if l.xp))

    @property
    def tem_conteudo(self) -> bool:
        return bool(self.linhas or self.resultado.atualizacoes or self.resultado.acoes)

    # --- contagens -------------------------------------------------------------------------------

    def situacao(self, linha: Linha) -> str:
        if linha.base is not None:
            return "Já cadastrado"
        return "Impedido" if linha.impedida else "Novo"

    def ocorrencias(self) -> list[dict]:
        """Uma linha por ativo e ocorrencia: impedimentos primeiro."""
        saida = []
        for linha in self.linhas:
            for o in linha.ocorrencias:
                saida.append({
                    "produto": linha.valores.get("fundo_tipo_produto", ""), "ticker": linha.rotulo,
                    "isin": linha.valores.get("isin", ""), "cnpj_classe": linha.valores.get("classe_cnpj") or util.cnpj_mascara(linha.ativo.cnpj_b3),
                    "razao_social": linha.valores.get("classe_razao_social") or linha.ativo.nome_b3,
                    "situacao": self.situacao(linha), "gravidade": o.gravidade, "ocorrencia": o.titulo,
                    "campo": layout.rotulo(o.campo) if o.campo in layout.POR_CHAVE else "", "motivo": o.motivo, "fontes": o.fontes})
        return sorted(saida, key=lambda o: (o["gravidade"] != IMPEDIMENTO, o["ocorrencia"], o["ticker"]))

    def por_ocorrencia(self, gravidade: str) -> list[tuple[str, int]]:
        """(ocorrencia, quantos ativos), da mais frequente para a menos."""
        contagem = Counter()
        for linha in self.linhas:
            for titulo in {o.titulo for o in linha.ocorrencias if o.gravidade == gravidade}:
                contagem[titulo] += 1
        return sorted(contagem.items(), key=lambda par: (-par[1], par[0]))

    def acoes(self, acao: str) -> list[dict]:
        return [a for a in self.resultado.acoes if a["acao"] == acao]

    def totais(self) -> list[tuple[str, int]]:
        r = self.resultado
        return [
            ("Ativos no universo", len(self.linhas)),
            ("Novos cadastros", len(r.novos)),
            ("Já cadastrados", len(r.cadastrados)),
            ("Ativos com atualização", len({(a["ticker"], a["isin"], a["cnpj_classe"]) for a in r.atualizacoes})),
            ("Campos a atualizar", len(r.atualizacoes)),
            ("Trocas de ticker", len(self.acoes(ALTERAR_TICKER))),
            ("Desativações", len(self.acoes(DESATIVAR))),
            ("A conferir (na base, fora do universo)", len(self.acoes(CONFERIR))),
            ("Impedidos", len(r.impedidos)),
            ("Fundos XP, em arquivo separado" if self.recorte == "sem os fundos XP" else "Fundos XP",
             self.fundos_xp if self.fundos_xp is not None else sum(1 for l in self.linhas if l.xp)),
        ]

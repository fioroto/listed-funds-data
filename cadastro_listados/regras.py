"""Campos derivados por regra da casa: XP, gestao, tributacao, fator de risco, estrategia e foco.

As tabelas moram em regras.toml para a pessoa refinar sem mexer no codigo;
este modulo so as aplica. O racional do fator de risco e da estrategia esta em
docs/racional-classificacao.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from cadastro_listados import util
from cadastro_listados.config import ErroDeConfiguracao

# O que a ANBIMA escreve quando nao tem o dado.
SEM_INFORMACAO = {"", "nd", "nao se aplica", "nao aplicavel", "outros", "indefinido", "n/a"}

# Prazo que o nome do indice diz, para separar os grupos de prazo na renda fixa. IMA-B 5 (ate 5
# anos) e IMA-B 5+ (acima) sao os cortes da ANBIMA. O nome diz o prazo de tres jeitos:
# - faixa: os vencimentos vao ate N anos ("N anos", "0 a 4 anos", DAP5, IMA-B 5, IMA-B 5+);
# - unico: um vencimento so (NTN-B 2035, IDEX B30 = NTN-B 2030, Prefixado DI 2033), contado de hoje;
# - duration: duration-alvo. ETFs Brasil e Marcelo Fayh, lidos em 09/12/2026, descrevem os indices
#   "B3 Tesouro IPCA Prazo N Anos" (NB0211, NB0511, NB1011) como duration constante de N anos.
# A ordem importa: "IMA B5 MAIS" tambem casa com o IMA-B 5, e "PRAZO 5 ANOS" com "5 ANOS".
_PRAZOS = (
    (re.compile(r"\bIMA ?B ?5 MAIS\b|\bULTRA ?LONGO\b"), "faixa", lambda m, ano: float("inf")),
    (re.compile(r"\bIMA ?B ?5\b"), "faixa", lambda m, ano: 5.0),
    (re.compile(r"\bPRAZO (\d{1,2}) ANOS\b"), "duration", lambda m, ano: float(m.group(1))),
    # "Teva ITBR Tesouro IPCA N Anos" tambem e duration-alvo: "duration da carteira constante em N anos"
    # nos regulamentos do 03BK11, do WEJR11 e do 10BK11 (lidos em 09/12/2026). Como faixa, o de 5 anos
    # iria para curto; pela duration, fica em varios prazos, como o B3 Tesouro IPCA Prazo 5 Anos. O do
    # GPCA11 (2 Anos) fixa o prazo medio da carteira, e nao a duration, em 2 anos: curto de qualquer forma.
    (re.compile(r"\bITBR TESOURO IPCA (\d{1,2}) ANOS\b"), "duration", lambda m, ano: float(m.group(1))),
    (re.compile(r"\b(\d{1,2}) A (\d{1,2}) ANOS\b"), "faixa", lambda m, ano: float(m.group(2))),
    (re.compile(r"\b(\d{1,2}) ANOS\b"), "faixa", lambda m, ano: float(m.group(1))),
    (re.compile(r"\bIDEX (?:NTN )?B ?(\d\d)\b"), "unico", lambda m, ano: float(2000 + int(m.group(1)) - ano)),
    (re.compile(r"\bDAP ?(\d{1,2})\b"), "faixa", lambda m, ano: float(m.group(1))),
    (re.compile(r"(?<!\d)(20[2-9]\d)(?!\d)"), "unico", lambda m, ano: float(int(m.group(1)) - ano)),
)


@dataclass(frozen=True)
class Prazo:
    """O prazo que o nome do indice diz: `anos` contados de hoje e o `tipo` (faixa, unico ou duration)."""
    anos: float
    tipo: str


@dataclass(frozen=True)
class Classificacao:
    """O que a regra de estrategia diz de um ativo; tudo vazio quando nenhuma regra casou."""
    fator: str = ""
    estrategia: str = ""
    foco: str = ""


@dataclass(frozen=True)
class _RegraDeEstrategia:
    padrao: re.Pattern | None
    tipo_anbima: str
    tipo_b3: str
    fator: str
    estrategia: str
    curto: str
    longo: str
    unico: str
    foco: str

    def casa(self, alvo: str, tipo_anbima: str, tipo_b3: str) -> bool:
        if self.padrao is None and not (self.tipo_anbima or self.tipo_b3):
            return False  # regra sem condicao nenhuma nao classifica
        if self.padrao is not None and not self.padrao.search(alvo):
            return False
        return all(not esperado or esperado == visto for esperado, visto in
                   ((self.tipo_anbima, tipo_anbima), (self.tipo_b3, tipo_b3)))


def informado(valor) -> str:
    """O texto, ou vazio quando e so um marcador de ausencia ("ND", "Nao se Aplica", "OUTROS")."""
    limpo = util.texto(valor)
    return "" if util.chave_texto(limpo) in SEM_INFORMACAO else limpo


def para_regra(*textos) -> str:
    """Maiusculas, sem acento e sem pontuacao: "S&P 500" vira "S P 500", como as expressoes esperam.

    O "+" vira MAIS em vez de sumir: sem isso "IMA-B 5+" (acima de 5 anos) e "IMA-B 5" (ate 5 anos)
    ficariam iguais.
    """
    junto = " | ".join(util.texto(t) for t in textos if util.texto(t)).replace("+", " MAIS ")
    return " ".join(re.sub(r"[^A-Z0-9|]", " ", util.sem_acento(junto).upper()).split())


def prazo_do_indice(alvo: str, hoje: date) -> Prazo | None:
    """O prazo que o texto (ja em `para_regra`) diz; None quando nao diz.

    O ano de vencimento conta pela diferenca de anos: em 2026 a NTN-B 2030 tem 4 anos.
    """
    for padrao, tipo, anos in _PRAZOS:
        achado = padrao.search(alvo)
        if achado:
            return Prazo(anos(achado, hoje.year), tipo)
    return None


def prazo_em_anos(alvo: str, hoje: date) -> float | None:
    """So os anos de `prazo_do_indice`."""
    prazo = prazo_do_indice(alvo, hoje)
    return prazo.anos if prazo else None


def _compilar(padrao: str, onde: str) -> re.Pattern:
    try:
        return re.compile(padrao, re.IGNORECASE)
    except re.error as exc:
        raise ErroDeConfiguracao(f"regras.toml {onde}: expressão inválida {padrao!r} ({exc})") from exc


class Regras:
    def __init__(self, dado: dict):
        xp = dado.get("xp") or {}
        self.xp_raizes = {util.so_digitos(r)[:8] for r in xp.get("raizes_cnpj") or []}
        self.xp_nomes = [_compilar(p, "[xp] padroes_nome") for p in xp.get("padroes_nome") or []]
        self.gestao_ativa = _compilar((dado.get("gestao") or {}).get("ativa") or r"(?!)", "[gestao] ativa")
        self.publicos = {util.chave_texto(k): v for k, v in (dado.get("publico_alvo") or {}).items()}
        self.sufixos = list((dado.get("sufixos") or {}).get("termos") or [])
        self.tributacoes = list(dado.get("tributacao") or [])
        self.fatores = [util.texto(f) for f in (dado.get("fatores") or {}).get("opcoes") or [] if util.texto(f)]
        prazo = dado.get("prazo") or {}
        self.limite_anos = float(prazo.get("limite_anos") or 5)
        self.duration_curto_ate = float(prazo.get("duration_curto_ate") or 3)
        self.duration_longo_desde = float(prazo.get("duration_longo_desde") or 8)
        if self.duration_curto_ate >= self.duration_longo_desde:
            raise ErroDeConfiguracao("regras.toml [prazo]: duration_curto_ate precisa ser menor que duration_longo_desde")
        self.estrategias = [self._regra(i, regra) for i, regra in enumerate(dado.get("estrategia") or [], 1)]
        # Cada estrategia pertence a um fator so: e o que permite comparar ETFs dentro do grupo.
        dono: dict[str, tuple[str, str, int]] = {}
        for i, regra in enumerate(self.estrategias, 1):
            for nome in filter(None, (regra.estrategia, regra.curto, regra.longo, regra.unico)):
                anterior = dono.setdefault(util.chave_texto(nome), (nome, regra.fator, i))
                if anterior[1] != regra.fator:
                    raise ErroDeConfiguracao(f"regras.toml [[estrategia]] nº {i}: a estratégia {nome!r} já é do fator "
                                             f"{anterior[1]!r} na regra nº {anterior[2]}; cada estratégia fica em um fator só")

    def _regra(self, i: int, regra: dict) -> _RegraDeEstrategia:
        onde = f"[[estrategia]] nº {i}"
        fator = util.texto(regra.get("fator"))
        if fator:
            canonico = {util.chave_texto(f): f for f in self.fatores}.get(util.chave_texto(fator))
            if not canonico:
                raise ErroDeConfiguracao(f"regras.toml {onde}: fator {fator!r} fora de [fatores] opcoes "
                                         f"({', '.join(self.fatores) or 'lista vazia'})")
            fator = canonico
        nomes = [util.texto(regra.get(c)) for c in ("estrategia", "curto", "longo", "unico")]
        if not fator and not any(nomes):
            raise ErroDeConfiguracao(f"regras.toml {onde}: falta o fator e a estratégia")
        if any(nomes[1:]) and not nomes[0]:
            raise ErroDeConfiguracao(f"regras.toml {onde}: curto, longo e unico pedem a estratégia de quando o prazo não aparece")
        if regra.get("categoria_b3"):
            # A categoria vinha do arquivo de instrumentos, que saiu em 10/12/2026: a B3 vem so do site.
            raise ErroDeConfiguracao(f"regras.toml {onde}: categoria_b3 não tem mais fonte (a B3 vem só do site); "
                                     "use tipo_b3, tipo_anbima ou padrao")
        padrao = _compilar(regra["padrao"], onde) if regra.get("padrao") else None
        return _RegraDeEstrategia(padrao, util.chave_texto(regra.get("tipo_anbima")), util.chave_texto(regra.get("tipo_b3")),
                                  fator, *nomes, util.texto(regra.get("foco")))

    # --- XP --------------------------------------------------------------------------------------

    def xp(self, prestadores: list[tuple[str, str, str]]) -> tuple[str, bool]:
        """(motivo de ser XP ou "", se o nome e XP mas a raiz ainda nao esta na tabela).

        `prestadores`: (papel, cnpj, nome) do administrador e da gestora.
        """
        for papel, cnpj, nome in prestadores:
            raiz = util.raiz_cnpj(cnpj)
            pelo_nome = any(p.search(util.sem_acento(util.texto(nome))) for p in self.xp_nomes)
            if raiz and raiz in self.xp_raizes:
                return f"{papel} {util.texto(nome) or util.cnpj_mascara(cnpj)} (raiz de CNPJ {raiz})", False
            if pelo_nome:
                return f"{papel} {util.texto(nome)} (pelo nome)", bool(raiz)
        return "", False

    # --- campos da classe ------------------------------------------------------------------------

    def gestao(self, padrao: str, tipo_anbima: str, nome: str) -> str:
        return "Ativa" if self.gestao_ativa.search(para_regra(tipo_anbima, nome)) else padrao

    def publico(self, tipo_investidor: str) -> str:
        return self.publicos.get(util.chave_texto(tipo_investidor), "")

    def sufixo_do_nome(self, razao_social: str) -> str:
        nome = util.chave_texto(razao_social)
        return "; ".join(t for t in self.sufixos if util.chave_texto(t) in nome)

    def tributacao(self, produto: str, tipo_anbima: str, da_anbima: str) -> dict:
        """{tipo, ir, iof, origem, validado}: o tipo da ANBIMA quando ela informa; senao o da regra."""
        do_produto = [r for r in self.tributacoes if r.get("produto") == produto]
        tipo, origem = informado(da_anbima), "ANBIMA"
        if not tipo:
            regra = next((r for r in do_produto if r.get("tipo_anbima")
                          and util.chave_texto(r["tipo_anbima"]) == util.chave_texto(tipo_anbima)), None)
            tipo, origem = (regra or {}).get("tipo", ""), "regra"
        descricao = next((r for r in do_produto if util.chave_texto(r.get("tipo")) == util.chave_texto(tipo)), {}) if tipo else {}
        return {"tipo": tipo, "ir": descricao.get("ir", ""), "iof": descricao.get("iof", ""), "origem": origem,
                "validado": bool(descricao.get("validado", False)) if descricao else True}

    def classificar(self, textos: list[str], tipo_anbima: str = "", tipo_b3: str = "",
                    hoje: date | None = None) -> Classificacao:
        """Fator de risco, estrategia e foco pela primeira regra que casar (ver regras.toml).

        `textos`: benchmark, razao social, nome comercial e nome de pregao. `hoje` conta o prazo dos
        indices de vencimento unico nas regras sem grupo `unico` (o Prefixado DI 2033 e longo em
        2026 e sera curto em 2028).
        """
        alvo = para_regra(*textos)
        tipo, da_b3 = util.chave_texto(tipo_anbima), util.chave_texto(tipo_b3)
        for regra in self.estrategias:
            if not regra.casa(alvo, tipo, da_b3):
                continue
            estrategia = regra.estrategia
            if regra.curto or regra.longo or regra.unico:
                estrategia = self._pelo_prazo(regra, prazo_do_indice(alvo, hoje or date.today()))
            return Classificacao(regra.fator, estrategia, regra.foco)
        return Classificacao()

    def _pelo_prazo(self, regra: _RegraDeEstrategia, prazo: Prazo | None) -> str:
        """O grupo de prazo da regra: vencimento unico, curto, longo ou, sem prazo no nome, varios prazos.

        Vencimento unico tem grupo proprio porque o par de um ETF de NTN-B 2050 e outro de 2050, nao um
        de IMA-B 5+. Duration-alvo entre os dois cortes de [prazo] fica em varios prazos: a carteira
        mistura vencimentos curtos e longos, como o IMA-B.
        """
        if prazo is None:
            return regra.estrategia
        if prazo.tipo == "unico" and regra.unico:
            return regra.unico
        if prazo.tipo == "duration":
            curto, longo = prazo.anos <= self.duration_curto_ate, prazo.anos >= self.duration_longo_desde
        else:
            curto = prazo.anos <= self.limite_anos
            longo = not curto
        return (regra.curto if curto else regra.longo if longo else "") or regra.estrategia

    def fator_valido(self, valor: str) -> bool:
        """O valor e uma das opcoes de [fatores] (sem caixa nem acento)."""
        return util.chave_texto(valor) in {util.chave_texto(f) for f in self.fatores}

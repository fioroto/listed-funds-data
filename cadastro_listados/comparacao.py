"""Compara o que as fontes dizem hoje com a base interna.

Saem daqui: os novos cadastros, as atualizacoes campo a campo, as trocas de
ticker e as desativacoes. Tres cuidados valem para tudo:
- valor novo vazio nunca apaga valor cadastrado;
- desativacao por ausencia so sai com a lista de fundos e a base de ISIN do
  site da B3 baixadas hoje e todas as fontes respondendo, e nunca em massa
  (trava de `limite_desativacoes`);
- o que falta em um ativo ja cadastrado e aviso, nao impedimento.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from cadastro_listados import anbima, cvm, internos, layout, util
from cadastro_listados.montagem import Linha
from cadastro_listados.regras import Regras
from cadastro_listados.universo import AVISO, IMPEDIMENTO, Ocorrencia

DESATIVAR = "Desativar"
ALTERAR_TICKER = "Alterar ticker"
CONFERIR = "Conferir"
# Base pequena: 1 desativacao em 5 linhas ja passa de 10%. Ate este numero a trava nao age.
MINIMO_DA_TRAVA = 3


def normal(chave: str, valor):
    """O valor na forma de comparar: so o que muda de verdade vira atualizacao."""
    if valor in ("", None):
        return ""
    tipo = layout.POR_CHAVE[chave].tipo
    if tipo == "cnpj":
        return util.cnpj(valor) or util.chave_texto(valor)
    if tipo == "data":
        return util.data_iso(valor) or util.chave_texto(valor)
    if tipo in ("numero", "inteiro"):
        n = util.numero(valor)
        return round(n, 4) if n is not None else util.chave_texto(valor)
    return util.chave_texto(valor)


@dataclass
class Evidencias:
    """O que as fontes dizem de um ativo que esta na base e nao esta no universo de hoje."""
    registro: cvm.Registro | None = None
    fotos: list[anbima.Foto] = field(default_factory=list)
    tickers_b3: set[str] = field(default_factory=set)   # tickers dos fundos da lista do site da B3
    # ISINs de cota ativos na base de ISIN do site, de fundo listado ou nao. Em 10/12/2026, 8 ETFs
    # negociados (USDB11, BNDX11...) estavam fora da lista de fundos: e o ISIN ativo que os segura em
    # "conferir" em vez de "desativar".
    isins_b3: set[str] = field(default_factory=set)
    siglas_listadas: set[str] = field(default_factory=set)
    dia_da_b3: str = ""           # dia da lista de fundos do site da B3
    por_ausencia: bool = False    # lista de fundos e base de ISIN de hoje, e todas as fontes respondendo
    sem_ausencia: str = ""        # por que a ausencia nao vale como evidencia nesta execucao

    def encerramento(self, b: dict) -> tuple[str, str, str]:
        """(motivo, fonte, data) quando a CVM ou a ANBIMA mostram o encerramento; senao tres vazios."""
        cnpj_classe, cnpj_fundo = util.cnpj(b.get("classe_cnpj")), util.cnpj(b.get("fundo_cnpj"))
        if self.registro is not None:
            for nivel, linha in (("classe", self.registro.classe_do_cnpj(cnpj_classe or cnpj_fundo)),
                                 ("fundo", self.registro.fundo_do_cnpj(cnpj_fundo or cnpj_classe))):
                if linha and cvm.encerrando(linha):
                    data = util.data_iso(linha.get("Data_Cancelamento")) or util.data_iso(linha.get("Data_Inicio_Situacao"))
                    return (f"{nivel} com situação “{util.texto(linha.get('Situacao'))}” na CVM", "CVM, registro_fundo_classe", data)
        for foto in self.fotos:
            par = foto.por_cnpj.get(cnpj_classe or cnpj_fundo)
            data = util.data_iso((par[1].get("data_encerramento_classe") or par[0].get("data_encerramento_fundo")) if par else "")
            if data:
                return "encerrado na ANBIMA", "ANBIMA, API de fundos", data
        return "", "", ""

    def na_b3(self, b: dict) -> bool:
        """O ticker ou a sigla ainda estao na lista de fundos do site da B3, ou o ISIN segue ativo na base de ISIN."""
        ticker, isin = util.texto(b.get("ticker")).upper(), util.texto(b.get("isin")).upper()
        return ticker in self.tickers_b3 or isin in self.isins_b3 or (bool(ticker) and ticker[:4] in self.siglas_listadas)


@dataclass
class Resultado:
    novos: list[Linha] = field(default_factory=list)
    impedidos: list[Linha] = field(default_factory=list)
    cadastrados: list[Linha] = field(default_factory=list)
    atualizacoes: list[dict] = field(default_factory=list)
    acoes: list[dict] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    fora_da_base: list[str] = field(default_factory=list)   # colunas do layout que a base nao tem (nao comparadas)

    @property
    def completos(self) -> list[Linha]:
        return sorted(self.novos + self.cadastrados, key=lambda l: l.rotulo)


def _cnpj_do_grupo(b: dict) -> str:
    return util.cnpj(b.get("classe_cnpj")) or util.cnpj(b.get("fundo_cnpj"))


def _casar(linhas: list[Linha], base: list[dict]) -> tuple[list[tuple[Linha, dict, str]], list[Linha], list[dict]]:
    """(pares com a regra do casamento, ativos sem par, linhas da base sem par).

    Os dois lados sao agrupados pelo CNPJ da classe. No grupo: par por ISIN,
    depois por ticker; sobrando uma linha de cada lado, e o mesmo ativo com
    ticker e ISIN trocados. As sobras entre grupos casam uma vez por ISIN (o
    CNPJ mudou, ou nao foi identificado hoje).
    """
    do_universo, da_base = defaultdict(list), defaultdict(list)
    for linha in linhas:
        do_universo[linha.ativo.cnpj_classe].append(linha)
    for b in base:
        da_base[_cnpj_do_grupo(b)].append(b)
    pares: list[tuple[Linha, dict, str]] = []
    sobra_n: list[Linha] = []
    sobra_b: list[dict] = []
    for cnpj in sorted(set(do_universo) | set(da_base)):
        ns, bs = list(do_universo.get(cnpj, [])), list(da_base.get(cnpj, []))
        if cnpj:
            for campo, regra in (("isin", "ISIN"), ("ticker", "ticker")):
                for n in list(ns):
                    valor = normal(campo, n.valores.get(campo))
                    b = next((b for b in bs if valor and normal(campo, b.get(campo)) == valor), None)
                    if b is not None:
                        pares.append((n, b, regra))
                        ns.remove(n)
                        bs.remove(b)
            if len(ns) == 1 and len(bs) == 1:
                pares.append((ns[0], bs[0], "única cota da classe"))
                ns, bs = [], []
        sobra_n += ns
        sobra_b += bs
    for n in list(sobra_n):
        isin = normal("isin", n.valores.get("isin"))
        b = next((b for b in sobra_b if isin and normal("isin", b.get("isin")) == isin), None)
        if b is not None:
            pares.append((n, b, "ISIN, com CNPJ diferente"))
            sobra_n.remove(n)
            sobra_b.remove(b)
    return pares, sobra_n, sobra_b


def _identidade(valores: dict) -> dict:
    return {"produto": util.texto(valores.get("fundo_tipo_produto")), "ticker": util.texto(valores.get("ticker")).upper(),
            "isin": util.texto(valores.get("isin")).upper(),
            "cnpj_classe": util.cnpj_mascara(valores.get("classe_cnpj")) or util.cnpj_mascara(valores.get("fundo_cnpj")),
            "razao_social": util.texto(valores.get("classe_razao_social")) or util.texto(valores.get("fundo_razao_social"))}


def comparar(linhas: list[Linha], base: internos.Base, evidencias: Evidencias, regras: Regras,
             limite: float = 0.10, desativacoes: bool = True) -> Resultado:
    resultado = Resultado()
    if not base.disponivel:
        linhas_da_base: list[dict] = []
    else:
        linhas_da_base = base.linhas
    pares, sem_par, sobras = _casar(linhas, linhas_da_base)
    comparaveis = [c for c in layout.CHAVES if c in base.colunas]
    if linhas_da_base:
        resultado.fora_da_base = [layout.rotulo(c) for c in layout.CHAVES if c not in base.colunas]

    for linha in sem_par:
        (resultado.impedidos if linha.impedida else resultado.novos).append(linha)

    for linha, b, regra in pares:
        linha.base, linha.casamento = b, regra
        resultado.cadastrados.append(linha)
        ticker_novo, ticker_base = normal("ticker", linha.valores.get("ticker")), normal("ticker", b.get("ticker"))
        troca = bool(ticker_novo and ticker_base and ticker_novo != ticker_base)
        if troca and desativacoes:
            resultado.acoes.append({
                **_identidade(linha.completo()), "acao": ALTERAR_TICKER, "ticker": util.texto(b.get("ticker")).upper(),
                "para": linha.valores["ticker"],
                "motivo": f"mesma classe (casada por {regra}); o ticker no site da B3 é outro",
                "evidencia": "B3, site: detalhe do fundo listado", "data": evidencias.dia_da_b3, "xp": bool(linha.xp)})
        if regra == "ISIN, com CNPJ diferente":
            linha.ocorrencias.append(Ocorrencia(AVISO, "CNPJ diferente do cadastrado", "o ISIN é o mesmo da base, mas o CNPJ da "
                                                f"classe mudou (base: {util.cnpj_mascara(_cnpj_do_grupo(b)) or 'vazio'})", "classe_cnpj"))
        for chave in comparaveis:
            if chave == "ticker" and troca and desativacoes:
                continue  # a troca de ticker sai na aba de desativacoes e tickers, nao como atualizacao de campo
            novo, cadastrado = linha.valores.get(chave), b.get(chave)
            if novo in ("", None) or normal(chave, novo) == normal(chave, cadastrado):
                continue
            coluna = layout.POR_CHAVE[chave]
            resultado.atualizacoes.append({
                **_identidade(linha.completo()), "bloco": coluna.bloco, "campo": coluna.titulo, "chave": chave,
                "cadastrado": cadastrado if cadastrado is not None else "", "novo": novo,
                "fonte": linha.origens.get(chave, ""), "xp": bool(linha.xp)})
        for ocorrencia in linha.ocorrencias:
            if ocorrencia.gravidade == IMPEDIMENTO:
                mantido = bool(ocorrencia.campo) and b.get(ocorrencia.campo) not in ("", None)
                ocorrencia.gravidade = AVISO
                ocorrencia.motivo += (" · ativo já cadastrado: mantido o valor da base" if mantido
                                      else " · ativo já cadastrado: não bloqueia as demais atualizações")

    if desativacoes and base.disponivel:
        _desativar(resultado, sobras, base, evidencias, regras, limite)
    if base.aviso:
        resultado.avisos.append(base.aviso)
    if base.de_outros_produtos:
        resultado.avisos.append(f"{util.contagem(base.de_outros_produtos, 'linha da base é', 'linhas da base são')} de produto "
                                "não habilitado e ficaram fora da comparação")
    if base.sem_tipo:
        resultado.avisos.append(f"{util.contagem(base.sem_tipo, 'linha da base está', 'linhas da base estão')} sem Tipo de "
                                "Produto: entram na comparação, mas não são desativadas por ausência")
    if resultado.fora_da_base:
        resultado.avisos.append(f"a base não tem {util.contagem(len(resultado.fora_da_base), 'coluna', 'colunas')} do "
                                "cadastro; elas não foram comparadas (lista na aba Resumo)")
    return resultado


def _desativar(resultado: Resultado, sobras: list[dict], base: internos.Base, evidencias: Evidencias, regras: Regras,
               limite: float) -> None:
    """As linhas da base sem par: desativar quando ha evidencia, conferir quando nao ha."""
    por_produto = Counter(util.chave_texto(b.get("fundo_tipo_produto")) for b in base.linhas)
    candidatas: list[dict] = []
    for b in sobras:
        if internos.inativa(b):
            continue
        identidade = _identidade(b)
        xp = bool(regras.xp([("Administrador", b.get("administrador"), ""), ("Gestora", b.get("gestora"), "")])[0])
        motivo, fonte, data = evidencias.encerramento(b)
        if motivo:
            candidatas.append({**identidade, "acao": DESATIVAR, "para": "", "motivo": motivo, "evidencia": fonte, "data": data, "xp": xp})
        elif not identidade["produto"]:
            candidatas.append({**identidade, "acao": CONFERIR, "para": "", "xp": xp, "evidencia": "", "data": "",
                               "motivo": "cadastrado e fora do universo de hoje; sem Tipo de Produto na base, não é desativado por ausência"})
        elif evidencias.na_b3(b):
            candidatas.append({**identidade, "acao": CONFERIR, "para": "", "xp": xp, "data": evidencias.dia_da_b3,
                               "evidencia": "B3, site: fundos listados e base de ISIN",
                               "motivo": "cadastrado e fora do universo de hoje, mas a sigla ou o ticker ainda estão na lista de "
                                         "fundos do site da B3 (em outro tipo de produto), ou o ISIN segue ativo na base de ISIN"})
        elif not evidencias.por_ausencia:
            candidatas.append({**identidade, "acao": CONFERIR, "para": "", "xp": xp, "evidencia": "", "data": "",
                               "motivo": f"saiu da B3, mas a ausência não vale nesta execução: {evidencias.sem_ausencia}"})
        else:
            candidatas.append({**identidade, "acao": DESATIVAR, "para": "", "xp": xp, "data": evidencias.dia_da_b3,
                               "evidencia": "B3, site: fundos listados e base de ISIN",
                               "motivo": "fora da lista de fundos do site da B3 e ISIN fora da base de ISIN (ou inativo)"})
    desativar = Counter(util.chave_texto(c["produto"]) for c in candidatas if c["acao"] == DESATIVAR)
    for produto, quantas in desativar.items():
        total = por_produto.get(produto, 0)
        if quantas > max(MINIMO_DA_TRAVA, limite * total):
            for c in candidatas:
                if c["acao"] == DESATIVAR and util.chave_texto(c["produto"]) == produto:
                    c["acao"], c["motivo"] = CONFERIR, f"trava de desativação em massa · {c['motivo']}"
            resultado.avisos.append(
                f"{quantas} de {total} ativos de {produto.upper()} seriam desativados de uma vez (mais de {limite:.0%} da base): "
                "nenhuma desativação saiu; confira a base e as fontes")
    resultado.acoes += sorted(candidatas, key=lambda c: (c["acao"] != DESATIVAR, c["ticker"]))

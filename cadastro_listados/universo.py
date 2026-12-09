"""Universo de um produto: ticker -> CNPJ -> fundo, classe e subclasse.

Nenhuma ligacao e escrita a mao: toda ela sai de uma fonte, e cada ativo
guarda a regra que o ligou. O que nao liga vira impedimento com o motivo.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from cadastro_listados import anbima, cvm, util

IMPEDIMENTO = "Impedimento"
AVISO = "Aviso"


@dataclass
class Ocorrencia:
    gravidade: str   # IMPEDIMENTO bloqueia o cadastro novo; AVISO nao bloqueia
    titulo: str      # "Sem ISIN", "Sem taxa na ANBIMA"...
    motivo: str
    campo: str = ""  # chave do layout, quando a ocorrencia e de um campo
    fontes: str = ""


@dataclass
class Ativo:
    produto: str
    ticker: str = ""
    isin: str = ""
    sigla: str = ""
    categoria_b3: str = ""
    tipo_b3: str = ""                    # tipo do fundo listado na B3: ETF, ETF-RF, ETF-CRIPTO, ETF-FII
    nome_b3: str = ""
    cnpj_b3: str = ""
    vinculo: str = ""                    # a regra que ligou o ticker ao CNPJ
    fundo: dict | None = None            # linhas do cadastro da CVM
    classe: dict | None = None
    subclasse: dict | None = None
    anb_fundo: dict | None = None        # detalhes da ANBIMA
    anb_classe: dict | None = None
    anb_subclasse: dict | None = None
    ocorrencias: list[Ocorrencia] = field(default_factory=list)

    @property
    def cnpj_classe(self) -> str:
        if self.classe:
            return util.cnpj(self.classe.get("CNPJ_Classe"))
        if self.anb_classe:
            return anbima.cnpj_da_classe(self.anb_fundo or {}, self.anb_classe)
        return self.cnpj_b3

    def impedir(self, titulo: str, motivo: str, campo: str = "", fontes: str = "") -> None:
        self.ocorrencias.append(Ocorrencia(IMPEDIMENTO, titulo, motivo, campo, fontes))

    def avisar(self, titulo: str, motivo: str, campo: str = "", fontes: str = "") -> None:
        self.ocorrencias.append(Ocorrencia(AVISO, titulo, motivo, campo, fontes))


def exclusivo(cfg: dict) -> bool:
    """Categoria so de ETF identifica o produto sozinha; FUNDS e dividida por FII, FIAgro, FIP...,
    e ai so a lista de fundos listados diz de que produto e a sigla."""
    return "FUNDS" not in {c.upper() for c in cfg["categorias_instrumento"]}


def cnpjs_procurados(cfg: dict, listados: dict[str, dict], registro: cvm.Registro | None) -> set[str]:
    """Os CNPJs a procurar na ANBIMA.

    O que a B3 informa e, pela CVM, o do fundo e os das classes dele. Em produto
    de categoria exclusiva entram tambem os fundos nao cancelados do tipo na CVM:
    BNDX11 e USDB11 negociavam em 11/11/2026 sem estar na lista de fundos da B3, e
    so o codigo B3 da ANBIMA liga esses tickers a um CNPJ.
    """
    procurados = {f["cnpj"] for f in listados.values() if f.get("cnpj")}
    if registro is None:
        return procurados
    if exclusivo(cfg) and cfg["tipos_cvm"]:
        procurados |= {util.cnpj(f.get("CNPJ_Fundo")) for f in registro.fundos.values()
                       if f.get("Tipo_Fundo") in cfg["tipos_cvm"] and cvm.viva(f)}
    for cnpj in list(procurados):
        classe = registro.classe_do_cnpj(cnpj)
        fundo = registro.fundos.get(classe["ID_Registro_Fundo"]) if classe else registro.fundo_do_cnpj(cnpj)
        if fundo:
            procurados.add(util.cnpj(fundo.get("CNPJ_Fundo")))
            procurados |= {util.cnpj(c.get("CNPJ_Classe")) for c in registro.classes_do_fundo(fundo["ID_Registro_Fundo"])}
    return procurados - {""}


def montar(produto: str, cfg: dict, base: list[dict], listados: dict[str, dict], registro: cvm.Registro | None,
           foto: anbima.Foto | None, dia_do_arquivo: str) -> tuple[list[Ativo], Counter]:
    """(ativos do produto, funil com o que ficou de fora e por que)."""
    funil: Counter = Counter()
    por_sigla: dict[str, list[dict]] = {}
    for instrumento in base:
        por_sigla.setdefault(instrumento["asst"], []).append(instrumento)
    so_do_produto = exclusivo(cfg)
    ativos: list[Ativo] = []

    def novo(instrumento: dict | None, sigla: str, listado: dict | None) -> Ativo:
        ativo = Ativo(produto, sigla=sigla, nome_b3=(listado or {}).get("pregao") or (listado or {}).get("nome", ""),
                      cnpj_b3=(listado or {}).get("cnpj", ""), tipo_b3=(listado or {}).get("tipo", ""))
        if instrumento:
            ativo.ticker, ativo.isin, ativo.categoria_b3 = instrumento["ticker"], instrumento["isin"], instrumento["categoria"]
        if ativo.cnpj_b3:
            ativo.vinculo = "sigla do fundo listado na B3 (Asst = acronym)"
        return ativo

    for sigla, listado in sorted(listados.items()):
        instrumentos = por_sigla.get(sigla, [])
        if not instrumentos:
            # Arquivo de instrumentos atrasado nao pode esconder listagem nova.
            ativo = novo(None, sigla, listado)
            ativo.impedir("Sem ISIN", f"fundo listado na B3 ({sigla}), mas sem cota no arquivo de instrumentos "
                          f"de {util.data_br(dia_do_arquivo)}", "isin", "B3, arquivo de instrumentos")
            ativos.append(ativo)
            funil["listado fora do arquivo de instrumentos"] += 1
            continue
        for instrumento in instrumentos:
            if instrumento["negociado"]:
                ativos.append(novo(instrumento, sigla, listado))
            else:
                funil["ainda sem negociação"] += 1
    for sigla, instrumentos in sorted(por_sigla.items()):
        if sigla in listados:
            continue
        for instrumento in instrumentos:
            if not instrumento["negociado"]:
                funil["ainda sem negociação"] += 1
            elif so_do_produto:
                ativos.append(novo(instrumento, sigla, None))
                funil["negociado sem fundo listado na B3"] += 1
            else:
                funil["cota de outro tipo de fundo"] += 1

    da_b3 = {f["cnpj"] for f in listados.values() if f.get("cnpj")}
    for ativo in ativos:
        _ligar_cnpj(ativo, cfg, registro, foto, da_b3)
        if registro is not None and ativo.cnpj_b3:
            _resolver(ativo, cfg, registro, foto)
        elif registro is None and ativo.cnpj_b3:
            ativo.impedir("Fonte indisponível", "o cadastro da CVM não pôde ser baixado nem lido do disco nesta execução: ficam "
                          "sem fonte os dados do fundo e da classe", "fundo_cnpj", "CVM, registro_fundo_classe")
        if foto is not None and ativo.anb_classe is None and ativo.cnpj_classe in foto.por_cnpj:
            ativo.anb_fundo, ativo.anb_classe = foto.por_cnpj[ativo.cnpj_classe]
    return ativos, funil


def mesmo_codigo(codigo_b3, ativo: Ativo) -> bool:
    """O codigo B3 da ANBIMA e o do ativo. A ANBIMA grava o ticker (BOVA11) ou so a sigla (BLFT, BOL5, BPRE
    em 08/12/2026), entao os dois valem."""
    codigo = util.texto(codigo_b3).upper()
    return bool(codigo) and codigo in (ativo.ticker, ativo.sigla)


def _ligar_cnpj(ativo: Ativo, cfg: dict, registro, foto, da_b3: set[str]) -> None:
    """Sem CNPJ da B3, tenta o codigo B3 da ANBIMA (foi ele que ligou o BNDX11 no etf-monitor).

    Travas: uma unica classe com aquele codigo; o CNPJ dela tem de existir na
    CVM com o tipo do produto; e nao pode ser o CNPJ de outro fundo listado na
    B3. Codigo errado na ANBIMA nao pode criar ligacao: em 08/12/2026 ela
    registrava BOVB11 na classe do B5MB11 e BDEF11 na do BCIC11.
    """
    if ativo.cnpj_b3 or not ativo.ticker:
        return
    candidatos = {}
    for codigo in (ativo.ticker, ativo.sigla):
        for fundo, classe, _ in (foto.por_ticker.get(codigo, []) if foto and codigo else []):
            candidatos[anbima.cnpj_da_classe(fundo, classe)] = (fundo, classe)
    if len(candidatos) == 1:
        cnpj = next(iter(candidatos))
        na_cvm = (registro.classe_do_cnpj(cnpj) or registro.fundo_do_cnpj(cnpj)) if registro else None
        do_fundo = registro.fundos.get(na_cvm.get("ID_Registro_Fundo", "")) if na_cvm else None
        tipo = (do_fundo or na_cvm or {}).get("Tipo_Fundo", "")
        if cnpj and cnpj not in da_b3 and na_cvm and (not cfg["tipos_cvm"] or tipo in cfg["tipos_cvm"]):
            ativo.cnpj_b3, ativo.vinculo = cnpj, "código B3 da ANBIMA (codigo_b3 = ticker)"
            return
    ativo.impedir("CNPJ não identificado", f"a B3 não informa o CNPJ de {ativo.ticker} e o código B3 da ANBIMA não o liga "
                  "a uma única classe registrada na CVM", "fundo_cnpj", "B3, fundos listados; ANBIMA")


def _resolver(ativo: Ativo, cfg: dict, registro: cvm.Registro, foto) -> None:
    classe = registro.classe_do_cnpj(ativo.cnpj_b3)
    if classe:
        fundo = registro.fundos.get(classe["ID_Registro_Fundo"])
    else:
        fundo = registro.fundo_do_cnpj(ativo.cnpj_b3)
        if not fundo:
            ativo.impedir("Fora do cadastro da CVM", f"o CNPJ {util.cnpj_mascara(ativo.cnpj_b3)} não está no registro de "
                          f"fundos nem no de classes de {util.data_br(registro.data)}", "fundo_cnpj", "CVM, registro_fundo_classe")
            return
        vivas = registro.classes_do_fundo(fundo["ID_Registro_Fundo"])
        todas = registro.classes_do_fundo(fundo["ID_Registro_Fundo"], so_vivas=False)
        if len(vivas) == 1:
            classe = vivas[0]
        elif len(vivas) > 1:
            ligadas = [c for c in vivas if mesmo_codigo(_ticker_na_anbima(foto, util.cnpj(c.get("CNPJ_Classe"))), ativo)]
            classe = ligadas[0] if len(ligadas) == 1 else None
            if classe is None:
                ativo.impedir("Classe não identificada", f"o fundo tem {len(vivas)} classes e nenhuma está ligada ao ticker "
                              f"{ativo.ticker} pelo código B3 da ANBIMA", "classe_cnpj", "CVM; ANBIMA")
        elif todas:
            classe = max(todas, key=lambda c: c.get("Data_Registro") or "")  # so canceladas: a mais recente explica a situacao
        else:
            ativo.impedir("Classe não identificada", "o fundo não tem classe no cadastro da CVM", "classe_cnpj", "CVM")
    ativo.fundo, ativo.classe = fundo, classe
    tipo = (fundo or {}).get("Tipo_Fundo", "")
    if cfg["tipos_cvm"] and tipo and tipo not in cfg["tipos_cvm"]:
        ativo.avisar("Tipo na CVM diferente do produto", f"a CVM registra o fundo como {tipo}; o produto espera "
                     f"{', '.join(cfg['tipos_cvm'])}", "fundo_tipo_produto", "CVM")
    for nivel, linha in (("fundo", fundo), ("classe", classe)):
        if not linha:
            continue
        situacao, desde = util.texto(linha.get("Situacao")), util.data_br(linha.get("Data_Inicio_Situacao"))
        if cvm.encerrando(linha):
            ativo.impedir("Situação na CVM", f"{nivel} {situacao.lower()}" + (f" desde {desde}" if desde else "")
                          + ", ainda listado na B3", f"{nivel}_status", "CVM")
            break
        if situacao and util.chave_texto(situacao) != cvm.NORMAL:
            ativo.avisar("Situação na CVM", f"{nivel} em {situacao.lower()}" + (f" desde {desde}" if desde else ""),
                         f"{nivel}_status", "CVM")
            break
    if classe:
        _subclasse(ativo, registro, foto)


def _ticker_na_anbima(foto, cnpj_classe: str) -> str:
    par = foto.por_cnpj.get(cnpj_classe) if foto else None
    return util.texto(((par[1].get("perfil_complementar") or {}).get("codigo_b3")) if par else "").upper()


def _subclasse(ativo: Ativo, registro: cvm.Registro, foto) -> None:
    """A subclasse so entra quando uma fonte a liga ao ticker; a CVM nao da CNPJ nem ticker de subclasse."""
    vivas = registro.subclasses(ativo.classe["ID_Registro_Classe"])
    if not vivas:
        return
    da_anbima = [(f, c, s) for codigo in dict.fromkeys((ativo.ticker, ativo.sigla)) if codigo
                 for f, c, s in (foto.por_ticker.get(codigo, []) if foto else []) if s is not None]
    if len(da_anbima) == 1:
        ativo.anb_fundo, ativo.anb_classe, ativo.anb_subclasse = da_anbima[0]
        nome = util.chave_texto(ativo.anb_subclasse.get("nome_comercial_subclasse"))
        ativo.subclasse = next((s for s in vivas if util.chave_texto(s.get("Denominacao_Social")) == nome), None)
        if ativo.subclasse is None and len(vivas) == 1:
            ativo.subclasse = vivas[0]
    elif len(vivas) == 1:
        ativo.subclasse = vivas[0]
    else:
        ativo.impedir("Subclasse não identificada", f"a classe tem {len(vivas)} subclasses e nenhuma está ligada ao ticker "
                      f"{ativo.ticker}", "eh_subclasse", "CVM; ANBIMA")

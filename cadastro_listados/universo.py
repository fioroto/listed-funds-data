"""Universo de um produto: fundo listado no site da B3 -> CNPJ -> fundo, classe e subclasse.

A identificacao vem so do site da B3: entra todo fundo da lista de fundos
listados dos tipos do produto, negociado ou nao, com CNPJ e ticker do detalhe
do fundo e ISIN da base de ISIN. Nenhuma ligacao e escrita a mao; o que falta
vira impedimento com o motivo.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from cadastro_listados import anbima, b3, cvm, util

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
    tipo_b3: str = ""                    # tipo do fundo listado na B3: ETF, ETF-RF, ETF-CRIPTO, ETF-FII
    nome_b3: str = ""
    cnpj_b3: str = ""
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


def cnpjs_procurados(listados: dict[str, dict], registro: cvm.Registro | None) -> set[str]:
    """Os CNPJs a procurar na ANBIMA: o que o site da B3 informa e, pela CVM, o do fundo e os das classes dele."""
    procurados = {f["cnpj"] for f in listados.values() if f.get("cnpj")}
    if registro is None:
        return procurados
    for cnpj in list(procurados):
        classe = registro.classe_do_cnpj(cnpj)
        fundo = registro.fundos.get(classe["ID_Registro_Fundo"]) if classe else registro.fundo_do_cnpj(cnpj)
        if fundo:
            procurados.add(util.cnpj(fundo.get("CNPJ_Fundo")))
            procurados |= {util.cnpj(c.get("CNPJ_Classe")) for c in registro.classes_do_fundo(fundo["ID_Registro_Fundo"])}
    return procurados - {""}


def montar(produto: str, cfg: dict, listados: dict[str, dict], isins: b3.BaseIsin | None, registro: cvm.Registro | None,
           foto: anbima.Foto | None) -> list[Ativo]:
    """Um ativo por fundo da lista do site da B3, sem filtro de negociacao."""
    ativos: list[Ativo] = []
    for sigla, listado in sorted(listados.items()):
        ativo = Ativo(produto, ticker=util.texto(listado.get("ticker")).upper(), sigla=sigla,
                      nome_b3=listado.get("pregao") or listado.get("nome", ""), cnpj_b3=listado.get("cnpj", ""),
                      tipo_b3=listado.get("tipo", ""))
        nota = util.texto(listado.get("nota_ticker"))
        if not ativo.ticker:
            ativo.impedir("Sem ticker", f"{nota or 'o detalhe do fundo não traz o código de negociação'} (sigla {sigla})",
                          "ticker", "B3, site: detalhe do fundo listado")
        elif nota:
            ativo.avisar("Código de negociação fora do padrão", nota, "ticker", "B3, site: detalhe do fundo listado")
        _isin(ativo, isins)
        ativos.append(ativo)

    for ativo in ativos:
        if not ativo.cnpj_b3:
            ativo.impedir("CNPJ não identificado", f"o detalhe do fundo {ativo.sigla} no site da B3 não trouxe o CNPJ",
                          "fundo_cnpj", "B3, site: detalhe do fundo listado")
        elif registro is not None:
            _resolver(ativo, cfg, registro, foto)
        else:
            ativo.impedir("Fonte indisponível", "o cadastro da CVM não pôde ser baixado nem lido do disco nesta execução: ficam "
                          "sem fonte os dados do fundo e da classe", "fundo_cnpj", "CVM, registro_fundo_classe")
        if foto is not None and ativo.anb_classe is None and ativo.cnpj_classe in foto.por_cnpj:
            ativo.anb_fundo, ativo.anb_classe = foto.por_cnpj[ativo.cnpj_classe]
    return ativos


def _isin(ativo: Ativo, isins: b3.BaseIsin | None) -> None:
    """O ISIN da cota: o unico de tipo CTF, ativo, cujo codigo de emissor e a sigla (um so em cada um dos
    252 ETFs listados em 10/12/2026)."""
    fonte = "B3, site: base de ISIN"
    if isins is None:
        ativo.impedir("Fonte indisponível", "a base de ISIN da B3 não pôde ser baixada nem lida do disco nesta execução",
                      "isin", fonte)
        return
    achados = isins.da_sigla(ativo.sigla)
    if len(achados) == 1:
        ativo.isin = achados[0]
    elif not achados:
        ativo.impedir("Sem ISIN", f"a base de ISIN da B3 de {util.data_br(isins.data)} não tem ISIN de cota ativo do emissor "
                      f"{ativo.sigla}", "isin", fonte)
    else:
        ativo.impedir("ISIN não identificado", f"a base de ISIN da B3 de {util.data_br(isins.data)} tem "
                      f"{len(achados)} ISINs de cota ativos do emissor {ativo.sigla} ({', '.join(achados)})", "isin", fonte)


def mesmo_codigo(codigo_b3, ativo: Ativo) -> bool:
    """O codigo B3 da ANBIMA e o do ativo. A ANBIMA grava o ticker (BOVA11) ou so a sigla (BLFT, BOL5, BPRE
    em 08/12/2026), entao os dois valem."""
    codigo = util.texto(codigo_b3).upper()
    return bool(codigo) and codigo in (ativo.ticker, ativo.sigla)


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
                              f"{ativo.ticker or ativo.sigla} pelo código B3 da ANBIMA", "classe_cnpj", "CVM; ANBIMA")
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

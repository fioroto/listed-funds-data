"""Linha de comando: `rodar` gera as planilhas e o relatorio; `conferir` testa configuracao e fontes.

    python -m cadastro_listados rodar
    python -m cadastro_listados conferir

Este e o unico modulo que encadeia as etapas e que decide, pelas chaves de
`[funcionalidades]`, o que roda. Uma fonte que falha nao derruba as outras: a
etapa registra o motivo, o relatorio mostra a fonte como indisponivel e
nenhuma desativacao por ausencia e emitida.
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from cadastro_listados import (anbima, b3, comparacao, config, cvm, cvm_portal, indice, internos, layout, llm, manual,
                               montagem, planilha, relatorio, taxa, universo, util, xlsx)
from cadastro_listados.execucao import AUSENTE, DESLIGADA, INDISPONIVEL, OK, PARCIAL, Execucao, Fonte, Produto
from cadastro_listados.rede import FonteIndisponivel, Rede
from cadastro_listados.regras import Regras
from cadastro_listados.universo import AVISO, IMPEDIMENTO, Ocorrencia

ENTRADA_CLASSIFICACOES = "entrada/classificacoes.xlsx"
ARQUIVO_LEITURAS = "indice.csv"
ARQUIVO_TAXAS = "taxa.csv"
# assunto -> (funcionalidade que liga a leitura por LLM, rotulo nas saidas)
ASSUNTOS = {"indice": ("indice_por_llm", "Índice"), "taxa": ("taxa_por_llm", "Taxa")}


class SemUniverso(Exception):
    """Sem o arquivo de instrumentos da B3 nao ha ticker nem ISIN: a execucao nao tem o que montar."""


@dataclass
class _Estado:
    fontes: list[Fonte] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    sem_ausencia: list[str] = field(default_factory=list)   # motivos para a ausencia na B3 nao valer como evidencia


# --- etapas --------------------------------------------------------------------------------------


def _instrumentos(cfg, rede: Rede, hoje: date, estado: _Estado) -> tuple[dict, list[dict]]:
    pasta, nome = cfg.pasta("dados") / "b3", "B3 · arquivo de instrumentos"
    entrega = "ticker, ISIN, categoria e mercado de cada instrumento negociado"
    try:
        arquivo = b3.instrumentos(rede, pasta, hoje, cfg.fontes["janela_instrumentos_dias"], cfg.ligada("aceitar_arquivo_parcial_b3"))
        status, detalhe = OK, f"arquivo {arquivo['status'].lower()}"
    except FonteIndisponivel as exc:
        arquivo = b3.em_disco(pasta)
        if arquivo is None:
            estado.fontes.append(Fonte(nome, entrega, "", INDISPONIVEL, str(exc), b3.PAGINA_ARQUIVOS))
            raise SemUniverso(f"a B3 não entregou o arquivo de instrumentos ({exc}) e não há arquivo em disco") from None
        status, detalhe = PARCIAL, f"a B3 não respondeu hoje ({exc}); usado o arquivo final que estava em disco"
        estado.sem_ausencia.append("o arquivo de instrumentos da B3 não foi baixado hoje")
    if arquivo["status"] != "Final":
        status = PARCIAL
        estado.sem_ausencia.append("o arquivo de instrumentos é parcial")
    if arquivo.get("parcial_mais_novo"):
        detalhe += f"; o de {util.data_br(arquivo['parcial_mais_novo'])} ainda está parcial"
    atraso = util.dias_uteis_entre(arquivo["dia"], hoje)
    if atraso > cfg.fontes["alerta_instrumentos_dias_uteis"]:
        detalhe += f"; {atraso} dias úteis de atraso"
        estado.avisos.append(f"o arquivo de instrumentos final mais novo da B3 é de {util.data_br(arquivo['dia'])} ({atraso} dias úteis "
                             "atrás): fundo listado depois dessa data sai impedido por “Sem ISIN”")
    estado.fontes.append(Fonte(nome, entrega, arquivo["dia"].isoformat(), status, detalhe, b3.PAGINA_ARQUIVOS))
    return arquivo, b3.ler_instrumentos(arquivo["caminho"])


def _cadastro_da_cvm(cfg, rede: Rede, hoje: date, estado: _Estado) -> cvm.Registro | None:
    pasta, nome = cfg.pasta("dados") / "cvm", "CVM · cadastro de fundo, classe e subclasse"
    entrega = "razão social, datas, situação, administrador, gestora, auditor e subclasses (registro_fundo_classe)"
    status, detalhe = OK, "arquivo do dia"
    try:
        caminho = cvm.baixar(rede, pasta, hoje)
    except FonteIndisponivel as exc:
        caminho = cvm.mais_recente(pasta)
        status = PARCIAL if caminho else INDISPONIVEL
        detalhe = f"download falhou ({exc})" + ("; usado o arquivo que estava em disco" if caminho else "")
        estado.sem_ausencia.append("o cadastro da CVM não foi baixado hoje")
    try:
        registro = cvm.ler(caminho) if caminho else None
    except (FonteIndisponivel, OSError, ValueError) as exc:
        registro, status, detalhe = None, INDISPONIVEL, f"arquivo ilegível ({exc})"
        estado.sem_ausencia.append("o cadastro da CVM não pôde ser lido")
    estado.fontes.append(Fonte(nome, entrega, registro.data if registro else "", status, detalhe, cvm.PAGINA))
    return registro


def _listados(cfg, rede: Rede, hoje: date, nome: str, produto: dict, estado: _Estado) -> dict[str, dict]:
    pasta, rotulo = cfg.pasta("dados") / "b3", f"B3 · fundos listados ({nome})"
    entrega = "sigla e CNPJ de cada fundo listado, por tipo: " + ", ".join(produto["tipos_b3"])
    try:
        listados = b3.fundos_listados(rede, pasta, produto["tipos_b3"], hoje, cfg.fontes["validade_listados_dias"])
        sem_cnpj = sum(1 for f in listados.values() if not f.get("cnpj"))
        detalhe = util.contagem(len(listados), "fundo", "fundos") + (f"; {sem_cnpj} sem CNPJ no detalhe" if sem_cnpj else "")
        estado.fontes.append(Fonte(rotulo, entrega, b3.data_dos_listados(pasta, produto["tipos_b3"]) or hoje.isoformat(),
                                   PARCIAL if sem_cnpj else OK, detalhe, b3.PAGINA_LISTADOS))
    except FonteIndisponivel as exc:
        listados = b3.listados_em_disco(pasta, produto["tipos_b3"])
        estado.sem_ausencia.append("a lista de fundos da B3 não respondeu")
        estado.fontes.append(Fonte(rotulo, entrega, "", PARCIAL if listados else INDISPONIVEL,
                                   f"a API não respondeu ({exc})" + ("; usada a lista que estava em disco" if listados else ""),
                                   b3.PAGINA_LISTADOS))
    return listados


def _foto_da_anbima(cfg, sessao: anbima.Sessao | None, hoje: date, nome: str, produto: dict, procurados: set[str],
                    estado: _Estado) -> tuple[anbima.Foto | None, str]:
    rotulo = f"ANBIMA · API de Fundos v2 ({nome})"
    entrega = "códigos ANBIMA, nomes comerciais, classificação, tributação, taxas, tipo de investidor e link do regulamento"
    if not cfg.ligada("anbima"):
        estado.fontes.append(Fonte(rotulo, entrega, "", DESLIGADA, "funcionalidades.anbima = false", anbima.DOCUMENTACAO))
        return None, "desligada"
    if sessao is None:
        estado.fontes.append(Fonte(rotulo, entrega, "", INDISPONIVEL, "credencial ausente: preencha credenciais.toml [anbima] ou "
                                   "as variáveis ANBIMA_CLIENT_ID e ANBIMA_CLIENT_SECRET", anbima.DOCUMENTACAO))
        estado.sem_ausencia.append("a ANBIMA está sem credencial")
        return None, "indisponivel"
    try:
        bruta = anbima.capturar(sessao, cfg.pasta("dados") / "anbima", nome, produto["tipos_anbima"], produto["varrer_anbima"],
                                procurados, hoje, cfg.fontes["validade_varredura_dias"])
    except FonteIndisponivel as exc:
        estado.fontes.append(Fonte(rotulo, entrega, "", INDISPONIVEL, str(exc), anbima.DOCUMENTACAO))
        estado.sem_ausencia.append("a ANBIMA não respondeu")
        return None, "indisponivel"
    falhas = int(bruta.get("falhas") or 0)
    detalhe = util.contagem(len(bruta.get("detalhes") or {}), "fundo com detalhe", "fundos com detalhe")
    estado.fontes.append(Fonte(rotulo, entrega, bruta.get("capturado_em", ""), PARCIAL if falhas else OK,
                               detalhe + (f"; {falhas} detalhes falharam" if falhas else ""), anbima.DOCUMENTACAO))
    return anbima.Foto(bruta), "ok"


def _classificacoes(cfg, estado: _Estado) -> manual.Classificacoes | None:
    nome, entrega = "Classificações da casa", "Classificação XP e Risco Gênio (input manual); Classificação Patrimonial só quando a casa troca a da regra"
    if not cfg.ligada("classificacoes_da_casa"):
        estado.fontes.append(Fonte(nome, entrega, "", DESLIGADA, "funcionalidades.classificacoes_da_casa = false"))
        return None
    caminho = cfg.caminho(ENTRADA_CLASSIFICACOES)
    try:
        lidas = manual.ler(caminho)
    except xlsx.PlanilhaInvalida as exc:
        estado.fontes.append(Fonte(nome, entrega, "", INDISPONIVEL, str(exc)))
        estado.avisos.append(f"classificações da casa não lidas: {exc}")
        return None
    if lidas is None:
        estado.fontes.append(Fonte(nome, entrega, "", AUSENTE, f"{ENTRADA_CLASSIFICACOES} não existe"))
        estado.avisos.append(f"{ENTRADA_CLASSIFICACOES} não existe: Classificação XP e Risco Gênio saíram vazias (a Classificação "
                             "Patrimonial saiu pela regra); preencha saidas/modelo-classificacoes.xlsx e salve com esse nome")
        return None
    detalhe = util.contagem(lidas.linhas, "linha classificada", "linhas classificadas")
    if lidas.repetidas:
        detalhe += f"; {lidas.repetidas} chaves repetidas com valores diferentes (valeu a última linha)"
    estado.fontes.append(Fonte(nome, entrega, "", OK, detalhe))
    return lidas


def _leitor_de_regulamento(cfg, rede: Rede, estado: _Estado) -> tuple[llm.Cliente | None, dict[str, str]]:
    """(cliente do LLM ou None, por assunto: por que nao ha leitura quando nao ha)."""
    ligados = {assunto: cfg.ligada(chave) for assunto, (chave, _) in ASSUNTOS.items()}
    desligada = {assunto: f"a leitura do regulamento por LLM está desligada (funcionalidades.{chave})"
                 for assunto, (chave, _) in ASSUNTOS.items()}
    if not any(ligados.values()):
        return None, desligada
    falta = llm.o_que_falta(cfg.llm, cfg.segredos.obter("llm_chave"))
    if not falta and importlib.util.find_spec("pypdf") is None:
        falta = "o pacote pypdf não está instalado"
    if falta:
        estado.avisos.append(f"leitura do regulamento por LLM ligada, mas não executada: {falta}")
        return None, {a: f"a leitura do regulamento por LLM não rodou ({falta})" if ligados[a] else desligada[a] for a in ligados}
    return (llm.Cliente(cfg.llm, cfg.segredos.obter("llm_chave"), rede),
            {a: "o regulamento não foi lido nesta execução" if ligados[a] else desligada[a] for a in ligados})


def _pre_cadastros(cfg, rede: Rede, linhas: list[montagem.Linha], estado: _Estado) -> tuple[list[internos.Item], list[internos.Item]]:
    """Consulta (e cadastra, se configurado) cada prestador e cada benchmark de todos os fundos."""
    prestadores: dict[str, internos.Item] = {}
    benchmarks: dict[str, internos.Item] = {}
    for linha in linhas:
        for papel, cnpj, nome in linha.prestadores:
            item = prestadores.setdefault(util.cnpj(cnpj), internos.Item(util.cnpj(cnpj), nome))
            item.nome = item.nome or nome
            if papel not in item.papeis:
                item.papeis.append(papel)
            if linha.rotulo not in item.tickers:  # administrador e gestora do mesmo fundo: o fundo conta uma vez
                item.tickers.append(linha.rotulo)
        nome = util.texto(linha.valores.get("benchmark"))
        if nome:
            benchmarks.setdefault(util.compacto(nome), internos.Item(util.compacto(nome), nome)).tickers.append(linha.rotulo)
    for nome, itens, entrega in (("prestadores", prestadores, "administradores, gestoras e auditores já cadastrados"),
                                 ("benchmarks", benchmarks, "índices já cadastrados")):
        porta = internos.Porta(nome, cfg, rede)
        internos.verificar(porta, list(itens.values()))
        situacoes = [i.situacao for i in itens.values()]
        falhas = sum(1 for s in situacoes if s in (internos.FALHA_NA_CONSULTA, internos.FALHA_NO_CADASTRO))
        status = AUSENTE if porta.ausente else (DESLIGADA if porta.modo == "desligado" else (PARCIAL if falhas else OK))
        detalhe = porta.aviso or (f"modo {porta.modo}; {util.contagem(len(itens), 'item verificado', 'itens verificados')}"
                                  + ("; cadastro automático ligado" if porta.cadastra else ""))
        estado.fontes.append(Fonte(f"Base interna · {nome}", entrega, "", status, detalhe))
        if porta.aviso:
            estado.avisos.append(porta.aviso)
    campo_do_papel = {papel: chave for chave, papel in layout.PRESTADORES}
    for linha in linhas:
        dependencias = [(papel, prestadores[util.cnpj(cnpj)], campo_do_papel[papel]) for papel, cnpj, _ in linha.prestadores]
        nome = util.texto(linha.valores.get("benchmark"))
        if nome:
            dependencias.append(("Benchmark", benchmarks[util.compacto(nome)], "benchmark"))
        for papel, item, campo in dependencias:
            descricao = f"{papel} {item.nome or util.cnpj_mascara(item.chave)}"
            if item.situacao == internos.A_CADASTRAR:
                linha.ocorrencias.append(Ocorrencia(AVISO, "Pré-cadastro pendente", f"{descricao} ainda não está na base: cadastre "
                                                    "antes de subir o fundo (aba Pré-cadastros)", campo, "base interna"))
            elif item.situacao == internos.FALHA_NO_CADASTRO:
                linha.ocorrencias.append(Ocorrencia(IMPEDIMENTO, "Pré-cadastro falhou", f"{descricao}: o cadastro automático "
                                                    f"devolveu erro ({item.detalhe})", campo, "base interna"))
            elif item.situacao == internos.FALHA_NA_CONSULTA:
                linha.ocorrencias.append(Ocorrencia(AVISO, "Pré-cadastro não verificado", f"{descricao}: a consulta à base interna "
                                                    f"falhou ({item.detalhe})", campo, "base interna"))
    return list(prestadores.values()), list(benchmarks.values())


# --- a execucao ----------------------------------------------------------------------------------


def executar(cfg, hoje: date, agora: datetime, dizer=print) -> tuple[Execucao, list[tuple[Path, str]]]:
    """Roda todas as etapas e grava as saidas. Devolve a execucao e [(arquivo, o que e)]."""
    rede, regras, estado = Rede(cfg.rede), Regras(cfg.regras), _Estado()
    dados = cfg.pasta("dados")

    dizer("B3: arquivo de instrumentos...")
    arquivo, instrumentos = _instrumentos(cfg, rede, hoje, estado)
    dizer("CVM: cadastro de fundo, classe e subclasse...")
    registro = _cadastro_da_cvm(cfg, rede, hoje, estado)
    sessao = None
    if cfg.ligada("anbima") and cfg.segredos.tem("anbima_client_id", "anbima_client_secret"):
        sessao = anbima.Sessao(rede, cfg.fontes["anbima_url"], cfg.segredos.obter("anbima_client_id"),
                               cfg.segredos.obter("anbima_client_secret"))
    da_casa = _classificacoes(cfg, estado)
    leituras = indice.Leituras(cfg.pasta("leituras") / ARQUIVO_LEITURAS)
    leituras_taxa = taxa.Leituras(cfg.pasta("leituras") / ARQUIVO_TAXAS)
    cliente, sem_leitura = _leitor_de_regulamento(cfg, rede, estado)
    resumos: dict[str, dict] = {}

    def somar(assunto: str, resumo: dict) -> None:
        if resumo["parou"]:
            estado.avisos.append(f"leitura por LLM ({ASSUNTOS[assunto][1].lower()}) interrompida: {resumo['parou']}")
        anterior = resumos.get(assunto)
        resumos[assunto] = resumo if anterior is None else {
            k: (v + resumo[k] if isinstance(v, int) else v or resumo[k]) for k, v in anterior.items()}

    produtos: list[Produto] = []
    linhas: list[montagem.Linha] = []
    fotos: list[anbima.Foto] = []
    siglas_listadas: set[str] = set()
    for nome, produto in cfg.produtos.items():
        dizer(f"{nome}: fundos listados na B3...")
        base, ignorados = b3.ativos_base(instrumentos, set(produto["categorias_instrumento"]), produto["renda_fixa_t1"])
        listados = _listados(cfg, rede, hoje, nome, produto, estado)
        siglas_listadas |= set(listados)
        dizer(f"{nome}: ANBIMA...")
        procurados = universo.cnpjs_procurados(produto, listados, registro)
        foto, anbima_estado = _foto_da_anbima(cfg, sessao, hoje, nome, produto, procurados, estado)
        if foto is not None:
            fotos.append(foto)
        ativos, funil = universo.montar(nome, produto, base, listados, registro, foto, arquivo["dia"].isoformat())
        motivos: dict[str, dict[str, str]] = {"indice": {}, "taxa": {}}
        pasta_regulamentos = dados / "regulamentos"
        if cliente is not None and cfg.ligada("indice_por_llm"):
            dizer(f"{nome}: leitura do índice nos regulamentos por LLM...")
            resumo = indice.ler_pendentes(ativos, leituras, cliente, sessao, rede, pasta_regulamentos, produto["tipos_cvm"], hoje, dizer)
            motivos["indice"] = resumo.pop("motivos")
            somar("indice", resumo)
        if cliente is not None and cfg.ligada("taxa_por_llm") and cfg.ligada("taxa_do_regulamento"):
            if anbima_estado == "indisponivel":  # sem a ANBIMA toda classe pareceria sem taxa: le na proxima execucao
                sem_leitura["taxa"] = "a ANBIMA não respondeu nesta execução e a taxa do regulamento não foi lida"
            else:
                dizer(f"{nome}: leitura da taxa nos regulamentos por LLM...")
                resumo = taxa.ler_pendentes(ativos, leituras_taxa, cliente, sessao, rede, pasta_regulamentos, produto["tipos_cvm"], hoje, dizer)
                motivos["taxa"] = resumo.pop("motivos")
                somar("taxa", resumo)
        for ativo in ativos:
            cnpj = ativo.cnpj_classe
            benchmark = indice.decidir(ativo, leituras.de(cnpj) if cnpj else None, motivos["indice"].get(cnpj) or sem_leitura["indice"])
            taxas = taxa.decidir(ativo, leituras_taxa.de(cnpj) if cnpj else None, motivos["taxa"].get(cnpj) or sem_leitura["taxa"],
                                 anbima_estado, cfg.ligada("taxa_do_regulamento"))
            casa = da_casa.de(ativo.ticker, ativo.isin, cnpj) if da_casa is not None else None
            linhas.append(montagem.montar_linha(ativo, produto, regras, casa, benchmark, anbima_estado, taxas, hoje))
        fora = ignorados + Counter_de(funil, ("ainda sem negociação", "cota de outro tipo de fundo"))
        produtos.append(Produto(nome, produto["rotulo"], [
            ("cotas-base no arquivo de instrumentos", len(base)),
            ("já negociadas", sum(1 for i in base if i["negociado"])),
            ("fundos listados na B3", len(listados)),
            ("ativos no universo", len(ativos)),
            ("ligados ao cadastro da CVM", sum(1 for a in ativos if a.classe is not None)),
            ("encontrados na ANBIMA", sum(1 for a in ativos if a.anb_classe is not None)),
        ], fora))

    cnpjs_de_hoje = {l.ativo.cnpj_classe for l in linhas} - {""}
    cache = sum(1 for cnpj in cnpjs_de_hoje if indice.que_vale(leituras.de(cnpj)))
    estado.fontes.append(Fonte("Leituras do regulamento (benchmark)", "o índice que o fundo acompanha, com documento, página e trecho",
                               "", OK if len(leituras) else INDISPONIVEL,
                               f"{util.contagem(len(leituras), 'leitura', 'leituras')} em leituras/{ARQUIVO_LEITURAS}, {cache} com índice "
                               f"para ativos de hoje; " + ("LLM ligado" if cliente is not None and cfg.ligada("indice_por_llm")
                                                           else sem_leitura["indice"])))
    if cfg.ligada("taxa_do_regulamento"):
        com_taxa = sum(1 for cnpj in cnpjs_de_hoje if taxa.que_vale(leituras_taxa.de(cnpj)))
        usadas = sum(1 for l in linhas if (l.origens.get("taxa_global") or "").startswith("regulamento"))
        estado.fontes.append(Fonte("Leituras do regulamento (taxa)", "a taxa da classe quando a ANBIMA não dá percentual único, com "
                                   "documento, página e trecho", "", OK if len(leituras_taxa) else INDISPONIVEL,
                                   f"{util.contagem(len(leituras_taxa), 'leitura', 'leituras')} em leituras/{ARQUIVO_TAXAS}, {com_taxa} com "
                                   f"taxa para ativos de hoje, {util.contagem(usadas, 'usada', 'usadas')} no lugar da ANBIMA; "
                                   + ("LLM ligado" if cliente is not None and cfg.ligada("taxa_por_llm") else sem_leitura["taxa"])))
    else:
        estado.fontes.append(Fonte("Leituras do regulamento (taxa)", "a taxa da classe quando a ANBIMA não dá percentual único",
                                   "", DESLIGADA, "funcionalidades.taxa_do_regulamento = false"))

    dizer("Pré-cadastros: prestadores e benchmarks...")
    prestadores, benchmarks = _pre_cadastros(cfg, rede, linhas, estado)

    dizer("Base interna: comparação...")
    base_interna = internos.ler_base(cfg, rede)
    estado.fontes.append(Fonte("Base interna · ativos cadastrados", "o que já está cadastrado, para separar novo, atualização e desativação",
                               "", DESLIGADA if base_interna.modo == "desligado" else (
                                   AUSENTE if base_interna.ausente else (OK if base_interna.disponivel else INDISPONIVEL)),
                               f"modo {base_interna.modo}" + (f"; {base_interna.origem}" if base_interna.origem else "")
                               + ("; não existe" if base_interna.ausente else
                                  f"; {util.contagem(len(base_interna.linhas), 'linha', 'linhas')}")))
    evidencias = comparacao.Evidencias(
        registro=registro, fotos=fotos, siglas_listadas=siglas_listadas, dia_do_arquivo=arquivo["dia"].isoformat(),
        tickers_b3={(i.get("TckrSymb") or "").strip().upper() for i in instrumentos} - {""},
        isins_b3={(i.get("ISIN") or "").strip().upper() for i in instrumentos} - {""},
        por_ausencia=not estado.sem_ausencia, sem_ausencia="; ".join(dict.fromkeys(estado.sem_ausencia)))
    resultado = comparacao.comparar(linhas, base_interna, evidencias, regras, cfg.fontes["limite_desativacoes"], cfg.ligada("desativacoes"))

    a_validar = sorted({r.get("tipo", "") for r in regras.tributacoes if r.get("produto") in cfg.produtos and not r.get("validado")})
    if a_validar:
        estado.avisos.append("Descrição IR e Descrição IOF são valores iniciais de regras.toml ainda não validados "
                             f"(tributações: {', '.join(a_validar)}); valide o texto e marque validado = true")
    leitura = None
    if resumos:
        leitura = {"assuntos": {ASSUNTOS[a][1]: resumos[a] for a in ASSUNTOS if a in resumos},
                   "modelo": cliente.nome, "uso": dict(cliente.uso)}
    execucao = Execucao(agora, dict(cfg.funcionalidades), estado.fontes, produtos, linhas, resultado, prestadores, benchmarks,
                        estado.avisos, leitura)
    return execucao, _gravar(cfg, execucao, hoje, completa=not estado.sem_ausencia, dizer=dizer)


def Counter_de(contagem, chaves: tuple[str, ...]):
    """So as chaves pedidas de um Counter (as que ficaram de fora do cadastro)."""
    return type(contagem)({c: contagem[c] for c in chaves if contagem.get(c)})


def _gravar(cfg, execucao: Execucao, hoje: date, completa: bool, dizer=print) -> list[tuple[Path, str]]:
    saidas, dia = cfg.pasta("saidas"), hoje.isoformat()
    arquivos: list[tuple[Path, str]] = []
    separar = cfg.ligada("relatorio_xp")
    principal = execucao.recortar(xp=False) if separar else execucao
    arquivos.append((planilha.gravar(principal, saidas / f"cadastro-listados-{dia}.xlsx"),
                     "Planilha de cadastro (10 abas)" + (", sem os fundos XP" if separar else "")))
    if separar:
        da_xp = execucao.recortar(xp=True)
        if da_xp.tem_conteudo:
            arquivos.append((planilha.gravar(da_xp, saidas / f"cadastro-listados-xp-{dia}.xlsx"),
                             "As mesmas abas, só com fundos de administradora ou gestora XP"))
    arquivos.append((planilha.gravar_modelo(execucao.linhas, saidas / "modelo-classificacoes.xlsx"),
                     "Modelo das classificações da casa, para preencher e salvar em entrada/classificacoes.xlsx"))
    relatorio_html = saidas / f"relatorio-{dia}.html"
    relatorio.gravar(execucao, relatorio_html, [(caminho.name, o_que) for caminho, o_que in arquivos])
    arquivos.append((relatorio_html, "Relatório do processo"))
    internos.gravar_retrato(cfg, hoje, [linha.completo() for linha in execucao.resultado.completos], completa)
    return arquivos


def rodar(cfg, hoje: date, dizer=print) -> int:
    try:
        execucao, arquivos = executar(cfg, hoje, datetime.now().replace(microsecond=0), dizer)
    except SemUniverso as exc:
        dizer(f"ERRO: {exc}. Rode `python -m cadastro_listados conferir` para ver o que a rede bloqueia.")
        return 2
    dizer("")
    dizer(relatorio.titulo(execucao))
    for rotulo, quantidade in execucao.totais():
        dizer(f"  {rotulo:42} {util.milhar(quantidade):>7}")
    for titulo, quantidade in execucao.por_ocorrencia(IMPEDIMENTO):
        dizer(f"  impedimento · {titulo:28} {util.milhar(quantidade):>7}")
    for aviso in execucao.avisos + execucao.resultado.avisos:
        dizer(f"  aviso: {aviso}")
    dizer("")
    for caminho, o_que in arquivos:
        dizer(f"  {caminho}  ({o_que})")
    return 0


# --- conferir ------------------------------------------------------------------------------------


def conferir(cfg, hoje: date, dizer=print) -> int:
    """Testa configuracao, credenciais (so a presenca), proxy, TLS e o alcance de cada fonte. Nao grava nada."""
    rede = Rede({**cfg.rede, "tentativas": 2})
    resultados: list[tuple[str, str, str]] = []

    def testar(nome: str, funcao) -> None:
        try:
            resultados.append((nome, "OK", funcao() or ""))
        except FonteIndisponivel as exc:
            resultados.append((nome, "FALHA", str(exc) + (" [bloqueio da rede]" if exc.bloqueio_de_rede else "")))
        except Exception as exc:  # noqa: BLE001 - o conferir mostra qualquer erro em vez de parar no primeiro
            resultados.append((nome, "FALHA", f"{type(exc).__name__}: {exc}"))

    def informar(nome: str, estado: str, detalhe: str) -> None:
        resultados.append((nome, estado, detalhe))

    informar("config.toml e regras.toml", "OK", "produtos habilitados: " + ", ".join(cfg.produtos))
    informar("Python e pacotes", "OK" if importlib.util.find_spec("openpyxl") else "FALHA",
             f"Python {sys.version_info.major}.{sys.version_info.minor}; openpyxl "
             + ("instalado" if importlib.util.find_spec("openpyxl") else "AUSENTE") + "; pypdf "
             + ("instalado" if importlib.util.find_spec("pypdf") else "ausente (só a leitura por LLM precisa)"))
    proxies = urllib.request.getproxies()
    informar("Proxy", "OK", (f"[rede] proxy configurado" if cfg.rede.get("proxy") else
                             ("do sistema: " + ", ".join(sorted(proxies)) if proxies else "nenhum")))

    def b3_arquivos() -> str:
        resposta = rede.pedir("GET", b3.URL_TOKEN, params={"fileName": b3.ARQUIVO, "date": hoje.isoformat()}, ausente=(400, 404))
        return "respondeu" + ("" if resposta else " (sem arquivo para hoje, o que é normal: a execução recua até o final mais novo)")

    def b3_listados() -> str:
        tipo = next(iter(cfg.produtos.values()))["tipos_b3"][0]
        dado = b3._chamar(rede, "GetListFunds", {"language": "pt-br", "typeFund": tipo, "pageNumber": 1, "pageSize": 20})
        return f"{len((dado or {}).get('results') or [])} fundos na primeira página de {tipo}"

    def cvm_dados() -> str:
        resposta = rede.abrir("GET", cvm.URL_REGISTRO)
        with resposta:
            return "respondeu" if resposta.read(4)[:2] == b"PK" else "respondeu, mas não com um zip"

    testar("B3 · arquivo de instrumentos", b3_arquivos)
    testar("B3 · fundos listados", b3_listados)
    testar("CVM · dados abertos", cvm_dados)

    if not cfg.ligada("anbima"):
        informar("ANBIMA", "DESLIGADA", "funcionalidades.anbima = false")
    elif not cfg.segredos.tem("anbima_client_id", "anbima_client_secret"):
        informar("ANBIMA", "FALHA", "credencial ausente: credenciais.toml [anbima] ou ANBIMA_CLIENT_ID e ANBIMA_CLIENT_SECRET")
    else:
        def da_anbima() -> str:
            sessao = anbima.Sessao(rede, cfg.fontes["anbima_url"], cfg.segredos.obter("anbima_client_id"), cfg.segredos.obter("anbima_client_secret"))
            tipo = next(iter(cfg.produtos.values()))["tipos_anbima"][0]
            dado = sessao.pedir(sessao.url + anbima.CAMINHO, params={"tipo-fundo": tipo, "size": 1, "page": 0}).json() or {}
            return f"token aceito; {util.milhar(dado.get('totalSize') or 0)} fundos do tipo {tipo}"
        testar("ANBIMA · token e lista", da_anbima)

    if not (cfg.ligada("indice_por_llm") or cfg.ligada("taxa_por_llm")):
        informar("LLM (leitura do regulamento)", "DESLIGADA", "funcionalidades.indice_por_llm e taxa_por_llm = false")
    else:
        falta = llm.o_que_falta(cfg.llm, cfg.segredos.obter("llm_chave"))
        if not falta and importlib.util.find_spec("pypdf") is None:
            falta = "o pacote pypdf não está instalado"
        informar("LLM (leitura do regulamento)", "FALHA" if falta else "OK",
                 falta or f"configurado ({cfg.llm['formato']}, {cfg.llm['modelo']}) para "
                 + " e ".join(rotulo.lower() for chave, rotulo in ASSUNTOS.values() if cfg.ligada(chave))
                 + "; a chamada não é testada aqui para não gastar")
        testar("CVM · portal (reserva do regulamento)", lambda: "respondeu" if cvm_portal.buscar(rede, "10406511000161", []) else "respondeu sem o fundo de teste")

    for nome, caminho in (("Classificações da casa", ENTRADA_CLASSIFICACOES), ("Base interna", cfg.interno["base"].get("arquivo") or ""),
                          ("Lista de prestadores", cfg.interno["prestadores"].get("arquivo") or ""),
                          ("Lista de benchmarks", cfg.interno["benchmarks"].get("arquivo") or "")):
        modo = {"Base interna": cfg.interno["base"]["modo"], "Lista de prestadores": cfg.interno["prestadores"]["modo"],
                "Lista de benchmarks": cfg.interno["benchmarks"]["modo"]}.get(nome, "arquivo")
        if modo != "arquivo":
            informar(nome, "INFO", f"modo {modo}")
        elif caminho:
            existe = cfg.caminho(caminho).is_file()
            informar(nome, "OK" if existe else "INFO", f"{caminho} " + ("encontrado" if existe else "não existe (a execução roda sem ele e avisa)"))
    informar("Leituras do regulamento", "OK", f"{len(indice.Leituras(cfg.pasta('leituras') / ARQUIVO_LEITURAS))} em leituras/{ARQUIVO_LEITURAS}; "
             f"{len(taxa.Leituras(cfg.pasta('leituras') / ARQUIVO_TAXAS))} em leituras/{ARQUIVO_TAXAS}")

    largura = max(len(nome) for nome, _, _ in resultados)
    for nome, situacao, detalhe in resultados:
        dizer(f"{nome:{largura}}  {situacao:9}  {detalhe}")
    falhas = sum(1 for _, situacao, _ in resultados if situacao == "FALHA")
    dizer("")
    dizer("Tudo certo para rodar." if not falhas else f"{util.contagem(falhas, 'item falhou', 'itens falharam')}: veja o detalhe acima.")
    return 1 if falhas else 0


# --- entrada -------------------------------------------------------------------------------------


def principal(argumentos: list[str] | None = None) -> int:
    for saida in (sys.stdout, sys.stderr):  # console antigo do Windows nao pode derrubar a execucao por causa de um acento
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(errors="replace")
    analisador = argparse.ArgumentParser(prog="python -m cadastro_listados", description="Cadastro de ETF e demais fundos listados.")
    analisador.add_argument("comando", choices=("rodar", "conferir"), help="rodar gera as planilhas e o relatório; conferir testa configuração e fontes")
    analisador.add_argument("--raiz", help="pasta do config.toml (padrão: a pasta atual ou a do projeto)")
    analisador.add_argument("--hoje", help="data de referência AAAA-MM-DD (padrão: hoje)")
    opcoes = analisador.parse_args(argumentos)
    try:
        cfg = config.carregar(opcoes.raiz)
        hoje = date.fromisoformat(opcoes.hoje) if opcoes.hoje else date.today()
    except (config.ErroDeConfiguracao, ValueError) as exc:
        print(f"ERRO de configuração: {exc}")
        return 1
    return rodar(cfg, hoje) if opcoes.comando == "rodar" else conferir(cfg, hoje)

"""Relatorio HTML da execucao, no padrao visual executivo da XP.

Um arquivo so, que abre sem rede: o CSS e o logo de `recursos/` vao embutidos.
A pagina e estatica (sem script): manchetes, leituras e fontes aparecem sem
rolar; o detalhe de cada bloco fica recolhido.
"""
from __future__ import annotations

import html
from collections import Counter
from pathlib import Path

from cadastro_listados import internos, layout, util
from cadastro_listados.comparacao import ALTERAR_TICKER, CONFERIR, DESATIVAR
from cadastro_listados.execucao import AUSENTE, DESLIGADA, INDISPONIVEL, OK, Execucao
from cadastro_listados.universo import AVISO, IMPEDIMENTO

RECURSOS = Path(__file__).resolve().parent / "recursos"
LINHAS_POR_TABELA = 400


def _e(valor) -> str:
    return html.escape(util.texto(valor), quote=True)


def _n(valor) -> str:
    return util.milhar(valor)


def _juntar(partes: list[str]) -> str:
    partes = [p for p in partes if p]
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " e " + partes[-1] if partes else ""


def _tabela(cabecalho: list[str], linhas: list[list], numericas: tuple[int, ...] = (), vazio: str = "Nenhum registro.") -> str:
    """Tabela estatica; `numericas` sao as posicoes alinhadas a direita. Celula ja em HTML vem como tupla ("html", texto)."""
    if not linhas:
        return f'<p class="empty">{_e(vazio)}</p>'

    def celula(valor, indice: int) -> str:
        conteudo = valor[1] if isinstance(valor, tuple) else _e(valor)
        return f'<td class="num">{conteudo}</td>' if indice in numericas else f"<td>{conteudo}</td>"

    topo = "".join(f'<th scope="col"{" class=num" if i in numericas else ""}>{_e(t)}</th>' for i, t in enumerate(cabecalho))
    corpo = "".join("<tr>" + "".join(celula(v, i) for i, v in enumerate(linha)) + "</tr>" for linha in linhas[:LINHAS_POR_TABELA])
    sobra = len(linhas) - LINHAS_POR_TABELA
    nota = f'<p class="nota">Mais {_n(sobra)} linhas na planilha.</p>' if sobra > 0 else ""
    return f'<div class="table-scroll"><table><thead><tr>{topo}</tr></thead><tbody>{corpo}</tbody></table></div>{nota}'


def _painel(ancora: str, titulo: str, lead: str, corpo: str, aberto: bool = False) -> str:
    return (f'<section class="panel" id="{ancora}"><details{" open" if aberto else ""}><summary><h2>{_e(titulo)}</h2>'
            f'<span class="panel-lead">{_e(lead)}</span></summary><div class="panel-body">{corpo}</div></details></section>')


def _kpi(ancora: str, rotulo: str, valor: str, nota: str, comparacao: str = "") -> str:
    comp = f'<span class="kpi-comp">{_e(comparacao)}</span>' if comparacao else ""
    return (f'<a class="kpi" href="#{ancora}"><span class="kpi-label">{_e(rotulo)}</span><span class="kpi-value">{_e(valor)}</span>'
            f'<span class="kpi-note">{_e(nota)}</span>{comp}</a>')


def _pill(status: str) -> tuple[str, str]:
    classe = {OK: "ok", INDISPONIVEL: "unavailable", DESLIGADA: "off", AUSENTE: "off"}.get(status, "partial")
    return "html", f'<span class="pill {classe}">{_e(status)}</span>'


def _fonte_com_link(fonte) -> tuple[str, str]:
    nome = _e(fonte.nome)
    return "html", f'<a href="{html.escape(fonte.link, quote=True)}">{nome}</a>' if fonte.link.startswith("http") else nome


def titulo(e: Execucao) -> str:
    """A leitura da execucao em uma frase, calculada dos dados."""
    r = e.resultado
    atualizar = len({(a["ticker"], a["isin"], a["cnpj_classe"]) for a in r.atualizacoes})
    partes = [util.contagem(len(r.novos), "novo cadastro", "novos cadastros")]
    if atualizar:
        partes.append(util.contagem(atualizar, "ativo a atualizar", "ativos a atualizar"))
    if e.acoes(DESATIVAR):
        partes.append(util.contagem(len(e.acoes(DESATIVAR)), "desativação", "desativações"))
    if e.acoes(ALTERAR_TICKER):
        partes.append(util.contagem(len(e.acoes(ALTERAR_TICKER)), "troca de ticker", "trocas de ticker"))
    partes.append(util.contagem(len(r.impedidos), "impedido", "impedidos"))
    produtos = _juntar([p.rotulo for p in e.produtos])
    return f"{_juntar(partes)} em {util.contagem(len(e.linhas), 'ativo', 'ativos')} de {produtos}"


def _visao_executiva(e: Execucao) -> str:
    r = e.resultado
    impedimentos = e.por_ocorrencia(IMPEDIMENTO)
    atualizar = len({(a["ticker"], a["isin"], a["cnpj_classe"]) for a in r.atualizacoes})
    xp = [l for l in e.linhas if l.xp]
    kpis = [
        _kpi("novos", "Novos cadastros", _n(len(r.novos)), "sem cadastro na base e sem impedimento",
             f"{_n(len(r.cadastrados))} já cadastrados"),
        _kpi("atualizacoes", "Atualizações", _n(atualizar), f"{util.contagem(len(r.atualizacoes), 'campo alterado', 'campos alterados')}"),
        _kpi("desativacoes", "Desativações e tickers", _n(len(e.acoes(DESATIVAR)) + len(e.acoes(ALTERAR_TICKER))),
             f"{_n(len(e.acoes(DESATIVAR)))} a desativar · {_n(len(e.acoes(ALTERAR_TICKER)))} com ticker novo",
             f"{_n(len(e.acoes(CONFERIR)))} a conferir" if e.acoes(CONFERIR) else ""),
        _kpi("impedimentos", "Impedidos", _n(len(r.impedidos)), "ativos novos que não podem ser cadastrados",
             f"Maior motivo: {impedimentos[0][0]}, {_n(impedimentos[0][1])}" if impedimentos else ""),
        _kpi("xp", "Fundos XP", _n(len(xp)), "administradora ou gestora XP · arquivo separado"),
    ]
    leituras = []
    for produto in e.produtos:
        etapas = " · ".join(f"{_n(n)} {_e(rotulo)}" for rotulo, n in produto.etapas)
        leituras.append((f"Universo · {produto.rotulo}", "", etapas))
    if impedimentos:
        leituras.append(("Impedimentos", "ativos por motivo", " · ".join(f"{_e(t)} {_n(n)}" for t, n in impedimentos[:6])))
    pendentes = Counter(i.situacao for i in e.prestadores + e.benchmarks)
    if pendentes:
        leituras.append(("Pré-cadastros", "prestadores e benchmarks", " · ".join(f"{_e(s)} {_n(n)}" for s, n in pendentes.most_common())))
    origem = Counter((l.origens.get("benchmark") or "sem benchmark").split(" (")[0] for l in e.linhas)
    leituras.append(("Benchmark", "de onde veio o índice", " · ".join(f"{_e(o)} {_n(n)}" for o, n in origem.most_common())))
    origem = Counter((l.origens.get("taxa_global") or "sem taxa").split(" (")[0] for l in e.linhas)
    leituras.append(("Taxa Global", "de onde veio a taxa", " · ".join(f"{_e(o)} {_n(n)}" for o, n in origem.most_common())))
    linhas_leituras = "".join(
        f'<tr><th scope="row"><span class="topico">{_e(tema)}</span><small class="prazo">{_e(prazo)}</small></th><td>{texto}</td></tr>'
        for tema, prazo, texto in leituras)
    fontes = _tabela(["Fonte", "Data do dado", "Status"],
                     [[_fonte_com_link(f), util.data_br(f.data) or "–", _pill(f.status)] for f in e.fontes])
    return (f'<section id="visao-executiva" aria-label="Visão executiva"><div class="kpis">{"".join(kpis)}</div>'
            f'<div class="exec-grid"><section class="exec-card"><h2>Principais leituras</h2>'
            f'<table class="leituras"><tbody>{linhas_leituras}</tbody></table></section>'
            f'<section class="exec-card"><h2>Fontes desta execução</h2>{fontes}'
            f'<p class="nota">Data do dado: o dia a que o arquivo ou a consulta se refere. Detalhe de cada fonte no painel Fontes.</p>'
            f'</section></div></section>')


def _ativos(linhas, e: Execucao, com_motivo: bool = False) -> list[list]:
    saida = []
    for l in sorted(linhas, key=lambda l: l.rotulo):
        v = l.completo()
        linha = [l.rotulo, v.get("isin") or "–", v.get("classe_cnpj") or util.cnpj_mascara(l.ativo.cnpj_b3) or "–",
                 v.get("classe_razao_social") or l.ativo.nome_b3, "XP" if l.xp else ""]
        if com_motivo:
            linha.append("; ".join(dict.fromkeys(o.titulo for o in l.ocorrencias if o.gravidade == IMPEDIMENTO)))
        saida.append(linha)
    return saida


def _paineis(e: Execucao, arquivos: list[tuple[str, str]]) -> str:
    r = e.resultado
    paineis = []
    cab = ["Ticker", "ISIN", "CNPJ da classe", "Razão social da classe", "XP"]
    paineis.append(_painel("novos", "Novos cadastros", f"{util.contagem(len(r.novos), 'ativo pronto', 'ativos prontos')} para o "
                           "cadastro; as 58 colunas estão na planilha.", _tabela(cab, _ativos(r.novos, e), vazio="Nenhum ativo novo.")))
    por_campo = Counter((a["bloco"], a["campo"]) for a in r.atualizacoes)
    paineis.append(_painel("atualizacoes", "Atualizações", f"{util.contagem(len(r.atualizacoes), 'campo mudou', 'campos mudaram')} "
                           "em ativos já cadastrados; valor novo vazio nunca apaga o cadastrado.",
                           _tabela(["Bloco", "Campo", "Ativos"], [[b, c, _n(n)] for (b, c), n in por_campo.most_common()], (2,),
                                   "Nenhuma atualização.")))
    paineis.append(_painel("desativacoes", "Desativações e tickers",
                           f"{_n(len(e.acoes(DESATIVAR)))} a desativar · {_n(len(e.acoes(ALTERAR_TICKER)))} com ticker novo · "
                           f"{_n(len(e.acoes(CONFERIR)))} a conferir.",
                           _tabela(["Ação", "Ticker", "Novo ticker", "CNPJ da classe", "Motivo", "Evidência", "Data"],
                                   [[a["acao"], a["ticker"] or "–", a["para"], a["cnpj_classe"], a["motivo"], a["evidencia"],
                                     util.data_br(a["data"])] for a in r.acoes], vazio="Nenhuma desativação nem troca de ticker.")
                           + '<details class="como-ler"><summary>Como ler</summary><ul>'
                             "<li>Desativar: a CVM mostra o fundo ou a classe cancelado ou em liquidação, a ANBIMA mostra o encerramento, "
                             "ou o ticker e o ISIN saíram da B3.</li>"
                             "<li>A ausência na B3 só vale com o arquivo de instrumentos final e todas as fontes respondendo.</li>"
                             "<li>Conferir: está na base e fora do universo de hoje, sem evidência de encerramento.</li></ul></details>"))
    por_motivo = (_tabela(["Impedimento", "Ativos"], [[t, _n(n)] for t, n in e.por_ocorrencia(IMPEDIMENTO)], (1,), "Nenhum impedimento.")
                  + "<h3>Avisos</h3>" + _tabela(["Aviso", "Ativos"], [[t, _n(n)] for t, n in e.por_ocorrencia(AVISO)], (1,), "Nenhum aviso.")
                  + "<h3>Ativos impedidos</h3>" + _tabela(cab + ["Impedimentos"], _ativos(r.impedidos, e, com_motivo=True),
                                                          vazio="Nenhum ativo impedido."))
    paineis.append(_painel("impedimentos", "Impedimentos e avisos", "Impedimento bloqueia o cadastro novo; aviso não bloqueia.", por_motivo))
    pendentes = [i for i in e.prestadores + e.benchmarks if i.situacao in (internos.A_CADASTRAR, internos.FALHA_NO_CADASTRO)]
    situacoes = Counter(("Prestador" if i in e.prestadores else "Benchmark", i.situacao) for i in e.prestadores + e.benchmarks)
    paineis.append(_painel("pre-cadastros", "Pré-cadastros", "Prestadores e benchmarks que precisam existir na base antes de subir os fundos.",
                           _tabela(["Tipo", "Situação", "Itens"], [[t, s, _n(n)] for (t, s), n in sorted(situacoes.items())], (2,),
                                   "Nenhum prestador ou benchmark.")
                           + "<h3>A cadastrar antes</h3>"
                           + _tabela(["Nome", "Papéis", "Situação", "Fundos"],
                                     [[i.nome or i.chave, "; ".join(i.papeis), i.situacao, _n(len(i.tickers))] for i in pendentes], (3,),
                                     "Nada a cadastrar entre os itens verificados.")))
    xp = [l for l in e.linhas if l.xp]
    paineis.append(_painel("xp", "Fundos XP", f"{util.contagem(len(xp), 'ativo', 'ativos')} com administradora ou gestora XP: "
                           "seguem outro fluxo de conferência e saem em arquivo próprio.",
                           _tabela(["Ticker", "Razão social da classe", "Situação", "Por que é XP"],
                                   [[l.rotulo, l.completo().get("classe_razao_social") or l.ativo.nome_b3, e.situacao(l), l.xp]
                                    for l in sorted(xp, key=lambda l: l.rotulo)], vazio="Nenhum fundo XP nesta execução.")))
    funis = ""
    for produto in e.produtos:
        funis += (f"<h3>{_e(produto.rotulo)}</h3>" + _tabela(["Etapa", "Quantidade"], [[t, _n(n)] for t, n in produto.etapas], (1,))
                  + _tabela(["Fora do cadastro, por motivo", "Quantidade"],
                            [[m, _n(n)] for m, n in sorted(produto.ignorados.items(), key=lambda par: -par[1])], (1,),
                            "Nada ficou de fora."))
    paineis.append(_painel("funil", "Funil e o que ficou de fora", "Do arquivo de instrumentos da B3 ao cadastro; recibos, direitos e "
                           "lotes não são cadastrados.", funis))
    avisos = e.avisos + r.avisos
    paineis.append(_painel("fontes", "Fontes e avisos da execução", f"{util.contagem(len(avisos), 'aviso', 'avisos')}.",
                           _tabela(["Fonte", "O que entrega", "Data do dado", "Status", "Detalhe"],
                                   [[_fonte_com_link(f), f.entrega, util.data_br(f.data) or "–", _pill(f.status), f.detalhe] for f in e.fontes])
                           + ("<h3>Avisos</h3><ul class=\"leitura\">" + "".join(f"<li>{_e(a)}</li>" for a in avisos) + "</ul>" if avisos else "")))
    if arquivos:
        paineis.append(_painel("arquivos", "Arquivos gerados", "Na mesma pasta deste relatório.",
                               _tabela(["Arquivo", "Conteúdo"],
                                       [[("html", f'<a href="{html.escape(nome, quote=True)}">{_e(nome)}</a>'), o_que] for nome, o_que in arquivos]),
                               aberto=True))
    return "".join(paineis)


def montar(e: Execucao, arquivos: list[tuple[str, str]]) -> str:
    css = (RECURSOS / "xp-base.css").read_text(encoding="utf-8")
    logo = (RECURSOS / "logo-xp.svg").read_text(encoding="utf-8")
    dia = f"{e.gerado_em:%d/%m/%Y}"
    fontes = " · ".join(dict.fromkeys(f.nome.split(" · ")[0] for f in e.fontes))
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>Cadastro de fundos listados · {dia}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>{css}
.pill.off {{ color: var(--muted); }}</style>
</head>
<body>
<div class="topbar"><div class="wrap">
  <span class="marca" aria-hidden="true">{logo}</span>
  <span class="topbar-t">Cadastro de fundos listados &middot; <b>{dia}</b></span>
</div></div>
<div class="wrap">
  <header class="page">
    <div class="kicker">Resultado do processo &middot; {_e(_juntar([p.rotulo for p in e.produtos]))}</div>
    <h1>{_e(titulo(e))}</h1>
    <p class="sub">{_e(fontes)} &middot; gerado em {e.gerado_em:%d/%m/%Y %H:%M}</p>
  </header>
  <main>
  {_visao_executiva(e)}
  <div class="detalhes-head"><div><h2>Detalhes sob demanda</h2><p>Cada bloco abre com um clique; a lista completa está na planilha.</p></div></div>
  {_paineis(e, arquivos)}
  </main>
  <footer>Gerado em {e.gerado_em:%d/%m/%Y %H:%M}. Origem de cada coluna do cadastro: aba Dicionário da planilha ({len(layout.COLUNAS)} colunas).</footer>
</div>
</body>
</html>
"""


def gravar(e: Execucao, caminho: Path, arquivos: list[tuple[str, str]]) -> Path:
    util.gravar_atomico(caminho, montar(e, arquivos).encode("utf-8"))
    return caminho

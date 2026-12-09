"""As planilhas de saida: o cadastro (10 abas), o arquivo dos fundos XP e o modelo de classificacoes.

As tres abas no layout de cadastro (Novos cadastros, Impedidos e Cadastro
completo) saem de `layout.COLUNAS`: uma linha de bloco, uma de titulos e um
ativo por linha. A aba Cadastro completo pode ser salva como
`entrada/base_interna.xlsx` e lida de volta por `internos.ler_base`.
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from cadastro_listados import internos, layout, util, xlsx
from cadastro_listados.comparacao import ALTERAR_TICKER, CONFERIR, DESATIVAR
from cadastro_listados.execucao import Execucao
from cadastro_listados.montagem import Linha
from cadastro_listados.universo import AVISO, IMPEDIMENTO

FONTE = "Arial"
_TITULO = Font(name=FONTE, size=13, bold=True)
_NOTA = Font(name=FONTE, size=9, italic=True, color="55575C")
_CORPO = Font(name=FONTE, size=10)
_NEGRITO = Font(name=FONTE, size=10, bold=True)
_VAZIO = Font(name=FONTE, size=10, italic=True, color="737373")
_CABECALHO = Font(name=FONTE, size=10, bold=True, color="FFFFFF")
_FUNDO_CABECALHO = PatternFill("solid", fgColor="0A0A0A")      # preto do padrao XP
_BLOCO = Font(name=FONTE, size=10, bold=True, color="0A0A0A")
_FUNDO_BLOCO = PatternFill("solid", fgColor="F9C900")          # amarelo XP
_FUNDO_IMPEDIMENTO = PatternFill("solid", fgColor="F6DCD9")
_FUNDO_AVISO = PatternFill("solid", fgColor="FFF6CC")
_LINK = Font(name=FONTE, size=10, color="0A0A0A", underline="single")
_FORMATOS = {"data": "dd/mm/yyyy", "numero": "0.00##", "inteiro": "0"}

LINHA_DOS_BLOCOS = 4
LINHA_DOS_TITULOS = 5

ABAS = ("Resumo", "Novos cadastros", "Atualizações", "Desativações e tickers", "Impedimentos e avisos", "Impedidos",
        "Pré-cadastros", "Cadastro completo", "Dicionário", "Fontes")


def valor_da_celula(tipo: str, valor):
    """O valor no tipo da coluna: data vira data, numero vira numero, CNPJ vira texto com mascara."""
    if valor in ("", None):
        return None
    if tipo == "data":
        iso = util.data_iso(valor)
        return date.fromisoformat(iso) if iso else util.texto(valor)
    if tipo == "numero":
        n = util.numero(valor)
        return n if n is not None else util.texto(valor)
    if tipo == "inteiro":
        n = util.numero(valor)
        return int(n) if n is not None and float(n).is_integer() else (n if n is not None else util.texto(valor))
    if tipo == "cnpj":
        return util.cnpj_mascara(valor) or util.texto(valor)
    if isinstance(valor, datetime):
        return valor.date()
    return valor if isinstance(valor, (int, float, date)) else util.texto(valor)


def _topo(ws, titulo: str, *notas: str) -> None:
    ws.cell(row=1, column=1, value=titulo).font = _TITULO
    for numero, nota in enumerate(notas, start=2):
        ws.cell(row=numero, column=1, value=nota).font = _NOTA


def _cabecalho(ws, linha: int, colunas: list[tuple[str, int]]) -> None:
    for indice, (titulo, largura) in enumerate(colunas, start=1):
        celula = ws.cell(row=linha, column=indice, value=titulo)
        celula.font, celula.fill = _CABECALHO, _FUNDO_CABECALHO
        celula.alignment = Alignment(wrap_text=True, vertical="center")
        letra = get_column_letter(indice)
        ws.column_dimensions[letra].width = max(largura, ws.column_dimensions[letra].width or 0)


def _tabela(ws, linha: int, colunas: list[tuple[str, int]], linhas: list[list], vazio: str = "nenhum registro",
            formatos: dict[int, str] | None = None, filtro: bool = False) -> int:
    """Escreve cabecalho e linhas a partir de `linha`; devolve a proxima linha livre."""
    _cabecalho(ws, linha, colunas)
    if not linhas:
        ws.cell(row=linha + 1, column=1, value=f"({vazio})").font = _VAZIO
        return linha + 3
    for numero, valores in enumerate(linhas, start=linha + 1):
        for indice, valor in enumerate(valores, start=1):
            if valor in ("", None):
                continue
            celula = ws.cell(row=numero, column=indice, value=valor)
            celula.font = _CORPO
            celula.alignment = Alignment(vertical="top", wrap_text=isinstance(valor, str) and len(valor) > 60)
            if isinstance(valor, date):
                celula.number_format = "dd/mm/yyyy"
            elif formatos and indice in formatos and isinstance(valor, (int, float)):
                celula.number_format = formatos[indice]
    if filtro:
        ws.auto_filter.ref = f"A{linha}:{get_column_letter(len(colunas))}{linha + len(linhas)}"
        ws.freeze_panes = ws.cell(row=linha + 1, column=1)
    return linha + len(linhas) + 2


# --- abas no layout de cadastro ------------------------------------------------------------------


def _lacunas(linha: Linha, valores: dict) -> dict[str, str]:
    """Campo vazio que tem ocorrencia propria -> a gravidade mais alta dela, para a celula sair colorida."""
    lacunas: dict[str, str] = {}
    for o in linha.ocorrencias:
        if o.campo and valores.get(o.campo) in ("", None) and lacunas.get(o.campo) != IMPEDIMENTO:
            lacunas[o.campo] = o.gravidade
    return lacunas


def _aba_layout(wb: Workbook, nome: str, titulo: str, nota: str, linhas: list[Linha], completo: bool = False) -> None:
    """Uma linha por ativo no layout de cadastro. Celula vazia com motivo na aba de ocorrencias sai colorida:
    amarelo e aviso (o ativo segue), vermelho claro e impedimento. `completo`: valores de hoje sobre os da base."""
    ws = wb.create_sheet(nome)
    _topo(ws, titulo, nota)
    inicio = 1
    for bloco in layout.BLOCOS:
        largura = sum(1 for c in layout.COLUNAS if c.bloco == bloco)
        celula = ws.cell(row=LINHA_DOS_BLOCOS, column=inicio, value=bloco)
        celula.font, celula.alignment = _BLOCO, Alignment(horizontal="left", vertical="center")
        for coluna in range(inicio, inicio + largura):
            ws.cell(row=LINHA_DOS_BLOCOS, column=coluna).fill = _FUNDO_BLOCO
        ws.merge_cells(start_row=LINHA_DOS_BLOCOS, start_column=inicio, end_row=LINHA_DOS_BLOCOS, end_column=inicio + largura - 1)
        inicio += largura
    _cabecalho(ws, LINHA_DOS_TITULOS, [(c.titulo, c.largura) for c in layout.COLUNAS])
    ws.row_dimensions[LINHA_DOS_TITULOS].height = 42
    if not linhas:
        ws.cell(row=LINHA_DOS_TITULOS + 1, column=1, value="(nenhum ativo)").font = _VAZIO
    for numero, linha in enumerate(linhas, start=LINHA_DOS_TITULOS + 1):
        valores = linha.completo() if completo else linha.valores
        lacunas = _lacunas(linha, valores)
        for indice, coluna in enumerate(layout.COLUNAS, start=1):
            valor = valor_da_celula(coluna.tipo, valores.get(coluna.chave))
            if valor is None:
                if coluna.chave in lacunas:
                    ws.cell(row=numero, column=indice).fill = (_FUNDO_IMPEDIMENTO if lacunas[coluna.chave] == IMPEDIMENTO
                                                               else _FUNDO_AVISO)
                continue
            celula = ws.cell(row=numero, column=indice, value=valor)
            celula.font = _CORPO
            if coluna.tipo in _FORMATOS and isinstance(valor, (int, float, date)):
                celula.number_format = _FORMATOS[coluna.tipo]
    ws.freeze_panes = ws.cell(row=LINHA_DOS_TITULOS + 1, column=1)
    ws.auto_filter.ref = (f"A{LINHA_DOS_TITULOS}:{get_column_letter(len(layout.COLUNAS))}"
                          f"{LINHA_DOS_TITULOS + max(len(linhas), 1)}")


def _por_ticker(linhas: list[Linha]) -> list[Linha]:
    return sorted(linhas, key=lambda l: (l.valores.get("fundo_tipo_produto", ""), l.rotulo))


# --- as demais abas ------------------------------------------------------------------------------


def _aba_resumo(wb: Workbook, e: Execucao) -> None:
    ws = wb.active
    ws.title = "Resumo"
    recorte = f" · {e.recorte}" if e.recorte else ""
    _topo(ws, f"Cadastro de fundos listados{recorte}", f"Gerado em {e.gerado_em:%d/%m/%Y %H:%M}. Produtos habilitados: "
          f"{', '.join(p.rotulo for p in e.produtos)}. Cada coluna do cadastro tem a origem na aba Dicionário.")
    linha = 4
    linha = _tabela(ws, linha, [("Resultado" + recorte, 46), ("Quantidade", 14)], [[r, n] for r, n in e.totais()])
    linha = _tabela(ws, linha, [("Fonte", 46), ("Data do dado", 14), ("Status", 16), ("Detalhe", 90)],
                    [[f.nome, valor_da_celula("data", f.data), f.status, f.detalhe] for f in e.fontes])
    for produto in e.produtos:
        linha = _tabela(ws, linha, [(f"Funil · {produto.rotulo} (todos os fundos)", 46), ("Quantidade", 14)],
                        [[etapa, n] for etapa, n in produto.etapas])
        linha = _tabela(ws, linha, [(f"Fora do cadastro · {produto.rotulo}, por motivo", 46), ("Quantidade", 14)],
                        [[motivo, n] for motivo, n in sorted(produto.ignorados.items(), key=lambda par: -par[1])],
                        vazio="nada ficou de fora")
    linha = _tabela(ws, linha, [("Impedimentos, por motivo" + recorte, 46), ("Ativos", 14)],
                    [[titulo, n] for titulo, n in e.por_ocorrencia(IMPEDIMENTO)], vazio="nenhum impedimento")
    linha = _tabela(ws, linha, [("Avisos, por motivo" + recorte, 46), ("Ativos", 14)],
                    [[titulo, n] for titulo, n in e.por_ocorrencia(AVISO)], vazio="nenhum aviso")
    if e.leitura:
        assuntos = e.leitura["assuntos"]
        campos = [("Regulamentos lidos", "lidos"), ("Valor encontrado e conferido no texto", "encontrados"),
                  ("Regulamento não traz o valor", "nao_consta"), ("Leitura recusada na conferência", "recusadas"),
                  ("Regulamento sem texto legível", "ilegiveis"), ("Sem regulamento nas fontes", "sem_regulamento"),
                  ("Falhas da API, do formato da resposta ou do download", "falhas")]
        linha = _tabela(ws, linha, [("Leitura do regulamento por LLM", 46)] + [(rotulo, 14) for rotulo in assuntos],
                        [[titulo] + [r[chave] for r in assuntos.values()] for titulo, chave in campos])
        uso = e.leitura.get("uso") or {}
        if uso.get("chamadas"):
            linha = _tabela(ws, linha, [("Uso da API do LLM nesta execução", 46), ("Quantidade", 14)], [
                ["Modelo", e.leitura.get("modelo", "")], ["Chamadas", uso["chamadas"]],
                ["Tokens de entrada", uso["entrada"]], ["Tokens de saída", uso["saida"]]], formatos={1: "#,##0"})
    linha = _tabela(ws, linha, [("Funcionalidade (config.toml)", 46), ("Estado", 14)],
                    [[chave, "ligada" if ligada else "desligada"] for chave, ligada in e.funcionalidades.items()])
    avisos = e.avisos + e.resultado.avisos
    linha = _tabela(ws, linha, [("Avisos da execução", 46)], [[a] for a in avisos], vazio="nenhum aviso")
    if e.resultado.fora_da_base:
        _tabela(ws, linha, [("Colunas do cadastro que a base interna não tem (não comparadas)", 46)],
                [[c] for c in e.resultado.fora_da_base])


def _aba_atualizacoes(wb: Workbook, e: Execucao) -> None:
    ws = wb.create_sheet("Atualizações")
    _topo(ws, "Atualizações de ativos já cadastrados", "Uma linha por campo que mudou. Valor novo vazio nunca apaga o valor "
          "cadastrado; troca de ticker sai na aba Desativações e tickers.")
    linhas = []
    for a in sorted(e.resultado.atualizacoes, key=lambda a: (a["produto"], a["ticker"], layout.CHAVES.index(a["chave"]))):
        tipo = layout.POR_CHAVE[a["chave"]].tipo
        linhas.append([a["produto"], a["ticker"], a["isin"], a["cnpj_classe"], a["bloco"], a["campo"],
                       valor_da_celula(tipo, a["cadastrado"]), valor_da_celula(tipo, a["novo"]), a["fonte"]])
    _tabela(ws, 4, [("Produto", 10), ("Ticker", 12), ("ISIN", 16), ("CNPJ da classe", 20), ("Bloco", 22), ("Campo", 26),
                    ("Valor cadastrado", 40), ("Valor novo", 40), ("Fonte", 30)], linhas,
            vazio="nenhuma atualização", filtro=True)


def _aba_acoes(wb: Workbook, e: Execucao) -> None:
    ws = wb.create_sheet("Desativações e tickers")
    estado = "" if e.funcionalidades.get("desativacoes") else " A análise está desligada em config.toml (desativacoes = false)."
    _topo(ws, "Desativações e trocas de ticker", f"{DESATIVAR}: fundo encerrado ou fora da B3. {ALTERAR_TICKER}: mesma classe, "
          f"outro ticker. {CONFERIR}: na base e fora do universo de hoje, sem evidência de encerramento.{estado}")
    ordem = {DESATIVAR: 0, ALTERAR_TICKER: 1, CONFERIR: 2}
    linhas = [[a["acao"], a["produto"], a["ticker"], a["para"], a["isin"], a["cnpj_classe"], a["razao_social"], a["motivo"],
               a["evidencia"], valor_da_celula("data", a["data"])]
              for a in sorted(e.resultado.acoes, key=lambda a: (ordem.get(a["acao"], 9), a["ticker"]))]
    _tabela(ws, 4, [("Ação", 16), ("Produto", 10), ("Ticker", 12), ("Novo ticker", 12), ("ISIN", 16), ("CNPJ da classe", 20),
                    ("Razão social", 48), ("Motivo", 70), ("Evidência", 36), ("Data", 12)], linhas,
            vazio="nenhuma desativação nem troca de ticker", filtro=True)


def _aba_ocorrencias(wb: Workbook, e: Execucao) -> None:
    ws = wb.create_sheet("Impedimentos e avisos")
    _topo(ws, "Impedimentos e avisos", "Impedimento bloqueia o cadastro novo; aviso não bloqueia. Em ativo já cadastrado, "
          "o que falta é sempre aviso.")
    ocorrencias = e.ocorrencias()
    linhas = [[o["gravidade"], o["situacao"], o["produto"], o["ticker"], o["isin"], o["cnpj_classe"], o["razao_social"],
               o["ocorrencia"], o["campo"], o["motivo"], o["fontes"]] for o in ocorrencias]
    _tabela(ws, 4, [("Gravidade", 14), ("Situação", 14), ("Produto", 10), ("Ticker", 12), ("ISIN", 16), ("CNPJ da classe", 20),
                    ("Razão social", 44), ("Ocorrência", 30), ("Campo", 30), ("Motivo", 80), ("Fontes consultadas", 36)],
            linhas, vazio="nenhuma ocorrência", filtro=True)
    for numero, o in enumerate(ocorrencias, start=5):
        ws.cell(row=numero, column=1).fill = _FUNDO_IMPEDIMENTO if o["gravidade"] == IMPEDIMENTO else _FUNDO_AVISO


def _aba_pre_cadastros(wb: Workbook, e: Execucao) -> None:
    ws = wb.create_sheet("Pré-cadastros")
    _topo(ws, "Pré-cadastros: prestadores e benchmarks", "O que precisa existir na base antes de subir os fundos. "
          f"“{internos.A_CADASTRAR}” = consultado e ausente; “{internos.NAO_VERIFICADO}” = sem lista nem API para consultar.")
    ordem = {internos.FALHA_NO_CADASTRO: 0, internos.A_CADASTRAR: 1, internos.FALHA_NA_CONSULTA: 2, internos.NAO_VERIFICADO: 3,
             internos.CADASTRADO_AGORA: 4, internos.CADASTRADO: 5}
    linhas = []
    for tipo, itens in (("Prestador", e.prestadores), ("Benchmark", e.benchmarks)):
        for item in sorted(itens, key=lambda i: (ordem.get(i.situacao, 9), i.nome or i.chave)):
            chave = util.cnpj_mascara(item.chave) if tipo == "Prestador" else item.nome
            linhas.append([tipo, chave, item.nome, "; ".join(item.papeis), item.situacao, item.detalhe, len(item.tickers),
                           ", ".join(sorted(item.tickers))])
    _tabela(ws, 4, [("Tipo", 12), ("CNPJ ou nome", 30), ("Nome", 48), ("Papéis", 28), ("Situação", 24), ("Detalhe", 40),
                    ("Fundos que dependem", 12), ("Tickers", 80)], linhas, vazio="nenhum prestador ou benchmark", filtro=True)


def _aba_dicionario(wb: Workbook) -> None:
    ws = wb.create_sheet("Dicionário")
    _topo(ws, "Dicionário: de onde vem cada coluna do cadastro", "Vale a primeira fonte preenchida; a reserva só entra quando "
          "a principal está vazia. A coluna Campo é o nome usado em config.toml (obrigatorios e [interno.base.colunas]).")
    _tabela(ws, 4, [("Bloco", 34), ("Coluna", 30), ("Campo", 28), ("Tipo", 10), ("Fonte principal", 70), ("Reserva", 60),
                    ("Se faltar", 20)],
            [[c.bloco, c.titulo, c.chave, c.tipo, c.fonte, c.reserva, c.se_faltar] for c in layout.COLUNAS], filtro=True)


def _aba_fontes(wb: Workbook, e: Execucao) -> None:
    ws = wb.create_sheet("Fontes")
    _topo(ws, "Fontes desta execução", f"Gerado em {e.gerado_em:%d/%m/%Y %H:%M}.")
    _tabela(ws, 4, [("Fonte", 40), ("O que entrega", 60), ("Data do dado", 14), ("Status", 16), ("Detalhe", 70), ("Link", 70)],
            [[f.nome, f.entrega, valor_da_celula("data", f.data), f.status, f.detalhe, f.link] for f in e.fontes])
    for numero, fonte in enumerate(e.fontes, start=5):
        if fonte.link.startswith("http"):
            celula = ws.cell(row=numero, column=6)
            celula.hyperlink, celula.font = fonte.link, _LINK


def gravar(e: Execucao, caminho: Path) -> Path:
    """Grava a planilha da execucao (ou de um recorte dela) e devolve o caminho que de fato existe."""
    wb = Workbook()
    r = e.resultado
    quando = f"Gerado em {e.gerado_em:%d/%m/%Y %H:%M}."
    _aba_resumo(wb, e)
    _aba_layout(wb, "Novos cadastros", "Novos cadastros", f"{util.contagem(len(r.novos), 'ativo', 'ativos')} sem cadastro na "
                f"base interna e sem impedimento. Célula em amarelo: campo sem valor nas fontes (como taxa ou benchmark), "
                f"com o motivo na aba Impedimentos e avisos. {quando}", _por_ticker(r.novos))
    _aba_atualizacoes(wb, e)
    _aba_acoes(wb, e)
    _aba_ocorrencias(wb, e)
    _aba_layout(wb, "Impedidos", "Ativos novos com impedimento", f"{util.contagem(len(r.impedidos), 'ativo', 'ativos')} com o que "
                f"já foi apurado; o motivo de cada um está na aba Impedimentos e avisos (célula vazia em vermelho claro: "
                f"o campo que impede). {quando}", _por_ticker(r.impedidos))
    _aba_pre_cadastros(wb, e)
    _aba_layout(wb, "Cadastro completo", "Cadastro completo", f"{util.contagem(len(r.completos), 'ativo', 'ativos')}: novos sem "
                f"impedimento e já cadastrados, com o valor de hoje sobre o da base. {quando}",
                _por_ticker(r.completos), completo=True)
    _aba_dicionario(wb)
    _aba_fontes(wb, e)
    return xlsx.salvar(wb, caminho)


def gravar_modelo(linhas: list[Linha], caminho: Path) -> Path:
    """O modelo das classificacoes da casa: todos os ativos, com o que ja foi lido, para preencher e
    salvar como `entrada/classificacoes.xlsx`."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Classificações"
    _topo(ws, "Classificações da casa", "Preencha Classificação XP e Risco Gênio e salve como entrada/classificacoes.xlsx. "
          "A Classificação Patrimonial já sai pela regra (coluna Fator de risco pela regra): preencha só para trocar a de um ativo. "
          "A linha é achada pelo Ticker B3, depois pelo ISIN, depois pelo CNPJ da Classe.")
    dados = []
    for linha in _por_ticker([l for l in linhas if l.valores.get("ticker")]):
        v = linha.completo()
        # O valor da regra nao vai para a coluna da casa: salvo no arquivo da casa, ele congelaria o
        # fator e uma mudanca de regra deixaria de chegar ao ativo.
        da_casa = v["classificacao_patrimonial"] if linha.origens.get("classificacao_patrimonial") == "classificações da casa" else ""
        dados.append([v["ticker"], v["isin"], valor_da_celula("cnpj", v["classe_cnpj"]), v["classe_razao_social"],
                      v["fundo_tipo_produto"], v["benchmark"], v["estrategia"], linha.classificacao.fator, da_casa]
                     + [v[c] for c in layout.SO_DA_CASA])
    _tabela(ws, 4, [("Ticker B3", 12), ("ISIN", 16), ("CNPJ da Classe", 20), ("Razão Social da Classe", 56), ("Tipo de Produto", 12),
                    ("Benchmark", 30), ("Estratégia", 26), ("Fator de risco pela regra", 22)]
            + [(layout.POR_CHAVE[c].titulo, 24) for c in layout.DA_CASA], dados, vazio="nenhum ativo", filtro=True)
    return xlsx.salvar(wb, caminho)

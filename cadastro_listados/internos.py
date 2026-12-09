"""Sistemas internos: a base ja cadastrada e as portas de pre-cadastro (prestadores e benchmarks).

Nenhum contrato interno e conhecido aqui. Cada porta tem os modos `arquivo`
(lista exportada do sistema), `api` (HTTP descrito em config.toml) e
`desligado`; a base tem ainda `retrato` (a ultima execucao completa faz o papel
de base). No modo `api` o cadastro so e enviado com `cadastrar_o_que_falta =
true`: ate la a porta consulta e lista o que falta, sem gravar nada.

Contrato fora do padrao REST se ajusta em dois lugares: `Porta.consultar` e
`Porta.cadastrar`.
"""
from __future__ import annotations

import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from cadastro_listados import layout, util, xlsx
from cadastro_listados.config import Config
from cadastro_listados.rede import FonteIndisponivel, Rede

ABA_DA_BASE = "Cadastro completo"
INATIVO = ("inativ", "desativ", "encerr", "cancel")

CADASTRADO = "já cadastrado"
A_CADASTRAR = "a cadastrar"
CADASTRADO_AGORA = "cadastrado nesta execução"
FALHA_NA_CONSULTA = "consulta falhou"
FALHA_NO_CADASTRO = "cadastro falhou"
NAO_VERIFICADO = "não verificado"
FALHAS_PARA_PARAR = 3


def _url_segura(url: str, onde: str) -> str:
    """O token vai no cabecalho: so https, ou http para a propria maquina (teste)."""
    partes = urllib.parse.urlsplit(url)
    if partes.scheme == "https" or (partes.scheme == "http" and partes.hostname in ("localhost", "127.0.0.1", "::1")):
        return url
    raise FonteIndisponivel(f"{onde}: o endereço precisa ser https")


def _token(cfg: Config, tabela: dict) -> dict:
    segredo = cfg.segredos.obter("interno_token")
    if not segredo:
        return {}
    return {tabela.get("cabecalho_do_token") or "Authorization": (tabela.get("prefixo_do_token", "Bearer ") or "") + segredo}


# --- base interna --------------------------------------------------------------------------------


@dataclass
class Base:
    modo: str
    origem: str = ""
    linhas: list[dict] = field(default_factory=list)   # chave do layout -> valor como veio
    colunas: set[str] = field(default_factory=set)     # chaves do layout que a base tem
    disponivel: bool = True    # False: nao foi possivel ler; nada e comparado nem desativado
    aviso: str = ""
    de_outros_produtos: int = 0
    sem_tipo: int = 0
    ausente: bool = False      # modo arquivo e o arquivo nao existe


def chaves_do_cabecalho(cabecalho: list[str], do_usuario: dict) -> list[str | None]:
    """Para cada titulo da planilha, o campo do cadastro (ou None se nao for de nenhum).

    Ordem: o mapa `[interno.base.colunas]`; a chave do campo ("fundo_cnpj");
    "Bloco - Titulo" ("Fundo - CNPJ"); e por fim o titulo sozinho, em que os
    repetidos (CNPJ, Status, Codigo Anbima, Razao Social, Data de Inicio) valem
    na ordem do layout: o primeiro "CNPJ" e o do fundo, o segundo o da classe.
    """
    mapa_do_usuario = {util.compacto(titulo): campo for titulo, campo in (do_usuario or {}).items()}
    por_chave = {util.compacto(c.chave): c.chave for c in layout.COLUNAS}
    por_rotulo = {util.compacto(layout.rotulo(c.chave)): c.chave for c in layout.COLUNAS}
    por_titulo: dict[str, list[str]] = {}
    for c in layout.COLUNAS:
        por_titulo.setdefault(util.compacto(c.titulo), []).append(c.chave)
    usados: set[str] = set()
    campos: list[str | None] = []
    for titulo in cabecalho:
        t = util.compacto(titulo)
        campo = mapa_do_usuario.get(t) or por_chave.get(t) or por_rotulo.get(t)
        if campo is None or campo in usados:
            campo = next((c for c in por_titulo.get(t, []) if c not in usados), None)
        if campo is not None:
            usados.add(campo)
        campos.append(campo)
    return campos


def titulos_conhecidos(do_usuario: dict) -> set[str]:
    conhecidos = {util.compacto(t) for t in (do_usuario or {})}
    for c in layout.COLUNAS:
        conhecidos |= {util.compacto(c.titulo), util.compacto(c.chave), util.compacto(layout.rotulo(c.chave))}
    return conhecidos


def _do_arquivo(caminho: Path, tabela_cfg: dict) -> tuple[list[dict], set[str]]:
    do_usuario = tabela_cfg.get("colunas") or {}
    invalidos = [c for c in do_usuario.values() if c not in layout.POR_CHAVE]
    if invalidos:
        raise xlsx.PlanilhaInvalida(f"config.toml [interno.base.colunas]: {invalidos} não são campos do cadastro")
    tabela = xlsx.ler_tabela(caminho, titulos_conhecidos(do_usuario), aba=tabela_cfg.get("aba") or "",
                             preferidas=(ABA_DA_BASE,), minimo=3)
    campos = chaves_do_cabecalho(tabela.cabecalho, do_usuario)
    linhas = [{campo: valor for campo, valor in zip(campos, linha) if campo} for linha in tabela.linhas]
    return linhas, {c for c in campos if c}


def _da_api(cfg: Config, rede: Rede, tabela_cfg: dict) -> tuple[list[dict], set[str]]:
    url = _url_segura(tabela_cfg.get("url") or "", "config.toml [interno.base] url")
    dado = rede.pedir("GET", url, cabecalhos=_token(cfg, tabela_cfg)).json()
    if isinstance(dado, dict):  # {"itens": [...]}: a primeira lista do objeto
        dado = next((v for v in dado.values() if isinstance(v, list)), [])
    campos_de = {}
    linhas = []
    for item in dado if isinstance(dado, list) else []:
        if not isinstance(item, dict):
            continue
        for nome in item:
            if nome not in campos_de:
                campos_de[nome] = chaves_do_cabecalho([nome], tabela_cfg.get("colunas") or {})[0]
        linhas.append({campos_de[n]: v for n, v in item.items() if campos_de[n]})
    return linhas, {c for c in campos_de.values() if c}


def pasta_dos_retratos(cfg: Config) -> Path:
    return cfg.pasta("dados") / "retratos"


def _do_retrato(cfg: Config) -> tuple[list[dict], set[str], str]:
    for dia, caminho in reversed(util.datados(pasta_dos_retratos(cfg), "cadastro-", ".json")):
        retrato = util.ler_json(caminho) or {}
        if retrato.get("completa"):  # execucao com fonte fora do ar nao serve de base
            linhas = [l for l in retrato.get("linhas") or [] if isinstance(l, dict)]
            return linhas, set(layout.CHAVES), f"retrato de {util.data_br(dia)}"
    return [], set(layout.CHAVES), ""


def gravar_retrato(cfg: Config, hoje, linhas: list[dict], completa: bool) -> Path:
    caminho = pasta_dos_retratos(cfg) / f"cadastro-{hoje.isoformat()}.json"
    util.gravar_json(caminho, {"gerado_em": hoje.isoformat(), "completa": completa, "linhas": linhas})
    for _, antigo in util.datados(pasta_dos_retratos(cfg), "cadastro-", ".json")[:-30]:
        antigo.unlink(missing_ok=True)
    return caminho


def ler_base(cfg: Config, rede: Rede) -> Base:
    """A base interna dos produtos habilitados. Falha de leitura nao derruba a execucao: vira `disponivel = False`."""
    tabela_cfg = cfg.interno["base"]
    modo = tabela_cfg["modo"] if cfg.ligada("base_interna") else "desligado"
    base = Base(modo)
    try:
        if modo == "arquivo":
            relativo = tabela_cfg.get("arquivo") or "entrada/base_interna.xlsx"
            caminho = cfg.caminho(relativo)
            base.origem = relativo  # o caminho como esta na configuracao: o relatorio nao expoe a pasta do usuario
            if not caminho.is_file():
                base.ausente = True
                base.aviso = f"{caminho.name} não existe: a base interna foi considerada vazia e tudo saiu como novo"
                return base
            base.linhas, base.colunas = _do_arquivo(caminho, tabela_cfg)
        elif modo == "api":
            base.origem = "API interna"
            base.linhas, base.colunas = _da_api(cfg, rede, tabela_cfg)
        elif modo == "retrato":
            base.linhas, base.colunas, base.origem = _do_retrato(cfg)
            if not base.origem:
                base.aviso = "ainda não há retrato de execução completa: tudo saiu como novo"
        else:
            base.aviso = "comparação com a base interna desligada: tudo saiu como novo"
    except (xlsx.PlanilhaInvalida, FonteIndisponivel) as exc:
        base.disponivel, base.aviso = False, f"base interna ilegível ({exc}): nada foi comparado nem desativado"
        return base
    rotulos = {util.chave_texto(n) for n in cfg.produtos} | {util.chave_texto(p["rotulo"]) for p in cfg.produtos.values()}
    do_produto = []
    for linha in base.linhas:
        tipo = util.chave_texto(linha.get("fundo_tipo_produto"))
        if tipo and tipo not in rotulos:
            base.de_outros_produtos += 1
            continue
        base.sem_tipo += not tipo
        do_produto.append(linha)
    base.linhas = do_produto
    return base


def inativa(linha: dict) -> bool:
    """A linha da base ja esta desativada (em qualquer um dos tres Status)."""
    return any(util.chave_texto(linha.get(c)).startswith(INATIVO) for c in ("fundo_status", "classe_status", "sub_status"))


# --- portas de pre-cadastro ----------------------------------------------------------------------


@dataclass
class Item:
    """Um prestador (chave: CNPJ) ou um benchmark (chave: nome sem caixa, acento nem pontuacao)."""
    chave: str
    nome: str
    papeis: list[str] = field(default_factory=list)
    tickers: list[str] = field(default_factory=list)
    situacao: str = NAO_VERIFICADO
    detalhe: str = ""


class Porta:
    """Consulta -> se ja existe, segue; se nao, cadastra antes (quando a configuracao manda)."""

    def __init__(self, nome: str, cfg: Config, rede: Rede):
        self.nome = nome  # "prestadores" ou "benchmarks"
        self.tabela = cfg.interno[nome]
        self.modo = self.tabela["modo"] if cfg.ligada(nome) else "desligado"
        self.cadastra = self.modo == "api" and bool(self.tabela.get("cadastrar_o_que_falta")) and bool(self.tabela.get("url_cadastro"))
        self.aviso = ""
        self.ausente = False  # modo arquivo e a lista nao existe
        self._cfg, self._rede = cfg, rede
        self._lista: set[str] | None = None
        if self.modo == "arquivo":
            self._carregar_lista(cfg.caminho(self.tabela.get("arquivo") or f"entrada/{nome}.xlsx"))
        elif self.modo == "api" and not self.tabela.get("url_consulta"):
            self.modo, self.aviso = "desligado", f"config.toml [interno.{nome}] modo api sem url_consulta: nada foi verificado"

    def _carregar_lista(self, caminho: Path) -> None:
        if not caminho.is_file():
            self.modo, self.ausente = "desligado", True
            self.aviso = f"{caminho.name} não existe: {self.nome} não verificados (exporte a lista do sistema para entrada/)"
            return
        titulos = ("CNPJ",) if self.nome == "prestadores" else ("Nome", "Benchmark", "Índice", "Indice")
        try:
            tabela = xlsx.ler_tabela(caminho, {util.compacto(t) for t in titulos + ("Sinônimos",)})
        except xlsx.PlanilhaInvalida as exc:
            self.modo, self.aviso = "desligado", f"{exc}: {self.nome} não verificados"
            return
        principal, sinonimos = xlsx.coluna(tabela, *titulos), xlsx.coluna(tabela, "Sinônimos", "Sinonimos")
        self._lista = set()
        for linha in tabela.linhas:
            if self.nome == "prestadores":
                self._lista.add(util.cnpj(linha[principal]))
            else:
                nomes = [linha[principal]] + (str(linha[sinonimos] or "").split(";") if sinonimos is not None else [])
                self._lista |= {util.compacto(n) for n in nomes}
        self._lista.discard("")

    def _pedido(self, metodo: str, url: str, item: Item, **opcoes):
        valor = item.chave if self.nome == "prestadores" else item.nome
        url = _url_segura(url.replace("{chave}", urllib.parse.quote(valor, safe="")), f"config.toml [interno.{self.nome}]")
        return self._rede.pedir(metodo, url, cabecalhos=_token(self._cfg, self.tabela), **opcoes)

    def consultar(self, item: Item) -> bool:
        """Ja esta cadastrado? Padrao REST: 404 = nao; 200 com lista ou objeto vazio = nao; 200 com conteudo = sim."""
        if self._lista is not None:
            return item.chave in self._lista
        resposta = self._pedido("GET", self.tabela["url_consulta"], item, ausente=(404,))
        if resposta is None:
            return False
        try:
            dado = resposta.json()
        except FonteIndisponivel:
            return True
        return bool(dado) if isinstance(dado, (list, dict)) else True

    def cadastrar(self, item: Item) -> None:
        """Envia o cadastro: o corpo de `[interno.<porta>.corpo]` com os marcadores trocados, ou o corpo padrao."""
        def trocar(valor):
            if isinstance(valor, dict):
                return {k: trocar(v) for k, v in valor.items()}
            if isinstance(valor, list):
                return [trocar(v) for v in valor]
            if isinstance(valor, str):
                return valor.replace("{chave}", item.chave if self.nome == "prestadores" else item.nome) \
                    .replace("{nome}", item.nome).replace("{papeis}", "; ".join(item.papeis))
            return valor

        corpo = trocar(self.tabela.get("corpo") or {}) or {"chave": item.chave, "nome": item.nome, "papeis": item.papeis}
        self._pedido("POST", self.tabela["url_cadastro"], item, corpo_json=corpo)


def verificar(porta: Porta, itens: list[Item]) -> None:
    """Preenche a situacao de cada item. Tres falhas seguidas de consulta param a porta (API fora do ar)."""
    seguidas = 0
    for item in itens:
        if porta.modo == "desligado" or seguidas >= FALHAS_PARA_PARAR:
            item.situacao = NAO_VERIFICADO
            item.detalhe = "a API interna parou de responder" if seguidas >= FALHAS_PARA_PARAR else ""
            continue
        try:
            existe = porta.consultar(item)
            seguidas = 0
        except FonteIndisponivel as exc:
            seguidas += 1
            item.situacao, item.detalhe = FALHA_NA_CONSULTA, str(exc)
            continue
        if existe:
            item.situacao = CADASTRADO
        elif not porta.cadastra:
            item.situacao = A_CADASTRAR
        else:
            try:
                porta.cadastrar(item)
                item.situacao = CADASTRADO_AGORA
            except FonteIndisponivel as exc:
                item.situacao, item.detalhe = FALHA_NO_CADASTRO, str(exc)

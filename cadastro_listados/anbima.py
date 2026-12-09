"""ANBIMA: API de Fundos v2 (RCVM 175) - codigos, nomes comerciais, classificacao, taxas.

Contrato medido com a credencial do usuario em 07/10/2026:
- token: POST /oauth/access-token com Basic client_id:client_secret;
- dados: cabecalhos `client_id` e `access_token`; lista em paginas de 1.000
  por `tipo-fundo`; detalhe por codigo do fundo (um GET por fundo);
- nao ha filtro por CNPJ, e 34 ETFs negociados estao guardados como FIF: so a
  varredura da lista de FIF (42 paginas) os acha, por isso ela fica em cache.
"""
from __future__ import annotations

import base64
from datetime import date
from pathlib import Path

from cadastro_listados import util
from cadastro_listados.regras import informado
from cadastro_listados.rede import FonteIndisponivel, Rede

CAMINHO = "/feed/fundos/v2/fundos"
DOCUMENTACAO = "https://developers.anbima.com.br/pt/swagger-de-fundos-v2-rcvm-175/"
PAGINA_PUBLICA = "https://data.anbima.com.br/fundos/{codigo}"
TAMANHO_DA_PAGINA = 1000
MAXIMO_DE_PAGINAS = 100
# Lista pequena: o detalhe de todos e pedido, o que tambem serve para achar pelo codigo B3 um
# ticker que a B3 nao ligou a CNPJ nenhum. Lista grande: so os fundos do universo.
LISTA_PEQUENA = 600


def token(rede: Rede, url: str, cliente: str, segredo: str) -> str:
    basico = base64.b64encode(f"{cliente}:{segredo}".encode()).decode()
    try:
        resposta = rede.pedir("POST", url + "/oauth/access-token", corpo_json={"grant_type": "client_credentials"},
                              cabecalhos={"Authorization": f"Basic {basico}"})
    except FonteIndisponivel as exc:
        if exc.status:  # so o status: o corpo pode ecoar o client_id
            raise FonteIndisponivel(f"HTTP {exc.status} ao pedir o token da ANBIMA (credencial recusada?)", exc.status) from None
        raise
    valor = (resposta.json() or {}).get("access_token")
    if not valor:
        raise FonteIndisponivel("a ANBIMA não devolveu access_token")
    return valor


class Sessao:
    """A credencial e o token de uma execucao; o token e pedido na primeira chamada e renovado no 401."""

    def __init__(self, rede: Rede, url: str, cliente: str, segredo: str):
        self.rede, self.url = rede, url.rstrip("/")
        self._cliente, self._segredo, self._token = cliente, segredo, ""

    def __repr__(self) -> str:  # sem credencial
        return f"Sessao({self.url!r})"

    def _cabecalhos(self, renovar: bool = False) -> dict:
        if renovar or not self._token:
            self._token = token(self.rede, self.url, self._cliente, self._segredo)
        return {"client_id": self._cliente, "access_token": self._token}

    def pedir(self, url: str, extras: dict | None = None, **opcoes):
        """GET autenticado. So para a propria API: a credencial nunca vai para outro endereco."""
        if not url.startswith(self.url + "/"):
            raise FonteIndisponivel("endereço fora da API da ANBIMA: a credencial não foi enviada")
        try:
            return self.rede.pedir("GET", url, cabecalhos={**self._cabecalhos(), **(extras or {})}, **opcoes)
        except FonteIndisponivel as exc:
            if exc.status != 401:
                raise
        return self.rede.pedir("GET", url, cabecalhos={**self._cabecalhos(renovar=True), **(extras or {})}, **opcoes)


def listar(sessao: Sessao, tipo: str) -> list[dict]:
    fundos, pagina = [], 0
    while pagina < MAXIMO_DE_PAGINAS:
        dado = sessao.pedir(sessao.url + CAMINHO, params={"tipo-fundo": tipo, "size": TAMANHO_DA_PAGINA, "page": pagina}).json() or {}
        conteudo = [f for f in dado.get("content") or [] if isinstance(f, dict)]
        fundos.extend(conteudo)
        pagina += 1
        if not conteudo or len(fundos) >= int(dado.get("totalSize") or 0):
            break
    return fundos


def cnpjs_do_fundo(fundo: dict) -> set[str]:
    """O CNPJ do fundo e o de cada classe (no ETF sao o mesmo)."""
    ids = {util.cnpj(fundo.get("identificador_fundo"))}
    ids |= {util.cnpj(c.get("identificador_classe")) for c in fundo.get("classes") or [] if isinstance(c, dict)}
    return ids - {""}


def _varrer(sessao: Sessao, tipos, procurados: set[str], pasta: Path, hoje: date, validade: int) -> dict[str, str]:
    """codigo_fundo -> tipo dos procurados que a ANBIMA guarda fora do tipo do produto.

    A varredura (42 paginas de FIF em 08/12/2026) e refeita quando aparece um
    CNPJ nunca procurado - ETF novo nao espera a validade - ou quando ela vence
    e ainda falta alguem. O codigo achado vale para sempre.
    """
    caminho = pasta / "_varredura.json"
    guardada = util.ler_json(caminho, {}) or {}
    codigos: dict[str, dict] = guardada.get("codigos") or {}
    buscados = set(guardada.get("buscados") or [])
    try:
        vencida = (hoje - date.fromisoformat(str(guardada.get("varrida_em")))).days >= validade
    except ValueError:
        vencida = True
    faltam = procurados - set(codigos)
    if faltam and (vencida or faltam - buscados or guardada.get("tipos") != list(tipos)):
        for tipo in tipos:
            for fundo in listar(sessao, tipo):
                for cnpj in cnpjs_do_fundo(fundo) & faltam:
                    codigos[cnpj] = {"codigo_fundo": fundo.get("codigo_fundo"), "tipo": fundo.get("tipo_fundo") or tipo}
        util.gravar_json(caminho, {"varrida_em": hoje.isoformat(), "tipos": list(tipos), "codigos": codigos,
                                   "buscados": sorted(buscados | procurados)})
    return {codigos[c]["codigo_fundo"]: codigos[c]["tipo"] for c in procurados
            if c in codigos and codigos[c].get("codigo_fundo")}


def capturar(sessao: Sessao, pasta: Path, produto: str, tipos: list[str], varrer: list[str], procurados: set[str],
             hoje: date, validade_varredura: int = 7) -> dict:
    """A foto do dia para um produto: {capturado_em, detalhes: {codigo_fundo: detalhe}, falhas}."""
    destino = pasta / f"{produto}-{hoje.isoformat()}.json"
    guardada = util.ler_json(destino)
    if guardada and set(guardada.get("procurados") or []) >= procurados:
        return guardada
    codigos: dict[str, str] = {}
    achados: set[str] = set()
    for tipo in tipos:
        lista = listar(sessao, tipo)
        for fundo in lista:
            do_universo = cnpjs_do_fundo(fundo) & procurados
            achados |= do_universo
            if fundo.get("codigo_fundo") and (do_universo or len(lista) <= LISTA_PEQUENA):
                codigos[fundo["codigo_fundo"]] = tipo
    faltam = procurados - achados
    if faltam and varrer:
        codigos.update(_varrer(sessao, varrer, faltam, pasta, hoje, validade_varredura))
    ja = (guardada or {}).get("detalhes") or {}  # foto do dia feita para um universo menor: so o que falta e pedido
    detalhes, falhas, seguidas = {}, 0, 0
    for codigo in codigos:
        if codigo in ja:
            detalhes[codigo] = ja[codigo]
            continue
        try:
            detalhes[codigo] = sessao.pedir(f"{sessao.url}{CAMINHO}/{codigo}").json()
            seguidas = 0
        except FonteIndisponivel:
            falhas, seguidas = falhas + 1, seguidas + 1
            if seguidas >= 5:  # a API caiu no meio: melhor parar do que insistir 200 vezes
                raise
    foto = {"capturado_em": hoje.isoformat(), "produto": produto, "procurados": sorted(procurados),
            "detalhes": detalhes, "falhas": falhas}
    util.gravar_json(destino, foto)
    for _, antiga in util.datados(pasta, f"{produto}-", ".json")[:-3]:
        antiga.unlink(missing_ok=True)
    return foto


def baixar_documento(sessao: Sessao, url: str, destino: Path) -> Path:
    """O PDF de um documento do fundo (medido em 08/12/2026: o link do regulamento do BOVA11 devolve
    o PDF de 22 paginas com os mesmos cabecalhos da API, embora diga Content-Type application/json)."""
    resposta = sessao.pedir(url, extras={"Accept": "application/pdf, */*"}, tempo=180)
    if not resposta.corpo.startswith(b"%PDF"):
        raise FonteIndisponivel("o documento da ANBIMA não é um PDF")
    util.gravar_atomico(destino, resposta.corpo)
    return destino


# --- leitura da foto -----------------------------------------------------------------------------


def vigentes(itens) -> list[dict]:
    return [i for i in (itens or []) if isinstance(i, dict) and not i.get("data_fim_vigencia")]


class Foto:
    """Indices sobre os detalhes: por CNPJ da classe e por codigo B3 (ticker)."""

    def __init__(self, foto: dict | None):
        self.data = (foto or {}).get("capturado_em", "")
        self.por_cnpj: dict[str, tuple[dict, dict]] = {}
        self.por_ticker: dict[str, list[tuple[dict, dict, dict | None]]] = {}
        for fundo in ((foto or {}).get("detalhes") or {}).values():
            if not isinstance(fundo, dict):
                continue
            for classe in fundo.get("classes") or []:
                cnpj = util.cnpj(classe.get("identificador_classe")) or util.cnpj(fundo.get("identificador_fundo"))
                if cnpj and not classe.get("data_encerramento_classe"):
                    self.por_cnpj[cnpj] = (fundo, classe)
                elif cnpj:
                    self.por_cnpj.setdefault(cnpj, (fundo, classe))
                self._anotar_ticker((classe.get("perfil_complementar") or {}).get("codigo_b3"), fundo, classe, None)
                for sub in classe.get("subclasses") or []:
                    perfil = sub.get("perfil") or sub.get("perfil_complementar") or {}
                    self._anotar_ticker(perfil.get("codigo_b3"), fundo, classe, sub)

    def _anotar_ticker(self, codigo, fundo, classe, subclasse) -> None:
        ticker = util.texto(codigo).upper()
        if ticker:
            self.por_ticker.setdefault(ticker, []).append((fundo, classe, subclasse))


def cnpj_da_classe(fundo: dict, classe: dict) -> str:
    return util.cnpj(classe.get("identificador_classe")) or util.cnpj(fundo.get("identificador_fundo"))


def prestador(itens, papel: str) -> tuple[str, str]:
    """(CNPJ, razao social) do prestador vigente com o papel (ADMINISTRADOR, GESTOR...)."""
    for item in vigentes(itens):
        if util.chave_texto(item.get("codigo_tipo_prestador")) == util.chave_texto(papel):
            return util.cnpj(item.get("identificador")), util.texto(item.get("razao_social"))
    return "", ""


def taxa(classe: dict, tipo: str = "Global") -> dict:
    """A taxa vigente do tipo: {valor, maxima, problema, aviso, faixas}.

    Formas medidas nos ETFs em 07/10/2026: percentual (127), "maior entre % e
    valor" (26), escalonada (5, das quais 4 sem percentual unico) e "%
    acrescido de valor" (1); 77 classes sem taxa vigente. O unico tipo
    publicado e Global.
    """
    do_tipo = [t for t in vigentes(classe.get("taxas_classe")) if util.chave_texto(t.get("tipo_taxa")) == util.chave_texto(tipo)]
    if not do_tipo:
        return {"valor": None, "maxima": None, "problema": "sem taxa vigente", "aviso": "", "faixas": ""}
    item = max(do_tipo, key=lambda t: str(t.get("data_inicio_vigencia") or ""))
    valor, maxima = util.numero(item.get("valor_percentual")), util.numero(item.get("valor_percentual_taxa_maxima"))
    # A ANBIMA repete faixas e as entrega fora de ordem (WEJR11 em 08/12/2026): sai cada faixa uma vez, da menor para a maior.
    em_ordem = sorted((f for f in item.get("faixas_escalonamento") or [] if isinstance(f, dict)),
                      key=lambda f: util.numero(f.get("valor_faixa_pl_inicial")) or 0)
    faixas = "; ".join(dict.fromkeys(
        f"de R$ {util.numero_br(f.get('valor_faixa_pl_inicial'), 0) or '0'} a R$ {util.numero_br(f.get('valor_faixa_pl_final'), 0) or '...'}: "
        + (f"{util.numero_br(f.get('valor_percentual'), 4)}%" if f.get("valor_percentual") is not None
           else f"R$ {util.numero_br(f.get('valor_monetario'))}")
        for f in em_ordem))
    if valor is None:
        detalhe = f"taxa escalonada sem percentual único ({faixas})" if faixas else "taxa vigente sem percentual"
        return {"valor": None, "maxima": maxima, "problema": detalhe, "aviso": "", "faixas": faixas}
    avisos = []
    unidade = util.chave_texto(item.get("unidade_taxa"))
    piso = util.numero(item.get("valor_piso")) or util.numero(item.get("valor_monetario"))
    if "maior entre" in unidade or "acrescido" in unidade:
        avisos.append(f"{util.texto(item.get('unidade_taxa'))}: {util.numero_br(valor, 4)}% e R$ {util.numero_br(piso) or '?'}")
    if faixas:
        avisos.append(f"taxa escalonada ({faixas})")
    return {"valor": valor, "maxima": maxima, "problema": "", "aviso": "; ".join(avisos), "faixas": faixas}


def performance(classe: dict) -> float | None:
    dado = classe.get("taxa_performance")
    if not isinstance(dado, dict):
        return None
    for detalhe in dado.get("detalhes") or []:
        valor = util.numero((detalhe or {}).get("valor_percentual"))
        if valor is not None:
            return valor
    return None


def benchmark(classe: dict) -> str:
    """O indice vigente, quando a ANBIMA informa um (12 de 235 ETFs em 07/10/2026)."""
    nomes = [informado(b.get("benchmark")) for b in vigentes(classe.get("indices_benchmark"))]
    return "; ".join(dict.fromkeys(n for n in nomes if n))


def sufixos(classe: dict) -> str:
    nomes = [informado(s.get("sufixo")) for s in vigentes(classe.get("sufixos"))]
    return "; ".join(dict.fromkeys(n for n in nomes if n))


def regulamento(fundo: dict) -> dict:
    """O documento de regulamento com a vigencia mais nova: {url, data_vigencia, ...} ou {}."""
    documentos = [d for d in fundo.get("documentos") or [] if isinstance(d, dict)
                  and util.chave_texto(d.get("tipo_documento")).startswith("regulamento") and d.get("url")]
    return max(documentos, key=lambda d: str(d.get("data_vigencia") or ""), default={})

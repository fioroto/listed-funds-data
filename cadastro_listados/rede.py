"""Cliente HTTP so com a biblioteca padrao (urllib).

Por que nao `requests`: a maquina de trabalho so recebe pacote aprovado, e o
que as fontes pedem cabe no urllib - GET e POST com JSON, cookies, download em
partes e repeticao em 429 e 5xx.

A verificacao de TLS fica sempre ligada. O contexto padrao do Python ja usa o
repositorio de certificados do Windows, onde a rede corporativa instala a CA de
inspecao; `arquivo_ca` (ou SSL_CERT_FILE) soma um .pem quando isso nao bastar.
"""
from __future__ import annotations

import http.client
import http.cookiejar
import json
import os
import shutil
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path

AGENTE = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
_REPETIVEIS = (429, 500, 502, 503, 504, 529)  # 529: a API da Anthropic sobrecarregada


class FonteIndisponivel(Exception):
    """Fonte fora do ar, bloqueada pela rede ou com resposta invalida.

    A mensagem nunca leva corpo, cabecalho nem query string: e ali que moram
    token e client_id, e a mensagem vai para o relatorio. O comeco do corpo de
    um erro HTTP fica em `corpo`, fora da mensagem, para quem sabe ler o motivo
    sem vazar segredo (a API do LLM explica ali por que recusou a chamada).
    """

    def __init__(self, mensagem: str, status: int | None = None, bloqueio_de_rede: bool = False, corpo: bytes = b""):
        super().__init__(mensagem)
        self.status = status
        self.bloqueio_de_rede = bloqueio_de_rede
        self.corpo = corpo


# O urllib reescreve o nome de todo cabecalho com iniciais maiusculas
# (`client_id` sai `Client_Id`). A ANBIMA documenta `client_id` e `access_token`
# em minusculas; as conexoes abaixo devolvem a grafia que o chamador escreveu.
_GRAFIA: dict[str, str] = {}


class _ConexaoHTTP(http.client.HTTPConnection):
    def putheader(self, header, *values):
        super().putheader(_GRAFIA.get(header, header), *values)


class _ConexaoHTTPS(http.client.HTTPSConnection):
    def putheader(self, header, *values):
        super().putheader(_GRAFIA.get(header, header), *values)


class _HTTP(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_ConexaoHTTP, req)


class _HTTPS(urllib.request.HTTPSHandler):
    def __init__(self, contexto: ssl.SSLContext):
        super().__init__(context=contexto)
        self._contexto_tls = contexto

    def https_open(self, req):
        return self.do_open(_ConexaoHTTPS, req, context=self._contexto_tls)


def contexto_tls(arquivo_ca: str = "") -> ssl.SSLContext:
    contexto = ssl.create_default_context()  # no Windows carrega o repositorio do sistema
    for caminho in (arquivo_ca, os.getenv("SSL_CERT_FILE"), os.getenv("REQUESTS_CA_BUNDLE")):
        if caminho and Path(caminho).is_file():
            contexto.load_verify_locations(caminho)
    return contexto


def sem_query(url: str) -> str:
    """A URL sem query string e com o caminho encurtado, para mensagens."""
    partes = urllib.parse.urlsplit(url)
    caminho = partes.path if len(partes.path) <= 80 else partes.path[:77] + "..."
    return f"{partes.scheme}://{partes.netloc}{caminho}"


def descrever(exc: BaseException) -> tuple[str, bool]:
    """(resumo de uma linha, se parece bloqueio da rede e nao queda do site)."""
    motivo = getattr(exc, "reason", exc)
    bruto = str(motivo).lower()
    if isinstance(motivo, ssl.SSLCertVerificationError) or "certificate verify failed" in bruto:
        return "falha de TLS: certificado não confiável (aponte o .pem da empresa em [rede] arquivo_ca)", True
    if isinstance(motivo, ssl.SSLError):
        return "falha de TLS", False
    if isinstance(motivo, TimeoutError) or "timed out" in bruto:
        return "tempo esgotado", False
    if "tunnel connection failed" in bruto or "proxy" in bruto:
        return "bloqueado pelo proxy da rede", True
    if "getaddrinfo" in bruto or "name or service not known" in bruto:
        return "endereço não resolvido (sem rede ou DNS bloqueado)", True
    return "falha de conexão", False


def _espera_pedida(cabecalhos) -> float | None:
    """Retry-After em segundos; o cabecalho pode vir como numero ou como data HTTP."""
    valor = (cabecalhos.get("Retry-After") or "").strip() if cabecalhos else ""
    if not valor:
        return None
    if valor.isdigit():
        return min(float(valor), 120.0)
    try:
        return max(0.0, min(parsedate_to_datetime(valor).timestamp() - time.time(), 120.0))
    except (TypeError, ValueError):
        return None


class Resposta:
    def __init__(self, status: int, cabecalhos: dict, corpo: bytes):
        self.status = status
        self.cabecalhos = cabecalhos
        self.corpo = corpo

    def texto(self, codificacao: str = "utf-8") -> str:
        return self.corpo.decode(codificacao, "replace")

    def json(self):
        try:
            return json.loads(self.texto())
        except ValueError as exc:
            raise FonteIndisponivel("resposta sem JSON") from exc


class Rede:
    """Uma sessao: cookies, pausa por host e repeticao com espera crescente."""

    def __init__(self, cfg: dict | None = None, dormir=time.sleep):
        cfg = cfg or {}
        self.tempo = float(cfg.get("tempo_limite_s", 60))
        self.tentativas = max(1, int(cfg.get("tentativas", 4)))
        self.pausa = float(cfg.get("pausa_por_host_s", 0.3))
        self._pausas: dict[str, float] = {}
        self._ultimo: dict[str, float] = {}
        self._dormir = dormir
        manipuladores = [_HTTP(), _HTTPS(contexto_tls(cfg.get("arquivo_ca", ""))),
                         urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())]
        if cfg.get("proxy"):
            manipuladores.append(urllib.request.ProxyHandler({"http": cfg["proxy"], "https": cfg["proxy"]}))
        self._abrir = urllib.request.build_opener(*manipuladores).open

    def pausa_do_host(self, host: str, segundos: float) -> None:
        """Host que limita requisicoes (o portal da CVM responde 429 depois de ~15 seguidas)."""
        self._pausas[host] = segundos

    def _respeitar_pausa(self, host: str) -> None:
        falta = self._pausas.get(host, self.pausa) - (time.monotonic() - self._ultimo.get(host, 0.0))
        if falta > 0:
            self._dormir(falta)
        self._ultimo[host] = time.monotonic()

    def abrir(self, metodo: str, url: str, *, params: dict | None = None, corpo_json=None,
              cabecalhos: dict | None = None, ausente: tuple = (), tempo: float | None = None):
        """Abre a resposta para leitura em partes (quem chama fecha). None se o status esta em `ausente`."""
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        dados = json.dumps(corpo_json).encode("utf-8") if corpo_json is not None else None
        cab = {"User-Agent": AGENTE, "Accept": "application/json, text/plain, */*",
               "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"}
        if dados is not None:
            cab["Content-Type"] = "application/json"
        cab.update(cabecalhos or {})
        for nome in cab:
            if nome.title() != nome:
                _GRAFIA[nome.title()] = nome
        host = urllib.parse.urlsplit(url).netloc
        for tentativa in range(1, self.tentativas + 1):
            ultima = tentativa == self.tentativas
            self._respeitar_pausa(host)
            pedido = urllib.request.Request(url, data=dados, headers=cab, method=metodo)
            try:
                return self._abrir(pedido, timeout=tempo or self.tempo)
            except urllib.error.HTTPError as exc:
                status, espera = exc.code, _espera_pedida(exc.headers)
                try:
                    corpo = exc.read(4096)
                except (OSError, http.client.HTTPException):
                    corpo = b""
                exc.close()
                if status in ausente:
                    return None
                if status in _REPETIVEIS and not ultima:
                    self._dormir(espera if espera is not None else 2.0 * 2 ** (tentativa - 1))
                    continue
                raise FonteIndisponivel(f"HTTP {status} em {sem_query(url)}", status=status, corpo=corpo) from None
            except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
                resumo, bloqueio = descrever(exc)
                if not ultima and not bloqueio:
                    self._dormir(2.0 * 2 ** (tentativa - 1))
                    continue
                raise FonteIndisponivel(f"{resumo} em {sem_query(url)}", bloqueio_de_rede=bloqueio) from None
        raise FonteIndisponivel(f"sem resposta de {sem_query(url)}")  # nao alcancado

    def pedir(self, metodo: str, url: str, **opcoes) -> Resposta | None:
        resposta = self.abrir(metodo, url, **opcoes)
        if resposta is None:
            return None
        try:
            with resposta:
                return Resposta(resposta.status, dict(resposta.headers), resposta.read())
        except (OSError, http.client.HTTPException) as exc:
            raise FonteIndisponivel(f"{descrever(exc)[0]} lendo {sem_query(url)}") from None

    def baixar(self, url: str, destino: Path, *, validar=None, **opcoes) -> Path | None:
        """Baixa para `destino` passando por um .part; `validar(caminho)` devolve o motivo da recusa."""
        resposta = self.abrir("GET", url, **opcoes)
        if resposta is None:
            return None
        destino.parent.mkdir(parents=True, exist_ok=True)
        parcial = destino.with_name(destino.name + ".part")
        try:
            with resposta, open(parcial, "wb") as saida:
                shutil.copyfileobj(resposta, saida, 1 << 20)
        except (OSError, http.client.HTTPException) as exc:
            parcial.unlink(missing_ok=True)
            raise FonteIndisponivel(f"{descrever(exc)[0]} baixando {sem_query(url)}") from None
        motivo = validar(parcial) if validar else None
        if motivo:
            parcial.unlink(missing_ok=True)
            raise FonteIndisponivel(f"{motivo} em {sem_query(url)}")
        os.replace(parcial, destino)
        return destino

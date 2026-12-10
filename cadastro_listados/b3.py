"""B3, so pelo site sistemaswebb3-listados: fundos listados (sigla, CNPJ, ticker) e base de ISIN.

A lista de fundos listados, por tipo, diz que fundos entram; o detalhe de
cada um da o CNPJ e o codigo de negociacao (ticker). A base de ISIN do mesmo
site da o ISIN da cota: o de tipo CTF cujo codigo de emissor e a sigla do
fundo. Nao ha criterio de negociacao: fundo listado entra mesmo sem negocio.
"""
from __future__ import annotations

import base64
import csv
import json
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from cadastro_listados import util
from cadastro_listados.rede import FonteIndisponivel, Rede

SITE = "https://sistemaswebb3-listados.b3.com.br/"
URL_LISTADOS = SITE + "fundsListedProxy/Search/"
URL_ISIN = SITE + "isinProxy/IsinCall/"
PAGINA_LISTADOS = SITE + "fundsListedPage/"
PAGINA_ISIN = SITE + "isinPage/"
AQUECIMENTO = "https://www.b3.com.br/pt_br/produtos-e-servicos/negociacao/renda-variavel/etf/renda-variavel/etfs-listados/"
# A API devolve pagina vazia acima de 100 (medido em 08/12/2026 com pageSize 200).
TAMANHO_DA_PAGINA = 100
# Colunas de NUMERACA.TXT pelo Leiame.pdf que vem no zip: acao (N novo, A alterado, D inativado),
# ISIN, codigo do emissor e situacao do ISIN (A ativo, I inativo).
_ACAO, _ISIN, _EMISSOR, _SITUACAO = 1, 2, 3, 42


def _b64(parametros) -> str:
    """Os parametros da API vao como JSON em base64 no caminho da URL."""
    return base64.b64encode(json.dumps(parametros).encode("utf-8")).decode("ascii")


def _json_da_b3(texto: str):
    """A API as vezes devolve o JSON dentro de uma string JSON; por isso as duas leituras."""
    texto = texto.strip()
    if not texto:
        return {}
    dado = json.loads(texto)
    return json.loads(dado) if isinstance(dado, str) else dado


def _chamar(rede: Rede, base: str, operacao: str, parametros=None):
    url = f"{base}{operacao}/" + (_b64(parametros) if parametros is not None else "")
    try:
        resposta = rede.pedir("GET", url)
    except FonteIndisponivel as exc:
        if exc.status != 403:
            raise
        rede.pedir("GET", AQUECIMENTO, cabecalhos={"Accept": "text/html"})  # recebe os cookies do portal
        resposta = rede.pedir("GET", url)
    try:
        return _json_da_b3(resposta.texto())
    except ValueError as exc:
        raise FonteIndisponivel(f"o site da B3 respondeu sem JSON em {operacao}") from exc


def _em_dia(dia, hoje: date, validade: int) -> bool:
    try:
        return (hoje - date.fromisoformat(str(dia))).days < validade
    except ValueError:
        return False


# --- fundos listados -----------------------------------------------------------------------------


def ticker_do_detalhe(sigla: str, codigo, outros) -> tuple[str, str]:
    """(ticker, nota) pelo detalhe do fundo; ticker vazio quando o site nao da um.

    Vale o codigo de negociacao do detalhe quando tem a forma sigla + 2 digitos
    (BOVA11). Fora dela, vale o unico codigo dessa forma entre os demais codigos
    do mesmo detalhe: em 10/12/2026 o T10R trazia T10R0 no codigo e T10R11 nos
    demais. A nota diz quando o ticker nao veio do codigo principal, ou por que
    nao ha ticker (9 dos 252 ETFs listados nesse dia).
    """
    sigla = util.texto(sigla).upper()
    forma = re.compile(re.escape(sigla) + r"\d{2}")
    codigo = util.texto(codigo).upper()
    if forma.fullmatch(codigo):
        return codigo, ""
    demais = sorted({c for c in (util.texto(p).upper() for p in util.texto(outros).split(",")) if forma.fullmatch(c)})
    principal = (f"o código de negociação do detalhe é {codigo}, fora da forma sigla + 2 dígitos" if codigo
                 else "o detalhe do fundo não traz o código de negociação")
    if len(demais) == 1:
        return demais[0], f"{principal}; vale {demais[0]}, dos demais códigos do mesmo detalhe"
    if demais:
        return "", f"{principal}, e os demais códigos têm mais de um da forma sigla + 2 dígitos ({', '.join(demais)})"
    return "", principal


def _listar(rede: Rede, tipo: str) -> list[dict]:
    linhas, pagina = [], 1
    while pagina <= 50:
        dado = _chamar(rede, URL_LISTADOS, "GetListFunds", {"language": "pt-br", "typeFund": tipo,
                                                            "pageNumber": pagina, "pageSize": TAMANHO_DA_PAGINA})
        if not isinstance(dado, dict):
            break
        resultados = [r for r in dado.get("results") or [] if isinstance(r, dict)]
        linhas.extend(resultados)
        paginas = int((dado.get("page") or {}).get("totalPages") or 1)
        if not resultados or pagina >= paginas:
            break
        pagina += 1
    return linhas


def _detalhe(rede: Rede, tipo: str, identificador, sigla: str) -> dict:
    dado = _chamar(rede, URL_LISTADOS, "GetDetailFund", {"language": "pt-br", "idFNET": str(identificador),
                                                         "idCEM": sigla, "typeFund": tipo})
    if not isinstance(dado, dict):
        return {}
    return dado.get("detailFund") if isinstance(dado.get("detailFund"), dict) else dado


def fundos_listados(rede: Rede, pasta: Path, tipos: list[str], hoje: date, validade: int = 7,
                    validade_detalhe: int = 30) -> dict[str, dict]:
    """sigla -> {cnpj, nome, pregao, tipo, ticker, nota_ticker, detalhe_em}, dos tipos pedidos.

    A lista e refeita a cada `validade` dias. O detalhe (um GET por fundo, unica
    origem do CNPJ e do ticker) e pedido para sigla nova, para o que veio sem
    CNPJ ou sem ticker (o site preenche o do recem-listado depois) e para o que
    tem mais de `validade_detalhe` dias; os demais vem do disco, entao a
    segunda execucao custa poucas chamadas.
    """
    caminho = pasta / "listados.json"
    guardado = util.ler_json(caminho, {}) or {}
    feitos, fundos = guardado.get("tipos") or {}, guardado.get("fundos") or {}
    for tipo in tipos:
        do_tipo = [f for f in fundos.values() if f.get("tipo") == tipo]
        # Lista gravada antes de o ticker vir do detalhe (sem detalhe_em) e refeita.
        if _em_dia(feitos.get(tipo, ""), hoje, validade) and all("detalhe_em" in f for f in do_tipo):
            continue
        vistos, pedidos = set(), 0
        for linha in _listar(rede, tipo):
            sigla = util.texto(linha.get("acronym")).upper()
            if not sigla or linha.get("id") in (None, ""):
                continue
            vistos.add(sigla)
            atual = fundos.get(sigla) or {}
            if atual.get("tipo") == tipo and atual.get("cnpj") and atual.get("ticker") \
                    and _em_dia(atual.get("detalhe_em", ""), hoje, validade_detalhe):
                continue
            try:
                detalhe = _detalhe(rede, tipo, linha["id"], sigla)
            except FonteIndisponivel:
                detalhe = None
            pedidos += 1
            if detalhe is None and atual.get("tipo") == tipo and atual.get("cnpj"):
                continue  # o detalhe falhou hoje: fica o que estava em disco
            ticker, nota = ticker_do_detalhe(sigla, (detalhe or {}).get("tradingCode"), (detalhe or {}).get("tradingCodeOthers"))
            fundos[sigla] = {
                "cnpj": util.cnpj((detalhe or {}).get("cnpj")),
                "nome": util.texto((detalhe or {}).get("fundName") or linha.get("fundName")),
                "pregao": util.texto((detalhe or {}).get("tradingName") or linha.get("tradingName")),
                "tipo": tipo, "ticker": ticker,
                "nota_ticker": nota if detalhe is not None else "o detalhe do fundo não respondeu no site da B3",
                # Sem detalhe, a lista e refeita na proxima execucao e o detalhe e pedido de novo.
                "detalhe_em": hoje.isoformat() if detalhe is not None else "",
            }
            if pedidos % 25 == 0:  # execucao interrompida nao perde os detalhes ja pedidos
                util.gravar_json(caminho, {"tipos": feitos, "fundos": fundos})
        for sigla in [s for s, f in fundos.items() if f.get("tipo") == tipo and s not in vistos]:
            del fundos[sigla]  # saiu da lista: deixou de ser listado
        if all(f.get("cnpj") and f.get("detalhe_em") for f in fundos.values() if f.get("tipo") == tipo):
            feitos[tipo] = hoje.isoformat()
        util.gravar_json(caminho, {"tipos": feitos, "fundos": fundos})
    return {sigla: fundo for sigla, fundo in fundos.items() if fundo.get("tipo") in tipos}


def data_dos_listados(pasta: Path, tipos: list[str]) -> str:
    """O dia da lista mais antiga entre os tipos pedidos (a lista vale alguns dias); vazio se falta algum."""
    feitos = (util.ler_json(pasta / "listados.json", {}) or {}).get("tipos") or {}
    datas = [str(feitos.get(tipo) or "") for tipo in tipos]
    return min(datas) if datas and all(datas) else ""


def listados_em_disco(pasta: Path, tipos: list[str]) -> dict[str, dict]:
    """A ultima lista gravada, para quando o site da B3 nao responde."""
    fundos = (util.ler_json(pasta / "listados.json", {}) or {}).get("fundos") or {}
    return {sigla: fundo for sigla, fundo in fundos.items() if fundo.get("tipo") in tipos}


# --- base de ISIN --------------------------------------------------------------------------------


@dataclass
class BaseIsin:
    """Os ISINs de cota (tipo CTF) ativos da base geral de ISIN do site, por codigo de emissor."""
    data: str = ""
    por_emissor: dict[str, list[str]] = field(default_factory=dict)

    def da_sigla(self, sigla: str) -> list[str]:
        return self.por_emissor.get(util.texto(sigla).upper(), [])

    @property
    def isins(self) -> set[str]:
        return {isin for lista in self.por_emissor.values() for isin in lista}


def _recusa_da_base(caminho: Path) -> str | None:
    """Motivo de recusar o download (pagina de erro no lugar do zip), ou None."""
    try:
        with zipfile.ZipFile(caminho) as pacote:
            return None if "NUMERACA.TXT" in pacote.namelist() else "zip sem NUMERACA.TXT"
    except zipfile.BadZipFile:
        return "resposta que não é um zip"


def baixar_base_de_isin(rede: Rede, pasta: Path) -> Path:
    """A base geral de ISIN do site (zip de ~7 MB, gerado de madrugada), baixada uma vez por geracao.

    Ficam em disco a da geracao de hoje e a anterior, que serve quando o site nao responde.
    """
    indice = _chamar(rede, URL_ISIN, "GetTextDownload")
    geral = indice.get("geralPt") if isinstance(indice, dict) and isinstance(indice.get("geralPt"), dict) else {}
    ident, gerada = geral.get("id"), util.texto(geral.get("dataGeracao"))[:10]
    if not str(ident or "").isdigit() or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", gerada):
        raise FonteIndisponivel("o site da B3 não informou o arquivo geral da base de ISIN")
    destino = pasta / f"isin-{gerada}.zip"
    if not destino.is_file():
        rede.baixar(URL_ISIN + "GetFileDownload/" + _b64(int(ident)), destino, validar=_recusa_da_base, tempo=300,
                    cabecalhos={"Accept": "application/octet-stream, */*"})
        for _, antigo in util.datados(pasta, "isin-", ".zip")[:-2]:
            antigo.unlink(missing_ok=True)
    return destino


def base_de_isin_em_disco(pasta: Path) -> Path | None:
    """A base mais nova ja baixada: serve quando o site nao responde hoje (e segura as desativacoes)."""
    achados = util.datados(pasta, "isin-", ".zip")
    return achados[-1][1] if achados else None


def ler_base_de_isin(caminho: Path) -> BaseIsin:
    """Os ISINs de cota ativos por emissor; linha inativada (acao D) ou com situacao I fica fora."""
    por_emissor: dict[str, set[str]] = defaultdict(set)
    gerada = ""
    try:
        with zipfile.ZipFile(caminho) as pacote, pacote.open("NUMERACA.TXT") as arquivo:
            for bruta in arquivo:
                if b"CTF" not in bruta[:48]:  # 72 mil das 269 mil linhas em 10/12/2026: so elas passam pelo csv
                    continue
                campos = next(csv.reader([bruta.decode("latin-1").rstrip("\r\n")]), [])
                if len(campos) <= _SITUACAO:
                    continue
                isin = campos[_ISIN].strip().upper()
                if isin[6:9] != "CTF" or campos[_ACAO].strip().upper() == "D" or campos[_SITUACAO].strip().upper() == "I":
                    continue
                gerada = gerada or campos[0].strip()
                por_emissor[campos[_EMISSOR].strip().upper()].add(isin)
    except (zipfile.BadZipFile, KeyError, OSError) as exc:
        raise FonteIndisponivel(f"base de ISIN ilegível em {caminho.name} ({exc})") from exc
    dia = f"{gerada[:4]}-{gerada[4:6]}-{gerada[6:8]}" if re.fullmatch(r"\d{8}", gerada) else caminho.stem.removeprefix("isin-")
    return BaseIsin(dia, {emissor: sorted(isins) for emissor, isins in por_emissor.items()})

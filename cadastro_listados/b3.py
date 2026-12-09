"""B3: arquivo de instrumentos (ticker, ISIN, categoria) e fundos listados (CNPJ).

O arquivo de instrumentos diz o que e ativo-base negociado a vista; a API de
fundos listados diz de que fundo (CNPJ) e cada sigla. As duas se ligam por
`Asst` (arquivo) = `acronym` (API).
"""
from __future__ import annotations

import base64
import csv
import io
import json
import shutil
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from cadastro_listados import util
from cadastro_listados.rede import FonteIndisponivel, Rede

URL_TOKEN = "https://arquivos.b3.com.br/api/download/requestname"
URL_DOWNLOAD = "https://arquivos.b3.com.br/api/download/"
ARQUIVO = "InstrumentsConsolidatedFile"
URL_LISTADOS = "https://sistemaswebb3-listados.b3.com.br/fundsListedProxy/Search/"
PAGINA_LISTADOS = "https://sistemaswebb3-listados.b3.com.br/fundsListedPage/"
PAGINA_ARQUIVOS = "https://arquivos.b3.com.br/tabelas/InstrumentsConsolidated"
AQUECIMENTO = "https://www.b3.com.br/pt_br/produtos-e-servicos/negociacao/renda-variavel/etf/renda-variavel/etfs-listados/"
T1 = "FIXED INCOME TRADABLE INSTRUMENT T1"
# A API devolve pagina vazia acima de 100 (medido em 08/12/2026 com pageSize 200).
TAMANHO_DA_PAGINA = 100
SEM_NEGOCIACAO = "9999"  # TradgStartDt = 9999-12-31: instrumento criado, negociacao ainda nao aberta


def _norm(valor) -> str:
    return " ".join(str(valor or "").replace("\xa0", " ").split()).upper()


# --- arquivo de instrumentos ---------------------------------------------------------------------


def _status(primeira_linha: bytes) -> str:
    """"Status do Arquivo: Final" ou "Parcial", na primeira linha do CSV."""
    texto = primeira_linha.decode("latin-1", "replace")
    return "Final" if "Final" in texto else ("Parcial" if "Parcial" in texto else "")


def instrumentos(rede: Rede, pasta: Path, hoje: date, janela: int = 45, aceitar_parcial: bool = False) -> dict:
    """O arquivo de instrumentos final mais novo: {dia, status, caminho, parcial_mais_novo}.

    A B3 nem sempre publica o arquivo do dia: em 08/12/2026 o final mais novo
    era o de 11/11/2026, o de 12/11 estava parcial e as datas seguintes
    respondiam 400. Por isso o recuo, dia a dia, ate achar um final.
    """
    pasta.mkdir(parents=True, exist_ok=True)
    # A sondagem do dia fica anotada: rodar duas vezes no mesmo dia nao repete o recuo.
    anotacao = pasta / "_sondagem.json"
    feita = util.ler_json(anotacao, {}) or {}
    if feita.get("feita_em") == hoje.isoformat() and feita.get("parcial") == aceitar_parcial \
            and (pasta / str(feita.get("arquivo"))).is_file():
        return {"dia": date.fromisoformat(feita["dia"]), "status": feita["status"], "caminho": pasta / feita["arquivo"],
                "parcial_mais_novo": date.fromisoformat(feita["parcial_mais_novo"]) if feita.get("parcial_mais_novo") else None}
    achado = _sondar(rede, pasta, hoje, janela, aceitar_parcial)
    util.gravar_json(anotacao, {"feita_em": hoje.isoformat(), "parcial": aceitar_parcial, "dia": achado["dia"].isoformat(),
                                "status": achado["status"], "arquivo": achado["caminho"].name,
                                "parcial_mais_novo": achado["parcial_mais_novo"].isoformat() if achado["parcial_mais_novo"] else None})
    return achado


def _sondar(rede: Rede, pasta: Path, hoje: date, janela: int, aceitar_parcial: bool) -> dict:
    parcial_mais_novo = None
    for recuo in range(janela + 1):
        dia = hoje - timedelta(days=recuo)
        if dia.weekday() >= 5:
            continue
        guardado = pasta / f"instrumentos-{dia.isoformat()}.csv"
        if guardado.is_file():
            return {"dia": dia, "status": "Final", "caminho": guardado, "parcial_mais_novo": parcial_mais_novo}
        pedido = rede.pedir("GET", URL_TOKEN, params={"fileName": ARQUIVO, "date": dia.isoformat()}, ausente=(400, 404))
        token = (pedido.json() or {}).get("token") if pedido else None
        if not token:
            continue
        resposta = rede.abrir("GET", URL_DOWNLOAD, params={"token": token}, ausente=(400, 404), tempo=300)
        if resposta is None:
            continue
        with resposta:
            primeira = resposta.readline()
            status = _status(primeira)
            if status == "Parcial" and not aceitar_parcial:
                parcial_mais_novo = parcial_mais_novo or dia
                continue
            if not status:
                raise FonteIndisponivel(f"arquivo de instrumentos de {util.data_br(dia)} sem a linha de status")
            # O parcial nao vira cache: amanha ele pode ter virado final.
            destino = guardado if status == "Final" else pasta / f"instrumentos-{dia.isoformat()}-parcial.csv"
            parte = destino.with_name(destino.name + ".part")
            with open(parte, "wb") as saida:
                saida.write(primeira)
                shutil.copyfileobj(resposta, saida, 1 << 20)
            parte.replace(destino)
        return {"dia": dia, "status": status, "caminho": destino, "parcial_mais_novo": parcial_mais_novo}
    raise FonteIndisponivel(f"a B3 não publicou arquivo de instrumentos nos últimos {janela} dias")


def em_disco(pasta: Path) -> dict | None:
    """O arquivo final mais novo ja baixado: serve quando a B3 nao responde hoje (e segura as desativacoes)."""
    finais = [(dia, caminho) for dia, caminho in util.datados(pasta, "instrumentos-", ".csv") if "parcial" not in caminho.name]
    if not finais:
        return None
    dia, caminho = finais[-1]
    return {"dia": dia, "status": "Final", "caminho": caminho, "parcial_mais_novo": None}


def ler_instrumentos(caminho: Path) -> list[dict]:
    """As linhas do CSV (latin-1, ponto e virgula), pulando a linha de status."""
    with open(caminho, encoding="latin-1", newline="") as arquivo:
        arquivo.readline()
        return list(csv.DictReader(arquivo, delimiter=";"))


def classificar(linha: dict, categorias: set[str], renda_fixa_t1: bool) -> str:
    """"base" para a cota negociada a vista; senao, o motivo de ficar fora.

    O final do ticker nao decide: SUPF12 e AFCV12 sao cotas e CDHY15 e recibo
    com ISIN de cota (arquivo de 11/11/2026). Quem decide e a evidencia do
    proprio arquivo - categoria, segmento, mercado, especificacao e ISIN.
    """
    categoria, segmento = _norm(linha.get("SctyCtgyNm")), _norm(linha.get("SgmtNm"))
    mercado, especificacao = _norm(linha.get("MktNm")), _norm(linha.get("SpcfctnCd"))
    if categoria == "RECEIPTS" or especificacao.startswith("REC"):
        return "recibo"
    if categoria == "RIGHTS" or especificacao.startswith("DIR"):
        return "direito"
    if "BLOCK" in segmento:
        return "lote de bloco"
    if segmento == "ODD LOT":
        return "fracionário"
    if "PRIMARY MARKET" in categoria or "PRIMARY MARKET" in segmento:
        return "mercado primário"
    if (linha.get("ISIN") or "")[6:9] != "CTF":
        return "ISIN que não é de cota"
    if categoria in categorias and segmento == "CASH" and mercado == "EQUITY-CASH":
        return "base"
    # E assim que a B3 publica o mercado a vista do ETF de renda fixa.
    if renda_fixa_t1 and categoria == T1 and segmento == "FORWARD" and mercado == "FIXED INCOME":
        return "base"
    return "outro segmento"


def ativos_base(linhas: list[dict], categorias: set[str], renda_fixa_t1: bool) -> tuple[list[dict], Counter]:
    """(ativos-base, quantos instrumentos dos mesmos fundos ficaram fora, por motivo)."""
    categorias = {_norm(c) for c in categorias}
    base, fora = [], []
    for linha in linhas:
        motivo = classificar(linha, categorias, renda_fixa_t1)
        if motivo != "base":
            fora.append((linha.get("Asst") or "", motivo))
            continue
        inicio = (linha.get("TradgStartDt") or "")[:10]
        base.append({
            "ticker": (linha.get("TckrSymb") or "").strip().upper(),
            "isin": (linha.get("ISIN") or "").strip().upper(),
            "asst": (linha.get("Asst") or "").strip().upper(),
            "categoria": _norm(linha.get("SctyCtgyNm")),
            "especificacao": _norm(linha.get("SpcfctnCd")),
            "negociado": not inicio.startswith(SEM_NEGOCIACAO),
        })
    siglas = {a["asst"] for a in base}
    ignorados = Counter(motivo for sigla, motivo in fora
                        if sigla.strip().upper() in siglas and motivo in
                        ("recibo", "direito", "lote de bloco", "fracionário", "mercado primário"))
    return base, ignorados


# --- fundos listados -----------------------------------------------------------------------------


def _b64(parametros: dict) -> str:
    """Os parametros da API vao como JSON em base64 no caminho da URL."""
    return base64.b64encode(json.dumps(parametros).encode("utf-8")).decode("ascii")


def _json_da_b3(texto: str):
    """A API as vezes devolve o JSON dentro de uma string JSON; por isso as duas leituras."""
    texto = texto.strip()
    if not texto:
        return {}
    dado = json.loads(texto)
    return json.loads(dado) if isinstance(dado, str) else dado


def _chamar(rede: Rede, operacao: str, parametros: dict):
    url = f"{URL_LISTADOS}{operacao}/{_b64(parametros)}"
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
        raise FonteIndisponivel(f"a API de fundos listados respondeu sem JSON em {operacao}") from exc


def _listar(rede: Rede, tipo: str) -> list[dict]:
    linhas, pagina = [], 1
    while pagina <= 50:
        dado = _chamar(rede, "GetListFunds", {"language": "pt-br", "typeFund": tipo,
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
    dado = _chamar(rede, "GetDetailFund", {"language": "pt-br", "idFNET": str(identificador),
                                           "idCEM": sigla, "typeFund": tipo})
    if not isinstance(dado, dict):
        return {}
    return dado.get("detailFund") if isinstance(dado.get("detailFund"), dict) else dado


def fundos_listados(rede: Rede, pasta: Path, tipos: list[str], hoje: date, validade: int = 7) -> dict[str, dict]:
    """sigla -> {cnpj, nome, pregao, tipo}, dos tipos pedidos.

    A lista e refeita a cada `validade` dias; o detalhe (um GET por fundo, e a
    unica origem do CNPJ) so e pedido para sigla nova, entao a segunda execucao
    custa poucas chamadas.
    """
    caminho = pasta / "listados.json"
    guardado = util.ler_json(caminho, {}) or {}
    feitos, fundos = guardado.get("tipos") or {}, guardado.get("fundos") or {}
    for tipo in tipos:
        try:
            em_dia = (hoje - date.fromisoformat(feitos.get(tipo, ""))).days < validade
        except ValueError:
            em_dia = False
        if em_dia:
            continue
        vistos, novos = set(), 0
        for linha in _listar(rede, tipo):
            sigla = util.texto(linha.get("acronym")).upper()
            if not sigla or linha.get("id") in (None, ""):
                continue
            vistos.add(sigla)
            atual = fundos.get(sigla)
            if atual and atual.get("cnpj") and atual.get("tipo") == tipo:
                continue
            try:
                detalhe = _detalhe(rede, tipo, linha["id"], sigla)
            except FonteIndisponivel:
                detalhe = {}  # sem CNPJ: o ativo sai impedido e o detalhe e tentado de novo na proxima lista
            fundos[sigla] = {
                "cnpj": util.cnpj(detalhe.get("cnpj")),
                "nome": util.texto(detalhe.get("fundName") or linha.get("fundName")),
                "pregao": util.texto(detalhe.get("tradingName") or linha.get("tradingName")),
                "tipo": tipo,
            }
            novos += 1
            if novos % 25 == 0:  # execucao interrompida nao perde os detalhes ja pedidos
                util.gravar_json(caminho, {"tipos": feitos, "fundos": fundos})
        for sigla in [s for s, f in fundos.items() if f.get("tipo") == tipo and s not in vistos]:
            del fundos[sigla]  # saiu da lista: deixou de ser listado
        if all(f.get("cnpj") for f in fundos.values() if f.get("tipo") == tipo):
            feitos[tipo] = hoje.isoformat()  # com detalhe faltando, a lista e refeita na proxima execucao
        util.gravar_json(caminho, {"tipos": feitos, "fundos": fundos})
    return {sigla: fundo for sigla, fundo in fundos.items() if fundo.get("tipo") in tipos}


def data_dos_listados(pasta: Path, tipos: list[str]) -> str:
    """O dia da lista mais antiga entre os tipos pedidos (a lista vale alguns dias); vazio se falta algum."""
    feitos = (util.ler_json(pasta / "listados.json", {}) or {}).get("tipos") or {}
    datas = [str(feitos.get(tipo) or "") for tipo in tipos]
    return min(datas) if datas and all(datas) else ""


def listados_em_disco(pasta: Path, tipos: list[str]) -> dict[str, dict]:
    """A ultima lista gravada, para quando a API de fundos listados nao responde."""
    fundos = (util.ler_json(pasta / "listados.json", {}) or {}).get("fundos") or {}
    return {sigla: fundo for sigla, fundo in fundos.items() if fundo.get("tipo") in tipos}

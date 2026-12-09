"""Funcoes pequenas usadas por todos os modulos: CNPJ, texto, numero, data e disco.

Nada aqui conhece fonte nem layout; assim os modulos de fonte nao dependem uns
dos outros.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

_VAZIOS = ("", "-", "--", "nan", "none", "null")
_MARCAS = re.compile("[™®℠©]")


def texto(valor) -> str:
    """Texto limpo; vazio para None e para os marcadores de ausencia das fontes."""
    if valor is None:
        return ""
    limpo = " ".join(str(valor).replace("\xa0", " ").split())
    return "" if limpo.lower() in _VAZIOS else limpo


def sem_acento(valor: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", valor) if not unicodedata.combining(c))


def chave_texto(valor) -> str:
    """Forma de comparar texto: sem caixa, sem acento e sem espaco duplo.

    A ANBIMA escreve "Nao se aplica" e "Nao se Aplica" no mesmo campo (141 e 94
    dos 235 ETFs em 07/10/2026); sem isto cada grafia viraria uma alteracao.
    """
    return " ".join(sem_acento(texto(valor)).casefold().split())


def compacto(valor) -> str:
    """So letras e digitos, sem acento: o texto extraido de PDF quebra palavras
    e espacos de formas que so esta forma atravessa ("Ad justed" -> "adjusted").

    Os simbolos de marca (TM, R, SM, C) saem antes: a normalizacao transforma o
    simbolo de marca registrada nas letras "TM", e "MarketVector(TM) Brazil"
    deixaria de casar com "MarketVector Brazil".
    """
    return re.sub(r"[^a-z0-9]", "", sem_acento(_MARCAS.sub("", str(valor or ""))).lower())


def so_digitos(valor) -> str:
    return re.sub(r"\D", "", str(valor or ""))


def cnpj(valor) -> str:
    """CNPJ com 14 digitos, ou vazio.

    Planilha que guardou o CNPJ como numero perde os zeros a esquerda
    (02.332.886/0001-04 vira 2332886000104); por isso o preenchimento.
    """
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    digitos = so_digitos(valor)
    if not digitos or len(digitos) > 14 or not int(digitos):
        return ""
    return digitos.zfill(14)


def cnpj_mascara(valor) -> str:
    d = cnpj(valor)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if d else ""


def raiz_cnpj(valor) -> str:
    return cnpj(valor)[:8]


def numero(valor) -> float | None:
    """Numero de fonte ou de planilha: aceita float, "0,10", "1.234,5" e "0.10%"."""
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor) if valor == valor else None  # NaN != NaN
    limpo = texto(valor).replace("%", "").replace(" ", "")
    if not limpo:
        return None
    if "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    try:
        return float(limpo)
    except ValueError:
        return None


def data_iso(valor) -> str:
    """AAAA-MM-DD a partir de date, datetime, "AAAA-MM-DD..." ou "DD/MM/AAAA"; vazio se nao for data."""
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    limpo = texto(valor)
    achado = re.match(r"(\d{4})-(\d{2})-(\d{2})", limpo)
    if achado:
        ano, mes, dia = achado.groups()
    else:
        achado = re.match(r"(\d{2})/(\d{2})/(\d{4})", limpo)
        if not achado:
            return ""
        dia, mes, ano = achado.groups()
    try:
        return date(int(ano), int(mes), int(dia)).isoformat()
    except ValueError:
        return ""


def data_br(valor) -> str:
    iso = data_iso(valor)
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso else ""


def milhar(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def contagem(n, singular: str, plural: str) -> str:
    return f"{milhar(n)} {singular if int(n) == 1 else plural}"


def numero_br(valor, casas: int = 2) -> str:
    n = numero(valor)
    if n is None:
        return ""
    return f"{n:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def dias_uteis_entre(inicio: date, fim: date) -> int:
    """Dias de semana depois de `inicio` ate `fim` (feriado conta: serve so para alertar atraso)."""
    dias, dia = 0, inicio
    while dia < fim:
        dia += timedelta(days=1)
        dias += dia.weekday() < 5
    return dias


# --- disco ---------------------------------------------------------------------------------------


def gravar_atomico(caminho: Path, dados: bytes) -> None:
    """Grava num arquivo ao lado e troca no fim: execucao interrompida nao deixa arquivo pela metade."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    parcial = caminho.with_name(caminho.name + ".part")
    parcial.write_bytes(dados)
    os.replace(parcial, caminho)


def gravar_json(caminho: Path, dado) -> None:
    gravar_atomico(caminho, json.dumps(dado, ensure_ascii=False, indent=1, default=str).encode("utf-8"))


def ler_json(caminho: Path, padrao=None):
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def datados(pasta: Path, prefixo: str = "", sufixo: str = ".json") -> list[tuple[date, Path]]:
    """Arquivos `<prefixo>AAAA-MM-DD<sufixo>` da pasta, do mais antigo ao mais novo."""
    achados = []
    for arquivo in Path(pasta).glob(f"{prefixo}*{sufixo}"):
        try:
            dia = date.fromisoformat(arquivo.name[len(prefixo):len(prefixo) + 10])
        except ValueError:
            continue
        achados.append((dia, arquivo))
    return sorted(achados)

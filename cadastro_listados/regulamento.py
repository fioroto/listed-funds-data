"""Leitura do regulamento: documento vigente, texto por pagina, pergunta ao LLM, conferencia e cache.

O que e de cada assunto (indice, taxa) fica no modulo do assunto: a pergunta,
a conferencia da resposta e a linha do cache. Aqui fica o que os dois usam:

- o documento: o PDF do link da ANBIMA; sem link, ou se o download falhar, o
  regulamento vigente no portal da CVM;
- o texto de cada pagina, extraido uma vez e guardado ao lado do PDF;
- a pergunta: a pagina 1 e as paginas que mais falam do assunto;
- a conferencia: resposta sem o objeto JSON e falha, nao leitura; resposta
  recusada ganha uma rodada de correcao;
- o cache (`leituras/<assunto>.csv`): por CNPJ de classe, a leitura mais nova
  e, se ela nao achou o valor, a ultima que achou;
- a fila: quem precisa de leitura, tres falhas seguidas param, o cache e
  gravado a cada 10 leituras.
"""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable

from cadastro_listados import anbima, cvm_portal, util
from cadastro_listados.llm import Cliente, LLMIndisponivel
from cadastro_listados.rede import FonteIndisponivel, Rede
from cadastro_listados.universo import Ativo

ENCONTRADO = "encontrado"
NAO_CONSTA = "não consta"
RECUSADA = "recusada"
ILEGIVEL = "ilegível"
FALHAS_PARA_PARAR = 3
LIMITE_DA_PERGUNTA = 20_000
PAGINAS_DO_ASSUNTO = 5
PESO_DA_DEFINICAO = 6
TRECHO_MINIMO = 12
# Abaixo disto o texto extraido nao e texto: PDF digitalizado ou fonte sem mapa Unicode
# (medido em 29/09/2026 em 495 regulamentos de ETF: 4 ilegiveis com razao ate 0,08; os demais, 0,87 ou mais).
RAZAO_MINIMA_DE_LETRAS = 0.5
TEXTO_MINIMO = 200

CORRECAO = """

Sua resposta anterior:
{resposta}

Ela não passou na conferência automática: {problema}. A conferência exige que o trecho esteja no texto da página \
citada, letra por letra (espaço, pontuação e acento não contam), {exigencia}. Responda de novo, no mesmo formato JSON."""


# --- cache de leituras ---------------------------------------------------------------------------


def achou(leitura: dict | None, campo: str) -> bool:
    return bool(leitura) and leitura.get("resultado") == ENCONTRADO and bool(leitura.get(campo))


def que_vale(leitura: dict | None, campo: str) -> dict | None:
    """A leitura que da o valor: a mais nova, se achou; senao a anterior que achou (a releitura falhou)."""
    if achou(leitura, campo):
        return leitura
    anterior = (leitura or {}).get("anterior")
    return anterior if achou(anterior, campo) else None


class Leituras:
    """Um arquivo de leituras: por CNPJ de classe, a leitura mais nova e, se ela nao achou `campo`, a ultima que achou.

    A leitura que achou nao e apagada pela releitura que falha: o fundo nao
    perde indice nem taxa quando o regulamento muda, e a falha costuma ser do
    modelo. `de` devolve a mais nova, com a que achou em "anterior".
    """

    def __init__(self, caminho: Path, colunas: tuple[str, ...], campo: str):
        self.caminho, self.colunas, self.campo = caminho, colunas, campo
        self._por_cnpj: dict[str, list[dict]] = {}
        self.alterado = False
        if caminho.is_file():
            with open(caminho, encoding="utf-8-sig", newline="") as arquivo:
                for linha in csv.DictReader(arquivo, delimiter=";"):
                    if util.cnpj(linha.get("cnpj")):
                        self._guardar({c: (linha.get(c) or "").strip() for c in colunas})

    def __len__(self) -> int:
        return len(self._por_cnpj)

    def _guardar(self, linha: dict) -> None:
        cnpj = util.cnpj(linha["cnpj"])
        achadas = [l for l in self._por_cnpj.get(cnpj, []) if achou(l, self.campo)]
        self._por_cnpj[cnpj] = [linha] if achou(linha, self.campo) else achadas[-1:] + [linha]

    def de(self, cnpj: str) -> dict | None:
        linhas = self._por_cnpj.get(util.cnpj(cnpj))
        if not linhas:
            return None
        return linhas[-1] if len(linhas) == 1 else {**linhas[-1], "anterior": linhas[0]}

    def que_vale(self, cnpj: str) -> dict | None:
        return que_vale(self.de(cnpj), self.campo)

    def registrar(self, leitura: dict) -> None:
        self._guardar({c: str(leitura.get(c) or "").strip() for c in self.colunas})
        self.alterado = True

    def gravar(self) -> None:
        if not self.alterado:
            return
        saida = io.StringIO(newline="")
        escritor = csv.DictWriter(saida, self.colunas, delimiter=";", lineterminator="\n")
        escritor.writeheader()
        for cnpj in sorted(self._por_cnpj):
            escritor.writerows(self._por_cnpj[cnpj])
        util.gravar_atomico(self.caminho, ("﻿" + saida.getvalue()).encode("utf-8"))
        self.alterado = False


def vencida(leitura: dict, vigencia_na_fonte: str) -> bool:
    """A fonte mostra regulamento com vigencia posterior ao documento lido (ou, sem a data dele, ao dia da leitura)."""
    referencia = (leitura.get("data_documento") or leitura.get("lido_em") or "")[:10]
    return bool(vigencia_na_fonte) and vigencia_na_fonte[:10] > referencia


def vigencia_na_fonte(ativo: Ativo) -> str:
    """A vigencia do regulamento que a ANBIMA publica para o fundo (vem na captura, sem custo)."""
    return util.data_iso(anbima.regulamento(ativo.anb_fundo or {}).get("data_vigencia"))


def assinatura(cliente: Cliente) -> str:
    """Quem leu, como fica em `lido_por`: formato e modelo."""
    return f"leitura automática ({cliente.nome})"


def precisa_reler(ativo: Ativo, leitura: dict, leitor: str) -> bool:
    """A leitura existente precisa ser refeita: a fonte mostra regulamento mais novo, ou ela nao achou o valor e e de outro modelo.

    Quem troca de modelo espera que as leituras que nao acharam sejam refeitas,
    sem apagar linha a mao. Leitura sem valor do mesmo modelo no mesmo
    regulamento nao se repete.
    """
    if vencida(leitura, vigencia_na_fonte(ativo)):
        return True
    return bool(leitor) and leitura.get("resultado") in (NAO_CONSTA, RECUSADA) and leitura.get("lido_por") != leitor


# --- documento e texto ---------------------------------------------------------------------------


@dataclass
class Documento:
    caminho: Path
    fonte: str          # "ANBIMA" ou "portal da CVM"
    identificador: str
    data: str           # vigencia, AAAA-MM-DD
    link: str = ""


def obter_documento(ativo: Ativo, sessao: anbima.Sessao | None, rede: Rede, pasta: Path, tipos_cvm: list[str]) -> Documento | None:
    """O regulamento vigente: o PDF do link da ANBIMA; sem link, ou se o download falhar, o do portal da CVM."""
    destino = pasta / ativo.cnpj_classe
    regulamento = anbima.regulamento(ativo.anb_fundo or {})
    if regulamento and sessao is not None:
        vigencia = util.data_iso(regulamento.get("data_vigencia"))
        caminho = destino / f"anbima-{vigencia or 'sem-data'}.pdf"
        try:
            if not caminho.is_file():
                anbima.baixar_documento(sessao, regulamento["url"], caminho)
            return Documento(caminho, "ANBIMA", regulamento["url"].rsplit("/", 1)[-1].removesuffix(".pdf"), vigencia, regulamento["url"])
        except FonteIndisponivel:
            pass  # cai para o portal da CVM
    cnpj_do_fundo = util.cnpj((ativo.fundo or {}).get("CNPJ_Fundo")) or ativo.cnpj_classe
    achado = cvm_portal.regulamento_vigente(rede, cnpj_do_fundo, tipos_cvm, destino)
    if achado is None:
        return None
    return Documento(achado["caminho"], "portal da CVM", achado["identificador"], achado["data"], achado["link"])


def limpar(texto: str) -> str:
    """Religa palavra quebrada no fim da linha e colapsa espacos."""
    texto = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", texto or "")
    return re.sub(r"\s+", " ", texto).strip()


def paginas_do_pdf(caminho: Path) -> list[str]:
    """O texto de cada pagina, guardado ao lado do PDF (`.txt`, paginas separadas por \\f): a extracao roda uma vez."""
    guardado = caminho.with_suffix(".txt")
    if guardado.is_file():
        return guardado.read_text(encoding="utf-8").split("\f")
    from pypdf import PdfReader  # so quem liga a leitura por LLM precisa do pacote

    paginas = []
    for pagina in PdfReader(str(caminho)).pages:
        try:
            paginas.append(limpar(pagina.extract_text() or ""))
        except Exception:  # noqa: BLE001 - uma pagina ilegivel nao perde o resto do documento
            paginas.append("")
    util.gravar_atomico(guardado, "\f".join(paginas).encode("utf-8"))
    return paginas


def legivel(paginas: list[str]) -> bool:
    sem_espaco = re.sub(r"\s", "", "".join(paginas))
    if len(sem_espaco) < TEXTO_MINIMO:
        return False
    return len(re.findall(r"[^\W\d_]", sem_espaco)) / len(sem_espaco) >= RAZAO_MINIMA_DE_LETRAS


# --- pergunta e resposta -------------------------------------------------------------------------


def paginas_da_pergunta(paginas: list[str], ancoras: tuple[str, ...], termo: re.Pattern | None = None) -> list[int]:
    """A pagina 1 e ate PAGINAS_DO_ASSUNTO das que mais falam do assunto, dentro de LIMITE_DA_PERGUNTA caracteres.

    A pagina pontua pelas palavras-ancora (no texto compacto: o pypdf quebra
    palavra no meio) e, com peso maior, pelo termo definido do assunto.
    """
    def pontos(pagina: str) -> int:
        definicoes = len(termo.findall(pagina)) if termo is not None else 0
        return sum(util.compacto(pagina).count(a) for a in ancoras) + PESO_DA_DEFINICAO * definicoes

    ordem = sorted((-pontos(p), n) for n, p in enumerate(paginas, 1))
    escolhidas, total = [1], min(len(paginas[0]), LIMITE_DA_PERGUNTA) if paginas else 0
    for valor, numero in ordem:
        tamanho = len(paginas[numero - 1])
        if valor < 0 and numero != 1 and len(escolhidas) <= PAGINAS_DO_ASSUNTO and total + tamanho <= LIMITE_DA_PERGUNTA:
            escolhidas.append(numero)
            total += tamanho
    return sorted(escolhidas)


def pergunta(ativo: Ativo, documento: Documento, paginas: list[str], escolhidas: list[int]) -> str:
    nome = util.texto((ativo.classe or {}).get("Denominacao_Social")) or ativo.nome_b3
    linhas = [f"Fundo: {ativo.ticker or ativo.sigla} | {nome}", f"CNPJ da classe: {util.cnpj_mascara(ativo.cnpj_classe)}",
              f"Regulamento: {documento.fonte}, vigente desde {util.data_br(documento.data) or '-'}, {len(paginas)} páginas"]
    for numero in escolhidas:
        texto = paginas[numero - 1][:LIMITE_DA_PERGUNTA]
        if texto:
            linhas += ["", f"--- página {numero} ---", texto]
    return "\n".join(linhas) + "\n"


def da_resposta(texto: str) -> dict:
    """O objeto JSON da resposta, tolerando cerca de codigo e texto em volta. Sem objeto, ValueError."""
    candidatos = []
    cerca = re.search(r"```(?:json)?\s*(.*?)```", texto, re.S)
    if cerca:
        candidatos.append(cerca.group(1))
    candidatos.append(texto)
    inicio, fim = texto.find("{"), texto.rfind("}")
    if 0 <= inicio < fim:
        candidatos.append(texto[inicio:fim + 1])
    for candidato in candidatos:
        try:
            dado = json.loads(candidato.strip())
        except ValueError:
            continue
        if isinstance(dado, dict):
            return dado
    raise ValueError("a resposta não trouxe o objeto JSON pedido")


def onde_esta(trecho, declarada, paginas: list[str]) -> int | None:
    """A pagina em que o trecho esta, letra por letra no texto compacto (a declarada primeiro); None se nao esta.

    Espaco, pontuacao e acento nao contam: o pypdf quebra palavra, troca aspas
    e perde acento. Trecho que atravessa a quebra de pagina fica na declarada.
    """
    alvo = util.compacto(trecho)
    if len(alvo) < TRECHO_MINIMO:
        return None
    try:
        numero = int(str(declarada).strip())
    except (TypeError, ValueError):
        numero = 0
    ordem = ([numero] if 1 <= numero <= len(paginas) else []) + [n for n in range(1, len(paginas) + 1) if n != numero]
    for n in ordem:
        if alvo in util.compacto(paginas[n - 1]):
            return n
    if alvo in util.compacto(" ".join(paginas)):
        return numero if 1 <= numero <= len(paginas) else 1
    return None


def perguntar(cliente: Cliente, sistema: str, texto: str, conferir: Callable[[dict], tuple[str, object]],
              exigencia: str) -> tuple[dict, object, str]:
    """Uma pergunta e, se a conferencia recusar, uma correcao. (resposta, onde, problema); problema vazio = aceita.

    Resposta sem o objeto JSON nao e leitura do regulamento: e modelo ou
    configuracao fora do formato. Gravada como recusada, ficaria no cache ate o
    regulamento mudar; como falha (LLMIndisponivel), conta para a parada e e
    tentada de novo na proxima execucao.
    """
    resposta_bruta = cliente.perguntar(sistema, texto)
    resposta, onde, problema = {}, None, ""
    for tentativa in (1, 2):
        try:
            resposta = da_resposta(resposta_bruta)
            problema, onde = conferir(resposta)
        except ValueError as exc:
            resposta, onde, problema = {}, None, str(exc)
        if not problema or tentativa == 2:
            break
        resposta_bruta = cliente.perguntar(sistema, texto + CORRECAO.format(resposta=resposta_bruta[:2000], problema=problema,
                                                                            exigencia=exigencia))
    if problema and not resposta:
        raise LLMIndisponivel(f"o modelo respondeu fora do formato pedido: {problema}")
    return resposta, onde, problema


def cabecalho(cliente: Cliente, ativo: Ativo, documento: Documento, hoje: date) -> dict:
    """As colunas da linha do cache que nao dependem do assunto."""
    # Fundo listado depois do arquivo de instrumentos ainda nao tem ticker: fica a sigla da B3, para a linha ser achada.
    return {"cnpj": ativo.cnpj_classe, "ticker": ativo.ticker or ativo.sigla, "documento": documento.identificador,
            "data_documento": documento.data, "fonte_documento": documento.fonte,
            "lido_por": assinatura(cliente) if not getattr(cliente, "reserva", "")
            else f"leitura automática ({cliente.nome}; respondeu o modelo de reserva {cliente.reserva})",
            "lido_em": hoje.isoformat()}


# --- fila ----------------------------------------------------------------------------------------


def ler_pendentes(ativos: list[Ativo], leituras: Leituras, cliente: Cliente, sessao: anbima.Sessao | None, rede: Rede,
                  pasta: Path, tipos_cvm: list[str], hoje: date, precisa_ler: Callable[[Ativo, dict | None, str], bool],
                  ler: Callable[[Cliente, Ativo, Documento, list[str], date], dict], avisar=lambda texto: None,
                  rotulo: str = "regulamentos lidos") -> dict:
    """Le o regulamento dos ativos que precisam. Devolve o resumo e, por CNPJ, por que nao houve leitura."""
    resumo = {"lidos": 0, "encontrados": 0, "nao_consta": 0, "recusadas": 0, "ilegiveis": 0, "sem_regulamento": 0,
              "falhas": 0, "parou": "", "motivos": {}}
    leitor = assinatura(cliente)
    pendentes = [a for a in ativos if a.cnpj_classe and (a.classe or a.fundo) and precisa_ler(a, leituras.de(a.cnpj_classe), leitor)]
    vistos: set[str] = set()
    seguidas = 0
    for numero, ativo in enumerate(pendentes, 1):
        cnpj = ativo.cnpj_classe
        if cnpj in vistos:
            continue
        vistos.add(cnpj)
        if seguidas >= FALHAS_PARA_PARAR:
            resumo["motivos"][cnpj] = "a leitura por LLM parou nesta execução depois de três falhas seguidas"
            continue
        try:
            documento = obter_documento(ativo, sessao, rede, pasta, tipos_cvm)
            if documento is None:
                resumo["sem_regulamento"] += 1
                resumo["motivos"][cnpj] = "não há regulamento no link da ANBIMA nem no portal da CVM"
                continue
            lida = leituras.de(cnpj)
            if lida and (lida["fonte_documento"], lida["documento"]) == (documento.fonte, documento.identificador) \
                    and (achou(lida, leituras.campo) or lida["lido_por"] == leitor):
                continue  # a fonte anuncia regulamento novo, mas o documento que ela entrega e o que ja foi lido
            paginas = paginas_do_pdf(documento.caminho)
            if not legivel(paginas):
                resumo["ilegiveis"] += 1
                leituras.registrar({"cnpj": cnpj, "ticker": ativo.ticker, "resultado": ILEGIVEL, "documento": documento.identificador,
                                    "data_documento": documento.data, "fonte_documento": documento.fonte, "lido_em": hoje.isoformat()})
                continue
            leitura = ler(cliente, ativo, documento, paginas, hoje)
        except LLMIndisponivel as exc:
            seguidas += 1
            resumo["falhas"] += 1
            resumo["motivos"][cnpj] = f"a leitura por LLM falhou ({exc})"
            if seguidas >= FALHAS_PARA_PARAR:
                resumo["parou"] = f"três falhas seguidas da leitura por LLM ({exc}); o que está em cache continua valendo"
            continue
        except FonteIndisponivel as exc:
            resumo["falhas"] += 1
            resumo["motivos"][cnpj] = f"o regulamento não pôde ser baixado ({exc})"
            continue
        except Exception as exc:  # noqa: BLE001 - PDF corrompido nao para os outros
            resumo["ilegiveis"] += 1
            resumo["motivos"][cnpj] = f"o PDF do regulamento não pôde ser lido ({type(exc).__name__})"
            continue
        seguidas = 0
        leituras.registrar(leitura)
        resumo["lidos"] += 1
        resumo[{ENCONTRADO: "encontrados", NAO_CONSTA: "nao_consta", RECUSADA: "recusadas"}[leitura["resultado"]]] += 1
        if numero % 10 == 0:
            leituras.gravar()  # execucao interrompida nao perde as leituras ja pagas
            avisar(f"  {rotulo}: {resumo['lidos']} de {len(pendentes)}")
    leituras.gravar()
    return resumo

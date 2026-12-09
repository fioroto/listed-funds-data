"""Regulamento vigente no portal de fundos da CVM (fundosweb), a reserva do link da ANBIMA.

Contrato medido em 07/10/2026 no app https://web.cvm.gov.br/app/fundosweb/
(os XHR sao publicos, sem login):
- busca por CNPJ: POST fundos/consultar/obter/registros/por/filtro;
- ficha do fundo: GET fundos/registrar/obter/consulta/<id>;
- versoes do regulamento: POST fundos/regulamento/obter/todos -> [{id,
  dataInicioVigencia, nomeArquivoRegulamento, ativo}];
- PDF: POST arquivo/download/regulamento/visualizacao com a ficha inteira e o
  nome do arquivo.

O portal responde 429 a rajadas (medido depois de ~15 requisicoes em poucos
segundos): por isso a pausa de PAUSA segundos entre requisicoes.
"""
from __future__ import annotations

from pathlib import Path

from cadastro_listados import util
from cadastro_listados.rede import FonteIndisponivel, Rede

BASE = "https://web.cvm.gov.br/app/fundosweb/"
HOST = "web.cvm.gov.br"
PAGINA_DO_FUNDO = BASE + "#/fundos/visualizar/detalhes/{id}"
PAUSA = 1.5


def _ativo(valor) -> bool:
    return valor is True or str(valor).strip().lower() in ("true", "sim", "1")


def buscar(rede: Rede, cnpj: str, tipos: list[str]) -> dict | None:
    """O registro do fundo pelo CNPJ; com mais de um, o do tipo do produto que nao esta cancelado."""
    itens = rede.pedir("POST", BASE + "fundos/consultar/obter/registros/por/filtro",
                       corpo_json={"filtro": {"numeroRegistro": cnpj, "instituicaoAdministradora": {}}}).json()
    itens = [i for i in itens or [] if isinstance(i, dict) and i.get("id") is not None]

    def ordem(item: dict) -> tuple[bool, bool]:
        situacao = str((item.get("tipoSituacaoRegistro") or {}).get("descricao") or "").upper()
        return bool(tipos) and item.get("siglaTipoRegistro") not in tipos, "CANCEL" in situacao

    return sorted(itens, key=ordem)[0] if itens else None


def regulamento_vigente(rede: Rede, cnpj: str, tipos: list[str], pasta: Path) -> dict | None:
    """{caminho, identificador, data, link} do regulamento ativo (ou do mais novo), ou None se o portal nao tem."""
    rede.pausa_do_host(HOST, PAUSA)
    registro = buscar(rede, cnpj, tipos)
    if registro is None:
        return None
    versoes = rede.pedir("POST", BASE + "fundos/regulamento/obter/todos", corpo_json={"registroFundo": {"id": registro["id"]}}).json()
    versoes = [v for v in versoes or [] if isinstance(v, dict) and v.get("id") is not None and v.get("nomeArquivoRegulamento")]
    if not versoes:
        return None
    versao = max(versoes, key=lambda v: (_ativo(v.get("ativo")), str(v.get("dataInicioVigencia") or ""), str(v.get("id"))))
    destino = pasta / f"cvm-{versao['id']}.pdf"
    if not destino.is_file():
        ficha = rede.pedir("GET", BASE + f"fundos/registrar/obter/consulta/{registro['id']}").json()
        if not isinstance(ficha, dict):
            raise FonteIndisponivel("ficha do fundo sem conteúdo no portal da CVM")
        pdf = rede.pedir("POST", BASE + "arquivo/download/regulamento/visualizacao", tempo=180,
                         corpo_json={"registroFundo": ficha, "nomeArquivo": versao["nomeArquivoRegulamento"]})
        if not pdf.corpo.startswith(b"%PDF"):
            raise FonteIndisponivel("o regulamento do portal da CVM não é um PDF")
        util.gravar_atomico(destino, pdf.corpo)
    return {"caminho": destino, "identificador": f"cvm{versao['id']}", "data": util.data_iso(versao.get("dataInicioVigencia")),
            "link": PAGINA_DO_FUNDO.format(id=registro["id"])}

"""CVM: cadastro unificado de fundo, classe e subclasse (RCVM 175).

Fonte: o arquivo diario `registro_fundo_classe.zip` dos dados abertos, que e o
mesmo cadastro do portal fundosweb publicado de uma vez - um download no lugar
de centenas de consultas sujeitas a limite (o portal responde 429).
"""
from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from cadastro_listados import util
from cadastro_listados.rede import FonteIndisponivel, Rede

URL_REGISTRO = "https://dados.cvm.gov.br/dados/FI/CAD/DADOS/registro_fundo_classe.zip"
PAGINA = "https://dados.cvm.gov.br/dataset/fi-cad"
PORTAL = "https://web.cvm.gov.br/app/fundosweb/#/fundos/consultar"
NORMAL = "em funcionamento normal"

# So as colunas usadas ficam em memoria (o arquivo de fundos tem ~95 mil linhas).
_FUNDO = ("ID_Registro_Fundo", "CNPJ_Fundo", "Codigo_CVM", "Data_Registro", "Data_Constituicao", "Tipo_Fundo",
          "Denominacao_Social", "Data_Cancelamento", "Situacao", "Data_Inicio_Situacao", "Data_Adaptacao_RCVM175",
          "Data_Fim_Exercicio_Social", "CNPJ_Administrador", "Administrador", "Tipo_Pessoa_Gestor",
          "CPF_CNPJ_Gestor", "Gestor")
_CLASSE = ("ID_Registro_Fundo", "ID_Registro_Classe", "CNPJ_Classe", "Codigo_CVM", "Data_Registro",
           "Data_Constituicao", "Data_Inicio", "Tipo_Classe", "Denominacao_Social", "Situacao", "Data_Inicio_Situacao",
           "Classificacao", "Indicador_Desempenho", "Classificacao_Anbima", "Classe_ESG", "Forma_Condominio",
           "Publico_Alvo", "CNPJ_Auditor", "Auditor")
_SUBCLASSE = ("ID_Registro_Classe", "ID_Subclasse", "Codigo_CVM", "Data_Inicio", "Denominacao_Social", "Situacao",
              "Data_Inicio_Situacao", "Forma_Condominio", "Publico_Alvo")
_ESSENCIAIS = {"registro_fundo.csv": ("ID_Registro_Fundo", "CNPJ_Fundo", "Situacao"),
               "registro_classe.csv": ("ID_Registro_Fundo", "ID_Registro_Classe", "CNPJ_Classe", "Situacao"),
               "registro_subclasse.csv": ("ID_Registro_Classe", "ID_Subclasse")}


def viva(linha: dict | None) -> bool:
    """Fundo, classe ou subclasse que nao foi cancelado."""
    return bool(linha) and not util.chave_texto(linha.get("Situacao")).startswith("cancel")


def encerrando(linha: dict | None) -> bool:
    """Cancelado ou em liquidacao: nao se cadastra, e o que ja esta cadastrado e desativado."""
    situacao = util.chave_texto((linha or {}).get("Situacao"))
    return situacao.startswith("cancel") or "liquida" in situacao


@dataclass
class Registro:
    data: str = ""                                               # dia do arquivo
    fundos: dict[str, dict] = field(default_factory=dict)        # ID_Registro_Fundo -> linha
    classes: dict[str, dict] = field(default_factory=dict)       # ID_Registro_Classe -> linha
    _fundos_do_cnpj: dict[str, list] = field(default_factory=dict)
    _classes_do_cnpj: dict[str, list] = field(default_factory=dict)
    _classes_do_fundo: dict[str, list] = field(default_factory=dict)
    _subclasses: dict[str, list] = field(default_factory=dict)

    @staticmethod
    def _preferida(linhas: list[dict]) -> dict | None:
        """Com o mesmo CNPJ em mais de um registro, vale o nao cancelado mais recente."""
        return max(linhas, key=lambda l: (viva(l), l.get("Data_Registro") or ""), default=None)

    def fundo_do_cnpj(self, cnpj: str) -> dict | None:
        return self._preferida(self._fundos_do_cnpj.get(util.cnpj(cnpj), []))

    def classe_do_cnpj(self, cnpj: str) -> dict | None:
        return self._preferida(self._classes_do_cnpj.get(util.cnpj(cnpj), []))

    def classes_do_fundo(self, id_fundo: str, so_vivas: bool = True) -> list[dict]:
        return [c for c in self._classes_do_fundo.get(str(id_fundo), []) if viva(c) or not so_vivas]

    def subclasses(self, id_classe: str) -> list[dict]:
        return [s for s in self._subclasses.get(str(id_classe), []) if viva(s)]


def baixar(rede: Rede, pasta: Path, hoje: date) -> Path:
    """O zip do dia (um download por dia; os de dias anteriores sao apagados)."""
    destino = pasta / f"registro_fundo_classe-{hoje.isoformat()}.zip"
    if destino.is_file():
        return destino

    def validar(caminho: Path) -> str | None:
        try:
            with zipfile.ZipFile(caminho) as z:
                faltam = set(_ESSENCIAIS) - set(z.namelist())
        except zipfile.BadZipFile:
            return "o arquivo da CVM não é um zip"
        return f"o zip da CVM veio sem {sorted(faltam)}" if faltam else None

    rede.baixar(URL_REGISTRO, destino, validar=validar, tempo=300)
    for _, antigo in util.datados(pasta, "registro_fundo_classe-", ".zip")[:-1]:
        antigo.unlink(missing_ok=True)
    return destino


def mais_recente(pasta: Path) -> Path | None:
    """O ultimo zip em disco: quando o download do dia falha, o de ontem ainda serve."""
    achados = util.datados(pasta, "registro_fundo_classe-", ".zip")
    return achados[-1][1] if achados else None


def _linhas(z: zipfile.ZipFile, nome: str, colunas: tuple[str, ...]):
    with z.open(nome) as bruto:
        leitor = csv.DictReader(io.TextIOWrapper(bruto, encoding="latin-1", newline=""), delimiter=";")
        faltam = [c for c in _ESSENCIAIS[nome] if c not in (leitor.fieldnames or [])]
        if faltam:
            raise FonteIndisponivel(f"o arquivo {nome} da CVM mudou: falta a coluna {faltam}")
        for linha in leitor:
            yield {c: (linha.get(c) or "").strip() for c in colunas}


def ler(caminho: Path) -> Registro:
    registro = Registro(data=caminho.stem[-10:])
    with zipfile.ZipFile(caminho) as z:
        for linha in _linhas(z, "registro_fundo.csv", _FUNDO):
            registro.fundos[linha["ID_Registro_Fundo"]] = linha
            if util.cnpj(linha["CNPJ_Fundo"]):
                registro._fundos_do_cnpj.setdefault(util.cnpj(linha["CNPJ_Fundo"]), []).append(linha)
        for linha in _linhas(z, "registro_classe.csv", _CLASSE):
            registro.classes[linha["ID_Registro_Classe"]] = linha
            registro._classes_do_fundo.setdefault(linha["ID_Registro_Fundo"], []).append(linha)
            if util.cnpj(linha["CNPJ_Classe"]):
                registro._classes_do_cnpj.setdefault(util.cnpj(linha["CNPJ_Classe"]), []).append(linha)
        for linha in _linhas(z, "registro_subclasse.csv", _SUBCLASSE):
            registro._subclasses.setdefault(linha["ID_Registro_Classe"], []).append(linha)
    return registro

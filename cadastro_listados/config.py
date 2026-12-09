"""Le config.toml, regras.toml e credenciais.toml e valida o que as etapas vao usar.

Erro de configuracao para a execucao no comeco, com a chave e o arquivo no
texto: melhor do que descobrir um nome digitado errado depois de dez minutos
de coleta.
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from cadastro_listados import layout

FUNCIONALIDADES = {
    "anbima": True, "classificacoes_da_casa": True, "indice_por_llm": False, "taxa_do_regulamento": True,
    "taxa_por_llm": False, "base_interna": True,
    "desativacoes": True, "prestadores": True, "benchmarks": True, "relatorio_xp": True,
    "aceitar_arquivo_parcial_b3": False,
}
FONTES = {
    "janela_instrumentos_dias": 45, "alerta_instrumentos_dias_uteis": 5, "validade_listados_dias": 7,
    "validade_varredura_dias": 7, "limite_desativacoes": 0.10, "anbima_url": "https://api.anbima.com.br",
}
# segredo -> (variavel de ambiente, tabela e chave em credenciais.toml)
_SEGREDOS = {
    "anbima_client_id": ("ANBIMA_CLIENT_ID", "anbima", "client_id"),
    "anbima_client_secret": ("ANBIMA_CLIENT_SECRET", "anbima", "client_secret"),
    "llm_chave": ("CADASTRO_LLM_CHAVE", "llm", "chave"),
    "interno_token": ("CADASTRO_INTERNO_TOKEN", "interno", "token"),
}
_MODOS = {"base": ("arquivo", "api", "retrato", "desligado"),
          "prestadores": ("arquivo", "api", "desligado"), "benchmarks": ("arquivo", "api", "desligado")}


class ErroDeConfiguracao(Exception):
    pass


class Segredos:
    """Credenciais em memoria. O repr nunca mostra valor: um print de depuracao nao pode vazar chave."""

    def __init__(self, valores: dict[str, str]):
        self._valores = valores

    def obter(self, nome: str) -> str:
        return self._valores.get(nome, "")

    def tem(self, *nomes: str) -> bool:
        return all(self._valores.get(n) for n in nomes)

    def __repr__(self) -> str:
        return "Segredos(" + ", ".join(f"{n}={'***' if v else 'vazio'}" for n, v in sorted(self._valores.items())) + ")"


@dataclass(frozen=True)
class Config:
    raiz: Path
    funcionalidades: dict
    produtos: dict      # nome -> tabela, so os habilitados
    fontes: dict
    rede: dict
    llm: dict
    interno: dict       # base, prestadores, benchmarks
    regras: dict
    segredos: Segredos

    def ligada(self, chave: str) -> bool:
        return bool(self.funcionalidades[chave])

    def pasta(self, nome: str) -> Path:
        """dados, saidas, entrada ou leituras, sempre ao lado do config.toml."""
        return self.raiz / nome

    def caminho(self, relativo: str) -> Path:
        caminho = Path(relativo)
        return caminho if caminho.is_absolute() else self.raiz / caminho


def _toml(caminho: Path, obrigatorio: bool = True) -> dict:
    if not caminho.is_file():
        if obrigatorio:
            raise ErroDeConfiguracao(f"não achei {caminho}")
        return {}
    try:
        with open(caminho, "rb") as arquivo:
            return tomllib.load(arquivo)
    except tomllib.TOMLDecodeError as exc:
        raise ErroDeConfiguracao(f"{caminho.name}: {exc}") from exc


def _tabela(dado: dict, nome: str, padrao: dict, arquivo: str) -> dict:
    """A tabela com os padroes por baixo; chave desconhecida e erro (quase sempre e digitacao)."""
    lida = dado.get(nome) or {}
    sobra = set(lida) - set(padrao)
    if sobra:
        raise ErroDeConfiguracao(f"{arquivo} [{nome}]: chave desconhecida {sorted(sobra)}; as válidas são {sorted(padrao)}")
    return {**padrao, **lida}


def _produto(nome: str, tabela: dict) -> dict:
    for chave in ("tipos_b3", "categorias_instrumento"):
        if not tabela.get(chave):
            raise ErroDeConfiguracao(f"config.toml [produtos.{nome}]: falta {chave}")
    produto = {"rotulo": nome, "renda_fixa_t1": False, "tipos_cvm": [], "tipos_anbima": [], "varrer_anbima": [],
               "gestao_padrao": "", "obrigatorios": [], **tabela}
    desconhecidos = [c for c in produto["obrigatorios"] if c not in layout.POR_CHAVE]
    if desconhecidos:
        raise ErroDeConfiguracao(f"config.toml [produtos.{nome}] obrigatorios: {desconhecidos} não são campos do cadastro")
    return produto


def _segredos(raiz: Path, ambiente) -> Segredos:
    arquivo = _toml(raiz / "credenciais.toml", obrigatorio=False)
    valores = {}
    for nome, (variavel, tabela, chave) in _SEGREDOS.items():
        valores[nome] = (ambiente.get(variavel) or (arquivo.get(tabela) or {}).get(chave) or "").strip()
    return Segredos(valores)


def carregar(raiz: str | Path | None = None, ambiente=os.environ) -> Config:
    """`raiz` e a pasta do config.toml; sem ela vale a pasta atual e depois a do projeto."""
    if raiz is None:
        raiz = Path.cwd() if (Path.cwd() / "config.toml").is_file() else Path(__file__).resolve().parent.parent
    raiz = Path(raiz).resolve()
    dado = _toml(raiz / "config.toml")
    produtos = {nome: _produto(nome, tabela) for nome, tabela in (dado.get("produtos") or {}).items()
                if tabela.get("habilitado")}
    if not produtos:
        raise ErroDeConfiguracao("config.toml: nenhum produto com habilitado = true")
    interno = {}
    for porta, modos in _MODOS.items():
        tabela = {"modo": "desligado", **((dado.get("interno") or {}).get(porta) or {})}
        if tabela["modo"] not in modos:
            raise ErroDeConfiguracao(f"config.toml [interno.{porta}] modo = {tabela['modo']!r}; use um de {list(modos)}")
        interno[porta] = tabela
    llm = {"formato": "openai", "url": "", "modelo": "", "max_tokens": 800, "tempo_limite_s": 300,
           "cabecalho_da_chave": "", "prefixo_da_chave": "",
           "caminho_da_resposta": "choices.0.message.content", "cabecalhos": {}, "corpo": {}, "extras": {},
           **(dado.get("llm") or {})}
    if llm["formato"] not in ("openai", "anthropic", "personalizado"):
        raise ErroDeConfiguracao(f"config.toml [llm] formato = {llm['formato']!r}; use openai, anthropic ou personalizado")
    for tabela in ("cabecalhos", "corpo", "extras"):
        if not isinstance(llm[tabela], dict):
            raise ErroDeConfiguracao(f"config.toml [llm.{tabela}] precisa ser uma tabela")
    return Config(
        raiz=raiz,
        funcionalidades=_tabela(dado, "funcionalidades", FUNCIONALIDADES, "config.toml"),
        produtos=produtos,
        fontes=_tabela(dado, "fontes", FONTES, "config.toml"),
        rede=dado.get("rede") or {},
        llm=llm,
        interno=interno,
        regras=_toml(raiz / "regras.toml"),
        segredos=_segredos(raiz, ambiente),
    )

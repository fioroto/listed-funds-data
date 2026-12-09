"""Chamada a um modelo de linguagem por API, com o formato da chamada na configuracao.

Tres formatos em `[llm] formato`:
- `openai`: chat/completions, o mais comum em gateway de empresa;
- `anthropic`: v1/messages;
- `personalizado`: o corpo da chamada vem de `[llm.corpo]`, com os marcadores
  {modelo}, {sistema}, {pergunta} e {max_tokens}, e o texto da resposta e
  achado por `caminho_da_resposta` ("choices.0.message.content"). Assim uma
  API interna com contrato proprio se liga sem mexer no codigo.

Nos formatos openai e anthropic, `[llm.extras]` acrescenta campos ao corpo
(esforco de raciocinio, modelo de reserva, o que o gateway pedir), e
`[llm.cabecalhos]`, cabecalhos sem segredo. O cliente conta chamadas e tokens
(`uso`), para o custo da execucao aparecer no resumo.

Com a API Claude e `fallbacks` em `[llm.extras]`, uma pergunta que o modelo
configurado recusa por politica e respondida por um modelo de reserva na mesma
chamada; o cliente guarda qual (`reserva`) para a leitura dizer quem respondeu.

A chave nunca aparece em mensagem de erro: so o endereco (sem query), o status
e, fora dos erros de autenticacao, o tipo e a mensagem que a API devolve no
corpo do erro, com a chave apagada.
"""
from __future__ import annotations

import json
import re
import urllib.parse

from cadastro_listados.rede import FonteIndisponivel, Rede

# Versao da API Claude no cabecalho anthropic-version (a corrente em 08/12/2026). O que ela tirou da
# 2023-06-01 (temperature, top_p, top_k e blocos que este cliente nao manda) nao afeta a chamada daqui;
# um gateway que peca outra versao a troca em [llm.cabecalhos].
VERSAO_ANTHROPIC = "2026-10-21"
_CHAVE_NO_TEXTO = re.compile(r"\bsk-[\w*-]{6,}")
FORMATOS = ("openai", "anthropic", "personalizado")


class LLMIndisponivel(Exception):
    pass


def o_que_falta(cfg: dict, chave: str) -> str:
    """Vazio se a configuracao basta para chamar; senao, o que falta, para o relatorio e o `conferir`."""
    faltam = [nome for nome, valor in (("[llm] url", cfg.get("url")), ("[llm] modelo", cfg.get("modelo"))) if not valor]
    if not chave:
        faltam.append("a chave (CADASTRO_LLM_CHAVE ou credenciais.toml [llm] chave)")
    if cfg.get("formato") == "personalizado" and not cfg.get("corpo"):
        faltam.append("[llm.corpo]")
    if faltam:
        return "falta " + ", ".join(faltam)
    partes = urllib.parse.urlsplit(cfg["url"])
    if partes.scheme != "https" and not (partes.scheme == "http" and partes.hostname in ("localhost", "127.0.0.1", "::1")):
        return "[llm] url precisa ser https (a chave vai no cabeçalho)"
    return ""


def _no_caminho(dado, caminho: str):
    """O valor em "choices.0.message.content" dentro de dicionarios e listas; None se o caminho nao existe."""
    for parte in [p for p in caminho.split(".") if p]:
        if isinstance(dado, list) and parte.lstrip("-").isdigit() and -len(dado) <= int(parte) < len(dado):
            dado = dado[int(parte)]
        elif isinstance(dado, dict) and parte in dado:
            dado = dado[parte]
        else:
            return None
    return dado


class Cliente:
    def __init__(self, cfg: dict, chave: str, rede: Rede):
        self.formato, self.url, self.modelo = cfg["formato"], cfg["url"], cfg["modelo"]
        self._cfg, self._chave, self._rede = cfg, chave, rede
        self.uso = {"chamadas": 0, "entrada": 0, "saida": 0}
        self.reserva = ""  # modelo de reserva que respondeu a ultima pergunta; vazio se foi o configurado

    def __repr__(self) -> str:  # sem a chave
        return f"Cliente({self.formato!r}, modelo={self.modelo!r})"

    @property
    def nome(self) -> str:
        return f"{self.formato}, {self.modelo}"

    def _cabecalhos(self) -> dict:
        nome, prefixo = self._cfg.get("cabecalho_da_chave") or "", self._cfg.get("prefixo_da_chave") or ""
        if not nome:  # o padrao de cada formato; cabecalho escrito na configuracao leva o prefixo como estiver la
            nome, prefixo = ("x-api-key", "") if self.formato == "anthropic" else ("Authorization", "Bearer ")
        cabecalhos = {nome: prefixo + self._chave}
        if self.formato == "anthropic":
            cabecalhos["anthropic-version"] = VERSAO_ANTHROPIC
        cabecalhos.update({str(k): str(v) for k, v in (self._cfg.get("cabecalhos") or {}).items()})
        return cabecalhos

    def _corpo(self, sistema: str, pergunta: str):
        maximo = int(self._cfg.get("max_tokens") or 800)
        if self.formato in ("anthropic", "openai"):
            if self.formato == "anthropic":
                corpo = {"model": self.modelo, "max_tokens": maximo, "system": sistema, "messages": [{"role": "user", "content": pergunta}]}
            else:
                corpo = {"model": self.modelo, "max_tokens": maximo,
                         "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": pergunta}]}
            return {**corpo, **(self._cfg.get("extras") or {})}
        trocas = {"{modelo}": self.modelo, "{sistema}": sistema, "{pergunta}": pergunta}

        def trocar(valor):
            if isinstance(valor, dict):
                return {k: trocar(v) for k, v in valor.items()}
            if isinstance(valor, list):
                return [trocar(v) for v in valor]
            if valor == "{max_tokens}":
                return maximo
            if isinstance(valor, str):
                for marcador, texto in trocas.items():
                    valor = valor.replace(marcador, texto)
            return valor

        return trocar(self._cfg.get("corpo") or {})

    def _texto(self, dado) -> str:
        if self.formato == "anthropic":
            blocos = [b for b in (dado.get("content") if isinstance(dado, dict) else None) or [] if isinstance(b, dict)]
            # Depois de um bloco "fallback" quem escreve e o modelo de reserva: so o texto dele e a resposta.
            inicio = 1 + max((i for i, b in enumerate(blocos) if b.get("type") == "fallback"), default=-1)
            return "".join(b.get("text") or "" for b in blocos[inicio:] if b.get("type") == "text")
        caminho = self._cfg.get("caminho_da_resposta") if self.formato == "personalizado" else "choices.0.message.content"
        conteudo = _no_caminho(dado, caminho or "choices.0.message.content")
        if isinstance(conteudo, list):  # conteudo em partes: [{"type": "text", "text": "..."}]
            return "".join(p.get("text") or "" for p in conteudo if isinstance(p, dict))
        return conteudo if isinstance(conteudo, str) else ""

    def _contar(self, dado) -> None:
        uso = dado.get("usage") if isinstance(dado, dict) else None
        if not isinstance(uso, dict):
            return
        # Com modelo de reserva, `usage` cobre so a tentativa que respondeu; `iterations` traz cada tentativa.
        iteracoes = [i for i in uso.get("iterations") or [] if isinstance(i, dict) and ("input_tokens" in i or "output_tokens" in i)]
        for parte in iteracoes or [uso]:
            self.uso["entrada"] += sum(int(parte.get(k) or 0) for k in ("input_tokens", "prompt_tokens", "cache_read_input_tokens",
                                                                       "cache_creation_input_tokens"))
            self.uso["saida"] += int(parte.get("output_tokens") or parte.get("completion_tokens") or 0)

    def _quem_respondeu(self, dado) -> str:
        """O modelo de reserva que respondeu (entrada `fallback_message` em usage.iterations); vazio se foi o configurado."""
        uso = dado.get("usage") if isinstance(dado, dict) else None
        iteracoes = uso.get("iterations") if isinstance(uso, dict) else None
        if any(isinstance(i, dict) and i.get("type") == "fallback_message" for i in iteracoes or []):
            return str(dado.get("model") or "não informado")
        return ""

    def _detalhe(self, exc: FonteIndisponivel) -> str:
        """" (tipo: mensagem)" que a API devolve no corpo do erro; so o tipo em 401 e 403, e nunca a chave."""
        try:
            erro = json.loads((exc.corpo or b"").decode("utf-8", "replace")).get("error")
        except (ValueError, AttributeError):
            return ""
        if isinstance(erro, dict):
            partes = [erro.get("type")] + ([] if exc.status in (401, 403) else [erro.get("message")])
            texto = ": ".join(str(p) for p in partes if p)
        else:
            texto = "" if exc.status in (401, 403) or not isinstance(erro, str) else erro
        if self._chave:
            texto = texto.replace(self._chave, "[chave]")
        texto = " ".join(_CHAVE_NO_TEXTO.sub("[chave]", texto).split())[:300]
        return f" ({texto})" if texto else ""

    def _interrompida(self, dado) -> str:
        """Por que a resposta nao serve, quando a API diz: recusa do modelo ou limite de tokens."""
        if not isinstance(dado, dict):
            return ""
        if self.formato == "anthropic":
            motivo = dado.get("stop_reason")
            if motivo == "refusal":
                categoria = (dado.get("stop_details") or {}).get("category")
                return "o modelo recusou a pergunta" + (f" (categoria {categoria})" if categoria else "")
            if motivo == "max_tokens":
                return "a resposta foi cortada no limite de [llm] max_tokens"
        elif self.formato == "openai":
            fim = _no_caminho(dado, "choices.0.finish_reason")
            if fim == "length":
                return "a resposta foi cortada no limite de [llm] max_tokens"
            if fim == "content_filter":
                return "o filtro de conteúdo da API bloqueou a resposta"
        return ""

    def perguntar(self, sistema: str, pergunta: str) -> str:
        try:
            resposta = self._rede.pedir("POST", self.url, corpo_json=self._corpo(sistema, pergunta), cabecalhos=self._cabecalhos(),
                                        tempo=float(self._cfg.get("tempo_limite_s") or 300))
            dado = resposta.json()
        except FonteIndisponivel as exc:
            raise LLMIndisponivel(f"{exc}{self._detalhe(exc)}") from None
        self.uso["chamadas"] += 1
        self._contar(dado)
        self.reserva = self._quem_respondeu(dado) if self.formato == "anthropic" else ""
        interrompida = self._interrompida(dado)
        if interrompida:
            raise LLMIndisponivel(interrompida)
        texto = self._texto(dado)
        if not texto.strip():
            raise LLMIndisponivel("a API do LLM respondeu sem texto (confira [llm] formato e caminho_da_resposta)")
        return texto

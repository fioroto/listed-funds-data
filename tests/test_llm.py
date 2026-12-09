"""Cliente do LLM: os tres formatos de chamada, recusa, resposta cortada, modelo de reserva, tokens e erro sem a chave."""
import json
import unittest

from apoio import RedeFalsa

from cadastro_listados import llm
from cadastro_listados.llm import LLMIndisponivel
from cadastro_listados.rede import FonteIndisponivel

CHAVE = "sk-ant-teste-0123456789"
TEXTO = '{"resultado": "não consta"}'


def configuracao(formato="anthropic", **campos) -> dict:
    base = {"formato": formato, "url": "https://api.exemplo.invalid/v1/messages", "modelo": "claude-opus-5-5", "max_tokens": 16000,
            "tempo_limite_s": 600, "cabecalho_da_chave": "", "prefixo_da_chave": "", "caminho_da_resposta": "choices.0.message.content",
            "cabecalhos": {}, "corpo": {}, "extras": {}}
    base.update(campos)
    return base


def resposta_claude(texto=TEXTO, **campos) -> dict:
    return {"type": "message", "role": "assistant", "model": "claude-opus-5-5", "stop_reason": "end_turn",
            "content": [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": texto}],
            "usage": {"input_tokens": 7000, "output_tokens": 900}, **campos}


class Claude(unittest.TestCase):
    def test_corpo_e_cabecalhos(self):
        rede = RedeFalsa(resposta_claude())
        cfg = configuracao(cabecalhos={"anthropic-beta": "server-side-fallback-2026-07-01"},
                           extras={"output_config": {"effort": "medium"}, "fallbacks": "default"})
        cliente = llm.Cliente(cfg, CHAVE, rede)
        self.assertEqual(cliente.perguntar("sistema", "pergunta"), TEXTO)
        pedido = rede.pedidos[0]
        self.assertEqual((pedido["metodo"], pedido["url"], pedido["tempo"]), ("POST", cfg["url"], 600.0))
        self.assertEqual(pedido["corpo_json"], {"model": "claude-opus-5-5", "max_tokens": 16000, "system": "sistema",
                                                "messages": [{"role": "user", "content": "pergunta"}],
                                                "output_config": {"effort": "medium"}, "fallbacks": "default"})
        self.assertEqual(pedido["cabecalhos"], {"x-api-key": CHAVE, "anthropic-version": "2026-10-21",
                                                "anthropic-beta": "server-side-fallback-2026-07-01"})
        self.assertEqual(cliente.uso, {"chamadas": 1, "entrada": 7000, "saida": 900})
        self.assertEqual(cliente.reserva, "")

    def test_versao_da_api_trocada_pela_configuracao(self):
        rede = RedeFalsa(resposta_claude())
        llm.Cliente(configuracao(cabecalhos={"anthropic-version": "2023-06-01"}), CHAVE, rede).perguntar("s", "p")
        self.assertEqual(rede.pedidos[0]["cabecalhos"]["anthropic-version"], "2023-06-01")

    def test_modelo_de_reserva(self):
        dado = resposta_claude(model="claude-opus-4-8",
                               content=[{"type": "fallback", "from": {"model": "claude-opus-5-5"}, "to": {"model": "claude-opus-4-8"}},
                                        {"type": "text", "text": TEXTO}],
                               usage={"input_tokens": 7000, "output_tokens": 900,
                                      "iterations": [{"type": "message", "input_tokens": 7000, "output_tokens": 0},
                                                     {"type": "fallback_message", "input_tokens": 7000, "output_tokens": 900}]})
        cliente = llm.Cliente(configuracao(), CHAVE, RedeFalsa(dado))
        self.assertEqual(cliente.perguntar("s", "p"), TEXTO)
        self.assertEqual(cliente.reserva, "claude-opus-4-8")
        self.assertEqual(cliente.uso, {"chamadas": 1, "entrada": 14000, "saida": 900}, "cada tentativa conta")

    def test_texto_antes_do_bloco_de_reserva_fica_fora(self):
        dado = resposta_claude(content=[{"type": "text", "text": "parcial"}, {"type": "fallback", "from": {}, "to": {}},
                                        {"type": "text", "text": TEXTO}])
        self.assertEqual(llm.Cliente(configuracao(), CHAVE, RedeFalsa(dado)).perguntar("s", "p"), TEXTO)

    def test_recusa(self):
        dado = resposta_claude(stop_reason="refusal", stop_details={"category": "cyber"}, content=[])
        with self.assertRaisesRegex(LLMIndisponivel, r"o modelo recusou a pergunta \(categoria cyber\)"):
            llm.Cliente(configuracao(), CHAVE, RedeFalsa(dado)).perguntar("s", "p")

    def test_resposta_cortada(self):
        dado = resposta_claude(stop_reason="max_tokens", content=[{"type": "thinking", "thinking": "...", "signature": "x"}])
        cliente = llm.Cliente(configuracao(), CHAVE, RedeFalsa(dado))
        with self.assertRaisesRegex(LLMIndisponivel, "cortada no limite"):
            cliente.perguntar("s", "p")
        self.assertEqual(cliente.uso["chamadas"], 1, "a chamada cortada tambem e cobrada")

    def test_resposta_sem_texto(self):
        with self.assertRaisesRegex(LLMIndisponivel, "sem texto"):
            llm.Cliente(configuracao(), CHAVE, RedeFalsa(resposta_claude(content=[]))).perguntar("s", "p")


class ErroDaApi(unittest.TestCase):
    def erro(self, status: int, corpo: dict) -> str:
        falha = FonteIndisponivel(f"HTTP {status} em https://api.exemplo.invalid/v1/messages", status=status,
                                  corpo=json.dumps(corpo).encode("utf-8"))
        with self.assertRaises(LLMIndisponivel) as contexto:
            llm.Cliente(configuracao(), CHAVE, RedeFalsa(falha)).perguntar("s", "p")
        return str(contexto.exception)

    def test_motivo_da_api_sem_a_chave(self):
        mensagem = self.erro(400, {"type": "error", "error": {"type": "invalid_request_error",
                                                              "message": f"chave {CHAVE} e sk-ant-api03-outra-chave invalidas"}})
        self.assertEqual(mensagem, "HTTP 400 em https://api.exemplo.invalid/v1/messages (invalid_request_error: chave [chave] e "
                                   "[chave] invalidas)")

    def test_erro_de_autenticacao_so_com_o_tipo(self):
        mensagem = self.erro(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key sk-a***z"}})
        self.assertEqual(mensagem, "HTTP 401 em https://api.exemplo.invalid/v1/messages (authentication_error)")

    def test_corpo_que_nao_e_json(self):
        falha = FonteIndisponivel("HTTP 502 em https://api.exemplo.invalid/v1/messages", status=502, corpo=b"<html>Bad gateway</html>")
        with self.assertRaises(LLMIndisponivel) as contexto:
            llm.Cliente(configuracao(), CHAVE, RedeFalsa(falha)).perguntar("s", "p")
        self.assertEqual(str(contexto.exception), "HTTP 502 em https://api.exemplo.invalid/v1/messages")


class OpenAI(unittest.TestCase):
    def test_corpo_cabecalho_e_partes(self):
        dado = {"choices": [{"message": {"content": [{"type": "text", "text": TEXTO}]}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 5000, "completion_tokens": 300}}
        rede = RedeFalsa(dado)
        cliente = llm.Cliente(configuracao("openai", modelo="gpt-interno", extras={"reasoning_effort": "low"}), CHAVE, rede)
        self.assertEqual(cliente.perguntar("sistema", "pergunta"), TEXTO)
        pedido = rede.pedidos[0]
        self.assertEqual(pedido["cabecalhos"], {"Authorization": f"Bearer {CHAVE}"})
        self.assertEqual(pedido["corpo_json"]["messages"][0], {"role": "system", "content": "sistema"})
        self.assertEqual(pedido["corpo_json"]["reasoning_effort"], "low")
        self.assertEqual(cliente.uso, {"chamadas": 1, "entrada": 5000, "saida": 300})

    def test_cortada_e_filtro(self):
        cortada = {"choices": [{"message": {"content": "{"}, "finish_reason": "length"}]}
        with self.assertRaisesRegex(LLMIndisponivel, "cortada"):
            llm.Cliente(configuracao("openai"), CHAVE, RedeFalsa(cortada)).perguntar("s", "p")
        filtrada = {"choices": [{"message": {"content": ""}, "finish_reason": "content_filter"}]}
        with self.assertRaisesRegex(LLMIndisponivel, "filtro de conteúdo"):
            llm.Cliente(configuracao("openai"), CHAVE, RedeFalsa(filtrada)).perguntar("s", "p")

    def test_cabecalho_proprio_do_gateway(self):
        rede = RedeFalsa({"choices": [{"message": {"content": TEXTO}}]})
        llm.Cliente(configuracao("openai", cabecalho_da_chave="api-key"), CHAVE, rede).perguntar("s", "p")
        self.assertEqual(rede.pedidos[0]["cabecalhos"], {"api-key": CHAVE})


class Personalizado(unittest.TestCase):
    def test_marcadores_e_caminho_da_resposta(self):
        corpo = {"modelo": "{modelo}", "entrada": {"instrucao": "{sistema}", "texto": "{pergunta}"}, "limite": "{max_tokens}"}
        rede = RedeFalsa({"saida": {"textos": [TEXTO]}})
        cfg = configuracao("personalizado", modelo="interno-1", max_tokens=900, corpo=corpo, caminho_da_resposta="saida.textos.0",
                           extras={"ignorado": True})
        self.assertEqual(llm.Cliente(cfg, CHAVE, rede).perguntar("sis", "perg"), TEXTO)
        self.assertEqual(rede.pedidos[0]["corpo_json"], {"modelo": "interno-1", "entrada": {"instrucao": "sis", "texto": "perg"},
                                                         "limite": 900})


class Configuracao(unittest.TestCase):
    def test_o_que_falta(self):
        self.assertEqual(llm.o_que_falta(configuracao(), CHAVE), "")
        self.assertIn("[llm] url", llm.o_que_falta(configuracao(url=""), CHAVE))
        self.assertIn("a chave", llm.o_que_falta(configuracao(), ""))
        self.assertIn("[llm.corpo]", llm.o_que_falta(configuracao("personalizado"), CHAVE))
        self.assertIn("https", llm.o_que_falta(configuracao(url="http://api.exemplo.invalid/v1"), CHAVE))
        self.assertEqual(llm.o_que_falta(configuracao(url="http://127.0.0.1:8080/v1/messages"), CHAVE), "")

    def test_repr_sem_a_chave(self):
        self.assertNotIn(CHAVE, repr(llm.Cliente(configuracao(), CHAVE, RedeFalsa())))


if __name__ == "__main__":
    unittest.main()

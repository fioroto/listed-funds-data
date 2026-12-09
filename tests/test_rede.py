"""Rede: repeticao em 429, 5xx e 529 (com Retry-After), erro sem corpo nem segredo na mensagem e tempo esgotado."""
import io
import unittest
import urllib.error

from cadastro_listados.rede import FonteIndisponivel, Rede

URL = "https://api.exemplo.invalid/v1/messages?token=segredo-na-query"


class RespostaHttp:
    def __init__(self, corpo: bytes = b'{"ok": true}', status: int = 200):
        self.status, self.headers, self._corpo = status, {"Content-Type": "application/json"}, corpo

    def read(self, *args):
        return self._corpo

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def erro_http(status: int, corpo: bytes = b"", retry_after: str | None = None) -> urllib.error.HTTPError:
    cabecalhos = {"Retry-After": retry_after} if retry_after else {}
    return urllib.error.HTTPError(URL, status, "erro", cabecalhos, io.BytesIO(corpo))


class Repeticao(unittest.TestCase):
    def rede(self, *eventos) -> tuple[Rede, list]:
        esperas: list[float] = []
        rede = Rede({"pausa_por_host_s": 0, "tentativas": 4}, dormir=esperas.append)
        fila = list(eventos)

        def abrir(pedido, timeout=None):
            evento = fila.pop(0)
            if isinstance(evento, BaseException):
                raise evento
            return evento

        rede._abrir = abrir
        return rede, esperas

    def test_429_respeita_retry_after(self):
        rede, esperas = self.rede(erro_http(429, retry_after="7"), RespostaHttp())
        self.assertEqual(rede.pedir("POST", URL, corpo_json={}).json(), {"ok": True})
        self.assertIn(7.0, esperas)

    def test_529_da_api_sobrecarregada_e_repetido(self):
        rede, esperas = self.rede(erro_http(529, b'{"error": {"type": "overloaded_error"}}'), RespostaHttp())
        self.assertEqual(rede.pedir("POST", URL, corpo_json={}).status, 200)
        self.assertIn(2.0, esperas)

    def test_400_nao_repete_e_guarda_o_corpo_fora_da_mensagem(self):
        corpo = b'{"error": {"type": "invalid_request_error", "message": "campo desconhecido"}}'
        rede, _ = self.rede(erro_http(400, corpo))
        with self.assertRaises(FonteIndisponivel) as contexto:
            rede.pedir("POST", URL, corpo_json={})
        falha = contexto.exception
        self.assertEqual(str(falha), "HTTP 400 em https://api.exemplo.invalid/v1/messages")
        self.assertNotIn("segredo", str(falha))
        self.assertEqual((falha.status, falha.corpo), (400, corpo))

    def test_status_ausente_devolve_none(self):
        rede, _ = self.rede(erro_http(404))
        self.assertIsNone(rede.pedir("GET", URL, ausente=(404,)))

    def test_5xx_ate_a_ultima_tentativa(self):
        rede, esperas = self.rede(*(erro_http(503) for _ in range(4)))
        with self.assertRaisesRegex(FonteIndisponivel, "HTTP 503"):
            rede.pedir("GET", URL)
        self.assertEqual(len([e for e in esperas if e >= 2.0]), 3, "espera crescente entre as 4 tentativas")

    def test_tempo_esgotado(self):
        rede, _ = self.rede(*(urllib.error.URLError(TimeoutError("timed out")) for _ in range(4)))
        with self.assertRaisesRegex(FonteIndisponivel, "tempo esgotado em https://api.exemplo.invalid/v1/messages$"):
            rede.pedir("POST", URL, corpo_json={})


if __name__ == "__main__":
    unittest.main()

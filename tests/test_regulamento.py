"""Nucleo da leitura do regulamento: cache, releitura, localizacao do trecho, JSON da resposta e rodada de correcao."""
import tempfile
import unittest
from datetime import date
from pathlib import Path

from apoio import CNPJ, LEITOR, PAGINAS, ClienteFalso, ativo, documento, leitura_taxa

from cadastro_listados import regulamento, taxa
from cadastro_listados.llm import LLMIndisponivel
from cadastro_listados.regulamento import NAO_CONSTA, RECUSADA


class Cache(unittest.TestCase):
    def test_guarda_a_mais_nova_e_a_ultima_que_achou(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "taxa.csv"
            leituras = taxa.Leituras(caminho)
            leituras.registrar(leitura_taxa(lido_em="2026-10-01"))
            leituras.registrar(leitura_taxa(resultado=NAO_CONSTA, taxa_global="", lido_em="2026-12-08"))
            leituras.gravar()
            bruto = caminho.read_bytes()
            self.assertTrue(bruto.startswith("﻿".encode("utf-8")), "BOM para o Excel abrir com acento")
            self.assertIn(b"cnpj;ticker;resultado;", bruto)

            relidas = taxa.Leituras(caminho)
            self.assertEqual(len(relidas), 1)
            mais_nova = relidas.de(CNPJ)
            self.assertEqual(mais_nova["resultado"], NAO_CONSTA)
            self.assertEqual(mais_nova["anterior"]["taxa_global"], "0,30")
            self.assertEqual(relidas.que_vale(CNPJ)["lido_em"], "2026-10-01")

            relidas.registrar(leitura_taxa(taxa_global="0,25", lido_em="2026-12-09"))
            self.assertNotIn("anterior", relidas.de(CNPJ), "leitura que acha substitui as anteriores")
            self.assertEqual(relidas.que_vale("11.111.111/0001-11")["taxa_global"], "0,25")

    def test_gravar_sem_mudanca_nao_cria_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "taxa.csv"
            taxa.Leituras(caminho).gravar()
            self.assertFalse(caminho.exists())


class Releitura(unittest.TestCase):
    def test_vencida(self):
        self.assertTrue(regulamento.vencida({"data_documento": "2026-05-01"}, "2026-06-01"))
        self.assertFalse(regulamento.vencida({"data_documento": "2026-05-01"}, "2026-04-01"))
        self.assertFalse(regulamento.vencida({"data_documento": "2026-05-01"}, ""))
        # sem a data do documento, vale o dia da leitura
        self.assertFalse(regulamento.vencida({"data_documento": "", "lido_em": "2026-10-08"}, "2026-09-01"))
        self.assertTrue(regulamento.vencida({"data_documento": "", "lido_em": "2026-10-08"}, "2026-11-01"))

    def test_precisa_reler(self):
        sem_taxa = leitura_taxa(resultado=NAO_CONSTA, taxa_global="")
        recusada = leitura_taxa(resultado=RECUSADA, taxa_global="")
        self.assertFalse(regulamento.precisa_reler(ativo(), sem_taxa, LEITOR))
        self.assertTrue(regulamento.precisa_reler(ativo(), sem_taxa, "leitura automática (openai, outro)"))
        self.assertTrue(regulamento.precisa_reler(ativo(), recusada, "leitura automática (openai, outro)"))
        self.assertFalse(regulamento.precisa_reler(ativo(), leitura_taxa(), "leitura automática (openai, outro)"))
        self.assertTrue(regulamento.precisa_reler(ativo(vigencia="2026-07-01"), leitura_taxa(), LEITOR))


class Trecho(unittest.TestCase):
    def test_acha_sem_acento_espaco_e_pontuacao(self):
        trecho = "valor da taxa 0,30 % (trinta centesimos por cento) ao ano"
        self.assertEqual(regulamento.onde_esta(trecho, 2, PAGINAS), 2)

    def test_pagina_declarada_errada(self):
        self.assertEqual(regulamento.onde_esta("Valor da Taxa: 0,30% (trinta centésimos", 1, PAGINAS), 2)
        self.assertEqual(regulamento.onde_esta("Valor da Taxa: 0,30% (trinta centésimos", "pág. 9", PAGINAS), 2)

    def test_trecho_que_atravessa_a_pagina(self):
        trecho = "patrimônio líquido da Classe. Taxa de Administração 0,04% a.a."
        self.assertEqual(regulamento.onde_esta(trecho, 2, PAGINAS), 2)

    def test_trecho_ausente_ou_curto(self):
        self.assertIsNone(regulamento.onde_esta("taxa de performance de 20% sobre o que exceder", 2, PAGINAS))
        self.assertIsNone(regulamento.onde_esta("0,30%", 2, PAGINAS))


class Resposta(unittest.TestCase):
    def test_json_com_cerca_ou_texto_em_volta(self):
        self.assertEqual(regulamento.da_resposta('```json\n{"resultado": "não consta"}\n```'), {"resultado": "não consta"})
        self.assertEqual(regulamento.da_resposta('Segue a leitura: {"resultado": "encontrado"} Fim.'), {"resultado": "encontrado"})

    def test_sem_json(self):
        with self.assertRaises(ValueError):
            regulamento.da_resposta("não encontrei a taxa")


class Perguntar(unittest.TestCase):
    def conferir(self, resposta):
        return ("", 2) if resposta.get("ok") else ("o trecho não confere", None)

    def test_aceita_na_primeira(self):
        cliente = ClienteFalso({"ok": True})
        self.assertEqual(regulamento.perguntar(cliente, "sistema", "texto", self.conferir, "e mais"), ({"ok": True}, 2, ""))
        self.assertEqual(len(cliente.perguntas), 1)

    def test_uma_rodada_de_correcao(self):
        cliente = ClienteFalso({"ok": False}, {"ok": True})
        resposta, onde, problema = regulamento.perguntar(cliente, "sistema", "texto", self.conferir, "e que o nome esteja no trecho")
        self.assertEqual((resposta, onde, problema), ({"ok": True}, 2, ""))
        correcao = cliente.perguntas[1][1]
        self.assertTrue(correcao.startswith("texto"))
        self.assertIn("Ela não passou na conferência automática: o trecho não confere.", correcao)
        self.assertIn("(espaço, pontuação e acento não contam), e que o nome esteja no trecho.", correcao)

    def test_segunda_recusa_volta_com_o_problema(self):
        cliente = ClienteFalso({"ok": False}, {"ok": False})
        self.assertEqual(regulamento.perguntar(cliente, "s", "t", self.conferir, "e"), ({"ok": False}, None, "o trecho não confere"))
        self.assertEqual(len(cliente.perguntas), 2)

    def test_falha_da_api_sobe(self):
        with self.assertRaises(LLMIndisponivel):
            regulamento.perguntar(ClienteFalso(LLMIndisponivel("HTTP 529")), "s", "t", self.conferir, "e")


class Cabecalho(unittest.TestCase):
    def test_quem_leu_e_o_modelo_de_reserva(self):
        linha = regulamento.cabecalho(ClienteFalso(), ativo(), documento(), date(2026, 12, 8))
        self.assertEqual(linha["lido_por"], "leitura automática (anthropic, modelo-falso)")
        self.assertEqual((linha["documento"], linha["data_documento"], linha["lido_em"]), ("123", "2026-05-01", "2026-12-08"))
        reserva = regulamento.cabecalho(ClienteFalso(reserva="claude-opus-4-8"), ativo(), documento(), date(2026, 12, 8))
        self.assertEqual(reserva["lido_por"], "leitura automática (anthropic, modelo-falso; respondeu o modelo de reserva claude-opus-4-8)")

    def test_fundo_sem_ticker_fica_com_a_sigla(self):
        sem_ticker = ativo()
        sem_ticker.ticker = ""
        self.assertEqual(regulamento.cabecalho(ClienteFalso(), sem_ticker, documento(), date(2026, 12, 8))["ticker"], "TEST")


class PaginasDaPergunta(unittest.TestCase):
    def test_primeira_pagina_e_as_do_assunto(self):
        escolhidas = taxa.paginas_da_pergunta(PAGINAS)
        self.assertEqual(escolhidas[0], 1)
        self.assertIn(2, escolhidas)
        self.assertIn(3, escolhidas)


if __name__ == "__main__":
    unittest.main()

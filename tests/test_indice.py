"""Benchmark: cascata cache -> ANBIMA -> CVM, conferencia do trecho e o que e relido."""
import unittest

from apoio import LEITOR, ativo, leitura_indice

from cadastro_listados import indice
from cadastro_listados.regulamento import NAO_CONSTA, RECUSADA

PAGINAS = ["REGULAMENTO DO TESTE FUNDO DE ÍNDICE IBOVESPA",
           "Art. 3º O FUNDO tem por objetivo refletir a performance do Ibovespa B3 (“Índice de Referência”), "
           "calculado e divulgado pela B3."]


class Decidir(unittest.TestCase):
    def test_leitura_em_cache_vem_primeiro(self):
        decisao = indice.decidir(ativo(benchmark="IBOVESPA"), leitura_indice(), "")
        self.assertEqual((decisao["valor"], decisao["fonte"]), ("Ibovespa B3", "regulamento (Fundos.NET, pág. 2)"))

    def test_anbima_depois_cvm(self):
        self.assertEqual(indice.decidir(ativo(benchmark="IBOVESPA"), None, "")["fonte"], "ANBIMA")
        self.assertEqual(indice.decidir(ativo(indicador="IMA-B"), None, "")["valor"], "IMA-B")

    def test_sem_fonte_diz_por_que(self):
        decisao = indice.decidir(ativo(), None, "a leitura do regulamento por LLM não rodou (falta a chave)")
        self.assertEqual(decisao["falta"], "ANBIMA e CVM não informam o índice; a leitura do regulamento por LLM não rodou "
                                           "(falta a chave)")
        recusada = leitura_indice(resultado=RECUSADA, indice="", observacao="trecho não encontrado")
        self.assertIn("recusada na validação (trecho não encontrado)", indice.decidir(ativo(), recusada, "")["falta"])

    def test_so_no_nome_avisa(self):
        avisos = indice.decidir(ativo(), leitura_indice(so_no_nome="sim"), "")["avisos"]
        self.assertEqual(avisos[0][0], "Benchmark só no nome")

    def test_regulamento_mais_novo_avisa(self):
        avisos = indice.decidir(ativo(vigencia="2026-11-01"), leitura_indice(), "")["avisos"]
        self.assertEqual(avisos[0][0], "Benchmark de regulamento anterior")


class Conferir(unittest.TestCase):
    def resposta(self, **campos) -> dict:
        return {"resultado": "encontrado", "indice": "Ibovespa B3", "provedor": "B3", "pagina": 2,
                "trecho": "refletir a performance do Ibovespa B3 (“Índice de Referência”)", "so_no_nome": False, **campos}

    def test_aceita_trecho_com_o_nome(self):
        self.assertEqual(indice.conferir(self.resposta(), PAGINAS, []), ("", 2))

    def test_nome_fora_do_trecho(self):
        problema, _ = indice.conferir(self.resposta(indice="IBrX-100"), PAGINAS, [])
        self.assertEqual(problema, "o nome do índice não está no trecho")

    def test_trecho_inventado(self):
        problema, _ = indice.conferir(self.resposta(trecho="acompanhar o Ibovespa B3 com taxa de 0,10% ao ano"), PAGINAS, [])
        self.assertEqual(problema, "trecho não encontrado no texto do regulamento")

    def test_so_no_nome_confere_na_denominacao(self):
        self.assertEqual(indice.conferir(self.resposta(indice="Ibovespa", so_no_nome=True), PAGINAS,
                                         ["TESTE FUNDO DE ÍNDICE IBOVESPA"]), ("", 1))
        problema, _ = indice.conferir(self.resposta(indice="S&P 500", so_no_nome=True), PAGINAS, ["TESTE FUNDO"])
        self.assertIn("não está na denominação", problema)


class PrecisaLer(unittest.TestCase):
    def test_nao_le_com_indice_nas_fontes(self):
        self.assertFalse(indice.precisa_ler(ativo(benchmark="IBOVESPA"), None, LEITOR))
        self.assertTrue(indice.precisa_ler(ativo(), None, LEITOR))

    def test_releitura_sem_indice_de_outro_modelo(self):
        sem_indice = leitura_indice(resultado=NAO_CONSTA, indice="")
        self.assertFalse(indice.precisa_ler(ativo(), sem_indice, LEITOR))
        self.assertTrue(indice.precisa_ler(ativo(), sem_indice, "leitura automática (openai, outro)"))


if __name__ == "__main__":
    unittest.main()

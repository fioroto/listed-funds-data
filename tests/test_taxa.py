"""Taxa: conferencia da leitura do regulamento, decisao ANBIMA x regulamento e o que e relido."""
import unittest
from datetime import date

from apoio import (LEITOR, PAGINAS, TRECHO_GLOBAL, TRECHO_MAXIMA, TRECHO_PARCELAS, ClienteFalso, ativo, documento,
                   leitura_taxa, taxa_anbima)

from cadastro_listados import taxa
from cadastro_listados.llm import LLMIndisponivel
from cadastro_listados.regulamento import ENCONTRADO, NAO_CONSTA, RECUSADA

HOJE = date(2026, 12, 8)


def encontrada(**campos) -> dict:
    return {"resultado": "encontrado", **campos}


class Numeros(unittest.TestCase):
    def test_percentual_aceita_texto_do_regulamento(self):
        self.assertEqual(taxa.percentual("0,30% a.a."), 0.3)
        self.assertEqual(taxa.percentual("0,1455 ao ano"), 0.1455)
        self.assertEqual(taxa.percentual(0.5), 0.5)
        self.assertIsNone(taxa.percentual("não informado"))
        self.assertIsNone(taxa.percentual(""))

    def test_texto_da_taxa_tem_de_2_a_4_casas(self):
        self.assertEqual(taxa.texto_da_taxa(0.3), "0,30")
        self.assertEqual(taxa.texto_da_taxa(0.1225), "0,1225")
        self.assertEqual(taxa.texto_da_taxa(1.0), "1,00")


class Conferir(unittest.TestCase):
    def test_global_literal_no_trecho(self):
        problema, achado = taxa.conferir(encontrada(taxa_global="0,30", trechos=[{"pagina": 2, "trecho": TRECHO_GLOBAL}]), PAGINAS)
        self.assertEqual(problema, "")
        self.assertEqual(achado["valores"], {"taxa_global": 0.3})
        self.assertEqual(achado["paginas"], [2])

    def test_formato_antigo_com_pagina_e_trecho_soltos(self):
        problema, achado = taxa.conferir(encontrada(taxa_global="0,30", pagina=2, trecho=TRECHO_GLOBAL), PAGINAS)
        self.assertEqual((problema, achado["valores"]), ("", {"taxa_global": 0.3}))

    def test_global_como_soma_das_parcelas(self):
        resposta = encontrada(taxa_global="0,30", taxa_administracao="0,04", taxa_gestao="0,23", taxa_custodia="0,03",
                              trechos=[{"pagina": 3, "trecho": TRECHO_PARCELAS}])
        problema, achado = taxa.conferir(resposta, PAGINAS)
        self.assertEqual(problema, "")
        self.assertEqual(achado["valores"], {"taxa_global": 0.3, "taxa_administracao": 0.04, "taxa_gestao": 0.23,
                                             "taxa_custodia": 0.03})

    def test_parcela_fora_dos_trechos_sai_com_nota(self):
        resposta = encontrada(taxa_global="0,30", taxa_administracao="0,05", trechos=[{"pagina": 2, "trecho": TRECHO_GLOBAL}])
        problema, achado = taxa.conferir(resposta, PAGINAS)
        self.assertEqual(problema, "")
        self.assertEqual(achado["valores"], {"taxa_global": 0.3})
        self.assertEqual(achado["descartadas"], ["administracao 0,05%"])

    def test_global_que_nao_esta_no_trecho_recusa(self):
        problema, achado = taxa.conferir(encontrada(taxa_global="0,35", trechos=[{"pagina": 2, "trecho": TRECHO_GLOBAL}]), PAGINAS)
        self.assertIn("não é um percentual dos trechos", problema)
        self.assertIsNone(achado)

    def test_percentual_trocado_no_trecho_recusa(self):
        # Sem pontuacao o trecho bate com a pagina ("030"); o percentual escrito ("03,0") nao.
        trecho = "Valor da Taxa: 03,0% (trinta centésimos por cento) ao ano"
        problema, _ = taxa.conferir(encontrada(taxa_global="3,0", trechos=[{"pagina": 2, "trecho": trecho}]), PAGINAS)
        self.assertIn("o percentual 03,0 do trecho não está no texto da página 2", problema)

    def test_trecho_que_nao_esta_no_regulamento_recusa(self):
        trecho = "Taxa de 0,30% ao ano cobrada sobre o valor de mercado das cotas"
        problema, _ = taxa.conferir(encontrada(taxa_global="0,30", trechos=[{"pagina": 2, "trecho": trecho}]), PAGINAS)
        self.assertIn("trecho não encontrado", problema)

    def test_tabela_sem_simbolo_de_percentual(self):
        resposta = encontrada(taxa_global="0,20", taxa_administracao="0,008", taxa_gestao="0,192",
                              trechos=[{"pagina": 4, "trecho": PAGINAS[3]}])
        problema, achado = taxa.conferir(resposta, PAGINAS)
        self.assertEqual(problema, "")
        self.assertEqual(achado["valores"], {"taxa_global": 0.2, "taxa_administracao": 0.008, "taxa_gestao": 0.192})

    def test_maxima_como_soma_de_percentuais_do_trecho(self):
        resposta = encontrada(taxa_global_maxima="0,1655", trechos=[{"pagina": 5, "trecho": PAGINAS[4]}])
        problema, achado = taxa.conferir(resposta, PAGINAS)
        self.assertEqual((problema, achado["valores"]), ("", {"taxa_global_maxima": 0.1655}))

    def test_maxima_que_nao_confere_sai_quando_ha_global(self):
        resposta = encontrada(taxa_global="0,30", taxa_global_maxima="0,90", trechos=[{"pagina": 2, "trecho": TRECHO_GLOBAL}])
        problema, achado = taxa.conferir(resposta, PAGINAS)
        self.assertEqual(problema, "")
        self.assertEqual(achado["valores"], {"taxa_global": 0.3})
        self.assertEqual(achado["descartadas"], ["máxima 0,90%"])

    def test_maxima_que_nao_confere_sem_global_recusa(self):
        problema, _ = taxa.conferir(encontrada(taxa_global_maxima="0,90", trechos=[{"pagina": 3, "trecho": TRECHO_MAXIMA}]), PAGINAS)
        self.assertIn('"taxa_global_maxima" (0,90) não é um percentual dos trechos', problema)

    def test_fora_do_intervalo(self):
        problema, _ = taxa.conferir(encontrada(taxa_global="12", trechos=[{"pagina": 2, "trecho": TRECHO_GLOBAL}]), PAGINAS)
        self.assertIn("fora do intervalo", problema)

    def test_sem_trechos(self):
        problema, _ = taxa.conferir(encontrada(taxa_global="0,30"), PAGINAS)
        self.assertIn("trechos", problema)

    def test_nao_consta(self):
        self.assertEqual(taxa.conferir({"resultado": "não consta"}, PAGINAS), ("", {}))

    def test_resultado_desconhecido(self):
        problema, _ = taxa.conferir({"resultado": "talvez"}, PAGINAS)
        self.assertIn('"resultado" deve ser', problema)


class Decidir(unittest.TestCase):
    def test_anbima_vale_e_regulamento_completa_as_parcelas(self):
        leitura = leitura_taxa(taxa_administracao="0,04", taxa_gestao="0,23", taxa_custodia="0,03", pagina="3",
                               trecho=TRECHO_PARCELAS)
        decisao = taxa.decidir(ativo(taxas=[taxa_anbima(0.3)]), leitura, "", "ok")
        self.assertEqual(decisao["valores"]["taxa_global"], 0.3)
        self.assertEqual(decisao["fontes"]["taxa_global"], "ANBIMA")
        self.assertEqual(decisao["valores"]["taxa_gestao"], 0.23)
        self.assertEqual(decisao["fontes"]["taxa_gestao"], "regulamento (Fundos.NET, pág. 3)")
        self.assertIsNone(decisao["falta"])
        self.assertEqual(decisao["avisos"], [])

    def test_anbima_arredondada_nao_diverge(self):
        # A ANBIMA publica 2 casas: 0,29 contra 0,288 do regulamento cabe na diferenca de 0,005.
        decisao = taxa.decidir(ativo(taxas=[taxa_anbima(0.29)]), leitura_taxa(taxa_global="0,288"), "", "ok")
        self.assertEqual(decisao["avisos"], [])

    def test_divergencia_fica_com_a_anbima_e_avisa(self):
        decisao = taxa.decidir(ativo(taxas=[taxa_anbima(0.75)]), leitura_taxa(taxa_global="0,70"), "", "ok")
        self.assertEqual(decisao["valores"]["taxa_global"], 0.75)
        titulo, motivo, _ = decisao["avisos"][0]
        self.assertEqual(titulo, "Taxa diverge do regulamento")
        self.assertIn("ANBIMA 0,75% e regulamento (Fundos.NET, pág. 2) 0,70% ao ano", motivo)

    def test_sem_taxa_na_anbima_vale_a_do_regulamento_com_aviso(self):
        decisao = taxa.decidir(ativo(taxas=[]), leitura_taxa(), "", "ok")
        self.assertEqual(decisao["valores"]["taxa_global"], 0.3)
        self.assertEqual(decisao["fontes"]["taxa_global"], "regulamento (Fundos.NET, pág. 2)")
        self.assertIsNone(decisao["falta"])
        titulo, motivo, fontes = decisao["avisos"][0]
        self.assertEqual(titulo, "Taxa do regulamento")
        self.assertIn("a classe está na ANBIMA, mas sem taxa vigente; vale a do regulamento (Fundos.NET, pág. 2): "
                      "0,30% ao ano", motivo)
        self.assertIn(f"Trecho: “{TRECHO_GLOBAL}”", motivo)

    def test_aviso_cita_a_soma_das_parcelas(self):
        leitura = leitura_taxa(taxa_administracao="0,04", taxa_gestao="0,23", taxa_custodia="0,03")
        motivo = taxa.decidir(ativo(taxas=[]), leitura, "", "ok")["avisos"][0][1]
        self.assertIn("soma de administração 0,04%, gestão 0,23%, custódia 0,03%", motivo)

    def test_classe_fora_da_anbima_usa_o_regulamento(self):
        motivo = taxa.decidir(ativo(na_anbima=False), leitura_taxa(), "", "ok")["avisos"][0][1]
        self.assertTrue(motivo.startswith("a classe não está na ANBIMA; vale a do regulamento"))

    def test_regulamento_mais_novo_na_fonte_entra_no_aviso(self):
        decisao = taxa.decidir(ativo(taxas=[], vigencia="2026-11-01"), leitura_taxa(data_documento="2026-05-01"), "", "ok")
        self.assertIn("há regulamento com vigência em 01/11/2026, posterior ao lido", decisao["avisos"][0][1])

    def test_releitura_sem_taxa_mantem_a_anterior(self):
        anterior = leitura_taxa(data_documento="2025-01-10")
        nova = leitura_taxa(resultado=NAO_CONSTA, taxa_global="", data_documento="2026-05-01")
        decisao = taxa.decidir(ativo(taxas=[]), {**nova, "anterior": anterior}, "", "ok")
        self.assertEqual(decisao["valores"]["taxa_global"], 0.3)
        self.assertIn("é a leitura de um regulamento anterior", decisao["avisos"][0][1])

    def test_regulamento_escalonado_impede(self):
        leitura = leitura_taxa(escalonada="sim", observacao="0,50% até R$ 1 bi; 0,45% acima")
        decisao = taxa.decidir(ativo(taxas=[]), leitura, "", "ok")
        self.assertEqual(decisao["falta"][0], "Taxa escalonada")
        self.assertIn("0,50% até R$ 1 bi; 0,45% acima", decisao["falta"][1])
        self.assertNotIn("taxa_global", decisao["valores"])

    def test_anbima_escalonada_sem_percentual_impede(self):
        faixas = [{"valor_faixa_pl_inicial": 1000000000, "valor_percentual": 0.45},
                  {"valor_faixa_pl_inicial": 0, "valor_faixa_pl_final": 1000000000, "valor_percentual": 0.5},
                  {"valor_faixa_pl_inicial": 0, "valor_faixa_pl_final": 1000000000, "valor_percentual": 0.5}]
        decisao = taxa.decidir(ativo(taxas=[taxa_anbima(None, faixas=faixas)]), leitura_taxa(), "", "ok")
        titulo, motivo, _ = decisao["falta"]
        self.assertEqual(titulo, "Taxa escalonada")
        # faixas em ordem e sem repeticao
        self.assertIn("(de R$ 0 a R$ 1.000.000.000: 0,5000%; de R$ 1.000.000.000 a R$ ...: 0,4500%)", motivo)

    def test_anbima_com_piso_sai_o_percentual_com_aviso(self):
        item = taxa_anbima(0.3, unidade_taxa="Maior entre % e valor", valor_piso=100000)
        decisao = taxa.decidir(ativo(taxas=[item]), None, "", "ok")
        self.assertEqual(decisao["valores"]["taxa_global"], 0.3)
        self.assertEqual(decisao["avisos"][0][0], "Taxa com piso ou escalonada")

    def test_sem_nenhuma_fonte_diz_por_que(self):
        decisao = taxa.decidir(ativo(taxas=[]), None, "a leitura do regulamento por LLM está desligada", "ok")
        self.assertEqual(decisao["falta"], ("Sem taxa", "a classe está na ANBIMA, mas sem taxa vigente; a leitura do "
                                            "regulamento por LLM está desligada", "ANBIMA; regulamento"))

    def test_regulamento_desligado_ignora_o_cache(self):
        decisao = taxa.decidir(ativo(taxas=[]), leitura_taxa(), "", "ok", usar=False)
        self.assertNotIn("taxa_global", decisao["valores"])
        self.assertIn("funcionalidades.taxa_do_regulamento", decisao["falta"][1])

    def test_leitura_sem_taxa_entra_no_motivo(self):
        leitura = leitura_taxa(resultado=NAO_CONSTA, taxa_global="", observacao="só a taxa máxima")
        self.assertIn("o regulamento lido não fixa a taxa (só a taxa máxima)",
                      taxa.decidir(ativo(taxas=[]), leitura, "", "ok")["falta"][1])
        recusada = leitura_taxa(resultado=RECUSADA, taxa_global="", observacao="trecho não encontrado")
        self.assertIn("recusada na validação (trecho não encontrado)", taxa.decidir(ativo(taxas=[]), recusada, "", "ok")["falta"][1])

    def test_anbima_fora_do_ar(self):
        motivo = taxa.decidir(ativo(na_anbima=False), None, "sem leitura", "indisponivel")["falta"][1]
        self.assertTrue(motivo.startswith("a ANBIMA não respondeu nesta execução"))


class PrecisaLer(unittest.TestCase):
    def test_nao_le_quando_a_anbima_da_a_taxa(self):
        self.assertFalse(taxa.precisa_ler(ativo(taxas=[taxa_anbima(0.3)]), None, LEITOR))

    def test_nao_le_taxa_escalonada_na_anbima(self):
        faixas = [{"valor_faixa_pl_inicial": 0, "valor_percentual": 0.5}]
        self.assertFalse(taxa.precisa_ler(ativo(taxas=[taxa_anbima(None, faixas=faixas)]), None, LEITOR))

    def test_le_sem_leitura(self):
        self.assertTrue(taxa.precisa_ler(ativo(taxas=[]), None, LEITOR))

    def test_releitura(self):
        sem_taxa = leitura_taxa(resultado=NAO_CONSTA, taxa_global="")
        self.assertFalse(taxa.precisa_ler(ativo(taxas=[]), sem_taxa, LEITOR), "mesmo modelo, mesmo regulamento")
        self.assertTrue(taxa.precisa_ler(ativo(taxas=[]), sem_taxa, "leitura automática (openai, outro)"), "outro modelo")
        self.assertFalse(taxa.precisa_ler(ativo(taxas=[]), leitura_taxa(), "leitura automática (openai, outro)"), "achou")
        self.assertTrue(taxa.precisa_ler(ativo(taxas=[], vigencia="2026-11-01"), leitura_taxa(), LEITOR), "regulamento novo")


class Ler(unittest.TestCase):
    def test_leitura_aceita_vira_linha_do_cache(self):
        cliente = ClienteFalso(encontrada(taxa_global="0,30", taxa_global_maxima="0,50", escalonada=False,
                                          trechos=[{"pagina": 2, "trecho": TRECHO_GLOBAL}, {"pagina": 3, "trecho": TRECHO_MAXIMA}]))
        linha = taxa.ler(cliente, ativo(taxas=[]), documento(), PAGINAS, HOJE)
        self.assertEqual(linha["resultado"], ENCONTRADO)
        self.assertEqual((linha["taxa_global"], linha["taxa_global_maxima"]), ("0,30", "0,50"))
        self.assertEqual(linha["pagina"], "2, 3")
        self.assertEqual(linha["trecho"], TRECHO_GLOBAL + taxa.SEPARADOR + TRECHO_MAXIMA)
        self.assertEqual(linha["lido_por"], "leitura automática (anthropic, modelo-falso)")
        self.assertEqual(len(cliente.perguntas), 1)

    def test_so_a_maxima_nao_e_taxa_efetiva(self):
        cliente = ClienteFalso(encontrada(taxa_global_maxima="0,50", observacao="a efetiva fica no sumário",
                                          trechos=[{"pagina": 3, "trecho": TRECHO_MAXIMA}]))
        linha = taxa.ler(cliente, ativo(taxas=[]), documento(), PAGINAS, HOJE)
        self.assertEqual(linha["resultado"], NAO_CONSTA)
        self.assertEqual(linha["taxa_global_maxima"], "0,50")
        self.assertTrue(linha["observacao"].startswith("o regulamento só fixa a taxa máxima global (0,50% ao ano)"))

    def test_correcao_depois_de_trecho_inventado(self):
        cliente = ClienteFalso(encontrada(taxa_global="0,30", trechos=[{"pagina": 2, "trecho": "Taxa inventada de 0,30% ao ano sobre o PL"}]),
                               encontrada(taxa_global="0,30", trechos=[{"pagina": 2, "trecho": TRECHO_GLOBAL}]))
        linha = taxa.ler(cliente, ativo(taxas=[]), documento(), PAGINAS, HOJE)
        self.assertEqual(linha["resultado"], ENCONTRADO)
        correcao = cliente.perguntas[1][1]
        self.assertIn("Sua resposta anterior", correcao)
        self.assertIn("trecho não encontrado", correcao)
        self.assertIn(taxa.EXIGENCIA, correcao)

    def test_duas_respostas_que_nao_conferem_sao_recusadas(self):
        errada = encontrada(taxa_global="0,35", trechos=[{"pagina": 2, "trecho": TRECHO_GLOBAL}])
        linha = taxa.ler(ClienteFalso(errada, errada), ativo(taxas=[]), documento(), PAGINAS, HOJE)
        self.assertEqual(linha["resultado"], RECUSADA)
        self.assertIn("não é um percentual dos trechos", linha["observacao"])

    def test_resposta_sem_json_e_falha_e_nao_leitura(self):
        with self.assertRaises(LLMIndisponivel):
            taxa.ler(ClienteFalso("não sei", "ainda não sei"), ativo(taxas=[]), documento(), PAGINAS,
                     HOJE)


if __name__ == "__main__":
    unittest.main()

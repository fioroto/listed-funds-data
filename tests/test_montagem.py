"""Montagem da linha: codigos da subclasse e a Classificacao Patrimonial (regra com a casa por cima)."""
import tempfile
import tomllib
import unittest
from pathlib import Path

from apoio import ativo
from openpyxl import load_workbook

from cadastro_listados import montagem, planilha
from cadastro_listados.regras import Regras

REGRAS = Regras(tomllib.loads((Path(__file__).resolve().parent.parent / "regras.toml").read_text(encoding="utf-8")))
CFG = {"rotulo": "ETF", "obrigatorios": ["fundo_cnpj", "classe_cnpj", "ticker", "isin"], "gestao_padrao": "Passiva"}
BENCHMARK = {"valor": "Ibovespa B3", "fonte": "regulamento (Fundos.NET, pág. 2)", "falta": "", "avisos": []}
CODIGOS = ("sub_codigo_anbima", "sub_codigo_cvm")
TITULOS = ("Código Anbima", "Código CVM")


def montar(subclasse: dict | None = None, anb_subclasse: dict | None = None) -> montagem.Linha:
    item = ativo()
    # Os codigos da classe do BOVA11 em 08/12/2026: C0000270628 na ANBIMA e 612 na CVM.
    item.anb_classe["codigo_classe"] = "C0000270628"
    item.classe["Codigo_CVM"] = "612"
    item.subclasse, item.anb_subclasse = subclasse, anb_subclasse
    return montagem.montar_linha(item, CFG, REGRAS, None, BENCHMARK, "ok")


def vazios(linha: montagem.Linha) -> str:
    return " | ".join(o.motivo for o in linha.ocorrencias if o.titulo == "Campos sem valor nas fontes")


class CodigosDaSubclasse(unittest.TestCase):
    def test_sem_subclasse_ficam_vazios_e_nao_avisam(self):
        linha = montar()
        self.assertEqual(linha.valores["eh_subclasse"], "NÃO")
        self.assertEqual([linha.valores[c] for c in CODIGOS], ["", ""])
        self.assertEqual(linha.valores["classe_codigo_anbima"], "C0000270628", "o da classe segue no bloco da classe")
        for titulo in TITULOS:
            self.assertNotIn(titulo, vazios(linha))

    def test_com_subclasse_sao_os_da_subclasse(self):
        linha = montar({"Codigo_CVM": "550094", "Denominacao_Social": "TESTE SUBCLASSE A"},
                       {"codigo_subclasse": "S0000550094"})
        self.assertEqual(linha.valores["eh_subclasse"], "SIM")
        self.assertEqual([linha.valores[c] for c in CODIGOS], ["S0000550094", "550094"])
        self.assertEqual([linha.origens[c] for c in CODIGOS], ["ANBIMA", "CVM"])

    def test_subclasse_sem_codigos_avisa(self):
        linha = montar({"Denominacao_Social": "TESTE SUBCLASSE A"}, {"nome_comercial_subclasse": "TESTE A"})
        self.assertEqual([linha.valores[c] for c in CODIGOS], ["", ""])
        for titulo in TITULOS:
            self.assertIn(titulo, vazios(linha))


def com_casa(classificacoes: dict | None) -> montagem.Linha:
    """O ativo de teste acompanha o Ibovespa (BENCHMARK): a regra diz Renda Variavel Brasil, Ibovespa."""
    return montagem.montar_linha(ativo(), CFG, REGRAS, classificacoes, BENCHMARK, "ok")


def avisos(linha: montagem.Linha, titulo: str) -> list[str]:
    return [o.motivo for o in linha.ocorrencias if o.titulo == titulo]


class ClassificacaoPatrimonial(unittest.TestCase):
    def test_sem_a_casa_sai_o_fator_da_regra(self):
        linha = com_casa(None)
        self.assertEqual((linha.valores["classificacao_patrimonial"], linha.origens["classificacao_patrimonial"]),
                         ("Renda Variável Brasil", "regra"))
        self.assertEqual((linha.valores["estrategia"], linha.valores["foco_geografico"]), ("Ibovespa", "Brasil"))
        self.assertNotIn("Classificação Patrimonial", vazios(linha))

    def test_a_casa_prevalece_e_a_diferenca_avisa(self):
        linha = com_casa({"classificacao_patrimonial": "Alternativo", "classificacao_xp": "Ações", "risco_genio": "5"})
        self.assertEqual((linha.valores["classificacao_patrimonial"], linha.origens["classificacao_patrimonial"]),
                         ("Alternativo", "classificações da casa"))
        divergencias = avisos(linha, "Fontes divergem")
        self.assertEqual(len(divergencias), 1)
        self.assertIn("regra: Renda Variável Brasil", divergencias[0])
        self.assertEqual(linha.classificacao.fator, "Renda Variável Brasil", "o fator da regra fica guardado")

    def test_casa_igual_a_regra_nao_avisa(self):
        linha = com_casa({"classificacao_patrimonial": "renda variavel brasil"})
        self.assertEqual(avisos(linha, "Fontes divergem"), [])
        self.assertEqual(avisos(linha, "Classificação Patrimonial fora das opções"), [])

    def test_valor_da_casa_fora_das_opcoes_avisa(self):
        linha = com_casa({"classificacao_patrimonial": "Multimercado"})
        self.assertEqual(linha.valores["classificacao_patrimonial"], "Multimercado")
        self.assertEqual(len(avisos(linha, "Classificação Patrimonial fora das opções")), 1)

    def test_casa_sem_patrimonial_so_cobra_as_outras_duas(self):
        linha = com_casa({"classificacao_xp": "Ações"})
        self.assertEqual(linha.origens["classificacao_patrimonial"], "regra")
        self.assertEqual(avisos(linha, "Classificação da casa ausente"), ["Risco Gênio"])

    def test_modelo_nao_copia_o_fator_da_regra_para_a_coluna_da_casa(self):
        linhas = [com_casa(None), com_casa({"classificacao_patrimonial": "Alternativo"})]
        linhas[1].valores["ticker"], linhas[1].ativo.ticker = "TEST12", "TEST12"
        with tempfile.TemporaryDirectory() as pasta:
            caminho = planilha.gravar_modelo(linhas, Path(pasta) / "modelo.xlsx")
            livro = load_workbook(caminho, read_only=True)
            tabela = [list(l) for l in livro.active.iter_rows(min_row=4, values_only=True)]
            livro.close()  # no Windows o arquivo aberto impede apagar a pasta temporaria
        cabecalho = tabela[0]
        regra, casa = cabecalho.index("Fator de risco pela regra"), cabecalho.index("Classificação Patrimonial")
        self.assertEqual([(l[0], l[regra], l[casa]) for l in tabela[1:]],
                         [("TEST11", "Renda Variável Brasil", None), ("TEST12", "Renda Variável Brasil", "Alternativo")])


if __name__ == "__main__":
    unittest.main()

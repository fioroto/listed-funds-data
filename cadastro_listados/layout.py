"""As colunas da planilha de cadastro, na ordem pedida, com a origem de cada uma.

Esta tabela e a unica definicao do layout: a planilha, o leitor da base
interna, a comparacao e a aba Dicionario saem dela. Mudou o layout, muda aqui.
"""
from __future__ import annotations

from dataclasses import dataclass

FUNDO = "Fundo"
CLASSE = "Classe"
COMPLEMENTO = "Complemento de Classe ou Subclasse"
DISTRIBUICAO = "Distribuição"
BLOCOS = (FUNDO, CLASSE, COMPLEMENTO, DISTRIBUICAO)


@dataclass(frozen=True)
class Coluna:
    chave: str
    bloco: str
    titulo: str
    tipo: str = "texto"  # texto | cnpj | data | numero | inteiro
    fonte: str = ""      # fonte principal, para a aba Dicionario
    reserva: str = ""
    se_faltar: str = ""
    largura: int = 18


# Campo que so impede quando esta em `obrigatorios` do produto (config.toml); fora da lista, a falta e aviso.
_SE_OBRIGATORIO = "aviso; impedimento se estiver em obrigatorios do produto"
# Campo que so existe na subclasse: sem subclasse fica vazio e nao gera aviso. O Codigo Anbima e o Codigo CVM
# do bloco sao os da subclasse, nunca os da classe (correcao do pedido em 08/12/2026; antes saiam os da classe,
# C0000270628 e 612 no BOVA11).
SE_SUBCLASSE = "aviso, se for subclasse; sem subclasse, vazio"


def _c(chave, bloco, titulo, tipo="texto", fonte="", reserva="—", se_faltar="vazio", largura=18):
    return Coluna(chave, bloco, titulo, tipo, fonte, reserva, se_faltar, largura)


_ATIVO = 'sempre "Ativo", como pedido'
_SEM_FONTE = "sem fonte automática para ETF (prazo indeterminado no portal da CVM)"

COLUNAS: tuple[Coluna, ...] = (
    # --- Fundo ---------------------------------------------------------------------------------
    _c("fundo_tipo_produto", FUNDO, "Tipo de Produto", fonte="produto habilitado, conferido com Tipo_Fundo da CVM", se_faltar="—"),
    _c("fundo_cnpj", FUNDO, "CNPJ", "cnpj", "CVM CNPJ_Fundo", "ANBIMA identificador_fundo", "impedimento", 20),
    _c("fundo_codigo_anbima", FUNDO, "Código Anbima", fonte="ANBIMA codigo_fundo", se_faltar="impedimento"),
    _c("fundo_razao_social", FUNDO, "Razão Social", fonte="CVM Denominacao_Social (fundo)", reserva="ANBIMA razao_social_fundo", se_faltar="impedimento", largura=48),
    _c("fundo_status", FUNDO, "Status", fonte=_ATIVO, se_faltar="—", largura=10),
    _c("fundo_data_inicio", FUNDO, "Data de Início", "data", "CVM Data_Constituicao", "CVM Data_Registro", "aviso", 14),
    _c("fundo_domicilio", FUNDO, "Domicílio", fonte="vazio, como pedido", largura=12),
    _c("fundo_duracao", FUNDO, "Duração (anos)", "numero", _SEM_FONTE, largura=12),
    _c("fundo_duracao_extensao", FUNDO, "Duração Extensão (anos)", "numero", "sem fonte automática", largura=12),
    _c("fundo_giin", FUNDO, "Código GIIN", fonte="sem fonte automática", largura=14),
    _c("fundo_mes_encerramento", FUNDO, "Mês de Encerramento", "inteiro", "CVM Data_Fim_Exercicio_Social (mês)", se_faltar="aviso", largura=12),
    _c("administrador", FUNDO, "Administrador", "cnpj", "CVM CNPJ_Administrador", "ANBIMA prestadores_fundo vigentes", "impedimento", 20),
    _c("gestora", FUNDO, "Gestora", "cnpj", "CVM CPF_CNPJ_Gestor", "ANBIMA prestadores_fundo vigentes", "impedimento", 20),
    _c("auditor", FUNDO, "Auditor", "cnpj", "CVM CNPJ_Auditor (classe)", se_faltar="aviso", largura=20),
    # --- Classe --------------------------------------------------------------------------------
    _c("classe_cnpj", CLASSE, "CNPJ", "cnpj", "CVM CNPJ_Classe", "ANBIMA identificador_classe", "impedimento", 20),
    _c("classe_codigo_anbima", CLASSE, "Código Anbima", fonte="ANBIMA codigo_classe", se_faltar="impedimento"),
    _c("classe_razao_social", CLASSE, "Razão Social", fonte="CVM Denominacao_Social (classe)", reserva="ANBIMA razao_social_classe", se_faltar="impedimento", largura=48),
    _c("classe_status", CLASSE, "Status", fonte=_ATIVO, se_faltar="—", largura=10),
    _c("classe_data_inicio", CLASSE, "Data de Início", "data", "ANBIMA data_inicio_atividade_classe",
       "CVM Data_Inicio da classe, se não for a data de adaptação à RCVM 175; senão Data_Constituicao do fundo", "aviso", 14),
    _c("classificacao_cvm", CLASSE, "Classificação CVM", fonte="ANBIMA categoria_cvm", reserva="CVM Classificacao", se_faltar="aviso"),
    _c("sufixo_cvm", CLASSE, "Sufixo CVM", fonte='ANBIMA sufixos vigentes ("Não se Aplica" sai vazio)',
       reserva="termos da razão social (Crédito Privado, Investimento no Exterior, Longo Prazo)"),
    _c("tipo_anbima", CLASSE, "Tipo Anbima", fonte="ANBIMA tipo_anbima", reserva="CVM Classificacao_Anbima", se_faltar="aviso", largura=22),
    _c("classe_anbima", CLASSE, "Classe Anbima", fonte='ANBIMA nivel1_categoria ("ND" sai vazio)'),
    _c("categoria_anbima", CLASSE, "Categoria Anbima", fonte='ANBIMA nivel2_categoria ("ND" sai vazio)'),
    _c("subcategoria_anbima", CLASSE, "Subcategoria Anbima", fonte='ANBIMA nivel3_subcategoria ("ND" sai vazio)'),
    _c("foco_operacional", CLASSE, "Foco Operacional", fonte='ANBIMA foco_atuacao ("Não se aplica" sai vazio; é o caso de todo ETF)'),
    _c("tipo_gestao", CLASSE, "Tipo de Gestão", fonte='padrão do produto (ETF: Passiva); "Ativa" quando o tipo ANBIMA ou o nome diz gestão ativa', se_faltar="—", largura=12),
    _c("tipo_condominio", CLASSE, "Tipo de Condomínio", fonte="ANBIMA forma_condominio", reserva="CVM Forma_Condominio", se_faltar="aviso", largura=12),
    _c("esg", CLASSE, "É ESG", fonte="CVM Classe_ESG", reserva="ANBIMA fundo_esg", se_faltar="aviso", largura=8),
    _c("tipo_tributacao", CLASSE, "Tipo de Tributação", fonte="ANBIMA tributacao_perseguida",
       reserva='regras.toml, por produto e tipo ANBIMA, quando a ANBIMA diz "Outros", "Indefinido" ou "Não Aplicável"', se_faltar="aviso"),
    _c("descricao_ir", CLASSE, "Descrição IR", fonte="regras.toml, pela tributação e pelo produto", se_faltar="aviso", largura=40),
    _c("descricao_iof", CLASSE, "Descrição IOF", fonte="regras.toml, pela tributação e pelo produto", se_faltar="aviso", largura=30),
    _c("benchmark", CLASSE, "Benchmark", fonte="leitura do regulamento com página e trecho (cache ou LLM)",
       reserva="ANBIMA indices_benchmark; CVM Indicador_Desempenho", se_faltar=_SE_OBRIGATORIO, largura=40),
    # --- Complemento de classe ou subclasse ----------------------------------------------------
    _c("eh_subclasse", COMPLEMENTO, "É Subclasse?", fonte="SIM só quando a classe tem subclasse ligada ao ticker", se_faltar="NÃO", largura=10),
    _c("subclasse_nome", COMPLEMENTO, "Nome Subclasse", fonte="CVM Denominacao_Social (subclasse)", reserva="ANBIMA nome_comercial_subclasse", largura=24),
    _c("sub_codigo_anbima", COMPLEMENTO, "Código Anbima", fonte="ANBIMA codigo_subclasse", se_faltar=SE_SUBCLASSE),
    _c("sub_codigo_cvm", COMPLEMENTO, "Código CVM", fonte="CVM Codigo_CVM da subclasse", se_faltar=SE_SUBCLASSE, largura=12),
    _c("sub_status", COMPLEMENTO, "Status", fonte=_ATIVO, se_faltar="—", largura=10),
    _c("ticker", COMPLEMENTO, "Ticker B3", fonte="B3, site: código de negociação no detalhe do fundo listado (tradingCode)",
       reserva="o único código da forma sigla + 2 dígitos entre os demais códigos do mesmo detalhe", se_faltar="impedimento", largura=12),
    _c("isin", COMPLEMENTO, "ISIN", fonte="B3, site: base de ISIN (cota CTF ativa, emissor = sigla do fundo)", se_faltar="impedimento", largura=16),
    _c("tipo_investidor", COMPLEMENTO, "Tipo de Investidor", fonte="ANBIMA tipo_investidor", se_faltar="aviso", largura=14),
    _c("publico_alvo", COMPLEMENTO, "Público Alvo", fonte="CVM Publico_Alvo", reserva="derivado do Tipo de Investidor (Geral = Público Geral)", se_faltar="aviso", largura=16),
    _c("tipo_cota", COMPLEMENTO, "Tipo de Cota", fonte="ANBIMA calculo_cota (Abertura ou Fechamento)", se_faltar="aviso", largura=12),
    _c("taxa_global", COMPLEMENTO, "Taxa Global", "numero", "ANBIMA, taxa vigente do tipo Global: valor_percentual (% ao ano)", reserva="regulamento vigente (leituras/taxa.csv, com página e trecho), quando a ANBIMA não dá percentual único; sai com o aviso Taxa do regulamento", se_faltar=_SE_OBRIGATORIO, largura=12),
    _c("taxa_global_maxima", COMPLEMENTO, "Taxa Global Máxima", "numero", "ANBIMA, taxa vigente do tipo Global: valor_percentual_taxa_maxima (% ao ano)", reserva="regulamento (Taxa Máxima Global), quando a Global das duas fontes bate", largura=12),
    _c("taxa_administracao", COMPLEMENTO, "Taxa de Administração", "numero", "ANBIMA, se houver taxa vigente do tipo Administração (nenhum ETF tem)", reserva="regulamento, quando fixa a parcela em separado e a Global das duas fontes bate", largura=12),
    _c("taxa_administracao_maxima", COMPLEMENTO, "Taxa de Administração Máxima", "numero", "ANBIMA, máxima da taxa de Administração, se houver", largura=12),
    _c("taxa_performance", COMPLEMENTO, "Taxa de Performance", "numero", "ANBIMA taxa_performance (nula nos ETFs)", largura=12),
    _c("taxa_gestao", COMPLEMENTO, "Taxa de Gestão", "numero", "ANBIMA, se houver taxa vigente do tipo Gestão (nenhum ETF tem)", reserva="regulamento, quando fixa a parcela em separado e a Global das duas fontes bate", largura=12),
    _c("taxa_custodia", COMPLEMENTO, "Taxa de Custódia", "numero", "ANBIMA, se houver taxa vigente do tipo Custódia (nenhum ETF tem)", reserva="regulamento (taxa máxima de custódia), quando fixa a parcela em separado e a Global das duas fontes bate", largura=12),
    # --- Distribuicao --------------------------------------------------------------------------
    _c("nome_comercial_fundo", DISTRIBUICAO, "Nome Comercial Fundo", fonte="ANBIMA nome_comercial_fundo", reserva="razão social", se_faltar="aviso", largura=40),
    _c("nome_comercial_classe", DISTRIBUICAO, "Nome Comercial Classe", fonte="ANBIMA nome_comercial_classe", reserva="razão social", se_faltar="aviso", largura=40),
    _c("nome_comercial_subclasse", DISTRIBUICAO, "Nome Comercial Subclasse", fonte="ANBIMA nome_comercial_subclasse", largura=24),
    _c("classificacao_patrimonial", DISTRIBUICAO, "Classificação Patrimonial", fonte="entrada/classificacoes.xlsx, quando a casa preenche (diferença da regra vira aviso)",
       reserva="regras.toml: fator de risco da regra que deu a estratégia (Pós-fixado, Prefixado, Inflação, Renda Variável Brasil, Renda Variável Global, Renda Fixa Global ou Alternativo)",
       se_faltar="aviso", largura=22),
    _c("classificacao_xp", DISTRIBUICAO, "Classificação XP", fonte="entrada/classificacoes.xlsx", se_faltar="aviso"),
    _c("risco_genio", DISTRIBUICAO, "Risco Gênio", fonte="entrada/classificacoes.xlsx", se_faltar="aviso", largura=12),
    _c("estrategia", DISTRIBUICAO, "Estratégia", fonte="regras.toml: grupo de pares dentro do fator, por expressões em ordem sobre benchmark, nome e tipo na B3 e na ANBIMA; na renda fixa no Brasil, o prazo do índice separa curto e longo",
       se_faltar="aviso", largura=26),
    _c("foco_geografico", DISTRIBUICAO, "Foco Geográfico", fonte="regras.toml, junto da estratégia", se_faltar="aviso", largura=14),
)

CHAVES: tuple[str, ...] = tuple(c.chave for c in COLUNAS)
POR_CHAVE: dict[str, Coluna] = {c.chave: c for c in COLUNAS}
# Colunas que entrada/classificacoes.xlsx pode trazer. A Classificacao Patrimonial tambem sai da
# regra de fator de risco (pedido de 08/12/2026); as outras duas so a casa preenche.
DA_CASA = ("classificacao_patrimonial", "classificacao_xp", "risco_genio")
SO_DA_CASA = ("classificacao_xp", "risco_genio")
PRESTADORES = (("administrador", "Administrador"), ("gestora", "Gestora"), ("auditor", "Auditor"))


def rotulo(chave: str) -> str:
    """"Bloco · Título": o título sozinho se repete (CNPJ, Status, Código Anbima)."""
    coluna = POR_CHAVE[chave]
    return f"{coluna.bloco} · {coluna.titulo}"

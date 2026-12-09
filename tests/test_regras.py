"""Fator de risco (Classificacao Patrimonial), estrategia e foco: regras.toml sobre nomes reais.

Os casos sao ETFs do universo de 08/12/2026 (benchmark e razao social da classe como as fontes
publicam), um ou dois por estrategia e todas as armadilhas de ordem que o racional cita
(docs/racional-classificacao.md).
"""
import tomllib
import unittest
from datetime import date
from pathlib import Path

from cadastro_listados.config import ErroDeConfiguracao
from cadastro_listados.regras import Classificacao, Regras, para_regra, prazo_do_indice, prazo_em_anos

REGRAS_TOML = tomllib.loads((Path(__file__).resolve().parent.parent / "regras.toml").read_text(encoding="utf-8"))
REGRAS = Regras(REGRAS_TOML)
HOJE = date(2026, 12, 8)
FATORES = ["Pós-fixado", "Prefixado", "Inflação", "Renda Variável Brasil", "Renda Variável Global", "Renda Fixa Global",
           "Alternativo"]

# (ticker, benchmark, razao social da classe, tipo na B3, categoria na B3, tipo ANBIMA, fator, estrategia, foco).
# HYPE, CDIPLUS e CDIESG sao listados ainda sem ISIN (Hashdex Nasdaq Hyperliquid, Buena Vista NEOS CDI
# Plus e Trend Idex CDI Core ESG).
CASOS = [
    ('LFTS11', 'Teva Tesouro Selic', 'INVESTO TEVA TESOURO SELIC ETF CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Pós-fixado', 'Tesouro Selic', 'Brasil'),
    ('NCDI11', 'Tesouro Selic B3', 'NU CDI TESOURO SELIC B3 CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Pós-fixado', 'Tesouro Selic', 'Brasil'),
    ('CDIB11', 'Teva ITBR Selic IPCA Target 800', 'IT NOW TEVA ITBR SELIC IPCA TARGET 800 FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Pós-fixado', 'Tesouro Selic com IPCA+', 'Brasil'),
    ('LFTB11', 'MarketVector Brazil Treasury 760 Day Target Duration', 'INVESTO ETF MARKETVECTOR BRAZIL TREASURY 760 DAY TARGET DURATION CLASSE DE ÍNDICE - RESP LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Pós-fixado', 'Tesouro Selic com IPCA+', 'Brasil'),
    ('AUPO11', '', 'BTG PACTUAL TEVA AUVP ITBR LIQUIDEZ FUNDO DE ÍNDICE', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Pós-fixado', 'Tesouro Selic com IPCA+', 'Brasil'),
    ('LTBX11', 'TEVA ITBR Selic Target 760', 'TREND ETF TEVA ITBR SELIC TARGET 760 CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Pós-fixado', 'Tesouro Selic com IPCA+', 'Brasil'),
    ('LIQB11', 'Teva ITBR Selic Target 750', 'BTG PACTUAL TEVA ITBR TARGET 750 FUNDO DE ÍNDICE', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Pós-fixado', 'Tesouro Selic com IPCA+', 'Brasil'),
    ('GPOS11', 'Teva ITBR Selic Inteligente', 'CLASSE ÚNICA GRÃO TEVA ITBR SELIC INTELIGENTE FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Pós-fixado', 'Tesouro Selic com IPCA+', 'Brasil'),
    ('DEBB11', 'Teva Debêntures DI', 'BTG PACTUAL TEVA DEBÊNTURES DI FUNDO DE ÍNDICE', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Pós-fixado', 'Crédito privado DI', 'Brasil'),
    ('LTMG11', 'Idex CDI Margem', 'LETO IDEX CDI MARGEM CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Pós-fixado', 'Crédito privado DI', 'Brasil'),
    ('CDIPLUS', '', 'BUENA VISTA DEX VETTAFI NEOS CDI PLUS FUNDO DE ÍNDICE DE RESPONSABILIDADE LIMITADA', '', '', '',
     'Pós-fixado', 'CDI com renda de opções', 'Brasil'),
    ('5PRE11', 'Teva ITBR Tesouro Pré Fixado 5 Anos', 'IT NOW TEVA ITBR PRÉ 5 ANOS FUNDO DE ÍNDICE RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Prefixado', 'Prefixado curto (até 5 anos)', 'Brasil'),
    ('FIXA11', 'S&P/B3 Índice de Futuros de Taxa De Juros - DI 3 Anos ER', 'BB ETF RENDA FIXA PRÉ ÍNDICE FUTURO DE TAXAS DE JUROS S&P/B3 FUNDO DE ÍNDICE RESP LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Prefixado', 'Prefixado curto (até 5 anos)', 'Brasil'),
    ('XF3311', 'B3 Prefixado DI 2033', 'TREND ETF PREFIXADO DI 2033 CLASSE DE ÍNDICE RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Prefixado', 'Prefixado longo (acima de 5 anos)', 'Brasil'),
    ('IRFM11', 'IRF-M P2', 'IT NOW IRF-M P2 FUNDO DE ÍNDICE RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Prefixado', 'Prefixado vários prazos', 'Brasil'),
    ('B5P211', 'IMA-B5 P2', 'IT NOW IMA-B5 P2 FUNDO DE INDICE RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ curto (até 5 anos)', 'Brasil'),
    ('IB5M11', 'IMA-B 5+', 'IT NOW IMA-B5+ FUNDO DE ÍNDICE RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ longo (acima de 5 anos)', 'Brasil'),
    ('B5MB11', 'IMA-B5+', 'ETF BRADESCO IMAB5+ - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ longo (acima de 5 anos)', 'Brasil'),
    ('IMAB11', 'IMA-B', 'IT NOW ID ETF IMA-B FUNDO DE ÍNDICE RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ vários prazos', 'Brasil'),
    ('XB3011', 'Idex NTN-B 30', 'TREND ETF IDEX B30 CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ vencimento único', 'Brasil'),
    ('XB3511', 'Idex NTN-B 35', 'TREND ETF IDEX B35 CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ vencimento único', 'Brasil'),
    ('TD3511', 'ANBIMA TD2035', 'IT NOW NTN-B 2035 FUNDO DE ÍNDICE RESPONSABILIDADE LIMITADA', '', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ vencimento único', 'Brasil'),
    ('MIDB11', '', 'BTG PACTUAL TEVA ITBR TESOURO IPCA 2035 FUNDO DE ÍNDICE', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ vencimento único', 'Brasil'),
    ('NB0211', 'B3 Tesouro IPCA Prazo 2 Anos', 'NU TESOURO IPCA B3 PRAZO 2 ANOS CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ curto (até 5 anos)', 'Brasil'),
    ('NB0511', 'B3 Tesouro IPCA Prazo 5 Anos', 'NU TESOURO IPCA B3 PRAZO 5 ANOS CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ vários prazos', 'Brasil'),
    ('WEJR11', 'TEVA ITBR TESOURO IPCA 5 ANOS TOTAL', 'BTG PACTUAL TEVA ITBR IPCA FUNDO DE ÍNDICE', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ vários prazos', 'Brasil'),
    ('NB1011', 'B3 Tesouro IPCA Prazo 10 Anos', 'NU TESOURO IPCA B3 PRAZO 10 ANOS CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ longo (acima de 5 anos)', 'Brasil'),
    ('NTNS11', 'Teva Tesouro IPCA 0 a 4 Anos', 'INVESTO TEVA TESOURO IPCA+ 0 A 4 ANOS ETF CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ curto (até 5 anos)', 'Brasil'),
    ('BDAP11', 'Índice DAP5 B3', 'BB ETF ÍNDICE DAP5 B3 FUNDO DE ÍNDICE RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ curto (até 5 anos)', 'Brasil'),
    ('PACB11', 'ITBR IPCA Ultra Longo CE', 'BTG PACTUAL TEVA TESOURO IPCA ULTRA LONGO CE FUNDO DE ÍNDICE', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ longo (acima de 5 anos)', 'Brasil'),
    ('SFIX11', 'Índice Teva ITBR IPCA 95/5', 'BTG PACTUAL TEVA ITBR IPCA 95-5 FUNDO DE ÍNDICE', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Inflação', 'IPCA+ curto (até 5 anos)', 'Brasil'),
    ('AMAB11', 'Teva Amazonia Bonds', 'BTG PACTUAL AMAZÔNIA PARA TODOS IS FUNDO DE ÍNDICE', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', '',
     'Inflação', 'Crédito privado IPCA', 'Brasil'),
    ('BOVA11', 'Ibovespa', 'ISHARES IBOVESPA CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF EQUITIES', 'ETF Renda Variável',
     'Renda Variável Brasil', 'Ibovespa', 'Brasil'),
    ('NDIV11', 'Ibov Smart Dividendos', 'NU RENDA IBOV SMART DIVIDENDOS CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF EQUITIES', 'ETF Renda Variável',
     'Renda Variável Brasil', 'Dividendos Brasil', 'Brasil'),
    ('LVOL11', 'Ibovespa Smart Low Volatility B3', 'NU IBOV SMART LOW VOLATILITY B3 CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF EQUITIES', 'ETF Renda Variável',
     'Renda Variável Brasil', 'Fatores Brasil', 'Brasil'),
    ('BMMT11', 'Morningstar Brazil Target Momentum Index', 'B- INDEX MORNINGSTAR BRASIL MOMENTO FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF EQUITIES', 'ETF Renda Variável',
     'Renda Variável Brasil', 'Fatores Brasil', 'Brasil'),
    ('XCAP11', 'Small Cap Smart Rebal B3', 'TREND ETF SMALL CAPS SMART REBAL B3 CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF EQUITIES', 'ETF Renda Variável',
     'Renda Variável Brasil', 'Small caps Brasil', 'Brasil'),
    ('OBRA11', 'B3 Infraestrutura ESG', 'TREND ETF INFRAESTRUTURA ESG B3 CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF EQUITIES', '',
     'Renda Variável Brasil', 'Setoriais e temáticos Brasil', 'Brasil'),
    ('ISUS11', 'Índice de Sustentabilidade Empresarial (ISE)', 'IT NOW ISE FUNDO DE ÍNDICE INVESTIMENTO SUSTENTÁVEL - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF EQUITIES', 'ETF Renda Variável',
     'Renda Variável Brasil', 'ESG Brasil', 'Brasil'),
    ('BRAX11', 'IBrX-100', 'ISHARES IBRX - ÍNDICE BRASIL (IBrX-100) CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF EQUITIES', 'ETF Renda Variável',
     'Renda Variável Brasil', 'Brasil amplo', 'Brasil'),
    ('XFIX11', 'IFIX-L', 'TREND ETF IFIX-L CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-FII', 'ETF EQUITIES', 'ETF Renda Variável',
     'Renda Variável Brasil', 'Fundos imobiliários', 'Brasil'),
    ('HERT11', '', 'HEDGE BRASIL EQUITY REITS FUNDO DE ÍNDICE DE RESPONSABILIDADE LIMITADA', 'ETF-FII', 'ETF EQUITIES', 'ETF Renda Variável',
     'Renda Variável Brasil', 'Fundos imobiliários', 'Brasil'),
    ('IVVB11', 'S&P 500', 'ISHARES S&P 500 CLASSE DE ÍNDICE EM COTAS DE CLASSES DE ÍNDICE IE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Ações EUA', 'EUA'),
    ('SPXR11', '', 'IT NOW S&P 500 FUTURES QUANTO BRL FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Ações EUA com hedge cambial', 'EUA'),
    ('EUAT11', 'Morningstar US Total Market PR USD', 'GALAPAGOS MORNINGSTAR US TOTAL MARKET AÇÕES FUNDO DE ÍNDICE', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Ações EUA', 'EUA'),
    ('NASD11', 'NASDAQ 100', 'TREND ETF NASDAQ 100 CLASSE DE ÍNDICE INVESTIMENTO NO EXTERIOR - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Nasdaq-100', 'EUA'),
    ('QQQQ11', 'NASDAQ-100 High Beta Index', 'BUENA VISTA NASDAQ-100 HIGH BETA INDEX FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Nasdaq-100', 'EUA'),
    ('HTEK11', 'Morningstar US Exponential Technologies Healthcare Index', 'IT NOW MORNINGSTAR XT US HEALTHCARE FUNDO DE ÍNDICE RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Setoriais e temáticos globais', 'EUA'),
    ('BRIA11', 'FTSE AI Global Leaders', 'B-INDEX ETF FTSE AI GLOBAL LEADERS FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Tecnologia', 'Global'),
    ('GENB11', 'S&P/B3 Ingenius Index', 'BTG PACTUAL S&P/B3 INGENIUS FUNDO DE ÍNDICE', 'ETF', 'ETF EQUITIES', 'ETF Renda Variável',
     'Renda Variável Global', 'Tecnologia', 'EUA'),
    ('SVAL11', 'S&P SmallCap 600 Value', 'INVESTO ETF S&P SMALLCAP 600 VALUE CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Small caps EUA', 'EUA'),
    ('VTBR11', 'FTSE Global All Cap USD Hedged 100% to BRL Net Tax with Cash Component Index', 'NU FTSE GLOBAL ALL CAP BRL HEDGE CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Ações globais com hedge cambial', 'Global'),
    ('GXUS11', '', 'GALAPAGOS FTSE GLOBAL EQUITIES EX US FUNDO DE ÍNDICE', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Ações globais ex-EUA', 'Global ex-EUA'),
    ('WRLD11', 'FTSE Global All Cap Index', 'INVESTO FTSE GLOBAL EQUITIES ETF CLASSE DE ÍNDICE - IE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Ações globais', 'Global'),
    ('IVWO11', 'FTSE Emerging Markets All Cap China A Inclusion', 'INVESTO FTSE EMERGING MARKETS ALL CAP CHINA A INCLUSION CLASSE DE ÍNDICE RESPONS LIMITADADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Emergentes', 'Emergentes'),
    ('PKIN11', 'CSI 300', 'B-INDEX ETF CONNECT CHINA UNIVERSAL CSI 300 FUNDO DE ÍNDICE - RESP LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'China', 'China'),
    ('XSPI11', '', 'BUENA VISTA DEX VETTAFI NEOS BOOSTED S&P 500 HIGH INCOME FUNDO DE ÍNDICE DE RESPONSABILIDADE LIMITAD', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Ações com renda de opções', 'EUA'),
    ('GDIV11', '', 'BUENA VISTA DEX NEOS INTERNATIONAL HIGH INCOME FUNDO DE ÍNDICE DE RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Variável Global', 'Ações com renda de opções', 'Global ex-EUA'),
    ('T10R11', '', 'IT NOW S&P TESOURO AMERICANO 10 ANOS BRL FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Renda Fixa Global', 'Tesouro americano com hedge cambial', 'EUA'),
    ('HYBR11', 'iBoxx USD Liquid High Yield BRL Hedge Carry Index BRL', 'NU IBOXX HIGH YIELD HEDGE CARRY BRL CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Renda Fixa Global', 'Crédito global com hedge cambial', 'EUA'),
    ('CLOB11', 'Índice Dynamic Balanced CLO', 'BTG PACTUAL DYNAMIC BALANCED CLO FUNDO DE ÍNDICE', '', 'ETF FOREIGN INDEX', 'ETF Renda Fixa',
     'Renda Fixa Global', 'Crédito global', 'EUA'),
    ('BNDX11', 'Bloomberg Global Aggregate ex-USD Float Adjusted RIC Capped Hedged to USD Index', 'INVESTO BLOOMBERG GLOBAL BOND ETF CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', '', 'ETF FOREIGN INDEX', 'ETF Renda Fixa',
     'Renda Fixa Global', 'Renda fixa agregada', 'Global ex-EUA'),
    ('AGGX11', 'Bloomberg US Aggregate Index', 'TREND ETF BLOOMBERG AGGREGATE US BONDS CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', '', 'ETF FOREIGN INDEX', 'ETF Renda Fixa',
     'Renda Fixa Global', 'Renda fixa agregada', 'EUA'),
    ('FIXX11', 'Neos Enhanced Income 1-3 Month T-Bill ETF BR Index', 'BUENA VISTA NEOS ENCHANCED INCOME 1-3 MONTH T-BILL ETF BR INDEX FUNDO DE ÍNDICE - RESP LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Renda Fixa Global', 'T-bills com renda de opções', 'EUA'),
    ('BITH11', 'Nasdaq Bitcoin Reference Price Index', 'HASHDEX NASDAQ BITCOIN REFERENCE PRICE FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-CRIPTO', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Alternativo', 'Bitcoin', 'Global'),
    ('HASH11', 'Nasdaq CME Crypto Index', 'HASHDEX NASDAQ CME CRYPTO INDEX FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-CRIPTO', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Alternativo', 'Cesta de cripto', 'Global'),
    ('GBTC11', 'FTSE Bitcoin and Gold Risk Weighted Index', 'BUENA VISTA HASHDEX GOLD & BITCOIN FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-CRIPTO', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Alternativo', 'Cripto com estratégia', 'Global'),
    ('COIN11', 'Neos Bitcoin High Income Index', 'BUENA VISTA NEOS BITCOIN HIGH INCOME INDEX FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Alternativo', 'Cripto com renda de opções', 'Global'),
    ('AURO11', '', 'BUENA VISTA NEOS GOLD HIGH INCOME INDEX FUNDO DE ÍNDICE DE RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Alternativo', 'Ouro com renda de opções', 'Global'),
    ('GOLD11', 'LBMA Gold Price', 'TREND ETF LBMA OURO CLASSE DE ÍNDICE INVESTIMENTO NO EXTERIOR - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Alternativo', 'Ouro', 'Global'),
    ('DOLA11', 'S&P/B3 BRL-USD Futures Index', 'BB ETF ÍNDICE FUTURO DE DOLAR S&P/B3 FUNDO DE ÍNDICE RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Alternativo', 'Dólar', 'EUA'),
    ('REAL11', 'B3 Long Real', 'TREND ETF B3 REALBRLCLASSE DE ÍNDICE RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Alternativo', 'Real contra o dólar', 'Brasil'),
    ('RVDI11', 'B3 Market Neutral', 'INVESTO B3 MARKET NEUTRAL CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Alternativo', 'Retorno absoluto', 'Brasil'),
    ('FBOV11', '', 'GALAPAGOS B3 IBOVESPA & TEVA ITBR TESOURO SELIC IPCA+ 20/80 FUNDO DE ÍNDICE', 'ETF-RF', 'FIXED INCOME TRADABLE INSTRUMENT T1', 'ETF Renda Fixa',
     'Alternativo', 'Multiativo', 'Brasil'),
    ('GOAT11', 'S&P 500 and Brazil Sovereign Real Interest Rate Bond 20/80 Blend Index', 'IT NOW S&P IMA-B FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', '', 'ETF FOREIGN INDEX', 'ETF Renda Fixa',
     'Alternativo', 'Multiativo', 'Brasil'),
    ('SOLH11', '', 'HASHDEX NASDAQ SOLANA FUNDO DE ÍNDICE', 'ETF-CRIPTO', 'ETF FOREIGN INDEX', 'ETF Renda Fixa',
     'Alternativo', 'Solana', 'Global'),
    ('XRPH11', 'Nasdaq XRP Reference Price Index (NQXRP)', 'HASHDEX NASDAQ XRP FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA', 'ETF-CRIPTO', 'ETF FOREIGN INDEX', 'ETF Renda Fixa',
     'Alternativo', 'XRP', 'Global'),
    ('HYPE', '', 'HASHDEX NASDAQ HYPERLIQUID FUNDO DE ÍNDICE', '', '', '',
     'Alternativo', 'Hyperliquid', 'Global'),
    ('BBOI11', 'Índice Futuro de Boi Gordo B3', 'BB ETF ÍNDICE FUTURO DE BOI GORDO B3 FUNDO DE ÍNDICE RESPONSABILIDADE LIMITADA', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Variável',
     'Alternativo', 'Commodities agrícolas', 'Brasil'),
    ('QQQI11', 'Nasdaq-100 NEOS High Income ETF Index (NDXHIEN)', 'BUENA VISTA NASDAQ-100 NEOS HIGH INCOME ETF INDEX (NDXHIEN) FUNDO DE ÍNDICE - RESPONSABILIDADE LIM', 'ETF', 'ETF FOREIGN INDEX', 'ETF Renda Fixa',
     'Renda Variável Global', 'Ações com renda de opções', 'EUA'),
    ('CDIESG', 'Idex CDI Core ESG', 'TREND ETF IDEX CDI CORE ESG CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA', '', '', '',
     'Pós-fixado', 'Crédito privado DI', 'Brasil'),
]


class CasosReais(unittest.TestCase):
    def test_cada_etf_cai_no_grupo_do_racional(self):
        for ticker, benchmark, razao, tipo_b3, categoria, tipo_anbima, fator, estrategia, foco in CASOS:
            with self.subTest(ticker):
                achado = REGRAS.classificar([benchmark, razao], tipo_anbima, categoria, tipo_b3, HOJE)
                self.assertEqual(achado, Classificacao(fator, estrategia, foco))

    def test_os_sete_fatores_na_ordem_pedida(self):
        self.assertEqual(REGRAS.fatores, FATORES)

    def test_cada_estrategia_tem_um_fator_so(self):
        dono = {}
        for regra in REGRAS.estrategias:
            for nome in filter(None, (regra.estrategia, regra.curto, regra.longo, regra.unico)):
                self.assertEqual(dono.setdefault(nome, regra.fator), regra.fator, nome)
        self.assertTrue(set(dono.values()) <= set(FATORES))

    def test_selic_com_ipca_sem_benchmark(self):
        # LIQB11 sem benchmark: a razao social nao tem "Selic", so "TEVA ITBR TARGET 750".
        achado = REGRAS.classificar(["", "BTG PACTUAL TEVA ITBR TARGET 750 FUNDO DE ÍNDICE"], hoje=HOJE)
        self.assertEqual(achado.estrategia, "Tesouro Selic com IPCA+")


class Prazo(unittest.TestCase):
    def anos(self, texto: str, hoje: date = HOJE):
        return prazo_em_anos(para_regra(texto), hoje)

    def test_mais_vira_palavra_e_separa_ima_b_5_do_5_mais(self):
        self.assertEqual(para_regra("IMA-B5+"), "IMA B5 MAIS")
        self.assertEqual(self.anos("IMA-B 5 P2"), 5)
        self.assertEqual(self.anos("IMA-B 5+"), float("inf"))
        self.assertEqual(self.anos("ETF BRADESCO IMAB5+"), float("inf"))

    def test_prazo_escrito_no_nome(self):
        self.assertEqual(self.anos("Teva ITBR Tesouro IPCA 2 Anos"), 2)
        self.assertEqual(self.anos("TEVA TESOURO IPCA+ 0 A 4 ANOS"), 4, "faixa: vale o fim")
        self.assertEqual(self.anos("Índice DAP5 B3"), 5)
        self.assertEqual(self.anos("ITBR IPCA Ultra Longo CE"), float("inf"))
        self.assertIsNone(self.anos("IMA-B"), "carteira de vários vencimentos não tem prazo no nome")
        self.assertIsNone(self.anos("IRF-M P2"))

    def test_vencimento_unico_conta_a_partir_de_hoje(self):
        self.assertEqual(self.anos("ANBIMA TD2035"), 9)
        self.assertEqual(self.anos("Idex NTN-B 30"), 4)
        self.assertEqual(self.anos("TREND ETF IDEX B30", date(2024, 1, 2)), 6)
        self.assertEqual(prazo_do_indice(para_regra("Idex NTN-B 30"), HOJE).tipo, "unico")
        self.assertEqual(prazo_do_indice(para_regra("IMA-B 5 P2"), HOJE).tipo, "faixa")

    def test_ntn_b_de_vencimento_unico_fica_no_grupo_proprio_com_o_tempo(self):
        texto = ["Idex NTN-B 30", "TREND ETF IDEX B30 CLASSE DE ÍNDICE"]
        for hoje in (date(2024, 1, 2), HOJE):
            with self.subTest(hoje=hoje):
                self.assertEqual(REGRAS.classificar(texto, hoje=hoje).estrategia, "IPCA+ vencimento único")

    def test_regra_sem_grupo_de_vencimento_unico_separa_pelos_anos(self):
        # A regra do prefixado nao tem "unico": o Prefixado DI 2033 muda de grupo com o tempo.
        texto = ["B3 Prefixado DI 2033", "TREND ETF PREFIXADO DI 2033 CLASSE DE ÍNDICE"]
        self.assertEqual(REGRAS.classificar(texto, hoje=HOJE).estrategia, "Prefixado longo (acima de 5 anos)")
        self.assertEqual(REGRAS.classificar(texto, hoje=date(2029, 1, 2)).estrategia, "Prefixado curto (até 5 anos)")

    def test_prazo_n_anos_da_b3_e_duration(self):
        prazo = prazo_do_indice(para_regra("B3 Tesouro IPCA Prazo 5 Anos"), HOJE)
        self.assertEqual((prazo.anos, prazo.tipo), (5, "duration"))
        grupos = {n: REGRAS.classificar([f"B3 Tesouro IPCA Prazo {n} Anos"], hoje=HOJE).estrategia for n in (2, 3, 5, 7, 8, 10)}
        self.assertEqual(grupos, {2: "IPCA+ curto (até 5 anos)", 3: "IPCA+ curto (até 5 anos)", 5: "IPCA+ vários prazos",
                                  7: "IPCA+ vários prazos", 8: "IPCA+ longo (acima de 5 anos)", 10: "IPCA+ longo (acima de 5 anos)"})

    def test_teva_itbr_tesouro_ipca_n_anos_e_duration(self):
        # "duration da carteira constante em N anos" nos regulamentos do 03BK11, do WEJR11 e do 10BK11 (09/12/2026).
        prazo = prazo_do_indice(para_regra("TEVA ITBR TESOURO IPCA 5 ANOS TOTAL"), HOJE)
        self.assertEqual((prazo.anos, prazo.tipo), (5, "duration"))
        grupos = {n: REGRAS.classificar([f"Teva ITBR Tesouro IPCA {n} Anos"], hoje=HOJE).estrategia for n in (2, 3, 5, 10)}
        self.assertEqual(grupos, {2: "IPCA+ curto (até 5 anos)", 3: "IPCA+ curto (até 5 anos)", 5: "IPCA+ vários prazos",
                                  10: "IPCA+ longo (acima de 5 anos)"})
        self.assertEqual(prazo_do_indice(para_regra("Teva Tesouro IPCA 0 a 4 Anos"), HOJE).tipo, "faixa")  # NTNS11


class RedesDeSeguranca(unittest.TestCase):
    """ETF novo sem regra: o fator sai pelo tipo da B3 ou da ANBIMA; estratégia e foco ficam vazios (viram aviso)."""

    def test_cripto_sem_regra_e_alternativo(self):
        achado = REGRAS.classificar(["Nasdaq Cardano Reference Price", "HASHDEX NASDAQ CARDANO FUNDO DE ÍNDICE"], "",
                                    "ETF FOREIGN INDEX", "ETF-CRIPTO", HOJE)
        self.assertEqual(achado, Classificacao("Alternativo", "", ""))

    def test_indice_estrangeiro_sem_regra(self):
        self.assertEqual(REGRAS.classificar(["Índice Novo"], "ETF Renda Variável", "ETF FOREIGN INDEX", "ETF", HOJE).fator,
                         "Renda Variável Global")
        self.assertEqual(REGRAS.classificar(["Índice Novo"], "ETF Renda Fixa", "ETF FOREIGN INDEX", "ETF-RF", HOJE).fator,
                         "Renda Fixa Global")

    def test_acao_brasileira_sem_regra(self):
        self.assertEqual(REGRAS.classificar(["Índice Novo"], "ETF Renda Variável", "ETF EQUITIES", "ETF", HOJE),
                         Classificacao("Renda Variável Brasil", "", ""))

    def test_renda_fixa_brasileira_sem_regra_fica_sem_fator(self):
        self.assertEqual(REGRAS.classificar(["Índice Novo"], "ETF Renda Fixa", "FIXED INCOME TRADABLE INSTRUMENT T1",
                                            "ETF-RF", HOJE), Classificacao())


class Validacao(unittest.TestCase):
    def regras(self, *estrategias: dict) -> Regras:
        return Regras({"fatores": {"opcoes": FATORES}, "estrategia": list(estrategias)})

    def test_fator_fora_das_opcoes(self):
        with self.assertRaisesRegex(ErroDeConfiguracao, r"fora de \[fatores\] opcoes"):
            self.regras({"padrao": "X", "fator": "Multimercado", "estrategia": "Macro"})

    def test_fator_sem_caixa_nem_acento_vira_o_da_lista(self):
        regras = self.regras({"padrao": "X", "fator": "pos-fixado", "estrategia": "Tesouro Selic"})
        self.assertEqual(regras.classificar(["x"]).fator, "Pós-fixado")

    def test_mesma_estrategia_em_dois_fatores(self):
        with self.assertRaisesRegex(ErroDeConfiguracao, "um fator só"):
            self.regras({"padrao": "A", "fator": "Inflação", "estrategia": "Crédito privado"},
                        {"padrao": "B", "fator": "Pós-fixado", "estrategia": "Crédito privado"})

    def test_curto_longo_e_unico_pedem_a_estrategia_sem_prazo(self):
        for grupo in ({"curto": "IPCA+ curto"}, {"unico": "IPCA+ vencimento único"}):
            with self.subTest(grupo), self.assertRaisesRegex(ErroDeConfiguracao, "curto, longo e unico"):
                self.regras({"padrao": "A", "fator": "Inflação", **grupo})

    def test_cortes_de_duration_fora_de_ordem(self):
        with self.assertRaisesRegex(ErroDeConfiguracao, "duration_curto_ate"):
            Regras({"fatores": {"opcoes": FATORES}, "prazo": {"duration_curto_ate": 8, "duration_longo_desde": 3}})

    def test_regra_sem_fator_nem_estrategia(self):
        with self.assertRaisesRegex(ErroDeConfiguracao, "falta o fator e a estratégia"):
            self.regras({"padrao": "A", "foco": "Brasil"})


if __name__ == "__main__":
    unittest.main()

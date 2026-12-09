# Racional de classificação: fator de risco e estratégia

Como o cadastro preenche a Classificação Patrimonial (fator de risco), a Estratégia e o Foco Geográfico de cada ETF, para que ETFs comparáveis fiquem lado a lado. As regras estão em [`regras.toml`](../regras.toml); as contagens são da rodada de 08/12/2026, refeita em 09/12/2026 com as regras atuais, sobre os 252 ETFs do universo.

| Coluna | Pergunta que responde | Valores | Quem preenche |
|---|---|---|---|
| Classificação Patrimonial | Que risco move a cota, em reais? | 7 fatores fixos | a regra; a casa troca a de um ETF em `entrada/classificacoes.xlsx` |
| Estratégia | Com quais ETFs este se compara? | 55 grupos hoje, cada um dentro de um fator só | a regra |
| Foco Geográfico | Onde está o ativo-objeto? | Brasil, EUA, Global, Global ex-EUA, China, Emergentes, Argentina | a regra |

## 1. Fator de risco (Classificação Patrimonial)

**Princípio.** O fator é o risco que mais move a cota em reais. Cada ETF tem um fator só: quando a carteira mistura riscos, vale o que domina; quando nenhum domina, Alternativo.

**Ordem de decisão.** As perguntas são feitas nesta ordem; vale a primeira resposta "sim".

| # | Pergunta | Se sim |
|---|---|---|
| 1 | A carteira junta ação e renda fixa, ou é comprada e vendida em ações sem exposição líquida? | Alternativo |
| 2 | O ativo-objeto é cripto, commodity ou moeda, direto, por futuro ou por opção? | Alternativo |
| 3 | É ação ou cota de fundo imobiliário? | Empresas no Brasil: Renda Variável Brasil. No exterior: Renda Variável Global, com ou sem hedge cambial |
| 4 | É renda fixa no exterior? | Renda Fixa Global |
| 5 | É renda fixa no Brasil? Vale o indexador da maior parte da carteira | CDI ou Selic: Pós-fixado. Prefixado: Prefixado. IPCA: Inflação |

ETF que vende opções sobre um ativo (renda com opções) fica no fator desse ativo, em estratégia própria: ações no exterior em Renda Variável Global, T-bills em Renda Fixa Global, CDI em Pós-fixado, cripto e ouro em Alternativo.

| Fator | O que entra | ETFs | Estratégias |
|---|---|---:|---:|
| Pós-fixado | LFT, crédito privado em CDI, LFT com parcela menor de NTN-B e CDI com venda de opções | 25 | 4 |
| Prefixado | LTN, NTN-F, IRF-M e futuros de DI | 12 | 3 |
| Inflação | NTN-B, IMA-B, futuros de cupom de IPCA (DAP) e debêntures em IPCA | 37 | 5 |
| Renda Variável Brasil | ações brasileiras e ETFs de fundos imobiliários | 64 | 8 |
| Renda Variável Global | ações no exterior, com ou sem hedge cambial, inclusive com venda de opções e BDRs | 52 | 13 |
| Renda Fixa Global | Treasuries, índices agregados e crédito no exterior | 9 | 5 |
| Alternativo | cripto, ouro, prata, commodities agrícolas, dólar, real, multiativo e retorno absoluto | 53 | 17 |
| **Total** | | **252** | **55** |

## 2. Estratégia

**Princípio.** Estratégia é um grupo de pares: ETFs que se substituem na carteira do cliente. Dentro do grupo a comparação é direta, por taxa, liquidez, tamanho e aderência ao índice. Cada estratégia pertence a um fator só (o programa recusa a mesma estratégia em dois fatores), então filtrar por estratégia nunca mistura riscos.

**O que separa dois grupos**

| Critério | Por quê | Exemplo |
|---|---|---|
| Ativo-objeto | um não substitui o outro | Bitcoin, Ethereum, Solana e XRP em grupos próprios |
| Hedge cambial | sem hedge, o dólar faz parte do retorno | Ações EUA (IVVB11) e Ações EUA com hedge cambial (SPXR11) |
| Venda de opções | a opção vendida põe teto no ganho | Ações com renda de opções (QQQI11) fora de Nasdaq-100 (NASD11) |
| Prazo, na renda fixa no Brasil | o prazo decide quanto a cota oscila com os juros | IPCA+ curto (até 5 anos), IPCA+ longo (acima de 5 anos), IPCA+ vários prazos |
| Vencimento único | a duration encurta a cada ano, e o par é o ETF do mesmo vencimento | IPCA+ vencimento único (XB5011 e TD5011, NTN-B 2050) |
| Concentração | o Nasdaq-100 é mais concentrado em tecnologia que o S&P 500 | Nasdaq-100 fora de Ações EUA |
| Direção | são apostas opostas | Dólar (DOLA11) e Real contra o dólar (REAL11) |

**Prazo.** Sai do nome do índice, contado a partir da data da execução. O nome diz o prazo de três jeitos:

| Tipo | Exemplos | Grupo |
|---|---|---|
| Faixa: vencimentos até N anos | IMA-B 5, IMA-B 5+, "0 a 4 anos", DAP 5, "ultralongo" | até 5 anos, curto; acima, longo: o corte do IMA-B 5 e do IMA-B 5+ da ANBIMA (`[prazo] limite_anos = 5`) |
| Vencimento único | NTN-B 2035, IDEX B30 a B60, TD2035 a TD2060 | IPCA+ vencimento único, que não muda com o tempo |
| Duration-alvo | B3 Tesouro IPCA Prazo 2, 5 e 10 Anos (NB0211, NB0511, NB1011); Teva ITBR Tesouro IPCA 3, 5 e 10 Anos (03BK11, WEJR11, 10BK11) | duration até 3 anos, curto; de 8 anos em diante, longo; entre os dois, vários prazos (`duration_curto_ate = 3`, `duration_longo_desde = 8`) |

- Sem prazo no nome (IMA-B, IRF-M, carteiras de vários vencimentos), a estratégia é "vários prazos".
- **Vencimento único.** A NTN-B 2030 era longa em 02/01/2024 e é curta em 08/12/2026: pelo prazo, o ETF mudaria de grupo sozinho. ETF1 ("Target Maturity") e Marcelo Fayh ("Inflação – Único") separam os mesmos 9 ETFs.
- **Duration-alvo.** No índice "Prazo N Anos" da B3 e no "Teva ITBR Tesouro IPCA N Anos" (regulamentos do 03BK11, do WEJR11 e do 10BK11: "duration da carteira constante em N anos"), N é a duration, não o vencimento máximo. Como a NTN-B paga cupom, a duration é menor que o prazo: com cupom de 6% ao ano e taxa real de 7%, a NTN-B de 5 anos tem duration de 4,4 anos; a de 10 anos, 7,6; a de 20 anos, 11,5. Duration de 5 anos só se monta misturando vencimentos curtos e longos, como no IMA-B. ETF1 e Fayh agrupam igual: duration 2 em curto, 5 em todos os prazos e 10 em longo. O GPCA11 (Teva ITBR Tesouro IPCA 2 Anos) fixa o prazo médio da carteira em 2 anos, não a duration, e fica em curto de qualquer forma.
- Na renda fixa prefixada não há grupo de vencimento único: os ETFs de futuro de DI com vencimento-alvo (XF3311, XF3711) rolam a posição quando se aproximam do alvo e seguem pelo prazo em anos. O XF3311 (2033) é longo em 08/12/2026 e passa a curto em 2028.

**Foco Geográfico.** Onde está o ativo-objeto. Cripto, ouro e prata são Global; o futuro de dólar é EUA; os futuros agrícolas da B3 são Brasil.

## 3. Catálogo

Os 252 ETFs da rodada de 08/12/2026, por fator e estratégia. Os 13 fundos listados que ainda não têm ticker no arquivo de instrumentos da B3 (o final mais novo é de 11/11/2026) aparecem pelo nome.

### Pós-fixado

| Estratégia | O que entra | Foco | Nº | ETFs |
|---|---|---|---:|---|
| Tesouro Selic | LFT, por índice de Tesouro Selic | Brasil | 9 | BLFT11, GLFT11, LFTI11, LFTS11, LFTX11, LLFT11, NCDI11, SELI11 · sem ticker: BB ETF LFT-B B3 |
| Crédito privado DI | debêntures e letras financeiras em CDI | Brasil | 8 | DEBB11, GICP11, LFIN11, LFIX11, LTMG11, MARG11, NLFA11 · sem ticker: TREND ETF IDEX CDI CORE ESG |
| Tesouro Selic com IPCA+ | LFT com parcela menor de NTN-B longa, prazo-alvo perto de 2 anos | Brasil | 7 | AUPO11, CDIB11, GPOS11, LFTB11, LIQB11, LTBX11, POSB11 |
| CDI com renda de opções | CDI com venda de opções | Brasil | 1 | sem ticker: BUENA VISTA DEX VETTAFI NEOS CDI PLUS |

### Prefixado

| Estratégia | O que entra | Foco | Nº | ETFs |
|---|---|---|---:|---|
| Prefixado vários prazos | IRF-M e carteiras de LTN e NTN-F de vários vencimentos | Brasil | 7 | BPRE11, IDKA11, IRFM11, LTNB11, NTNF11, PREX11 · sem ticker: BB ETF IRF-M P2 |
| Prefixado curto (até 5 anos) | títulos ou futuros de DI de até 5 anos | Brasil | 3 | 3PRE11, 5PRE11, FIXA11 |
| Prefixado longo (acima de 5 anos) | futuros de DI de vencimento acima de 5 anos | Brasil | 2 | XF3311, XF3711 |

### Inflação

| Estratégia | O que entra | Foco | Nº | ETFs |
|---|---|---|---:|---|
| IPCA+ curto (até 5 anos) | IMA-B 5, carteiras de NTN-B e futuros de cupom de IPCA (DAP) de até 5 anos, duration-alvo de até 3 anos | Brasil | 11 | 03BK11, B5P211, BDAP11, BOL511, GPCA11, NB0211, NTNS11, PACC11, SFIX11 · sem ticker: BB ETF IMA-B 5 P2; TREND ETF IMA-B5 P2 |
| IPCA+ vários prazos | IMA-B, carteiras de NTN-B de vários vencimentos, duration-alvo entre 3 e 8 anos | Brasil | 10 | AREA11, IMAB11, IMBB11, NB0511, PACG11, PFJR11, PHIP11, WEJR11 · sem ticker: BB ETF IMA-B; TREND ETF IMA-B |
| IPCA+ vencimento único | NTN-B de um vencimento só, de 2030 a 2060 | Brasil | 9 | MIDB11, TD3511, TD5011, TD6011, XB3011, XB3511, XB4511, XB5011, XB6011 |
| IPCA+ longo (acima de 5 anos) | IMA-B 5+, carteiras de NTN-B acima de 5 anos, duration-alvo de 8 anos ou mais | Brasil | 6 | 10BK11, B5MB11, IB5M11, NB1011, PACB11, PACL11 |
| Crédito privado IPCA | debêntures em IPCA; hoje só AMAB11, com bonds e NTN-B | Brasil | 1 | AMAB11 |

### Renda Variável Brasil

| Estratégia | O que entra | Foco | Nº | ETFs |
|---|---|---|---:|---|
| Fatores Brasil | índices de fator: valor, qualidade, momentum, baixa volatilidade, pesos iguais | Brasil | 14 | AUVP11, BCIC11, BDEF11, BEST11, BMMT11, BREW11, BRXC11, BTER11, BVBR11, EWBZ11, HIGH11, LVOL11, QLBR11, XVAL11 |
| Setoriais e temáticos Brasil | um setor ou tema: bancos, consumo, materiais, utilidade pública, agro, infraestrutura, estatais | Brasil | 14 | AGRI11, BDOM11, BNKS11, BXPO11, CMDB11, FIND11, MATB11, OBRA11, S1BK11, SPUB11, SPVT11, UTLI11, UTLL11 · sem ticker: B-INDEX ETF B3 BRASIL SETORES ESTRATÉGICOS |
| Ibovespa | Ibovespa e variações (BR+, teto de 5%) | Brasil | 12 | B3BR11, BBOV11, BOVA11, BOVB11, BOVS11, BOVV11, BOVX11, BRAZ11, CAPE11, IBOB11, NBOV11, XBOV11 |
| ESG Brasil | sustentabilidade, carbono, governança, diversidade | Brasil | 7 | DVER11, ECOO11, ELAS11, ESGB11, GLMP11, GOVE11, ISUS11 |
| Dividendos Brasil | índices de dividendos | Brasil | 6 | BBSD11, DIVD11, DIVO11, NDIV11, NSDV11 · sem ticker: TREND ETF DIVIDENDOS B3 |
| Small caps Brasil | small e micro caps | Brasil | 6 | SCVB11, SMAB11, SMAC11, SMAL11, TRIG11, XCAP11 |
| Brasil amplo | IBrX e MSCI Brazil, mais amplos que o Ibovespa | Brasil | 3 | BRAX11, BZEQ11, PIBB11 |
| Fundos imobiliários | IFIX e REITs brasileiros | Brasil | 2 | HERT11, XFIX11 |

### Renda Variável Global

| Estratégia | O que entra | Foco | Nº | ETFs |
|---|---|---|---:|---|
| Setoriais e temáticos globais | setores e temas no exterior: saúde, petróleo, imóveis, urânio, terras raras | EUA, Global | 9 | ALUG11, BIZD11, HTEK11, NUCL11, OLEO11, PEVC11, RARA11, REVE11, RICO11 |
| Ações com renda de opções | ações no exterior com venda de opções | EUA, Global ex-EUA | 8 | CASA11, GDIV11, IWMI11, PIPE11, QQQI11, SPYI11, TOPY11, XSPI11 |
| Tecnologia | tecnologia, semicondutores, IA, games, BDRs de empresas inovadoras dos EUA | EUA, Global | 8 | BRIA11, CHIP11, GENB11, JOGO11, MILL11, TECK11, USTK11, UTEC11 |
| Ações EUA | S&P 500 e mercado total dos EUA, sem hedge | EUA | 6 | EUAT11, GPUS11, IVVB11, SPXB11, SPXI11, SPXU11 |
| Ações globais | índice mundial (ACWI, All World, Global All Cap), sem hedge | Global | 6 | ACWI11, MUND11, VTUS11, VWRA11, WRLD11 · sem ticker: IT NOW FTSE GLOBAL ALL CAP |
| Ações EUA com hedge cambial | S&P 500 com hedge do dólar | EUA | 4 | SPBZ11, SPXH11, SPXR11, SPYR11 |
| China | ações chinesas | China | 4 | PKIN11, SILK11, TECX11, XINA11 |
| Nasdaq-100 | Nasdaq-100 e recortes dele | EUA | 2 | NASD11, QQQQ11 |
| Argentina | ações argentinas | Argentina | 1 | ARGE11 |
| Ações globais com hedge cambial | índice mundial com hedge do dólar | Global | 1 | VTBR11 |
| Ações globais ex-EUA | índice mundial sem os EUA | Global ex-EUA | 1 | GXUS11 |
| Emergentes | ações de países emergentes | Emergentes | 1 | IVWO11 |
| Small caps EUA | small caps americanas | EUA | 1 | SVAL11 |

### Renda Fixa Global

| Estratégia | O que entra | Foco | Nº | ETFs |
|---|---|---|---:|---|
| Crédito global com hedge cambial | high yield, grau de investimento e leveraged loans, com hedge | EUA | 3 | HGBR11, HYBR11, LLBR11 |
| Renda fixa agregada | índices agregados de títulos, dos EUA ou do mundo sem os EUA | EUA, Global ex-EUA | 3 | AGGX11, BNDX11, USDB11 |
| Crédito global | CLOs, sem hedge | EUA | 1 | CLOB11 |
| T-bills com renda de opções | T-bills com venda de opções | EUA | 1 | FIXX11 |
| Tesouro americano com hedge cambial | Treasury de 10 anos em reais | EUA | 1 | T10R11 |

### Alternativo

| Estratégia | O que entra | Foco | Nº | ETFs |
|---|---|---|---:|---|
| Bitcoin | bitcoin | Global | 9 | BITC11, BITH11, BITI11, EBIT11, GBIT11, HODL11, NBIT11, QBTC11, XBIT11 |
| Ouro | ouro | Global | 7 | GLDI11, GLDX11, GOLB11, GOLD11, GOLX11, OROF11, OURO11 |
| Multiativo | ação e renda fixa na mesma carteira | Brasil | 6 | DINF11, FBOV11, FDIV11, FMUN11, FSPY11, GOAT11 |
| Cripto com estratégia | regra sobre cripto: arbitragem, momentum, paridade de risco, bitcoin com ouro, ações de empresas com bitcoin em caixa | Global | 4 | ABTC11, DIGY11, FOMO11, GBTC11 |
| Ethereum | ether | Global | 4 | EETH11, ETHE11, QETH11, XETH11 |
| Cripto com renda de opções | cripto com venda de opções | Global | 3 | COIN11, ETHY11, XBCI11 |
| Cripto temáticos | DeFi, Web3, contratos inteligentes | Global | 3 | DEFI11, QDFI11, WEB311 |
| Dólar | futuro de dólar, comprado | EUA | 3 | DOLA11, DOLB11, DOLX11 |
| Cesta de cripto | índice de várias criptomoedas | Global | 2 | CRPT11, HASH11 |
| Commodities agrícolas | futuros de boi gordo e milho na B3 | Brasil | 2 | BBOI11, CORN11 |
| Hyperliquid | HYPE, o token da Hyperliquid | Global | 2 | sem ticker: GALAPAGOS FTSE HYPERLIQUID STAKING; HASHDEX NASDAQ HYPERLIQUID |
| Prata | prata | Global | 2 | PRAF11, SLVR11 |
| Solana | SOL, o token da Solana | Global | 2 | QSOL11, SOLH11 |
| Ouro com renda de opções | ouro com venda de opções | Global | 1 | AURO11 |
| Real contra o dólar | comprado em real, vendido em dólar | Brasil | 1 | REAL11 |
| Retorno absoluto | comprado e vendido em ações, sem exposição líquida | Brasil | 1 | RVDI11 |
| XRP | XRP | Global | 1 | XRPH11 |

## 4. Casos de fronteira

| ETF | Ficou em | Por quê | Alternativa |
|---|---|---|---|
| XFIX11, HERT11 | Renda Variável Brasil · Fundos imobiliários | ETF de FII é cota listada no Brasil, e a ANBIMA o classifica como ETF Renda Variável | Alternativo |
| FBOV11, FDIV11, FMUN11, FSPY11, GOAT11, DINF11 | Alternativo · Multiativo | ação e renda fixa na mesma carteira: a ação pesa 20% do capital, mas oscila várias vezes mais que a renda fixa | o fator da renda fixa |
| CDIB11, POSB11, LFTB11, AUPO11, LIQB11, GPOS11, LTBX11 | Pós-fixado · Tesouro Selic com IPCA+ | a maior parte é LFT; a parcela de NTN-B longa leva o prazo-alvo para perto de 2 anos (CDIB11 800 dias, POSB11 785, LFTB11 760, LIQB11 750, GPOS11 885) e traz uma oscilação que o Tesouro Selic puro não tem. O LTBX11 tem 92% em LFT e 8% em NTN-B com vencimento a partir de 12,5 anos (XP Asset) | Inflação |
| SFIX11 | Inflação · IPCA+ curto (até 5 anos) | 95,46% em NTN-B de até 5 anos, prazo-alvo de 760 dias (regulamento). ETF1 e Fayh o põem em todos os prazos | IPCA+ vários prazos |
| NB0511, WEJR11 | Inflação · IPCA+ vários prazos | duration constante de 5 anos (índices B3 Tesouro IPCA Prazo 5 Anos e Teva ITBR Tesouro IPCA 5 Anos Total): mistura NTN-B curta e longa. Os sites se dividem: ETF1 e Fayh põem o NB0511 em todos os prazos e o WEJR11 em curto | IPCA+ curto |
| XB3011 | Inflação · IPCA+ vencimento único | NTN-B 2030: pelo prazo seria curto hoje e era longo em 2024; o grupo próprio não muda com o tempo | IPCA+ curto |
| GENB11 | Renda Variável Global · Tecnologia | S&P/B3 Ingenius: BDRs de empresas inovadoras listadas na NYSE e na Nasdaq. O BDR negocia na B3, mas a cota segue as ações americanas e o dólar. ETFs Brasil e Fayh o põem em ações internacionais | Renda Variável Brasil |
| AMAB11 | Inflação · Crédito privado IPCA | bonds e debêntures de emissores da Amazônia, com NTN-B ultralonga para fechar o prazo médio de 760 dias (regulamento, documento 203095). O regulamento não diz o indexador das debêntures | Pós-fixado, se forem em CDI |
| T10R11 | Renda Fixa Global · Tesouro americano com hedge cambial | futuro de T-note de 10 anos em reais com ajuste "quanto", sem exposição cambial no principal (regulamento, item 4.2.1) | — |
| FIXX11 | Renda Fixa Global · T-bills com renda de opções | T-bills com venda de opções, embora o tipo ANBIMA seja ETF Renda Variável | Renda Variável Global |
| DOLA11, DOLB11, DOLX11 | Alternativo · Dólar | a cota segue o câmbio, não os juros | Renda Fixa Global |
| DIGY11 | Alternativo · Cripto com estratégia | ações preferenciais de empresas que guardam bitcoin em caixa: a exposição procurada é ao bitcoin | Renda Variável Global |
| RVDI11 | Alternativo · Retorno absoluto | B3 Market Neutral: comprado e vendido em ações, sem exposição líquida à bolsa | Renda Variável Brasil |
| QQQQ11 | Renda Variável Global · Nasdaq-100 | acompanha o Nasdaq-100 High Beta, um recorte do próprio índice | Tecnologia |
| EUAT11 | Renda Variável Global · Ações EUA | mercado total dos EUA: a mesma exposição do S&P 500 | grupo próprio |
| ALUG11 | Renda Variável Global · Setoriais e temáticos globais | imobiliárias e REITs dos EUA (MSCI US IMI Real Estate 25/50) | Alternativo |

**A ordem das regras resolve os nomes ambíguos.** Em `regras.toml` vale a primeira regra que casar. Na rodada de 08/12/2026, 54 dos 252 ETFs casam com regras de mais de um grupo; um exemplo de cada tipo:

| ETF | Também casaria com | Por que não cai lá |
|---|---|---|
| FBOV11, FDIV11, FMUN11, FSPY11 (ação e Tesouro) | Tesouro Selic com IPCA+ | multiativo vem antes de tudo |
| QQQI11 (Nasdaq-100 NEOS High Income) | Nasdaq-100 | renda com opções vem antes do ativo-objeto |
| COIN11, ETHY11, XBCI11 (cripto NEOS) | Ações com renda de opções | renda com opções sobre cripto vem antes da sobre ações |
| GBTC11 (Hashdex Gold & Bitcoin) | Bitcoin e Ouro | estratégias de cripto vêm antes de bitcoin e de ouro |
| SPXR11, SPBZ11, SPYR11, SPXH11 | Ações EUA | o grupo com hedge vem antes do grupo sem hedge |
| CDIB11, POSB11, LTBX11, LIQB11, GPOS11 | Tesouro Selic | Tesouro Selic com IPCA+ vem antes da Selic pura |
| Trend Idex CDI Core ESG (sem ticker) | ESG Brasil | renda fixa vem antes de ações |
| SVAL11 (S&P SmallCap 600 Value) | Small caps Brasil | ações no exterior vêm antes das do Brasil |
| NDIV11, NSDV11 (Ibov Smart Dividendos) | Fatores Brasil e Ibovespa | dividendos vêm antes de fatores, e fatores antes do Ibovespa |
| OBRA11 (B3 Infraestrutura ESG) | ESG Brasil | setoriais vêm antes de ESG |

O "+" sumiria junto com a pontuação e o IMA-B 5+ viraria IMA-B 5; por isso ele vira "MAIS" antes da comparação.

## 5. Quando a casa discorda

- A regra preenche a Classificação Patrimonial de todos os ETFs.
- Para trocar a de um ETF, preencha a coluna Classificação Patrimonial em `entrada/classificacoes.xlsx`. O valor da casa vale, e a diferença sai na aba Impedimentos e avisos como "Fontes divergem", com os dois valores.
- Valor fora dos sete fatores sai como foi escrito, com o aviso "Classificação Patrimonial fora das opções".
- O modelo `saidas/modelo-classificacoes.xlsx` traz o fator da regra em coluna própria (Fator de risco pela regra) e deixa vazia a coluna da casa. Assim, quando a regra muda, todo ETF que a casa não trocou muda junto.
- Estratégia e Foco Geográfico vêm só da regra.

## 6. Como manter

| Situação | O que o programa faz | O que fazer |
|---|---|---|
| ETF novo de cripto, de índice estrangeiro ou de ações da B3, sem regra | dá o fator pelo tipo na B3 e na ANBIMA; Estratégia e Foco saem vazios, com o aviso "Campos sem valor nas fontes" | escrever a regra do grupo |
| ETF novo de renda fixa no Brasil, sem regra | sai sem fator, com o mesmo aviso | escrever a regra pelo indexador |
| Grupo novo | — | acrescentar um `[[estrategia]]` antes das regras mais amplas que o capturariam |
| Outro corte de prazo | — | mudar `[prazo] limite_anos`; para duration-alvo, `duration_curto_ate` e `duration_longo_desde` |

Uma regra de renda fixa com prazo, como está em `regras.toml`:

```toml
[[estrategia]]
padrao = '\bIMA ?B|\bNTN ?B\b|\bIPCA\b|\bDAP ?\d|\bTD ?20\d\d\b|\bIDEX (NTN )?B ?\d\d\b'
fator = "Inflação"
estrategia = "IPCA+ vários prazos"
curto = "IPCA+ curto (até 5 anos)"
longo = "IPCA+ longo (acima de 5 anos)"
unico = "IPCA+ vencimento único"
foco = "Brasil"
```

- `padrao` é uma expressão regular sobre benchmark, razão social, nome comercial e nome de pregão, em maiúsculas, sem acento e sem pontuação ("S&P 500" vira "S P 500").
- `tipo_b3`, `tipo_anbima` e `categoria_b3` são opcionais e comparam por igualdade.
- `curto`, `longo` e `unico` só valem com `estrategia`, que fica para o índice sem prazo no nome.
- `unico` recebe o ETF de um vencimento só (ano de vencimento ou IDEX Bnn). Em regra sem `unico`, como a do prefixado, esse ETF vai para curto ou longo pelos anos que faltam.
- O programa não carrega as regras se houver fator fora dos sete, a mesma estratégia em dois fatores, `curto`, `longo` ou `unico` sem `estrategia`, regra sem fator nem estratégia, ou `duration_curto_ate` maior ou igual a `duration_longo_desde`.
- Depois de mudar, rode `python -m unittest discover -s tests`: [`tests/test_regras.py`](../tests/test_regras.py) confere 81 ETFs reais, um ou mais por estratégia, e todos os nomes ambíguos acima.

## Fontes

- [B3, arquivo de instrumentos](https://arquivos.b3.com.br/tabelas/InstrumentsConsolidated), final de 11/11/2026: ticker e categoria na B3.
- [B3, fundos listados](https://sistemaswebb3-listados.b3.com.br/fundsListedPage/), rodada de 08/12/2026: tipo do fundo listado (ETF, ETF-RF, ETF-CRIPTO, ETF-FII).
- [ANBIMA, API de Fundos v2](https://developers.anbima.com.br/pt/swagger-de-fundos-v2-rcvm-175/), rodada de 08/12/2026: tipo ANBIMA, nome comercial e benchmark.
- [CVM, cadastro de fundos](https://dados.cvm.gov.br/dataset/fi-cad), rodada de 08/12/2026: razão social da classe.
- Regulamentos vigentes no [portal de fundos da CVM](https://web.cvm.gov.br/app/fundosweb/): índice de referência e os casos de fronteira (T10R11, SFIX11, AMAB11, CDIB11, POSB11, LFTB11, AUPO11, WEJR11).
- [ANBIMA, família IMA](https://www.anbima.com.br/pt_br/informar/precos-e-indices/indices/ima.htm): IMA-B 5 e IMA-B 5+, que dão o corte de 5 anos.
- [ETF1](https://etf1.com.br/etf), [ETFs Brasil](https://www.etfsbrasil.com.br/ativos/etfs) e [Marcelo Fayh](https://marcelofayh.com.br/lista-de-etfs-da-b3/), lidos em 09/12/2026: a classificação de cada site, usada para conferir as regras. Dos 239 ETFs com ticker, 209 têm nos sites o mesmo fator que aqui; da conferência saíram as correções de GENB11, GPOS11, LIQB11, LTBX11 e NB0511 e o grupo de vencimento único. A descrição de GPOS11 e LIQB11 (prazo médio de 885 e 750 dias) é a da ETFs Brasil.
- [XP Asset, ETFs](https://www.xpasset.com.br/fundos-abertos/etfs/), lido em 09/12/2026: carteira do LTBX11.
- [S&P Dow Jones Indices, S&P/B3 Ingenius](https://www.spglobal.com/spdji/pt/indices/equity/sp-b3-ingenius-index/): composição do índice do GENB11.

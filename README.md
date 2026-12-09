# Cadastro de fundos listados

Gera a planilha de cadastro de ETFs e, depois, dos demais fundos listados (FII, FIAgro, FI-Infra, FIP, FIDC) no layout do sistema interno: o que é novo, o que mudou, o que deve ser desativado ou ter o ticker alterado, e o que está impedido de subir.

A única etapa manual são duas classificações da casa, Classificação XP e Risco Gênio. A Classificação Patrimonial (fator de risco) e a Estratégia saem por regra, com o racional em [docs/racional-classificacao.md](docs/racional-classificacao.md); a casa só troca o fator de um ativo quando quiser. Todo o resto vem das fontes: [B3](https://arquivos.b3.com.br/tabelas/InstrumentsConsolidated), [CVM](https://dados.cvm.gov.br/dataset/fi-cad), [ANBIMA](https://developers.anbima.com.br/pt/swagger-de-fundos-v2-rcvm-175/) e o regulamento do fundo.

## Como rodar

| Passo | Comando |
|---|---|
| 1. Instalar os pacotes (offline, uma vez) | `python -m pip install --no-index --find-links pacotes\windows-py314 openpyxl pypdf` |
| 2. Credenciais | copie `credenciais.exemplo.toml` para `credenciais.toml` e preencha `[anbima]` |
| 3. Conferir configuração, proxy e fontes | `python -m cadastro_listados conferir` |
| 4. Rodar | `python -m cadastro_listados rodar` (ou duplo clique em `rodar.bat`) |

- Python 3.11 ou mais novo. Rede, TOML, CSV e ZIP usam só a biblioteca padrão; `openpyxl` grava e lê `.xlsx`; `pypdf` só é importado com a leitura do regulamento por LLM ligada.
- `conferir` não grava nada. Na rede da empresa é o primeiro comando: ele mostra se o proxy e a inspeção TLS deixam cada fonte responder. Se pedir, preencha `[rede] proxy` e `arquivo_ca` no `config.toml`.
- A primeira execução leva cerca de 6 minutos (um pedido por fundo na B3 e na ANBIMA). As seguintes, no mesmo dia, levam segundos: o bruto de cada fonte fica em `dados/`.
- Credenciais também podem vir do ambiente, com precedência sobre o arquivo: `ANBIMA_CLIENT_ID`, `ANBIMA_CLIENT_SECRET`, `CADASTRO_LLM_CHAVE`, `CADASTRO_INTERNO_TOKEN`. Nenhuma credencial vai para log, relatório, retrato ou mensagem de erro.

### Em outra máquina

1. Baixe o repositório: `git clone https://github.com/fioroto/listed-funds-data.git` ou, no GitHub, **Code › Download ZIP**. A pasta pode ter qualquer nome (o ZIP sai como `listed-funds-data-main`). O repositório é público e não guarda credenciais: elas ficam no `credenciais.toml` de cada máquina, que o git ignora.
2. Siga os passos de "Como rodar". Os pacotes vêm no próprio repositório, em `pacotes\windows-py314`, e instalam sem internet.

| Fica fora do repositório | Na outra máquina |
|---|---|
| `credenciais.toml` | Copie `credenciais.exemplo.toml` e preencha de novo, ou use as variáveis de ambiente |
| `dados/` | Nada a fazer: a primeira execução baixa tudo de novo (cerca de 6 minutos) |
| `saidas/` | Nada a fazer: cada execução gera as suas |
| `entrada/` (classificações, base interna, listas) | Copie à mão os arquivos que tiver; o modelo de classificações sai em `saidas/` |

As leituras de regulamento (`leituras/`) vão no repositório, então a outra máquina não relê o que já foi lido. Para ler regulamento novo lá, configure `[llm]` e a chave (ver Leitura do regulamento por LLM); no ambiente da XP, o gateway da empresa.

## O que sai

Em `saidas/`, a cada execução:

| Arquivo | Conteúdo |
|---|---|
| `cadastro-listados-AAAA-MM-DD.xlsx` | As 10 abas abaixo, sem os fundos XP |
| `cadastro-listados-xp-AAAA-MM-DD.xlsx` | As mesmas abas, só com fundos de administradora ou gestora XP (outro fluxo de conferência) |
| `relatorio-AAAA-MM-DD.html` | Resultado do processo, com todos os fundos |
| `modelo-classificacoes.xlsx` | Todos os ativos com o fator de risco da regra e as colunas da casa, para preencher e salvar em `entrada/classificacoes.xlsx` |

| Aba | Conteúdo |
|---|---|
| Resumo | Totais, data e status de cada fonte, funil, impedimentos e avisos por motivo, chaves ligadas |
| Novos cadastros | Layout de cadastro: 58 colunas em 4 blocos (14 + 19 + 17 + 8), um ativo por linha |
| Atualizações | Uma linha por campo alterado: valor cadastrado, valor novo e fonte |
| Desativações e tickers | Desativar, alterar ticker de X para Y, ou conferir; com motivo, evidência e data |
| Impedimentos e avisos | Uma linha por ativo e ocorrência |
| Impedidos | Layout de cadastro dos ativos impedidos, com o que já foi apurado |
| Pré-cadastros | Prestadores e benchmarks: situação e os tickers que dependem de cada um |
| Cadastro completo | Layout de cadastro de todos os ativos não impedidos; serve de base interna enquanto não houver exportação do sistema |
| Dicionário | Cada coluna: fonte principal, reserva, regra e o que acontece quando falta |
| Fontes | Cada fonte com link, data do dado e status |

## Resultado medido em 08/12/2026 (ETF)

| Etapa | Quantidade | Fonte |
|---|---|---|
| Cotas-base de ETF no arquivo de instrumentos final de 11/11/2026 | 266 | [B3, arquivo de instrumentos](https://arquivos.b3.com.br/tabelas/InstrumentsConsolidated) |
| Já negociadas | 239 | idem |
| Fundos listados (ETF, ETF-RF, ETF-CRIPTO, ETF-FII), todos com CNPJ | 249 | [B3, fundos listados](https://sistemaswebb3-listados.b3.com.br/fundsListedPage/) |
| Ativos no universo | 252 | 239 negociados + 13 listados depois de 11/11/2026 |
| Ligados ao cadastro da CVM | 252 | [CVM, registro_fundo_classe](https://dados.cvm.gov.br/dataset/fi-cad) de 08/12/2026 |
| Encontrados na ANBIMA | 237 | [ANBIMA, API de Fundos v2](https://developers.anbima.com.br/pt/swagger-de-fundos-v2-rcvm-175/) em 08/12/2026 |
| Novos cadastros (sem impedimento) | 234 | execução de 08/12/2026, refeita em 09/12/2026 com as leituras de regulamento desse dia e sem base interna: 206 no arquivo principal e 28 no arquivo XP |
| Impedidos | 18 | idem |
| Fundos XP (gestora XP Allocation) | 33 | idem: 28 novos e 5 impedidos |

| Campo | De onde veio, nos 252 ativos de 08/12/2026 |
|---|---|
| Taxa Global | ANBIMA 165 · regulamento 82 · sem taxa 5 (todas escalonadas) |
| Benchmark | regulamento (leituras em cache) 252 |

Impedimentos de 08/12/2026, em ativos (um ativo pode ter mais de um): fora da ANBIMA, 15; sem ISIN (listado depois do arquivo de instrumentos), 13. Taxa e benchmark ausentes não impedem mais o ETF (ver Taxa e benchmark que faltam): dos 234 novos cadastros, 5 saem sem taxa (NBIT11, PFJR11, PHIP11, WEJR11 e BOVX11, com taxa por faixa de patrimônio) e nenhum sem benchmark.

- Os 15 fora da ANBIMA foram procurados em 08/12/2026 nas listas de ETF, FIF, FII, FIDC, FIP, FIAGRO e OFFSHORE da API: não estão em nenhuma. Doze deles são fundos listados de outubro de 2026 para cá.
- Em 09/12/2026, os regulamentos que estavam na fila da leitura por LLM foram lidos nesta máquina pelo Claude Code (Claude Opus 5.5, pela assinatura, sem a API), com a mesma pergunta e a mesma conferência do programa. Foram 81 de índice (os 71 sem benchmark, o B-Index com "Não se aplica" na CVM e 9 com regulamento mais novo que o lido) e 12 de taxa, e todos acharam o valor. `lido_por` registra quem leu. Como todas acharam o valor, a API só relê esses fundos quando sair regulamento mais novo.
- A B3 não publica o arquivo de instrumentos final desde 11/11/2026 (o de 12/11 está parcial). Fundo listado depois sai impedido por "Sem ISIN" até a B3 publicar.

## Como funciona

| # | Etapa | Fonte | Chave em `[funcionalidades]` |
|---|---|---|---|
| 1 | Universo: arquivo de instrumentos final mais novo → ativos-base à vista; fundos listados do tipo → CNPJ | B3 | `produtos.<tipo>.habilitado` |
| 2 | Cadastro de fundo, classe e subclasse | CVM | sempre |
| 3 | Códigos, nomes comerciais, classificação, tributação, taxas, link do regulamento | ANBIMA | `anbima` |
| 4 | Classificações da casa | `entrada/classificacoes.xlsx` | `classificacoes_da_casa` |
| 5 | Benchmark: leitura em cache → ANBIMA → CVM → leitura do regulamento por LLM | regulamento | `indice_por_llm` |
| 6 | Taxa: ANBIMA; sem percentual único lá, a do regulamento (cache → leitura por LLM), com aviso | ANBIMA; regulamento | `taxa_do_regulamento`, `taxa_por_llm` |
| 7 | Montagem da linha, campos por regra, impedimentos e avisos | `regras.toml` | — |
| 8 | Pré-cadastro de prestadores e de benchmarks (consulta → cadastra) | sistemas internos | `prestadores`, `benchmarks` |
| 9 | Comparação com a base interna: novos, atualizações, desativações, troca de ticker | base interna | `base_interna`, `desativacoes` |
| 10 | Separação dos fundos XP, planilhas, relatório e retrato | — | `relatorio_xp` |

Uma fonte que falha não derruba as outras: o relatório mostra a fonte como indisponível e nenhuma desativação por ausência é emitida.

**Só ativo-base à vista.** Entra a cota com `CTF` no ISIN, negociada no mercado à vista (ou, no ETF de renda fixa, no segmento em que a B3 publica o à vista). Recibo, direito, lote de bloco, fracionário e mercado primário ficam fora e são contados por motivo no Resumo. O final do ticker não decide: SUPF12 é cota, CDHY15 é recibo.

**Ticker → CNPJ, sem tabela à mão.** A sigla do instrumento liga ao fundo listado na B3, cujo detalhe traz o CNPJ. Para ETF negociado sem fundo listado (BNDX11 e USDB11 em 11/11/2026), vale o código B3 da ANBIMA, se apontar uma única classe registrada na CVM como fundo de índice e esse CNPJ não for de outro listado.

**Novo, atualização, desativação.** O ativo é casado com a base pelo CNPJ da classe, depois por ISIN e por ticker.

| Situação | Onde sai |
|---|---|
| Ativo do universo sem par na base | Novos cadastros (ou Impedidos) |
| Par achado e campo diferente depois de normalizar | Atualizações; valor novo vazio nunca apaga o cadastrado |
| Par no mesmo CNPJ com ticker diferente | Desativações e tickers: alterar de X para Y |
| Na base e fora do universo, com encerramento na CVM ou na ANBIMA, ou fora da B3 | Desativações e tickers: desativar |
| Na base e fora do universo, sem evidência que baste | Desativações e tickers: conferir |

Desativação por ausência só sai com arquivo de instrumentos final e todas as fontes respondendo. Se mais de 10% da base do produto fosse desativada de uma vez (e mais de 3 ativos), nenhuma sai e o relatório avisa.

**Taxa e benchmark que faltam.** Desde 08/12/2026 não impedem o ETF: o ativo vai para Novos cadastros com a célula vazia em amarelo e o motivo (sem taxa, taxa escalonada, sem benchmark) na aba Impedimentos e avisos. Nas abas de layout, célula vazia em vermelho claro é o campo que impede. Para voltarem a impedir, acrescente `taxa_global` e `benchmark` a `obrigatorios` do produto em `config.toml`.

**Taxa da ANBIMA, com o regulamento de reserva.** A ANBIMA dá a taxa Global. Quando ela não tem percentual único (sem taxa vigente ou fora da ANBIMA), vale a do regulamento vigente, com o aviso "Taxa do regulamento", que cita página e trecho. Com as duas fontes, fica a da ANBIMA; diferença acima de 0,005 ponto (a ANBIMA arredonda em 2 casas) sai como "Taxa diverge do regulamento". Taxa por faixa de patrimônio, em qualquer das fontes, sai como "Taxa escalonada", com as faixas no motivo. Administração, gestão, custódia e a máxima global vêm do regulamento quando ele as fixa e a Global das duas fontes bate.

**Fundos XP.** Administrador ou gestora com raiz de CNPJ na tabela `[xp]` de `regras.toml`, ou nome que começa com "XP". Nome XP com raiz fora da tabela conta e gera o aviso "raiz nova".

## Configuração

| Arquivo | Para quê |
|---|---|
| `config.toml` | Chaves de funcionalidade, produtos, rede, LLM e sistemas internos; sem segredo |
| `regras.toml` | Raízes XP, tributação com Descrição IR e IOF, fator de risco, estratégia e foco geográfico ([racional](docs/racional-classificacao.md)): você refina sem mexer no código |
| `credenciais.toml` | Segredos; fora do git (modelo em `credenciais.exemplo.toml`) |
| `entrada/` | Classificações da casa, base interna, listas de prestadores e de benchmarks ([LEIA-ME](entrada/LEIA-ME.md)) |
| `leituras/indice.csv` | Leituras de índice já validadas, com documento, página e trecho (versionado) |
| `leituras/taxa.csv` | Leituras de taxa já validadas, com as parcelas, documento, páginas e trechos (versionado) |

Chave desconhecida em `[funcionalidades]` ou `[fontes]` para a execução no começo, com o nome da chave no erro.

Descrição IR e Descrição IOF nascem com 3 textos iniciais em `regras.toml`, marcados `validado = false`. Valide o texto e troque para `true`; até lá o relatório avisa.

### Leitura do regulamento por LLM (benchmark e taxa)

1. Em `config.toml`: `indice_por_llm = true` e `taxa_por_llm = true` (a taxa também pede `taxa_do_regulamento = true`) e, em `[llm]`, `formato`, `url` e `modelo`.
2. Em `credenciais.toml`: `[llm] chave` (ou a variável `CADASTRO_LLM_CHAVE`).

| `formato` | Chamada |
|---|---|
| `openai` | chat/completions; chave em `Authorization: Bearer` |
| `anthropic` | v1/messages, versão da API `2026-10-21`; chave em `x-api-key` |
| `personalizado` | o corpo vem de `[llm.corpo]` com `{modelo}`, `{sistema}`, `{pergunta}` e `{max_tokens}`; o texto da resposta é achado por `caminho_da_resposta` |

`cabecalho_da_chave` e `prefixo_da_chave` trocam o cabeçalho da chave; `[llm.cabecalhos]` acrescenta os do gateway; `[llm.extras]` acrescenta campos ao corpo nos formatos `openai` e `anthropic`.

**Neste ambiente, a API Claude.** `config.toml` vem com `formato = "anthropic"`, `url = "https://api.anthropic.com/v1/messages"`, `modelo = "claude-opus-5-5"`, `max_tokens = 16000` (o raciocínio do modelo conta no limite), `tempo_limite_s = 600`, `output_config = { effort = "medium" }` e `fallbacks = "default"`, com o cabeçalho `anthropic-beta = "server-side-fallback-2026-07-01"`. Com `fallbacks`, uma pergunta que o modelo recusa por política é respondida por um modelo de reserva na mesma chamada, e `lido_por` registra qual respondeu. No ambiente da XP, troque `formato`, `url` e `modelo` pelos do gateway da empresa e apague as linhas marcadas "só na API Claude".

- **Documento**: o PDF do link que a ANBIMA publica; sem link, o regulamento vigente no portal da CVM.
- **Pergunta**: a página 1 e até 5 páginas do assunto (palavras-âncora), até 20 mil caracteres. Medido em 08/12/2026 nos 189 regulamentos com índice validado: a página certa entra em 182.
- **Índice**: aceito só se o trecho estiver, letra por letra, na página citada e o nome do índice estiver no trecho.
- **Taxa**: a resposta traz a Global, a máxima, as parcelas (administração, gestão, custódia), se é escalonada e os trechos. Cada trecho precisa estar no regulamento e cada percentual dele, escrito igual, na página. A Global precisa ser um percentual dos trechos ou a soma de 2 ou mais parcelas conferidas; a máxima, um percentual dos trechos ou a soma de 2 ou 3 deles. Parcela ou máxima que não confere sai da leitura, com nota; Global que não confere recusa a leitura. Regulamento que só fixa a máxima fica como "não consta".
- **Correção**: uma rodada, com o motivo da recusa; valor não validado nunca entra no cadastro.
- **Cache**: `leituras/indice.csv` e `leituras/taxa.csv`. A leitura é refeita quando a fonte mostra regulamento com vigência posterior, ou quando a leitura sem valor é de outro modelo. O índice nasce com 189 leituras e a taxa com 251, ambas do `etf-monitor` (29/09/2026 a 08/10/2026), conferidas no texto dos PDFs: na taxa, 242 com valor (54 com as parcelas, 138 com a máxima, 7 escalonadas), 9 sem a taxa efetiva e 1 recusada (BLFT11). Em 09/12/2026 entraram 81 leituras de índice e 12 de taxa feitas pelo Claude Code (ver Resultado medido).
- **Falhas**: HTTP 429, 5xx e 529 (API sobrecarregada) são repetidos; recusa do modelo, resposta cortada no limite de tokens e erro da API contam como falha, não entram no cache e são tentados de novo na próxima execução. Três falhas seguidas param a leitura da execução. A mensagem de erro traz o motivo que a API devolve, sem a chave.
- **Uso**: a aba Resumo mostra, por assunto, o que foi lido e, para a execução, chamadas e tokens de entrada e de saída.

### Base interna e pré-cadastros

| Tabela | Modos | Sem configurar |
|---|---|---|
| `[interno.base]` | `arquivo`, `api`, `retrato` (a última execução completa faz o papel de base), `desligado` | tudo sai como novo |
| `[interno.prestadores]` | `arquivo`, `api`, `desligado` | "não verificado" |
| `[interno.benchmarks]` | `arquivo`, `api`, `desligado` | "não verificado" |

O modo `api` nasce com `cadastrar_o_que_falta = false`: consulta e lista o que falta, sem gravar nada no sistema. Com `true`, cadastra antes e segue; a falha impede os fundos que dependem do item.

Contrato padrão: `GET url_consulta` com `{chave}` (CNPJ do prestador ou nome do benchmark), em que 404 ou lista vazia quer dizer "não existe"; `POST url_cadastro` com o corpo de `[interno.<porta>.corpo]`. API com contrato diferente se ajusta em `Porta.consultar` e `Porta.cadastrar`, em `cadastro_listados/internos.py`; a base por API, em `_da_api`, no mesmo arquivo.

### Outros produtos

FII, FIAgro, FI-Infra, FIP e FIDC estão pré-configurados em `config.toml` com `habilitado = false`. Ligar cada um pede validação própria: ligação de subclasse ao ticker, taxas, tributação e Descrição IR/IOF em `regras.toml`. Em 08/12/2026 a credencial da ANBIMA listou FII (1.619 fundos), FIDC (6.058), FIP (3.056) e FIAGRO (286).

## Testes

```
python -m unittest discover -s tests -v
```

Rodam sem rede, com amostras no formato real das fontes: 126 testes em 09/12/2026, para o filtro da B3, a rede, o cliente do LLM (os três formatos, recusa, resposta cortada, modelo de reserva, erro sem a chave), a conferência e a decisão da taxa e do índice, o cache de leituras e as regras de fator de risco e estratégia (conferidas em 81 ETFs reais).

## Estrutura

| Módulo | Papel |
|---|---|
| `cli.py` | `rodar` e `conferir`; único lugar que encadeia as etapas |
| `config.py`, `rede.py`, `util.py` | Configuração, HTTP só com biblioteca padrão, normalização |
| `b3.py`, `cvm.py`, `anbima.py`, `cvm_portal.py` | Uma fonte por módulo |
| `universo.py` | Ticker → CNPJ → fundo, classe, subclasse |
| `layout.py`, `montagem.py`, `regras.py`, `manual.py` | As 58 colunas, a linha de cada ativo e as regras da casa |
| `regulamento.py`, `llm.py` | Leitura do regulamento: documento, pergunta, conferência do trecho, correção, cache; chamada ao LLM |
| `indice.py`, `taxa.py` | Benchmark e taxa: o que perguntar, como conferir e qual fonte vale |
| `internos.py`, `comparacao.py` | Base interna, pré-cadastros, novo × atualização × desativação |
| `planilha.py`, `relatorio.py`, `execucao.py`, `xlsx.py` | Saídas |

## Limites conhecidos

- Duração (anos), Duração Extensão (anos) e Código GIIN não têm fonte automática para ETF e saem vazios.
- Código Anbima e Código CVM do bloco de classe ou subclasse são os da subclasse. Sem subclasse, ficam vazios e não geram aviso; o Código Anbima da classe segue no bloco da classe. Em 08/12/2026 nenhum ETF tinha subclasse (nenhuma das 280 classes de fundo de índice no cadastro da CVM), então as duas colunas saem vazias.
- Taxa de Administração, de Gestão e de Custódia só saem quando o regulamento as fixa em separado (54 de 252 regulamentos lidos): a ANBIMA só publica a taxa Global.
- A API de fundos listados da B3 não é oficial; a lista fica em cache por 7 dias.
- A pergunta ao LLM leva a página 1 e as páginas com mais palavras-âncora. Na leitura de 09/12/2026, em 11 de 93 regulamentos a página certa ficou de fora: a que define o índice em ARGE11, AUVP11, BEST11, CORN11, GPUS11, PEVC11, PHIP11, PRNX e SPVT11, e a da custódia em BDEV e BLFT11. Só com a pergunta, esses sairiam "não consta", "só no nome", sem o P2 ou sem a custódia. A conferência aceita trecho de qualquer página do regulamento, e as leituras gravadas usam a página certa.
- O percentual que a extração do PDF parte com espaço ("0,0 3%" no BLFT11) não é reconhecido na conferência da taxa.
- Os ramos de várias classes e de subclasse só se validam com dado real quando FII, FIP ou FIDC forem ligados: todo ETF tem uma classe e nenhuma subclasse.

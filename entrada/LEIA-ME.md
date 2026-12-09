# Arquivos de entrada

Tudo aqui é opcional: sem o arquivo, a execução roda, avisa no relatório e segue.
Os arquivos desta pasta ficam fora do git (só este LEIA-ME é versionado).

| Arquivo | Para que serve | Colunas lidas | Sem ele |
|---|---|---|---|
| `classificacoes.xlsx` | Classificação XP e Risco Gênio; Classificação Patrimonial só para trocar o fator da regra | Uma chave (`Ticker B3`, `ISIN` ou `CNPJ da Classe`) e ao menos uma das 3 classificações | Classificação XP e Risco Gênio saem vazias, com um aviso só; a Classificação Patrimonial sai pela regra |
| `base_interna.xlsx` | O que já está cadastrado, para separar novo, atualização, troca de ticker e desativação | Os títulos do layout de cadastro (veja abaixo) | Tudo sai como novo |
| `prestadores.xlsx` | Administradores, gestoras e auditores já cadastrados | `CNPJ` | Pré-cadastros saem como "não verificado" |
| `benchmarks.xlsx` | Índices já cadastrados | `Nome` (ou `Benchmark`, `Índice`) e, opcional, `Sinônimos` separados por `;` | Pré-cadastros saem como "não verificado" |

## classificacoes.xlsx

O modelo sai pronto a cada execução em `saidas/modelo-classificacoes.xlsx`, com todos os ativos e o que já foi lido.
Preencha Classificação XP e Risco Gênio, salve com o nome `classificacoes.xlsx` nesta pasta e rode de novo.
A Classificação Patrimonial já sai pela regra (coluna Fator de risco pela regra no modelo). Preencha só para trocar a de um ativo: o valor da casa vale, e a diferença vira o aviso "Fontes divergem". Os sete fatores e o porquê de cada um estão em [docs/racional-classificacao.md](../docs/racional-classificacao.md).
A linha é achada pelo ticker, depois pelo ISIN, depois pelo CNPJ da classe. O arquivo é só lido, nunca reescrito.

## base_interna.xlsx

É a exportação do sistema de cadastro. O leitor acha a linha de títulos sozinho (até a linha 30) e reconhece:

1. o título que você mapear em `config.toml`, tabela `[interno.base.colunas]` (título na sua exportação → campo do cadastro);
2. a chave do campo (`fundo_cnpj`, `classe_cnpj`, `taxa_global`...; a lista está na aba Dicionário);
3. `Bloco · Título` (ex.: `Classe · CNPJ`);
4. o título sozinho. Títulos repetidos (`CNPJ`, `Status`, `Código Anbima`, `Razão Social`, `Data de Início`) valem na ordem do layout: o primeiro é o do fundo, o segundo o da classe.

A aba `Cadastro completo` de uma planilha gerada aqui já está nesse formato e serve de base enquanto não houver exportação do sistema.
Só as colunas que a base tem são comparadas. Linhas de produto não habilitado ficam fora; linhas sem Tipo de Produto entram na comparação, mas nunca são desativadas por ausência.

## prestadores.xlsx e benchmarks.xlsx

Listas exportadas do sistema. O prestador é comparado pelo CNPJ; o benchmark, pelo nome sem caixa, acento nem pontuação (os sinônimos também contam).
O que não está na lista sai na aba Pré-cadastros como "a cadastrar", com os tickers que dependem dele.
Quando houver API, troque `modo = "arquivo"` por `modo = "api"` em `[interno.prestadores]` e `[interno.benchmarks]` do `config.toml`.

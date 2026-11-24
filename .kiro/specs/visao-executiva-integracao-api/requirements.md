# Requirements Document

## Introduction

Esta especificação cobre a integração completa da tela Visão Executiva (`front-end-next/features/VisaoExecutiva.tsx`) com os dados reais da API Python (FastAPI, `127.0.0.1:8000`). Também cobre os ajustes necessários em `front-end-next/lib/mappers.ts` e `front-end-next/hooks/useDotacoes.ts`.

Hoje a tela exibe dados fixos no código (`KPI_CARDS`, `projetosAtividades`, `tematicas`, listas de órgãos, anos e meses). O estado dos filtros está dentro de `FilterPanel` e `ThematicFilterPanel`, e por isso não alcança as demais seções. Todas as funções de `front-end-next/lib/api.ts` usadas pela tela (`getDotacoesAtuais`, `getSnapshots`, `getVwExecucaoOrgao`, `getDotacoesTree`, `getKpis`) são stubs que devolvem listas vazias. O botão "Exportar Dados" não tem ação.

### Estado verificado do back-end

- Existem `GET /v1/execucao_orgao` (view `vw_execucao_orgao`) e `GET /v1/dotacao_atual` (view `vw_dotacao_atual`). Estas rotas aceitam filtro de igualdade apenas em colunas não numéricas, `limite` de 1 a 1000, `deslocamento`, `incluir_total` e `ordenar_por`. Filtro em coluna inexistente ou numérica retorna HTTP 422.
- Colunas NUMERIC (valores monetários) são serializadas como texto com 2 casas decimais, por exemplo `"1234.50"`.
- Erros são devolvidos como `application/problem+json` (RFC 9457) com os campos `type`, `title`, `status`, `detail`, `instance` e `erros[{loc, msg, type}]`.
- **Os endpoints `GET /v1/dashboard/filtros`, `GET /v1/dashboard/kpis` e `GET /v1/dashboard/dotacoes-arvore` NÃO existem** em nenhuma branch do repositório (`dev`, `main`, `homol`, `producao`, `front-end`, `menu_carga`). O pedido os trata como existentes. O Requirement 12 registra esta dependência e propõe o contrato mínimo que o front-end consome.
- CORS está desabilitado por padrão (`SMDHC_API_CORS_ORIGENS=[]`), e `next.config.ts` não define reescrita de `/api/smdhc`. O front-end precisa de uma forma configurada de alcançar `127.0.0.1:8000`.

### Premissas assumidas (a confirmar na revisão)

1. O back-end passa a expor os três endpoints `/v1/dashboard/*` (Requirement 12). Se a decisão for não alterar o back-end, o Requirement 12 deve ser reescrito para derivar os dados de `/v1/dotacao_atual` e `/v1/execucao_anual`.
2. Os valores iniciais dos filtros são: Órgãos = "Todos", Ano = o maior ano devolvido por `filtros`, Mês = "Todos os meses" e Snapshot = "Mais recente". Os valores fixos atuais (`2024`, `Out`) são removidos.
3. As opções de temática vêm do campo `tematicas` da resposta de `filtros`, e a classificação de temática de cada PA vem da resposta da API. As regras fixas por código de PA em `mappers.ts` (`pautaDe`, `pautaPorNome`) deixam de definir dados exibidos.
4. As funções `getSnapshots` e `getDotacoesAtuais` continuam exportadas por `lib/api.ts` porque `AnaliseTemporal.tsx` e `DotacaoDetalhe.tsx` as importam. Esta especificação não altera o comportamento dessas duas telas.
5. O projeto `front-end-next` não possui executor de testes automatizados em `package.json`. A verificação obrigatória é `npx tsc --noEmit`, `npm run lint` e a verificação funcional manual com a API em execução.

## Glossary

- **Visao_Executiva**: Componente `VisaoExecutiva` em `front-end-next/features/VisaoExecutiva.tsx`, que compõe a tela.
- **Estado_Filtros**: Conjunto de estados `orgaos`, `anos`, `meses`, `snapshot`, `selectedTemas` e `selectedProjetos`, mantido em Visao_Executiva.
- **Painel_Filtros**: Componente `FilterPanel` com as opções de órgão, ano, mês e snapshot.
- **Painel_Tematicas**: Componente `ThematicFilterPanel` com as opções de temática e de Projeto/Atividade.
- **Painel_KPIs**: Componente `KpiPanel`, que contém os cartões de KPI e a Tabela_Orgaos.
- **Cartao_KPI**: Componente `KpiCard`, que mostra um indicador com total e quebra em Atividades, Folha e Emendas.
- **Tabela_Orgaos**: Tabela exibida por "Ver por órgão" com a execução por órgão.
- **Tabela_Dotacoes**: Tabela hierárquica "Dotações Orçamentárias" (PA e, abaixo, Natureza/Rubrica).
- **API_Backend**: API FastAPI do pacote `smdhc_etl`, acessível em `127.0.0.1:8000`.
- **Cliente_API**: Funções de `front-end-next/lib/api.ts` que chamam a API_Backend.
- **Mapper**: Funções de `front-end-next/lib/mappers.ts` que convertem respostas da API_Backend em modelos de exibição.
- **Hook_Dotacoes**: Hook `useDotacoes` em `front-end-next/hooks/useDotacoes.ts`.
- **Exportador_CSV**: Módulo que serializa as linhas da Tabela_Dotacoes em arquivo CSV.
- **Problema_RFC9457**: Corpo de erro `application/problem+json` conforme RFC 9457 (`type`, `title`, `status`, `detail`, `instance`, `erros`).
- **Skeleton**: Marcador visual de carregamento que ocupa o espaço do conteúdo final.
- **Estado_Vazio**: Mensagem exibida quando a requisição termina com sucesso e não retorna registros.
- **PA**: Projeto/Atividade (coluna `pa` e `proj_ativ_descricao`).
- **Natureza_Rubrica**: Nível filho do PA na Tabela_Dotacoes (natureza de despesa ou rubrica).
- **Snapshot**: Data de extração da fonte (`data_extracao_fonte`) que identifica uma versão histórica das dotações.
- **Valor_Monetario**: Valor NUMERIC recebido como texto decimal com 2 casas (por exemplo `"1234.50"`).
- **Filtros_Ativos**: Valores selecionados em Estado_Filtros, convertidos em parâmetros de consulta.

## Requirements

### Requirement 1: Remoção de dados fixos e código morto

**User Story:** Como mantenedor, quero remover os dados fixos e o código morto da tela, para que a Visão Executiva exiba somente dados vindos da API.

#### Acceptance Criteria

1. THE Visao_Executiva SHALL operar sem o array `KPI_CARDS`, sem o array `projetosAtividades` e sem o array `tematicas` no código-fonte.
2. THE Visao_Executiva SHALL operar sem as três chamadas `console.log` iniciadas por `DEBUG 1`, `DEBUG 2` e `DEBUG 3`.
3. IF o componente `ThematicPanel` não possui nenhuma referência de uso no projeto, THEN THE Visao_Executiva SHALL operar sem o componente `ThematicPanel`, sem o tipo `TagStyle` e sem a constante `tagStyles`.
4. THE Visao_Executiva SHALL operar sem as listas fixas de órgãos (`FAASP`, `FMID`, `FUMCAD`, `FUMCAF`, `SMDHC`), de anos e de meses nas opções do Painel_Filtros.
5. THE Visao_Executiva SHALL operar sem valores de exemplo, sem fallback para `data/mock` e sem fallback para os arquivos `data/*.json` em qualquer seção da tela.
6. THE Visao_Executiva SHALL manter importados somente os símbolos que o código usa.

### Requirement 2: Estado dos filtros elevado para Visao_Executiva

**User Story:** Como analista, quero que todos os filtros afetem a tela inteira, para que KPIs, tabela por órgão e dotações reflitam a mesma seleção.

#### Acceptance Criteria

1. THE Visao_Executiva SHALL manter o Estado_Filtros com os seis estados `orgaos`, `anos`, `meses`, `snapshot`, `selectedTemas` e `selectedProjetos`.
2. THE Painel_Filtros SHALL receber os valores e os setters de `orgaos`, `anos`, `meses` e `snapshot` por props e não manter estado próprio para esses valores.
3. THE Painel_Tematicas SHALL receber os valores e os setters de `selectedTemas` e `selectedProjetos` por props e não manter estado próprio para esses valores.
4. WHEN o usuário altera qualquer valor do Estado_Filtros, THE Visao_Executiva SHALL atualizar os parâmetros de consulta de Painel_KPIs, Tabela_Orgaos e Tabela_Dotacoes com os mesmos Filtros_Ativos.
5. WHEN o usuário seleciona a opção "Todos", "Todos os meses" ou "Todas as temáticas", THE Visao_Executiva SHALL omitir o parâmetro correspondente das requisições.
6. WHEN o usuário seleciona todas as opções individuais de um grupo, THE Visao_Executiva SHALL tratar a seleção como "Todos" nesse grupo.
7. WHEN o usuário desmarca a última opção individual de um grupo, THE Visao_Executiva SHALL tratar a seleção como "Todos" nesse grupo.
8. THE Painel_Filtros SHALL exibir no resumo recolhido os valores selecionados em `orgaos`, `anos`, `meses` e `snapshot`.
9. WHEN o usuário altera o Snapshot, THE Visao_Executiva SHALL exibir o indicador "Visão histórica" enquanto o Snapshot selecionado for diferente de "Mais recente".

### Requirement 3: Opções de filtros vindas de GET /v1/dashboard/filtros

**User Story:** Como analista, quero que as opções de filtro reflitam os dados existentes no banco, para que eu só selecione valores que existem.

#### Acceptance Criteria

1. WHEN Visao_Executiva é montada, THE Cliente_API SHALL solicitar `GET /v1/dashboard/filtros` uma vez.
2. WHEN a resposta de `filtros` é recebida, THE Painel_Filtros SHALL exibir as opções de órgão (`sigla_orgao`), ano (`ano_execucao`), mês (`mes_referencia`) e Snapshot exatamente como devolvidas pela API_Backend.
3. WHEN a resposta de `filtros` é recebida, THE Painel_Tematicas SHALL exibir as opções de temática e as opções de PA devolvidas pela API_Backend.
4. THE Painel_Filtros SHALL exibir cada mês pelo nome abreviado em português (`Jan` a `Dez`) a partir do número `mes_referencia` entre 1 e 12.
5. THE Painel_Filtros SHALL exibir as opções de ano em ordem decrescente e os Snapshots do mais recente para o mais antigo.
6. THE Painel_Filtros SHALL exibir cada PA com o código e a descrição devolvidos pela API_Backend, no formato `<pa> · <descricao>`.
7. IF o valor selecionado em Estado_Filtros deixa de existir nas opções recebidas, THEN THE Visao_Executiva SHALL redefinir esse grupo para "Todos".
8. WHILE a requisição de `filtros` está pendente, THE Painel_Filtros SHALL exibir Skeleton no lugar das opções.
9. IF a requisição de `filtros` falha, THEN THE Painel_Filtros SHALL exibir o erro conforme o Requirement 10 e manter os demais painéis exibidos.

### Requirement 4: KPIs vindos de GET /v1/dashboard/kpis

**User Story:** Como gestor, quero ver os indicadores gerais de execução e a quebra por Atividades, Folha e Emendas, para que eu avalie o orçamento sob o recorte escolhido.

#### Acceptance Criteria

1. WHEN o Estado_Filtros muda, THE Cliente_API SHALL solicitar `GET /v1/dashboard/kpis` com os Filtros_Ativos.
2. THE Painel_KPIs SHALL exibir oito Cartao_KPI com os títulos "Orçamento Inicial", "Congelado", "Orçamento Disponível", "Orçamento Atualizado", "Empenhado", "Liquidado", "Pago" e "Saldo de Dotação".
3. THE Cartao_KPI SHALL exibir o total do indicador e os valores de Atividades, Folha e Emendas, todos formatados em BRL no padrão `pt-BR`, com os valores recebidos da API_Backend.
4. THE Cartao_KPI "Congelado" SHALL exibir o "Valor Descongelado" recebido da API_Backend.
5. THE Cartao_KPI "Orçamento Disponível" e "Orçamento Atualizado" SHALL exibir a proporção em relação ao Orçamento Inicial, com uma casa decimal e o sinal `%`.
6. THE Cartao_KPI "Empenhado" SHALL exibir a proporção Empenhado sobre Orçamento Atualizado, com uma casa decimal e o sinal `%`.
7. THE Cartao_KPI "Liquidado" SHALL exibir a proporção Liquidado sobre Empenhado, com uma casa decimal e o sinal `%`.
8. THE Cartao_KPI "Pago" SHALL exibir a proporção Pago sobre Orçamento Atualizado, com uma casa decimal e o sinal `%`.
9. THE Cartao_KPI "Saldo de Dotação" SHALL exibir a proporção sobre o Orçamento Inicial e a proporção sobre o Orçamento Atualizado, cada uma com uma casa decimal e o sinal `%`.
10. IF o denominador de uma proporção é zero, THEN THE Cartao_KPI SHALL exibir o texto `—` no lugar da proporção.
11. WHEN uma nova resposta de `kpis` chega para Filtros_Ativos que já foram substituídos por uma seleção mais recente, THE Visao_Executiva SHALL descartar essa resposta.
12. THE Mapper SHALL converter a resposta de `kpis` no modelo dos oito Cartao_KPI sem alterar o valor numérico de nenhum Valor_Monetario.

### Requirement 5: Tabela "Ver por órgão" vinda de GET /v1/execucao_orgao

**User Story:** Como gestor, quero ver a execução de cada órgão, para que eu compare órgãos no mesmo recorte de filtros.

#### Acceptance Criteria

1. WHEN o usuário aciona "Ver por órgão", THE Cliente_API SHALL solicitar `GET /v1/execucao_orgao` com os filtros de igualdade `ano_execucao`, `mes_referencia` e `sigla_orgao` correspondentes a Filtros_Ativos.
2. THE Tabela_Orgaos SHALL exibir as colunas Ano (`ano_execucao`), Mês (`mes_referencia`), Sigla (`sigla_orgao`), Órgão (`desc_orgao`), Orçado atualizado (`vl_orcado_atualizado`), Empenhado (`vl_empenhado_liquido`), Liquidado (`vl_liquidado`), Pago (`vl_pago_exercicio`) e Saldo de dotação (`vl_saldo_dotacao`).
3. THE Tabela_Orgaos SHALL identificar cada linha pela combinação `ano_execucao`, `mes_referencia` e `sigla_orgao`.
4. WHERE o usuário seleciona mais de um valor em `orgaos`, `anos` ou `meses`, THE Cliente_API SHALL obter as linhas de todos os valores selecionados, pois a API_Backend aceita um único valor por filtro de igualdade.
5. IF a API_Backend informa total de registros maior que o `limite` da página, THEN THE Cliente_API SHALL solicitar as páginas seguintes por `deslocamento` com `limite` igual a 1000 até obter todos os registros.
6. THE Tabela_Orgaos SHALL exibir os meses como nome abreviado em português.
7. WHEN o Estado_Filtros muda enquanto a Tabela_Orgaos está visível, THE Cliente_API SHALL solicitar novamente os dados com os novos Filtros_Ativos.
8. THE Tabela_Orgaos SHALL usar o tipo `VwExecucaoOrgao` com os nomes de campo reais da view, incluindo `ano_execucao`, `mes_referencia`, `vl_empenhado_liquido` e `vl_pago_exercicio`.

### Requirement 6: Tabela hierárquica de dotações vinda de GET /v1/dashboard/dotacoes-arvore

**User Story:** Como gestor, quero ver as dotações agrupadas por PA e detalhadas por Natureza/Rubrica, para que eu identifique onde a execução está acima do esperado.

#### Acceptance Criteria

1. WHEN o Estado_Filtros muda, THE Hook_Dotacoes SHALL solicitar `GET /v1/dashboard/dotacoes-arvore` com os Filtros_Ativos por meio do Cliente_API.
2. THE Hook_Dotacoes SHALL aceitar os Filtros_Ativos como argumento tipado e gerar uma chave de dependência estável que não muda quando os filtros têm o mesmo conteúdo em outra ordem.
3. THE Mapper SHALL converter a resposta de `dotacoes-arvore` em linhas de PA com filhos Natureza_Rubrica.
4. THE Tabela_Dotacoes SHALL exibir, para cada PA e cada Natureza_Rubrica, descrição, código, Orçado Atualizado, Empenhado, % Execução, Saldo Restante e Status.
5. THE Mapper SHALL calcular o % Execução como Empenhado dividido por Orçado Atualizado, arredondado para inteiro.
6. IF o Orçado Atualizado de uma linha é zero, THEN THE Mapper SHALL atribuir 0% de execução a essa linha.
7. WHILE o % Execução de uma linha é maior que 90, THE Tabela_Dotacoes SHALL exibir o Status `danger` para essa linha.
8. WHILE o % Execução de uma linha é maior que 70 e menor ou igual a 90, THE Tabela_Dotacoes SHALL exibir o Status `warn` para essa linha.
9. WHILE o % Execução de uma linha é menor ou igual a 70, THE Tabela_Dotacoes SHALL exibir o Status `ok` para essa linha.
10. THE Mapper SHALL usar o valor de Saldo Restante recebido da API_Backend e não recalcular o saldo no navegador.
11. WHEN a seleção em `selectedTemas` ou `selectedProjetos` muda, THE Tabela_Dotacoes SHALL exibir somente os PAs que correspondem à seleção.
12. THE Mapper SHALL operar sem regras fixas por código de PA ou sigla de órgão para definir temática ou texto exibido.
13. THE Tabela_Dotacoes SHALL manter a expansão dos PAs com Status `danger` abertos por padrão e o controle de expandir e recolher por linha.

### Requirement 7: Exportação de dotações filtradas em CSV

**User Story:** Como analista, quero exportar as dotações que estou vendo, para que eu use os dados em planilhas.

#### Acceptance Criteria

1. WHEN o usuário aciona "Exportar Dados" e a Tabela_Dotacoes contém ao menos uma linha, THE Exportador_CSV SHALL gerar um arquivo CSV com as dotações da Tabela_Dotacoes sob os Filtros_Ativos e iniciar o download no navegador.
2. THE Exportador_CSV SHALL gravar o arquivo em UTF-8 iniciado pelo BOM (bytes `EF BB BF`).
3. THE Exportador_CSV SHALL separar as colunas com o caractere `;` e as linhas com `\r\n`.
4. THE Exportador_CSV SHALL gravar uma linha de cabeçalho com os nomes das colunas seguida de uma linha por PA e uma linha por Natureza_Rubrica.
5. THE Exportador_CSV SHALL incluir em cada linha o nível (PA ou Natureza_Rubrica), o código do PA, o código e a descrição da linha, o Orçado Atualizado, o Empenhado, o % Execução, o Saldo Restante e o Status.
6. THE Exportador_CSV SHALL gravar cada Valor_Monetario com 2 casas decimais, vírgula como separador decimal e sem separador de milhar.
7. WHEN um campo contém `;`, `"`, `\r` ou `\n`, THE Exportador_CSV SHALL envolver o campo em aspas duplas e duplicar cada aspa dupla interna.
8. WHEN um campo de texto começa com `=`, `+`, `-` ou `@`, THE Exportador_CSV SHALL prefixar o campo com o caractere `'` para impedir a interpretação como fórmula em planilhas.
9. THE Exportador_CSV SHALL nomear o arquivo com o prefixo `dotacoes-orcamentarias-` seguido da data local no formato `AAAA-MM-DD` e da extensão `.csv`.
10. WHILE a Tabela_Dotacoes está em carregamento, em erro ou sem linhas, THE Visao_Executiva SHALL manter o botão "Exportar Dados" desabilitado.
11. THE Exportador_CSV SHALL incluir no arquivo as linhas filhas Natureza_Rubrica de todos os PAs, independentemente de o PA estar expandido ou recolhido na tela.
12. FOR ALL conjuntos de linhas válidos, ler o CSV gerado com um leitor de CSV que respeite aspas, remover o prefixo `'` de proteção e comparar com as linhas de origem SHALL produzir conteúdo equivalente (propriedade de round-trip).

### Requirement 8: Estados de carregamento

**User Story:** Como usuário, quero ver indicação de carregamento, para que eu entenda que a tela está buscando dados sem o layout se deslocar.

#### Acceptance Criteria

1. WHILE a requisição de `kpis` está pendente, THE Painel_KPIs SHALL exibir oito Skeleton com as mesmas dimensões dos Cartao_KPI.
2. WHILE a requisição de `execucao_orgao` está pendente, THE Tabela_Orgaos SHALL exibir linhas Skeleton nas nove colunas.
3. WHILE a requisição de `dotacoes-arvore` está pendente, THE Tabela_Dotacoes SHALL exibir linhas Skeleton nas sete colunas.
4. WHILE qualquer requisição da tela está pendente, THE Visao_Executiva SHALL manter `aria-busy` verdadeiro no contêiner da seção correspondente.
5. WHEN o usuário altera o Estado_Filtros, THE Visao_Executiva SHALL exibir os Skeleton das seções afetadas em até 100 ms e remover os valores da seleção anterior.
6. THE Visao_Executiva SHALL manter as dimensões do contêiner de cada seção durante o carregamento, sem deslocar o conteúdo posterior mais que 8 px em relação ao estado carregado.

### Requirement 9: Estado vazio

**User Story:** Como usuário, quero uma mensagem clara quando não há dados para o filtro, para que eu distinga ausência de dados de falha.

#### Acceptance Criteria

1. WHEN a requisição de `kpis` termina com sucesso e todos os totais são zero, THE Painel_KPIs SHALL exibir o Estado_Vazio com o texto "Nenhum valor de execução para os filtros selecionados".
2. WHEN a requisição de `execucao_orgao` termina com sucesso e retorna zero registros, THE Tabela_Orgaos SHALL exibir o Estado_Vazio com o texto "Nenhum órgão encontrado para os filtros selecionados".
3. WHEN a requisição de `dotacoes-arvore` termina com sucesso e retorna zero registros, THE Tabela_Dotacoes SHALL exibir o Estado_Vazio com o texto "Nenhuma dotação encontrada para os filtros selecionados".
4. WHEN o Estado_Vazio é exibido, THE Visao_Executiva SHALL oferecer a ação "Limpar filtros", que redefine o Estado_Filtros para os valores iniciais.
5. THE Estado_Vazio SHALL ocupar uma linha com `colSpan` igual ao número de colunas da tabela correspondente.

### Requirement 10: Exibição de erros RFC 9457

**User Story:** Como usuário, quero ver uma mensagem de erro compreensível quando a API falha, para que eu saiba o que aconteceu sem a tela quebrar.

#### Acceptance Criteria

1. IF a API_Backend responde com status fora da faixa 200 a 299, THEN THE Cliente_API SHALL lançar um `ApiError` que preserva `status`, `title`, `detail`, `instance`, `type` e `erros` do Problema_RFC9457.
2. WHEN a resposta tem `Content-Type` `application/problem+json`, THE Cliente_API SHALL ler o corpo como JSON e extrair os campos do Problema_RFC9457.
3. IF a resposta de erro não tem corpo `application/problem+json`, THEN THE Cliente_API SHALL lançar um `ApiError` com o status HTTP e mensagem genérica em português.
4. IF a requisição falha por rede (API_Backend inacessível), THEN THE Cliente_API SHALL lançar um `ApiError` com a mensagem "Não foi possível conectar à API em 127.0.0.1:8000".
5. WHEN uma seção recebe um erro, THE Visao_Executiva SHALL exibir nessa seção o `title`, o `detail`, o status HTTP e o botão "Tentar novamente".
6. WHERE o Problema_RFC9457 contém `erros`, THE Visao_Executiva SHALL listar cada item com `loc` e `msg`.
7. WHEN o usuário aciona "Tentar novamente", THE Visao_Executiva SHALL repetir somente a requisição da seção com erro.
8. IF uma seção falha, THEN THE Visao_Executiva SHALL manter as demais seções, os filtros e o cabeçalho exibidos e utilizáveis.
9. IF uma seção falha, THEN THE Visao_Executiva SHALL exibir o erro sem substituir os dados por valores de exemplo ou de uma consulta anterior.
10. THE Visao_Executiva SHALL exibir erros sem inserir o corpo da resposta como HTML.
11. WHEN uma requisição é substituída por outra mais recente com Filtros_Ativos diferentes, THE Visao_Executiva SHALL ignorar o erro da requisição substituída.

### Requirement 11: Cliente HTTP e valores monetários

**User Story:** Como desenvolvedor, quero um cliente HTTP único e tipado, para que as chamadas e a conversão de valores sejam consistentes.

#### Acceptance Criteria

1. THE Cliente_API SHALL enviar as requisições da Visao_Executiva à API_Backend em `127.0.0.1:8000` quando nenhuma outra URL base estiver configurada.
2. WHERE a variável `NEXT_PUBLIC_API_URL` está definida, THE Cliente_API SHALL usar o valor dela como URL base.
3. THE Cliente_API SHALL serializar os Filtros_Ativos como parâmetros de consulta, repetindo a chave para cada valor selecionado e omitindo chaves sem valor.
4. THE Cliente_API SHALL codificar os valores dos parâmetros de consulta com `encodeURIComponent` ou `URLSearchParams`.
5. THE Cliente_API SHALL expor funções tipadas para `filtros`, `kpis`, `execucao_orgao` e `dotacoes-arvore`, e cada função SHALL devolver um modelo com tipos TypeScript explícitos, sem `any`.
6. THE Mapper SHALL tratar cada Valor_Monetario recebido como texto decimal e rejeitar texto que não seja um decimal válido com um erro tratado pelo Requirement 10.
7. THE Mapper SHALL calcular somas e proporções sem perder as 2 casas decimais do Valor_Monetario recebido.
8. THE Visao_Executiva SHALL formatar todos os Valor_Monetario em BRL no padrão `pt-BR`, com 2 casas decimais.
9. FOR ALL Valor_Monetario válidos, converter o texto em número, formatar em `pt-BR` e converter de volta SHALL produzir o mesmo valor com 2 casas decimais (propriedade de round-trip).
10. THE Cliente_API SHALL manter exportadas as funções `getSnapshots` e `getDotacoesAtuais` com assinaturas compatíveis com `AnaliseTemporal.tsx` e `DotacaoDetalhe.tsx`.

### Requirement 12: Dependência de back-end — endpoints /v1/dashboard

**User Story:** Como desenvolvedor do front-end, quero que o back-end exponha os endpoints agregados do dashboard, para que a tela consuma dados reais sem calcular agregações no navegador.

#### Acceptance Criteria

1. THE API_Backend SHALL expor `GET /v1/dashboard/filtros`, `GET /v1/dashboard/kpis` e `GET /v1/dashboard/dotacoes-arvore`, somente leitura e protegidos por `obter_operador` como as demais rotas `/v1`.
2. THE API_Backend SHALL aceitar nas rotas `kpis` e `dotacoes-arvore` os parâmetros de consulta repetíveis `sigla_orgao`, `ano_execucao`, `mes_referencia`, `data_extracao_fonte`, `tematica` e `pa`.
3. THE API_Backend SHALL devolver em `filtros` as listas de órgãos (`sigla_orgao`, `desc_orgao`), anos (`ano_execucao`), meses (`mes_referencia`), Snapshots (`data_extracao_fonte`), temáticas e PAs (`pa`, `proj_ativ_descricao`).
4. THE API_Backend SHALL devolver em `kpis` os oito indicadores do Requirement 4, cada um com o total e as quebras Atividades, Folha e Emendas como Valor_Monetario, e o valor descongelado do indicador "Congelado".
5. THE API_Backend SHALL devolver em `dotacoes-arvore` uma lista de PAs com código, descrição, temática, Orçado Atualizado, Empenhado e Saldo, cada PA com a lista de Natureza_Rubrica com os mesmos campos.
6. IF um parâmetro de consulta é inválido, THEN THE API_Backend SHALL responder HTTP 422 com Problema_RFC9457 e itens em `erros`.
7. IF o banco de dados está indisponível, THEN THE API_Backend SHALL responder HTTP 503 com Problema_RFC9457.
8. THE API_Backend SHALL serializar todos os Valor_Monetario das três rotas como texto decimal com 2 casas.
9. WHERE o front-end é servido de uma origem diferente de `127.0.0.1:8000`, THE API_Backend SHALL listar essa origem em `SMDHC_API_CORS_ORIGENS`, ou o front-end SHALL alcançar a API_Backend por reescrita de rota configurada em `next.config.ts`.

### Requirement 13: Critérios de conclusão e verificação

**User Story:** Como revisor, quero critérios objetivos de aceite, para que eu confirme que a integração está concluída.

#### Acceptance Criteria

1. WHEN `npx tsc --noEmit` é executado em `front-end-next`, THE Visao_Executiva SHALL produzir zero erros de compilação nos arquivos `features/VisaoExecutiva.tsx`, `lib/mappers.ts`, `hooks/useDotacoes.ts` e nos demais arquivos alterados.
2. WHEN `npm run lint` é executado em `front-end-next`, THE Visao_Executiva SHALL produzir zero erros de lint nos arquivos alterados.
3. WHEN a API_Backend está em execução em `127.0.0.1:8000`, THE Visao_Executiva SHALL exibir KPIs, Tabela_Orgaos e Tabela_Dotacoes com os mesmos valores devolvidos por chamadas diretas aos endpoints para os mesmos filtros.
4. WHEN a API_Backend está parada, THE Visao_Executiva SHALL exibir o erro do Requirement 10 em cada seção, sem exceção não tratada no console do navegador.
5. WHEN o usuário altera cada filtro (órgão, ano, mês, Snapshot, temática e PA), THE Visao_Executiva SHALL enviar a requisição com o parâmetro correspondente, o que o verificador pode confirmar na aba Rede do navegador.
6. WHEN o usuário aciona "Exportar Dados" com dados carregados, THE Exportador_CSV SHALL gerar um arquivo que abre no Excel com acentos corretos e colunas separadas.
7. THE Visao_Executiva SHALL manter `AnaliseTemporal.tsx` e `DotacaoDetalhe.tsx` compilando sem novos erros de tipo.

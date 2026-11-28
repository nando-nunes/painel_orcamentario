# Requirements Document

## Introduction

Esta funcionalidade (etapa 7 do plano `/home/ubuntu/painel_orcamentario/.agents/tasks/plano-integracao-front-end/plano-revisado.md`) liga a tela Fornecedores (`front-end-next/features/Fornecedores.tsx`, rota `/fornecedores`) a dados reais. O back-end Python (`src/smdhc_etl`) ganha dois endpoints somente leitura no router `/v1/dashboard` das etapas 5 e 6: `GET /v1/dashboard/fornecedores` (credores agregados, tags por elemento de despesa e totais) e `GET /v1/dashboard/fornecedores/{cnpj}` (distribuição por órgão, contratos e empenhos de um CNPJ de 14 dígitos). O front Next 16 troca os dados fixos por chamadas a esses endpoints, pelo caminho `/api/smdhc/*`.

Decisões que valem para todos os requisitos:

- **Fonte dos valores:** somente o cache de empenhos da etapa 6 (`CatalogoProcessos`, carregado de `vw_empenho_atual`, com `linhas_por_processo` e `linhas_sem_processo`). Esta etapa não faz segunda carga. `vw_despesa_credor` fica fora: o elemento de despesa é nulo em todos os anos, os totais divergem dos de `vw_empenho_atual` (2025: R$ 9,98 bi contra R$ 795 mi de empenhado líquido) e a view não identifica o empenho.
- **Nomes:** vêm de `credor_exibicao` do cache, que já passa por `mascarar_nome_credor` (decisão P2 = B, máscara da etapa 2B). `vw_catalogo_credor` não é consultada: a view guarda só a versão ativa de cada credor, sem histórico.
- **Contratos:** vêm de `vw_contrato_atual`, pela coluna `cnpjs_credores`. O campo `status` é nulo nas 4.964 linhas, então a situação sai da vigência.
- **Período padrão:** a tela abre no ano mais recente com empenhos (2026 hoje), com seletor de ano e a opção "Todos os anos". De 2021 a 2025, `cod_elemento` vale `-1` ("Nao Informado") nos 41.570 empenhos; em 2026, os 2.513 empenhos têm 20 elementos reais.
- **Folha de pagamento:** o credor "FOLHA DE PAGAMENTO _ EXECUTIVO" (CNPJ fictício `00000000999962`, segundo maior, R$ 175,4 mi) permanece na lista e nos totais, com o selo "Folha de pagamento". O selo é só apresentação.
- **Pessoa física:** os empenhos sem `cnpj_credor` (29.233, ou 66% das linhas, R$ 96,0 mi de R$ 3,36 bi) formam um único grupo, sem detalhe. Em 2026 são 364 empenhos e R$ 2,5 mi.
- **Premissas adotadas sem confirmação do usuário:** `cod_elemento` aceita valores repetidos na lista, porque a tela atual permite escolher várias tags; a contagem de cada tag é de empenhos; o detalhe do fornecedor aceita só o filtro `ano_empenho`; o selo da folha vale quando o CNPJ ou o nome coincide; o detalhe traz uma tabela de empenhos do fornecedor, com paginação própria; `situacao_vigencia` e `dias_restantes` dos contratos são calculados no back-end; uma busca `q` de 11 dígitos devolve 200 com lista vazia, e não 422.

Valores de referência medidos no banco em 25/11/2026: `vw_empenho_atual` com 44.083 empenhos (3.154 processos reais mais 514 empenhos do processo sentinela `000000000000`), 1.831 CNPJs distintos, todos com 14 dígitos, e maior credor GRANTERRA (R$ 491 mi). Esses números servem de conferência manual; uma carga nova do banco pode alterá-los.

## Glossary

- **API**: Serviço FastAPI somente leitura, acessado pelo navegador em `/api/smdhc/*` por meio de rewrites do Next.
- **Rota_Lista_Fornecedores**: Rota `GET /v1/dashboard/fornecedores`, em `api/rotas/dashboard.py`.
- **Rota_Detalhe_Fornecedor**: Rota `GET /v1/dashboard/fornecedores/{cnpj}`, em `api/rotas/dashboard.py`.
- **Servico_Dashboard**: Implementação `ServicoDashboardPadrao` de `services/dashboard.py`, que obtém o Cache_Empenhos por `_obter_catalogo`.
- **Repositorio_Dashboard**: Módulos de `db/repositorios/dashboard.py`, únicos que contêm SQL do dashboard, sobre as tabelas de `db/schema_api.py`.
- **Cache_Empenhos**: Snapshot `CatalogoProcessos` da etapa 6, em memória, com TTL configurável (`dashboard_cache_ttl_s`) e trava contra recarga concorrente.
- **Linha_Empenho**: Elemento `LinhaEmpenho` do Cache_Empenhos, com `cnpj_credor`, `credor_exibicao` (já mascarado), `cod_elemento`, `desc_elemento`, `cod_orgao`, `desc_orgao`, `desc_politica`, `cod_projeto_atividade`, `ano_empenho` e valores.
- **Regras_Dinheiro**: Funções `empenhado_liquido_da_linha` (empenhado), `liquidado_da_linha` e `pago_da_linha`, em que liquidado e pago somam os restos e valor nulo vale zero.
- **Credor**: Fornecedor identificado por `cnpj_credor` com exatamente 14 dígitos.
- **Grupo_Pessoa_Fisica**: Item único que reúne todas as Linhas_Empenho sem Credor, com `nome` "Pessoa física (CPF protegido)", `cnpj` nulo e `pessoa_fisica` verdadeiro.
- **Item_Fornecedor**: Elemento de `itens` da Rota_Lista_Fornecedores, com `cnpj`, `nome`, `pessoa_fisica`, `folha_pagamento`, `empenhado`, `liquidado`, `pago`, `quantidade_empenhos`, `orgao_principal`, `quantidade_orgaos`, `politica_principal`, `projeto_atividade_principal` e `objeto_principal`.
- **Recorte_Ano**: Conjunto das Linhas_Empenho que atendem ao filtro `ano_empenho`; sem o filtro, todas as Linhas_Empenho.
- **Recorte**: Recorte_Ano restrito pelo filtro `cod_elemento`.
- **Lista_Filtrada**: Conjunto dos Itens_Fornecedor do Recorte que atendem aos filtros `apenas_pagos` e `q`, antes da paginação.
- **Tag_Elemento**: Elemento de `tags`, com `cod_elemento`, `desc_elemento` e `quantidade_empenhos`.
- **Totais_Lista**: Objeto `totais`, com `empenhado`, `liquidado`, `pago`, `quantidade_empenhos` e `quantidade_credores` da Lista_Filtrada inteira.
- **Folha_Executivo**: Credor de CNPJ `00000000999962`, nome "FOLHA DE PAGAMENTO _ EXECUTIVO".
- **Secao_Contratos**: Objeto `contratos` do detalhe, com `disponivel`, `motivo_indisponivel`, `total`, `truncado`, `data_referencia`, `quantidade_suspeitos` e `itens`.
- **Situacao_Vigencia**: Um entre `vigente`, `encerrado` e `sem_data`, calculado a partir de `data_fim_vigencia` e da `data_referencia`.
- **Dias_Restantes**: Número inteiro de dias entre a `data_referencia` e `data_fim_vigencia`; negativo quando o contrato está encerrado e nulo em `sem_data`.
- **Problema_HTTP**: Resposta de erro `application/problem+json` (RFC 9457).
- **CPF_Valido**: Sequência de 11 dígitos com dígito verificador de CPF válido, conforme `utils/lgpd.py`.
- **CPF_Contiguo**: Sequência de exatamente 11 dígitos consecutivos, sem separadores e sem dígito vizinho (`(?<!\d)\d{11}(?!\d)`), com ou sem dígito verificador válido.
- **CPF_Pontuado**: CPF no formato `\d{3}\.\d{3}\.\d{3}-\d{2}`, com ou sem dígito verificador válido, por exemplo o segmento `123.456.789-01` em `/v1/dashboard/fornecedores/123.456.789-01`.
- **Tela_Fornecedores**: Componente `features/Fornecedores.tsx`, servido na rota `/fornecedores`.
- **Hook_Credores**: Módulo `hooks/useCredores.ts`.
- **Cliente_API**: Módulo `lib/api.ts`, que expõe `request` e `ApiError`.
- **Componente_Erro**: Componente `components/ErroApi.tsx`, que exibe `title` e `detail` de um Problema_HTTP.
- **Fornecedor_Ativo**: Primeiro CNPJ da seleção de fornecedores da Tela_Fornecedores, que determina o detalhe exibido.
- **Regras_Comuns**: Seção "Regras comuns" do plano `plano-revisado.md`.
- **Verificacao_Python**: Execução de `.venv/bin/pytest -m "not integracao"`, `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy src tests` e `.venv/bin/lint-imports`.
- **Verificacao_Front**: Execução de `npx tsc --noEmit`, `npm run build` e `npm run lint` em `front-end-next/`.
- **Teste_Manual**: Conferência feita com a API em `127.0.0.1:8000` (`.venv/bin/smdhc-etl api servir`) e o Next em `127.0.0.1:3000` (`npm run build && npm run start -- -p 3000`, em modo de produção) no ar. O modo de desenvolvimento do Next não é usado nesta instância porque trava e corrompe o diretório `.next`.
- **Projeto**: Repositório `/home/ubuntu/painel_orcamentario`, branch `dev`, com o back-end `src/smdhc_etl` e o front-end `front-end-next/`.
- **Executor**: Pessoa ou agente que executa a Verificacao_Python, a Verificacao_Front e o Teste_Manual.
- **Script_Varredura**: Script gravado em `/tmp`, fora do Projeto, que percorre as respostas das duas rotas de fornecedores, conta ocorrências de CPF_Valido e imprime somente contagens.

## Requirements

### Requirement 1: Lista agregada de fornecedores

**User Story:** Como analista, quero ver os credores agregados com empenhado, liquidado e pago reais, para identificar quem concentra a execução da despesa.

#### Acceptance Criteria

1. WHEN a Rota_Lista_Fornecedores recebe parâmetros válidos, THE API SHALL responder 200 com os campos `itens`, `total`, `limite`, `deslocamento`, `tags`, `totais`, `anos_disponiveis` e `catalogo`.
2. THE Servico_Dashboard SHALL devolver um Item_Fornecedor por Credor presente na Lista_Filtrada, agrupando as Linhas_Empenho do Recorte por `cnpj_credor`.
3. THE Servico_Dashboard SHALL calcular `empenhado`, `liquidado` e `pago` de cada Item_Fornecedor como a soma, em `Decimal`, das Regras_Dinheiro sobre as Linhas_Empenho do Item_Fornecedor no Recorte.
4. THE Servico_Dashboard SHALL devolver `quantidade_empenhos` igual ao número de Linhas_Empenho do Item_Fornecedor no Recorte.
5. THE Servico_Dashboard SHALL devolver como `nome` o `credor_exibicao` de maior empenhado líquido do Item_Fornecedor, com empate decidido pelo menor texto.
6. THE Servico_Dashboard SHALL devolver `orgao_principal`, `politica_principal`, `projeto_atividade_principal` e `objeto_principal` do Item_Fornecedor, cada um tirado da Linha_Empenho de maior empenhado líquido, com empate decidido pelo menor código ou texto, e `quantidade_orgaos` com o número de órgãos distintos.
7. THE Servico_Dashboard SHALL ordenar os itens por `empenhado` decrescente, com desempate pelo `nome` sem acento e em minúsculas e depois por `cnpj`.
8. THE Rota_Lista_Fornecedores SHALL aceitar `limite` inteiro de 1 a 100, com padrão 20, e `deslocamento` inteiro maior ou igual a 0, com padrão 0.
9. THE Servico_Dashboard SHALL devolver em `itens` no máximo `limite` Itens_Fornecedor da Lista_Filtrada, a partir do `deslocamento`.
10. THE Servico_Dashboard SHALL devolver em `total` o número de Itens_Fornecedor da Lista_Filtrada inteira, e não apenas o da página.
11. IF `deslocamento` é maior ou igual a `total`, THEN THE API SHALL responder 200 com `itens` vazio e `total` correto.
12. WHILE o Cache_Empenhos está carregado e dentro do TTL, THE API SHALL responder a Rota_Lista_Fornecedores em menos de 1 segundo, medido com a API no ar.

### Requirement 2: Fonte única e regras de dinheiro

**User Story:** Como mantenedor, quero que Fornecedores e Processo SEI leiam o mesmo cache de empenhos, para que os totais coincidam entre as telas e o banco não pague a carga de 8 segundos duas vezes.

#### Acceptance Criteria

1. THE Servico_Dashboard SHALL calcular a Rota_Lista_Fornecedores e a Rota_Detalhe_Fornecedor sobre todas as Linhas_Empenho de `linhas_por_processo` e de `linhas_sem_processo` do Cache_Empenhos.
2. WHEN a Rota_Lista_Fornecedores é chamada depois de uma chamada a `GET /v1/dashboard/processos` dentro do TTL, THE Servico_Dashboard SHALL reutilizar o Cache_Empenhos sem nova consulta a `vw_empenho_atual`.
3. WHEN duas requisições às rotas de fornecedores chegam com o Cache_Empenhos vazio, THE Servico_Dashboard SHALL executar uma única carga de `vw_empenho_atual`.
4. WHEN a Rota_Lista_Fornecedores é chamada sem filtros, THE API SHALL devolver `totais.quantidade_empenhos` igual a `catalogo.total_empenhos` mais `catalogo.empenhos_sem_processo`.
5. WHEN a Rota_Lista_Fornecedores é chamada sem filtros, THE API SHALL devolver `totais.empenhado`, `totais.liquidado` e `totais.pago` iguais às somas das Regras_Dinheiro sobre todas as Linhas_Empenho do Cache_Empenhos.
6. THE API SHALL serializar todo valor monetário das duas rotas como string decimal com 2 casas, por exemplo `"1234.50"`, e `"0.00"` para zero.
7. IF a carga do Cache_Empenhos falha, THEN THE API SHALL responder 503 como Problema_HTTP sem expor a mensagem da exceção nem trecho de SQL.
8. IF o pool de leitura não tem credencial configurada, THEN THE API SHALL responder 503 como Problema_HTTP nas duas rotas de fornecedores.

### Requirement 3: Grupo de pessoa física

**User Story:** Como analista, quero que os empenhos sem CNPJ apareçam como um único grupo protegido, para que os totais fechem sem expor CPF.

#### Acceptance Criteria

1. THE Servico_Dashboard SHALL reunir todas as Linhas_Empenho do Recorte com `cnpj_credor` nulo ou vazio em um único Item_Fornecedor, o Grupo_Pessoa_Fisica.
2. IF uma Linha_Empenho tem `cnpj_credor` preenchido com quantidade de dígitos diferente de 14, THEN THE Servico_Dashboard SHALL incluir a Linha_Empenho no Grupo_Pessoa_Fisica.
3. THE Servico_Dashboard SHALL devolver o Grupo_Pessoa_Fisica com `cnpj` nulo, `nome` igual a "Pessoa física (CPF protegido)" e `pessoa_fisica` verdadeiro.
4. THE Servico_Dashboard SHALL devolver `pessoa_fisica` falso em todo Item_Fornecedor identificado por CNPJ.
5. THE Servico_Dashboard SHALL ordenar, paginar, filtrar e totalizar o Grupo_Pessoa_Fisica pelas mesmas regras dos demais Itens_Fornecedor.
6. WHEN o Recorte não contém Linha_Empenho sem Credor, THE Servico_Dashboard SHALL omitir o Grupo_Pessoa_Fisica de `itens`.

### Requirement 4: Filtros de ano, elemento e pagamento

**User Story:** Como analista, quero filtrar por ano, elemento de despesa e situação de pagamento, para refinar a lista de fornecedores.

#### Acceptance Criteria

1. THE Rota_Lista_Fornecedores SHALL aceitar os parâmetros `q`, `cod_elemento`, `apenas_pagos`, `ano_empenho`, `limite` e `deslocamento`.
2. WHERE `ano_empenho` é informado, THE Servico_Dashboard SHALL restringir o Recorte_Ano às Linhas_Empenho com `ano_empenho` igual ao valor informado.
3. WHILE `ano_empenho` não é informado, THE Servico_Dashboard SHALL calcular a Rota_Lista_Fornecedores sobre todos os anos do Cache_Empenhos.
4. WHERE `cod_elemento` é informado com um ou mais valores, THE Servico_Dashboard SHALL restringir o Recorte às Linhas_Empenho cujo `cod_elemento` é igual a um dos valores.
5. WHERE `apenas_pagos` é verdadeiro, THE Servico_Dashboard SHALL manter na Lista_Filtrada apenas os Itens_Fornecedor com `pago` maior que zero, calculado sobre o Recorte.
6. THE Servico_Dashboard SHALL combinar os filtros `ano_empenho`, `cod_elemento`, `apenas_pagos` e `q` pela conjunção de todos.
7. WHEN os filtros não deixam nenhuma Linha_Empenho, THE API SHALL responder 200 com `itens` vazio, `total` igual a 0 e Totais_Lista com os valores `"0.00"` e contagens 0.
8. IF a requisição contém parâmetro de consulta desconhecido, THEN THE API SHALL responder 422 como Problema_HTTP.
9. IF a requisição repete um parâmetro de consulta diferente de `cod_elemento`, THEN THE API SHALL responder 422 como Problema_HTTP.
10. IF `limite` está fora de 1 a 100, `deslocamento` é negativo, `ano_empenho` está fora de 2000 a 2100 ou `apenas_pagos` não é booleano, THEN THE API SHALL responder 422 como Problema_HTTP.

### Requirement 5: Busca por nome ou CNPJ

**User Story:** Como analista, quero buscar fornecedor por nome ou por CNPJ, para localizar um credor sem percorrer as páginas.

#### Acceptance Criteria

1. WHERE `q` contém ao menos um caractere que não é dígito, ponto, hífen, barra ou espaço, THE Servico_Dashboard SHALL tratar `q` como busca por nome e manter na Lista_Filtrada os Itens_Fornecedor cujo `nome` normalizado contém `q` normalizado por `normalizar_busca` (minúsculas, sem acento, espaços colapsados).
2. WHERE `q` contém somente dígitos, pontos, hífens, barras e espaços, THE Servico_Dashboard SHALL tratar `q` como busca por CNPJ e manter na Lista_Filtrada os Itens_Fornecedor cujo `cnpj` contém a sequência de dígitos de `q`.
3. IF `q` de busca por CNPJ tem exatamente 11 dígitos ou mais de 14 dígitos, THEN THE API SHALL responder 200 com `itens` vazio e `total` igual a 0.
4. IF `q` de busca por nome tem menos de 3 caracteres após a normalização, ou `q` de busca por CNPJ tem menos de 3 dígitos, THEN THE API SHALL responder 422 como Problema_HTTP sem acionar a carga do Cache_Empenhos.
5. IF `q` tem mais de 100 caracteres, THEN THE API SHALL responder 422 como Problema_HTTP.
6. THE Servico_Dashboard SHALL aplicar a busca por nome também ao `nome` do Grupo_Pessoa_Fisica.
7. WHEN `q` é informado, THE Servico_Dashboard SHALL calcular `total` e Totais_Lista somente sobre os Itens_Fornecedor que atendem a `q`.

### Requirement 6: Tags de elemento, anos disponíveis e totais

**User Story:** Como analista, quero tags por elemento de despesa com contagens reais, a lista de anos disponíveis e os totais do recorte, para filtrar a lista e conferir os números.

#### Acceptance Criteria

1. THE Servico_Dashboard SHALL devolver em `tags` uma Tag_Elemento para cada `cod_elemento` presente no Recorte_Ano, com `desc_elemento` e `quantidade_empenhos` igual ao número de Linhas_Empenho do Recorte_Ano com aquele `cod_elemento`.
2. THE Servico_Dashboard SHALL calcular `tags` somente a partir do filtro `ano_empenho`, sem aplicar `q`, `cod_elemento` nem `apenas_pagos`.
3. THE Servico_Dashboard SHALL contar a Linha_Empenho com `cod_elemento` nulo na Tag_Elemento de `cod_elemento` igual a `-1`, de modo que a soma de `quantidade_empenhos` das tags seja igual ao número de Linhas_Empenho do Recorte_Ano.
4. THE Servico_Dashboard SHALL ordenar `tags` por `quantidade_empenhos` decrescente e, em empate, por `cod_elemento` crescente.
5. THE Servico_Dashboard SHALL devolver em cada Tag_Elemento a `desc_elemento` mais frequente do `cod_elemento` no Recorte_Ano, com empate decidido pelo menor texto.
6. THE Servico_Dashboard SHALL devolver em `anos_disponiveis` os valores distintos de `ano_empenho` de todo o Cache_Empenhos, em ordem decrescente, independentes dos filtros.
7. THE Servico_Dashboard SHALL devolver Totais_Lista calculado sobre a Lista_Filtrada inteira, independente de `limite` e `deslocamento`.
8. THE Servico_Dashboard SHALL devolver `totais.quantidade_credores` igual a `total`.
9. THE Servico_Dashboard SHALL devolver em `catalogo` o mesmo bloco de informação do Cache_Empenhos que a etapa 6 devolve em `GET /v1/dashboard/processos`, com `total_processos`, `total_empenhos`, `empenhos_sem_processo`, `carregado_em` e `ttl_s`.

### Requirement 7: Selo da folha de pagamento

**User Story:** Como analista, quero identificar a folha de pagamento na lista, para não confundir esse credor com um fornecedor de serviço.

#### Acceptance Criteria

1. WHEN o `cnpj` de um Item_Fornecedor é igual a `00000000999962`, THE Servico_Dashboard SHALL devolver `folha_pagamento` verdadeiro.
2. WHEN o `nome` de um Item_Fornecedor, normalizado por `normalizar_busca`, começa com "folha de pagamento", THE Servico_Dashboard SHALL devolver `folha_pagamento` verdadeiro.
3. THE Servico_Dashboard SHALL devolver `folha_pagamento` falso nos demais Itens_Fornecedor.
4. THE Servico_Dashboard SHALL manter a Folha_Executivo na lista e em Totais_Lista, com os mesmos valores, a mesma ordem e a mesma contagem que teria sem o selo.
5. THE Rota_Detalhe_Fornecedor SHALL devolver `cabecalho.folha_pagamento` calculado pelas mesmas regras.

### Requirement 8: Detalhe do fornecedor, validação do caminho e resumo

**User Story:** Como analista, quero abrir o detalhe de um fornecedor pelo CNPJ de 14 dígitos, para ver os números dele sem risco de consultar CPF.

#### Acceptance Criteria

1. WHEN a Rota_Detalhe_Fornecedor recebe um `cnpj` com 14 dígitos presente no Cache_Empenhos, THE API SHALL responder 200 com `cabecalho`, `resumo`, `por_orgao`, `contratos`, `empenhos` e `catalogo`.
2. THE Rota_Detalhe_Fornecedor SHALL aceitar no caminho somente `cnpj` que atende a `^[0-9]{14}$`.
3. IF o segmento `cnpj` do caminho é um CPF_Contiguo ou um CPF_Pontuado, THEN THE API SHALL responder 422 como Problema_HTTP sem acionar o Cache_Empenhos nem o banco.
4. IF o segmento `cnpj` do caminho não atende a `^[0-9]{14}$` e a requisição contém exatamente um segmento de caminho depois de `/fornecedores/`, THEN THE API SHALL responder 422 como Problema_HTTP, inclusive para documento com pontuação sem barra ou com letras. IF o `cnpj` informado contém barra (como o CNPJ pontuado `12.345.678/0001-95`), THEN a requisição não casa com nenhuma rota de um único segmento e THE API SHALL responder 404 como Problema_HTTP.
5. IF o segmento `cnpj` do caminho é um CPF_Contiguo ou um CPF_Pontuado, THEN THE API SHALL omitir o documento de `title`, `detail`, `instance` e `erros` do corpo da resposta 422, de modo que o corpo serializado não contenha nenhuma ocorrência de CPF_Contiguo nem de CPF_Pontuado.
6. IF o `cnpj` tem 14 dígitos e não existe em nenhuma Linha_Empenho do Cache_Empenhos, THEN THE API SHALL responder 404 como Problema_HTTP.
7. THE Rota_Detalhe_Fornecedor SHALL aceitar os parâmetros `ano_empenho`, `limite_empenhos` e `deslocamento_empenhos`, e responder 422 como Problema_HTTP a qualquer outro parâmetro de consulta.
8. THE Servico_Dashboard SHALL devolver em `cabecalho` o `cnpj`, o `nome` (regra do requisito 1.5), `folha_pagamento` e `ano_empenho` (nulo quando o filtro não é informado).
9. THE Servico_Dashboard SHALL devolver em `resumo` o `empenhado`, o `liquidado`, o `pago` e a `quantidade_empenhos` do CNPJ, calculados pelas Regras_Dinheiro sobre as Linhas_Empenho do CNPJ no Recorte_Ano.
10. WHEN o mesmo `ano_empenho` é usado na Rota_Lista_Fornecedores e na Rota_Detalhe_Fornecedor, THE API SHALL devolver `resumo` com os mesmos valores do Item_Fornecedor do CNPJ na lista sem os filtros `cod_elemento` e `apenas_pagos`.
11. IF o `cnpj` existe no Cache_Empenhos e não tem Linha_Empenho no `ano_empenho` pedido, THEN THE API SHALL responder 200 com `resumo` zerado, `por_orgao` vazio e `empenhos` vazio.
12. WHEN o segmento `cnpj` do caminho é um CPF_Pontuado, por exemplo `/v1/dashboard/fornecedores/123.456.789-01`, THE API SHALL responder 422 com `Content-Type` `application/problem+json`.

### Requirement 9: Distribuição por órgão e empenhos do fornecedor

**User Story:** Como analista, quero ver como o fornecedor se distribui entre órgãos e consultar os empenhos dele, para entender onde o recurso foi empenhado.

#### Acceptance Criteria

1. THE Servico_Dashboard SHALL devolver em `por_orgao` um elemento por `cod_orgao` das Linhas_Empenho do CNPJ no Recorte_Ano, com `cod_orgao`, `desc_orgao`, `empenhado`, `liquidado`, `pago` e `quantidade_empenhos`.
2. THE Servico_Dashboard SHALL agrupar as Linhas_Empenho sem `cod_orgao` em um único elemento de `por_orgao` com `desc_orgao` igual a "Órgão não informado".
3. THE Servico_Dashboard SHALL ordenar `por_orgao` por `empenhado` decrescente e, em empate, por `cod_orgao` crescente.
4. THE Servico_Dashboard SHALL devolver `por_orgao` de modo que a soma de `empenhado`, `liquidado`, `pago` e `quantidade_empenhos` dos elementos seja igual ao valor correspondente de `resumo`.
5. THE Servico_Dashboard SHALL devolver em `empenhos` os campos `itens`, `total`, `limite` e `deslocamento`, com `total` igual a `resumo.quantidade_empenhos`.
6. THE Servico_Dashboard SHALL devolver em cada item de `empenhos` os campos `ano_empenho`, `cod_empenho`, `data_emissao`, `cod_processo`, `desc_orgao`, `cod_elemento`, `desc_elemento`, `cod_projeto_atividade`, `desc_projeto_atividade`, `objeto`, `empenhado`, `liquidado` e `pago`.
7. THE Servico_Dashboard SHALL ordenar `empenhos` por `data_emissao` decrescente com datas nulas por último e, em empate, por `ano_empenho` e `cod_empenho` decrescentes.
8. THE Rota_Detalhe_Fornecedor SHALL aceitar `limite_empenhos` inteiro de 1 a 500, com padrão 50, e `deslocamento_empenhos` inteiro maior ou igual a 0, com padrão 0.
9. WHERE `ano_empenho` é informado, THE Servico_Dashboard SHALL restringir `resumo`, `por_orgao` e `empenhos` às Linhas_Empenho desse ano.

### Requirement 10: Contratos do fornecedor

**User Story:** Como analista, quero ver os contratos em que o CNPJ aparece, com vigência e valor, para saber quais instrumentos sustentam os empenhos.

#### Acceptance Criteria

1. THE Repositorio_Dashboard SHALL ler de `vw_contrato_atual` os contratos cuja coluna `cnpjs_credores` contém o CNPJ, com o CNPJ enviado como parâmetro de consulta e sem junção com outra view.
2. THE Servico_Dashboard SHALL devolver a Secao_Contratos independente do filtro `ano_empenho`.
3. THE Servico_Dashboard SHALL devolver em cada contrato os campos `nk_contrato`, `numero_original_contrato`, `ano_contrato`, `cod_processo`, `desc_orgao`, `objeto`, `data_assinatura`, `data_inicio_vigencia`, `data_fim_vigencia`, `valor_atual`, `valor_suspeito`, `situacao_vigencia` e `dias_restantes`.
4. THE Servico_Dashboard SHALL calcular `valor_atual` como `valor_principal` mais `valor_aditamentos` mais `valor_reajustes` menos `valor_anulacao`, com valor nulo contado como zero, pela mesma regra da etapa 6.
5. WHEN `valor_atual` é maior que `LIMITE_VALOR_CONTRATO_PLAUSIVEL` (R$ 10 bi), THE Servico_Dashboard SHALL devolver `valor_suspeito` verdadeiro, e a Secao_Contratos SHALL contar esse contrato em `quantidade_suspeitos`.
6. WHEN `data_fim_vigencia` é maior ou igual à `data_referencia`, THE Servico_Dashboard SHALL devolver `situacao_vigencia` igual a `vigente`.
7. WHEN `data_fim_vigencia` é menor que a `data_referencia`, THE Servico_Dashboard SHALL devolver `situacao_vigencia` igual a `encerrado`.
8. WHEN `data_fim_vigencia` é nula, THE Servico_Dashboard SHALL devolver `situacao_vigencia` igual a `sem_data` e `dias_restantes` nulo.
9. WHEN `data_fim_vigencia` não é nula, THE Servico_Dashboard SHALL devolver `dias_restantes` igual ao número de dias entre a `data_referencia` e `data_fim_vigencia`, negativo para contrato encerrado.
10. THE Servico_Dashboard SHALL usar como `data_referencia` a data corrente no fuso `America/Sao_Paulo` e devolvê-la na Secao_Contratos.
11. THE Servico_Dashboard SHALL ordenar os contratos por `data_fim_vigencia` decrescente, com datas nulas por último e, em empate, por `nk_contrato`.
12. THE Servico_Dashboard SHALL devolver na Secao_Contratos no máximo `LIMITE_CONTRATOS_FORNECEDOR` (100) contratos, com `total` igual ao número de contratos do CNPJ e `truncado` verdadeiro quando `total` excede os contratos devolvidos.
13. THE Servico_Dashboard SHALL ignorar a coluna `status` de `vw_contrato_atual` no cálculo de `situacao_vigencia`.
14. THE API SHALL omitir `cnpjs_credores` e `credores_pessoa_juridica` da resposta da Rota_Detalhe_Fornecedor.
15. IF a consulta de contratos falha, THEN THE Servico_Dashboard SHALL devolver a Secao_Contratos com `disponivel` falso, `itens` vazio e `motivo_indisponivel` com texto fixo sem a mensagem da exceção, e manter os demais campos da resposta 200.
16. WHEN o CNPJ não aparece em nenhum contrato, THE Servico_Dashboard SHALL devolver a Secao_Contratos com `disponivel` verdadeiro, `total` igual a 0 e `itens` vazio.

### Requirement 11: Contrato HTTP, LGPD e arquitetura do back-end

**User Story:** Como mantenedor, quero que os endpoints novos sigam as regras comuns do plano, para preservar somente leitura, LGPD e as camadas do código.

#### Acceptance Criteria

1. THE API SHALL expor as duas rotas de fornecedores somente com o método GET no OpenAPI, sem alterar o teste `tests/contrato/test_api.py:192`.
2. THE Rota_Lista_Fornecedores SHALL declarar a dependência `obter_operador`.
3. THE Rota_Detalhe_Fornecedor SHALL declarar a dependência `obter_operador`.
4. THE API SHALL implementar `api/rotas` chamando somente `services`, e SHALL manter todo SQL em `db/repositorios/`, sobre as tabelas de `db/schema_api.py`, com o pool de leitura e sem referência a `dw_smdhc`.
5. WHEN um módulo de `services/` ou de `db/repositorios/` é criado para esta funcionalidade, THE Projeto SHALL listá-lo em `source_modules` do contrato "caminho de leitura sem schema_dw" do `pyproject.toml` e em `PROIBICOES` de `tests/arquitetura/test_camadas.py`.
6. THE Projeto SHALL concluir `.venv/bin/lint-imports` com os 6 contratos do import-linter satisfeitos.
7. THE Servico_Dashboard SHALL devolver `nome` e demais textos vindos do Cache_Empenhos pelo `credor_exibicao` e pelos campos já mascarados na construção do cache, de modo que nenhuma resposta das duas rotas contenha CPF_Valido nesses campos e nenhum nome de MEI termine com os 11 dígitos do titular.
8. THE Servico_Dashboard SHALL devolver `desc_orgao` dos contratos mascarado por `mascarar_texto` e `objeto` dos contratos como a etapa 6 devolve, sem máscara.
9. THE API SHALL responder os erros 404, 422 e 503 das duas rotas como Problema_HTTP e SHALL documentá-los no OpenAPI com o media type `application/problem+json`.
10. THE Projeto SHALL regenerar `front-end-next/schema.openapi.json` a partir de `create_app().openapi()`, serializado com chaves ordenadas (`sort_keys=True`, conforme `front-end-next/README.md`), e `front-end-next/lib/api-types.ts` por `npm run gerar:tipos`, de modo que os dois arquivos contenham as duas rotas novas e coincidam com o OpenAPI da aplicação.
11. THE API SHALL usar o TTL do Cache_Empenhos já configurado em `dashboard_cache_ttl_s`, sem variável de ambiente nova.

### Requirement 12: Testes Python

**User Story:** Como mantenedor, quero testes de contrato como os das etapas 5 e 6, para que uma regressão nos totais, na LGPD ou nas rotas falhe antes de chegar ao painel.

#### Acceptance Criteria

1. THE Projeto SHALL conter testes em `tests/contrato/` para as rotas de fornecedores, em arquivos `test_dashboard_fornecedores*.py`, executáveis sem banco e fora da marca `integracao`.
2. THE Projeto SHALL testar que as duas rotas existem somente com GET no OpenAPI e dependem de `obter_operador`.
3. THE Projeto SHALL testar que todo valor monetário das duas rotas é string com 2 casas decimais.
4. THE Projeto SHALL testar o retorno 422 como Problema_HTTP para parâmetro desconhecido, parâmetro repetido, `limite` e `deslocamento` inválidos, `ano_empenho` inválido, `q` curta e `q` longa.
5. THE Projeto SHALL testar que um CPF_Contiguo e um CPF_Pontuado no caminho da Rota_Detalhe_Fornecedor respondem 422 como Problema_HTTP (`application/problem+json`), que o corpo serializado não contém nenhuma ocorrência de CPF_Contiguo nem de CPF_Pontuado, inclusive em `instance`, e que o Cache_Empenhos não é carregado.
6. THE Projeto SHALL testar que um CNPJ de 14 dígitos ausente do cache responde 404, que um documento com pontuação sem barra ou com letras no segmento `cnpj` responde 422, que um CNPJ pontuado com barra (`12.345.678/0001-95`) responde 404 como Problema_HTTP (`application/problem+json`) sem eco de CPF_Contiguo nem de CPF_Pontuado, e que a falha de carga responde 503 sem vazar a causa.
7. THE Projeto SHALL testar o Grupo_Pessoa_Fisica com `cnpj_credor` nulo, vazio e com tamanho diferente de 14 dígitos, incluindo as Linhas_Empenho de `linhas_sem_processo`.
8. THE Projeto SHALL testar o selo `folha_pagamento` por CNPJ e por nome, e que o selo não altera valores, ordem nem totais.
9. THE Projeto SHALL testar que o nome de um MEI com CPF no fim chega sem os 11 dígitos nas duas rotas.
10. THE Projeto SHALL testar a busca `q` por nome com acento e maiúsculas, por CNPJ com e sem pontuação, e que `q` de 11 dígitos devolve `itens` vazio.
11. THE Projeto SHALL testar que a soma de `quantidade_empenhos` das tags é igual ao número de Linhas_Empenho do Recorte_Ano e que `anos_disponiveis` independe dos filtros.
12. THE Projeto SHALL testar a combinação dos filtros `ano_empenho`, `cod_elemento` repetido, `apenas_pagos` e `q`.
13. THE Projeto SHALL testar `situacao_vigencia`, `dias_restantes`, `valor_atual`, `valor_suspeito`, o teto de contratos e a seção indisponível, com `data_referencia` fixa e repositório falso.
14. THE Projeto SHALL testar que a rota de processos e as rotas de fornecedores compartilham uma única carga do Cache_Empenhos, inclusive sob chamadas concorrentes.
15. THE Projeto SHALL testar que o SQL compilado das consultas novas lê somente views de `api_smdhc`, leva os valores como parâmetros e não referencia `dw_smdhc`.
16. THE Projeto SHALL conter ao menos um teste de propriedade (Hypothesis) que verifica, para conjuntos gerados de Linhas_Empenho e para quaisquer `limite` e `deslocamento`, que a soma de `empenhado`, `liquidado` e `pago` de todas as páginas é igual a Totais_Lista e à soma das Regras_Dinheiro sobre o Recorte.
17. WHEN `consulta_contratos_por_cnpj` e as duas rotas de fornecedores são criadas, THE Projeto SHALL atualizar, em `tests/contrato/test_dashboard_processos_rotas.py`, a verificação que compara as funções `consulta_*` do repositório com as consultas cobertas e, em `tests/contrato/test_dashboard.py`, a lista `_ROTAS`, de modo que os dois testes passem.

### Requirement 13: Remoção dos dados fixos do front

**User Story:** Como analista, quero que a tela Fornecedores mostre só números vindos da API, para não confundir dados fictícios com dados reais.

#### Acceptance Criteria

1. THE Tela_Fornecedores SHALL operar sem as constantes `EXPENSE_TAGS`, `ORGAOS_DONUT`, `ORGAOS_BAR` e `CONTRATOS_DATA`, sem a função `versionsForSupplier` e sem o tipo `CredorVersion`.
2. THE Tela_Fornecedores SHALL operar sem os literais "R$ 109.565.500,95", "R$ 81.139.333,70", "R$ 74.624.133,70", "46 Empenhos", "18 contratos ativos · 9 históricos", "74,5% do total empenhado", "100% da liquidação efetuada", "(964)", "R$ 69,8M", "Total: 5 Registros", "2023 - 2026" e "FAASP Líder".
3. THE Cliente_API SHALL operar sem os stubs `getCredores` e `getFornecedoresDashboard`, e `lib/mappers.ts` SHALL operar sem `buildFornecedores`.
4. THE Tela_Fornecedores SHALL operar sem a função `parseBRL`, e SHALL calcular percentuais de exibição com `paraNumero` de `lib/decimal.ts`.
5. THE Tela_Fornecedores SHALL formatar todo valor monetário com `formatBRL` de `lib/decimal.ts` e SHALL somar nenhum valor monetário no navegador.

### Requirement 14: Cliente HTTP tipado e hooks

**User Story:** Como mantenedor, quero um cliente tipado pelo OpenAPI e hooks no modelo de `useEmpenhos.ts`, para que a tela consuma os endpoints sem formatos improvisados.

#### Acceptance Criteria

1. THE Cliente_API SHALL expor `getFornecedores` e `getFornecedor`, tipadas com os tipos de `lib/api-types.ts`, que chamam por `request` os caminhos `/v1/dashboard/fornecedores` e `/v1/dashboard/fornecedores/{cnpj}`.
2. THE Cliente_API SHALL enviar à API somente requisições com método GET e SHALL operar sem `NEXT_PUBLIC_API_URL`.
3. WHEN `getFornecedor` recebe um CNPJ, THE Cliente_API SHALL remover a pontuação e enviar somente os 14 dígitos.
4. IF o CNPJ recebido por `getFornecedor` não tem 14 dígitos após a remoção da pontuação, THEN THE Cliente_API SHALL rejeitar a chamada sem enviar requisição à API.
5. THE Hook_Credores SHALL expor `useCredores`, que recebe `ano_empenho`, `cod_elemento`, `apenas_pagos`, `q`, `limite` e `deslocamento`, e devolve `UseApiResult` da resposta da lista.
6. WHEN o texto de busca muda, THE Hook_Credores SHALL aguardar 300 ms sem nova alteração antes de enviar `q` à API.
7. IF o texto de busca tem menos de 3 caracteres, ou menos de 3 dígitos quando só tem dígitos e separadores, THEN THE Hook_Credores SHALL consultar a lista sem o parâmetro `q`.
8. THE Hook_Credores SHALL expor `useCredor`, que recebe o CNPJ, o ano e as opções de paginação de empenhos, e devolve `UseApiResult` do detalhe.
9. WHILE o CNPJ de `useCredor` é nulo, THE Hook_Credores SHALL devolver `data` nulo sem enviar requisição.
10. WHEN uma resposta antiga chega depois de uma requisição mais nova do mesmo hook, THE Hook_Credores SHALL descartar a resposta antiga.
11. IF a API responde com Problema_HTTP, THEN THE Hook_Credores SHALL expor o `ApiError` com `title` e `detail` do problema.

### Requirement 15: Lista, ano e paginação na tela

**User Story:** Como analista, quero abrir a tela já com os maiores fornecedores do ano mais recente, paginados, para começar a análise sem aplicar filtro.

#### Acceptance Criteria

1. WHEN a Tela_Fornecedores é aberta, THE Tela_Fornecedores SHALL exibir a lista de Itens_Fornecedor sem exigir filtro ou busca, com 20 itens por página e `deslocamento` 0.
2. WHEN a Tela_Fornecedores é aberta, THE Tela_Fornecedores SHALL selecionar como ano inicial o maior valor de `anos_disponiveis` devolvido pela API.
3. THE Tela_Fornecedores SHALL oferecer um seletor de ano com os valores de `anos_disponiveis` em ordem decrescente e a opção "Todos os anos".
4. WHEN o usuário seleciona "Todos os anos", THE Tela_Fornecedores SHALL consultar a API sem o parâmetro `ano_empenho`.
5. WHEN o usuário altera o ano, as tags selecionadas, `apenas_pagos` ou a busca, THE Tela_Fornecedores SHALL voltar à primeira página com `deslocamento` 0.
6. WHEN o usuário altera o ano ou as tags selecionadas, THE Tela_Fornecedores SHALL limpar a seleção de fornecedores.
7. THE Tela_Fornecedores SHALL exibir o total de fornecedores devolvido pela API e o intervalo de itens da página atual.
8. WHEN o usuário aciona a página seguinte ou anterior, THE Tela_Fornecedores SHALL solicitar à API o `deslocamento` igual ao número da página menos 1 multiplicado por 20.
9. WHILE a página atual é a primeira, THE Tela_Fornecedores SHALL desabilitar a ação de página anterior.
10. WHILE a página atual é a última, THE Tela_Fornecedores SHALL desabilitar a ação de página seguinte.
11. WHILE a lista está sendo carregada, THE Tela_Fornecedores SHALL exibir um indicador de carregamento.
12. IF a chamada à lista falha, THEN THE Tela_Fornecedores SHALL exibir o Componente_Erro com `title` e `detail` do problema.
13. WHEN a API devolve `itens` vazio para os filtros aplicados, THE Tela_Fornecedores SHALL exibir a mensagem "Nenhum fornecedor encontrado".

### Requirement 16: Filtros por elemento, busca e panorama na tela

**User Story:** Como analista, quero filtrar por tags de elemento, por pagamento e por busca, e ver os totais do recorte, para conferir quanto o recorte representa.

#### Acceptance Criteria

1. THE Tela_Fornecedores SHALL exibir uma tag para cada Tag_Elemento de `tags`, com `cod_elemento`, `desc_elemento` e `quantidade_empenhos` devolvidos pela API.
2. THE Tela_Fornecedores SHALL exibir na tag "Todos os tipos" a soma de `quantidade_empenhos` de `tags`.
3. WHEN o usuário seleciona uma ou mais tags, THE Tela_Fornecedores SHALL enviar um `cod_elemento` para cada tag selecionada.
4. WHEN o usuário seleciona todas as tags disponíveis, THE Tela_Fornecedores SHALL tratar a seleção como "Todos os tipos" e consultar a API sem `cod_elemento`.
5. WHEN o usuário marca "Apenas empresas pagas nesta classificação (pago > 0)", THE Tela_Fornecedores SHALL enviar `apenas_pagos` verdadeiro.
6. WHEN todas as tags de `tags` têm `cod_elemento` igual a `-1`, THE Tela_Fornecedores SHALL exibir o aviso "Elemento de despesa não informado pela fonte neste período".
7. WHILE nenhum fornecedor está selecionado, THE Tela_Fornecedores SHALL exibir quatro cartões de panorama com `totais.empenhado`, `totais.liquidado`, `totais.pago` e `totais.quantidade_empenhos` devolvidos pela API.
8. THE Tela_Fornecedores SHALL descrever no panorama o recorte aplicado, com o ano ou "Todos os anos", as tags e a busca.
9. THE Tela_Fornecedores SHALL calcular o percentual de liquidado sobre empenhado e de pago sobre liquidado do panorama com `paraNumero`, e SHALL exibir "—" quando o denominador é zero.
10. THE Tela_Fornecedores SHALL exibir no quarto cartão de panorama `totais.quantidade_empenhos` e `totais.quantidade_credores`.
11. THE Tela_Fornecedores SHALL exibir a data de carga `catalogo.carregado_em` como momento de atualização dos dados.

### Requirement 17: Cartões de fornecedor, selo da folha e pessoa física

**User Story:** Como analista, quero cartões com os dados reais de cada fornecedor, com a folha identificada e a pessoa física protegida, para analisar um ou vários fornecedores sem expor CPF.

#### Acceptance Criteria

1. THE Tela_Fornecedores SHALL exibir cada Item_Fornecedor em um cartão com `orgao_principal`, `nome`, CNPJ formatado, `quantidade_empenhos`, `empenhado`, `liquidado`, `pago`, `politica_principal` e `projeto_atividade_principal`.
2. WHERE `objeto_principal` não é nulo, THE Tela_Fornecedores SHALL exibir `objeto_principal` no cartão do Item_Fornecedor.
3. WHERE `quantidade_orgaos` é maior que 1, THE Tela_Fornecedores SHALL exibir no cartão o número de órgãos adicionais além do `orgao_principal`.
4. THE Tela_Fornecedores SHALL calcular a barra de proporção entre empenhado, liquidado e pago do cartão com `paraNumero`, sem produzir `NaN` quando `empenhado` é "0.00".
5. WHERE `folha_pagamento` é verdadeiro, THE Tela_Fornecedores SHALL exibir o selo "Folha de pagamento" no cartão e no cabeçalho do detalhe do fornecedor.
6. WHERE `pessoa_fisica` é verdadeiro, THE Tela_Fornecedores SHALL exibir o cartão com o título "CPF protegido (LGPD)", sem linha de CNPJ, com `quantidade_empenhos`, `empenhado`, `liquidado` e `pago`.
7. WHERE `pessoa_fisica` é verdadeiro, THE Tela_Fornecedores SHALL omitir os botões "Selecionar" e "Isolar" do cartão e SHALL omitir o item correspondente da lista suspensa de fornecedores.
8. THE Tela_Fornecedores SHALL identificar a seleção de fornecedores pelo CNPJ, e não pela posição na lista.
9. WHEN o usuário aciona "Selecionar" em um cartão, THE Tela_Fornecedores SHALL incluir ou remover o CNPJ da seleção, mantendo os demais selecionados.
10. WHEN o usuário aciona "Isolar" em um cartão, THE Tela_Fornecedores SHALL deixar o CNPJ do cartão como único selecionado.
11. WHEN o usuário troca de página, THE Tela_Fornecedores SHALL manter a seleção e os dados dos fornecedores selecionados.
12. THE Tela_Fornecedores SHALL exibir em "Detalhes selecionados" o `nome`, o `orgao_principal` e a `politica_principal` de cada fornecedor selecionado.
13. THE Tela_Fornecedores SHALL exibir o `nome` de cada Item_Fornecedor exatamente como a API o devolve, sem reconstituir documento de pessoa física.
14. THE Tela_Fornecedores SHALL listar na lista suspensa de fornecedores apenas os Itens_Fornecedor da página atual que não são Grupo_Pessoa_Fisica.

### Requirement 18: Detalhe do fornecedor na tela

**User Story:** Como analista, quero ver a distribuição por órgão, os contratos com dias restantes de vigência e os empenhos do fornecedor selecionado, para entender a relação dele com a prefeitura.

#### Acceptance Criteria

1. WHEN existe Fornecedor_Ativo, THE Tela_Fornecedores SHALL solicitar `getFornecedor` com o CNPJ do Fornecedor_Ativo e o mesmo `ano_empenho` da lista.
2. THE Tela_Fornecedores SHALL exibir no cabeçalho do detalhe o `nome` do Fornecedor_Ativo quando houver mais de um fornecedor selecionado.
3. THE Tela_Fornecedores SHALL desenhar o gráfico de rosca e o gráfico de barras de "Distribuição por Órgão Executante" com os elementos de `por_orgao`, e SHALL exibir no centro da rosca o `resumo.empenhado` formatado por `formatBRL`.
4. THE Tela_Fornecedores SHALL exibir no selo do período o ano selecionado ou "Todos os anos", e no selo de liderança o `desc_orgao` do primeiro elemento de `por_orgao`.
5. THE Tela_Fornecedores SHALL exibir a tabela de contratos com `nk_contrato` ou `numero_original_contrato`, `cod_processo`, `desc_orgao`, `objeto`, valor, vigência, urgência e situação, e o total `contratos.total`.
6. WHERE `valor_suspeito` é verdadeiro, THE Tela_Fornecedores SHALL exibir "Valor inconsistente na fonte" no lugar do valor do contrato.
7. THE Tela_Fornecedores SHALL exibir `data_fim_vigencia` no formato dd/mm/aaaa e o selo de urgência calculado a partir de `dias_restantes` devolvido pela API.
8. WHEN `dias_restantes` é maior que 0, THE Tela_Fornecedores SHALL exibir "Faltam N dias" ("Falta 1 dia" quando N é 1), em vermelho se N é menor ou igual a 30, em âmbar se N é menor ou igual a 60 e em verde se N é maior que 60.
9. WHEN `dias_restantes` é igual a 0, THE Tela_Fornecedores SHALL exibir "Vence hoje".
10. WHEN `situacao_vigencia` é `encerrado`, THE Tela_Fornecedores SHALL exibir "Encerrado há N dias", com N igual ao valor absoluto de `dias_restantes`.
11. WHEN `situacao_vigencia` é `sem_data`, THE Tela_Fornecedores SHALL exibir "Sem data de vigência" no lugar do selo de urgência.
12. THE Tela_Fornecedores SHALL exibir a situação do contrato por `situacao_vigencia`, com os rótulos "Vigente", "Encerrado" e "Sem data".
13. WHEN o usuário aciona a ordenação por valor ou por dias, THE Tela_Fornecedores SHALL reordenar no navegador os contratos recebidos, com contratos sem valor numérico ou sem `dias_restantes` por último.
14. WHEN `contratos.truncado` é verdadeiro, THE Tela_Fornecedores SHALL exibir o aviso com o número de contratos exibidos e o `contratos.total`.
15. WHEN `contratos.disponivel` é falso, THE Tela_Fornecedores SHALL exibir `motivo_indisponivel` na seção de contratos e manter visíveis as demais seções do detalhe.
16. WHEN `contratos.itens` está vazio e `contratos.disponivel` é verdadeiro, THE Tela_Fornecedores SHALL exibir "Nenhum contrato encontrado para este CNPJ".
17. THE Tela_Fornecedores SHALL exibir a tabela de empenhos do Fornecedor_Ativo com paginação por `limite_empenhos` e `deslocamento_empenhos`, e o total `empenhos.total`.
18. WHILE o detalhe está sendo carregado, THE Tela_Fornecedores SHALL exibir um indicador de carregamento na área do detalhe e manter visível a lista.
19. IF a chamada do detalhe falha, THEN THE Tela_Fornecedores SHALL exibir o Componente_Erro na área do detalhe e manter visível a lista.

### Requirement 19: Histórico de versões indisponível

**User Story:** Como analista, quero saber que o histórico de versões do credor não existe nesta fonte, para não esperar um comparativo que o banco não sustenta.

#### Acceptance Criteria

1. WHEN existe Fornecedor_Ativo, THE Tela_Fornecedores SHALL exibir um cartão compacto com o texto "Histórico de versões indisponível".
2. THE Tela_Fornecedores SHALL explicar no cartão que o banco guarda apenas a versão ativa de cada credor.
3. THE Tela_Fornecedores SHALL operar sem a linha do tempo de versões, sem o botão "Ver diferenças", sem o estado `diffVersion` e sem o uso de `ProcessSlideOver`.
4. THE Tela_Fornecedores SHALL exibir o cartão de histórico sem consultar a API.

### Requirement 20: Critério de conclusão

**User Story:** Como mantenedor, quero um critério objetivo de conclusão, para só avançar à etapa 8 com back-end, front e tela verificados.

#### Acceptance Criteria

1. WHEN a Verificacao_Python é executada, THE Projeto SHALL concluir `pytest -m "not integracao"`, `ruff check`, `ruff format --check`, `mypy src tests` e `lint-imports` sem erros.
2. WHEN a Verificacao_Front é executada, THE Projeto SHALL concluir `npx tsc --noEmit` sem erros e `npm run build` com sucesso.
3. WHEN `npm run lint` é executado, THE Projeto SHALL registrar nenhum erro de lint novo nos arquivos alterados, tomando como linha de base 35 erros e 28 avisos de 24/11/2026.
4. WHEN o Teste_Manual é executado com `ano_empenho=2026`, THE API SHALL devolver `limite` 20, 20 tags e, no Grupo_Pessoa_Fisica, 364 empenhos e cerca de R$ 2,5 mi de empenhado.
5. WHEN o Teste_Manual é executado sem `ano_empenho`, THE API SHALL devolver `totais.quantidade_empenhos` igual a 44.083, `totais.quantidade_credores` igual a 1.832 (1.831 CNPJs mais o Grupo_Pessoa_Fisica), a GRANTERRA como primeiro item com cerca de R$ 491 mi e a Folha_Executivo como segundo item, com `folha_pagamento` verdadeiro e cerca de R$ 175,4 mi.
6. WHEN o Teste_Manual solicita `/api/smdhc/v1/dashboard/fornecedores/` seguido de um CPF fictício, na forma CPF_Contiguo e na forma CPF_Pontuado, THE API SHALL responder 422 como Problema_HTTP com corpo sem nenhuma ocorrência de CPF_Contiguo nem de CPF_Pontuado.
7. WHEN o Teste_Manual solicita o detalhe de um CNPJ de 14 dígitos que não consta no cache, THE API SHALL responder 404 como Problema_HTTP.
8. WHEN o Teste_Manual abre `/fornecedores`, THE Tela_Fornecedores SHALL exibir a lista do ano mais recente com 20 cartões por página, sem erro de execução no navegador, e os valores dos cartões de panorama SHALL coincidir com `totais` da resposta da API.
9. WHEN o Teste_Manual percorre a tela, THE Tela_Fornecedores SHALL concluir, sem erro de execução no navegador e com o resultado descrito nos requisitos 15 a 19, a troca de ano, a seleção de tags, a opção "Apenas empresas pagas", a busca por nome, a busca por CNPJ, a busca por 11 dígitos (sem resultados), a paginação, a seleção e o isolamento de fornecedor, o detalhe com gráficos, contratos e empenhos, o cartão "Histórico de versões indisponível" e o cartão de pessoa física sem botões de seleção.
10. WHEN o Executor roda o Script_Varredura sobre as respostas das duas rotas de fornecedores para cada ano de `anos_disponiveis` e para "Todos os anos", THE Script_Varredura SHALL contar 0 ocorrências de CPF_Valido nos nomes e nos textos vindos do Cache_Empenhos.
11. WHILE o Cache_Empenhos está carregado, THE Tela_Fornecedores SHALL exibir o resultado da busca por nome em menos de 1 segundo, medido no Teste_Manual.
12. WHEN o Teste_Manual termina, THE Executor SHALL encerrar somente os processos que ele próprio iniciou e que escutam nas portas 8000 (API) e 3000 (Next), de modo que nenhum processo escute nessas portas, para que o usuário faça a conferência visual no navegador.
13. WHEN o Executor inicia o Teste_Manual, THE Executor SHALL subir a API com `.venv/bin/smdhc-etl api servir` em `127.0.0.1:8000` e o Next, em `front-end-next/`, com `npm run build && npm run start -- -p 3000`, escutando em `127.0.0.1:3000` (o script `start` de `front-end-next/package.json` já fixa `-H 127.0.0.1`).
14. THE Executor SHALL limitar o acesso ao banco real durante o Teste_Manual a consultas somente leitura, feitas por `curl` às rotas da API, pelo Script_Varredura em `/tmp` e por medições de tempo, conforme autorização do usuário.

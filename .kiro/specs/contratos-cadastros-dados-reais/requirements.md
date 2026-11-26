# Requirements Document

## Introduction

Esta funcionalidade integra as telas Contratos (`/contratos`, `features/Contratos.tsx`) e Cadastros (`/admin/cadastros`, `features/Cadastros.tsx`) do front-end Next 16 aos dados reais da API FastAPI, em modo somente leitura e sem back-end novo. A tela Contratos lista os contratos de `GET /v1/contrato_atual` com paginação no servidor, filtros por ano e órgão, busca textual local e eventos de `GET /v1/contrato_evento`. A tela Cadastros mostra as seis views de catálogo em abas, com paginação no servidor e filtro de ano de exercício. Todas as chamadas passam pelo Next em `/api/smdhc/*`, usam `listarView` de `lib/api.ts` e formatam valores monetários com `formatBRL` de `lib/decimal.ts`. Nomes de credor MEI já chegam sem CPF.

## Glossary

- **Tela_Contratos**: Componente `features/Contratos.tsx`, servido na rota `/contratos`.
- **Tela_Cadastros**: Componente `features/Cadastros.tsx`, servido na rota `/admin/cadastros`.
- **API**: Serviço FastAPI somente leitura, acessado pelo navegador em `/api/smdhc/*` por meio de rewrites do Next.
- **Cliente_API**: Módulo `lib/api.ts`, que expõe `listarView`, `request` e `ApiError`.
- **Contrato**: Linha da view `contrato_atual`, identificada por `nk_contrato`.
- **Evento_Contrato**: Linha da view `contrato_evento`, ligada a um Contrato por `nk_contrato`.
- **Pagina_Contratos**: Conjunto de até 100 Contratos devolvido por uma chamada a `/v1/contrato_atual` com `limite=100` e um `deslocamento`.
- **Filtro_Ano**: Filtro de igualdade por `ano_contrato` na Tela_Contratos.
- **Filtro_Orgao**: Filtro de igualdade por `cod_orgao` na Tela_Contratos, exibido com `desc_orgao`.
- **Busca_Local**: Campo de texto da Tela_Contratos que filtra, no navegador, apenas os Contratos da Pagina_Contratos carregada.
- **Selo_Origem**: Etiqueta visual que exibe o valor de `cod_origem_dado` de um Contrato.
- **Aviso_Somente_Leitura**: Texto "Cadastro manual indisponível no protótipo (API somente leitura)".
- **View_Catalogo**: Uma das seis views `catalogo_orgao_unidade`, `catalogo_programatico`, `catalogo_natureza_despesa`, `catalogo_fonte_recurso`, `catalogo_conta_receita` e `catalogo_credor`.
- **Aba_Catalogo**: Aba da Tela_Cadastros que corresponde a uma View_Catalogo.
- **Filtro_Exercicio**: Filtro de igualdade por `ano_exercicio` na Tela_Cadastros, com a opção "Todos".
- **Componente_Erro**: Componente `components/ErroApi.tsx`, que exibe `title` e `detail` de um problema RFC 9457.
- **Valor_Monetario**: Campo `valor_*` de um Contrato, recebido como string decimal ou `null`.

## Requirements

### Requirement 1: Listagem paginada de contratos

**User Story:** Como analista, quero ver a lista real de contratos paginada no servidor, para consultar os 4.964 contratos sem carregar todos de uma vez.

#### Acceptance Criteria

1. WHEN a Tela_Contratos é aberta, THE Tela_Contratos SHALL solicitar a primeira Pagina_Contratos a `/v1/contrato_atual` com `limite=100`, `deslocamento=0` e `incluir_total` ativo.
2. WHEN o usuário aciona a página seguinte ou anterior, THE Tela_Contratos SHALL solicitar à API a Pagina_Contratos correspondente com o `deslocamento` calculado a partir do número da página e de `limite=100`.
3. THE Tela_Contratos SHALL exibir o total de Contratos devolvido pela API e o intervalo de linhas da Pagina_Contratos atual.
4. WHILE uma Pagina_Contratos está sendo carregada, THE Tela_Contratos SHALL exibir um indicador de carregamento.
5. IF a chamada a `/v1/contrato_atual` falha, THEN THE Tela_Contratos SHALL exibir o Componente_Erro com `title` e `detail` do problema recebido.
6. WHEN a API devolve zero Contratos para os filtros aplicados, THE Tela_Contratos SHALL exibir a mensagem "Nenhum contrato encontrado".

### Requirement 2: Filtros de contratos

**User Story:** Como analista, quero filtrar contratos por ano e por órgão, para localizar os contratos de um órgão em um exercício.

#### Acceptance Criteria

1. THE Tela_Contratos SHALL oferecer o Filtro_Ano e o Filtro_Orgao, cada um com a opção "Todos".
2. WHEN o usuário seleciona um valor no Filtro_Ano, THE Tela_Contratos SHALL enviar `ano_contrato` como filtro de igualdade em `/v1/contrato_atual` e solicitar a Pagina_Contratos com `deslocamento=0`.
3. WHEN o usuário seleciona um valor no Filtro_Orgao, THE Tela_Contratos SHALL enviar `cod_orgao` como filtro de igualdade em `/v1/contrato_atual` e solicitar a Pagina_Contratos com `deslocamento=0`.
4. WHERE o Filtro_Ano e o Filtro_Orgao estão ambos selecionados, THE Tela_Contratos SHALL enviar os dois filtros na mesma chamada a `/v1/contrato_atual`.
5. THE Tela_Contratos SHALL exibir `desc_orgao` como rótulo de cada opção do Filtro_Orgao.
6. THE Tela_Contratos SHALL remover o filtro por coordenação e a constante `CONTRATO_COORDENACOES`.

### Requirement 3: Busca local de contratos

**User Story:** Como analista, quero buscar texto na página de contratos já carregada, para achar rapidamente um contrato sem nova chamada à API.

#### Acceptance Criteria

1. WHEN o usuário digita na Busca_Local, THE Tela_Contratos SHALL exibir apenas os Contratos da Pagina_Contratos atual cujo texto contenha o termo digitado, sem diferenciar maiúsculas de minúsculas.
2. THE Tela_Contratos SHALL exibir junto à Busca_Local o aviso de que a busca vale somente para a página atual.
3. WHEN o usuário troca de página ou altera o Filtro_Ano ou o Filtro_Orgao, THE Tela_Contratos SHALL manter o texto digitado na Busca_Local.
4. WHEN uma nova Pagina_Contratos é carregada, THE Tela_Contratos SHALL reaplicar o texto da Busca_Local aos Contratos dessa página.
5. WHILE a Busca_Local contém texto, THE Tela_Contratos SHALL exibir a quantidade de Contratos que correspondem ao termo dentro da Pagina_Contratos atual.
6. THE Tela_Contratos SHALL realizar a Busca_Local sem enviar o termo digitado à API.

### Requirement 4: Campos do contrato

**User Story:** Como analista, quero ver os campos reais de cada contrato, para consultar vigência, processo, objeto, credores e valores.

#### Acceptance Criteria

1. THE Tela_Contratos SHALL exibir, para cada Contrato, os campos `nk_contrato`, `ano_contrato`, `desc_orgao`, `numero_original_contrato`, `cod_processo`, `objeto`, `produto`, `status`, `data_assinatura`, `data_inicio_vigencia`, `data_fim_vigencia`, `cnpjs_credores` e `credores_pessoa_juridica`.
2. THE Tela_Contratos SHALL exibir cada Valor_Monetario formatado por `formatBRL`.
3. IF um campo de um Contrato é `null`, THEN THE Tela_Contratos SHALL exibir "—" no lugar do valor.
4. THE Tela_Contratos SHALL exibir o Selo_Origem com o valor de `cod_origem_dado` de cada Contrato.
5. THE Tela_Contratos SHALL exibir `credores_pessoa_juridica` exatamente como a API o devolve, sem reconstituir documento de pessoa física.
6. THE Tela_Contratos SHALL somar nenhum Valor_Monetario no navegador.

### Requirement 5: Eventos do contrato

**User Story:** Como analista, quero abrir um contrato e ver seus eventos, para acompanhar aditamentos e alterações quando houver dados.

#### Acceptance Criteria

1. WHEN o usuário abre o detalhe de um Contrato, THE Tela_Contratos SHALL solicitar `/v1/contrato_evento` com o filtro de igualdade `nk_contrato` igual ao do Contrato aberto.
2. WHILE os Eventos_Contrato estão sendo carregados, THE Tela_Contratos SHALL exibir um indicador de carregamento na seção de eventos.
3. WHEN a API devolve zero Eventos_Contrato, THE Tela_Contratos SHALL exibir a mensagem "Nenhum evento carregado".
4. WHEN a API devolve um ou mais Eventos_Contrato, THE Tela_Contratos SHALL listar os eventos devolvidos.
5. IF a chamada a `/v1/contrato_evento` falha, THEN THE Tela_Contratos SHALL exibir o Componente_Erro na seção de eventos e manter visíveis os demais dados do Contrato.

### Requirement 6: Contratos somente leitura

**User Story:** Como mantenedor, quero que o protótipo não ofereça escrita de contratos, para respeitar a API somente leitura.

#### Acceptance Criteria

1. THE Tela_Contratos SHALL exibir o botão "Novo contrato" desabilitado junto ao Aviso_Somente_Leitura.
2. THE Tela_Contratos SHALL exibir o botão "Salvar" desabilitado junto ao Aviso_Somente_Leitura.
3. THE Tela_Contratos SHALL ocultar os botões de excluir contrato e de remover aditamento.
4. THE Tela_Contratos SHALL operar sem chamar `createContrato`, `updateContrato` e `deleteContrato`.
5. THE Tela_Contratos SHALL enviar à API somente requisições com método GET.

### Requirement 7: Catálogos em abas

**User Story:** Como analista, quero consultar os catálogos reais em abas, para verificar órgãos, programas, naturezas, fontes, contas de receita e credores.

#### Acceptance Criteria

1. THE Tela_Cadastros SHALL exibir uma Aba_Catalogo para cada uma das seis View_Catalogo.
2. WHEN o usuário seleciona uma Aba_Catalogo, THE Tela_Cadastros SHALL solicitar à API a primeira página da View_Catalogo correspondente com `deslocamento=0`.
3. THE Tela_Cadastros SHALL exibir cada View_Catalogo em modo somente leitura, sem botões de criar, editar ou excluir.
4. THE Tela_Cadastros SHALL remover o estado local fictício de cadastros.
5. WHILE uma página de catálogo está sendo carregada, THE Tela_Cadastros SHALL exibir um indicador de carregamento.
6. IF a chamada a uma View_Catalogo falha, THEN THE Tela_Cadastros SHALL exibir o Componente_Erro na Aba_Catalogo ativa.
7. WHEN a API devolve zero linhas para a View_Catalogo e os filtros aplicados, THE Tela_Cadastros SHALL exibir a mensagem "Nenhum registro encontrado".

### Requirement 8: Paginação dos catálogos

**User Story:** Como analista, quero paginação no servidor nos catálogos, para navegar em views com dezenas de milhares de linhas.

#### Acceptance Criteria

1. THE Tela_Cadastros SHALL solicitar cada página de uma View_Catalogo com `limite` e `deslocamento` e com `incluir_total` ativo.
2. WHEN o usuário aciona a página seguinte ou anterior, THE Tela_Cadastros SHALL solicitar à API a página correspondente, sem carregar linhas de outras páginas.
3. THE Tela_Cadastros SHALL exibir o total de linhas devolvido pela API e o intervalo de linhas da página atual.
4. WHEN o usuário altera o Filtro_Exercicio ou troca de Aba_Catalogo, THE Tela_Cadastros SHALL retornar à primeira página com `deslocamento=0`.
5. WHEN a página atual é a primeira, THE Tela_Cadastros SHALL desabilitar a ação de página anterior.
6. WHEN a página atual é a última, THE Tela_Cadastros SHALL desabilitar a ação de página seguinte.

### Requirement 9: Filtro de exercício dos catálogos

**User Story:** Como analista, quero filtrar os catálogos por ano de exercício, para ver a versão do catálogo de um exercício.

#### Acceptance Criteria

1. WHERE a View_Catalogo ativa possui a coluna `ano_exercicio`, THE Tela_Cadastros SHALL exibir o Filtro_Exercicio.
2. WHILE a Aba_Catalogo ativa corresponde a `catalogo_credor`, THE Tela_Cadastros SHALL ocultar o Filtro_Exercicio.
3. WHEN o usuário abre uma Aba_Catalogo com Filtro_Exercicio, THE Tela_Cadastros SHALL selecionar o ano de exercício mais recente disponível nessa View_Catalogo.
4. THE Tela_Cadastros SHALL oferecer a opção "Todos" no Filtro_Exercicio.
5. WHEN o usuário seleciona um ano no Filtro_Exercicio, THE Tela_Cadastros SHALL enviar `ano_exercicio` como filtro de igualdade à API.
6. WHEN o usuário seleciona "Todos" no Filtro_Exercicio, THE Tela_Cadastros SHALL solicitar a View_Catalogo sem o filtro `ano_exercicio`.

### Requirement 10: Regras comuns do front-end

**User Story:** Como mantenedor, quero que as telas sigam as regras comuns do plano, para manter qualidade, LGPD e o caminho único de chamadas.

#### Acceptance Criteria

1. THE Tela_Contratos SHALL chamar a API somente por meio do Cliente_API em `/api/smdhc/*`.
2. THE Tela_Cadastros SHALL chamar a API somente por meio do Cliente_API em `/api/smdhc/*`.
3. THE Tela_Cadastros SHALL exibir `credor_exibicao` e `cnpj_credor` da View_Catalogo `catalogo_credor` sem exibir CPF.
4. WHEN o código-fonte do front-end é verificado, THE front-end SHALL concluir `npx tsc --noEmit` sem erros.
5. WHEN o build do front-end é executado, THE front-end SHALL concluir `npm run build` com sucesso.
6. WHEN `npm run lint` é executado, THE front-end SHALL registrar nenhum erro de lint novo nos arquivos alterados.

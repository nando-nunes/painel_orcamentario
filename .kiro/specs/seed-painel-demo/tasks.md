# Implementation Plan: Seed de demonstração do painel (`seed-painel-demo`)

## Overview

Este plano constrói, por acréscimo, o único entregável da spec: `scripts/seed_painel_demo.sql`, em SQL puro para PostgreSQL 17 ou superior, com blocos `DO $$ ... $$` em PL/pgSQL permitidos e sem DDL. O script apaga os dados de `dw_smdhc`, recria o catálogo que o clone `--schema-only` não traz e carrega dados sintéticos para as sete rotas do painel, tudo numa única transação e com autoverificação antes do `COMMIT`. A linguagem (SQL e PL/pgSQL) já está definida no design, então não há escolha de linguagem a fazer.

As tarefas seguem a ordem de execução do script (design, "Visão Geral do Fluxo"): travas e `TRUNCATE` (tarefa 1), catálogo (2), dimensões (3), cargas e requisições (4), fatos de dotação e despesa SOF (6), empenhos e amostra (7), contratos, eventos e pontes (8), autoverificação (10), `COMMIT` e integração (11) e revisão estática final com o relatório (12). Cada tarefa acrescenta um trecho que só usa o que as anteriores já criaram: toda chave substituta é resolvida por `SELECT` na chave natural, nunca por inteiro escrito à mão. A tarefa 11.1 fecha o arquivo, e as tarefas 5, 9 e 13 são checkpoints de revisão estática. Referências como "R8.10" apontam o critério 10 do Requirement 8 de `requirements.md`.

**Restrições que valem para todas as tarefas:**

- Criar apenas `scripts/seed_painel_demo.sql`. Não alterar `src/`, `tests/`, `front-end-next/` nem `referencias/` (a DDL só é lida), e não editar `requirements.md` nem `design.md`.
- Não executar o script, nem parte dele, contra nenhum banco (`painel_demo`, banco real ou temporário) e não abrir conexão: nada de `psql`, `pg_dump` ou outro cliente de banco. A revisão é estática, contra `referencias/ddl/dw_smdhc_v5.1.0.sql`: tipos, `NOT NULL`, `CHECK`, chaves estrangeiras, gatilhos, colunas das views de `api_smdhc` e invariante de saldo. Cálculos de apoio (por exemplo dígitos verificadores) podem usar `python3 -c` em linha, em memória, sem criar arquivo.
- Trabalhar na branch `dev`, sem commit e sem push.
- Sem DDL no script: nada de `CREATE`, `ALTER`, `DROP`, `GRANT`, `REVOKE`, `COMMENT`, `VACUUM`, `REINDEX`, `DISABLE TRIGGER` nem `session_replication_role`. Fora de comentários, só `BEGIN`, `COMMIT`, `TRUNCATE`, `INSERT`, `UPDATE`, `SELECT`, `WITH`, `SET LOCAL` e `DO`.
- Todo objeto qualificado com `dw_smdhc.` ou `api_smdhc.`; nada aleatório; datas fixas, exceto `data_fim_vigencia` dos contratos vigentes (`CURRENT_DATE` mais N dias, com N de pelo menos 30).
- Antes de cada `INSERT`, abrir a definição da tabela na DDL (as linhas vêm indicadas em cada tarefa) e listar as colunas `NOT NULL` sem `DEFAULT`. Preencher de forma explícita as colunas de data de negócio que têm `DEFAULT CURRENT_DATE` ou `CURRENT_TIMESTAMP`.

**Testes neste plano.** O design registra que testes de propriedade com iterações aleatórias não se aplicam a um seed determinístico. Por isso as tarefas de teste são a escrita da autoverificação (tarefa 10, bloco `DO` antes do `COMMIT`) e a revisão dela e da lista de comandos de verificação pós-aplicação (tarefas 12.2, 12.3 e 12.6). São opcionais (`*`) apenas duas checagens extras de revisão (12.4 e 12.5).

**Ajustes ao design**, achados ao conferir o DDL e as contas das tabelas do design. Na revisão final da spec, A1 a A6 foram confirmados (contra o DDL, o código do back-end e as contas do design) e incorporados a `requirements.md` e `design.md`, e os três documentos agora concordam entre si; o rótulo (A1 a A6) continua nas tarefas para apontar onde cada ajuste se aplica. A7 segue em aberto e depende de confirmação do usuário. Os ajustes:

- **A1, congelado da Folha.** O design dava `Congelado = 0` às três dotações de Folha (linhas 14 a 16), mas o cartão "congelado" soma `vl_congelado_liquido` (`src/smdhc_etl/services/dashboard.py` L193 a L208) e R8.10, R17.5 e R22.2 exigem soma maior que zero em cada grupo. O design agora grava `congelado` de 24.000, 18.000 e 12.000 nas três, com saldos 376.000, 282.000 e 188.000. O saldo continua derivado por expressão.
- **A2, código da dotação.** As linhas 15 e 16 do design repetiam (Folha, FMEACA, 5114), então `grupo-órgão-PA` não era único. O código passa a ser `grupo-órgão-PA-elemento` em `cod_dotacao_formatado` e em `nk_dotacao` (R8.11 e índice `uq_dotacao_ativa`).
- **A3, credores.** A tabela 3.4 do design tem 21 credores reais (1 Folha, 2 PF e 18 PJ), embora o texto dissesse 22 em alguns pontos; o texto foi corrigido. Vale a tabela e a faixa de 20 a 25 (R10.1). O comentário do `TRUNCATE` do design dizia 41 tabelas, mas a lista já tem as 55 (conferido contra a DDL); o texto também foi corrigido.
- **A4, empenhos por exercício.** Com a especificação de processos da seção 3.5, 2026 recebe de 43 a 51 empenhos (os 7 exemplos somam 21, os processos 8 a 10 somam 6 e os 8 de preenchimento somam de 16 a 24), e 2024 e 2025 ficam com 16 a 22 cada. O "30 por exercício" do design antigo não fechava; o design agora traz as faixas e uma alocação de referência (20 em 2024, 20 em 2025 e 50 em 2026). Vale R12.1: de 80 a 120 no total e pelo menos 20 por exercício, o que pede ao menos 4 processos de preenchimento com 3 empenhos em 2024 e outros 4 em 2025.
- **A5, requisições e fatos.** `chk_requisicao_status_http` exige `http_status` entre 200 e 299 nas requisições `GET` com `status_sof = 'OK'`. `uq_fso_requisicao_registro` exige `ordinal_registro` 1 e 2 nas duas linhas de órgão de uma mesma requisição `despesas`. Nas requisições PAINEL, gravar `anoReferencia` e `mesReferencia` em `parametros`, como o ETL faz, para o gatilho preencher `ano_referencia` e `mes_referencia`. Registrado no design e em R6.7, R6.9 e R9.3.
- **A6, `d_tempo`.** Usar argumentos `TIMESTAMP` em `generate_series`, como o corpo de `popular_d_tempo`, para não depender do fuso da sessão. Registrado no design e em R5.4.
- **A7, privilégios do papel (ponto aberto, a confirmar com o usuário).** Os gatilhos da DDL são `SECURITY INVOKER` e leem `controle_carga`, `etl_requisicao`, `cfg_endpoint` e as dimensões. O script lê dimensões para resolver chaves, faz `UPDATE` em `controle_carga` e a autoverificação lê as views, que chamam `dw_smdhc.exibir_cnpj_publico` e `dw_smdhc.exibir_nome_credor_publico`. A coluna gerada de `etl_requisicao` chama `dw_smdhc.gerar_fingerprint_jsonb`, e `validar_ano_referencias` chama `dw_smdhc.sk_pertence_ao_ano`. A DDL e `sql/bootstrap/002_grants.sql` revogam tudo de `PUBLIC` e só dão `EXECUTE` em `dw_smdhc` ao `service_role`. A premissa "`TRUNCATE` e `INSERT` em `dw_smdhc`, `SELECT` em `api_smdhc`" não cobre `USAGE` nos schemas, `SELECT` em `dw_smdhc`, `UPDATE` em `controle_carga` nem `EXECUTE` nessas quatro funções. O cabeçalho do script lista esses privilégios e o relatório final pede ao usuário que os confirme (sem eles a transação aborta e nada é gravado). A tarefa não decide como o usuário concede os privilégios.

## Tasks

- [x] 1. Esqueleto do script: cabeçalho, transação, travas e limpeza
  - [x] 1.1 Criar o arquivo com cabeçalho, `BEGIN` e travas de banco e de papel
    - Confirmar a branch `dev` (`git rev-parse --abbrev-ref HEAD`) e criar `scripts/seed_painel_demo.sql` em UTF-8 sem BOM, sem metacomandos do `psql` (nenhuma linha iniciada por `\`) e sem credencial, senha, token ou string de conexão.
    - Cabeçalho em comentário, em português: finalidade; DDL de referência `5.1.0`; as duas travas (banco `painel_demo` e papel `demo_admin`); aviso de que o script apaga todos os dados das 55 tabelas de `dw_smdhc`; dependência de `CURRENT_DATE` nas datas de fim de vigência dos contratos vigentes; privilégios exigidos do papel (A7); comando de aplicação `psql -v ON_ERROR_STOP=1 -U demo_admin -d painel_demo -f scripts/seed_painel_demo.sql`.
    - `BEGIN;` como primeiro comando executável. Logo depois, um `DO $$ ... $$` com as duas travas (`current_database() <> 'painel_demo'` e `current_user <> 'demo_admin'`), cada uma com `RAISE EXCEPTION` que informa o valor encontrado e o esperado (design, "Travas de Segurança e Transação Única"). Nenhum `TRUNCATE`, `INSERT` ou `UPDATE` antes desse bloco.
    - Em todo `RAISE` e `format()` do arquivo, o número de `%` tem de igualar o de argumentos: o erro de contagem derruba o bloco ao compilar, mesmo num ramo que nunca executa.
    - _Requirements: 1.1, 1.2, 1.4, 1.6, 1.7, 1.8, 1.9, 1.10, 2.1, 2.2, 2.3, 2.4, 2.5, 3.1, 3.2_

  - [x] 1.2 Acrescentar o `TRUNCATE` único e a conferência de tabelas vazias
    - Um único `TRUNCATE TABLE ... RESTART IDENTITY CASCADE` com as 55 tabelas base de `dw_smdhc`, todas com o prefixo `dw_smdhc.` e nenhuma de outro schema. Usar a lista do bloco de exemplo do design (já tem as 55) e conferi-la contra os `CREATE TABLE dw_smdhc.` da DDL (L70 a L2460).
    - Logo depois, um bloco `DO` que percorre `pg_catalog.pg_tables` do schema `dw_smdhc`, conta as linhas de cada tabela com `EXECUTE format('SELECT count(*) FROM dw_smdhc.%I', ...)` e executa `RAISE EXCEPTION` com o nome da tabela quando alguma tem linhas. Isso cobre também uma tabela que uma versão futura da DDL acrescente e que o `TRUNCATE` não liste. O bloco roda antes do primeiro `INSERT`.
    - `RESTART IDENTITY` faz `id_carga` e `id_requisicao` recomeçarem em 1. Nenhuma tarefa escreve valor em coluna `GENERATED ALWAYS AS IDENTITY`; as referências são por `SELECT` na chave natural, o que dispensa `OVERRIDING SYSTEM VALUE`.
    - _Requirements: 3.3, 3.4, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7_

- [x] 2. Catálogo que o clone `--schema-only` não traz
  - [x] 2.1 Inserir `d_origem_dado` e `cfg_endpoint`
    - Copiar da DDL, sem alterar nada, as 3 linhas de `d_origem_dado` (L76 a L79) e as 31 de `cfg_endpoint` (L102 a L163): mesmos códigos, origens, `base_url`, caminhos, listas de retorno, parâmetros obrigatórios e `paginado`. `ativo` fica no padrão.
    - A `base_url` das linhas SOF_API é o único endereço de servidor permitido no arquivo.
    - Contar as linhas contra a DDL (3 e 31). A seção 14 da DDL (L4812 em diante) faz a mesma conferência e serve de modelo para a tarefa 10.3.
    - _Requirements: 1.10, 5.1, 5.2_

  - [x] 2.2 Inserir os 30 membros desconhecidos e popular `d_tempo`
    - Copiar da seção 9 da DDL (a partir da L2840) os 30 `INSERT` com chave `-1`, um por dimensão, sem alterar o texto: inclui `'Nao Informado'` sem acento e `valido_de TIMESTAMPTZ '1900-01-01 00:00:00+00'` em `d_credor` e `d_dotacao`. As colunas `BY DEFAULT` aceitam o `-1` explícito sem `OVERRIDING SYSTEM VALUE`. Respeitar a ordem pai antes de filho, como na DDL.
    - `d_tempo`: `INSERT INTO dw_smdhc.d_tempo (data) SELECT gs::DATE FROM generate_series(TIMESTAMP '2003-01-01', TIMESTAMP '2100-12-31', INTERVAL '1 day') AS gs ON CONFLICT (data) DO NOTHING`, igual ao corpo de `popular_d_tempo` (L574 a L632) e com argumentos `TIMESTAMP` (A6). Não chamar a função, porque `EXECUTE` nela não é garantido ao `demo_admin`. Só a coluna `data` entra no `INSERT`; as demais são geradas. Resultado esperado: 35.794 linhas, sem lacuna.
    - _Requirements: 3.3, 3.4, 5.3, 5.4, 5.5_

- [x] 3. Dimensões por exercício (2024, 2025 e 2026)
  - [x] 3.1 Estrutura organizacional e classificação orçamentária
    - Inserir nos três exercícios as mesmas linhas de `d_empresa` (1 por exercício, nome fictício sem município real), `d_orgao` (SMFCT `50` e FMEACA `60`, com `sigla_orgao` e `desc_orgao` do design 3.1), `d_unidade` (`01` e `02` por órgão), `d_funcao`, `d_subfuncao`, `d_programa`, `d_fonte_recurso`, `d_tipo_credito_orcamentario` e a cadeia `d_categoria_despesa`, `d_grupo_despesa`, `d_modalidade`, `d_elemento` e `d_natureza_despesa` (9 elementos por exercício, design 3.2). Inserir também as 2 linhas de `d_administracao` (Direta e Fundos; a tabela não tem ano).
    - `cod_cta_desp_sof` de cada natureza é `cod_categoria || cod_grupo || cod_modalidade || cod_elemento`, calculado no `INSERT`. `nk_natureza` é único por exercício, `sk_subelemento = -1` e `sk_item_despesa` fica nulo. `d_subelemento`, `d_item_despesa` e `d_conta_receita` ficam só com o membro `-1`.
    - Resolver cada chave pai por `SELECT` na chave natural (`ano_exercicio` mais `cod_*`). Os gatilhos `trg_*_validar_ano` (L2574 a L2762) exigem filho e pai no mesmo exercício.
    - Conferir contra a DDL (L636 a L919): larguras dos códigos (`cod_orgao`, `cod_unidade` e `cod_funcao` com até 2 dígitos, `cod_subfuncao` até 3, `cod_programa` até 4), `cod_cta_desp_sof ~ '^[0-9]{6,8}$'`, `cod_fonte_recurso ~ '^[0-9]+(\.[0-9]+)*$'` e as chaves únicas.
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 7.8, 7.9, 7.11_

  - [x] 3.2 PAs, políticas e coordenações
    - `d_projeto_atividade`: 18 PAs de 2026 (14 temáticos `5101` a `5114` e 4 de emenda `9101` a `9104`, design 3.3) mais 2 em 2024 e 2 em 2025 (`5201`, `5202`, `5301`, `5302`) com descrição simples. Códigos de 4 dígitos, nunca `2803`, `3002` ou `1220`.
    - Cada uma das 14 Figuras_Exemplo aparece em ao menos uma descrição, e cada descrição de 2026 casa com uma palavra-chave de `pautaPorNome` (`front-end-next/lib/mappers.ts` L15 a L36; a primeira regra que casar decide). As 18 descrições do design foram conferidas na elaboração deste plano: 13 pautas distintas e nenhuma em "Outras". Refazer a conferência se algum texto mudar.
    - `d_politica` (de 3 a 5) e `d_coordenacao` (de 2 a 4), fictícias, com tema de Filosofia e Tecnologia e sem dígitos nos textos. `cod_politica` e `cod_coordenacao` são únicos.
    - `d_emenda` fica só com o membro `-1` (design, "Riscos, Decisões e Alternativas"). Registrar a decisão em comentário.
    - _Requirements: 7.6, 7.10, 7.12, 8.12, 8.13, 11.11, 17.13_

  - [x] 3.3 Credores
    - `d_credor` com os 21 credores da tabela 3.4 do design (A3): o Credor_Folha (`99000019000103`, razão social iniciada por "Folha de Pagamento"), 2 Credor_PF (`00000000001` e `00000000002`, `txt_tipo_natureza = 'F'`, `txt_nome_fantasia` nulo, razão social iniciada por "Pessoa Física Demonstração") e 18 Credor_PJ (as 11 Razoes_Sociais_Exemplo e 7 temáticas).
    - Todos com `versao = 1`, `versao_ativa = TRUE`, `valido_de` fixo, `valido_ate` e `id_carga_fim` nulos (`chk_credor_ativo`, `chk_credor_carga_fim` e gatilho `trg_credor_sem_sobreposicao`, L924 a L966 e L2273 a L2294).
    - Recalcular os dois dígitos verificadores de cada CNPJ (raiz `990000NN` com NN de 01 a 19, ordem `0001`, módulo 11) antes de gravar, à mão ou com `python3 -c` em linha. Os 19 valores da tabela 3.4 e a invalidez dos 2 CPFs contra `cpf_valido` (`src/smdhc_etl/utils/lgpd.py` L66 a L83) já foram conferidos na elaboração deste plano.
    - Conferir `chk_credor_documento` e `chk_credor_tipo_documento`. Nenhum texto tem 11 ou mais dígitos seguidos, e `txt_nome_fantasia` é um apelido curto e sem dígitos.
    - _Requirements: 3.6, 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 11.1, 11.2, 11.3, 11.4, 15.2_

  - [x] 3.4 Dotações (`d_dotacao`) de 2024, 2025 e 2026
    - 20 dotações de 2026 (design, "Dotações de 2026": 13 Atividade, 3 Folha e 4 Emenda, 10 por órgão) mais 2 de 2024 e 2 de 2025, estas sem fato em `f_dotacao_sof_snapshot` (dotação do PAINEL em 2024 ou 2025 faria o ano trocar de fonte).
    - Colunas: `ano_exercicio`, `nk_dotacao`, `cod_dotacao_formatado`, `cod_origem_principal = 'PAINEL'`, `ind_emnd_orcm` (`'S'` nas 4 de emenda, `'N'` nas demais), `sk_emenda = -1`, `proj_ativ_descricao` igual à descrição do PA, `sk_administracao` (Direta para SMFCT e Fundos para FMEACA) e todas as chaves dimensionais do próprio exercício, diferentes de `-1`. As colunas `*_origem` ficam no padrão. A natureza decide o `cod_grupo`: elementos `11` e `13` nas de Folha, e PA iniciado por `9` só nas de emenda.
    - `cod_dotacao_formatado` e `nk_dotacao` seguem `grupo-órgão-PA-elemento` (A2). `cod_idt_dota_sof` fica nulo.
    - `versao = 1`, `versao_ativa = TRUE`, `valido_de` fixo, `valido_ate` e `id_carga_fim` nulos. Gatilhos `trg_dotacao_validar_ano` (L2740) e `trg_dotacao_sem_sobreposicao` (L2296 a L2319); tabela em L1001 a L1187.
    - _Requirements: 3.6, 7.3, 8.1, 8.2, 8.3, 8.4, 8.5, 8.11, 8.12, 12.13, 15.2_

- [x] 4. Cargas e requisições sintéticas
  - [x] 4.1 Inserir as 2 cargas e as requisições, com o `UPDATE` de `qtd_requisicoes`
    - `controle_carga` (L164 a L205): 2 linhas, `SEED-PAINEL-DEMO-PAINEL-20261201` (PAINEL) e `SEED-PAINEL-DEMO-SOFAPI-20261201` (SOF_API), `status = 'SUCESSO'`, `iniciado_em` e `finalizado_em` fixos de 2026-12-01 no fuso `America/Sao_Paulo`, `mensagem_erro` nula e `qtd_requisicoes = 0` provisório. Sem carga CADASTRO. `id_carga` nunca é escrito: as tarefas seguintes o obtêm por `SELECT` pela origem.
    - `etl_requisicao` (L206 a L271; cerca de 20 linhas, design "Metadados de Carga e Requisições"). PAINEL, com `metodo = 'FILE'` e sem `http_status`: `PAINEL_DOTACOES` (1) e `PAINEL_RESERVAS` (1). SOF_API, com `metodo = 'GET'`: `despesas` (6, anos 2024 e 2025 nos meses 6, 9 e 12), `empenhos` (3, em 12/2024, 12/2025 e 11/2026), `liquidacoes` (1 por empenho com liquidação), `compromissosPagar` (1, `anoEmpenho` 2026) e `contratos` (1 por `ano_contrato` usado).
    - Todas com `status_sof = 'OK'`, `finalidade = 'PUBLICACAO'` e `iniciado_em` e `finalizado_em` fixos. Nas `GET`, `http_status = 200` (A5). `qtd_registros` é o número de linhas de fato que a requisição cobre.
    - `parametros`: objeto JSON só com as chaves de `parametros_obrigatorios` do endpoint (conferir em L102 a L163), valores string não vazios, sem `numPagina` nem `token`; em `PAINEL_DOTACOES` e `PAINEL_RESERVAS`, incluir também `anoReferencia` e `mesReferencia` (2026 e 11) (A5). Deixar `ano_referencia` e `mes_referencia` fora do `INSERT`: o gatilho `validar_origem_requisicao` (L273 a L424) os preenche. `hash_parametros = encode(sha512(convert_to(parametros::TEXT, 'UTF8')), 'hex')`, o que dá 128 hexadecimais minúsculos. `uq_requisicao_publicacao_escopo` torna única cada combinação de carga, endpoint e parâmetros.
    - Fixar aqui, em `VALUES` comentados, as listas que as tarefas 7.3 e 8.2 reutilizam. Liquidações: 5 empenhos de 2026 escolhidos entre os de `cod_empenho` 1 a 9, que são os dos processos 1, 2 e 3 pela regra de numeração da tarefa 7.1 (design 3.8). Anos de contrato: 2024, 2025 e 2026 (design 3.7).
    - Depois do último `INSERT` de requisição, `UPDATE dw_smdhc.controle_carga SET qtd_requisicoes = (SELECT count(*) FROM dw_smdhc.etl_requisicao ...)` por `id_carga`. `erro_registro_carga` e `stg_raw_json` ficam sem linhas.
    - _Requirements: 3.4, 3.5, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.9, 6.10, 6.11, 15.2, 15.8_

- [x] 5. Checkpoint - Revisão estática do catálogo, das dimensões e das cargas
  - Garantir que a revisão estática passa, sem executar o script nem abrir conexão, e perguntar ao usuário se surgirem dúvidas.
  - Reler o arquivo até aqui contra a DDL (L70 a L271 e L636 a L1187): tipos, `NOT NULL`, `CHECK`, chaves únicas, chaves estrangeiras e gatilhos de ano. Cada `INSERT` só pode referenciar chaves de tabelas já populadas acima dele.
  - Contar as linhas por tabela a partir do texto do script: `d_origem_dado` 3, `cfg_endpoint` 31, membros `-1` 30, `d_tempo` 35.794, `d_empresa` 3, `d_orgao` 6, `d_unidade` 12, `d_elemento` 27, `d_natureza_despesa` 27, `d_projeto_atividade` 22, `d_credor` 21, `d_dotacao` 24, `controle_carga` 2 e `etl_requisicao` cerca de 20 (todas as contagens sem os membros `-1`). Comparar com a tabela "Data Models" do design, que já traz esses números depois do ajuste A3, e anotar qualquer diferença.
  - Conferir à mão as invariantes já fechadas: `nk_dotacao` e `cod_dotacao_formatado` únicos (A2), os 19 CNPJs e os 2 CPFs, 18 descrições de PA sem "Outras".
  - _Requirements: 1.5, 3.3, 5.1, 5.2, 5.3, 5.4, 6.1, 7.1, 7.6, 10.1, 25.3_

- [x] 6. Fatos de dotação e de despesa SOF
  - [x] 6.1 `f_dotacao_sof_snapshot`: Competencia_2026 com saldo derivado por construção
    - `INSERT ... SELECT` sobre um `VALUES` com 6 literais independentes por dotação (orçado do ano, congelado, reservado líquido, empenhado líquido, liquidado e pago), no padrão do design ("Dotações de 2026"). Todas as outras colunas financeiras são expressões desses seis: suplementado, créditos, reduzido, bloqueado e cancelado valem 0; `vl_orcado_atualizado = vl_orcado_ano`; `vl_congelado_liquido = vl_congelado`; `vl_descongelado = atualizado - congelado`; `vl_disponivel = atualizado - congelado_liquido`; `vl_total_empenhado_bruto = vl_empenhado_liquido`; `vl_saldo_dotacao = vl_disponivel - vl_empenhado_liquido - vl_reservado_liquido`, nunca um literal.
    - A tabela do design já traz o ajuste A1 nas dotações de Folha (congelado de 24.000, 18.000 e 12.000). Os 20 saldos dela foram recalculados na revisão final da spec e fecham com a expressão acima.
    - Preencher com valor não nulo as 19 colunas de R8.9 (`0.00` quando não houver valor). Carga PAINEL e requisição `PAINEL_DOTACOES` resolvidas por `SELECT`, `cod_origem_dado = 'PAINEL'`, `ano_exercicio = ano_execucao = 2026`, `mes_referencia = 11`, `data_competencia = DATE '2026-11-01'`, `data_inicial = 2026-11-01`, `data_final = 2026-11-30`, `data_extracao_fonte = 2026-12-01`, `extraido_em` fixo e `hash_registro` por `encode(sha512(...), 'hex')`. `sk_coordenacao` e `sk_politica` diferentes de `-1`.
    - Conferir `uq_fds_snapshot`, `chk_fds_competencia`, o gatilho `trg_fds_contexto` (endpoint `PAINEL_DOTACOES`) e a tabela em L1465 a L1542.
    - _Requirements: 3.5, 6.8, 8.6, 8.7, 8.8, 8.9, 8.10, 8.11, 15.2, 15.5, 15.6, 15.7, 20.6_

  - [x] 6.2 `f_despesa_sof_snapshot`: 2024 e 2025, meses 6, 9 e 12
    - 12 linhas, 1 por (órgão, ano, mês), com os valores da tabela do design ("Despesa SOF de 2024 e 2025"). Derivar por expressão `val_orcado_atualizado = inicial + suplementado - reduzido`, `val_descongelado = val_disponivel = atualizado - congelado`, `val_reservado_liquido = reservado - cancelado_reserva` e `val_empenhado_liquido = empenhado - anulado_empenho`, com `val_reduzido`, `val_cancelado_reserva`, `val_anulado_empenho` e `val_pago_restos` iguais a 0.
    - Preencher só `sk_empresa` e `sk_orgao` nas chaves dimensionais (as demais ficam nulas), para nunca haver duas linhas do mesmo órgão e mês em níveis de detalhe diferentes. `ordinal_registro` 1 e 2 para os dois órgãos que dividem a requisição (A5).
    - `hash_filtros` é o `hash_parametros` relido da requisição `despesas` do mesmo ano e mês (gatilho `trg_fso_hash_filtros`, L2763 a L2782), nunca recalculado. `cod_origem_dado = 'SOF_API'`, `data_competencia` no dia 1, `extraido_em` fixo e `hash_registro`. Nenhuma linha de 2026. Tabela em L1635 a L1729.
    - _Requirements: 6.8, 6.9, 9.1, 9.2, 9.3, 9.4, 9.5, 9.6, 9.7, 15.5_

- [x] 7. Processos SEI, empenhos e amostra de 2026
  - [x] 7.1 `d_empenho` a partir da especificação de processos
    - Tabela de especificação em `VALUES` (design 3.5) com os 30 Processo_SEI: os 7 Processos_Exemplo só em 2026, 3 multianuais e 20 de preenchimento. `cod_processo` de 16 dígitos sem pontuação, nunca a sentinela `000000000000`, com as posições 5 a 8 iguais ao `ano_sei` e menores ou iguais ao menor `ano_empenho` do processo. Expandir com `unnest` e `generate_series` em empenhos.
    - Os 7 Processos_Exemplo têm 3 empenhos cada, todos em 2026 (design 3.5). `cod_empenho` é sequencial por exercício, na ordem (`seq` do processo, ordinal), então em 2026 os processos 1, 2 e 3 ficam com os empenhos 1 a 3, 4 a 6 e 7 a 9. Fixar as quantidades dos demais processos de modo que o total fique entre 80 e 120, cada exercício tenha 20 ou mais (A4) e ao menos 3 processos tenham empenhos em 2 exercícios ou mais. Pelo design 3.5, em 2024 e em 2025 pelo menos 4 dos 6 processos de preenchimento precisam de 3 empenhos para chegar a 20, e a alocação de referência é 20, 20 e 50 (total 90). Documentar a numeração em comentário.
    - `objeto` em português pelo modelo do design 3.6, com o número SEI só no formato pontuado `NNNN.NNNN/NNNNNNN-N` e a Figura ou Conceito do processo. Cada um dos 9 Conceitos_Exemplo aparece em ao menos um `objeto`, e cada Processo_Exemplo tem ao menos um `objeto` que cita a figura ou o termo da tabela de Processos_Exemplo. Nenhuma sequência de 11 ou mais dígitos.
    - `nk_empenho` único, `sk_empresa` do exercício, `data_emissao` dentro do `ano_empenho` e não depois do fim do mês da competência (2024-12-31, 2025-12-31 e 2026-11-30), `cod_idt_empenho_sof` e `id_carga_*` nulos. Conferir `uq_empenho_natural`, `trg_empenho_validar_ano` e a tabela em L1283 a L1340.
    - _Requirements: 11.4, 11.6, 11.10, 11.11, 12.1, 12.3, 12.4, 12.5, 12.6, 12.7, 12.8, 15.9_

  - [x] 7.2 `f_empenho_snapshot_mensal`: credor, dotação, natureza, política e valores
    - 1 linha por empenho, ligada a `d_empenho` por (`ano_empenho`, `cod_empenho`) e a uma especificação por empenho em `VALUES` (credor, dotação, elemento e valores). Competências 12/2024, 12/2025 e 11/2026 (`data_competencia` no dia 1), carga e requisição `empenhos` do ano e mês, `cod_origem_dado = 'SOF_API'`, `hash_registro` e `extraido_em` fixo. Tabela em L1826 a L1929.
    - Órgão, unidade, função, subfunção, programa, PA e fonte do fato vêm da dotação ligada, que é sempre do próprio ano. Em particular, o empenho de emenda leva o PA `91xx`, porque `vw_empenho_atual.cod_projeto_atividade` vem do fato e R20.2 exige PA iniciado por `9`. A natureza vem da especificação: elemento diferente de `-1`, ao menos 6 elementos distintos por exercício e grupo `1` nos empenhos do Credor_Folha. `sk_politica` e `sk_coordenacao` diferentes de `-1`; `sk_emenda = -1`.
    - Credores por índice determinístico sobre os Credor_PJ, com regra explícita para o Credor_Folha (ao menos 2 empenhos em dotações de Folha de 2026) e para os 2 Credor_PF (ao menos 2 empenhos cada). Todo Credor_PJ tem ao menos 1 empenho. Pelo menos 4 empenhos de 2026 ficam em ao menos 2 dotações de emenda, e nenhum empenho de 2024 ou 2025 fica em dotação de emenda.
    - Valores: 5 empenhos modelo que cobrem `anulado`, `empenhado`, `liquidado`, `pago_parcial` e `pago` (tabela do design 3.6) e os demais entre R$ 5.000 e R$ 60.000. `val_total_empenhado`, `val_anulado_empenho`, `val_liquidado` e `val_pago_exercicio` sempre preenchidos, com `val_anulado_empenho` entre 0 e o total, `val_empenhado_liquido = total - anulado`, `0 <= pago <= liquidado <= líquido` e restos nulos ou 0.
    - Dimensionar começando pelas dotações de emenda, que são as menores: por dotação de 2026, as somas de empenhado líquido, liquidado e pago dos empenhos ligados não passam dos valores da dotação (R12.16). Somar à mão que, em cada exercício, 10 ou mais credores têm empenhado, liquidado e pago maiores que zero (R19.4 e R22.5) e que, em 2026, o Credor_Folha e o grupo dos 2 PF ficam entre os 10 maiores por empenhado (R22.6).
    - Conferir `uq_fem_snapshot`, `chk_fem_competencia` e os gatilhos `trg_fem_validar_ano` (L2754) e `trg_fem_contexto` (L2803).
    - _Requirements: 6.8, 12.2, 12.9, 12.10, 12.11, 12.12, 12.13, 12.14, 12.15, 12.16, 15.5, 15.9, 19.4, 19.5, 19.7, 20.2, 22.5, 22.6_

  - [x] 7.3 Amostra de 2026: reservas, liquidações e compromissos a pagar
    - Reservas: `d_reserva` (6, duas para cada um dos processos 1, 2 e 3; `nk_reserva` e (`ano_reserva`, `cod_reserva_sof` maior que 0) únicos; `cod_processo` de um Processo_SEI do seed; `historico_reserva` em português) e `f_reserva_snapshot` na Competencia_2026 única, carga PAINEL, requisição `PAINEL_RESERVAS`, `sk_dotacao` de 2026 e demais chaves do exercício. `vl_transferido_reserva = 0.00` e `vl_saldo_reserva = vl_reservado - vl_cancelado_reserva - vl_empenhado` por expressão, sempre maior ou igual a zero. Tabelas em L1250 a L1282 e L1545 a L1634.
    - Liquidações: `f_liquidacao` (8) sobre os empenhos fixados na tarefa 4.1, com `sk_credor` igual ao do empenho, `cod_liquidacao`, `ano_liquidacao` e `ordinal_registro` coerentes com `uq_liquidacao_natural`, `vl_liquido` maior que zero, `data_movimento` entre a emissão do empenho e 2026-12-01 (data existente em `d_tempo`), requisição `liquidacoes` do próprio empenho e `cod_processo_liquidacao` nulo (a `vw_liquidacao` usa o do empenho). A soma de `vl_liquido` por empenho não passa do liquidado total dele; se passar, ajustar os valores da tarefa 7.2. Tabela em L1930 a L2015.
    - Compromissos: `d_compromisso_pagar` (6, com `nk_compromisso` único, `sk_empenho`, `sk_credor`, `sk_empresa`, `sk_orgao` e `sk_unidade` do empenho e do exercício, `processo_empenho` igual ao `cod_processo` do empenho e `data_vencimento` não anterior a `data_emissao`) e `f_compromisso_pagar_snapshot` com `val_documento`, `val_cancelado` e `val_pago` não nulos, `val_em_aberto` maior ou igual a zero, carga SOF_API, requisição `compromissosPagar` e `ordinal_registro` 1. Tabelas em L1407 a L1464 e L2016 a L2047.
    - Os processos 1, 2 e 3 ficam com reservas, liquidações e compromissos em 2026, e a tarefa 8 lhes dá contratos: são os 3 processos do R14.7.
    - _Requirements: 6.8, 14.1, 14.2, 14.3, 14.4, 14.5, 14.6, 14.7, 15.5, 15.9_

- [x] 8. Contratos, eventos e pontes
  - [x] 8.1 Tipos, categorias e origens de contrato, e `d_contrato`
    - `d_tipo_contrato` (3), `d_categoria_contrato` (2) e `d_origem_contrato` (2), fictícios e diferentes de `-1`.
    - `d_contrato` (design 3.7): 18 contratos, 11 vigentes e 7 encerrados, cada um num Processo_SEI distinto, com os processos 1, 2 e 3 entre eles e `ano_contrato` 2026 nesses três. Campos: `nk_contrato` único, `cod_origem_principal = 'SOF_API'`, `ano_contrato` igual ao ano de `data_assinatura` (aparecem 2024, 2025 e 2026), `sk_empresa` e `sk_orgao` do exercício do contrato (`trg_contrato_validar_ano`), ao menos 3 contratos por órgão, `numero_original_contrato`, `objeto` distinto em cada contrato e com Figura ou Conceito, `status` `Vigente` ou `Encerrado`. Tabela em L1341 a L1406.
    - Datas: `data_assinatura <= data_inicio_vigencia <= data_fim_vigencia`. Nos vigentes, `data_fim_vigencia = CURRENT_DATE + N` com N de pelo menos 30; nos encerrados, datas fixas com fim anterior a 2026-12-01. As demais datas são fixas e não passam de 2026-12-01.
    - _Requirements: 13.1, 13.2, 13.5, 13.6, 13.7, 13.8, 13.9, 13.14, 15.1, 15.3, 15.4_

  - [x] 8.2 `f_contrato_snapshot` e `f_contrato_evento`
    - `f_contrato_snapshot` (18, 1 por contrato): carga SOF_API, requisição `contratos` do `ano_contrato`, `cod_origem_dado = 'SOF_API'`, `ordinal_registro = 1`, `data_referencia` fixa e existente em `d_tempo`, `extraido_em` e `hash_registro`. Tabela em L2048 a L2093.
    - Valores: `valor_principal` e `valor_assinado` maiores que zero (de R$ 80.000 a R$ 4.000.000), valor atual (`principal + aditamentos + reajustes - anulação`) menor que R$ 10 bilhões e não menor que a soma de `val_empenhado_liquido` dos empenhos do processo. `valor_total_empenhado`, `valor_anulado_empenho`, `valor_empenhado_liquido`, `valor_liquidado` e `valor_pago` são as somas dos empenhos do processo (liquidado e pago totais, com restos), calculadas por `SELECT` sobre `f_empenho_snapshot_mensal` por `cod_processo`; a igualdade exata de R13.12 vale por construção, já que cada processo tem um só contrato. Garantir `valor_pago <= valor_liquidado <= valor_empenhado_liquido <= valor atual`.
    - `f_contrato_evento` (8, de 3 a 10 no total): ligados ao menos aos contratos dos processos 1, 2 e 3 e a mais um contrato, com `nk_evento` único por contrato, ao menos 2 valores distintos de `tipo_evento` entre `ADITAMENTO`, `REAJUSTE` e `HISTORICO` (`chk_fce_tipo`), `data_evento` entre `data_assinatura` e 2026-12-01 e existente em `d_tempo`, `descricao` e `valor` não nulos, requisição `contratos`, `hash_registro` e `extraido_em`. Se um contrato tem evento de aditamento ou reajuste, o `valor_aditamentos` ou `valor_reajustes` do snapshot é a soma desses eventos. Tabela em L2119 a L2159.
    - _Requirements: 6.8, 13.10, 13.11, 13.12, 13.13, 15.1, 15.2, 15.9_

  - [x] 8.3 Ponte `b_contrato_credor`
    - De 1 a 2 vínculos por contrato (22 no total, a lista literal da especificação da 8.1: 14 contratos com 1 vínculo e 4 com 2), cada um com um Credor_PJ que já tem empenho no mesmo `cod_processo` do contrato. A lista fixa vai num `VALUES` de (`nk_contrato`, CNPJ); não se deriva por `SELECT DISTINCT` sobre os empenhos do processo, porque cada processo tem de 2 a 6 Credor_PJ e a derivação ampla passaria de 2 vínculos por contrato. Assim `cnpjs_credores` e `credores_pessoa_juridica` de `vw_contrato_atual` nunca ficam nulos, e ao menos 8 Credor_PJ distintos ficam ligados a contratos. Credor_PF não é ligado.
    - Colunas: `cod_origem_dado = 'SOF_API'` e `id_carga` da carga SOF_API (`SUCESSO` e de mesma origem do fato, condição de `vw_contrato_atual`, L4091 a L4169), `valido_de` fixo, `valido_ate` e `id_carga_fim` nulos, `ativo = TRUE`. Conferir `chk_bcc_*`, `uq_bcc_ativo`, o gatilho `trg_bcc_sem_sobreposicao` (L2321 a L2406) e a tabela em L2183 a L2211.
    - `b_dotacao_coordenacao`, `b_dotacao_politica`, `b_contrato_dotacao` e `b_contrato_coordenacao` ficam vazias, pois nenhuma das 22 views as usa. Registrar a decisão em comentário.
    - _Requirements: 3.6, 6.12, 13.3, 13.4, 15.2_

- [x] 9. Checkpoint - Revisão estática dos fatos e das pontes
  - Garantir que a revisão estática passa, sem executar o script nem abrir conexão, e perguntar ao usuário se surgirem dúvidas.
  - Reler os trechos das tarefas 6 a 8 contra a DDL (L1250 a L2211 e L2574 a L2838): colunas `NOT NULL`, `CHECK`, chaves únicas, chaves estrangeiras, `d_tempo` contendo cada data usada e os gatilhos `validar_contexto_fato`, `validar_ano_referencias` e `validar_hash_filtros`.
  - Contar as linhas por tabela a partir das especificações do script: `f_dotacao_sof_snapshot` 20, `f_despesa_sof_snapshot` 12, `d_empenho` e `f_empenho_snapshot_mensal` iguais entre si e entre 80 e 120, `d_reserva` e `f_reserva_snapshot` 6, `f_liquidacao` 8, `d_compromisso_pagar` e `f_compromisso_pagar_snapshot` 6, `d_contrato` e `f_contrato_snapshot` 18, `f_contrato_evento` 8 e `b_contrato_credor` 22 (14 contratos com 1 vínculo e 4 com 2, a lista literal da 8.3).
  - Conferir à mão as invariantes: os 20 saldos de dotação (já com A1), a soma dos empenhos por dotação de 2026, a cadeia de valores dos contratos, as 5 situações de empenho, os 7 Processos_Exemplo e os 3 processos com as quatro seções.
  - _Requirements: 1.5, 6.8, 12.1, 12.16, 13.1, 14.1, 25.3_

- [x] 10. Autoverificação antes do `COMMIT` (bloco `DO` com `RAISE EXCEPTION`)
  - [x] 10.1 Abrir o bloco único de autoverificação e escrever as checagens de coerência numérica
    - Abrir, depois do último `INSERT` e antes do `COMMIT`, o bloco `DO $$ ... $$` com seu `DECLARE`. As tarefas 10.2 e 10.3 acrescentam suas checagens dentro do mesmo bloco, antes do `END;`. Cada checagem conta as linhas em desacordo e, se houver alguma, executa `RAISE EXCEPTION` com o nome da verificação e a contagem. As linhas são identificadas por `nk_*` ou `sk_*`, nunca por `num_cpf_cnpj` nem outro documento.
    - Sobre as views públicas: Invariante_Saldo e as demais Regras_Coerencia_Dotacao em `vw_dotacao_atual`; classificação pela Regra_Classificacao, com as contagens por grupo e soma maior que zero nas 8 métricas de cada grupo; as 6 Regras_Coerencia_Despesa em `vw_despesa_sof` e a positividade dos valores; monotonicidade mensal e não regressão anual do orçamento; as 5 Regras_Coerencia_Empenho em `vw_empenho_atual`; as 5 `situacao_empenho` pela mesma fórmula de `dashboard_processos.py`.
    - Checagens cruzadas: soma por dotação de 2026 dos empenhos ligados menor ou igual aos valores da dotação; cadeia de valores do contrato e soma por processo, com igualdade nos processos de um só contrato; reservas, liquidações e compromissos (saldos não negativos, empenho existente, mesmo `cod_processo`, soma de liquidações por empenho).
    - Propriedades do design cobertas: 1, 2, 5, 6, 7, 8, 9, 13, 14 e 16.
    - _Requirements: 8.2, 8.7, 8.8, 8.9, 8.10, 9.4, 9.5, 9.6, 9.7, 12.9, 12.10, 12.16, 13.10, 13.11, 13.12, 14.2, 14.4, 14.5, 14.6, 23.1, 23.2, 23.3, 23.4, 23.14_

  - [x] 10.2 Acrescentar as checagens de identidade e LGPD
    - CNPJ: para cada `d_credor` de 14 dígitos, recalcular no bloco os dois dígitos verificadores (módulo 11, pesos do design "Geração e Validação de CNPJ/CPF"), sem criar função, e conferir a raiz (99000001 a 99000019) e a ordem `0001`.
    - CPF: os 2 Credor_PF (`txt_tipo_natureza = 'F'`) têm 11 dígitos, falham no cálculo equivalente a `cpf_valido` (inclusive a rejeição de dígito repetido) e são distintos; nenhuma outra linha de `d_credor` tem 11 dígitos.
    - Textos: laço sobre a lista explícita de pares (tabela, coluna) de Texto_Descritivo do design ("Autoverificação"), conferindo `~ '[0-9]{11,}'` e `~ '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}'`, sem as colunas Identificador_Documental. Conferir cada par contra a DDL: uma coluna inexistente falha só na execução real. R11.5 pede o padrão de CPF formatado em qualquer coluna textual do schema, e o comando pós-aplicação da tarefa 12.6 cobre essa varredura ampla.
    - Mascaramento: para os Credor_PF, `credor_exibicao = 'Pessoa Fisica'` e `cnpj_credor` nulo em `vw_catalogo_credor`, `vw_empenho_atual`, `vw_liquidacao` e `vw_compromisso_pagar_atual` (e `nome_fantasia_publico` nulo na primeira). Os dois CPFs não aparecem em `row_to_json` de nenhuma das 22 views (laço sobre `pg_catalog.pg_views` do schema `api_smdhc`, `position(...)` com `EXECUTE ... USING`), e a mensagem cita só o nome da view.
    - Propriedades do design cobertas: 17, 18, 19 e 20.
    - _Requirements: 10.4, 10.6, 11.1, 11.2, 11.3, 11.4, 11.5, 11.7, 11.8, 11.9, 23.5, 23.6, 23.7, 23.12, 23.14_

  - [x] 10.3 Acrescentar as checagens de estrutura, volume e views e o `RAISE NOTICE` final
    - Volumes (R23.8): 2 órgãos por exercício, 18 a 22 dotações, 12 a 14 Atividade, 2 a 3 Folha, 3 a 4 Emenda, 20 a 25 credores, 8 a 12 elementos, 80 a 120 empenhos (20 ou mais por exercício), 25 a 35 Processo_SEI, 15 a 20 contratos e 2 a 3 cargas.
    - Competências: uma só em `f_dotacao_sof_snapshot` (11/2026) com maior `data_extracao_fonte` igual a `2026-12-01`; uma por exercício nos fatos de empenho e reserva; meses 6, 9 e 12 de 2024 e 2025 em `vw_despesa_sof` e nenhuma linha de 2026.
    - Cargas e requisições: cargas `SUCESSO` com `finalizado_em`, nenhuma requisição `PENDENTE`, `codigo_execucao` único, `qtd_requisicoes` igual à contagem, `hash_parametros ~ '^[0-9a-f]{128}$'`, `metodo` por origem, e `versao = 1` com `valido_ate` e `id_carga_fim` nulos em `d_credor`, `d_dotacao` e `b_contrato_credor`.
    - Processos e contratos: os 7 Processos_Exemplo presentes, cada um com 2 ou mais empenhos, todos em 2026; `cod_processo` com 16 dígitos e ano do SEI menor ou igual ao menor `ano_empenho`; ao menos 3 processos com as quatro seções no mesmo `ano_empenho`; vigência e `status` coerentes com `CURRENT_DATE` e margem de 30 dias; cada contrato com Processo_SEI e Credor_PJ com empenho no processo.
    - `d_tempo` com 35.794 datas sem lacuna, 3 origens, 31 endpoints e 30 membros `-1` (modelo na seção 14 da DDL). Cada Views_Com_Tela e Views_Derivadas com ao menos 1 linha (`vw_catalogo_credor` de 20 a 25); as 22 views respondem a `SELECT 1 ... LIMIT 1` por laço com `EXECUTE` e tratamento de exceção que relança com o nome da view; as chaves naturais `nk_dotacao`, `nk_empenho`, `nk_contrato` e `nk_compromisso` são únicas nas views.
    - Ao final do bloco, se tudo passou, `RAISE NOTICE` com as linhas de cada tabela de `dw_smdhc`, montadas por laço sobre `pg_catalog.pg_tables` (sem lista manual). A propriedade 24 não tem checagem interna: ela decorre do `TRUNCATE` com conteúdo determinístico e é conferida pelo comando pós-aplicação da tarefa 12.6.
    - Propriedades do design cobertas: 3, 10, 11, 12, 15, 21, 22 e 23.
    - _Requirements: 5.4, 6.1, 6.4, 6.5, 6.6, 6.7, 6.10, 7.1, 8.1, 8.6, 9.1, 9.2, 10.1, 12.1, 12.2, 12.3, 12.4, 12.5, 13.1, 13.3, 14.1, 14.7, 15.3, 15.4, 16.1, 16.2, 16.3, 16.4, 16.5, 16.6, 16.7, 23.8, 23.9, 23.10, 23.11, 23.13, 23.14, 23.15_

- [x] 11. Fechamento e integração do arquivo
  - [x] 11.1 Acrescentar o `COMMIT` e o rodapé, e integrar o arquivo final
    - `COMMIT;` como último comando executável. Comentários de rodapé com a lista dos comandos SQL de verificação pós-aplicação (R25.5), sem URL nem credencial (R1.10), e as decisões registradas (carga CADASTRO ausente, `d_emenda` e as quatro pontes vazias, `sigla_orgao` preenchida).
    - Reler o arquivo inteiro, de cima para baixo, na ordem de execução, para integrar as peças: cada bloco só usa o que os anteriores criaram; nenhuma lista `VALUES` ou CTE de especificação fica sem alimentar um `INSERT`; as listas fixadas na tarefa 4.1 são as mesmas usadas em 7.3 e 8.2; as contagens citadas no cabeçalho (55 tabelas) conferem; há um único `BEGIN;` e um único `COMMIT;`.
    - _Requirements: 1.1, 1.9, 1.10, 2.1, 23.1, 25.5_

- [x] 12. Revisão estática final e relatório
  - [x] 12.1 Verificações mecânicas do texto, sem banco
    - Codificação: `file scripts/seed_painel_demo.sql`, `iconv -f UTF-8 -t UTF-8 scripts/seed_painel_demo.sql > /dev/null` e `head -c 3 scripts/seed_painel_demo.sql | xxd` (sem `efbbbf`). Acentos dos textos em português gravados corretamente.
    - `grep -nE '^[[:space:]]*\\'` (metacomandos do `psql`), `grep -niE '\b(create|alter|drop|grant|revoke|comment|vacuum|reindex)\b|disable trigger|session_replication_role|\bcopy\b|dblink|postgres_fdw|pg_read_file'` e `grep -nE 'https?://|password|senha|token'`. Cada ocorrência fora de comentário e de literal de texto é falha; a única URL permitida é a `base_url` de `cfg_endpoint`.
    - Estrutura: `BEGIN;` é o primeiro comando e `COMMIT;` o último; os `$$` vêm em pares e cada `DO` termina em `END;` seguido de `$$;`; parênteses e aspas estão balanceados (aspa simples dobrada nos textos); em cada `RAISE` e `format()`, o número de `%` iguala o de argumentos.
    - Qualificação de schema: conferir os nomes das 55 tabelas e das views contra o arquivo, sem `search_path`.
    - Determinismo: `grep -niE 'current_date|current_timestamp|now\(\)|clock_timestamp|random|gen_random_uuid'`. As únicas ocorrências aceitas são `CURRENT_DATE + N` em `data_fim_vigencia` dos contratos vigentes e a conferência de vigência da autoverificação. As colunas `criado_em` e `atualizado_em`, que a DDL preenche por `DEFAULT`, são as únicas que mudam entre duas aplicações.
    - `git status --short` e `git diff --stat`: só `scripts/seed_painel_demo.sql` (e a pasta da spec) como novos; `src/`, `tests/` e `front-end-next/` sem alteração; branch `dev`, sem commit.
    - _Requirements: 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.10, 3.1, 3.2, 3.3, 11.10, 15.1, 15.10_

  - [x] 12.2 Revisão contra a DDL: tipos, `NOT NULL`, `CHECK`, chaves estrangeiras e gatilhos
    - Para cada `INSERT`, reabrir a definição da tabela na DDL e conferir: tipos e domínios (`valor_monetario` com até 2 casas, `hash_sha512` com 128 hexadecimais minúsculos, `CHAR(1)` com um caractere aceito pelo `CHECK`); colunas `NOT NULL` sem `DEFAULT` presentes; `CHECK` e chaves únicas (regex de código, `chk_*_competencia`, `chk_credor_*`, `chk_requisicao_*`, `chk_fce_tipo`, chaves naturais).
    - Cada chave estrangeira resolvida por `SELECT` numa tabela já populada, nunca por inteiro, e `d_tempo` contendo cada data referenciada por fato. Cada gatilho satisfeito pela ordem e pelos valores: `validar_origem_requisicao`, `validar_contexto_fato` (endpoint certo e origem igual à da carga), `validar_finalizacao_carga`, `validar_ano_referencias`, `validar_hash_filtros`, `validar_scd_credor`, `validar_scd_dotacao` e `validar_intervalo_ponte`.
    - Conferir os pares (tabela, coluna) das listas dinâmicas da autoverificação e as chaves de ano e mês de cada requisição. Corrigir no arquivo qualquer divergência e guardar o resultado dos itens "tipos", "chaves estrangeiras" e "NOT NULL" para o relatório.
    - _Requirements: 3.3, 3.4, 3.5, 3.6, 5.5, 6.8, 6.9, 6.10, 15.2, 25.3_

  - [x] 12.3 Revisão das colunas das views, do consumo pelas telas e do Invariante_Saldo
    - Para cada uma das 22 views (L3483 a L4536, em especial as 9 Views_Com_Tela), conferir que toda coluna que os serviços (`dashboard.py`, `dashboard_processos.py`, `dashboard_fornecedores.py` e `dashboard_emendas.py`) e o front leem vem de uma coluna que o seed preenche, e que nenhuma fica nula onde a tela exige valor (por exemplo `sk_coordenacao`, `sk_politica`, `objeto`, `cod_elemento`, `desc_orgao`). Conferir o mapeamento Tela, View e Dados do design nas sete rotas.
    - Recalcular o Invariante_Saldo e as demais Regras_Coerencia_Dotacao nas 20 linhas gravadas (já com A1) e conferir que a expressão de `vl_saldo_dotacao` usa as mesmas colunas da autoverificação. Reconferir as pautas dos 18 PAs contra `mappers.ts` (propriedade 4).
    - Guardar o resultado dos itens "colunas das views" e "Invariante_Saldo" para o relatório.
    - _Requirements: 8.7, 8.8, 8.9, 16.1, 16.2, 16.3, 16.5, 16.6, 16.7, 17.1, 17.2, 17.3, 17.4, 17.5, 17.6, 17.7, 17.8, 17.10, 17.11, 17.12, 17.13, 18.1, 18.2, 18.3, 18.5, 18.7, 18.8, 18.9, 19.1, 19.2, 19.6, 19.8, 19.10, 20.1, 20.3, 20.4, 20.5, 21.1, 21.2, 21.3, 21.4, 22.2, 22.3, 22.4, 22.7, 22.8, 22.9, 22.10, 22.11, 22.12, 25.3_

  - [x] 12.4 Conferência aritmética independente em memória
    - Recalcular, com `python3 -c` em linha (sem arquivo e sem banco) ou à mão, a partir dos literais do script: os 20 saldos de dotação; a soma dos empenhos por dotação de 2026 contra os valores da dotação; a cadeia de valores dos contratos e a igualdade nos processos de um só contrato; a monotonicidade da despesa SOF; o ranking de 2026 por empenhado (Credor_Folha e grupo PF entre os 10 primeiros) e os 10 ou mais credores com valores positivos por exercício.
    - Divergência encontrada: corrigir o arquivo SQL e repetir a conferência.
    - _Requirements: 8.7, 9.6, 12.16, 13.10, 13.11, 13.12, 19.4, 22.5, 22.6_

  - [x] 12.5 Passada de consumo pelos serviços e pelo front
    - Ler `confirmar_sem_sobreposicao` (`dashboard.py`), os avisos do detalhe de `/sei` (saldo a pagar negativo, objeto vazio antes de 2026 e contrato acima de R$ 10 bilhões, `dashboard_processos.py` L1511 a L1542), o selo de folha e o grupo de pessoa física (`dashboard_fornecedores.py`), a vigência em `America/Sao_Paulo` e as opções de relatório (`front-end-next/lib/relatorios.ts` e `front-end-next/features/relatorios/opcoes/`).
    - Confirmar que nenhum dado do seed dispara erro, aviso ou estado vazio indevido nas sete rotas.
    - _Requirements: 17.9, 18.4, 18.6, 19.3, 19.9, 21.5, 22.1_

  - [x] 12.6 Relatório final: contagens, comandos de verificação e premissas
    - Contar, a partir do texto do script e das suas especificações (não do banco), as linhas inseridas em cada uma das 55 Tabelas_DW, com `0` nas vazias, e o total geral (no máximo 3.000 fora de `d_tempo`).
    - Redigir na mensagem final, sem criar arquivo: que o script não foi executado contra nenhum banco; a branch `dev`, sem commit nem push, com a saída real de `git status`; o resultado da verificação estática nos cinco itens (tipos, chaves estrangeiras, `NOT NULL`, colunas das views e Invariante_Saldo); o comando de aplicação; as premissas revisáveis, o risco residual dos CNPJs sintéticos, as decisões (CADASTRO, `d_emenda`, `sigla_orgao`), os ajustes A1 a A7 e os privilégios que o papel precisa ter.
    - Listar os comandos SQL de verificação pós-aplicação (contagem por tabela, Invariante_Saldo, CNPJ_Sintetico, texto sem CPF formatado em nenhuma coluna textual de `dw_smdhc`, por varredura de `information_schema.columns`, e sem 11 dígitos nos Texto_Descritivo, mascaramento dos Credor_PF, linhas em cada Views_Com_Tela, 7 Processos_Exemplo e maior `data_extracao_fonte`) e a reaplicação seguida de nova contagem (propriedade 24). Listar uma chamada `curl` por rota de dados dos Requirements 17 a 22, incluindo `/v1/dashboard/fornecedores/{cnpj}` e a busca de processos por Conceito_Exemplo, e uma conferência manual para cada uma das sete rotas do painel.
    - O tempo de execução (até 30 segundos) não se verifica de forma estática: o relatório pede ao usuário que o meça com `\timing` do `psql` na primeira aplicação.
    - _Requirements: 1.5, 17.1, 17.2, 17.3, 17.4, 17.5, 17.6, 17.7, 17.8, 17.10, 17.11, 17.12, 18.1, 18.2, 18.3, 18.5, 18.7, 18.8, 18.9, 19.1, 19.2, 19.6, 19.8, 19.10, 20.1, 20.3, 20.4, 20.5, 21.1, 21.2, 21.3, 21.4, 22.2, 22.3, 22.4, 22.7, 22.8, 22.9, 22.10, 22.11, 22.12, 24.1, 24.2, 25.1, 25.2, 25.3, 25.4, 25.5, 25.6, 25.7, 25.8_

- [x] 13. Checkpoint final - Revisão estática concluída
  - Garantir que a revisão estática passou nos cinco itens e que o relatório final está completo, sem executar o script nem abrir conexão, e perguntar ao usuário se surgirem dúvidas.
  - Reconferir `git status --short` e `git diff --stat`: nada alterado em `src/`, `tests/` e `front-end-next/`, branch `dev`, sem commit e sem push.
  - _Requirements: 1.3, 1.4, 1.5, 25.2, 25.3_

## Notes

- Tarefas marcadas com `*` são opcionais (12.4 e 12.5) e só acrescentam checagens de revisão. O restante, inclusive a autoverificação (tarefa 10) e os comandos de verificação do relatório (12.6), é exigido pelos requisitos e pelo design.
- Nas linhas `_Requirements:` de cada tarefa, o número antes do ponto é o do Requirement e o número depois do ponto é o do critério de aceitação em `requirements.md`. O rótulo segue a convenção dos demais `tasks.md` do repositório. Os critérios dos Requirements 17 a 22 são comportamentos da API e do painel que decorrem dos dados das tarefas 3 a 8: a tarefa 12.3 os confere por leitura, e a 12.6 entrega as chamadas `curl` e as conferências manuais que o usuário roda depois de aplicar o script.
- Os checkpoints (5, 9 e 13) são revisões estáticas do arquivo. Nenhum deles executa o script nem abre conexão com banco.
- Cobertura das 24 propriedades do design: 1, 2, 5, 6, 7, 8, 9, 13, 14 e 16 na tarefa 10.1; 17 a 20 na 10.2; 3, 10, 11, 12, 15, 21, 22 e 23 na 10.3; 4 nas tarefas 3.2 e 12.3; 24 no `TRUNCATE` da tarefa 1.2 e no comando pós-aplicação da 12.6.
- Todas as tarefas escrevem no mesmo arquivo, então rodam em sequência, uma por onda. Ao retomar numa sessão nova, reler o fim do arquivo antes de acrescentar o próximo trecho.
- Divergência entre uma revisão e o design ou os requisitos se corrige no arquivo SQL. Mudanças nos documentos da spec dependem de decisão do usuário.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["2.1"] },
    { "id": 3, "tasks": ["2.2"] },
    { "id": 4, "tasks": ["3.1"] },
    { "id": 5, "tasks": ["3.2"] },
    { "id": 6, "tasks": ["3.3"] },
    { "id": 7, "tasks": ["3.4"] },
    { "id": 8, "tasks": ["4.1"] },
    { "id": 9, "tasks": ["5"] },
    { "id": 10, "tasks": ["6.1"] },
    { "id": 11, "tasks": ["6.2"] },
    { "id": 12, "tasks": ["7.1"] },
    { "id": 13, "tasks": ["7.2"] },
    { "id": 14, "tasks": ["7.3"] },
    { "id": 15, "tasks": ["8.1"] },
    { "id": 16, "tasks": ["8.2"] },
    { "id": 17, "tasks": ["8.3"] },
    { "id": 18, "tasks": ["9"] },
    { "id": 19, "tasks": ["10.1"] },
    { "id": 20, "tasks": ["10.2"] },
    { "id": 21, "tasks": ["10.3"] },
    { "id": 22, "tasks": ["11.1"] },
    { "id": 23, "tasks": ["12.1"] },
    { "id": 24, "tasks": ["12.2"] },
    { "id": 25, "tasks": ["12.3"] },
    { "id": 26, "tasks": ["12.4"] },
    { "id": 27, "tasks": ["12.5"] },
    { "id": 28, "tasks": ["12.6"] },
    { "id": 29, "tasks": ["13"] }
  ]
}
```

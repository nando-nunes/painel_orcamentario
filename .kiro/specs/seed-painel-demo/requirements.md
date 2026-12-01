# Requirements Document

## Introduction

Esta funcionalidade entrega o script SQL puro e idempotente `scripts/seed_painel_demo.sql`, que popula o banco de demonstração pública `painel_demo` com dados 100% sintéticos, inspirados em figuras históricas da Filosofia e da Tecnologia. O banco já tem a estrutura de `dw_smdhc` e `api_smdhc` (clone `--schema-only`), e o script só carrega dados. O resultado precisa aparecer corretamente nas views de `api_smdhc` e nas sete rotas do painel (`/`, `/sei`, `/fornecedores`, `/emendas`, `/contratos`, `/relatorios` e `/relatorios/ver`), incluindo os nove blocos de `/relatorios`. A base é enxuta, para rodar rápido numa instância EC2 com pouca RAM, e rica o bastante para exercitar todas as telas.

O único entregável é o arquivo SQL. Esta sessão não o executa contra nenhum banco: a conferência é uma revisão estática contra a DDL de referência (`referencias/ddl/dw_smdhc_v5.1.0.sql`). Os critérios descrevem o que o script faz e o que o banco, a API e o painel mostram depois que o usuário aplicar o script no `painel_demo`.

**Decisões do usuário na fase de esclarecimento:**

- **Escopo dos fatos:** o Passo 3 do pedido mais uma amostra mínima para as telas. Além de dotações de 2026, `despesa_sof` de 2024 e 2025, empenhos, contratos e metadados de carga, o seed inclui poucas linhas de reservas, liquidações, compromissos a pagar e eventos de contrato, ligadas aos processos SEI e aos contratos do seed. As views sem tela (receita, despesa por credor, execução anual do painel) podem ficar vazias.
- **Credores pessoa física:** os dois credores têm `txt_tipo_natureza = 'F'` e `d_credor.num_cpf_cnpj` com 11 dígitos que falham no dígito verificador de CPF (por exemplo `00000000001`), somente nessa coluna. A regra "sem sequência de 11 dígitos" vale para texto descritivo (razão social, nome fantasia, objeto, histórico, descrição de PA e mensagens). CNPJ (14 dígitos) e número SEI (16 dígitos) são identificadores e ficam fora da regra. A exceção está registrada no Requirement 11, e a verificação de 11 dígitos exclui essa coluna e os identificadores.
- **Datas:** os fatos têm datas fixas. Só a `data_fim_vigencia` dos contratos vigentes é relativa a `CURRENT_DATE`. Hoje no servidor é 2026-12-01. A competência de 2026 é 11/2026 (`data_competencia = 2026-11-01`) e `data_extracao_fonte` é 2026-12-01. Início, assinatura e fim dos contratos encerrados são fixos, e os encerrados terminam antes de 2026-12-01.
- **Autoverificação:** o script termina com um bloco `DO` que usa `RAISE EXCEPTION` antes do `COMMIT` e confere saldo, dígitos verificadores, CPF e 11 dígitos nos textos, faixas de volume e linhas nas views das telas.

**Achados do DDL (`referencias/ddl/dw_smdhc_v5.1.0.sql`, 4.887 linhas, único arquivo da pasta; as migrações `sql/migracoes/001` a `003` já estão refletidas):**

- **Controle de carga:** a tabela é `dw_smdhc.controle_carga` (L164), e não `ctl_carga`. O catálogo está em `d_origem_dado` (L70) e `cfg_endpoint` (L81), e as requisições em `etl_requisicao` (L206). `vw_qualidade_carga` (L3459) é view e não recebe `INSERT`. A tabela de registros rejeitados é `erro_registro_carga` (L512), e `stg_raw_json` (L463) guarda payload bruto. O seed grava só cargas `SUCESSO` e deixa essas duas tabelas vazias.
- **Data de extração:** `data_extracao_fonte` não existe em `controle_carga`. É coluna de `f_dotacao_sof_snapshot` (L1477, `NOT NULL DEFAULT CURRENT_DATE`). O selo "extraída em" de `/`, `/emendas` e `/relatorios` usa o maior `data_extracao_fonte` de `vw_dotacao_atual` e só aparece na fonte `dotacao` (2026).
- **Mascaramento de CPF:** para credor sem CNPJ de 14 dígitos, as views devolvem `credor_exibicao = 'Pessoa Fisica'` e `cnpj_credor` nulo (funções `exibir_nome_credor_publico` e `exibir_cnpj_publico`, L596 a L632). A rota `/v1/dashboard/fornecedores` agrupa esses empenhos num item com `nome = 'Pessoa física (CPF protegido)'` (`dashboard_fornecedores.py` L136), e o front exibe o rótulo `CPF protegido (LGPD)` (`features/Fornecedores.tsx` L44, `features/ProcessoSei.tsx` L50 e `features/relatorios/opcoes/rankingFornecedores.ts` L26). O achado anterior de que esse literal não existe no código vale só para `src/`.
- **Dados que o clone `--schema-only` não traz:** `d_origem_dado` (3 linhas, L70 a L79), `cfg_endpoint` (31 linhas, L81 a L163), os 30 membros `-1` das dimensões (seção 9, a partir da L2839) e `d_tempo` (a DDL chama `popular_d_tempo`, definida na L574, na L633, para 2003-01-01 a 2100-12-31, que são 35.794 datas). Os `sk_* DEFAULT -1` dependem dos membros `-1`, as views de catálogo filtram `sk <> -1`, e as tabelas de fatos têm chave estrangeira para `d_tempo(data)`.
- **Endpoint de cada fato:** `validar_contexto_fato` (L429) e os gatilhos das L2787 a L2835 fixam o endpoint aceito por tabela de fato (Glossário, Mapa_Fato_Endpoint).
- **Requisições e cargas:** `validar_origem_requisicao` (L273 a L422) exige `metodo = 'FILE'` nos endpoints PAINEL e CADASTRO e `GET` no SOF_API. A função exige em `etl_requisicao.parametros` os parâmetros obrigatórios de `cfg_endpoint` (por exemplo `anoDotacao` e `mesDotacao` em `despesas`, `anoEmpenho` em `compromissosPagar`). `hash_parametros` é SHA-512 hexadecimal minúsculo de 128 caracteres. `chk_requisicao_status_http` (L206 a L271) aceita qualquer requisição `FILE`, mas exige `http_status` de 200 a 299 em requisição `GET` com `status_sof` `OK` ou `SEM_REGISTROS`. Nos endpoints PAINEL de dotações e reservas, nenhum parâmetro é obrigatório, mas o gatilho só preenche `ano_referencia` e `mes_referencia` a partir de `anoReferencia` e `mesReferencia`, que o ETL grava. Uma carga `SUCESSO` exige `finalizado_em` e nenhuma requisição `PENDENTE` (`validar_finalizacao_carga`, L486). As views canônicas só aceitam fatos de requisição com `status_sof = 'OK'` e de carga `SUCESSO` ou `PARCIAL`. `vw_contrato_atual` (L4091) só lista credores ligados por `b_contrato_credor` a cargas `SUCESSO` ou `PARCIAL` da mesma origem do fato. Por isso as cargas PAINEL e SOF_API são obrigatórias, e a CADASTRO é opcional.
- **Credores:** `d_credor.num_cpf_cnpj` (L924 a L966) é `NOT NULL` e aceita só `-1`, 11 ou 14 dígitos. O tipo `F` exige 11 dígitos, e os tipos `J` e `C` exigem 14. Há índice único de versão ativa por documento.
- **Dimensões por exercício:** `validar_ano_referencias` (L2574, gatilhos L2724 a L2760) exige o mesmo ano entre fato e dimensões. Por isso 2024, 2025 e 2026 têm linhas próprias de órgão, unidade, PA e natureza.
- **Dotação:** `f_dotacao_sof_snapshot` (L1465 a L1542) tem `chk_fds_competencia`, que exige `data_competencia` no dia 1, coerente com `ano_execucao` e `mes_referencia`. Nenhuma restrição do DDL impõe a fórmula do saldo, então o invariante depende só do seed.
- **Identidade:** as colunas `GENERATED ALWAYS AS IDENTITY` (`controle_carga.id_carga`, `etl_requisicao.id_requisicao`, `f_dotacao_sof_snapshot.sk_fato_dotacao_sof`, `stg_raw_json.sk_staging`, `erro_registro_carga.id_erro`) pedem `OVERRIDING SYSTEM VALUE` ou referência por consulta. As dimensões são `BY DEFAULT`. Com `RESTART IDENTITY`, os identificadores recomeçam em 1.
- **Versionamento:** os gatilhos de sobreposição (`trg_credor_sem_sobreposicao`, L2291, e `trg_dotacao_sem_sobreposicao`, L2316) pedem linhas com `versao_ativa = TRUE`, `valido_ate` nulo e `id_carga_fim` nulo.

**Achados do código de classificação e de consumo:**

- **Classificação da dotação** (`classificar_dotacao`, `src/smdhc_etl/services/dashboard.py` L518 a L530): Emendas primeiro, Folha quando `cod_grupo = '1'`, Atividades nos demais casos. `is_emenda_parlamentar` é `UPPER(ind_emnd_orcm) = 'S' OR sk_emenda <> -1` em `vw_dotacao_atual` (L3483) e em `vw_empenho_atual` (L3969). Um empenho aparece em `/emendas` quando a dotação dele tem `ind_emnd_orcm = 'S'`.
- **Fonte do ano** (`dashboard.py` L1 a L12): um ano é `dotacao` quando tem linhas em `vw_dotacao_atual`, que guarda só a competência mais recente do ano. Os demais anos são `despesa_sof`, com mês obrigatório e sem quebra Atividades, Folha e Emendas. Por isso 2026 tem uma única competência em `f_dotacao_sof_snapshot`, e 2024 e 2025 não podem ter fato de dotação do PAINEL, porque trocariam de fonte. Empenhos de 2024 e 2025 usam dimensões do próprio ano, e um `d_dotacao` desses anos pode existir sem fato em `f_dotacao_sof_snapshot`.
- **Despesa SOF:** `confirmar_sem_sobreposicao` (`dashboard.py`) responde erro 500 quando duas linhas de `vw_despesa_sof` do mesmo órgão e mês podem se sobrepor. O seed grava uma linha por órgão e mês. Como uma requisição `despesas` cobre os dois órgãos, as duas linhas dela precisam de `ordinal_registro` 1 e 2, porque `uq_fso_requisicao_registro` (`UNIQUE (id_requisicao, ordinal_registro)`) e o padrão 1 recusariam a segunda.
- **Folha:** o selo "Folha de pagamento" vale para o CNPJ constante `00000000999962` do back-end (`CNPJ_FOLHA_PAGAMENTO`, que o seed não usa) ou para nome que começa com "folha de pagamento" (`dashboard_fornecedores.py` L131 e L371 a L379). O seed dispara o selo pelo nome.
- **SEI:** o número tem 16 dígitos guardados sem pontuação (`6074.2026/0001936-0` vira `6074202600019360`, conforme `formatar_numero_sei`, `dashboard_processos.py` L162). A sentinela "sem processo" é `000000000000` (L122). O aviso "Objeto não informado" aparece quando um empenho anterior a 2026 não tem `objeto` (`ANO_PRIMEIRO_OBJETO`, L953).
- **Vigência:** um contrato é vigente quando `data_fim_vigencia >= hoje` em `America/Sao_Paulo` (`dashboard_fornecedores.py` L1010 a L1019).
- **Pautas:** `front-end-next/lib/mappers.ts` (L12 a L50) classifica o PA por palavras-chave do nome (`pautaPorNome`), e o que não casa vira "Outras". `pautaDe` tem regra especial para os PAs 2803, 3002 e 1220 com os órgãos 08, 78 e 90.
- **Telas e views:** `/` lê `vw_dotacao_atual`, `vw_despesa_sof` e `vw_catalogo_orgao_unidade`. `/sei` lê `vw_empenho_atual`, `vw_reserva_atual`, `vw_contrato_atual`, `vw_liquidacao` e `vw_compromisso_pagar_atual`. `/fornecedores` usa o catálogo de `vw_empenho_atual` e `vw_contrato_atual` (por `cnpjs_credores`). `/emendas` usa o catálogo de `vw_empenho_atual` filtrado por `is_emenda_parlamentar` e a rota genérica de `vw_dotacao_atual`. `/contratos` usa `vw_contrato_atual` e `vw_contrato_evento`.
- **Blocos de `/relatorios`** (`front-end-next/lib/relatorios.ts` L6 a L16): `resumo_executivo`, `texto_analise`, `execucao_orcamentaria`, `composicao_grupo`, `execucao_orgao`, `mapa_pas`, `ranking_fornecedores`, `elementos_despesa` e `evolucao_anual`. O bloco `elementos_despesa` conta empenhos por `cod_elemento` (campo `tags` de `GET /v1/dashboard/fornecedores`). O bloco `evolucao_anual` chama os KPIs de cada ano de `GET /v1/dashboard/filtros` (aqui 2024 a 2026) e usa o último mês de `meses_disponiveis` nos anos de `despesa_sof`.

**Processos SEI de exemplo do pedido (Processos_Exemplo):**

| Número SEI formatado | 16 dígitos | Figura e termos que o `objeto` de um empenho do processo cita (um dos dois) |
| --- | --- | --- |
| `6074.2026/0001936-0` | `6074202600019360` | Turing; Problema da Parada |
| `6074.2026/0001843-1` | `6074202600018431` | Ada Lovelace; Máquina Analítica |
| `6074.2026/0001948-8` | `6074202600019488` | Shannon; Teoria da Informação |
| `6074.2026/0001969-9` | `6074202600019699` | Hamilton; Apollo |
| `6074.2026/0001781-0` | `6074202600017810` | Kant; Imperativo Categórico |
| `6074.2026/0001951-2` | `6074202600019512` | Arendt; Esfera Pública |
| `6074.2026/0001972-0` | `6074202600019720` | Ritchie; linguagem C |

**Premissas adotadas nesta spec sem confirmação do usuário (revisáveis na revisão):**

- **Cargas:** PAINEL e SOF_API são obrigatórias, e CADASTRO é opcional e conta dentro de "2 ou 3 cargas". Todas ficam `SUCESSO`, sem registros de erro.
- **CNPJ sintético:** a raiz (8 primeiros dígitos) é `990000NN`, com NN de 01 a 19, a ordem (caracteres 9 a 12) é `0001` e os dois dígitos verificadores são válidos (módulo 11). Os 18 Credor_PJ comuns usam as raízes 99000001 a 99000018 e o Credor_Folha usa a raiz 99000019. A faixa é claramente fictícia e evita raízes baixas, como `00000000` (por exemplo `00000000000191`, Banco do Brasil, usado em testes do repositório). Provar que um CNPJ não existe exige consulta externa, e o relatório final registra esse risco residual.
- **CNPJ da folha:** o Credor_Folha usa o CNPJ sintético `99000019000103` e razão social iniciada por "Folha de Pagamento". O selo dispara pelo nome (`eh_folha_pagamento`), não pelo CNPJ constante do back-end.
- **Elementos de despesa** reais também em 2024 e 2025, porque a base real usa `-1` nesses anos.
- **Códigos fictícios:** `cod_orgao` fora de 08, 78 e 90, e `cod_projeto_atividade` fora de 2803, 3002 e 1220, para a regra especial de `pautaDe` não se aplicar.
- **Órgãos e `d_emenda`:** os nomes sugeridos no pedido (SMFCT e FMEACA) viram os nomes do seed, e `sigla_orgao` é preenchida. `d_emenda` é opcional, porque nenhuma tela exibe parlamentar ou entidade.
- **Faixas efetivas de dotação:** as faixas por grupo (12 a 14, 2 a 3 e 3 a 4) somam 17 a 21, e a faixa total pedida é 18 a 22. O total efetivo é de 18 a 21 dotações.
- **Mínimos derivados do pedido**, para os nove blocos exibirem dados em cada exercício: 20 empenhos por exercício; 10 fornecedores com empenho por exercício; 6 elementos de despesa com empenho por exercício; os cinco estados de `situacao_empenho`; 3 processos com empenhos em 2 exercícios ou mais; 4 empenhos de emenda em 2 dotações de emenda; 8 métricas positivas em cada grupo de 2026; de 3 a 10 linhas em cada amostra (reservas, liquidações, compromissos a pagar e eventos); 3 processos com itens nas quatro seções do detalhe; 8 contratos vigentes, 4 encerrados e 3 contratos por órgão.
- **Coerência entre fatos:** a soma dos empenhos vinculados a uma dotação de 2026 não passa dos valores empenhado, liquidado e pago da dotação (igualdade exata não é exigida). A soma do empenhado líquido de um processo não passa do valor atual dos contratos do processo, e, num processo com um único contrato, empenhado líquido, liquidado e pago do contrato são iguais às somas dos empenhos do processo. O orçado atualizado total não diminui de 2024 para 2025 nem de 2025 para 2026.
- **Contratos vigentes** terminam pelo menos 30 dias depois de `CURRENT_DATE`.
- **Políticas e coordenações:** de 3 a 5 políticas e de 2 a 4 coordenações temáticas, para as tags "Políticas Públicas" e os rótulos de coordenação das telas.
- **Volume e tempo:** no máximo 3.000 linhas inseridas fora de `d_tempo`, e execução em até 30 segundos na instância do `painel_demo`.
- **Permissões e codificação:** `demo_admin` já tem `TRUNCATE` e `INSERT` em `dw_smdhc` e `SELECT` em `api_smdhc`, e `painel_demo` usa codificação UTF-8. **Ponto aberto A7, a confirmar com o usuário:** lida contra a DDL (seção 13, que revoga tudo de `PUBLIC`) e contra `sql/bootstrap/002_grants.sql`, essa premissa não basta. O script também precisa de `USAGE` nos dois schemas, `SELECT` em `dw_smdhc` (a resolução de chaves e os gatilhos `SECURITY INVOKER` leem as tabelas), `UPDATE` em `controle_carga` (contagem de requisições) e `EXECUTE` em `dw_smdhc.exibir_cnpj_publico` e `exibir_nome_credor_publico` (7 views as chamam), `gerar_fingerprint_jsonb` (coluna gerada de `etl_requisicao`) e `sk_pertence_ao_ano` (chamada por `validar_ano_referencias`). Sem esses privilégios a transação aborta e nada é gravado. A spec não decide como concedê-los.

**Fora do escopo:**

- O Painel de Cargas e Auditoria ETL (`/painel`), que lê `controle_carga` e `vw_qualidade_carga` e não é uma das sete rotas.
- Fatos de receita, despesa por credor, execução do painel, contrato mensal e índice anual de contrato.
- Qualquer alteração em `src/`, `tests/` e `front-end-next/`, e qualquer execução do script contra banco de dados.

## Glossary

- **Script_Seed**: Arquivo `scripts/seed_painel_demo.sql`, em SQL puro para PostgreSQL 17 ou superior, com blocos `DO $$ ... $$` em PL/pgSQL permitidos. É o único entregável da implementação.
- **Implementacao**: Conjunto das ações do agente executor para escrever e revisar o Script_Seed.
- **Banco_Demo**: Banco PostgreSQL `painel_demo`, clone `--schema-only` de `dw_smdhc` e `api_smdhc`, com estrutura e permissões já aplicadas.
- **Papel_Demo_Admin**: Papel de banco `demo_admin`, o único autorizado a aplicar o Script_Seed.
- **DDL_Referencia**: Arquivo `referencias/ddl/dw_smdhc_v5.1.0.sql`, versão 5.1.0 de 2026-11-03.
- **Schema_DW**: Schema `dw_smdhc`.
- **Schema_API**: Schema `api_smdhc`.
- **Tabelas_DW**: As 55 tabelas base do Schema_DW na DDL_Referencia.
- **Views_API**: As 22 views do Schema_API na DDL_Referencia.
- **Views_Com_Tela**: As nove views do Schema_API que o back-end lê para as telas: `vw_dotacao_atual`, `vw_despesa_sof`, `vw_catalogo_orgao_unidade`, `vw_empenho_atual`, `vw_reserva_atual`, `vw_contrato_atual`, `vw_contrato_evento`, `vw_liquidacao` e `vw_compromisso_pagar_atual`.
- **Views_Derivadas**: As seis views do Schema_API sem tela própria que derivam dos mesmos fatos e dimensões: `vw_execucao_orgao`, `vw_empenho_mensal`, `vw_catalogo_programatico`, `vw_catalogo_natureza_despesa`, `vw_catalogo_fonte_recurso` e `vw_catalogo_credor`.
- **Views_Opcionais**: As sete views do Schema_API que podem ficar vazias: `vw_movimento_receita`, `vw_catalogo_conta_receita`, `vw_despesa_credor`, `vw_execucao_anual`, `vw_contrato_mensal`, `vw_contrato_indice_anual` e `vw_reconciliacao_painel_api_sof`.
- **Estado_Pos_Seed**: Estado do Banco_Demo logo após o `COMMIT` de uma execução completa do Script_Seed.
- **Exercicios_Seed**: Os anos 2024, 2025 e 2026.
- **Competencia_2026**: Competência com `ano_execucao = 2026`, `mes_referencia = 11` e `data_competencia = 2026-11-01`.
- **Data_Extracao_Seed**: A data `2026-12-01`, valor de `data_extracao_fonte` de cada fato de dotação do seed.
- **Data_Servidor**: Valor de `CURRENT_DATE` no servidor do Banco_Demo, que é `2026-12-01` na data desta especificação.
- **Fonte_Dotacao**: Fonte de dados do painel para um ano com linhas em `vw_dotacao_atual` (2026 no seed).
- **Fonte_Despesa_SOF**: Fonte de dados do painel para um ano sem dotação do PAINEL e com linhas em `vw_despesa_sof` (2024 e 2025 no seed), com mês obrigatório e sem quebra Atividades, Folha e Emendas.
- **Regra_Classificacao**: Ordem de `classificar_dotacao`: Emendas quando `is_emenda_parlamentar` é verdadeiro, Folha quando `cod_grupo` é `1`, Atividades nos demais casos.
- **Dotacao_Emenda**: Linha de `vw_dotacao_atual` com `is_emenda_parlamentar` verdadeiro, isto é, `UPPER(ind_emnd_orcm) = 'S'` ou `sk_emenda <> -1`.
- **Dotacao_Folha**: Linha de `vw_dotacao_atual` que não é Dotacao_Emenda e tem `cod_grupo = '1'`.
- **Dotacao_Atividade**: Linha de `vw_dotacao_atual` que não é Dotacao_Emenda nem Dotacao_Folha.
- **Invariante_Saldo**: Igualdade `vl_saldo_dotacao = vl_orcado_atualizado - vl_congelado_liquido - vl_empenhado_liquido - vl_reservado_liquido`, em `NUMERIC(18,2)` exato, sem tolerância.
- **Regras_Coerencia_Dotacao**: O Invariante_Saldo mais estas regras, válidas em cada dotação de `vw_dotacao_atual`: (1) `vl_suplementado_liquido = vl_suplementado + vl_credito_especial + vl_credito_extraordinario - vl_reduzido`; (2) `vl_orcado_atualizado = vl_orcado_ano + vl_suplementado_liquido`; (3) `vl_congelado_liquido = vl_congelado + vl_bloqueado_decreto`; (4) `vl_descongelado = vl_orcado_atualizado - vl_congelado`; (5) `vl_disponivel = vl_orcado_atualizado - vl_congelado_liquido`; (6) `vl_empenhado_liquido = vl_total_empenhado_bruto - vl_total_cancelado_empenho`; (7) `0 <= vl_pago_exercicio <= vl_liquidado <= vl_empenhado_liquido`, `vl_saldo_dotacao >= 0`, `vl_reservado_liquido >= 0` e `vl_congelado_liquido >= 0`.
- **Regras_Coerencia_Despesa**: Regras válidas em cada linha de `vw_despesa_sof`: (1) `val_orcado_atualizado = val_orcado_inicial + val_suplementado - val_reduzido`; (2) `val_descongelado = val_disponivel = val_orcado_atualizado - val_congelado`; (3) `val_reservado_liquido = val_reservado - val_cancelado_reserva`; (4) `val_empenhado_liquido = val_empenhado - val_anulado_empenho`; (5) `0 <= val_pago_exercicio <= val_liquidado <= val_empenhado_liquido`; (6) `val_empenhado_liquido + val_reservado_liquido <= val_disponivel`.
- **Regras_Coerencia_Empenho**: Regras válidas em cada linha de `vw_empenho_atual`: (1) `val_total_empenhado`, `val_anulado_empenho`, `val_liquidado` e `val_pago_exercicio` não nulos; (2) `0 <= val_anulado_empenho <= val_total_empenhado`; (3) `val_empenhado_liquido = val_total_empenhado - val_anulado_empenho` quando `val_empenhado_liquido` é preenchido; (4) liquidado total (`val_liquidado` mais `val_liquidado_restos`) menor ou igual ao empenhado líquido, e pago total (`val_pago_exercicio` mais `val_pago_restos`) menor ou igual ao liquidado total, com nulo valendo zero; (5) `data_emissao` dentro do `ano_empenho` e não posterior ao último dia do mês da competência do fato.
- **Credor_PJ**: Credor de `d_credor` com `txt_tipo_natureza = 'J'` e `num_cpf_cnpj` de 14 dígitos.
- **Credor_PF**: Credor de `d_credor` com `txt_tipo_natureza = 'F'` e `num_cpf_cnpj` de 11 dígitos.
- **Credor_Folha**: Credor_PJ que dispara o selo "Folha de pagamento".
- **CNPJ_Sintetico**: CNPJ de 14 dígitos com os dois dígitos verificadores corretos pelo algoritmo módulo 11 da Receita Federal e com raiz `990000NN` (de 99000001 a 99000019) e ordem `0001` nos caracteres 9 a 12.
- **CPF_Invalido**: Sequência de 11 dígitos para a qual `cpf_valido` de `src/smdhc_etl/utils/lgpd.py` devolve falso.
- **Texto_Descritivo**: Coluna `VARCHAR` ou `TEXT` de uma das Tabelas_DW populada pelo Script_Seed que não é Identificador_Documental. Inclui `txt_razao_social`, `txt_nome_fantasia`, as colunas `desc_*`, `objeto`, `produto`, `observacao`, `descricao`, `historico_reserva`, `proj_ativ_descricao`, `eixo_tematico`, `mensagem_erro`, `mensagem_sof` e `url_sem_credencial`.
- **Identificador_Documental**: Coluna que guarda código ou número de documento e por isso fica fora da regra de 11 dígitos: `d_credor.num_cpf_cnpj`, os números de processo SEI (`cod_processo`, `processo_empenho`, `numero_sei`) e as colunas cujo nome começa por `cod_`, `nk_`, `hash_`, `fingerprint_` ou `numero_`, mais `codigo_execucao`.
- **Numero_SEI**: Número de processo SEI com 16 dígitos, guardado sem pontuação e exibido no formato `NNNN.NNNN/NNNNNNN-N`.
- **Processo_SEI**: Valor distinto de `cod_processo` de `vw_empenho_atual` com 16 dígitos.
- **Processos_Exemplo**: Os sete números SEI da tabela "Processos SEI de exemplo do pedido" da introdução. Cada um é um Processo_Exemplo.
- **Figuras_Exemplo**: Turing, Ada Lovelace, Grace Hopper, Margaret Hamilton, Claude Shannon, Edsger Dijkstra, Barbara Liskov, Dennis Ritchie, Aristóteles, Hipátia, Kant, Spinoza, Hannah Arendt e Simone de Beauvoir. Cada nome é uma Figura_Exemplo.
- **Conceitos_Exemplo**: Problema da Parada, Máquina Analítica, Projeto Mariposa 1947, Teoria da Informação, Caminho Mínimo, Substituição de Liskov, Imperativo Categórico, Esfera Pública e Estoicismo. Cada termo é um Conceito_Exemplo.
- **Razoes_Sociais_Exemplo**: Bletchley Park Criptografia Ltda.; Máquina Analítica Lovelace & Babbage S.A.; Instituto Grace Hopper de Compiladores; Teoria da Informação Shannon Ltda.; Apollo Guidance Engenharia Crítica; Imperativo Categórico Auditoria Ltda.; Caminho Mínimo Dijkstra Redes; Estoa Nuvem e Resiliência; Escola de Alexandria Acervos Digitais; Pólis Aberta Hannah Arendt Consultoria; Princípio de Liskov Arquitetura de Software.
- **Carga_Sintetica**: Linha de `controle_carga` inserida pelo Script_Seed. O plural é Cargas_Sinteticas.
- **Requisicao_Sintetica**: Linha de `etl_requisicao` inserida pelo Script_Seed. O plural é Requisicoes_Sinteticas.
- **Mapa_Fato_Endpoint**: Endpoints aceitos por tabela de fato, conforme `validar_contexto_fato`: `f_dotacao_sof_snapshot` aceita `PAINEL_DOTACOES`; `f_reserva_snapshot`, `PAINEL_RESERVAS`; `f_despesa_sof_snapshot`, `despesas`; `f_empenho_snapshot_mensal`, `empenhos` ou `PAINEL_EMPENHOS`; `f_liquidacao`, `liquidacoes` ou `PAINEL_LIQUIDACOES`; `f_compromisso_pagar_snapshot`, `compromissosPagar`; `f_contrato_snapshot` e `f_contrato_evento`, `contratos`, `PAINEL_CONTRATOS` ou `CADASTRO_CONTRATOS`.
- **Membro_Desconhecido**: Linha com chave substituta `-1` de uma dimensão. Os Membros_Desconhecidos são as 30 linhas que a seção 9 da DDL_Referencia insere nas dimensões.
- **Vigente**: Contrato com `data_fim_vigencia` maior ou igual a Data_Servidor. **Encerrado** é o contrato com `data_fim_vigencia` anterior a Data_Servidor.
- **Pauta**: Temática que `pautaDe` e `pautaPorNome` (`front-end-next/lib/mappers.ts`) calculam a partir do nome do PA.
- **Selo_Competencia**: Rótulo de competência que as telas exibem. Em `/` e em `/emendas` tem o formato `Competência MM/AAAA · extraída em DD/MM/AAAA`, ou só `Competência MM/AAAA` quando a fonte não tem data de extração. Em `/relatorios/ver` mostra a competência por extenso, a fonte e, na fonte `dotacao`, a extração da fonte.
- **API_Leitura**: Serviço FastAPI somente leitura que lê as Views_API e expõe `/v1/*` e `/v1/dashboard/*`.
- **Painel**: Aplicação Next em `front-end-next/`, servida pelas rotas `/`, `/sei`, `/fornecedores`, `/emendas`, `/contratos`, `/relatorios` e `/relatorios/ver`.
- **Blocos_Relatorio**: Os nove tipos de bloco de `/relatorios`: `resumo_executivo`, `texto_analise`, `execucao_orcamentaria`, `composicao_grupo`, `execucao_orgao`, `mapa_pas`, `ranking_fornecedores`, `elementos_despesa` e `evolucao_anual`.
- **Autoverificacao**: Bloco `DO $$ ... $$` do Script_Seed, posicionado depois do último `INSERT` e antes do `COMMIT`, que confere o resultado e aborta com `RAISE EXCEPTION`.
- **Verificacao_Estatica**: Revisão do texto do Script_Seed contra a DDL_Referencia, sem conexão com banco, que confere tipos, chaves estrangeiras, `NOT NULL`, colunas das views e o Invariante_Saldo.
- **Relatorio_Final**: Mensagem final da Implementacao ao usuário, com contagens por tabela, resultado da Verificacao_Estatica e comandos de verificação pós-aplicação.

## Requirements

### Requirement 1: Entrega única e restrições de escopo

**User Story:** Como mantenedor do painel, quero receber um único arquivo SQL revisado e nenhuma alteração no restante do repositório, para avaliar e aplicar a demonstração sem risco para o código nem para o banco real.

#### Acceptance Criteria

1. THE Script_Seed SHALL residir no caminho `scripts/seed_painel_demo.sql`.
2. THE Implementacao SHALL criar o Script_Seed como único arquivo de entrega, além dos documentos desta spec em `.kiro/specs/seed-painel-demo/`.
3. THE Implementacao SHALL manter `src/`, `tests/` e `front-end-next/` sem alteração, verificável por `git status` e `git diff --stat`.
4. THE Implementacao SHALL trabalhar na branch `dev`, sem criar commit e sem executar push.
5. THE Implementacao SHALL limitar a validação do Script_Seed à Verificacao_Estatica, sem abrir conexão com nenhum banco de dados e sem executar o Script_Seed nem parte dele.
6. THE Script_Seed SHALL ser texto UTF-8 sem BOM, com os acentos dos textos em português gravados corretamente.
7. THE Script_Seed SHALL conter somente SQL aceito pelo PostgreSQL 17, sem metacomandos do cliente `psql` (nenhuma linha iniciada por barra invertida).
8. THE Script_Seed SHALL qualificar com `dw_smdhc.` ou `api_smdhc.` toda tabela, view e função do Schema_DW e do Schema_API que referencia, para não depender de `search_path`.
9. THE Script_Seed SHALL iniciar com um comentário de cabeçalho que informe a finalidade, a versão `5.1.0` da DDL_Referencia, as travas de banco e de papel, o aviso de que o script apaga todos os dados de `dw_smdhc`, a dependência de `CURRENT_DATE` nas datas de fim de vigência dos contratos vigentes e o comando de aplicação recomendado.
10. THE Script_Seed SHALL ser livre de credenciais, senhas, tokens e strings de conexão com banco de dados, de modo que o único endereço de servidor no texto seja a coluna `base_url` das linhas de `cfg_endpoint` copiadas da DDL_Referencia.

### Requirement 2: Travas de segurança e transação única

**User Story:** Como responsável pelo banco, quero que o script se recuse a rodar fora do `painel_demo` e fora do papel `demo_admin`, e que nenhuma alteração parcial seja confirmada, para que o banco real nunca seja apagado por engano.

#### Acceptance Criteria

1. THE Script_Seed SHALL abrir a transação com `BEGIN;` como primeiro comando executável e SHALL encerrar a transação com `COMMIT;` como último comando executável.
2. THE Script_Seed SHALL posicionar, logo após o `BEGIN;`, um bloco `DO $$ ... $$` em PL/pgSQL com as duas travas, antes de qualquer `TRUNCATE`, `INSERT` ou `UPDATE`.
3. IF `current_database()` é diferente de `painel_demo`, THEN THE Script_Seed SHALL executar `RAISE EXCEPTION` com mensagem que informa o banco encontrado e o banco esperado.
4. IF `current_user` é diferente do Papel_Demo_Admin (`demo_admin`), THEN THE Script_Seed SHALL executar `RAISE EXCEPTION` com mensagem que informa o papel encontrado e o papel esperado.
5. IF uma trava, um comando ou uma verificação do Script_Seed falha, THEN THE Script_Seed SHALL deixar sem alteração persistida todas as tabelas do banco, mesmo quando o cliente continua enviando os comandos seguintes depois do erro.

### Requirement 3: Ausência de DDL e respeito às regras do banco

**User Story:** Como DBA, quero que o script apenas carregue dados e nunca altere estrutura nem permissões, para que as regras da DDL continuem valendo durante a carga.

#### Acceptance Criteria

1. THE Script_Seed SHALL restringir-se, fora de comentários, aos comandos `BEGIN`, `COMMIT`, `TRUNCATE`, `INSERT`, `UPDATE`, `SELECT`, `WITH`, `SET LOCAL` e `DO`.
2. THE Script_Seed SHALL conter zero ocorrências, fora de comentários e de literais de texto, das palavras `CREATE`, `ALTER`, `DROP`, `GRANT`, `REVOKE`, `COMMENT`, `VACUUM`, `REINDEX` e `DISABLE TRIGGER`.
3. THE Script_Seed SHALL inserir os dados respeitando `NOT NULL`, `CHECK`, `UNIQUE`, chaves estrangeiras e gatilhos da DDL_Referencia, sem desativar nenhum deles e sem alterar `session_replication_role`.
4. THE Script_Seed SHALL fornecer valor por `OVERRIDING SYSTEM VALUE`, ou referenciar por consulta o identificador gerado, em cada coluna `GENERATED ALWAYS AS IDENTITY` da DDL_Referencia que o Script_Seed referencia.
5. THE Script_Seed SHALL gravar valores monetários com no máximo 2 casas decimais, conforme o domínio `dw_smdhc.valor_monetario`, e hashes com 128 caracteres hexadecimais minúsculos, conforme o domínio `dw_smdhc.hash_sha512`.
6. THE Script_Seed SHALL gravar cada linha de `d_credor`, de `d_dotacao` e das pontes `b_*` como versão ativa, com `versao = 1` quando a tabela tem versão, `valido_ate` nulo e `id_carga_fim` nulo, para satisfazer os gatilhos de sobreposição e as restrições de versão.

### Requirement 4: Limpeza e reexecução idempotente

**User Story:** Como mantenedor da demonstração, quero reaplicar o script quantas vezes for preciso e obter sempre o mesmo banco, para restaurar a demonstração sem recriar a estrutura.

#### Acceptance Criteria

1. WHEN o Script_Seed passa pelas travas, THE Script_Seed SHALL executar `TRUNCATE ... RESTART IDENTITY CASCADE` sobre todas as Tabelas_DW antes do primeiro `INSERT`, num único comando que lista todas as tabelas ou em comandos ordenados por dependência (fatos e pontes, depois dimensões, depois tabelas de controle).
2. THE Script_Seed SHALL nomear cada tabela do `TRUNCATE` com o prefixo `dw_smdhc.`, sem citar tabela de outro schema.
3. WHEN o `TRUNCATE` termina, THE Script_Seed SHALL conferir, antes do primeiro `INSERT`, que cada tabela base do Schema_DW tem zero linhas.
4. IF alguma tabela base do Schema_DW tem linhas depois do `TRUNCATE`, THEN THE Script_Seed SHALL executar `RAISE EXCEPTION` com o nome da tabela.
5. WHEN o Script_Seed é aplicado duas vezes seguidas, THE Banco_Demo SHALL ter, ao final da segunda aplicação, a mesma quantidade de linhas por tabela que tinha ao final da primeira.
6. WHEN o Script_Seed é aplicado duas vezes seguidas, THE Banco_Demo SHALL ter, ao final de cada aplicação, `controle_carga.id_carga` e `etl_requisicao.id_requisicao` com os mesmos valores, começando em 1.
7. WHEN o Banco_Demo contém, antes da aplicação, linhas que o Script_Seed não gera, THE Script_Seed SHALL remover essas linhas, de modo que o Estado_Pos_Seed contenha só as linhas do seed.

### Requirement 5: Catálogos, membros desconhecidos e calendário

**User Story:** Como mantenedor, quero que o script recrie os dados de catálogo que o clone `--schema-only` não traz, para que gatilhos, chaves estrangeiras e views funcionem como num banco recém-criado pela DDL.

#### Acceptance Criteria

1. THE Script_Seed SHALL inserir em `d_origem_dado` as 3 linhas `SOF_API`, `PAINEL` e `CADASTRO`, com as descrições da DDL_Referencia (L70 a L79).
2. THE Script_Seed SHALL inserir em `cfg_endpoint` as 31 linhas da DDL_Referencia (L81 a L163), com os mesmos códigos, origens, caminhos, listas de retorno, parâmetros obrigatórios e indicadores de paginação.
3. THE Script_Seed SHALL inserir os 30 Membros_Desconhecidos da DDL_Referencia, de modo que cada dimensão da seção 9 tenha exatamente 1 linha com chave substituta `-1`.
4. THE Script_Seed SHALL popular `d_tempo` com todas as datas de 2003-01-01 a 2100-12-31, sem data faltante, o que dá 35.794 linhas, a mesma faixa que a DDL_Referencia usa na L633. A carga usa a instrução do corpo de `popular_d_tempo` (L574 a L632), com argumentos `TIMESTAMP` em `generate_series`, para que o resultado não dependa do fuso horário da sessão.
5. THE Script_Seed SHALL garantir que cada data referenciada por chave estrangeira de um fato do seed exista em `d_tempo`.

### Requirement 6: Cargas e requisições sintéticas

**User Story:** Como mantenedor, quero cargas sintéticas bem-sucedidas e coerentes com os fatos, para que as views canônicas exponham os dados e o selo de competência apareça nas telas.

#### Acceptance Criteria

1. THE Script_Seed SHALL inserir de 2 a 3 Cargas_Sinteticas, todas com `status = 'SUCESSO'`, `finalizado_em` preenchido e `mensagem_erro` nula.
2. THE Script_Seed SHALL incluir ao menos 1 Carga_Sintetica de origem `PAINEL` e ao menos 1 de origem `SOF_API`.
3. WHERE o Script_Seed inclui uma Carga_Sintetica de origem `CADASTRO`, THE Script_Seed SHALL contar essa carga dentro do limite de 3 Cargas_Sinteticas.
4. THE Script_Seed SHALL gravar `codigo_execucao` único em cada Carga_Sintetica.
5. THE Script_Seed SHALL gravar `qtd_requisicoes` de cada Carga_Sintetica igual ao número de Requisicoes_Sinteticas da carga.
6. THE Script_Seed SHALL inserir cada Requisicao_Sintetica com `status_sof = 'OK'`, `finalidade = 'PUBLICACAO'` e `finalizado_em` preenchido, e nenhuma com `status_sof = 'PENDENTE'`.
7. THE Script_Seed SHALL gravar `metodo = 'FILE'` nas Requisicoes_Sinteticas de endpoints PAINEL e CADASTRO e `metodo = 'GET'` nas de endpoints SOF_API, e `http_status = 200` em cada Requisicao_Sintetica de `metodo = 'GET'`, porque `chk_requisicao_status_http` exige `http_status` de 200 a 299 em requisição `GET` com `status_sof = 'OK'`.
8. THE Script_Seed SHALL ligar cada fato a uma Requisicao_Sintetica cujo endpoint pertence ao Mapa_Fato_Endpoint da tabela do fato, e cuja carga tem a mesma origem do fato.
9. THE Script_Seed SHALL gravar em `parametros` de cada Requisicao_Sintetica todos os parâmetros obrigatórios do endpoint em `cfg_endpoint`, com valor escalar não vazio e igual a `ano_referencia` e a `mes_referencia` da requisição nas chaves de ano e de mês. Nas Requisicoes_Sinteticas dos endpoints PAINEL, que não têm parâmetro obrigatório, o Script_Seed SHALL gravar também `anoReferencia` e `mesReferencia`, como o ETL faz, para o gatilho de origem preencher `ano_referencia` e `mes_referencia`.
10. THE Script_Seed SHALL gravar `hash_parametros` de cada Requisicao_Sintetica como SHA-512 hexadecimal minúsculo de 128 caracteres.
11. THE Script_Seed SHALL deixar `erro_registro_carga` e `stg_raw_json` com zero linhas.
12. THE Script_Seed SHALL ligar cada contrato do seed, pela ponte `b_contrato_credor`, a uma Carga_Sintetica de `status = 'SUCESSO'` com a mesma origem do `f_contrato_snapshot` do contrato.

### Requirement 7: Estrutura organizacional e programática por exercício

**User Story:** Como analista, quero dois órgãos com unidades, programas, PAs e naturezas de despesa nos três exercícios, para que nomes e classificações apareçam em todos os anos.

#### Acceptance Criteria

1. THE Script_Seed SHALL criar, em cada Exercicios_Seed, exatamente 2 órgãos distintos em `d_orgao`, sem contar o Membro_Desconhecido, cada um com ao menos 1 unidade em `d_unidade`.
2. THE Script_Seed SHALL nomear um dos órgãos "Secretaria Municipal de Filosofia, Ciência e Tecnologia" (`sigla_orgao` `SMFCT`) e o outro "Fundo Municipal de Ética Algorítmica e Computação Aberta" (`sigla_orgao` `FMEACA`).
3. THE Script_Seed SHALL criar 2 linhas em `d_administracao`, uma "Administração Direta" e uma de fundos, e SHALL ligar cada dotação do primeiro órgão à Administração Direta e cada dotação do segundo órgão à administração de fundos, porque `d_orgao` não tem coluna de administração e `vw_dotacao_atual.desc_administracao` vem de `d_dotacao`.
4. THE Script_Seed SHALL atribuir aos dois órgãos `cod_orgao` diferentes de `08`, `78` e `90`, iguais nos três exercícios.
5. THE Script_Seed SHALL criar 1 empresa fictícia por exercício em `d_empresa`, sem nome de município real, e SHALL usá-la nos órgãos, nas dotações, nos empenhos e nos contratos.
6. THE Script_Seed SHALL criar linhas próprias de `d_orgao`, `d_unidade`, `d_projeto_atividade`, `d_natureza_despesa` e das demais dimensões anuais para cada um dos Exercicios_Seed, porque os gatilhos de ano exigem o mesmo exercício entre fato e dimensões.
7. THE Script_Seed SHALL criar, em cada Exercicios_Seed, ao menos 1 função, 1 subfunção, 1 programa, 1 fonte de recurso e 1 tipo de crédito orçamentário, todos diferentes do Membro_Desconhecido.
8. THE Script_Seed SHALL criar de 8 a 12 elementos de despesa distintos (`cod_elemento` diferente de `-1`) no conjunto dos Exercicios_Seed, com ao menos 8 em cada exercício, com códigos de 2 dígitos e descrições da classificação de natureza de despesa (por exemplo `30` Material de Consumo e `39` Outros Serviços de Terceiros - Pessoa Jurídica).
9. THE Script_Seed SHALL vincular cada natureza de despesa usada por dotação ou empenho a categoria, grupo, modalidade e elemento diferentes do Membro_Desconhecido, com os 6 primeiros dígitos de `cod_cta_desp_sof` iguais à concatenação de `cod_categoria`, `cod_grupo`, `cod_modalidade` e `cod_elemento` da própria natureza.
10. THE Script_Seed SHALL criar de 3 a 5 políticas em `d_politica` e de 2 a 4 coordenações em `d_coordenacao`, fictícias e com tema de Filosofia e Tecnologia, diferentes do Membro_Desconhecido.
11. WHEN `vw_catalogo_orgao_unidade`, `vw_catalogo_programatico` e `vw_catalogo_natureza_despesa` são consultadas para cada ano de Exercicios_Seed, THE Banco_Demo SHALL devolver ao menos 1 linha em cada uma.
12. WHERE o Script_Seed popula `d_emenda`, THE Script_Seed SHALL usar nomes de parlamentar e de entidade fictícios, sem dígitos.

### Requirement 8: Dotações de 2026

**User Story:** Como gestor, quero dotações de 2026 classificadas em Atividades, Folha e Emendas com saldos coerentes, para que a Visão Executiva, a árvore de PAs e a tela de emendas mostrem valores que fecham.

#### Acceptance Criteria

1. THE Banco_Demo SHALL conter, no Estado_Pos_Seed, de 18 a 22 linhas em `vw_dotacao_atual`, todas com `ano_execucao = 2026`, distribuídas entre os 2 órgãos, com ao menos 4 dotações por órgão.
2. THE Banco_Demo SHALL conter, entre essas linhas, de 12 a 14 Dotacao_Atividade, de 2 a 3 Dotacao_Folha e de 3 a 4 Dotacao_Emenda, classificadas pela Regra_Classificacao.
3. THE Script_Seed SHALL gravar em cada Dotacao_Emenda `ind_emnd_orcm = 'S'` e `cod_projeto_atividade` iniciado por `9`.
4. THE Script_Seed SHALL gravar em cada dotação que não é Dotacao_Emenda `ind_emnd_orcm` diferente de `S`, `sk_emenda = -1` e `cod_projeto_atividade` não iniciado por `9`.
5. THE Script_Seed SHALL gravar `cod_grupo = '1'` em cada Dotacao_Folha e `cod_grupo` diferente de `1` nas demais dotações.
6. THE Script_Seed SHALL gravar uma única competência de dotação, a Competencia_2026, em `f_dotacao_sof_snapshot`, com `data_extracao_fonte` igual a Data_Extracao_Seed, e nenhum fato de dotação do PAINEL para 2024 ou 2025.
7. THE Banco_Demo SHALL satisfazer o Invariante_Saldo em cada linha de `vw_dotacao_atual`.
8. THE Banco_Demo SHALL satisfazer as demais Regras_Coerencia_Dotacao em cada linha de `vw_dotacao_atual`.
9. THE Script_Seed SHALL preencher, em cada dotação, `vl_orcado_ano`, `vl_suplementado`, `vl_credito_especial`, `vl_credito_extraordinario`, `vl_reduzido`, `vl_suplementado_liquido`, `vl_orcado_atualizado`, `vl_congelado`, `vl_bloqueado_decreto`, `vl_descongelado`, `vl_congelado_liquido`, `vl_disponivel`, `vl_reservado_liquido`, `vl_total_empenhado_bruto`, `vl_total_cancelado_empenho`, `vl_empenhado_liquido`, `vl_liquidado`, `vl_pago_exercicio` e `vl_saldo_dotacao` com valor não nulo, usando `0.00` quando não há valor.
10. THE Banco_Demo SHALL ter, em 2026, soma maior que zero em cada uma das 8 métricas dos cartões (orçamento inicial, congelado, disponível, atualizado, empenhado, liquidado, pago e saldo) para cada um dos grupos Atividades, Folha e Emendas. O cartão "congelado" soma `vl_congelado_liquido`, então cada grupo, inclusive a Folha, precisa de `vl_congelado_liquido` maior que zero em ao menos uma dotação.
11. THE Script_Seed SHALL vincular cada dotação a órgão, unidade, função, subfunção, programa, PA, natureza, fonte de recurso, tipo de crédito, coordenação e política diferentes do Membro_Desconhecido, e gravar `cod_dotacao_formatado` não nulo e único, e `nk_dotacao` único no exercício (índice `uq_dotacao_ativa`).
12. THE Script_Seed SHALL gravar `cod_projeto_atividade` de 4 dígitos, diferente de `2803`, `3002` e `1220`.
13. THE Script_Seed SHALL gravar ao menos 14 PAs distintos em 2026, com descrições em que cada uma das 14 Figuras_Exemplo aparece em ao menos uma descrição e em que cada descrição contém ao menos uma palavra-chave de `pautaPorNome`, de modo que `pautaDe` devolva uma Pauta diferente de "Outras" para cada PA e que ao menos 5 Pautas distintas apareçam.

### Requirement 9: Despesa SOF de 2024 e 2025

**User Story:** Como gestor, quero totais mensais da API-SOF para 2024 e 2025 nos dois órgãos, para trocar de ano e de mês na Visão Executiva e ver a Evolução Anual com três pontos.

#### Acceptance Criteria

1. THE Banco_Demo SHALL conter, no Estado_Pos_Seed, em `vw_despesa_sof`, para cada ano de 2024 e 2025 e para cada um dos 2 órgãos, ao menos os meses 6, 9 e 12, com exatamente 1 linha por combinação de ano, mês e órgão.
2. THE Script_Seed SHALL gravar fatos de `f_despesa_sof_snapshot` somente de 2024 e 2025, de modo que `vw_despesa_sof` não tenha linha de 2026.
3. THE Script_Seed SHALL gravar cada fato de `f_despesa_sof_snapshot` com `cod_origem_dado = 'SOF_API'` e `data_competencia` no dia 1 do mês do fato, ligado a uma Requisicao_Sintetica do endpoint `despesas` cujos parâmetros `anoDotacao` e `mesDotacao` são iguais ao ano e ao mês do fato. Os dois fatos de órgão que compartilham uma mesma Requisicao_Sintetica recebem `ordinal_registro` 1 e 2, por causa de `uq_fso_requisicao_registro`.
4. THE Banco_Demo SHALL satisfazer as Regras_Coerencia_Despesa em cada linha de `vw_despesa_sof`.
5. THE Script_Seed SHALL gravar `val_orcado_inicial`, `val_disponivel`, `val_orcado_atualizado`, `val_empenhado_liquido`, `val_liquidado` e `val_pago_exercicio` com valor não nulo e maior que zero em cada linha de `vw_despesa_sof`.
6. WHEN os meses 6, 9 e 12 de um mesmo ano e órgão são comparados, THE Banco_Demo SHALL ter `val_empenhado_liquido`, `val_liquidado` e `val_pago_exercicio` estritamente crescentes com o mês, `val_orcado_inicial` igual nos três meses e `val_orcado_atualizado` não decrescente.
7. THE Banco_Demo SHALL ter, no mês 12, a soma dos 2 órgãos de `val_orcado_atualizado` de 2025 maior ou igual à de 2024, e a soma de `vl_orcado_atualizado` de `vw_dotacao_atual` em 2026 maior ou igual à de 2025.

### Requirement 10: Credores e fornecedores

**User Story:** Como analista, quero fornecedores fictícios com nomes temáticos, um credor de folha e dois credores pessoa física, para exercitar ranking, selo de folha e agrupamento LGPD.

#### Acceptance Criteria

1. THE Banco_Demo SHALL conter, no Estado_Pos_Seed, de 20 a 25 credores em `d_credor`, sem contar o Membro_Desconhecido, todos com `versao_ativa = TRUE` e `num_cpf_cnpj` distintos entre si.
2. THE Banco_Demo SHALL conter exatamente 2 Credor_PF, exatamente 1 Credor_Folha e ao menos 17 outros Credor_PJ.
3. THE Script_Seed SHALL incluir entre os Credor_PJ as 11 Razoes_Sociais_Exemplo e SHALL gravar nas demais razões sociais nomes de empresas com tema de Filosofia e Tecnologia, verificável por inspeção do texto.
4. THE Script_Seed SHALL gravar em cada Credor_PJ `txt_tipo_natureza = 'J'`, `num_cpf_cnpj` igual a um CNPJ_Sintetico e `txt_razao_social` não vazia.
5. THE Script_Seed SHALL gravar no Credor_Folha `txt_razao_social` iniciada por "Folha de Pagamento" e `num_cpf_cnpj = '99000019000103'`.
6. THE Script_Seed SHALL gravar em cada Credor_PF `txt_tipo_natureza = 'F'`, `num_cpf_cnpj` igual a um CPF_Invalido, `txt_nome_fantasia` nulo e `txt_razao_social` iniciada por "Pessoa Física Demonstração".

### Requirement 11: LGPD e dados sintéticos

**User Story:** Como encarregado de dados, quero garantia de que o banco público não contém CPF, CNPJ real nem dado copiado da base real, para publicar a demonstração sem risco de privacidade.

#### Acceptance Criteria

1. THE Banco_Demo SHALL conter em cada `num_cpf_cnpj` de 14 dígitos de `d_credor` um CNPJ_Sintetico.
2. THE Banco_Demo SHALL conter em cada `num_cpf_cnpj` de 11 dígitos de `d_credor` um CPF_Invalido, e os dois valores SHALL ser distintos entre si.
3. THE Banco_Demo SHALL conter `num_cpf_cnpj` de 11 dígitos somente nos 2 Credor_PF. Esta é a exceção explícita à regra de 11 dígitos, que vale para Texto_Descritivo e não para Identificador_Documental, como CNPJ e Numero_SEI.
4. THE Banco_Demo SHALL conter, em cada Texto_Descritivo, no máximo 10 dígitos consecutivos em qualquer posição.
5. THE Banco_Demo SHALL apresentar zero ocorrências do padrão de CPF formatado `NNN.NNN.NNN-NN` em qualquer coluna textual do Schema_DW.
6. THE Script_Seed SHALL escrever Numero_SEI em Texto_Descritivo somente no formato pontuado `NNNN.NNNN/NNNNNNN-N`.
7. WHEN `vw_catalogo_credor` é consultada, THE Banco_Demo SHALL devolver, para cada Credor_PF, `credor_exibicao = 'Pessoa Fisica'`, `cnpj_credor` nulo e `nome_fantasia_publico` nulo.
8. WHEN `vw_empenho_atual`, `vw_liquidacao` ou `vw_compromisso_pagar_atual` devolve linha de Credor_PF, THE Banco_Demo SHALL ter `credor_exibicao = 'Pessoa Fisica'` e `cnpj_credor` nulo nessa linha.
9. THE Banco_Demo SHALL apresentar zero ocorrências do valor de `num_cpf_cnpj` de cada Credor_PF em qualquer coluna de qualquer linha das Views_API, verificável por busca textual sobre `row_to_json` de cada linha.
10. THE Script_Seed SHALL conter todos os valores como literais ou como expressões determinísticas sobre literais, sem `COPY`, `dblink`, `postgres_fdw`, `pg_read_file` nem leitura de outro banco, arquivo ou serviço.
11. THE Script_Seed SHALL citar nomes de pessoas em Texto_Descritivo somente na forma das Figuras_Exemplo, verificável por inspeção do texto.

### Requirement 12: Empenhos e processos SEI

**User Story:** Como analista, quero notas de empenho distribuídas em 2024, 2025 e 2026 e agrupadas em processos SEI, para exercitar busca de processos, fornecedores, elementos de despesa e emendas.

#### Acceptance Criteria

1. THE Banco_Demo SHALL conter, no Estado_Pos_Seed, de 80 a 120 linhas em `vw_empenho_atual`, com `ano_empenho` em Exercicios_Seed e ao menos 20 linhas em cada exercício.
2. THE Script_Seed SHALL gravar uma única competência de empenhos por exercício (12/2024, 12/2025 e 11/2026) em `f_empenho_snapshot_mensal`, de modo que `vw_empenho_atual` exponha todos os empenhos inseridos.
3. THE Script_Seed SHALL gravar em cada empenho `cod_processo` de 16 dígitos sem pontuação, sem usar a sentinela `000000000000`, agrupando os empenhos em 25 a 35 Processo_SEI distintos.
4. THE Banco_Demo SHALL conter os 7 Processos_Exemplo, cada um com ao menos 2 empenhos e com todos os empenhos do processo em 2026.
5. THE Script_Seed SHALL gravar cada Processo_SEI com o ano do Numero_SEI (posições 5 a 8 dos 16 dígitos) menor ou igual ao menor `ano_empenho` dos empenhos do processo.
6. THE Banco_Demo SHALL ter ao menos 3 Processo_SEI com empenhos em 2 exercícios ou mais.
7. THE Script_Seed SHALL gravar `objeto` não vazio, em português, em cada empenho, e SHALL citar cada um dos 9 Conceitos_Exemplo em ao menos um `objeto`.
8. THE Script_Seed SHALL gravar, em cada Processo_Exemplo, ao menos um empenho cujo `objeto` cita a figura ou um dos termos associados da tabela de Processos_Exemplo.
9. THE Banco_Demo SHALL satisfazer as Regras_Coerencia_Empenho em cada linha de `vw_empenho_atual`.
10. THE Banco_Demo SHALL conter empenhos em cada uma das cinco situações que `situacao_empenho` calcula: `anulado`, `pago`, `pago_parcial`, `liquidado` e `empenhado`.
11. THE Script_Seed SHALL vincular cada empenho a um credor diferente do Membro_Desconhecido, de modo que cada Credor_PJ (inclusive o Credor_Folha) apareça em ao menos 1 empenho e cada Credor_PF em ao menos 2 empenhos.
12. THE Script_Seed SHALL vincular cada empenho do Credor_Folha a uma natureza de despesa com `cod_grupo = '1'`, e ao menos 2 empenhos do Credor_Folha a Dotacao_Folha de 2026.
13. THE Script_Seed SHALL vincular cada empenho a uma dotação do próprio ano do empenho, a uma natureza com `cod_elemento` diferente de `-1` e a uma política diferente do Membro_Desconhecido, de modo que nenhum empenho tenha `cod_elemento` nulo ou `-1`.
14. THE Banco_Demo SHALL conter empenhos em ao menos 6 elementos de despesa distintos em cada exercício.
15. THE Banco_Demo SHALL conter ao menos 4 empenhos de 2026 com `is_emenda_parlamentar` verdadeiro, ligados a ao menos 2 Dotacao_Emenda, e nenhum empenho de 2024 ou 2025 com `is_emenda_parlamentar` verdadeiro.
16. THE Banco_Demo SHALL ter, em cada dotação de 2026, as somas de `val_empenhado_liquido`, de liquidado total e de pago total dos empenhos vinculados menores ou iguais a `vl_empenhado_liquido`, `vl_liquidado` e `vl_pago_exercicio` da dotação.

### Requirement 13: Contratos e eventos

**User Story:** Como gestor de contratos, quero contratos vigentes e encerrados ligados aos processos e credores do seed, com eventos, para exercitar `/contratos` e as seções de contratos de `/sei` e `/fornecedores`.

#### Acceptance Criteria

1. THE Banco_Demo SHALL conter, no Estado_Pos_Seed, de 15 a 20 linhas em `vw_contrato_atual`, uma por `nk_contrato`.
2. THE Script_Seed SHALL gravar em cada contrato `cod_processo` igual a um Processo_SEI do seed e `ano_contrato` em Exercicios_Seed, com ao menos 2 valores distintos de `ano_contrato` no conjunto dos contratos.
3. THE Script_Seed SHALL ligar cada contrato, por `b_contrato_credor` ativo, a ao menos 1 Credor_PJ que tem empenho no processo do contrato, de modo que `cnpjs_credores` e `credores_pessoa_juridica` de `vw_contrato_atual` sejam não nulos em cada linha.
4. THE Banco_Demo SHALL ter ao menos 8 Credor_PJ distintos ligados a contratos.
5. THE Script_Seed SHALL gravar em cada contrato um `objeto` distinto dos demais, que cita ao menos uma Figura_Exemplo ou um Conceito_Exemplo.
6. THE Script_Seed SHALL gravar em cada contrato `data_assinatura`, `data_inicio_vigencia` e `data_fim_vigencia` não nulas, com `data_assinatura` menor ou igual a `data_inicio_vigencia`, esta menor ou igual a `data_fim_vigencia`, e `ano_contrato` igual ao ano de `data_assinatura`.
7. THE Banco_Demo SHALL ter ao menos 8 contratos Vigentes e ao menos 4 contratos Encerrados.
8. THE Script_Seed SHALL gravar `status` com o texto `Vigente` nos contratos Vigentes e `Encerrado` nos contratos Encerrados.
9. THE Banco_Demo SHALL ter ao menos 3 contratos em cada um dos 2 órgãos.
10. THE Banco_Demo SHALL ter, em cada contrato, `valor_principal` e `valor_assinado` maiores que zero, valor atual (`valor_principal + valor_aditamentos + valor_reajustes - valor_anulacao`) menor que R$ 10.000.000.000,00 e `valor_pago <= valor_liquidado <= valor_empenhado_liquido <= valor atual`.
11. THE Banco_Demo SHALL ter, em cada Processo_SEI que tem contrato, a soma de `val_empenhado_liquido` dos empenhos do processo menor ou igual à soma do valor atual dos contratos do processo.
12. THE Banco_Demo SHALL ter, em cada Processo_SEI com exatamente 1 contrato, `valor_empenhado_liquido`, `valor_liquidado` e `valor_pago` do contrato iguais às somas, sobre os empenhos do processo, de `val_empenhado_liquido`, do liquidado total e do pago total.
13. THE Banco_Demo SHALL conter de 3 a 10 linhas em `vw_contrato_evento`, ligadas a ao menos 3 contratos distintos, com ao menos 2 valores distintos de `tipo_evento` entre `ADITAMENTO`, `REAJUSTE`, `ANULACAO`, `HISTORICO`, `EVENTO_SOF` e `OUTRO`, `data_evento` entre `data_assinatura` do contrato e Data_Extracao_Seed, e `descricao` e `valor` não nulos.
14. THE Script_Seed SHALL vincular cada contrato a tipo, categoria e origem de contrato diferentes do Membro_Desconhecido, com ao menos 2 tipos de contrato distintos no conjunto.

### Requirement 14: Amostra de reservas, liquidações e compromissos a pagar

**User Story:** Como analista, quero poucas linhas de reservas, liquidações e compromissos a pagar ligadas aos processos do seed, para que o detalhe de `/sei` mostre todas as suas seções.

#### Acceptance Criteria

1. THE Banco_Demo SHALL conter, no Estado_Pos_Seed, de 3 a 10 linhas em cada uma de `vw_reserva_atual`, `vw_liquidacao` e `vw_compromisso_pagar_atual`.
2. THE Script_Seed SHALL gravar em cada reserva `cod_processo` igual a um Processo_SEI do seed, `historico_reserva` em português e `vl_transferido_reserva` igual a `0.00`, com `vl_saldo_reserva = vl_reservado - vl_cancelado_reserva - vl_empenhado` maior ou igual a zero.
3. THE Script_Seed SHALL gravar uma única competência de reservas por exercício, de modo que `vw_reserva_atual` exponha todas as reservas inseridas.
4. THE Script_Seed SHALL ligar cada liquidação a um empenho do seed, de modo que o par `ano_empenho` e `cod_empenho` exista em `vw_empenho_atual`, com `cod_processo` igual ao do empenho, `vl_liquido` maior que zero e `data_movimento` não anterior à `data_emissao` do empenho.
5. THE Banco_Demo SHALL ter, em cada empenho, a soma de `vl_liquido` das liquidações do empenho menor ou igual ao liquidado total do empenho.
6. THE Script_Seed SHALL ligar cada compromisso a pagar a um empenho do seed, com `processo_empenho` igual ao `cod_processo` do empenho, o credor do empenho, `data_vencimento` não anterior a `data_emissao`, e `val_documento`, `val_cancelado` e `val_pago` não nulos, com `val_em_aberto` maior ou igual a zero.
7. THE Banco_Demo SHALL ter ao menos 3 Processo_SEI que, para um mesmo `ano_empenho`, exibem ao menos 1 item em cada uma das quatro seções do detalhe: reservas, liquidações, compromissos a pagar e contratos.

### Requirement 15: Datas e competência

**User Story:** Como mantenedor, quero datas fixas e reproduzíveis, com apenas a vigência dos contratos vigentes relativa a hoje, para que a demonstração seja a mesma a cada aplicação e os contratos vigentes continuem vigentes.

#### Acceptance Criteria

1. THE Script_Seed SHALL gravar como valores fixos todas as datas e instantes de fatos, de cargas e de requisições, com exceção de `data_fim_vigencia` dos contratos Vigentes.
2. THE Script_Seed SHALL preencher explicitamente cada coluna de data ou instante de negócio que a DDL_Referencia preenche por padrão com `CURRENT_DATE` ou `CURRENT_TIMESTAMP` (`data_inicial`, `data_final`, `data_extracao_fonte`, `data_referencia`, `extraido_em`, `iniciado_em` e `valido_de`), sem depender do padrão.
3. THE Script_Seed SHALL gravar `data_fim_vigencia` de cada contrato Vigente como `CURRENT_DATE` mais um número inteiro de dias maior ou igual a 30.
4. THE Script_Seed SHALL gravar `data_assinatura`, `data_publicacao`, `data_inicio_vigencia` e `data_fim_vigencia` dos contratos Encerrados como datas fixas, com `data_fim_vigencia` anterior a 2026-12-01.
5. THE Script_Seed SHALL gravar a Competencia_2026 em todo fato de dotação, de empenho e de reserva de 2026, e as competências 12/2024 e 12/2025 nos fatos de empenho e de reserva de 2024 e 2025.
6. THE Script_Seed SHALL gravar `data_extracao_fonte` igual a Data_Extracao_Seed em cada fato de dotação, de modo que o maior `data_extracao_fonte` de `vw_dotacao_atual` seja `2026-12-01`.
7. THE Script_Seed SHALL gravar `data_inicial` e `data_final` de cada fato de dotação como datas fixas, com `data_inicial` menor ou igual a `data_final` e esta menor ou igual a Data_Extracao_Seed.
8. THE Script_Seed SHALL gravar `iniciado_em` e `finalizado_em` das Cargas_Sinteticas e das Requisicoes_Sinteticas como instantes fixos de 2026-12-01 no fuso `America/Sao_Paulo`, com `finalizado_em` não anterior a `iniciado_em`.
9. THE Script_Seed SHALL gravar as datas de ocorrência dos fatos (emissão, movimento, pagamento, assinatura, publicação e evento) não posteriores a Data_Extracao_Seed.
10. WHEN o Script_Seed é aplicado em dois dias diferentes, THE Banco_Demo SHALL diferir entre as duas aplicações somente em `data_fim_vigencia` dos contratos Vigentes e nas colunas de auditoria `criado_em` e `atualizado_em`.

### Requirement 16: Cobertura das views de `api_smdhc`

**User Story:** Como desenvolvedor da API, quero que as 22 views respondam sem erro e que as views das telas tenham linhas, para que nenhuma rota do painel receba vazio onde há tela.

#### Acceptance Criteria

1. WHEN `SELECT * FROM api_smdhc.<view> LIMIT 1` é executado sobre cada uma das 22 Views_API no Estado_Pos_Seed, THE Banco_Demo SHALL responder sem erro.
2. THE Banco_Demo SHALL devolver ao menos 1 linha em cada uma das Views_Com_Tela.
3. THE Banco_Demo SHALL devolver ao menos 1 linha em cada uma das Views_Derivadas, com `vw_catalogo_credor` devolvendo de 20 a 25 linhas.
4. WHERE uma view pertence às Views_Opcionais, THE Banco_Demo SHALL responder sem erro, com zero ou mais linhas.
5. THE Banco_Demo SHALL devolver de `vw_execucao_orgao`, para 2026, uma linha por órgão do seed, e de `vw_catalogo_orgao_unidade` ao menos 1 linha por órgão em cada exercício de Exercicios_Seed.
6. THE Banco_Demo SHALL devolver de `vw_empenho_mensal` ao menos tantas linhas quanto `vw_empenho_atual`.
7. THE Banco_Demo SHALL devolver cada chave natural uma única vez: `nk_dotacao` em `vw_dotacao_atual`, `nk_empenho` em `vw_empenho_atual`, `nk_contrato` em `vw_contrato_atual` e `nk_compromisso` em `vw_compromisso_pagar_atual`.

### Requirement 17: Tela Visão Executiva (`/`)

**User Story:** Como gestor, quero trocar de ano e de mês na Visão Executiva e ver cartões, quebra por grupo, árvore de PAs e selo de competência, para demonstrar o painel com dados completos nos três exercícios.

#### Acceptance Criteria

1. WHEN `GET /v1/dashboard/filtros` é chamada sobre o Estado_Pos_Seed, THE API_Leitura SHALL devolver em `anos` exatamente os anos 2026, 2025 e 2024, nessa ordem, com `fonte = 'dotacao'` (Fonte_Dotacao) em 2026 e `fonte = 'despesa_sof'` (Fonte_Despesa_SOF) em 2025 e 2024.
2. WHEN `GET /v1/dashboard/filtros` é chamada, THE API_Leitura SHALL devolver `meses_disponiveis` de 2025 e de 2024 contendo os meses 6, 9 e 12.
3. WHEN `GET /v1/dashboard/filtros` é chamada, THE API_Leitura SHALL devolver para 2026 `competencia` com `ano_execucao = 2026`, `mes_referencia = 11` e `data_extracao_fonte = 2026-12-01`, e ao menos 14 itens em `projetos_atividades`.
4. WHEN `GET /v1/dashboard/filtros` é chamada, THE API_Leitura SHALL devolver em `orgaos` de cada um dos 3 anos os 2 órgãos do seed com `desc_orgao` preenchido.
5. WHEN `GET /v1/dashboard/kpis?ano_execucao=2026` é chamada, THE API_Leitura SHALL responder 200 com `fonte = 'dotacao'`, os 8 cartões e, em cada cartão, `quebra.atividades`, `quebra.folha` e `quebra.emendas` maiores que zero.
6. WHEN `GET /v1/dashboard/kpis` é chamada com `ano_execucao` 2024 ou 2025 e `mes_referencia` 6, 9 ou 12, THE API_Leitura SHALL responder 200 com `fonte = 'despesa_sof'`, `total` maior que zero nos cartões `orcamento_inicial`, `disponivel`, `atualizado`, `empenhado`, `liquidado` e `pago`, e 2 itens em `por_orgao`.
7. WHEN `GET /v1/dashboard/kpis` é chamada para um mesmo ano de `despesa_sof` com `mes_referencia` 6, 9 e 12, THE API_Leitura SHALL devolver `total` de `empenhado`, `liquidado` e `pago` estritamente crescente com o mês.
8. WHEN `GET /v1/dashboard/dotacoes-arvore?ano_execucao=2026` é chamada, THE API_Leitura SHALL responder 200 com `disponivel = true` e ao menos 14 itens em `projetos_atividades`, cada um com ao menos 1 item em `naturezas`.
9. WHEN `GET /v1/dashboard/kpis` é chamada para qualquer combinação de ano e mês de `GET /v1/dashboard/filtros`, THE API_Leitura SHALL responder 200, sem o erro 500 de linhas sobrepostas de `vw_despesa_sof`.
10. WHEN a rota `/` é aberta no ano 2026, THE Painel SHALL exibir o Selo_Competencia `Competência 11/2026 · extraída em 01/12/2026`.
11. WHEN a rota `/` é aberta em 2024 ou 2025 com o mês 6, 9 ou 12, THE Painel SHALL exibir o Selo_Competencia `Competência MM/AAAA`, sem data de extração.
12. WHEN o usuário troca o ano ou o mês em `/`, THE Painel SHALL atualizar cartões e quebra sem erro e sem estado vazio nos 3 anos e, em 2024 e 2025, nos meses 6, 9 e 12.
13. WHEN o filtro de temática de `/` é aberto no ano 2026, THE Painel SHALL listar ao menos 5 Pautas distintas e SHALL classificar cada PA de 2026 numa Pauta diferente de "Outras".

### Requirement 18: Tela Processo SEI (`/sei`)

**User Story:** Como analista, quero buscar processos SEI por número e por texto e ver empenhos, reservas, liquidações, compromissos e contratos, para demonstrar o rastreio de um processo de ponta a ponta.

#### Acceptance Criteria

1. WHEN `GET /v1/dashboard/processos` é chamada sem `q`, THE API_Leitura SHALL devolver 8 itens, que é o limite padrão.
2. WHEN `GET /v1/dashboard/processos?q=<número>` é chamada com cada um dos 7 Processos_Exemplo, em 16 dígitos ou formatado, THE API_Leitura SHALL devolver o processo correspondente em `itens`.
3. WHEN `GET /v1/dashboard/processos?q=<texto>` é chamada com cada um dos 9 Conceitos_Exemplo, THE API_Leitura SHALL devolver ao menos 1 processo.
4. WHEN `GET /v1/dashboard/processos/{cod_processo}` é chamada para cada Processo_Exemplo, THE API_Leitura SHALL responder 200 com `avisos` vazio, `resumo.saldo_a_pagar` maior ou igual a zero e, em `processo`, ao menos 1 item em `projetos_atividades`, em `elementos` e em `politicas`.
5. WHEN a mesma rota é chamada para os 3 ou mais processos do Requirement 14, critério 7, THE API_Leitura SHALL devolver `reservas`, `liquidacoes`, `compromissos_a_pagar` e `contratos` com `disponivel = true` e ao menos 1 item em cada seção.
6. WHEN a mesma rota é chamada para um processo com contrato, THE API_Leitura SHALL devolver `resumo.valor_contrato` não nulo e `resumo.pressao` maior ou igual a zero.
7. WHEN a mesma rota é chamada para um Processo_SEI com empenhos em 2 exercícios, THE API_Leitura SHALL devolver `processo.anos_empenho` com os 2 anos e SHALL aceitar `ano_empenho` de cada um deles.
8. WHEN o detalhe de um processo traz empenho de Credor_PF, THE API_Leitura SHALL devolver `cnpj_credor` nulo nesse empenho, e THE Painel SHALL exibir `CPF protegido (LGPD)` como documento do credor.
9. WHEN a rota `/sei` abre um dos processos do critério 5, THE Painel SHALL exibir as tags "Projetos / Atividades", "Elementos de Despesa" e "Políticas Públicas" preenchidas, o resumo financeiro e as seções Reservas, Liquidações, Compromissos a pagar e Contratos com contagem maior que zero.

### Requirement 19: Tela Fornecedores (`/fornecedores`)

**User Story:** Como analista, quero ver fornecedores agregados com selo de folha, grupo de pessoa física e contratos, para demonstrar ranking, tags de elemento e proteção de CPF.

#### Acceptance Criteria

1. WHEN `GET /v1/dashboard/fornecedores?limite=100` é chamada sem `ano_empenho`, THE API_Leitura SHALL devolver `total` igual ao número de Credor_PJ com empenho (inclusive o Credor_Folha) mais 1 item único para os 2 Credor_PF, e `anos_disponiveis` contendo 2024, 2025 e 2026.
2. WHEN a mesma rota é chamada, THE API_Leitura SHALL devolver exatamente 1 item com `pessoa_fisica = true`, `cnpj` nulo, `nome = 'Pessoa física (CPF protegido)'` e `quantidade_empenhos` igual ao número de empenhos dos 2 Credor_PF.
3. WHEN a mesma rota é chamada, THE API_Leitura SHALL devolver exatamente 1 item com `folha_pagamento = true`, o de `cnpj = '99000019000103'`.
4. WHEN a mesma rota é chamada com `ano_empenho` 2024, 2025 e 2026, THE API_Leitura SHALL devolver, em cada ano, ao menos 10 itens com `empenhado`, `liquidado` e `pago` maiores que zero.
5. WHEN a mesma rota é chamada com `ano_empenho` 2024, 2025 e 2026, THE API_Leitura SHALL devolver em `tags`, em cada ano, ao menos 6 elementos de despesa, sem nenhuma tag com `cod_elemento = '-1'`.
6. WHEN a mesma rota é chamada com `apenas_pagos=true`, THE API_Leitura SHALL devolver ao menos 10 itens.
7. WHEN a mesma rota é chamada, THE API_Leitura SHALL devolver `politica_principal` e `projeto_atividade_principal` não nulos em cada item que não é o grupo de pessoa física.
8. WHEN `GET /v1/dashboard/fornecedores/{cnpj}` é chamada para cada CNPJ de Credor_PJ ligado a contrato, THE API_Leitura SHALL devolver `contratos.disponivel = true` e ao menos 1 item em `contratos.itens`, e o conjunto dessas respostas SHALL conter ao menos 1 item com `situacao_vigencia = 'vigente'` e ao menos 1 com `situacao_vigencia = 'encerrado'`.
9. WHEN a rota `/fornecedores` exibe o Credor_Folha, THE Painel SHALL exibir o selo "Folha de pagamento".
10. WHEN a rota `/fornecedores` exibe o grupo dos Credor_PF, THE Painel SHALL exibir o título `CPF protegido (LGPD)` e nenhum documento de 11 dígitos.

### Requirement 20: Tela Emendas (`/emendas`)

**User Story:** Como gestor, quero ver as emendas de 2026 com os valores de dotação e as notas de empenho vinculadas, para demonstrar o acompanhamento de emendas.

#### Acceptance Criteria

1. WHEN `GET /v1/dotacao_atual?is_emenda_parlamentar=true&limite=1000&incluir_total=true` é chamada, THE API_Leitura SHALL devolver `total` de 3 a 4 e o mesmo número de itens, todos com `ano_execucao = 2026`, `ind_emnd_orcm = 'S'` e `cod_projeto_atividade` iniciado por `9`.
2. WHEN `GET /v1/dashboard/emendas/empenhos` é chamada sem filtros, THE API_Leitura SHALL devolver `total` maior ou igual a 4, itens de ao menos 2 valores distintos de `cod_projeto_atividade`, todos iniciados por `9`, e `totais.empenhado` maior que zero.
3. WHEN a mesma rota é chamada com o `cod_projeto_atividade` de cada Dotacao_Emenda que tem empenho vinculado, THE API_Leitura SHALL devolver ao menos 1 item.
4. WHEN a rota `/emendas` é aberta, THE Painel SHALL exibir o Selo_Competencia `Competência 11/2026 · extraída em 01/12/2026` e a lista com 3 a 4 emendas.
5. WHEN a rota `/emendas` abre o detalhe de uma emenda com empenho vinculado, THE Painel SHALL exibir a lista de notas de empenho vinculadas.
6. THE Painel SHALL exibir a coordenação de cada emenda com a descrição de uma coordenação do seed, e não o texto "Não informada".

### Requirement 21: Tela Contratos (`/contratos`)

**User Story:** Como gestor de contratos, quero listar contratos, filtrar por ano e órgão e ver eventos, para demonstrar a gestão de contratos vigentes e encerrados.

#### Acceptance Criteria

1. WHEN `GET /v1/contrato_atual?limite=100&incluir_total=true` é chamada, THE API_Leitura SHALL devolver `total` de 15 a 20.
2. WHEN `GET /v1/contrato_atual` é chamada com cada valor de `ano_contrato` presente no seed, THE API_Leitura SHALL devolver ao menos 1 contrato, e com `cod_orgao` de cada um dos 2 órgãos SHALL devolver ao menos 3 contratos.
3. THE API_Leitura SHALL devolver, em cada contrato de `GET /v1/contrato_atual`, `numero_original_contrato`, `objeto`, `credores_pessoa_juridica`, `cod_origem_dado`, `status`, `data_assinatura`, `data_inicio_vigencia`, `data_fim_vigencia` e `valor_assinado` não nulos.
4. WHEN `GET /v1/contrato_evento?nk_contrato=<nk>` é chamada para cada um de ao menos 3 contratos do seed, THE API_Leitura SHALL devolver ao menos 1 evento.
5. WHEN a rota `/contratos` é aberta, THE Painel SHALL listar contratos com `data_fim_vigencia` anterior e contratos com `data_fim_vigencia` posterior a Data_Servidor, oferecer o filtro de ano com ao menos 2 anos e o filtro de órgão com os 2 órgãos, e exibir os eventos no detalhe de um contrato que os tem.

### Requirement 22: Telas de relatórios (`/relatorios` e `/relatorios/ver`)

**User Story:** Como gestor, quero montar e visualizar relatórios com os nove blocos em qualquer dos três anos, para demonstrar o construtor e a visualização sem blocos vazios.

#### Acceptance Criteria

1. WHEN `/relatorios` ou `/relatorios/ver` renderiza um relatório com os nove Blocos_Relatorio, Recorte de 2026 e nenhum filtro de órgão, THE Painel SHALL exibir dados em cada um dos nove blocos, sem estado "sem dados" e sem erro.
2. WHEN o bloco `composicao_grupo` é exibido em 2026 para cada uma das 8 métricas, THE Painel SHALL exibir as 3 fatias Atividades, Folha e Emendas, cada uma com valor maior que zero.
3. WHEN o bloco `execucao_orgao` é exibido em 2026, e em 2024 e 2025 com o mês 12, THE Painel SHALL exibir os 2 órgãos do seed, cada um com `empenhado` maior que zero.
4. WHEN o bloco `mapa_pas` é exibido em 2026, THE Painel SHALL exibir ao menos 14 PAs com `orcado_atualizado` maior que zero e uma legenda com ao menos 5 temáticas.
5. WHEN o bloco `ranking_fornecedores` é exibido em 2024, 2025 e 2026, para cada métrica entre `empenhado`, `liquidado` e `pago` e com `limite` 10, THE Painel SHALL exibir 10 fornecedores.
6. WHEN o bloco `ranking_fornecedores` é exibido em 2026 pela métrica `empenhado` e `limite` 10, THE Painel SHALL exibir entre os 10 fornecedores o Credor_Folha com o selo "Folha de pagamento" e o grupo dos Credor_PF com o rótulo `CPF protegido (LGPD)`.
7. WHEN o bloco `elementos_despesa` é exibido em 2024, 2025 e 2026, THE Painel SHALL exibir ao menos 6 elementos, sem o rótulo "Elemento não informado".
8. WHEN o bloco `evolucao_anual` é exibido, THE Painel SHALL exibir 3 pontos, 2024, 2025 e 2026, com `empenhado`, `liquidado` e `pago` maiores que zero em cada ponto.
9. WHEN o Recorte é 2024 ou 2025 com o mês 6, 9 ou 12, THE Painel SHALL exibir dados nos blocos `resumo_executivo`, `execucao_orcamentaria`, `execucao_orgao`, `ranking_fornecedores`, `elementos_despesa` e `evolucao_anual`.
10. WHEN o Recorte é 2024 ou 2025, THE Painel SHALL exibir nos blocos `composicao_grupo` e `mapa_pas` o aviso de que a Fonte_Despesa_SOF não tem quebra nem árvore, comportamento previsto do Painel que não indica falha do seed.
11. WHEN o Recorte filtra um único órgão, THE Painel SHALL exibir valores maiores que zero em `resumo_executivo` e em `execucao_orcamentaria` em 2026 e, com o mês 12, em 2024 e 2025, para cada um dos 2 órgãos.
12. WHEN `/relatorios/ver` renderiza um relatório de 2026, THE Painel SHALL exibir o selo de competência com a competência de novembro de 2026 (11/2026) e a extração da fonte em 01/12/2026.

### Requirement 23: Autoverificação antes do COMMIT

**User Story:** Como responsável pelo banco, quero que o próprio script confira o resultado e aborte em caso de desvio, para que um seed incorreto nunca seja confirmado no banco de demonstração.

#### Acceptance Criteria

1. THE Autoverificacao SHALL executar depois do último `INSERT` do Script_Seed e antes do `COMMIT;`, num bloco `DO $$ ... $$` em PL/pgSQL.
2. IF qualquer verificação da Autoverificacao falha, THEN THE Autoverificacao SHALL executar `RAISE EXCEPTION` com o nome da verificação e a quantidade de linhas em desacordo, impedindo o `COMMIT`.
3. THE Autoverificacao SHALL conferir o Invariante_Saldo e as demais Regras_Coerencia_Dotacao em cada linha de `vw_dotacao_atual`.
4. THE Autoverificacao SHALL conferir as Regras_Coerencia_Despesa em cada linha de `vw_despesa_sof` e as Regras_Coerencia_Empenho em cada linha de `vw_empenho_atual`.
5. THE Autoverificacao SHALL conferir que cada `num_cpf_cnpj` de 14 dígitos de `d_credor` é um CNPJ_Sintetico, calculando os dois dígitos verificadores no próprio bloco, sem criar função.
6. THE Autoverificacao SHALL conferir que os 2 Credor_PF têm CPF_Invalido, calculando os dígitos verificadores de CPF no próprio bloco.
7. THE Autoverificacao SHALL conferir que nenhum Texto_Descritivo contém CPF formatado nem 11 ou mais dígitos consecutivos, excluindo `d_credor.num_cpf_cnpj` e as demais colunas Identificador_Documental.
8. THE Autoverificacao SHALL conferir as faixas de volume do pedido: 2 órgãos por exercício, 18 a 22 dotações, 12 a 14 Dotacao_Atividade, 2 a 3 Dotacao_Folha, 3 a 4 Dotacao_Emenda, 20 a 25 credores, 8 a 12 elementos de despesa, 80 a 120 empenhos, 25 a 35 Processo_SEI, 15 a 20 contratos e 2 a 3 Cargas_Sinteticas.
9. THE Autoverificacao SHALL conferir que cada uma das Views_Com_Tela e das Views_Derivadas devolve ao menos 1 linha e que cada uma das 22 Views_API responde sem erro.
10. THE Autoverificacao SHALL conferir a Competencia_2026, o maior `data_extracao_fonte` igual a `2026-12-01`, os meses 6, 9 e 12 de 2024 e 2025 em `vw_despesa_sof` e a ausência de linhas de despesa SOF em 2026.
11. THE Autoverificacao SHALL conferir que as Cargas_Sinteticas têm `status = 'SUCESSO'` e que nenhuma Requisicao_Sintetica tem `status_sof` diferente de `OK`.
12. THE Autoverificacao SHALL conferir o mascaramento dos Credor_PF em `vw_catalogo_credor` e em `vw_empenho_atual`.
13. THE Autoverificacao SHALL conferir a presença dos 7 Processos_Exemplo e a ligação de cada contrato a um Processo_SEI e a um Credor_PJ com empenho nesse processo.
14. THE Autoverificacao SHALL identificar as linhas em desacordo por chave substituta ou por código de negócio, sem incluir `num_cpf_cnpj` nem outro documento na mensagem.
15. WHEN todas as verificações passam, THE Autoverificacao SHALL emitir uma mensagem `RAISE NOTICE` com a quantidade de linhas inseridas por tabela.

### Requirement 24: Volume enxuto e tempo de execução

**User Story:** Como mantenedor, quero um seed pequeno que aplica rápido numa EC2 com pouca RAM, para reaplicar a demonstração a qualquer momento sem esperar.

#### Acceptance Criteria

1. THE Script_Seed SHALL inserir no máximo 3.000 linhas, sem contar `d_tempo`.
2. WHEN o Script_Seed é aplicado na instância do Banco_Demo, THE Script_Seed SHALL concluir em até 30 segundos, medidos com `\timing` do `psql`.

### Requirement 25: Relatório final com contagens e comandos de verificação

**User Story:** Como usuário, quero um relatório final com as contagens por tabela, o resultado da revisão e os comandos de verificação, para aplicar o script e conferir o resultado sem reler o código.

#### Acceptance Criteria

1. THE Relatorio_Final SHALL listar, para cada uma das 55 Tabelas_DW, a quantidade de linhas que o Script_Seed insere, contada no texto do script, com `0` nas tabelas que ficam vazias, e o total geral.
2. THE Relatorio_Final SHALL afirmar que o Script_Seed não foi executado contra nenhum banco e informar a branch `dev`, sem commit e sem push, com o resultado de `git status`.
3. THE Relatorio_Final SHALL registrar o resultado da Verificacao_Estatica em cinco itens: tipos, chaves estrangeiras, `NOT NULL`, colunas das views e Invariante_Saldo.
4. THE Relatorio_Final SHALL informar o comando de aplicação recomendado: `psql -v ON_ERROR_STOP=1 -U demo_admin -d painel_demo -f scripts/seed_painel_demo.sql`.
5. THE Relatorio_Final SHALL listar comandos SQL de verificação pós-aplicação para contagem por tabela, Invariante_Saldo, CNPJ_Sintetico, texto sem CPF e sem 11 dígitos, mascaramento dos Credor_PF, linhas em cada uma das Views_Com_Tela, presença dos 7 Processos_Exemplo e maior `data_extracao_fonte`.
6. THE Relatorio_Final SHALL listar uma chamada `curl` à API_Leitura para cada rota de dados citada nos Requirements 17 a 22.
7. THE Relatorio_Final SHALL listar uma conferência manual para cada uma das sete rotas do Painel.
8. THE Relatorio_Final SHALL registrar as premissas desta spec que o usuário pode revisar, o risco residual de que a inexistência dos CNPJs sintéticos não pode ser provada sem consulta externa, e as decisões sobre a carga CADASTRO, `d_emenda` e `sigla_orgao`.

# Arquitetura do `smdhc_etl`

Este documento descreve a arquitetura em camadas do pacote `smdhc_etl`, os contratos verificados estaticamente pelo `import-linter`, a separação de papéis e pools de conexão no PostgreSQL, o mapeamento das invariantes do Data Warehouse (`dw_smdhc` v5.1.0) para mecanismos do código e as principais decisões arquiteturais.

---

## 1. Visão Geral e Camadas

O pacote `smdhc_etl` tem duas responsabilidades complementares sobre o mesmo banco PostgreSQL 17+ (acessado por conexão TCP direta dentro da VPC da AWS):

1. **Extração, Transformação e Carga (ETL):** extrair dados da API-SOF v4 (24 endpoints `SOF_API`) e dos arquivos CSV exportados do Painel Orçamentário (4 endpoints `PAINEL`), normalizar e validar cada registro sem perda de precisão e gravar dimensões, fatos, pontes e trilha de auditoria no schema privado `dw_smdhc`.
2. **API HTTP:** expor as **22 views** do schema público `api_smdhc` (`/v1/{recurso}`) e as rotas `/v1/dashboard/*`, que agregam essas views, pelo pool de conexão estritamente somente leitura, em `127.0.0.1`. Expõe também o painel de ETL (`/painel`), que lê `dw_smdhc` pelo pool de escrita. É a única exceção ao caminho de leitura, e está descrita na seção 3.

### Diagrama de Camadas

```mermaid
flowchart TB
  api["api (FastAPI, 127.0.0.1)"] --> bootstrap
  cli["cli (smdhc-etl)"] --> bootstrap
  bootstrap --> pipelines & services
  pipelines --> audit
  services --> audit
  pipelines --> extractors & transformers
  audit --> db
  extractors & transformers & db --> utils --> domain --> errors
  config --> errors
  db -- "pool escrita: login de SMDHC_DB_ESCRITA_USUARIO ∈ service_role" --> DW[("dw_smdhc (55 tabelas)")]
  db -- "pool leitura: login de SMDHC_DB_LEITURA_USUARIO ∈ authenticated, read-only" --> V[("api_smdhc (22 views)")]
```

### Fluxo de Acesso pelo Navegador

```mermaid
flowchart LR
  nav["Navegador (front-end-next)"] -->|"/api/smdhc/*"| next["Next 16 (rewrites de next.config.ts)"]
  next -->|"/api/smdhc/v1/* e /api/smdhc/saude/*"| api["FastAPI em 127.0.0.1:8000"]
  next -->|"/api/smdhc/painel/api/*"| api
  api -->|"pool de leitura (SMDHC_DB_LEITURA_USUARIO, read-only)"| V[("api_smdhc: 22 views")]
  api -->|"pool de escrita (SMDHC_DB_ESCRITA_USUARIO), só o painel"| DW[("dw_smdhc")]
```

- **Proxy, sem CORS:** o navegador só chama o próprio Next, na mesma origem. Os rewrites (`/api/smdhc/saude/:path*`, `/api/smdhc/v1/:path*` e `/api/smdhc/painel/api/:path*`) encaminham para `SMDHC_API_URL` (padrão `http://127.0.0.1:8000`). `api_cors_origens` fica vazio por padrão, e o middleware CORS só é montado quando há origem configurada (`smdhc_etl.api.app`).
- **Sem `NEXT_PUBLIC_API_URL`:** o código do front usa o caminho relativo `/api/smdhc`. A URL da API existe só no servidor do Next. Os rewrites são gravados no build, então mudar `SMDHC_API_URL` exige novo `npm run build`.
- **Quem tem credencial:** o front não tem nenhuma. A API tem o login de leitura, restrito a `api_smdhc`, e o login de escrita, usado só pelo painel e aberto na primeira consulta de `/painel/api/*`.

### Responsabilidades por Camada

| Camada | Módulos | Responsabilidade | Pode importar do pacote |
| --- | --- | --- | --- |
| `errors` | `smdhc_etl.errors` | Hierarquia única de exceções (`ErroSmdhcEtl` e subclasses). | Nada do pacote |
| `config` | `smdhc_etl.config` | Configuração tipada via `pydantic-settings` (prefixo `SMDHC_`, `SecretStr` para segredos). | `errors` |
| `domain` | `enums`, `tipos`, `catalogo`, `dimensoes`, `modelos` | Tipos estritos (`ValorMonetario`, `HashSha512`, `Competencia`), enums espelhados dos `CHECK`s do DDL, catálogo dos 31 endpoints (`ESPECIFICACOES`), registro das 30 dimensões com membro `-1` (`DIMENSOES`) e DTOs imutáveis. | `errors` |
| `utils` | `hashes`, `parsers`, `emendas`, `lgpd` | JSON canônico determinístico, SHA-512, parsers de formato das fontes para tipos do DW e máscara de CPF para a saída da API. | `domain`, `errors` |
| `extractors` | `base`, `sof_api_modelos`, `sof_api`, `painel_csv` | Clientes de leitura da API-SOF v4 e dos arquivos CSV do Painel, produzindo `PaginaBruta`. | `utils`, `domain`, `config`, `errors` |
| `transformers` | `base`, `registros_painel`, `registros_sof`, `dimensions`, `facts`, `registro` | Validação de registros brutos e transformação pura (sem I/O) em `MembroDimensao`, linhas de fato/ponte e `RegistroRejeitado`. | `utils`, `domain`, `errors` |
| `db` | `pools`, `sql`, `schema_dw`, `schema_api`, `uow`, `repositorios/*` | Pools `psycopg_pool`, metadados SQLAlchemy Core (`dw_smdhc` e `api_smdhc`), compilador SQL, `UnidadeDeTrabalho` e repositórios `psycopg`. | `utils`, `domain`, `config`, `errors` |
| `audit` | `smdhc_etl.audit` | Ciclo de vida da auditoria de carga (`controle_carga`, `etl_requisicao`, `stg_raw_json`, `erro_registro_carga`). | `db`, `utils`, `domain`, `errors` |
| `pipelines` | `base`, `planejamento`, `orquestrador` e módulos por domínio | Planejamento das requisições da API-SOF, dependências e orquestração das 4 ondas de carga. Independente de `services`. | `audit`, `extractors`, `transformers`, `db`, `utils`, `domain`, `config`, `errors` |
| `services` | `leitura`, `cadastro_contratos` | Serviço de consulta paginada às 22 views de `api_smdhc` e contrato de cadastro auditado de contratos. Independente de `pipelines`. | `audit`, `db`, `utils`, `domain`, `config`, `errors` |
| `bootstrap` | `smdhc_etl.bootstrap` | Composição de pools, repositórios, serviços e contextos (`ContextoApi` e `ContextoEtl`). | Camadas abaixo |
| `api` / `cli` | `smdhc_etl.api.*`, `smdhc_etl.cli` | Entradas HTTP (FastAPI) e de linha de comando (`smdhc-etl`). Independentes entre si. | Camadas abaixo |

### Contratos do `import-linter`

O arquivo `pyproject.toml` declara **6 contratos** verificados por `lint-imports` e pelo teste `tests/arquitetura/test_camadas.py`:

1. **Camadas (`type = "layers"`):** impõe a direção estrita de cima para baixo (`api | cli` → `bootstrap` → `pipelines | services` → `audit` → `extractors | transformers | db` → `utils` → `domain | config` → `errors`) e impede importação horizontal entre pacotes da mesma linha (`api` e `cli` não se importam; `pipelines` e `services` não se importam; `extractors`, `transformers` e `db` não se importam).
2. **`transformers` sem I/O nem frameworks externos (`type = "forbidden"`):** proíbe `httpx`, `psycopg`, `psycopg_pool`, `sqlalchemy` e `fastapi` dentro de `smdhc_etl.transformers`.
3. **`domain` puro (`type = "forbidden"`):** proíbe `pandas`, `httpx`, `psycopg`, `psycopg_pool`, `sqlalchemy` e `fastapi` em `smdhc_etl.domain`.
4. **`extractors` sem acesso a banco (`type = "forbidden"`):** proíbe `psycopg`, `psycopg_pool` e `sqlalchemy` em `smdhc_etl.extractors`.
5. **`api.rotas` sem acesso direto ao banco (`type = "forbidden"`, `allow_indirect_imports = true`):** impede que `smdhc_etl.api.rotas` importe diretamente `smdhc_etl.db`, `psycopg`, `psycopg_pool` ou `sqlalchemy` (toda rota passa por `services`).
6. **Caminho de leitura isolado de `schema_dw` (`type = "forbidden"`, `allow_indirect_imports = true`):** impede que `smdhc_etl.services.leitura` e `smdhc_etl.db.repositorios.leitura` importem `smdhc_etl.db.schema_dw`.

---

## 2. Fluxo de uma Carga (Ciclo de Vida)

```mermaid
sequenceDiagram
  participant C as cli
  participant P as pipelines
  participant A as audit
  participant E as extractors
  participant T as transformers
  participant R as db
  C->>P: executar(PedidoCarga)
  P->>A: abrir() → controle_carga EM_ANDAMENTO (commit imediato)
  loop cada PedidoExtracao do planejador
    P->>E: extrair(pedido)
    E-->>P: PaginaBruta
    P->>T: transformar(registros, contexto)
    T-->>P: ResultadoTransformacao (membros, linhas, rejeitados)
    P->>R: UoW: etl_requisicao + stg_raw_json, resolver dimensões, COPY fatos, erro_registro_carga (commit por página)
  end
  P->>A: finalizar() → SUCESSO | PARCIAL | ERRO (commit imediato)
```

Pontos críticos do ciclo de vida:
- **Abertura em transação própria:** `RegistradorCarga.abrir()` abre uma `UnidadeDeTrabalho` dedicada e faz commit imediato de `controle_carga` com `status_carga = 'EM_ANDAMENTO'`, garantindo que o identificador `id_carga` exista no banco mesmo se uma página posterior sofrer rollback.
- **Uma transação por página (`PaginaBruta`):** dentro do loop de páginas, a gravação de `etl_requisicao` (já em seu status final `OK`, `SEM_REGISTROS`, `ERRO_HTTP` ou `ERRO_SOF`, nunca `PENDENTE`), do payload bruto em `stg_raw_json`, da resolução recursiva de dimensões (`RepositorioDimensoes.resolver`), do `COPY` de fatos (`RepositorioFatos.inserir`) e dos registros rejeitados (`erro_registro_carga`) ocorre numa mesma `UnidadeDeTrabalho`.
- **Finalização:** `RegistradorCarga.finalizar()` consolida as contagens e grava o status final (`SUCESSO`, `PARCIAL` ou `ERRO`) com `finalizado_em` preenchido.

---

## 3. Papéis no Banco e Pools de Conexão

### Migrações de dados de configuração (`sql/migracoes/`)
Correções idempotentes para bancos criados com uma versão anterior do DDL, aplicadas com o login de escrita (nunca reaplicar o DDL, que começa com `DROP SCHEMA ... CASCADE`). `001_caminho_compromissos_pagar.sql` grava em `cfg_endpoint.caminho` a rota `CompromissosPagar`, a única que o gateway da API-SOF aceita.

### Papéis e Logins (`sql/bootstrap/001_papeis.sql` e `002_grants.sql`)

O DDL (`referencias/ddl/dw_smdhc_v5.1.0.sql`, seção 13) aplica permissões condicionalmente aos papéis que já existirem no cluster. Os scripts em `sql/bootstrap/` garantem de forma idempotente:

| Papel / Login | Tipo | Associação e Atributos | Permissões (Seção 13 do DDL) |
| --- | --- | --- | --- |
| `service_role` | Role (`NOLOGIN`) | Papel de escrita do ETL | `USAGE` em `dw_smdhc` e `api_smdhc`; `SELECT, INSERT, UPDATE, DELETE` em todas as tabelas de `dw_smdhc`; `USAGE, SELECT` em todas as sequences; `SELECT` nas views de `api_smdhc`. |
| `authenticated` | Role (`NOLOGIN`) | Papel de leitura autenticada | `USAGE` em `api_smdhc`; `SELECT` nas 22 views de `api_smdhc`; `EXECUTE` nas funções `exibir_*`; **nenhum** acesso direto a `dw_smdhc`. |
| `anon` | Role (`NOLOGIN`) | Papel anônimo | `USAGE` em `api_smdhc`; `SELECT` nas 22 views de `api_smdhc`; **nenhum** acesso a `dw_smdhc`. |
| `etl_smdhc_user` | Login (`LOGIN`) | Membro de `service_role` | Login de escrita padrão do `.env` (`SMDHC_DB_ESCRITA_USUARIO`); usado exclusivamente pelo `criar_pool_escrita` nos comandos de carga da CLI. |
| `smdhc_etl` | Login (`LOGIN`) | Membro de `service_role` | Nome histórico do login de escrita, mantido por compatibilidade. |
| `api_smdhc_leitura` | Login (`LOGIN`) | Membro de `authenticated` + `ALTER ROLE ... SET default_transaction_read_only = on` | Usado exclusivamente pelo `criar_pool_leitura` na API HTTP e em consultas de leitura. |

### Pools de Conexão (`src/smdhc_etl/db/pools.py`)

- **`criar_pool_escrita(cfg)`:** cria um `psycopg_pool.ConnectionPool` com `open=False`, usuário `cfg.db_escrita_usuario` (definido por `SMDHC_DB_ESCRITA_USUARIO`), senha passada via `kwargs={"password": ...}` (nunca na string `conninfo`, evitando vazamento em `repr(pool)` e logs) e `options="-c statement_timeout=..."`.
- **`criar_pool_leitura(cfg)`:** cria um `psycopg_pool.ConnectionPool` com `open=False`, usuário `cfg.db_leitura_usuario` (definido por `SMDHC_DB_LEITURA_USUARIO`), senha em `kwargs` e `options="-c statement_timeout=... -c default_transaction_read_only=on"`. Dessa forma, a proteção somente leitura é garantida duplamente: na sessão de cada conexão do pool e nos `GRANT`s do papel no PostgreSQL.
- **Pool de escrita na API (`ContextoApi`):** o painel de ETL (`/painel/api/*`) usa `criar_pool_escrita` por meio de `_PoolTardio`. A API não abre conexão de escrita na subida: o pool é criado e aberto (`wait=True`) na primeira consulta do painel. Sem a credencial de escrita (`SMDHC_DB_ESCRITA_USUARIO` e `SMDHC_DB_ESCRITA_SENHA`), essa consulta responde `503`. O dashboard e as views de `/v1` usam só o pool de leitura.

---

## 4. As Seis Regras do Banco → Mecanismo no Código

| Regra Invariante | Onde e como o código a garante |
| --- | --- |
| **1. Schemas privado (`dw_smdhc`) e público (`api_smdhc`)** | Dois pools e dois logins distintos (`smdhc_etl` e `api_smdhc_leitura`); leitura da API restrita a `db.schema_api` (`VIEWS_API`); contratos do `import-linter` impedindo que `services.leitura`, `db.repositorios.leitura` e `api.rotas` acessem `db.schema_dw`; sessão de leitura com `default_transaction_read_only=on`; `ContextoApi` não recebe credencial nem pool de escrita. |
| **2. Python orquestra o ETL e calcula os hashes** | `utils.hashes` implementa `json_canonico` e calcula `HashSha512` em Python (`hash_parametros`, `hash_payload`, `hash_registro`, `hash_atributos`). A mesma função `hash_parametros(pagina.pedido.parametros)` gera `etl_requisicao.hash_parametros` e `hash_filtros` nas tabelas de despesa, satisfazendo o trigger `validar_contexto_fato`. |
| **3. `NULL` é diferente de `0` (sem arredondamento silencioso)** | `ValorMonetario` exige `Decimal` estrito com até 18 dígitos e 2 casas decimais (`allow_inf_nan=False`). `parsers.valor_monetario` converte `""` e `None` em `None` (`NULL` no banco) e `0` em `Decimal("0.00")`. Valores `float` ou com mais de 2 casas decimais levantam `ErroNormalizacao`. Na API HTTP, toda coluna `Numeric` é serializada como string (`"1234.50"`) ou `null`. |
| **4. Códigos de negócio como texto com zeros à esquerda** | `LARGURA_CODIGO` define a largura canônica de cada código (`empresa=2`, `orgao=2`, `unidade=2`, `funcao=2`, `subfuncao=3`, `programa=4`, `projeto_atividade=4`, `categoria=1`, `grupo=1`, `modalidade=2`, `elemento=2`, `subelemento=2`). `parsers.codigo` preenche zeros à esquerda (`8` → `"08"`), `parsers.orgao_unidade` reconstrói o zero à direita perdido no número do CSV (`Decimal("78.1")` → `("78", "10")`), e os modelos de origem usam `strict=True`. |
| **5. Membro desconhecido `-1` (`Nao Informado`)** | `MEMBRO_DESCONHECIDO = -1` e `DIMENSOES` mapeiam as 30 dimensões que possuem a linha sentinela `-1`. `schema_dw.valor_sk_ausente(tabela, coluna)` devolve `-1` para toda FK `sk_*` `NOT NULL` (inclusive `f_liquidacao.sk_empenho`, que não possui `DEFAULT` no DDL) e `None` (`NULL`) nas FKs anuláveis de `f_despesa_sof_snapshot` e `f_despesa_credor_sof_snapshot`. |
| **6. Alteração manual auditada na mesma transação** | `ServicoCadastroContratos.aplicar()` documenta a execução atômica numa única `UnidadeDeTrabalho`: (1) abre `controle_carga` com `cod_origem_dado = 'CADASTRO'`, (2) insere `etl_requisicao` com `CADASTRO_CONTRATOS` (`FILE`, `OK`), (3) arquiva o comando em `stg_raw_json`, (4) atualiza `d_contrato` e fatos/pontes de contrato e (5) finaliza a carga. Qualquer erro faz rollback completo. |

---

## 5. Comportamentos do DDL que Moldam o Código

1. **Seleção de uma carga por competência nas views canônicas:** as views canônicas de `dw_smdhc` e `api_smdhc` selecionam uma única carga por `(ano, mes)`, priorizando `finalidade = 'PUBLICACAO'` sobre `'DIAGNOSTICO'`, aceitando status `'SUCESSO'` ou `'PARCIAL'` e desempatando pela carga mais recente. Como consequência, **cada execução de carga precisa cobrir todo o escopo da competência** (todos os órgãos de `SMDHC_ESCOPO_ORGAOS` e todas as combinações planejadas).
2. **Prioridade `PAINEL` sobre `SOF_API` em empenhos:** `vw_empenho_mensal_canonico` prioriza a carga `PAINEL` (`PAINEL_EMPENHOS`) sobre `SOF_API` (`empenhos`) quando ambas existem na mesma competência.
3. **Visibilidade de cargas `DIAGNOSTICO`:** uma carga executada com `--finalidade DIAGNOSTICO` aparece nas views enquanto não houver carga `PUBLICACAO` para aquela competência, permitindo homologar extrações sem contaminar a publicação definitiva.
4. **Triggers de validação de requisição e contexto de fatos:**
   - `validar_origem_requisicao()` exige que `cod_origem_dado`, `metodo_http` e todos os parâmetros de `parametros_obrigatorios` e `parametros_ao_menos_um` de `cfg_endpoint` estejam presentes em `etl_requisicao`, além de extrair `ano_referencia` (`v_chave_ano`) e `mes_referencia` (`v_chave_mes`).
   - `validar_contexto_fato()` (presente nas 13 tabelas fato) exige que `id_requisicao` pertença ao mesmo `id_carga`, tenha `status_sof = 'OK'`, corresponda a um dos endpoints aceitos pela tabela fato e, em `f_despesa_sof_snapshot` e `f_despesa_credor_sof_snapshot`, que `hash_filtros = etl_requisicao.hash_parametros`.
   - `trg_carga_validar_finalizacao` impede finalizar uma carga enquanto houver requisição `PENDENTE` e exige `finalizado_em IS NOT NULL` para status finais (`SUCESSO`, `PARCIAL`, `ERRO`, `CANCELADO`).
5. **Triggers de consistência de exercício entre dimensões (`validar_ano_referencias`):** triggers como `trg_empenho_validar_ano`, `trg_orgao_validar_ano` e `trg_unidade_validar_ano` exigem que a dimensão pai referenciada por uma FK (`sk_empresa` em `d_empenho`, por exemplo) tenha o mesmo `ano_exercicio` da linha filha (ou seja `-1`). Por isso, `ChaveNatural` aninha sempre o pai do **mesmo ano** do registro (ex.: um empenho de 2024 pago em 2026 como restos a pagar aninha `chave_empresa(2024, "01")`).
6. **Escala estrita para `NUMERIC(18,2)`:** como o PostgreSQL arredonda silenciosamente valores com mais de 2 casas decimais ao inserir em colunas `NUMERIC(18,2)`, o Python rejeita na entrada qualquer valor com mais de 2 casas decimais via `ValorMonetario` e `parsers.valor_monetario`.
7. **Limite inferior de `d_tempo` (`2003-01-01`):** a dimensão de calendário `d_tempo` é populada a partir de `2003-01-01`; por isso `Competencia` impõe `ano >= 2003`.
8. **Semântica de `sk_*` `NULL` vs `-1`:** nas tabelas `f_despesa_sof_snapshot` e `f_despesa_credor_sof_snapshot`, uma coluna `sk_*` com `NULL` significa que aquela dimensão **não fez parte do filtro da requisição**, enquanto nas demais tabelas fato toda FK `sk_*` ausente é gravada como `-1` (`Nao Informado`). A função `schema_dw.valor_sk_ausente(tabela, coluna)` reflete exatamente essa distinção a partir da nulabilidade declarada no DDL.
9. **Cobertura das 22 views de `api_smdhc` (medição de 30/11/2026):** `GET /v1/{recurso}?limite=1&incluir_total=true` devolve `total` em 21 views:
   - **17 com linhas**;
   - **4 vazias**: `vw_execucao_anual`, `vw_contrato_mensal`, `vw_contrato_indice_anual` e `vw_contrato_evento`.
   - `vw_execucao_anual` lê `f_execucao_painel_snapshot`, gravada só pelo endpoint `PAINEL_EXECUCAO`. `vw_contrato_mensal` lê `f_contrato_mensal`, e `vw_contrato_indice_anual` lê `f_contrato_indice_anual`; essas duas fatos são gravadas só por `PAINEL_CONTRATOS` e `CADASTRO_CONTRATOS`. Os três endpoints estão com `escopo_fase1=False` em `domain/catalogo.py`.
   - `vw_contrato_evento` é a única vazia com fonte no escopo da Fase 1: a fato `f_contrato_evento` é destino do endpoint `CONTRATOS`. A causa do vazio ainda não foi investigada (item do polimento do plano).
   - `vw_empenho_mensal` (rota `/v1/empenho_mensal`) não entra na contagem: a consulta estoura o `statement_timeout` de 30 s e responde `500` (`docs/contratos.md`, seção 7.1).

---

## 6. Decisões Arquiteturais

- **`psycopg_pool` + SQLAlchemy Core (sem ORM):** o SQLAlchemy Core é utilizado apenas como construtor declarativo de metadados (`schema_dw.py` e `schema_api.py`) e compilador de instruções SQL parametrizadas (`db/sql.py` com placeholders `%(nome)s`). Toda execução de I/O, controle transacional (`UnidadeDeTrabalho`) e carga em lote via protocolo `COPY` é feita diretamente sobre conexões `psycopg` v3 gerenciadas por `psycopg_pool.ConnectionPool`.
- **`Decimal` ponta a ponta:** payloads JSON da API-SOF são lidos com `json.loads(..., parse_float=Decimal)` e números com ponto dos CSVs do Painel viram `Decimal` no extrator, transformados como `ValorMonetario` (`Decimal` quantizado em `0.01`), gravados no PostgreSQL como `NUMERIC` pelo adaptador nativo do `psycopg` e expostos pela API HTTP como strings decimais (`"1234.50"`), eliminando qualquer imprecisão binária de ponto flutuante (`float`).
- **Política de falha parcial (`PARCIAL`):** um registro com erro de schema, normalização ou chave natural não interrompe o lote; ele é capturado como `RegistroRejeitado`, gravado em `dw_smdhc.erro_registro_carga` com a linha bruta original e a carga prossegue para publicar os registros válidos com status final `PARCIAL` (código de saída `3` na CLI). O mesmo vale quando uma requisição da API-SOF falha após as tentativas configuradas, desde que ao menos uma página da carga tenha sido processada com `OK`.
- **Avisos de qualidade (`AVISO_QUALIDADE`):** quando um campo da fonte é suspeito mas o registro tem valor para o DW, o transformador aceita o registro, descarta só o campo e devolve o motivo em `ResultadoTransformacao.avisos` (hoje: `dataVencimento` anterior a `dataEmissao` em `compromissosPagar`, gravada como `NULL`). `GerenciadorAuditoria.registrar_avisos` grava a linha em `erro_registro_carga` com `status_correcao = 'IGNORADO'`, com os dados originais e o motivo. O aviso não conta em `qtd_linhas_rejeitadas` nem em `erros_pendentes` e não torna a carga `PARCIAL`; para listá-los, filtre `categoria_erro = 'AVISO_QUALIDADE'` (o painel os mostra junto das rejeições).
- **Falha de requisição e repescagem:** uma página que esgota as tentativas do `ClienteSofApi` é gravada em `etl_requisicao` como `ERRO_HTTP`, com a URL sem credencial, o HTTP status (vazio em rede/timeout) e os instantes reais da tentativa, e a carga segue para o próximo pedido. Ao fim da carga, os pedidos com falha transitória (rede, timeout, HTTP 408, 429 ou 5xx) são repetidos em até `SMDHC_SOF_API_RODADAS_REPESCAGEM` rodadas, a rodada *k* depois de *k* × `SMDHC_SOF_API_ESPERA_REPESCAGEM_S` segundos, retomando na página que falhou (`PedidoExtracao.pagina_inicial`). A página recuperada substitui a linha `ERRO_HTTP` da mesma página (`ON CONFLICT ON CONSTRAINT uq_requisicao_pagina ... WHERE status_sof = 'ERRO_HTTP'`), e a auditoria deixa de contá-la como erro. HTTP 4xx (exceto 408 e 429) não é repetido. A carga só fica `PARCIAL` pelo que continua falhando depois da última rodada.
- **CPF nunca sai pela API (`utils.lgpd`):** as views só mostram documento de 14 dígitos e trocam o nome de quem não tem CNPJ por `Pessoa Fisica` (`exibir_cnpj_publico` e `exibir_nome_credor_publico`), mas o nome empresarial do MEI termina com o CPF do titular e passa por esse filtro. Os serviços fecham dois caminhos: `ServicoLeituraPadrao` tira o CPF das colunas `credor_exibicao`, `credores_pessoa_juridica` e `nome_fantasia_publico` (`COLUNAS_NOME_CREDOR`), e `ServicoPainelCargasPadrao` mascara `dados_rejeitados`, `chave_registro` e `motivo_erro` das linhas de `erro_registro_carga`, que guardam a linha bruta da fonte. A máscara por valor só vale para CPF com dígito verificador correto (ou com pontuação), porque números de 11 dígitos de fatura e de processo também aparecem em colunas de texto, e fica fora de requisições e hashes. Quem consulta `api_smdhc` direto pelo banco ainda vê o CPF no nome dos MEI; corrigir isso exige alterar a função e a view no banco.
- **Cache em memória da tela Processo SEI (`services.dashboard`, `services.dashboard_processos`, `utils.cache_ttl`):** `vw_empenho_atual` custa de 4 a 8 s por consulta (44.083 linhas) e a busca de processos precisa responder em milissegundos, então `ServicoDashboardPadrao` carrega a view uma vez para um catálogo imutável (`CatalogoProcessos`) e busca e resumo financeiro saem dele, sem SQL. O desenho tem estas partes:
  - **Estado por worker:** o catálogo vive no `ServicoDashboardPadrao` de cada `ContextoApi`. `smdhc-etl api servir` sobe um só worker; com N workers, o custo é N × 50 a 80 MB e N cargas independentes. Nada é compartilhado entre processos nem gravado em disco.
  - **TTL e recarga única:** a validade é `SMDHC_DASHBOARD_CACHE_TTL_S` (padrão `1800`, mínimo `1`). Com cache frio, as chamadas concorrentes esperam uma única carga (`CacheTtl`, trava `threading.Lock`). Depois do TTL, só uma requisição recarrega (cerca de 8 s); as demais recebem o snapshot antigo sem esperar. A recarga que falha mantém o snapshot anterior (aviso no log); a carga inicial que falha não guarda erro, responde `503` e a chamada seguinte tenta de novo.
  - **LRU de seções do detalhe:** liquidações (cerca de 2,6 s por processo) e compromissos a pagar (cerca de 1,4 s) não entram no catálogo (seriam 350 mil linhas a mais). `obter_processo` lê reservas, contratos, liquidações e compromissos em paralelo, num `ThreadPoolExecutor` de 4 threads compartilhado por todas as requisições, e guarda o resultado em `CacheLruTtl` (64 entradas, chave `(cod_processo, ano_empenho)`, mesmo TTL). Resposta com seção indisponível não vai para o LRU. Um detalhe frio leva cerca de 3,6 s.
  - **Sem join entre views:** `vw_empenho_atual` com `vw_contrato_atual` estoura o `statement_timeout` de 30 s, então cada consulta lê uma view filtrada por `cod_processo IN (dígitos, formatado)` e o cruzamento é feito em Python.
  - **Dados:** a máscara de CPF roda uma vez na construção do catálogo, então o texto de busca já nasce sem CPF. O `cod_processo` `000000000000` (514 empenhos sem processo) fica em `linhas_sem_processo`, fora do índice e da busca, e o `objeto` só existe nos empenhos de 2026. Os endpoints estão em `docs/contratos.md`, seção 7.1.
  - **Reaproveitamento pelas Etapas 7 e 8:** `/v1/dashboard/fornecedores` e `/v1/dashboard/emendas/empenhos` não carregam `vw_empenho_atual` de novo. Leem o mesmo `CatalogoProcessos` da etapa 6, com a mesma validade (`SMDHC_DASHBOARD_CACHE_TTL_S`). Fornecedores agrupa por CNPJ no snapshot; emendas filtra `is_emenda_parlamentar` no snapshot, sem SQL próprio. Os contratos do detalhe de fornecedor vêm de `vw_contrato_atual`, fora desse snapshot.
- **Uso restrito do `pandas`:** o `pandas` é restrito a operações internas em lote na camada `transformers` (deduplicação e extração de combinações distintas de chaves), nunca atravessa fronteiras entre camadas, nunca usa `pd.read_sql` e nunca converte valores monetários para `float64` (opera sempre com `dtype=object` preservando `Decimal`).


# Design Document — seed-painel-demo

## Overview

Este documento projeta o arquivo único `scripts/seed_painel_demo.sql`: um script SQL puro (PostgreSQL 17+, com blocos `DO $$ ... $$` em PL/pgSQL permitidos, sem DDL) que popula o banco `painel_demo` com dados 100% sintéticos para demonstrar as sete rotas do Painel e as views de `api_smdhc`. O design cobre, nesta ordem, cada um dos doze pontos pedidos para o documento: visão geral e fluxo; estratégia de geração; modelo de dados tabela a tabela; dotações 2026; despesa SOF 2024/2025; metadados de carga; mapeamento tela → view → dado; geração e validação de CNPJ/CPF; autoverificação; verificação pós-aplicação e relatório final; riscos e decisões; e propriedades de corretude com a estratégia de testes.

Convenção de rastreabilidade: toda seção termina com uma linha **Requisitos:** listando os requisitos do `requirements.md` que ela cobre. Os termos em *Itálico_Com_Maiúsculas* (Script_Seed, Banco_Demo, Credor_PF, Pauta, etc.) são os do Glossário de `requirements.md` e têm o mesmo significado aqui.

## Architecture

### Visão Geral do Fluxo

O `Script_Seed` é uma única transação (`BEGIN;` … `COMMIT;`) dividida em dez blocos numerados, executados sempre na mesma ordem porque cada bloco só usa dados que o bloco anterior já garantiu existir. Não há aleatoriedade em nenhum ponto: todo valor é um literal ou uma expressão determinística sobre literais (soma, concatenação, `encode(sha512(...))`, `generate_series` sobre um intervalo fixo), de modo que duas execuções do script no mesmo dia produzem exatamente as mesmas linhas, e duas execuções em dias diferentes só diferem em `data_fim_vigencia` dos contratos vigentes e nas colunas de auditoria `criado_em`/`atualizado_em` (Requirement 15.10).

```mermaid
flowchart TD
    B0["BEGIN;"] --> B1["Bloco 1 — Travas\ncurrent_database() / current_user"]
    B1 --> B2["Bloco 2 — TRUNCATE\n55 tabelas de dw_smdhc, 1 comando"]
    B2 --> B3["Bloco 3 — Catálogo\nd_origem_dado, cfg_endpoint,\n30 Membros_Desconhecidos, d_tempo"]
    B3 --> B4["Bloco 4 — Dimensões por exercício\norgao/unidade/natureza/PA/credor/\npolitica/coordenacao/dotacao(entidade)"]
    B4 --> B5["Bloco 5 — Cargas e requisições\n2 Cargas_Sinteticas + ~25 Requisicoes_Sinteticas"]
    B5 --> B6["Bloco 6 — Fatos\nf_dotacao_sof_snapshot, f_despesa_sof_snapshot,\nf_empenho_snapshot_mensal, f_reserva_snapshot,\nf_liquidacao, f_compromisso_pagar_snapshot,\nf_contrato_snapshot, f_contrato_evento"]
    B6 --> B7["Bloco 7 — Pontes\nb_contrato_credor"]
    B7 --> B8["Bloco 8 — Autoverificação\nDO $$ ... RAISE EXCEPTION ... $$"]
    B8 --> B9["Bloco 9 — RAISE NOTICE\ncontagem por tabela"]
    B9 --> B10["COMMIT;"]

    style B1 fill:#fde2e2
    style B8 fill:#fde2e2
```

### Por que esta ordem é obrigatória

- **Bloco 1 antes de tudo**: se o banco ou o papel estiverem errados, nada deve ser tentado (Requirement 2.2–2.4).
- **Bloco 2 (TRUNCATE) antes de qualquer INSERT**: garante idempotência (Requirement 4) — a segunda aplicação começa do mesmo zero que a primeira.
- **Bloco 3 (catálogo) antes das dimensões**: `cfg_endpoint.cod_origem_dado` referencia `d_origem_dado`; os 30 Membros_Desconhecidos são o valor `DEFAULT -1` de toda FK dimensional que o seed deixa sem valor próprio; `d_tempo` é referenciada por FK de todo fato com data de competência.
- **Bloco 4 (dimensões) antes de cargas/fatos**: nenhuma FK do Bloco 4 depende de `controle_carga` ou `etl_requisicao` — por desenho, as colunas de linhagem (`id_carga_inicio`, `id_carga_fim`, `id_carga_primeira`, `id_carga_ultima`) de `d_credor`, `d_dotacao`, `d_reserva`, `d_empenho`, `d_contrato` e `d_compromisso_pagar` ficam `NULL` (nenhum Requirement exige preenchê-las), o que desacopla o Bloco 4 do Bloco 5 e permite esta ordem mais legível. Pelo mesmo motivo, `d_reserva`, `d_empenho`, `d_compromisso_pagar`, `d_contrato` e os tipos de contrato, que não dependem de cargas, podem ser inseridos imediatamente antes do fato que os usa, dentro do Bloco 6; é a ordem do plano de tarefas (nota abaixo da tabela de "Data Models"). Os gatilhos `trg_*_validar_ano` (`validar_ano_referencias`) exigem que toda FK dimensional aponte para uma linha do mesmo `ano_exercicio`, por isso cada exercício (2024, 2025, 2026) tem sua própria fileira de órgão → unidade → natureza → PA antes de qualquer dotação/empenho/contrato daquele ano ser inserido.
- **Bloco 5 (cargas/requisições) antes dos fatos**: todo fato tem FK para `(id_carga, cod_origem_dado)` e para `(id_requisicao, id_carga)`, e o gatilho `validar_contexto_fato` exige que a requisição já exista e aponte para o endpoint certo.
- **Bloco 6 (fatos) antes das pontes**: `b_contrato_credor` não depende de fato nenhum, mas o Bloco 7 é posicionado depois para que o relatório final (Bloco 9) já tenha todos os fatos quando soma linhas por tabela; não há FK que force essa ordem especificamente, mas também nenhuma força o contrário — ver "Riscos e Decisões" para a ordem alternativa.
- **Bloco 8 (autoverificação) depois do último INSERT e antes do COMMIT**: é literalmente o que o Requirement 23.1 pede.

### `TRUNCATE`: um único comando, com `CASCADE` como rede de segurança

O Bloco 2 é um único `TRUNCATE` citando as 55 Tabelas_DW, todas qualificadas com `dw_smdhc.`:

```sql
TRUNCATE TABLE
    -- controle e catálogo
    dw_smdhc.d_origem_dado, dw_smdhc.cfg_endpoint, dw_smdhc.controle_carga,
    dw_smdhc.etl_requisicao, dw_smdhc.stg_raw_json, dw_smdhc.erro_registro_carga,
    dw_smdhc.d_tempo,
    -- dimensões
    dw_smdhc.d_empresa, dw_smdhc.d_orgao, dw_smdhc.d_unidade,
    dw_smdhc.d_funcao, dw_smdhc.d_subfuncao, dw_smdhc.d_programa, dw_smdhc.d_projeto_atividade,
    dw_smdhc.d_categoria_despesa, dw_smdhc.d_grupo_despesa, dw_smdhc.d_modalidade,
    dw_smdhc.d_elemento, dw_smdhc.d_subelemento, dw_smdhc.d_item_despesa,
    dw_smdhc.d_natureza_despesa, dw_smdhc.d_fonte_recurso, dw_smdhc.d_tipo_credito_orcamentario,
    dw_smdhc.d_emenda, dw_smdhc.d_administracao, dw_smdhc.d_conta_receita,
    dw_smdhc.d_credor, dw_smdhc.d_coordenacao, dw_smdhc.d_politica,
    dw_smdhc.d_tipo_contrato, dw_smdhc.d_categoria_contrato, dw_smdhc.d_origem_contrato,
    dw_smdhc.d_dotacao, dw_smdhc.d_reserva, dw_smdhc.d_empenho,
    dw_smdhc.d_contrato, dw_smdhc.d_compromisso_pagar,
    -- pontes
    dw_smdhc.b_dotacao_coordenacao, dw_smdhc.b_dotacao_politica,
    dw_smdhc.b_contrato_credor, dw_smdhc.b_contrato_dotacao, dw_smdhc.b_contrato_coordenacao,
    -- fatos
    dw_smdhc.f_dotacao_sof_snapshot, dw_smdhc.f_reserva_snapshot,
    dw_smdhc.f_despesa_sof_snapshot, dw_smdhc.f_despesa_credor_sof_snapshot,
    dw_smdhc.f_empenho_snapshot_mensal, dw_smdhc.f_liquidacao,
    dw_smdhc.f_compromisso_pagar_snapshot, dw_smdhc.f_contrato_snapshot,
    dw_smdhc.f_contrato_mensal, dw_smdhc.f_contrato_evento, dw_smdhc.f_contrato_indice_anual,
    dw_smdhc.f_movimento_receita_snapshot, dw_smdhc.f_execucao_painel_snapshot
    RESTART IDENTITY CASCADE;
```

(A lista acima já traz as 55 tabelas base de `dw_smdhc`, sem repetição e sem sobra, conferida contra os `CREATE TABLE dw_smdhc.` da DDL_Referencia; o script final usa a mesma lista. O inventário por tabela fica na seção "Data Models".)

**Por que um único comando é suficiente e seguro:** o PostgreSQL só exige `CASCADE` (ou listar junto) quando uma tabela referenciada por FK **não está** no mesmo comando `TRUNCATE`. Como a lista acima contém literalmente todas as 55 tabelas de `dw_smdhc` — toda tabela que tem FK e toda tabela que é referenciada — o comando teria sucesso mesmo sem `CASCADE`. O `CASCADE` é mantido como rede de segurança (cobre uma eventual tabela nova que uma versão futura da DDL adicione e que o script ainda não liste) e porque o próprio Requirement 4.1 pede explicitamente essa cláusula. `RESTART IDENTITY` zera as 52 sequências de colunas `GENERATED ... AS IDENTITY` das tabelas listadas (22 `ALWAYS`, nos controles, fatos e pontes, e 30 `BY DEFAULT`, nas dimensões), o que faz `id_carga` e `etl_requisicao.id_requisicao` recomeçarem em 1 a cada aplicação (Requirement 4.6).

**O que nunca é truncado:** nenhuma tabela de `api_smdhc` (esse schema só tem 22 *views*, não há o que truncar) e nenhuma tabela de outro schema (`public`, `auth`, `storage` ou equivalentes do provedor) — o script nunca referencia um nome de tabela sem o prefixo `dw_smdhc.`.

**Gatilhos e `session_replication_role`:** o script nunca executa `SET session_replication_role = replica` nem qualquer `ALTER TABLE ... DISABLE TRIGGER`. Todos os gatilhos de validação continuam ativos durante a carga; a seção "Components and Interfaces" prova, gatilho a gatilho, que a ordem dos blocos satisfaz cada um deles.

**Requisitos:** 1.7, 1.8, 2.1, 2.2, 3.1, 3.2, 3.3, 4.1, 4.2, 4.3, 4.4, 4.6, 4.7, 23.1.


### Travas de Segurança e Transação Única

O Bloco 1 é o primeiro código executável depois do `BEGIN;`:

```sql
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'painel_demo' THEN
        RAISE EXCEPTION 'Script_Seed abortado: banco corrente é "%", esperado "painel_demo".',
            current_database();
    END IF;
    IF current_user <> 'demo_admin' THEN
        RAISE EXCEPTION 'Script_Seed abortado: papel corrente é "%", esperado "demo_admin".',
            current_user;
    END IF;
END;
$$;
```

Como todo o arquivo é uma única transação, qualquer `RAISE EXCEPTION` — nesta trava, em um gatilho da DDL ou na autoverificação do Bloco 8 — aborta a transação inteira; o cliente `psql` executado com `-v ON_ERROR_STOP=1` para de enviar comandos no primeiro erro, e mesmo que não parasse, o servidor já teria marcado a transação como abortada e rejeitaria qualquer comando até o `ROLLBACK` implícito da desconexão. Nenhuma tabela fica parcialmente alterada (Requirement 2.5).

Esta sessão não executa o `Script_Seed` contra nenhum banco (Requirement 1.5): as linhas acima foram confirmadas por leitura do texto, não por execução. A prova de que a trava funcionaria (abortar quando `current_database()`/`current_user` são diferentes dos esperados) é uma propriedade real do código, mas só é verificável rodando o script — o que fica para o usuário, com o comando de aplicação da seção "Verificação Pós-Aplicação".

**Requisitos:** 1.5, 2.1, 2.2, 2.3, 2.4, 2.5.

## Components and Interfaces

Esta seção descreve os componentes do script (não há módulos de código separados — "componente" aqui é cada padrão/mecanismo reutilizado em vários blocos) e a interface que cada um expõe para o restante do script: como uma chave substituta é resolvida, como uma coluna identidade é tratada, como `d_tempo` é recriada e como as tabelas de especificação determinísticas geram empenhos/processos/contratos.

### Princípio central: literais + resolução de chave substituta por subconsulta, nunca número mágico

Toda linha nova (fora dos 30 Membros_Desconhecidos, que são cópia literal da DDL) é inserida com a chave substituta (`sk_*`, `id_*`) **implícita** — a coluna correspondente é `GENERATED ... AS IDENTITY` e o `INSERT` nunca a lista. Quando uma tabela filha precisa apontar para essa linha, ela resolve a chave substituta com uma subconsulta pela **chave natural** (o par `ano_exercicio` + `cod_*`, ou `nk_*`, ou `cod_endpoint` + `ano_referencia` + `mes_referencia`), nunca um inteiro escrito à mão. Padrão usado em todo o script:

```sql
INSERT INTO dw_smdhc.d_unidade (sk_orgao, ano_exercicio, cod_unidade, desc_unidade)
SELECT o.sk_orgao, o.ano_exercicio, v.cod_unidade, v.desc_unidade
FROM (VALUES ('01', 'Gabinete'), ('02', 'Coordenadoria Técnica')) AS v(cod_unidade, desc_unidade)
CROSS JOIN dw_smdhc.d_orgao AS o
WHERE o.sk_orgao <> -1;  -- cada órgão recém-inserido, dos 3 exercícios, ganha as mesmas 2 unidades
```

Esse padrão (resolver por `SELECT ... FROM <dimensão-pai> WHERE chave_natural = literal`) é usado para **toda** FK dimensional do script: órgão → unidade, categoria → grupo → modalidade → elemento → natureza, natureza/órgão/unidade/PA/política → dotação, dotação/credor/natureza/PA/política → empenho, processo/credor → contrato, contrato/credor → `b_contrato_credor`, `cfg_endpoint`/`controle_carga` → `etl_requisicao`, e `etl_requisicao`/`controle_carga` → cada fato. Isso elimina por construção a classe de erro "o `sk_orgao` mudou porque outra linha foi inserida antes" — não importa em que ordem exata o Postgres materializa as linhas dentro do mesmo `INSERT ... SELECT`, porque a resolução sempre lê o estado já commitado-na-transação da tabela-pai, nunca um valor fixado antes de ela existir.

### `GENERATED ALWAYS AS IDENTITY` vs `GENERATED BY DEFAULT AS IDENTITY`

A DDL usa os dois modos:

| Modo | Tabelas | Como o Script_Seed trata |
| --- | --- | --- |
| `GENERATED ALWAYS AS IDENTITY` | `controle_carga.id_carga`, `etl_requisicao.id_requisicao`, `stg_raw_json.sk_staging`, `erro_registro_carga.id_erro`, toda `sk_fato_*`/`sk_liquidacao`/`sk_evento`/`sk_contrato_*` de fato ou ponte | Nunca recebe valor explícito no `INSERT`. Como o script nunca tenta escrever nela, `OVERRIDING SYSTEM VALUE` nunca é necessário — a cláusula só existe para o caso (que o script evita) de fornecer um valor próprio para uma coluna `ALWAYS`. O Requirement 3.4 é satisfeito porque a condição ("coluna que o script referencia") nunca se aplica: toda referência a essas colunas é feita depois, por `SELECT ... WHERE <chave natural>`, nunca como valor de entrada. |
| `GENERATED BY DEFAULT AS IDENTITY` | `sk_empresa`, `sk_orgao`, `sk_unidade`, … todas as dimensões, `d_credor.sk_credor`, `d_dotacao.sk_dotacao`, `d_reserva.sk_reserva`, `d_empenho.sk_empenho`, `d_contrato.sk_contrato`, `d_compromisso_pagar.sk_compromisso` | Os 30 Membros_Desconhecidos (Bloco 3) são a única inserção que escreve um valor explícito (`-1`), copiado literalmente da seção 9 da DDL_Referencia — e inserir um valor explícito numa coluna `BY DEFAULT` não exige `OVERRIDING` nem altera a sequência. Todas as linhas novas do Bloco 4 deixam a coluna de fora do `INSERT` e resolvem a chave por `SELECT` depois, exatamente como as colunas `ALWAYS`. |

Nenhuma coluna `GENERATED ALWAYS AS (expressão) STORED` (`d_tempo.sk_tempo/ano/mes/dia/nome_mes/trimestre/semestre`, `etl_requisicao.fingerprint_parametros`) é listada em nenhum `INSERT`: o Postgres as calcula sozinho e rejeita qualquer tentativa de fornecer valor.

### `d_tempo`: recriação sem depender de `EXECUTE` em função

A DDL_Referencia recria `d_tempo` chamando `SELECT dw_smdhc.popular_d_tempo(DATE '2003-01-01', DATE '2100-12-31');` (L633) — essa função **já existe** no clone `--schema-only` (funções são objeto de esquema, não dado) e chamá-la não é DDL (é uma chamada de função dentro de um `SELECT`, permitida). No entanto, a Seção 13 da DDL concede `EXECUTE ON ALL FUNCTIONS IN SCHEMA dw_smdhc` só a `service_role`, e nada garante que `demo_admin` seja membro desse papel. A premissa registrada em `requirements.md` cobre apenas `TRUNCATE` e `INSERT` em `dw_smdhc` e `SELECT` em `api_smdhc`. O usuário não a confirmou e, lida contra a DDL, ela não cobre o restante do script (gatilhos que leem `dw_smdhc`, `UPDATE` em `controle_carga` e `EXECUTE` em funções de `dw_smdhc`). Isso é o ponto aberto A7, descrito em "Riscos, Decisões e Alternativas".

Por isso o Script_Seed não chama a função: usa um `INSERT ... SELECT` com a lógica do corpo dela (`popular_d_tempo`, L574 a L632), inclusive os argumentos `TIMESTAMP` de `generate_series` (ajuste A6):

```sql
INSERT INTO dw_smdhc.d_tempo (data)
SELECT gs::DATE
FROM generate_series(TIMESTAMP '2003-01-01', TIMESTAMP '2100-12-31', INTERVAL '1 day') AS gs
ON CONFLICT (data) DO NOTHING;
```

O resultado é o mesmo de chamar `popular_d_tempo` (35.794 datas, de 2003-01-01 a 2100-12-31, sem lacuna), porque a instrução é a do corpo da função (que converte os dois limites com `::TIMESTAMP`). Com argumentos `DATE`, o PostgreSQL escolheria a variante `timestamptz` de `generate_series`, e o `::DATE` de cada passo passaria a depender do fuso horário da sessão; com `TIMESTAMP` não há essa dependência. O `ON CONFLICT DO NOTHING` é defensivo (depois do `TRUNCATE` a tabela está vazia, então nunca há conflito), e o `INSERT` direto dispensa o `EXECUTE` em `popular_d_tempo`.

### Derivação determinística de empenhos e processos SEI a partir de tabelas de especificação

Nenhum valor é sorteado. Os 80–120 empenhos e os 25–35 Processo_SEI nascem de **tabelas de especificação** (CTEs com `VALUES`) que descrevem, em uma linha por processo, os atributos que variam, e são então expandidas deterministicamente:

```sql
WITH especificacao_processos (seq, numero_sei, ano_sei, exercicios, qtd_empenhos_por_exercicio,
                               figura_ou_conceito, tema_pauta, eh_exemplo) AS (
    -- numero_sei: 8 dígitos = 7 do número + 1 dígito final, escritos na especificação (o dígito final
    -- dos Processos_Exemplo é o do pedido e não segue regra: 0, 1, 8, 9, 0, 2 e 0)
    VALUES
        (1, '00019360', 2026, ARRAY[2026],       3, 'Turing; Problema da Parada',        'Gestão e Suporte Administrativo', TRUE),
        (2, '00018431', 2026, ARRAY[2026],       3, 'Ada Lovelace; Máquina Analítica',   'Juventude',                        TRUE),
        -- ... as 7 linhas de Processos_Exemplo (Requirement 12.4)
        (8, '00020011', 2024, ARRAY[2024,2026],  2, 'Grace Hopper; Caminho Mínimo',       'Mulheres',                         FALSE),
        -- ... as 3 linhas "multianuais" (Requirement 12.6) e as 20 linhas de preenchimento
        (30, '00020230', 2026, ARRAY[2026],      2, 'Dennis Ritchie; linguagem C',        'Igualdade Racial',                 FALSE)
),
processos_expandidos AS (
    SELECT
        e.seq,
        lpad(e.ano_sei::TEXT, 4, '0') AS ano_sei_txt,
        -- cod_processo de 16 dígitos: prefixo fixo '6074' + ano_sei (posições 5-8) + numero_sei (8 dígitos)
        '6074' || lpad(e.ano_sei::TEXT, 4, '0') || e.numero_sei AS cod_processo,
        unnest(e.exercicios) AS ano_empenho,
        e.qtd_empenhos_por_exercicio,
        e.figura_ou_conceito,
        e.tema_pauta,
        e.eh_exemplo
    FROM especificacao_processos AS e
),
empenhos_expandidos AS (
    SELECT
        p.*,
        gs.ordinal AS ordinal_no_processo_ano
    FROM processos_expandidos AS p
    CROSS JOIN LATERAL generate_series(1, p.qtd_empenhos_por_exercicio) AS gs(ordinal)
)
-- empenhos_expandidos tem 1 linha por (processo, ano_empenho, ordinal): é a fonte de verdade
-- para os INSERTs em d_empenho e f_empenho_snapshot_mensal.
SELECT count(*) FROM empenhos_expandidos;  -- ilustrativo: confirma 80–120 linhas antes de inserir
```

A tabela `especificacao_processos` é a única fonte de verdade "escrita à mão"; tudo o mais (`cod_processo` de 16 dígitos, quantidade de empenhos por exercício, créditos/débitos de valor) é calculado por expressão a partir dela, o que garante que o mesmo `seq` sempre produz o mesmo `cod_processo` e o mesmo número de empenhos em qualquer execução. O **ano do Numero_SEI** (posições 5–8) é sempre o próprio `ano_sei` da especificação, e a regra "ano do SEI ≤ menor `ano_empenho` do processo" (Requirement 12.5) é satisfeita por construção: a especificação só usa `ano_sei` igual ao menor elemento do array `exercicios`.

Dentro de `empenhos_expandidos`, cada linha recebe `sk_credor`, `sk_dotacao`, `sk_natureza_despesa` e `sk_politica` por **outra** rodada do mesmo padrão de resolução por chave natural — por exemplo, o credor de cada empenho é escolhido por `(p.seq + p.ordinal_no_processo_ano) % 19` indexando a lista dos 19 Credor_PJ (Credor_Folha incluído) de uma tabela de especificação de credores (`VALUES (0,'99000019000103'), (1,'...'), ...`), garantindo cobertura determinística dos 19 Credor_PJ sem sorteio; os 2 Credor_PF recebem seus empenhos por regra explícita (seção 3.6), e o total de credores do seed é 21 (ajuste A3). O mesmo mecanismo (índice calculado a partir de `seq`/`ordinal`, módulo o tamanho da lista de especificação) é usado para distribuir elemento de despesa, dotação e política entre os empenhos, o que permite afirmar sem incerteza, só olhando a fórmula, que todo elemento/credor/dotação aparece pelo menos o número mínimo de vezes exigido pelos Requirements 12.11–12.15 — a tarefa de implementação só precisa escolher os divisores/offsets de modo que cada índice aí previsto realmente apareça no intervalo percorrido (documentado caso a caso na seção "Modelo de Dados").

A mesma técnica (tabela de especificação + `generate_series`/`unnest` + resolução por chave natural) é usada para contratos (18 linhas, a partir de uma especificação de 18 linhas com órgão/processo/figura/vigência), reservas/liquidações/compromissos (6–10 linhas cada, a partir de especificações de igual tamanho) e eventos de contrato.

**Requisitos:** 3.3, 3.4, 5.4, 5.5, 12.1, 12.3, 12.4, 12.5, 12.6, 12.7, 12.11, 12.12, 12.13, 12.14, 12.15, 13.1, 13.2, 14.1.

## Data Models

A tabela abaixo é o inventário completo das 55 Tabelas_DW: volume que o Script_Seed insere, FK principais e o bloco em que cada uma é carregada. "Ghost" é o Membro_Desconhecido (`sk=-1`) do Bloco 3; "real" é linha nova do seed.

| # | Tabela | Bloco | Linhas (ghost + real) | FKs principais | Observação |
| - | --- | --- | --- | --- | --- |
| 1 | `d_origem_dado` | 3 | 3 (sem ghost) | — | Cópia literal da DDL L70–79 |
| 2 | `cfg_endpoint` | 3 | 31 (sem ghost) | `d_origem_dado` | Cópia literal da DDL L81–163 |
| 3 | `controle_carga` | 5 | 2 | `d_origem_dado` | Carga_Sintetica PAINEL + SOF_API |
| 4 | `etl_requisicao` | 5 | ≈20 | `controle_carga`, `cfg_endpoint` | Requisicao_Sintetica, 1 por combinação endpoint×(ano[,mês][,empenho]); soma 20 na seção "Metadados de Carga" |
| 5 | `stg_raw_json` | — | 0 | — | Fora de escopo (Requirement 6.11) |
| 6 | `erro_registro_carga` | — | 0 | — | Fora de escopo (Requirement 6.11) |
| 7 | `d_tempo` | 3 | 35.794 | — | `generate_series` 2003-01-01..2100-12-31 |
| 8 | `d_empresa` | 4 | 1 + 3 | — | 1 por exercício |
| 9 | `d_orgao` | 4 | 1 + 6 | `d_empresa` | 2 órgãos × 3 exercícios |
| 10 | `d_unidade` | 4 | 1 + 12 | `d_orgao` | 2 unidades × 2 órgãos × 3 exercícios |
| 11 | `d_funcao` | 4 | 1 + 6 | — | 2 × 3 exercícios |
| 12 | `d_subfuncao` | 4 | 1 + 6 | — | 2 × 3 exercícios |
| 13 | `d_programa` | 4 | 1 + 6 | — | 2 × 3 exercícios |
| 14 | `d_projeto_atividade` | 4 | 1 + 22 | — | 18 em 2026 (14 temáticas + 4 emenda) + 2 em 2024 + 2 em 2025 |
| 15 | `d_categoria_despesa` | 4 | 1 + 6 | — | '3','4' × 3 exercícios |
| 16 | `d_grupo_despesa` | 4 | 1 + 9 | `d_categoria_despesa` | '1','3','4' × 3 exercícios |
| 17 | `d_modalidade` | 4 | 1 + 9 | `d_grupo_despesa` | '90' × 3 grupos × 3 exercícios |
| 18 | `d_elemento` | 4 | 1 + 27 | `d_modalidade` | 9 elementos × 3 exercícios |
| 19 | `d_subelemento` | — | 1 | — | Só o ghost; naturezas usam `sk_subelemento=-1` |
| 20 | `d_item_despesa` | — | 1 | — | Só o ghost; `sk_item_despesa` fica `NULL` |
| 21 | `d_natureza_despesa` | 4 | 1 + 27 | categoria/grupo/modalidade/elemento | 9 combinações × 3 exercícios |
| 22 | `d_fonte_recurso` | 4 | 1 + 6 | — | '00','01' × 3 exercícios |
| 23 | `d_tipo_credito_orcamentario` | 4 | 1 + 3 | — | '1' × 3 exercícios |
| 24 | `d_emenda` | — | 1 | — | Só o ghost (ver "Riscos e Decisões") |
| 25 | `d_administracao` | 4 | 1 + 2 | — | Direta + Fundos, sem ano |
| 26 | `d_conta_receita` | — | 1 | — | Só o ghost; `vw_catalogo_conta_receita` fica vazia (Views_Opcionais) |
| 27 | `d_credor` | 4 | 1 + 21 | — | 1 Folha + 2 PF + 18 PJ (ajuste A3: a tabela 3.4 tem 21 credores, não 22) |
| 28 | `d_coordenacao` | 4 | 1 + 3 | — | fictícias temáticas |
| 29 | `d_politica` | 4 | 1 + 4 | — | fictícias temáticas |
| 30 | `d_tipo_contrato` | 6 (antes do fato) | 1 + 3 | — | ≥2 distintos exigidos |
| 31 | `d_categoria_contrato` | 6 (antes do fato) | 1 + 2 | — | |
| 32 | `d_origem_contrato` | 6 (antes do fato) | 1 + 2 | — | |
| 33 | `d_dotacao` | 4 | 1 + 24 | todas as dimensões do seu exercício | 20 em 2026 + 2 em 2024 + 2 em 2025 |
| 34 | `b_dotacao_coordenacao` | — | 0 | — | Não usada por nenhuma Views_Com_Tela/Derivada (ver "Riscos e Decisões") |
| 35 | `b_dotacao_politica` | — | 0 | — | idem |
| 36 | `d_reserva` | 6 (antes do fato) | 1 + 6 | — | |
| 37 | `d_empenho` | 6 (antes do fato) | 1 + (83 a 95; nominal 90) | `d_empresa` | 2024: 20 a 22; 2025: 20 a 22; 2026: 43 a 51 (ajuste A4, seção 3.5) |
| 38 | `d_contrato` | 6 (antes do fato) | 1 + 18 | `d_origem_dado`, `d_empresa`, `d_orgao`, `d_tipo_contrato`, `d_categoria_contrato`, `d_origem_contrato` | 11 vigentes + 7 encerrados |
| 39 | `d_compromisso_pagar` | 6 (antes do fato) | 1 + 6 | `d_empenho`, `d_empresa`, `d_orgao`, `d_unidade`, `d_credor` | |
| 40 | `f_dotacao_sof_snapshot` | 6 | 20 | `d_dotacao`, carga/requisição PAINEL, `d_tempo` | Competencia_2026 única |
| 41 | `f_reserva_snapshot` | 6 | 6 | `d_reserva`, carga/requisição PAINEL, `d_tempo`, `d_dotacao` | |
| 42 | `f_despesa_sof_snapshot` | 6 | 12 | carga/requisição SOF_API, `d_tempo` | 2 órgãos × 2 anos × 3 meses |
| 43 | `f_despesa_credor_sof_snapshot` | — | 0 | — | Views_Opcionais |
| 44 | `f_empenho_snapshot_mensal` | 6 | igual a `d_empenho` (83 a 95; nominal 90) | `d_empenho`, carga/requisição SOF_API, `d_tempo`, `d_dotacao`, `d_credor` | 1 por empenho |
| 45 | `f_liquidacao` | 6 | ≈8 | `d_empenho`, carga/requisição SOF_API, `d_tempo` | |
| 46 | `f_compromisso_pagar_snapshot` | 6 | 6 | `d_compromisso_pagar`, carga/requisição SOF_API | |
| 47 | `f_contrato_snapshot` | 6 | 18 | `d_contrato`, carga/requisição SOF_API, `d_tempo` | |
| 48 | `f_contrato_mensal` | — | 0 | — | Views_Opcionais |
| 49 | `f_contrato_evento` | 6 | ≈8 | `d_contrato`, carga/requisição SOF_API, `d_tempo` | |
| 50 | `f_contrato_indice_anual` | — | 0 | — | Views_Opcionais |
| 51 | `b_contrato_credor` | 7 | 22 | `d_contrato`, `d_credor`, carga SOF_API | 1 a 2 por contrato (14 contratos com 1 vínculo e 4 com 2) |
| 52 | `b_contrato_dotacao` | — | 0 | — | Não usada por nenhuma view das telas |
| 53 | `b_contrato_coordenacao` | — | 0 | — | idem |
| 54 | `f_movimento_receita_snapshot` | — | 0 | — | Views_Opcionais |
| 55 | `f_execucao_painel_snapshot` | — | 0 | — | Views_Opcionais |

**Ordem de inserção nas linhas "6 (antes do fato)":** as dimensões-entidade `d_reserva`, `d_empenho`, `d_compromisso_pagar` e `d_contrato`, mais os tipos, categorias e origens de contrato, não têm FK para cargas nem para requisições, então a ordem entre elas e o Bloco 5 é livre. O plano de tarefas as insere imediatamente antes do fato que as usa (tarefas 7 e 8), e é essa a ordem que o script segue. Nas demais linhas, "Bloco" é o do diagrama de "Visão Geral do Fluxo".

Total de linhas reais fora de `d_tempo` (soma na ordem da tabela, sem os 30 Membros_Desconhecidos): 3+31+2+20+3+6+12+6+6+6+22+6+9+9+27+27+6+3+2+21+3+4+3+2+2+24+6+90+18+6+20+6+12+90+8+6+18+8+22 ≈ **575 linhas** (≈605 com os 30 Membros_Desconhecidos), bem abaixo do limite de 3.000 (Requirement 24.1), com margem confortável para ajustes na fase de implementação. Os 90 empenhos são o valor nominal da faixa de 83 a 95 (seção 3.5); cada empenho a mais ou a menos soma ou subtrai 2 linhas (`d_empenho` e `f_empenho_snapshot_mensal`).

### 3.1 Catálogo organizacional (dois órgãos, 2024–2026)

| Campo | SMFCT | FMEACA |
| --- | --- | --- |
| `cod_orgao` | `50` | `60` |
| `sigla_orgao` | `SMFCT` | `FMEACA` |
| `desc_orgao` | Secretaria Municipal de Filosofia, Ciência e Tecnologia | Fundo Municipal de Ética Algorítmica e Computação Aberta |
| `d_administracao` | Administração Direta | Administração de Fundos |
| Unidades | `01` Gabinete da Filosofia Aplicada; `02` Coordenadoria de Tecnologia Cidadã | `01` Diretoria Executiva do Fundo; `02` Núcleo de Auditoria Algorítmica |

Ambos os códigos (`50`, `60`) ficam fora de `{08, 78, 90}` (Requirement 7.4), e são os mesmos nos três Exercicios_Seed (`d_empresa.cod_empresa='99'`, nome fictício "Município Demonstração Painel", 1 linha por exercício — Requirement 7.5).

### 3.2 Classificação orçamentária (categoria → grupo → modalidade → elemento → natureza)

| `cod_categoria` | `cod_grupo` | `cod_modalidade` | `cod_elemento` | `desc_elemento` | `cod_cta_desp_sof` (6 díg.) | Uso típico |
| --- | --- | --- | --- | --- | --- | --- |
| `3` Despesas Correntes | `1` Pessoal e Encargos Sociais | `90` Aplicação Direta | `11` | Vencimentos e Vantagens Fixas – Pessoal Civil | `319011` | Folha |
| `3` | `1` | `90` | `13` | Obrigações Patronais | `319013` | Folha |
| `3` | `3` Outras Despesas Correntes | `90` | `14` | Diárias – Civil | `339014` | Atividades |
| `3` | `3` | `90` | `30` | Material de Consumo | `339030` | Atividades |
| `3` | `3` | `90` | `33` | Passagens e Despesas com Locomoção | `339033` | Atividades/Emendas |
| `3` | `3` | `90` | `36` | Outros Serviços de Terceiros – Pessoa Física | `339036` | Atividades |
| `3` | `3` | `90` | `39` | Outros Serviços de Terceiros – Pessoa Jurídica | `339039` | Atividades/Emendas |
| `4` Despesas de Capital | `4` Investimentos | `90` | `51` | Obras e Instalações | `449051` | Atividades |
| `4` | `4` | `90` | `52` | Equipamentos e Material Permanente | `449052` | Atividades |

`cod_cta_desp_sof` é sempre a concatenação `cod_categoria || cod_grupo || cod_modalidade || cod_elemento` (Requirement 7.9), calculada no próprio `INSERT` (`v_categoria || v_grupo || v_modalidade || v_elemento`), nunca digitada separadamente — elimina o risco de um dígito do código não bater com a hierarquia. Os 9 elementos (≥8 exigidos, Requirement 7.8) são os mesmos nos três exercícios; `d_subelemento`/`d_item_despesa` ficam só com o Membro_Desconhecido porque `d_natureza_despesa.sk_subelemento` aceita o padrão `-1` e `sk_item_despesa` é `NULL`-ável.

Função, subfunção, programa, fonte de recurso e tipo de crédito (Requirement 7.7) recebem 2 códigos fictícios cada (`d_funcao`: `04`/`14`; `d_subfuncao`: `122`/`422`; `d_programa`: `0001`/`0002`; `d_fonte_recurso`: `00` Tesouro Municipal / `01` Vinculado Federal; `d_tipo_credito_orcamentario`: `1` Orçamento Vigente), repetidos nos três exercícios.

### 3.3 Catálogo de PAs 2026 (18 linhas) e pautas

| Código | Figura/tema no nome | Palavra-chave de `pautaPorNome` | Pauta resultante | Emenda? |
| --- | --- | --- | --- | --- |
| `5101` | Turing — Suporte e Tecnologia da Administração | administração | Gestão e Suporte Administrativo | não |
| `5102` | Ada Lovelace — Capacitação de Jovens Programadoras | jovens | Juventude | não |
| `5103` | Grace Hopper — Casa da Mulher Desenvolvedora | mulher | Mulheres | não |
| `5104` | Margaret Hamilton — Políticas para a Pessoa Idosa | idosa | Pessoa Idosa | não |
| `5105` | Claude Shannon — Observatório de Dados Abertos | observatório | Ouvidoria e Observatório | não |
| `5106` | Edsger Dijkstra — Rede de Segurança Alimentar | segurança alimentar | Segurança Alimentar e Nutricional | não |
| `5107` | Barbara Liskov — Conselho Tutelar Digital | conselho tutelar | Conselhos Tutelares | não |
| `5108` | Dennis Ritchie — Igualdade Racial em Tecnologia | igualdade racial | Igualdade Racial | não |
| `5109` | Aristóteles — Educação em Direitos Humanos | educação em direitos humanos | Educação em Direitos Humanos | não |
| `5110` | Hipátia — Direitos Humanos e Cidadania Digital | direitos humanos | Direitos Humanos e Cidadania | não |
| `5111` | Kant — Apoio à População em Situação de Rua | situação de rua | População em Situação de Rua | não |
| `5112` | Spinoza — Acolhimento de Pessoas Migrantes | migrante | Direitos Humanos e Cidadania | não |
| `5113` | Hannah Arendt — Proteção da Criança e do Adolescente | criança | Criança e Adolescente | não |
| `5114` | Simone de Beauvoir — Programa LGBTI Municipal | lgbt | LGBTI | não |
| `9101` | Emenda Parlamentar — Juventude e Tecnologia (Turing) | juventude | Juventude | sim |
| `9102` | Emenda Parlamentar — Mulheres na Ciência (Ada Lovelace) | mulheres | Mulheres | sim |
| `9103` | Emenda Parlamentar — Suporte Administrativo (Shannon) | suporte | Gestão e Suporte Administrativo | sim |
| `9104` | Emenda Parlamentar — Criança e Adolescente (Hamilton) | criança | Criança e Adolescente | sim |

As 14 Figuras_Exemplo aparecem cada uma em pelo menos uma descrição (Requirement 8.13), e cada uma das 18 descrições contém uma das palavras-chave de `pautaPorNome` (`front-end-next/lib/mappers.ts` L15–36) — nenhum código é `2803`, `3002` ou `1220`, então `pautaDe` nunca cai no ramo especial por órgão e sempre delega a `pautaPorNome`, que aqui nunca devolve `""` (logo nunca "Outras"). Há 13 pautas distintas no total (≥5 exigidas), conferidas uma a uma contra a ordem de regras de `pautaPorNome` (a primeira regra que casa decide). As dotações de emenda usam `9101`–`9104` (`cod_projeto_atividade` iniciado por `9`, Requirement 8.3); 2024 e 2025 reaproveitam 2 PAs simples cada (`5201` Gestão 2024, `5202` Suporte 2024, `5301`/`5302` análogos em 2025 — sem exigência de figura/pauta, Requirement 7.6).

**Requisitos:** 5.3, 7.1–7.12, 8.1, 8.3, 8.4, 8.12, 8.13, 17.13.

### 3.4 Credores (21 linhas: 1 Folha + 2 PF + 18 PJ)

| # | `txt_tipo_natureza` | `num_cpf_cnpj` | `txt_razao_social` | Papel no seed |
| - | --- | --- | --- | --- |
| 1 | `J` | `99000019000103` | Folha de Pagamento – Município Demonstração Painel | Credor_Folha (selo pelo nome) |
| 2 | `F` | `00000000001` | Pessoa Física Demonstração Um | Credor_PF 1 |
| 3 | `F` | `00000000002` | Pessoa Física Demonstração Dois | Credor_PF 2 |
| 4 | `J` | `99000001000101` | Bletchley Park Criptografia Ltda. | Razão_Social_Exemplo |
| 5 | `J` | `99000002000148` | Máquina Analítica Lovelace & Babbage S.A. | Razão_Social_Exemplo |
| 6 | `J` | `99000003000192` | Instituto Grace Hopper de Compiladores | Razão_Social_Exemplo |
| 7 | `J` | `99000004000137` | Teoria da Informação Shannon Ltda. | Razão_Social_Exemplo |
| 8 | `J` | `99000005000181` | Apollo Guidance Engenharia Crítica | Razão_Social_Exemplo |
| 9 | `J` | `99000006000126` | Imperativo Categórico Auditoria Ltda. | Razão_Social_Exemplo |
| 10 | `J` | `99000007000170` | Caminho Mínimo Dijkstra Redes | Razão_Social_Exemplo |
| 11 | `J` | `99000008000115` | Estoa Nuvem e Resiliência | Razão_Social_Exemplo |
| 12 | `J` | `99000009000160` | Escola de Alexandria Acervos Digitais | Razão_Social_Exemplo |
| 13 | `J` | `99000010000194` | Pólis Aberta Hannah Arendt Consultoria | Razão_Social_Exemplo |
| 14 | `J` | `99000011000139` | Princípio de Liskov Arquitetura de Software | Razão_Social_Exemplo |
| 15 | `J` | `99000012000183` | Ritchie & C Linguagens de Sistema Ltda. | temática extra |
| 16 | `J` | `99000013000128` | Beauvoir Diversidade e Inclusão Digital | temática extra |
| 17 | `J` | `99000014000172` | Aristóteles Lógica Aplicada Serviços | temática extra |
| 18 | `J` | `99000015000117` | Hipátia Observatório de Dados S.A. | temática extra |
| 19 | `J` | `99000016000161` | Kant Imperativo Tecnológico Consultoria | temática extra |
| 20 | `J` | `99000017000106` | Spinoza Ética Algorítmica Serviços | temática extra |
| 21 | `J` | `99000018000150` | Margaret Hamilton Engenharia de Voo Ltda. | temática extra |
| (ghost) | (ghost) | `-1` | Nao Informado (sem acento, como na DDL) | Membro_Desconhecido, copiado da DDL e não contado nos 21 |

A tabela tem 21 credores reais: o Credor_Folha (linha 1), os 2 Credor_PF (linhas 2 e 3) e 18 outros Credor_PJ (linhas 4 a 21), o que cumpre de 20 a 25 (Requirement 10.1) e os "≥17 outros Credor_PJ" (Requirement 10.2); contando o Credor_Folha, que também é Credor_PJ, são 19 Credor_PJ e, portanto, 19 CNPJs sintéticos. Os 11 primeiros `J` depois do Credor_Folha (linhas 4–14) são as 11 Razoes_Sociais_Exemplo citadas no `requirements.md`; as linhas 15–21 (7 nomes) completam os 18 Credor_PJ com tema de Filosofia e Tecnologia (Requirement 10.3). `txt_nome_fantasia` fica `NULL` nos dois Credor_PF (Requirement 10.6); nos demais, recebe um apelido curto (ex.: "Bletchley Park") só para variar o texto sem introduzir dígitos. A derivação dos CNPJs (coluna 4) está detalhada na seção "Geração e Validação de CNPJ/CPF".

### 3.5 Processos SEI (30 distintos) — tabela de especificação completa

| `seq` | `cod_processo` (16 díg.) | SEI formatado | Exercícios | Empenhos/exerc. | Figura/Conceito citado no `objeto` |
| - | --- | --- | --- | - | --- |
| 1 | `6074202600019360` | `6074.2026/0001936-0` | 2026 | 3 | Turing; Problema da Parada |
| 2 | `6074202600018431` | `6074.2026/0001843-1` | 2026 | 3 | Ada Lovelace; Máquina Analítica |
| 3 | `6074202600019488` | `6074.2026/0001948-8` | 2026 | 3 | Shannon; Teoria da Informação |
| 4 | `6074202600019699` | `6074.2026/0001969-9` | 2026 | 3 | Hamilton; Apollo |
| 5 | `6074202600017810` | `6074.2026/0001781-0` | 2026 | 3 | Kant; Imperativo Categórico |
| 6 | `6074202600019512` | `6074.2026/0001951-2` | 2026 | 3 | Arendt; Esfera Pública |
| 7 | `6074202600019720` | `6074.2026/0001972-0` | 2026 | 3 | Ritchie; linguagem C |
| 8 | `6074202400020011` | `6074.2024/0002001-1` | 2024, 2026 | 2 cada | Grace Hopper; Caminho Mínimo |
| 9 | `6074202500020022` | `6074.2025/0002002-2` | 2025, 2026 | 2 cada | Dijkstra; Projeto Mariposa 1947 |
| 10 | `6074202400020033` | `6074.2024/0002003-3` | 2024, 2025, 2026 | 2 cada | Liskov; Substituição de Liskov |
| 11–30 | `6074` + `AAAA` + número de 7 dígitos de `0002004` a `0002023` (um por `seq`, em ordem) + dígito final `0` (ex.: `6074202600020040` … `6074202600020230`) | `6074.AAAA/0002004-0` … `6074.AAAA/0002023-0` | 1 ano cada (6 em 2024, 6 em 2025, 8 em 2026), igual a `AAAA` | 2–3 (ver "Empenhos por exercício") | demais Figuras_Exemplo/Conceitos_Exemplo, round-robin |

As linhas 1–7 são os 7 Processos_Exemplo (Requirement 12.4): todas com exercício único 2026 e ≥2 empenhos (aqui, 3). As linhas 8–10 são os ≥3 processos multianuais (Requirement 12.6): seus `ano_sei` (posições 5–8) usam o **menor** exercício da lista (`2024`, `2025`, `2024`), satisfazendo "ano do SEI ≤ menor `ano_empenho`" (Requirement 12.5). Os processos 1, 2 e 3 são os ≥3 processos do Requirement 14.7 (reservas, liquidações, compromissos e contratos no mesmo `ano_empenho`, em 2026; ver seção 3.8). As linhas 11–30 preenchem os demais `ano_empenho` e citam, entre todas, os 9 Conceitos_Exemplo (Requirement 12.7) e ao menos uma vez cada uma das 14 Figuras_Exemplo que ainda não apareceu nas linhas 1–10. Nenhuma linha usa a sentinela `000000000000`.

**Empenhos por exercício (ajuste A4).** Com esta tabela, os empenhos de cada exercício somam: 2026 = 21 (processos 1–7) + 6 (processos 8, 9 e 10, 2 cada) + 8 processos de preenchimento × (2 ou 3) = **43 a 51**; 2024 = 4 (processos 8 e 10) + 6 processos de preenchimento × (2 ou 3) = **16 a 22**; 2025 = 4 (processos 9 e 10) + 6 processos de preenchimento × (2 ou 3) = **16 a 22**. O Requirement 12.1 exige ao menos 20 em cada exercício, então pelo menos 4 dos 6 processos de preenchimento de 2024 e pelo menos 4 dos 6 de 2025 têm 3 empenhos. O total fica entre 83 e 95, dentro da faixa de 80 a 120. A alocação de referência é 20 em 2024, 20 em 2025 e 50 em 2026 (em 2024 e em 2025, 4 processos com 3 empenhos e 2 com 2; em 2026, 7 processos de preenchimento com 3 e 1 com 2), o que dá 90 empenhos. A tarefa 7.1 fixa os números definitivos dentro das faixas acima.

### 3.6 Empenhos (83 a 95 linhas, nominal 90: 2024 e 2025 com 20 a 22 cada, 2026 com 43 a 51)

Cada empenho é uma linha de `empenhos_expandidos` (seção "Components and Interfaces"), com:

- `cod_empenho`: sequencial por exercício, na ordem (`seq` do processo, ordinal), de 1 até o total do exercício; em 2026, os processos 1, 2 e 3 ficam com os `cod_empenho` 1 a 3, 4 a 6 e 7 a 9. `ano_empenho` é o do processo.
- `objeto`: template `'Despesa com <descrição de serviço> referente ao processo <SEI formatado> — <Figura/Conceito>.'`, sempre em português e não vazio (Requirement 12.7), citando a Figura/Conceito do seu processo.
- `sk_credor`: índice `(seq_processo + ordinal) % 19 + deslocamento`, sobre a lista de 19 Credor_PJ, exceto os empenhos reservados ao Credor_Folha (≥1, Requirement 12.11) e aos 2 Credor_PF (≥2 cada, Requirement 12.11) — estes são atribuídos por regra explícita (não pelo índice round-robin) às primeiras linhas de dois processos de preenchimento dedicados, garantindo a cobertura mínima sem depender de o módulo "acertar" por acaso.
- Empenhos do Credor_Folha: natureza com `cod_grupo='1'` (elemento `11` ou `13`) e, para ≥2 deles, dotação do grupo Folha de 2026 (Requirement 12.12).
- `sk_dotacao`: resolvida por `SELECT sk_dotacao FROM dw_smdhc.d_dotacao WHERE ano_exercicio = <ano_empenho> AND cod_dotacao_formatado = <literal da linha>` — nunca aponta para dotação de outro ano (Requirement 12.13, reforçado pelo gatilho `trg_fem_validar_ano`).
- `sk_natureza_despesa`: sempre um dos 9 elementos reais (nunca `-1`), cobrindo ≥6 elementos distintos por exercício (Requirement 12.14) pela mesma técnica de índice.
- Situação (`situacao_empenho`, calculada pela mesma fórmula do `dashboard_processos.py`, aplicada aos valores abaixo): entre os empenhos do seed, pelo menos 1 cai em cada uma das 5 categorias — reservamos 5 empenhos "modelo" (um por categoria) com valores desenhados para o resultado ser inequívoco:

| Categoria | `val_total_empenhado` | `val_anulado_empenho` | liquidado total | pago total | Por quê |
| --- | --- | --- | --- | --- | --- |
| `anulado` | 10.000,00 | 10.000,00 | 0,00 | 0,00 | líquido = 0 |
| `empenhado` | 20.000,00 | 0,00 | 0,00 | 0,00 | nada liquidado |
| `liquidado` | 20.000,00 | 0,00 | 8.000,00 | 0,00 | liquidado > 0, nada pago |
| `pago_parcial` | 20.000,00 | 0,00 | 15.000,00 | 6.000,00 | 0 < pago < líquido |
| `pago` | 20.000,00 | 0,00 | 20.000,00 | 20.000,00 | pago ≥ líquido |

Os demais empenhos (todos menos os 5 modelo) usam valores proporcionais ao seu elemento/processo (entre R$ 5.000 e R$ 60.000 de `val_total_empenhado`), sempre com `val_anulado_empenho=0`, liquidado ≤ empenhado líquido e pago ≤ liquidado total (Regras_Coerencia_Empenho, Requirement 12.9), e `data_emissao` dentro do `ano_empenho` e não posterior ao fim do mês da competência (12/2024, 12/2025 ou 11/2026 — Requirement 15.9).

Os ≥4 empenhos de emenda de 2026 (Requirement 12.15) são 4 das linhas dos processos 1–7 (ex.: um empenho de cada um dos processos 1, 2, 3 e 5) com `sk_dotacao` redirecionada para uma das 4 Dotacao_Emenda (`9101`–`9104`) em vez da dotação "natural" do seu elemento — o `objeto` continua citando a mesma Figura/Conceito do processo.

**Requisitos:** 12.1–12.16, 15.5, 15.9.

### 3.7 Contratos (18 linhas: 11 vigentes + 7 encerrados)

| Grupo | Qtde | Órgão | `ano_contrato` | `data_fim_vigencia` | `status` |
| --- | - | --- | --- | --- | --- |
| Vigentes | 6 | SMFCT | 2025 ou 2026 | `CURRENT_DATE + N`, N ∈ {30, 45, 60, 90, 120, 180} | `Vigente` |
| Vigentes | 5 | FMEACA | 2024, 2025 ou 2026 | `CURRENT_DATE + N`, N ∈ {30, 60, 90, 150, 240} | `Vigente` |
| Encerrados | 4 | SMFCT | 2024 | fixa, entre 2024-11-01 e 2025-06-30 | `Encerrado` |
| Encerrados | 3 | FMEACA | 2024 ou 2025 | fixa, entre 2025-01-01 e 2026-10-31 (< 2026-12-01) | `Encerrado` |

Cada contrato referencia, em `cod_processo`, um dos 30 Processo_SEI da seção 3.5 (Requirement 13.2), com ≥2 valores distintos de `ano_contrato` entre os 18 (aqui, 2024/2025/2026 aparecem todos). `objeto` é único por contrato e cita uma Figura_Exemplo ou Conceito_Exemplo (Requirement 13.5). `valor_principal`/`valor_assinado` variam de R$ 80.000 a R$ 4.000.000 (sempre > 0 e o valor atual sempre < R$ 10 bilhões, Requirement 13.10); `valor_pago ≤ valor_liquidado ≤ valor_empenhado_liquido ≤` valor atual em todos. Cada contrato fica num Processo_SEI próprio (18 dos 30 processos, entre eles os processos 1, 2 e 3, com `ano_contrato` 2026), então todo processo com contrato tem exatamente 1 contrato. `valor_empenhado_liquido`/`valor_liquidado`/`valor_pago` de cada contrato são **calculados como a soma** dos respectivos totais dos empenhos daquele processo (não um valor independente), satisfazendo a igualdade exata do Requirement 13.12 por construção, em vez de tentar acertar dois números de forma independente.

Cada contrato é ligado por `b_contrato_credor` (ponte, Bloco 7) a 1 ou 2 Credor_PJ que já têm empenho no mesmo processo (22 vínculos: 14 contratos com 1 e 4 com 2; lista literal de (`nk_contrato`, CNPJ) num `VALUES`, conferida contra os empenhos do processo, nunca um credor arbitrário; não se deriva por `SELECT DISTINCT` sobre os empenhos do processo porque cada processo tem de 2 a 6 Credor_PJ e a derivação ampla passaria de 2 vínculos por contrato) — isso garante `cnpjs_credores`/`credores_pessoa_juridica` não nulos (Requirement 13.3) e, no conjunto dos 18 contratos, ≥8 Credor_PJ distintos (Requirement 13.4, folgado: 17 PJ distintos ficam ligados). `sk_tipo_contrato` usa 3 valores fictícios (ex.: "Prestação de Serviços Contínuos", "Obras e Engenharia", "Fornecimento"), cobrindo ≥2 distintos (Requirement 13.14).

**Requisitos:** 13.1–13.14, 15.1, 15.3, 15.4.

### 3.8 Amostra de reservas, liquidações, compromissos a pagar e eventos de contrato (2026)

Toda a amostra fica na Competencia_2026 e ligada aos processos 1, 2 e 3 (3 dos 7 Processos_Exemplo), que assim exibem as 4 seções do detalhe de `/sei` ao mesmo tempo (Requirement 14.7):

| Tabela | Linhas | Ligação |
| --- | - | --- |
| `d_reserva`/`f_reserva_snapshot` | 6 | `cod_processo` dos processos 1, 2, 3 (2 reservas cada); `vl_saldo_reserva = vl_reservado - vl_cancelado_reserva - vl_empenhado ≥ 0` em todas; `vl_transferido_reserva = 0,00` |
| `f_liquidacao` | 8 | Ligadas a empenhos dos processos 1, 2, 3 (`(ano_empenho, cod_empenho)` existente em `vw_empenho_atual`); `vl_liquido > 0`; soma por empenho ≤ liquidado total do empenho |
| `d_compromisso_pagar`/`f_compromisso_pagar_snapshot` | 6 | `processo_empenho` = `cod_processo` do empenho; mesmo credor do empenho; `data_vencimento ≥ data_emissao`; `val_em_aberto = val_documento - val_cancelado - val_pago ≥ 0` |
| `f_contrato_evento` | 8 | Ligados aos contratos dos processos 1, 2, 3 (e mais 1 contrato fora desses, para somar ≥3 contratos distintos); `tipo_evento` com ≥2 valores entre `ADITAMENTO`, `REAJUSTE`, `HISTORICO`; `data_evento` entre a assinatura do contrato e 2026-12-01 |

Os processos 1, 2 e 3 (Turing, Ada Lovelace, Shannon) são, portanto, os "≥3 Processo_SEI com item em cada uma das 4 seções" do Requirement 14.7 e também 3 dos 7 Processos_Exemplo — não há conflito entre as duas exigências, só reaproveito do mesmo processo para as duas finalidades, o que reduz o volume total do seed.

**Requisitos:** 14.1–14.7.

## Dotações de 2026

### Como a invariante é derivada por construção

Cada dotação entra com **6 literais independentes** — `vl_orcado_ano`, `vl_congelado`, `vl_reservado_liquido`, `vl_empenhado_liquido`, `vl_liquidado`, `vl_pago_exercicio` — e todas as demais colunas financeiras de `f_dotacao_sof_snapshot` são **expressões SQL sobre esses 6 valores**, calculadas no próprio `SELECT` do `INSERT`, nunca digitadas de novo:

```sql
INSERT INTO dw_smdhc.f_dotacao_sof_snapshot (
    sk_dotacao, id_carga, id_requisicao, cod_origem_dado, ano_exercicio, ano_execucao,
    mes_referencia, data_competencia, data_inicial, data_final, data_extracao_fonte, extraido_em,
    hash_registro, sk_coordenacao, sk_politica,
    vl_orcado_ano, vl_suplementado, vl_credito_especial, vl_credito_extraordinario, vl_reduzido,
    vl_suplementado_liquido, vl_orcado_atualizado,
    vl_congelado, vl_bloqueado_decreto, vl_descongelado, vl_congelado_liquido,
    vl_disponivel, vl_reservado_liquido, vl_total_empenhado_bruto, vl_total_cancelado_empenho,
    vl_empenhado_liquido, vl_liquidado, vl_pago_exercicio, vl_saldo_dotacao
)
SELECT
    d.sk_dotacao, carga.id_carga, req.id_requisicao, 'PAINEL', 2026, 2026,
    11, DATE '2026-11-01', DATE '2026-11-01', DATE '2026-11-30', DATE '2026-12-01',
    TIMESTAMPTZ '2026-12-01 06:02:00-03',                   -- extraido_em fixo (Requirement 15.2)
    encode(sha512(convert_to(d.nk_dotacao || v.orcado_ano::TEXT, 'UTF8')), 'hex'),
    coord.sk_coordenacao, pol.sk_politica,
    v.orcado_ano, 0, 0, 0, 0,                               -- suplementado/créditos/reduzido = 0
    0,                        v.orcado_ano,                 -- suplementado_liquido / atualizado = orçado_ano
    v.congelado,  0,          v.orcado_ano - v.congelado,   -- bloqueado_decreto=0 / descongelado
    v.congelado,                                            -- congelado_liquido = congelado (bloqueado=0); o cartão "congelado" soma esta coluna, então v.congelado > 0 em todas as dotações (ajuste A1)
    v.orcado_ano - v.congelado,                             -- disponível = atualizado - congelado_liquido
    v.reservado_liquido,
    v.empenhado_liquido, 0,   v.empenhado_liquido,           -- bruto=líquido (cancelado=0)
    v.liquidado, v.pago,
    (v.orcado_ano - v.congelado) - v.empenhado_liquido - v.reservado_liquido   -- SALDO = disponível - empenhado - reservado
FROM (VALUES
    -- grupo, orgao, pa, elemento, orcado_ano, congelado, reservado_liquido, empenhado_liquido, liquidado, pago
    ('ATIVIDADE', 'SMFCT',  '5101', '39', 400000, 20000, 10000, 180000, 140000, 100000),
    ('ATIVIDADE', 'SMFCT',  '5102', '14', 350000, 15000,  8000, 150000, 120000,  90000)
    -- … as 18 linhas restantes, ver tabela abaixo
    ) AS v(grupo, orgao, pa, elemento, orcado_ano, congelado, reservado_liquido, empenhado_liquido, liquidado, pago)
JOIN dw_smdhc.d_dotacao AS d ON d.ano_exercicio = 2026
                            AND d.cod_dotacao_formatado = v.grupo || '-' || v.orgao || '-' || v.pa || '-' || v.elemento  -- grupo-órgão-PA-elemento (ajuste A2)
-- demais JOINs para carga/requisição/coordenação/política…
;
```

Com essa construção, **o Invariante_Saldo vale para 100% das linhas por definição da própria expressão SQL** (`vl_saldo_dotacao` nunca é um literal independente) — não há como a soma "fechar por acaso" nem "fechar errado por erro de digitação", porque o Postgres faz a subtração a partir das mesmas 4 colunas lidas pela view. A autoverificação do Bloco 8 ainda confere o resultado (Requirement 23.3), mas como checagem de regressão, não como a única linha de defesa.

### As 20 dotações

| # | Grupo | Órgão | PA | Elemento | Orçado = Atualizado | Congelado | Reservado líq. | Empenhado líq. | Liquidado | Pago | **Saldo (calculado)** |
| - | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Atividade | SMFCT | 5101 | 39 | 400.000 | 20.000 | 10.000 | 180.000 | 140.000 | 100.000 | **190.000** |
| 2 | Atividade | SMFCT | 5102 | 14 | 350.000 | 15.000 | 8.000 | 150.000 | 120.000 | 90.000 | **177.000** |
| 3 | Atividade | SMFCT | 5103 | 30 | 500.000 | 25.000 | 12.000 | 220.000 | 180.000 | 150.000 | **243.000** |
| 4 | Atividade | SMFCT | 5104 | 33 | 300.000 | 12.000 | 6.000 | 120.000 | 90.000 | 70.000 | **162.000** |
| 5 | Atividade | SMFCT | 5105 | 36 | 450.000 | 18.000 | 9.000 | 200.000 | 160.000 | 120.000 | **223.000** |
| 6 | Atividade | SMFCT | 5106 | 51 | 380.000 | 16.000 | 8.000 | 170.000 | 130.000 | 100.000 | **186.000** |
| 7 | Atividade | SMFCT | 5107 | 52 | 420.000 | 20.000 | 10.000 | 190.000 | 150.000 | 110.000 | **200.000** |
| 8 | Atividade | FMEACA | 5108 | 39 | 360.000 | 14.000 | 7.000 | 160.000 | 130.000 | 100.000 | **179.000** |
| 9 | Atividade | FMEACA | 5109 | 14 | 410.000 | 17.000 | 9.000 | 180.000 | 140.000 | 110.000 | **204.000** |
| 10 | Atividade | FMEACA | 5110 | 30 | 330.000 | 13.000 | 6.000 | 140.000 | 110.000 | 80.000 | **171.000** |
| 11 | Atividade | FMEACA | 5111 | 33 | 470.000 | 19.000 | 10.000 | 210.000 | 170.000 | 130.000 | **231.000** |
| 12 | Atividade | FMEACA | 5112 | 36 | 390.000 | 15.000 | 8.000 | 170.000 | 135.000 | 100.000 | **197.000** |
| 13 | Atividade | FMEACA | 5113 | 51 | 340.000 | 13.000 | 7.000 | 150.000 | 115.000 | 85.000 | **170.000** |
| 14 | Folha | SMFCT | 5114* | 11 | 2.400.000 | 24.000 | 0 | 2.000.000 | 2.000.000 | 1.900.000 | **376.000** |
| 15 | Folha | FMEACA | 5114* | 11 | 1.800.000 | 18.000 | 0 | 1.500.000 | 1.500.000 | 1.450.000 | **282.000** |
| 16 | Folha | FMEACA | 5114* | 13 | 1.200.000 | 12.000 | 0 | 1.000.000 | 1.000.000 | 950.000 | **188.000** |
| 17 | Emenda | SMFCT | 9101 | 39 | 250.000 | 5.000 | 5.000 | 150.000 | 120.000 | 90.000 | **90.000** |
| 18 | Emenda | SMFCT | 9102 | 36 | 180.000 | 3.000 | 3.000 | 100.000 | 80.000 | 60.000 | **74.000** |
| 19 | Emenda | FMEACA | 9103 | 33 | 220.000 | 4.000 | 4.000 | 130.000 | 100.000 | 75.000 | **82.000** |
| 20 | Emenda | FMEACA | 9104 | 39 | 160.000 | 3.000 | 2.000 | 90.000 | 70.000 | 50.000 | **65.000** |

\* As linhas de Folha reaproveitam o PA `5114` (Simone de Beauvoir — Programa LGBTI Municipal) só para não precisar de um PA extra dedicado a "Gestão de Pessoal"; isso não quebra nenhuma regra (Requirement 7.6/8.13 não proíbem um PA ser usado por mais de uma dotação, nem exigem que a pauta "combine" com o grupo orçamentário). Como as linhas 15 e 16 repetem o PA e o órgão, o código da dotação inclui o elemento (`FOLHA-FMEACA-5114-11` e `FOLHA-FMEACA-5114-13`), e assim cada `cod_dotacao_formatado` e cada `nk_dotacao` é único (ajuste A2).

**Congelado da Folha (ajuste A1).** O cartão "congelado" soma `vl_congelado_liquido` (`dashboard.py`, `METRICAS`), que no seed é `vl_congelado` (o `vl_bloqueado_decreto` é 0). Com congelado 0 nas três dotações de Folha, a soma do grupo seria 0, e o Requirement 8.10, o 17.5 (`quebra.folha` maior que zero) e o 22.2 (fatia da Folha maior que zero em `composicao_grupo`) falhariam. Por isso as três dotações de Folha têm congelado de 24.000, 18.000 e 12.000, e o saldo (calculado) cai para 376.000, 282.000 e 188.000.

Conferindo os totais por grupo (Requirement 8.10, soma > 0 em cada uma das 8 métricas × 3 grupos; as sete métricas diferentes de "congelado" são positivas em toda linha, e "congelado" é positivo em toda linha depois do ajuste A1): Atividades = 13 dotações (SMFCT 7 + FMEACA 6, dentro de 12–14); Folha = 3 (SMFCT 1 + FMEACA 2, dentro de 2–3); Emendas = 4 (SMFCT 2 + FMEACA 2, dentro de 3–4); total 20 (dentro de 18–22, e dentro da faixa efetiva 18–21 das premissas), 10 dotações por órgão (≥4 exigido). Soma de `vl_orcado_atualizado` em 2026 = 5.100.000 (Atividades) + 5.400.000 (Folha) + 810.000 (Emendas) = **11.310.000**.

Toda dotação referencia `sk_orgao`, `sk_unidade`, `sk_funcao`, `sk_subfuncao`, `sk_programa`, `sk_projeto_atividade`, `sk_natureza_despesa`, `sk_fonte_recurso`, `sk_tipo_credito_orc`, `sk_administracao` do seu próprio exercício (2026) e diferentes de `-1` (Requirement 8.11); `sk_emenda` fica `-1` mesmo nas 4 Dotacao_Emenda (ver "Riscos e Decisões"); `cod_dotacao_formatado` e `nk_dotacao` são a concatenação `grupo || '-' || orgao || '-' || pa || '-' || elemento` (única por construção, nunca repetida na tabela acima; o elemento entra no código por causa das linhas 15 e 16, ajuste A2). As dotações de 2024 e 2025 seguem a mesma regra dentro do próprio exercício, porque `uq_dotacao_ativa` exige `nk_dotacao` único por `ano_exercicio`.

As 4 Dotacao_Emenda (linhas 17–20) recebem `ind_emnd_orcm = 'S'` e `cod_projeto_atividade` iniciado por `9` (Requirement 8.3); as 16 demais recebem `ind_emnd_orcm` diferente de `S` (`'N'`), `sk_emenda = -1` e PA não iniciado por `9` (Requirement 8.4); as 3 Dotacao_Folha (linhas 14–16) recebem `cod_grupo = '1'` e as 17 demais um `cod_grupo` diferente de `1` (`'3'` ou `'4'`, conforme o elemento — Requirement 8.5).

**Requisitos:** 8.1–8.13, 15.5, 15.6, 15.7, 23.3.

## Despesa SOF de 2024 e 2025

Mesma técnica de "poucos literais + resto calculado": cada linha de `f_despesa_sof_snapshot` recebe `val_orcado_inicial`, `val_suplementado`, `val_congelado`, `val_reservado`, `val_empenhado`, `val_liquidado`, `val_pago_exercicio` como literais e deriva `val_orcado_atualizado = val_orcado_inicial + val_suplementado - val_reduzido(=0)`, `val_disponivel = val_descongelado = val_orcado_atualizado - val_congelado`, `val_reservado_liquido = val_reservado (val_cancelado_reserva=0)`, `val_empenhado_liquido = val_empenhado (val_anulado_empenho=0)` por expressão, nunca por um segundo literal independente.

| Órgão | Ano | Mês | Orçado inicial | Atualizado | Congelado | Reservado líq. | Empenhado líq. | Liquidado | Pago |
| --- | - | - | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SMFCT | 2024 | 6 | 3.000.000 | 3.000.000 | 50.000 | 30.000 | 800.000 | 600.000 | 500.000 |
| SMFCT | 2024 | 9 | 3.000.000 | 3.100.000 | 60.000 | 35.000 | 1.400.000 | 1.100.000 | 950.000 |
| SMFCT | 2024 | 12 | 3.000.000 | 3.200.000 | 70.000 | 40.000 | 2.000.000 | 1.700.000 | 1.500.000 |
| FMEACA | 2024 | 6 | 2.000.000 | 2.000.000 | 30.000 | 20.000 | 500.000 | 380.000 | 300.000 |
| FMEACA | 2024 | 9 | 2.000.000 | 2.050.000 | 35.000 | 22.000 | 900.000 | 700.000 | 600.000 |
| FMEACA | 2024 | 12 | 2.000.000 | 2.100.000 | 40.000 | 25.000 | 1.300.000 | 1.050.000 | 900.000 |
| SMFCT | 2025 | 6 | 3.200.000 | 3.200.000 | 55.000 | 32.000 | 850.000 | 650.000 | 550.000 |
| SMFCT | 2025 | 9 | 3.200.000 | 3.300.000 | 65.000 | 37.000 | 1.500.000 | 1.200.000 | 1.000.000 |
| SMFCT | 2025 | 12 | 3.200.000 | 3.400.000 | 75.000 | 42.000 | 2.200.000 | 1.850.000 | 1.600.000 |
| FMEACA | 2025 | 6 | 2.100.000 | 2.100.000 | 32.000 | 21.000 | 550.000 | 420.000 | 340.000 |
| FMEACA | 2025 | 9 | 2.100.000 | 2.150.000 | 37.000 | 23.000 | 950.000 | 750.000 | 640.000 |
| FMEACA | 2025 | 12 | 2.100.000 | 2.200.000 | 42.000 | 26.000 | 1.400.000 | 1.120.000 | 950.000 |

Conferências (Requirement 9.6–9.7):
- `val_orcado_inicial` é idêntico nos 3 meses de cada (órgão, ano) — por exemplo SMFCT/2024 = 3.000.000 nos meses 6, 9 e 12.
- `val_orcado_atualizado` nunca decresce dentro do mesmo (órgão, ano): SMFCT/2024 vai 3.000.000 → 3.100.000 → 3.200.000.
- `val_empenhado_liquido`, `val_liquidado` e `val_pago_exercicio` crescem estritamente mês a mês em todas as 4 séries (verificado linha a linha na tabela acima).
- `val_empenhado_liquido ≥ val_liquidado ≥ val_pago_exercicio ≥ 0` em toda linha.
- `val_empenhado_liquido + val_reservado_liquido ≤ val_disponivel` em toda linha (ex.: dez/2024 SMFCT: 2.000.000 + 40.000 = 2.040.000 ≤ 3.200.000 − 70.000 = 3.130.000).
- Total dos 2 órgãos em dezembro: 2024 = 3.200.000 + 2.100.000 = **5.300.000**; 2025 = 3.400.000 + 2.200.000 = **5.600.000** ≥ 5.300.000; e o total de `vl_orcado_atualizado` de 2026 (11.310.000, seção anterior) ≥ 5.600.000 — a cadeia de não regressão 2024→2025→2026 fecha com os três valores calculados de forma independente nesta seção e na anterior.

Cada linha usa `cod_origem_dado='SOF_API'`, `data_competencia` no dia 1 do mês (`2024-06-01`, `2024-09-01`, …), e liga-se a uma Requisicao_Sintetica do endpoint `despesas` cujos parâmetros `anoDotacao`/`mesDotacao` são iguais ao ano/mês da linha (Requirement 9.3) — ver "Metadados de Carga". `f_despesa_sof_snapshot` não recebe `sk_unidade`, `sk_funcao`, `sk_subfuncao`, `sk_programa`, `sk_projeto_atividade`, `sk_categoria_despesa`, `sk_grupo_despesa`, `sk_modalidade`, `sk_elemento`, `sk_fonte_recurso` (ficam `NULL`; as únicas chaves dimensionais preenchidas são `sk_empresa` e `sk_orgao`), o que garante por construção que `confirmar_sem_sobreposicao` (`dashboard.py`) nunca encontra duas linhas do mesmo órgão/mês com níveis de detalhe diferentes — há exatamente 1 linha por (ano, mês, órgão), nunca mais (Requirement 9.1).

**`ordinal_registro` (ajuste A5).** Cada requisição `despesas` cobre os 2 órgãos (`qtd_registros = 2`), então as duas linhas de fato dela têm o mesmo `id_requisicao`. A constraint `uq_fso_requisicao_registro` é `UNIQUE (id_requisicao, ordinal_registro)`, e `ordinal_registro` vale 1 por padrão: sem valor explícito, a segunda linha de cada requisição violaria a unicidade. Por isso o seed grava `ordinal_registro = 1` na linha do SMFCT e `ordinal_registro = 2` na do FMEACA, nas 6 requisições. As 12 linhas da tabela acima são 2 órgãos × 6 requisições.

**Requisitos:** 9.1–9.7, 15.5.

## Metadados de Carga e Requisições

### As 2 Cargas_Sinteticas

| `id_carga` (esperado) | `codigo_execucao` | `cod_origem_dado` | Endpoints cobertos | `status` |
| - | --- | --- | --- | --- |
| 1 | `SEED-PAINEL-DEMO-PAINEL-20261201` | `PAINEL` | `PAINEL_DOTACOES`, `PAINEL_RESERVAS` | `SUCESSO` |
| 2 | `SEED-PAINEL-DEMO-SOFAPI-20261201` | `SOF_API` | `despesas`, `empenhos`, `liquidacoes`, `compromissosPagar`, `contratos` | `SUCESSO` |

Duas cargas bastam para cumprir "2 a 3, com ao menos 1 PAINEL e 1 SOF_API" (Requirement 6.1–6.2) com o mínimo de peças — não há Carga_Sintetica de origem `CADASTRO` (decisão registrada em "Riscos e Decisões"). `id_carga` nunca é escrito explicitamente: como são os dois primeiros `INSERT`s em `controle_carga` depois do `TRUNCATE ... RESTART IDENTITY`, o Postgres atribui 1 e 2 por conta própria, e toda referência posterior resolve o `id_carga` por `SELECT id_carga FROM dw_smdhc.controle_carga WHERE cod_origem_dado = 'PAINEL' | 'SOF_API'` (chave natural "qual é a carga PAINEL/SOF_API", nunca o número 1/2 escrito à mão).

`iniciado_em`/`finalizado_em` são literais fixos no fuso `America/Sao_Paulo`: Carga 1 `2026-12-01 06:00:00-03` → `06:05:00-03`; Carga 2 `2026-12-01 06:10:00-03` → `06:25:00-03` (Requirement 15.8). `qtd_requisicoes` é preenchida em duas etapas: o `INSERT` das cargas usa `0` como placeholder, e depois do `INSERT` de todas as Requisicoes_Sinteticas (que já existem com `status_sof='OK'`, nunca `PENDENTE`) um `UPDATE` recalcula o valor real:

```sql
UPDATE dw_smdhc.controle_carga AS c
SET qtd_requisicoes = (
    SELECT count(*) FROM dw_smdhc.etl_requisicao AS r WHERE r.id_carga = c.id_carga
);
```

Esse `UPDATE` dispara de novo o gatilho `trg_carga_validar_finalizacao`, que continua passando porque, neste ponto, nenhuma requisição está `PENDENTE` — a ordem (cargas → requisições → `UPDATE` de contagem) evita ter que adivinhar `qtd_requisicoes` de antemão e elimina o risco de errar a contagem na mão (Requirement 6.5).

### Requisicoes_Sinteticas: granularidade por endpoint

A tabela abaixo é a mesma lógica de `validar_origem_requisicao` (DDL L273–422) lida ao contrário: cada linha mostra de que "chave" depende uma requisição daquele endpoint, e portanto quantas linhas o Script_Seed precisa.

| `cod_endpoint` | Parâmetros obrigatórios (`cfg_endpoint`) | Granularidade de 1 requisição | Nº de requisições no seed |
| --- | --- | --- | --- |
| `PAINEL_DOTACOES` | nenhum | 1 chamada cobre toda a Competencia_2026 | 1 |
| `PAINEL_RESERVAS` | nenhum | 1 chamada cobre a amostra de 2026 | 1 |
| `despesas` | `anoDotacao`, `mesDotacao` | 1 por (ano, mês) | 6 (2 anos × 3 meses) |
| `empenhos` | `anoEmpenho`, `mesEmpenho` | 1 por (ano, mês) — cobre todos os empenhos daquele mês | 3 (2024/12, 2025/12, 2026/11) |
| `liquidacoes` | `codEmpenho`, `anoEmpenho`, `codEmpresa` | 1 por empenho que tem liquidação | ≈5 (empenhos distintos atingidos pelas 8 liquidações) |
| `compromissosPagar` | `anoEmpenho` | 1 por ano com compromisso (aqui, só 2026) | 1 |
| `contratos` | `anoContrato` | 1 por `ano_contrato` distinto usado pelos 18 contratos | 3 (2024, 2025, 2026) |

Total ≈ 20 Requisicoes_Sinteticas (a lista acima soma 1+1+6+3+5+1+3 = 20, o número usado na tabela "Data Models"; qualquer ajuste fino na fase de implementação fica muito abaixo do limite de 3.000 linhas do Requirement 24.1).

Cada requisição grava em `parametros` um objeto JSON com os parâmetros exigidos por `cfg_endpoint.parametros_obrigatorios` daquele endpoint, como string não vazia e igual ao `ano_referencia`/`mes_referencia` da própria requisição — e, como o gatilho `validar_origem_requisicao` **preenche automaticamente** `NEW.ano_referencia`/`NEW.mes_referencia` a partir desses parâmetros quando a coluna chega `NULL` (L395–410 da DDL), o Script_Seed simplesmente deixa as duas colunas de fora do `INSERT` e confia no gatilho — eliminando outra classe de "os dois valores não bateram" (Requirement 6.9).

`metodo` é `'FILE'` para `PAINEL_DOTACOES`/`PAINEL_RESERVAS` e `'GET'` para `despesas`/`empenhos`/`liquidacoes`/`compromissosPagar`/`contratos` (Requirement 6.7 — e o próprio gatilho rejeitaria a combinação errada, então o requisito é também uma garantia estrutural, não só uma escolha). `finalidade='PUBLICACAO'`, `status_sof='OK'`, `finalizado_em` = `iniciado_em` da sua carga + alguns segundos.

**`http_status` (ajuste A5).** A constraint `chk_requisicao_status_http` aceita qualquer requisição `FILE`, mas exige, em toda requisição `GET` com `status_sof` `OK` ou `SEM_REGISTROS`, `http_status` não nulo entre 200 e 299. Por isso as requisições `GET` do seed (`despesas`, `empenhos`, `liquidacoes`, `compromissosPagar` e `contratos`) gravam `http_status = 200`, e as `FILE` (PAINEL) deixam `http_status` nulo; `chk_requisicao_http` só exige a faixa 100 a 599 quando o campo é preenchido.

**Parâmetros das requisições PAINEL (ajuste A5).** `PAINEL_DOTACOES` e `PAINEL_RESERVAS` não têm parâmetro obrigatório em `cfg_endpoint`, e a DDL aceitaria `parametros = '{}'`. O seed grava mesmo assim `anoReferencia = '2026'` e `mesReferencia = '11'` em `parametros`, como o ETL faz nas fontes de arquivo (`pipelines/base.py`), para que o gatilho preencha `ano_referencia = 2026` e `mes_referencia = 11`. Essas são as chaves de ano e de mês que `validar_origem_requisicao` reconhece nos endpoints PAINEL; os valores são texto escalar não vazio.

### `hash_parametros`: calculado uma vez, nunca duplicado "de memória"

```sql
WITH parametros_despesa (ano, mes) AS (
    VALUES (2024,6), (2024,9), (2024,12), (2025,6), (2025,9), (2025,12)
),
com_payload AS (
    SELECT ano, mes,
           jsonb_build_object('anoDotacao', ano::TEXT, 'mesDotacao', mes::TEXT) AS parametros
    FROM parametros_despesa
)
INSERT INTO dw_smdhc.etl_requisicao
    (id_carga, cod_endpoint, metodo, finalidade, parametros, hash_parametros,
     http_status, status_sof, qtd_registros, iniciado_em, finalizado_em)
SELECT
    (SELECT id_carga FROM dw_smdhc.controle_carga WHERE cod_origem_dado = 'SOF_API'),
    'despesas', 'GET', 'PUBLICACAO', parametros,
    encode(sha512(convert_to(parametros::TEXT, 'UTF8')), 'hex'),
    200, 'OK', 2,
    TIMESTAMPTZ '2026-12-01 06:10:00-03', TIMESTAMPTZ '2026-12-01 06:10:05-03'
FROM com_payload;
```

`dw_smdhc.hash_sha512` exige exatamente 128 hexadecimais minúsculos; `encode(..., 'hex')` do Postgres já devolve minúsculas, e `sha512()` sempre produz 64 bytes (=128 hex), então o formato é garantido pela própria função, não por uma checagem adicional (Requirement 3.5/6.10). Quando uma linha de fato (`f_despesa_sof_snapshot.hash_filtros`) precisa do mesmo hash da sua requisição, o `INSERT` do fato **relê** o valor já gravado, por `SELECT hash_parametros FROM dw_smdhc.etl_requisicao WHERE cod_endpoint='despesas' AND ano_referencia=<ano> AND mes_referencia=<mes>` — nunca recalcula a expressão `sha512(...)` uma segunda vez. Isso evita depender de que duas chamadas independentes a `jsonb_build_object` sempre serializem byte a byte da mesma forma (o que é verdade no Postgres, mas não precisa ser verdade para o script estar certo): o valor usado no fato **é**, literalmente, o `hash_parametros` que o `INSERT` da requisição já gravou, e o gatilho `trg_fso_hash_filtros` (`validar_hash_filtros`) apenas confere que `hash_filtros` é igual a ele.

### Mapa_Fato_Endpoint → fato

| Tabela de fato | Endpoints aceitos (`validar_contexto_fato`) | Carga usada |
| --- | --- | --- |
| `f_dotacao_sof_snapshot` | `PAINEL_DOTACOES` | PAINEL |
| `f_reserva_snapshot` | `PAINEL_RESERVAS` | PAINEL |
| `f_despesa_sof_snapshot` | `despesas` | SOF_API |
| `f_empenho_snapshot_mensal` | `empenhos`, `PAINEL_EMPENHOS` | SOF_API (usa `empenhos`) |
| `f_liquidacao` | `liquidacoes`, `PAINEL_LIQUIDACOES` | SOF_API (usa `liquidacoes`) |
| `f_compromisso_pagar_snapshot` | `compromissosPagar` | SOF_API |
| `f_contrato_snapshot`, `f_contrato_evento` | `contratos`, `PAINEL_CONTRATOS`, `CADASTRO_CONTRATOS` | SOF_API (usa `contratos`) |

Como cada fato só aceita os endpoints desta tabela e a carga precisa ter a mesma origem do endpoint (gatilho `validar_contexto_fato`), a tabela acima é, ao mesmo tempo, a prova de que a escolha de 2 cargas (PAINEL e SOF_API) é suficiente: todo fato do seed tem pelo menos um endpoint coberto por uma das duas.

**Requisitos:** 5.1, 5.2, 6.1–6.12, 8.6, 9.3, 15.5, 15.8.

## Mapeamento Tela → View → Dados do Seed → Critério de Aparecimento

| Tela | Views que lê | Dados do seed que a alimentam | Por que aparece sem vazio |
| --- | --- | --- | --- |
| `/` (Visão Executiva) | `vw_dotacao_atual`, `vw_despesa_sof`, `vw_catalogo_orgao_unidade` | 20 dotações 2026 (seção "Dotações de 2026"); 12 linhas de despesa SOF 2024/2025 (seção "Despesa SOF"); catálogo de órgão/unidade dos 3 exercícios | 2026 tem as 3 quebras (Ativ./Folha/Emendas) com soma > 0 em cada cartão (Requirement 8.10); 2024/2025 têm os 3 meses com série crescente (Requirement 9.6); `vw_catalogo_orgao_unidade` nunca fica vazia porque todo órgão tem `sk_orgao <> -1` |
| `/sei` (Processo SEI) | `vw_empenho_atual`, `vw_reserva_atual`, `vw_contrato_atual`, `vw_liquidacao`, `vw_compromisso_pagar_atual` | ≈90 empenhos (83 a 95) / 30 processos (seções "Processos SEI"/"Empenhos"); amostra de 6 reservas, 8 liquidações, 6 compromissos (seção "Amostra"); 18 contratos | Busca por número (16 dígitos ou formatado) e por texto (Conceitos_Exemplo) sempre acha algo porque os 7 Processos_Exemplo e os 9 Conceitos_Exemplo estão cobertos por construção (Requirement 18.2–18.3); os processos 1–3 têm as 4 seções não vazias (Requirement 18.5/18.9) |
| `/fornecedores` | `vw_empenho_atual` (catálogo agregado), `vw_contrato_atual` (por `cnpjs_credores`) | 21 credores, ≈90 empenhos, 18 contratos, 22 vínculos `b_contrato_credor` | ≥10 fornecedores com empenho em cada ano (Requirement 19.4) porque 19 Credor_PJ têm ≥1 empenho cada (Requirement 12.11); selo de Folha e grupo de PF sempre aparecem porque há exatamente 1 Credor_Folha e 2 Credor_PF com empenho (Requirement 19.2–19.3); contratos vigentes e encerrados aparecem porque ambos os grupos têm ≥1 fornecedor ligado (Requirement 19.8) |
| `/emendas` | catálogo de `vw_empenho_atual` filtrado por `is_emenda_parlamentar`, rota genérica de `vw_dotacao_atual` | 4 Dotacao_Emenda; ≥4 empenhos de emenda (seção "Empenhos") | `is_emenda_parlamentar` é verdadeiro só por `ind_emnd_orcm='S'` nas 4 dotações (Requirement 20.1); os empenhos redirecionados (seção "Empenhos") aparecem no detalhe de pelo menos uma emenda (Requirement 20.2–20.3); a coordenação de cada emenda vem de `f_dotacao_sof_snapshot.sk_coordenacao`, sempre preenchida com uma das 3 Coordenações (nunca "Não informada", Requirement 20.6) |
| `/contratos` | `vw_contrato_atual`, `vw_contrato_evento` | 18 contratos, 8 eventos | ≥8 vigentes e ≥4 encerrados (Requirement 21.5) por construção (seção "Contratos"); ≥2 anos e os 2 órgãos sempre presentes nos filtros; eventos aparecem no detalhe de ≥3 contratos (Requirement 21.4) |
| `/relatorios` e `/relatorios/ver` | combinação de todas as views acima, via `GET /v1/dashboard/*` | todos os dados anteriores | os 9 Blocos_Relatorio em 2026 usam as mesmas 20 dotações/≈90 empenhos/18 contratos; em 2024/2025 (mês 6/9/12) usam as 12 linhas de despesa SOF e a fração dos 90 empenhos daquele exercício — os blocos `composicao_grupo`/`mapa_pas` mostram o aviso de "fonte sem quebra" nesses anos (Requirement 22.10), que é comportamento do Painel já existente, não uma falha do seed |

**Requisitos:** 16.1–16.7, 17.1–17.13, 18.1–18.9, 19.1–19.10, 20.1–20.6, 21.1–21.5, 22.1–22.12.

## Geração e Validação de CNPJ/CPF

### Algoritmo (módulo 11 da Receita Federal), em SQL puro, sem função permanente

Um CNPJ válido de 14 dígitos `d1 d2 … d12 DV1 DV2` satisfaz:

- `DV1 = f(d1..d12 com pesos [5,4,3,2,9,8,7,6,5,4,3,2])`
- `DV2 = f(d1..d12,DV1 com pesos [6,5,4,3,2,9,8,7,6,5,4,3,2])`
- `f(soma) = 0` se `soma mod 11 ∈ {0,1}`, senão `f(soma) = 11 - (soma mod 11)`

Expresso como uma única expressão SQL, sem `CREATE FUNCTION` (atende Requirement 3.1/3.2 e o pedido explícito de "sem criar função permanente"), usando `unnest` para somar os produtos dígito×peso:

```sql
-- p_doc: os 12 primeiros dígitos (TEXT); devolve os 2 dígitos verificadores concatenados
WITH pesos_dv1(idx, peso) AS (
    VALUES (1,5),(2,4),(3,3),(4,2),(5,9),(6,8),(7,7),(8,6),(9,5),(10,4),(11,3),(12,2)
),
soma_dv1 AS (
    SELECT sum(substr(p_doc, idx, 1)::INT * peso) AS s FROM pesos_dv1
),
dv1 AS (
    SELECT CASE WHEN s % 11 IN (0,1) THEN 0 ELSE 11 - (s % 11) END AS d FROM soma_dv1
),
pesos_dv2(idx, peso) AS (
    VALUES (1,6),(2,5),(3,4),(4,3),(5,2),(6,9),(7,8),(8,7),(9,6),(10,5),(11,4),(12,3),(13,2)
),
doc13 AS (SELECT p_doc || (SELECT d FROM dv1)::TEXT AS v),
soma_dv2 AS (
    SELECT sum(substr((SELECT v FROM doc13), idx, 1)::INT * peso) AS s FROM pesos_dv2
),
dv2 AS (
    SELECT CASE WHEN s % 11 IN (0,1) THEN 0 ELSE 11 - (s % 11) END AS d FROM soma_dv2
)
SELECT (SELECT d FROM dv1)::TEXT || (SELECT d FROM dv2)::TEXT;
```

Essa mesma expressão (como subconsulta correlacionada, uma linha por `d_credor` de 14 dígitos) é o que a Autoverificação do Bloco 8 executa para confirmar cada CNPJ — ela nunca "confia" na tabela da seção 3.4, recalcula.

### Os 19 CNPJs sintéticos, com demonstração de um deles

Todo CNPJ de 14 dígitos do seed segue a regra registrada no `requirements.md`: raiz `990000NN` (8 primeiros dígitos), ordem `0001` (posições 9–12) e 2 DVs calculados pela fórmula acima. Os 18 Credor_PJ comuns usam as raízes `99000001` a `99000018` (NN de 01 a 18) e o Credor_Folha usa a raiz `99000019`. A faixa é claramente fictícia e evita raízes baixas como `00000000` (por exemplo, `00000000000191`). A tabela da seção 3.4 lista o resultado.

**Demonstração passo a passo** para o Credor_Folha (`99000019000103`, base `990000190001`, com `d1..d8 = 99000019` e ordem `0001`):

1. `DV1`: soma sobre os 12 primeiros dígitos `9,9,0,0,0,0,1,9,0,0,0,1` com pesos `[5,4,3,2,9,8,7,6,5,4,3,2]` = `45+36+0+0+0+0+7+54+0+0+0+2 = 144`. `144 mod 11 = 1` (pois `11×13=143`). Como `1 ∈ {0,1}`, `DV1 = 0`.
2. `DV2`: soma sobre os 13 primeiros dígitos (`990000190001` + `0`) com pesos `[6,5,4,3,2,9,8,7,6,5,4,3,2]` = `54+45+0+0+0+0+8+63+0+0+0+3+0 = 173`. `173 mod 11 = 8` (pois `11×15=165`). `DV2 = 11 - 8 = 3`.
3. CNPJ = `99000019` + `0001` + `0` + `3` = **`99000019000103`**. Esse valor não é o `CNPJ_FOLHA_PAGAMENTO` do código (`dashboard_fornecedores.py` L131): o selo da folha dispara pelo nome, que começa com "Folha de Pagamento" (`eh_folha_pagamento`, L371 a L379).

Os demais 18 (raízes `99000001`…`99000018`, ordem `0001`) foram calculados com a mesma fórmula; a tabela completa está na seção 3.4. A implementação deve recalcular cada um com a expressão acima antes de gravar os literais no arquivo final — a autoverificação do Bloco 8 é a rede de segurança caso algum dígito tenha sido transcrito errado neste documento.

### CPF_Invalido: dois valores que falham só no segundo dígito verificador

O algoritmo de referência é `cpf_valido` (`src/smdhc_etl/utils/lgpd.py` L66–81): pesos `10,9,…,2` sobre os 9 primeiros dígitos para o 1º DV, pesos `11,10,…,2` sobre os 10 primeiros (9 + DV1) para o 2º, `DV = (soma×10) mod 11 mod 10`, rejeitando também sequências de um único dígito repetido.

| CPF_Invalido | 9 primeiros dígitos | 1º DV esperado por `cpf_valido` | 10º dígito do literal | Resultado |
| --- | --- | --- | --- | --- |
| `00000000001` | `000000000` | soma=0 → `(0×10) mod 11 mod 10 = 0` | `0` (bate) | mas o 2º DV (sobre os 10 primeiros, todos `0`) também dá `0`, e o 11º dígito do literal é `1 ≠ 0` → **inválido** |
| `00000000002` | `000000000` | mesma conta, 1º DV = `0`, 10º dígito do literal = `0` (bate) | — | 2º DV = `0`, 11º dígito do literal = `2 ≠ 0` → **inválido** |

Os dois têm `length(set(dígitos)) > 1` (não são sequência de um único algarismo repetido, o que `cpf_valido` rejeitaria por outro motivo), então a única razão de serem inválidos é o dígito verificador errado — exatamente o que o Requirement 10.6/11.2 pede. São distintos entre si (Requirement 11.2).

### Verificação na Autoverificação (Bloco 8)

```sql
-- nenhum credor de 14 dígitos pode ter DV diferente do calculado
IF EXISTS (
    SELECT 1 FROM dw_smdhc.d_credor
    WHERE length(num_cpf_cnpj) = 14
      AND num_cpf_cnpj <> ( /* expressão de DV1||DV2 da seção anterior, aplicada a left(num_cpf_cnpj,12) */ )
) THEN
    RAISE EXCEPTION 'Autoverificacao: existe CNPJ sintético com dígito verificador inválido';
END IF;

-- os 2 credores PF devem reprovar no mesmo algoritmo que o `cpf_valido` do backend usa
IF EXISTS (
    SELECT 1 FROM dw_smdhc.d_credor
    WHERE txt_tipo_natureza = 'F'
      AND ( /* expressão equivalente a cpf_valido(num_cpf_cnpj) */ ) = TRUE
) THEN
    RAISE EXCEPTION 'Autoverificacao: um Credor_PF tem CPF que passaria a validação (deveria ser inválido)';
END IF;
```

**Requisitos:** 3.1, 3.2, 10.4–10.6, 11.1–11.3, 11.9, 23.5, 23.6.

## Error Handling

O `Script_Seed` não trata erro: ele **propaga** todo erro como abort de transação, porque a única saída aceitável diante de qualquer desvio é não persistir nada (Requirement 2.5). Há três camadas de detecção de erro, da mais cedo à mais tardia:

| Camada | Quando dispara | Mecanismo | Mensagem |
| --- | --- | --- | --- |
| 1. Travas de ambiente (Bloco 1) | Antes de qualquer `TRUNCATE`/`INSERT` | `DO $$ IF ... RAISE EXCEPTION $$` sobre `current_database()`/`current_user` | Nomeia o banco/papel encontrado e o esperado (seção "Architecture") |
| 2. Gatilhos da DDL_Referencia (Blocos 4–7) | Em cada `INSERT`/`UPDATE`, automaticamente | `validar_contexto_fato`, `validar_origem_requisicao`, `validar_finalizacao_carga`, `validar_ano_referencias`, `validar_hash_filtros`, `validar_scd_credor`/`validar_scd_dotacao`/`validar_intervalo_ponte`, mais todo `CHECK`/`NOT NULL`/FK — nenhum é desabilitado | Mensagem própria de cada gatilho/constraint da DDL_Referencia (não controlada pelo Script_Seed); se qualquer uma disparar, é sinal de que o design deste documento tem um erro e precisa de correção, não de contorno |
| 3. Autoverificação (Bloco 8) | Depois do último `INSERT`, antes do `COMMIT` | `DO $$ ... RAISE EXCEPTION $$` sobre as 24 Correctness Properties | Nomeia a checagem e a quantidade de linhas em desacordo (ver tabela da seção seguinte) |

Em qualquer uma das três camadas, `RAISE EXCEPTION` aborta a transação inteira — como não há `SAVEPOINT` em nenhum ponto do script, não existe recuperação parcial nem reintento automático dentro da mesma execução: o operador corrige o script e roda `psql -f` de novo (idempotente, Requirement 4). O cliente recomendado (`psql -v ON_ERROR_STOP=1`) interrompe o envio de comandos no primeiro erro, mas mesmo sem essa flag o servidor já rejeitaria qualquer comando seguinte até a desconexão fechar a transação com `ROLLBACK` implícito.

A camada 2 é deliberadamente a "rede principal": como o script nunca desativa gatilho nem `CHECK`, qualquer erro de modelagem nas seções "Data Models"/"Dotações de 2026"/"Despesa SOF" apareceria primeiro aqui, em tempo de `INSERT`, muito antes de chegar à Autoverificação — a camada 3 existe para capturar as regras de negócio que a DDL **não** expressa como `CHECK` (como o Invariante_Saldo, que o próprio `requirements.md` observa não ser imposto por nenhuma constraint do banco).

**Requisitos:** 2.5, 3.3, 23.1, 23.2.

## Autoverificação (Bloco 8 — `DO $$ ... $$` antes do `COMMIT`)

Cada checagem segue o mesmo molde: uma consulta que deveria devolver zero linhas, e um `RAISE EXCEPTION` com o nome da checagem e a contagem encontrada. A ordem abaixo é a ordem de execução dentro do bloco; nenhuma depende de uma anterior ter passado (todas usam `IF EXISTS (...)`/`IF (SELECT count(*) ...) <> ...`, não `ASSERT`), então uma falha só interrompe no ponto em que ocorre, mas qualquer uma já impede o `COMMIT`.

| # | Checagem | Consulta (resumo) | Mensagem do `RAISE EXCEPTION` |
| - | --- | --- | --- |
| 1 | Invariante_Saldo | `SELECT count(*) FROM api_smdhc.vw_dotacao_atual WHERE vl_saldo_dotacao <> vl_orcado_atualizado - vl_congelado_liquido - vl_empenhado_liquido - vl_reservado_liquido` | `'Autoverificacao [saldo_dotacao]: % linha(s) de vw_dotacao_atual com saldo incorreto'` |
| 2 | Regras_Coerencia_Dotacao (6 fórmulas + 4 desigualdades) | 10 condições análogas à #1, uma por fórmula do Glossário | `'Autoverificacao [coerencia_dotacao_%]: % linha(s) em desacordo com a regra %'` |
| 3 | Regras_Coerencia_Despesa | 6 condições sobre `vw_despesa_sof` | `'Autoverificacao [coerencia_despesa_sof_%]: % linha(s) em desacordo'` |
| 4 | Regras_Coerencia_Empenho | 5 condições sobre `vw_empenho_atual` (inclui `data_emissao` dentro do `ano_empenho` e até o fim do mês da competência) | `'Autoverificacao [coerencia_empenho_%]: % linha(s) em desacordo'` |
| 5 | CNPJ_Sintetico (DV) | expressão da seção "CNPJ/CPF" sobre `d_credor` | `'Autoverificacao [cnpj_dv]: % CNPJ(s) com dígito verificador inválido'` |
| 6 | CPF_Invalido | expressão `cpf_valido` sobre os 2 Credor_PF | `'Autoverificacao [cpf_deveria_ser_invalido]: % Credor_PF com CPF que passaria a validação'` |
| 7 | Ausência de 11+ dígitos em Texto_Descritivo | ver lista de colunas abaixo, `~ '[0-9]{11,}'` excluindo `d_credor.num_cpf_cnpj` e Identificador_Documental | `'Autoverificacao [onze_digitos_%s]: % valor(es) da coluna % com 11+ dígitos seguidos'` |
| 8 | Ausência de CPF formatado | mesma lista, `~ '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}'` | `'Autoverificacao [cpf_formatado_%s]: % valor(es) da coluna % com padrão NNN.NNN.NNN-NN'` |
| 9 | Volume por tabela (20 contagens) | `SELECT count(*)` em cada tabela da seção "Modelo de Dados", comparado à faixa min/max do `requirements.md` | `'Autoverificacao [volume_%s]: tabela % tem % linha(s), esperado entre % e %'` |
| 10 | Views_Com_Tela e Views_Derivadas não vazias | `SELECT count(*) FROM api_smdhc.vw_X` para as 9+6 views, mais `vw_catalogo_credor` com 20–25 | `'Autoverificacao [view_vazia_%s]: % está vazia'` / `'... fora da faixa 20-25'` |
| 11 | As 22 Views_API respondem sem erro | `PERFORM 1 FROM api_smdhc.vw_X LIMIT 1` para cada uma das 22, dentro de um bloco `EXCEPTION WHEN OTHERS` que relança com o nome da view | `'Autoverificacao [view_com_erro_%s]: % falhou: %'` |
| 12 | Competencia_2026 e `data_extracao_fonte` | `SELECT count(*), max(data_extracao_fonte) FROM dw_smdhc.f_dotacao_sof_snapshot` | `'Autoverificacao [competencia_2026]: esperado 1 linha/mês 11, extração 2026-12-01, encontrado %'` |
| 13 | Despesa SOF: meses 6/9/12 em 2024/2025, nenhuma linha de 2026 | `SELECT count(*) FROM api_smdhc.vw_despesa_sof WHERE ano_dotacao NOT IN (2024,2025) OR mes_dotacao NOT IN (6,9,12)` | `'Autoverificacao [despesa_sof_fora_do_escopo]: % linha(s) fora de 2024/2025 meses 6,9,12'` |
| 14 | Cargas `SUCESSO`, requisições sem `PENDENTE` | `SELECT count(*) FROM dw_smdhc.controle_carga WHERE status <> 'SUCESSO'` e análogo para `etl_requisicao.status_sof` | `'Autoverificacao [cargas_incompletas]: % carga(s)/requisição(ões) fora do estado esperado'` |
| 15 | Mascaramento de Credor_PF | `SELECT count(*) FROM api_smdhc.vw_catalogo_credor WHERE txt_tipo_natureza='F' AND (credor_exibicao <> 'Pessoa Fisica' OR cnpj_credor IS NOT NULL)` e o mesmo padrão em `vw_empenho_atual`/`vw_liquidacao`/`vw_compromisso_pagar_atual` | `'Autoverificacao [mascaramento_pf_%s]: % linha(s) de % expõem o Credor_PF'` |
| 16 | Documento do PF nunca aparece em nenhuma view pública | para cada uma das 22 views, `SELECT count(*) FROM api_smdhc.vw_X WHERE row_to_json(vw_X)::text LIKE '%' \|\| cpf \|\| '%'`, para os 2 CPFs | `'Autoverificacao [cpf_vazou_%s]: % linha(s) de % contêm o documento de um Credor_PF'` |
| 17 | Presença dos 7 Processos_Exemplo | `SELECT count(*) FROM (VALUES (...7 números...)) AS p(cod) WHERE NOT EXISTS (SELECT 1 FROM dw_smdhc.d_empenho WHERE cod_processo = p.cod)` | `'Autoverificacao [processos_exemplo]: % dos 7 Processos_Exemplo não têm empenho'` |
| 18 | Todo contrato ligado a um Processo_SEI e a um Credor_PJ com empenho no mesmo processo | `SELECT count(*) FROM dw_smdhc.d_contrato c WHERE NOT EXISTS (SELECT 1 FROM dw_smdhc.d_empenho e WHERE e.cod_processo = c.cod_processo) OR NOT EXISTS (SELECT 1 FROM dw_smdhc.b_contrato_credor ...)` | `'Autoverificacao [contrato_sem_lastro]: % contrato(s) sem processo ou sem credor PJ com empenho'` |
| 19 | Cobertura das 5 `situacao_empenho` | `SELECT count(DISTINCT situacao) FROM (... aplica a mesma fórmula de situacao_empenho sobre vw_empenho_atual ...)` | `'Autoverificacao [situacao_empenho]: só % das 5 situações aparecem'` |
| 20 | Hash de parâmetros/filtros bem formado | `SELECT count(*) FROM dw_smdhc.etl_requisicao WHERE hash_parametros !~ '^[0-9a-f]{128}$'` | `'Autoverificacao [hash_formato]: % hash(es) fora do formato'` |

A lista de colunas conferidas nas checagens #7–#8 (Texto_Descritivo) é fixa e nomeada explicitamente no bloco `DO`, para não depender de introspecção dinâmica de `information_schema` (mais simples de ler e de garantir que nenhuma coluna nova escape da checagem por engano): `d_orgao.desc_orgao`, `d_unidade.desc_unidade`, `d_projeto_atividade.desc_projeto_atividade`/`proj_ativ_descricao`, `d_natureza_despesa.desc_natureza`, `d_politica.desc_politica`, `d_coordenacao.desc_coordenacao`, `d_credor.txt_razao_social`/`txt_nome_fantasia`, `d_reserva.historico_reserva`/`eixo_tematico`, `d_empenho.objeto`/`situacao`/`acao`/`eixo_tematico`, `d_contrato.objeto`/`produto`/`observacao`, `f_contrato_evento.descricao`/`observacao`, `d_compromisso_pagar.tipo_documento`/`tipo_pagamento`, `d_dotacao.proj_ativ_descricao`. Ficam de fora (Identificador_Documental): `d_credor.num_cpf_cnpj`, todo `cod_processo`/`processo_empenho`/`numero_sei`, e qualquer coluna cujo nome comece com `cod_`, `nk_`, `hash_`, `fingerprint_`, `numero_` ou seja `codigo_execucao`.

Quando todas as checagens passam, o bloco termina com:

```sql
RAISE NOTICE 'Autoverificacao OK. Linhas inseridas: d_credor=%, d_dotacao=%, d_empenho=%, d_contrato=%, ...',
    (SELECT count(*) FROM dw_smdhc.d_credor WHERE sk_credor <> -1),
    (SELECT count(*) FROM dw_smdhc.d_dotacao WHERE sk_dotacao <> -1),
    (SELECT count(*) FROM dw_smdhc.d_empenho WHERE sk_empenho <> -1),
    (SELECT count(*) FROM dw_smdhc.d_contrato WHERE sk_contrato <> -1);
    -- o exemplo acima é abreviado; na implementação, o NOTICE percorre pg_catalog.pg_tables de dw_smdhc e
    -- lista as 55 tabelas, sem lista manual (Requirement 23.15, tarefa 10.3); o Relatorio_Final repete a contagem
```

**Requisitos:** 23.1–23.15.

## Verificação Pós-Aplicação e Relatório Final

### Comando de aplicação

```bash
psql -v ON_ERROR_STOP=1 -U demo_admin -d painel_demo -f scripts/seed_painel_demo.sql
```

### Comandos SQL de verificação que o usuário roda depois (um por linha do Requirement 25.5)

```sql
-- 1. Contagem por tabela (as mesmas 55 linhas do Relatorio_Final)
SELECT 'd_credor', count(*) FROM dw_smdhc.d_credor WHERE sk_credor <> -1
UNION ALL SELECT 'd_dotacao', count(*) FROM dw_smdhc.d_dotacao WHERE sk_dotacao <> -1;
-- (… demais tabelas, mesma forma)

-- 2. Invariante_Saldo
SELECT count(*) AS linhas_com_saldo_errado FROM api_smdhc.vw_dotacao_atual
WHERE vl_saldo_dotacao <> vl_orcado_atualizado - vl_congelado_liquido - vl_empenhado_liquido - vl_reservado_liquido;

-- 3. CNPJ_Sintetico: recalcular DV (mesma expressão da seção "CNPJ/CPF") para as 19 linhas de 14 dígitos
SELECT num_cpf_cnpj FROM dw_smdhc.d_credor WHERE length(num_cpf_cnpj) = 14 AND txt_tipo_natureza = 'J';

-- 4. Texto sem CPF e sem 11 dígitos (checar manualmente as colunas listadas na Autoverificação)
SELECT txt_razao_social FROM dw_smdhc.d_credor WHERE txt_razao_social ~ '[0-9]{11,}';

-- 5. Mascaramento dos Credor_PF em api_smdhc
SELECT * FROM api_smdhc.vw_catalogo_credor WHERE txt_tipo_natureza = 'F';

-- 6. Linhas em cada Views_Com_Tela
SELECT 'vw_dotacao_atual', count(*) FROM api_smdhc.vw_dotacao_atual
UNION ALL SELECT 'vw_empenho_atual', count(*) FROM api_smdhc.vw_empenho_atual;
-- (… demais 7 views)

-- 7. Presença dos 7 Processos_Exemplo
SELECT cod_processo, count(*) FROM api_smdhc.vw_empenho_atual
WHERE cod_processo IN ('6074202600019360','6074202600018431','6074202600019488',
                       '6074202600019699','6074202600017810','6074202600019512','6074202600019720')
GROUP BY cod_processo;

-- 8. Maior data_extracao_fonte
SELECT max(data_extracao_fonte) FROM api_smdhc.vw_dotacao_atual;
```

### Chamadas `curl` à API_Leitura (uma por rota citada nos Requirements 17–22)

```bash
curl -s 'http://localhost:8000/v1/dashboard/filtros'
curl -s 'http://localhost:8000/v1/dashboard/kpis?ano_execucao=2026'
curl -s 'http://localhost:8000/v1/dashboard/kpis?ano_execucao=2025&mes_referencia=12'
curl -s 'http://localhost:8000/v1/dashboard/dotacoes-arvore?ano_execucao=2026'
curl -s 'http://localhost:8000/v1/dashboard/processos?q=6074.2026/0001936-0'
curl -s 'http://localhost:8000/v1/dashboard/processos/6074202600019360'
curl -s 'http://localhost:8000/v1/dashboard/fornecedores?limite=100'
curl -s 'http://localhost:8000/v1/dotacao_atual?is_emenda_parlamentar=true&limite=1000&incluir_total=true'
curl -s 'http://localhost:8000/v1/dashboard/emendas/empenhos'
curl -s 'http://localhost:8000/v1/contrato_atual?limite=100&incluir_total=true'
curl -s 'http://localhost:8000/v1/contrato_evento?nk_contrato=<um nk_contrato real>'
```

### Conferência manual (uma por rota do Painel)

1. `/` — trocar entre 2024/2025/2026, ver o selo de competência mudar e os cartões nunca ficarem vazios.
2. `/sei` — buscar `6074.2026/0001936-0` e o texto "Problema da Parada"; abrir o detalhe e ver as 4 seções.
3. `/fornecedores` — ver o selo "Folha de pagamento" e o grupo "CPF protegido (LGPD)" no ranking.
4. `/emendas` — ver 3–4 emendas listadas, cada uma com a coordenação preenchida.
5. `/contratos` — filtrar por ano e por órgão, abrir um contrato com eventos.
6. `/relatorios` — montar um relatório com os 9 blocos em 2026 e verificar que nenhum mostra "sem dados".
7. `/relatorios/ver` — abrir o relatório salvo e confirmar o selo "Competência 11/2026 · extraída em 01/12/2026".

### Formato do Relatório_Final da Implementação

```
=== Relatorio_Final — seed_painel_demo.sql ===
Execução: NÃO executado contra nenhum banco (Verificacao_Estatica apenas).
Branch: dev · git status: <saída real de `git status --short`> · nenhum commit, nenhum push.

Linhas por tabela (55 Tabelas_DW):
  d_origem_dado ................ 3        cfg_endpoint .................. 31
  controle_carga ................ 2        etl_requisicao ................ ~20
  d_tempo ................... 35.794        d_empresa ..................... 3
  ... (lista completa, com 0 nas 15 tabelas sem linha do seed: stg_raw_json, erro_registro_carga,
       d_emenda(real), d_subelemento(real), d_item_despesa(real), d_conta_receita(real),
       b_dotacao_coordenacao, b_dotacao_politica, b_contrato_dotacao, b_contrato_coordenacao,
       f_despesa_credor_sof_snapshot, f_contrato_mensal, f_contrato_indice_anual,
       f_movimento_receita_snapshot, f_execucao_painel_snapshot)
  TOTAL (sem d_tempo) ........... ≈575 (≈605 com os 30 Membros_Desconhecidos)

Verificacao_Estatica:
  [OK] Tipos e domínios (valor_monetario, hash_sha512, CHARs de indicador)
  [OK] Chaves estrangeiras (toda FK resolvida por SELECT em chave natural, nunca número mágico)
  [OK] NOT NULL (19 colunas de valor de f_dotacao_sof_snapshot, parametros obrigatórios de cfg_endpoint)
  [OK] Colunas das 22 views de api_smdhc (nomes e tipos usados pelos serviços conferidos linha a linha)
  [OK] Invariante_Saldo (derivado por construção nas 20 dotações, ver seção "Dotações de 2026")

Comando de aplicação recomendado:
  psql -v ON_ERROR_STOP=1 -U demo_admin -d painel_demo -f scripts/seed_painel_demo.sql

[comandos de verificação pós-aplicação, chamadas curl e conferência manual: ver seções acima]

Premissas revisáveis: cargas PAINEL+SOF_API sem CADASTRO; CNPJ sintético com raiz 990000NN e ordem 0001;
  d_emenda e as pontes b_dotacao_* / b_contrato_dotacao / b_contrato_coordenacao vazias;
  sigla_orgao preenchida para os 2 órgãos.
Ponto aberto A7 (a confirmar): privilégios de demo_admin além de TRUNCATE/INSERT em dw_smdhc e SELECT em
  api_smdhc: USAGE nos 2 schemas, SELECT em dw_smdhc, UPDATE em controle_carga e EXECUTE nas funções de
  dw_smdhc que as views, os gatilhos e a coluna gerada de etl_requisicao chamam. Sem eles a transação aborta.
Risco residual: a inexistência real dos 19 CNPJs sintéticos não pode ser provada sem consulta
  à Receita Federal; o padrão (raiz 99000001 a 99000019, ordem 0001, fora de CNPJs conhecidos como 00000000000191) reduz
  mas não elimina esse risco.
```

**Requisitos:** 25.1–25.8.

## Riscos, Decisões e Alternativas

| Decisão | Alternativa considerada | Por que a escolhida venceu | Risco residual |
| --- | --- | --- | --- |
| `d_tempo` via `INSERT ... SELECT generate_series(...) ON CONFLICT DO NOTHING` | `SELECT dw_smdhc.popular_d_tempo('2003-01-01','2100-12-31')` | A função só tem `EXECUTE` garantido para `service_role`, e `demo_admin` não tem `EXECUTE` confirmado. O `INSERT` direto usa a lógica do corpo da própria função (com argumentos `TIMESTAMP`, ajuste A6) e dispensa o `EXECUTE` em `popular_d_tempo`. | Nenhum: resultado idêntico. Os demais privilégios do papel são o ponto aberto A7 (linha "Privilégios de `demo_admin`" desta tabela). |
| 2 Cargas_Sinteticas (PAINEL + SOF_API), sem `CADASTRO` | 3 cargas, incluindo 1 `CADASTRO_CONTRATOS` | O Mapa_Fato_Endpoint mostra que `contratos` (SOF_API) já cobre `f_contrato_snapshot`/`f_contrato_evento`; uma 3ª carga só aumentaria linhas e pontos de falha sem habilitar nenhuma tela nova. | Nenhum: Requirement 6.1–6.3 aceita "2 a 3" e conta `CADASTRO` como opcional. |
| `id_carga_inicio/fim`, `id_carga_primeira/ultima` (em `d_credor`, `d_dotacao`, `d_reserva`, `d_empenho`, `d_contrato`, `d_compromisso_pagar`) deixados `NULL` | Preencher com o `id_carga` real, exigindo que o Bloco 4 venha depois do Bloco 5 | Nenhum Requirement exige essas colunas preenchidas; deixá-las `NULL` desacopla "dimensões" de "cargas", permitindo a ordem de blocos pedida (catálogo → dimensões → cargas → fatos) sem reescrevê-la. | Nenhuma tela/view lê essas colunas (confirmado nas 22 views de `api_smdhc`); se uma versão futura da DDL passar a exigi-las `NOT NULL`, o script precisaria de ajuste. |
| `d_emenda` com só o Membro_Desconhecido (0 linhas reais); `sk_emenda = -1` em todas as 20 dotações, inclusive as 4 de emenda | Criar 4 linhas de `d_emenda` e ligar `sk_emenda` nas Dotacao_Emenda | `is_emenda_parlamentar` é `UPPER(ind_emnd_orcm)='S' OR sk_emenda<>-1` — basta o primeiro operando. Nenhuma tela exibe `nome_parlamentar`/`entidade_beneficiada`. Menos uma tabela com dados reduz volume e superfície de erro. | Se uma tela futura passar a exibir parlamentar/entidade da emenda, o seed precisaria de `d_emenda` real; documentado para revisão. |
| `b_dotacao_coordenacao`, `b_dotacao_politica`, `b_contrato_dotacao`, `b_contrato_coordenacao` vazias | Popular as 4 pontes espelhando `f_dotacao_sof_snapshot.sk_coordenacao/sk_politica` e `b_contrato_credor` | Nenhuma das 22 views de `api_smdhc` faz `JOIN` nessas 4 pontes (confirmado lendo cada definição) — só `b_contrato_credor` é usada, por `vw_contrato_atual`. | Se uma função ou view fora das 22 atuais passar a depender dessas pontes, precisaria de dados; fora do escopo desta spec (que cobre só as 22 views e as 7 rotas). |
| `TRUNCATE` único com as 55 tabelas listadas + `CASCADE` | `TRUNCATE` em 3 comandos ordenados (fatos → pontes/dimensões dependentes → catálogo) | Um único comando é atômico e mais simples de auditar (uma lista, não uma ordem implícita); `CASCADE` é redundante aqui (todas as tabelas referenciadas já estão na lista) mas funciona como rede de segurança para evolução futura da DDL. | Se a DDL adicionar uma tabela nova em `dw_smdhc` sem atualizar o script, ela não seria truncada — mitigado citando a contagem de 55 tabelas no cabeçalho do script, para notar a divergência. |
| CNPJs sintéticos com raiz `990000NN`, ordem `0001` e DV calculado | Usar uma lista de CNPJs "de teste" conhecidos publicamente | Raiz em faixa claramente fictícia (99000001 a 99000019), que evita raízes baixas como `00000000` e os CNPJs públicos de exemplo; ainda assim, **não é possível provar que nenhum desses 19 números corresponde a uma empresa real sem consultar a Receita Federal** — risco residual aceito e registrado no Relatorio_Final. | Residual, documentado; o painel é claramente rotulado como demonstração sintética. |
| Reservas/liquidações/compromissos/eventos concentrados em 2026 | Distribuir a amostra entre os 3 exercícios | Simplifica o volume (não precisa de `d_dotacao`/competência de reserva em 2024/2025) e ainda satisfaz Requirement 14.7 (mesmo `ano_empenho` nas 4 seções) com margem. | Nenhum requisito pede amostra em 2024/2025; se um requisito futuro pedir, a amostra precisaria crescer. |
| Nenhum `SET session_replication_role` | Desabilitar gatilhos para simplificar a ordem de inserção | Proibido pelo Requirement 3.3; além disso, os gatilhos são o único mecanismo que garante a conformidade da carga com a DDL — desabilitá-los removeria a prova de corretude que o restante do design se apoia. | Nenhum: a ordem de blocos foi desenhada exatamente para satisfazer cada gatilho sem desligá-lo (ver "Visão Geral"). |
| Volume ≈575 linhas (fora `d_tempo` e sem os 30 Membros_Desconhecidos), bem abaixo do limite de 3.000 | Usar os valores máximos de cada faixa do `requirements.md` | Evita aproximar-se do limite de tempo de execução (30s) numa instância EC2 com pouca RAM; a margem absorve ajustes da fase de implementação sem risco de violar o Requirement 24.1. | Nenhum: folga grande o suficiente. |
| Privilégios de `demo_admin` (**ponto aberto A7**, a confirmar com o usuário) | Assumir que `demo_admin` tem os privilégios de `service_role`, ou reduzir o script ao que só precisa de `TRUNCATE` e `INSERT` | Reduzir ao mínimo não é possível: o script resolve chaves por `SELECT` em `dw_smdhc`, e os gatilhos da DDL são `SECURITY INVOKER` e leem `controle_carga`, `etl_requisicao`, `cfg_endpoint` e as dimensões. Como conceder os privilégios é decisão do usuário, o design não a toma. | A premissa registrada (`TRUNCATE` e `INSERT` em `dw_smdhc`, `SELECT` em `api_smdhc`) não basta, pela leitura da DDL (seção 13) e de `sql/bootstrap/002_grants.sql`. Faltam, a confirmar: `USAGE` nos dois schemas; `SELECT` em `dw_smdhc`; `UPDATE` em `controle_carga` (contagem de requisições); `EXECUTE` em `exibir_cnpj_publico` e `exibir_nome_credor_publico` (chamadas por 7 views e pela autoverificação), em `gerar_fingerprint_jsonb` (coluna gerada de `etl_requisicao`) e em `sk_pertence_ao_ano` (chamada por `validar_ano_referencias`). Sem eles a transação aborta no primeiro comando afetado e nada é gravado. O cabeçalho do script e o Relatorio_Final listam esses privilégios. |
| Desempenho em EC2 com pouca RAM | — | O volume (≈575 linhas + 30 membros desconhecidos + 35.794 de `d_tempo`) e a ausência de índices/`ANALYZE` adicionais tornam a carga dominada por I/O de `WAL`/gatilhos simples (checagens de intervalo, não varreduras grandes) — compatível com o limite de 30s do Requirement 24.2, mas só confirmável executando (fora desta sessão). | Medido pelo usuário com `\timing`, não por esta revisão. |

**Fora do escopo** (reafirmado do `requirements.md`): fatos de receita, despesa por credor, execução do painel, contrato mensal e índice anual de contrato (`f_movimento_receita_snapshot`, `f_despesa_credor_sof_snapshot`, `f_execucao_painel_snapshot`, `f_contrato_mensal`, `f_contrato_indice_anual` ficam vazias); o Painel de Cargas e Auditoria ETL (`/painel`); qualquer execução do script; qualquer alteração em `src/`, `tests/`, `front-end-next/`.

**Requisitos:** 1.3, 1.5, 3.3, 7.12, 11.11, 24.1, 24.2, 25.8.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Reflexão de redundância (antes da lista final)

O *prework* de testabilidade cobriu as ~190 Acceptance Criteria dos 25 Requirements. A maioria se enquadrou em uma de três categorias que **não** geram uma propriedade nova aqui: (a) fatos estáticos sobre o texto do script ou sobre o processo da Implementacao (caminho do arquivo, branch, ausência de DDL no texto — Verificacao_Estatica, não dado em execução); (b) valores literais específicos de um conjunto pequeno e nomeado (os 2 órgãos, os 7 Processos_Exemplo, o Credor_Folha) — exemplos, não universais; (c) comportamento de API/tela que é dedução direta de propriedades de dado já cobertas, compondo com código já testado em outras specs (`dashboard.py` etc.) sem execução nesta sessão. Dentro do que restou testável como propriedade, agrupei por mecanismo compartilhado para eliminar redundância: todas as fórmulas de coerência de uma mesma view (dotação, despesa, empenho) formam uma única propriedade com várias cláusulas, em vez de uma propriedade por fórmula; "competência única" aparece quatro vezes no `requirements.md` (dotação, despesa, empenho, reserva) e virou uma única propriedade parametrizada pela tabela; as quatro checagens de mascaramento de pessoa física (`vw_catalogo_credor`, `vw_empenho_atual`, `vw_liquidacao`, `vw_compromisso_pagar_atual`) formam uma propriedade só, "para toda view pública que expõe credor"; e "soma das partes ≤ todo" aparece em dotação→empenho, processo→contrato e empenho→liquidação, mas cada uma tem uma relação dimensional diferente, por isso ficaram como três propriedades distintas (fundir exigiria perder a referência de qual soma é comparada com qual todo).

### Property 1: Saldo e coerência da dotação de 2026

Para toda linha de `vw_dotacao_atual` com `ano_execucao = 2026`, `vl_saldo_dotacao = vl_orcado_atualizado - vl_congelado_liquido - vl_empenhado_liquido - vl_reservado_liquido`, e as demais fórmulas e desigualdades de Regras_Coerencia_Dotacao (suplementado líquido, atualizado, congelado líquido, descongelado, disponível, empenhado líquido, e a cadeia `0 ≤ pago ≤ liquidado ≤ empenhado_líquido`, `saldo ≥ 0`, `reservado_líquido ≥ 0`, `congelado_líquido ≥ 0`) também valem.

**Validates: Requirements 8.7, 8.8, 8.9**

### Property 2: Classificação da dotação determina o grupo, e todo grupo tem total positivo

Para toda linha de `vw_dotacao_atual` de 2026, o grupo (Atividades, Folha ou Emendas) obtido aplicando `classificar_dotacao(is_emenda_parlamentar, cod_grupo)` é consistente com `ind_emnd_orcm`/`sk_emenda` (toda Dotacao_Emenda tem `ind_emnd_orcm='S'` e PA iniciado por `9`; toda não-emenda tem `ind_emnd_orcm<>'S'`, `sk_emenda=-1` e PA não iniciado por `9`; `cod_grupo='1'` se e somente se é Dotacao_Folha); e, para cada um dos 3 grupos e cada uma das 8 métricas dos cartões, a soma sobre as linhas daquele grupo é maior que zero.

**Validates: Requirements 8.2, 8.3, 8.4, 8.5, 8.10**

### Property 3: Competência única por exercício em todo fato versionado por período

Para toda tabela de fato com grão de competência (`f_dotacao_sof_snapshot`, `f_despesa_sof_snapshot`, `f_empenho_snapshot_mensal`, `f_reserva_snapshot`) e para todo exercício presente nela, existe exatamente uma combinação de `(ano, mês)` — a Competencia_2026 (11/2026) nos fatos de 2026, e 12/2024 e 12/2025 nos fatos de empenho/reserva desses anos — e nenhuma linha de `f_despesa_sof_snapshot` tem `ano_dotacao = 2026`, nem nenhuma linha de `f_dotacao_sof_snapshot` tem `ano_execucao` em `{2024, 2025}`.

**Validates: Requirements 8.6, 9.1, 9.2, 9.3, 12.2, 14.3**

### Property 4: Todo PA de 2026 cai numa pauta diferente de "Outras"

Para todo `cod_projeto_atividade` distinto presente em `vw_dotacao_atual` com `ano_execucao=2026`, `pautaDe(pa, cod_orgao)` (igual a `pautaPorNome(desc_projeto_atividade)` sempre que o código não é `2803`/`3002`/`1220`) devolve uma string não vazia, e o conjunto dessas pautas sobre todos os PAs de 2026 tem pelo menos 5 valores distintos.

**Validates: Requirements 8.13, 17.13**

### Property 5: Coerência e positividade da despesa SOF

Para toda linha de `vw_despesa_sof`, as seis fórmulas/desigualdades de Regras_Coerencia_Despesa valem, e `val_orcado_inicial`, `val_disponivel`, `val_orcado_atualizado`, `val_empenhado_liquido`, `val_liquidado` e `val_pago_exercicio` são maiores que zero.

**Validates: Requirements 9.4, 9.5**

### Property 6: Monotonicidade mensal e não regressão anual do orçamento

Para todo par (órgão, ano) de `vw_despesa_sof`, ao ordenar as linhas de junho, setembro e dezembro pelo mês, `val_orcado_inicial` é constante, `val_orcado_atualizado` não decresce, e `val_empenhado_liquido`, `val_liquidado` e `val_pago_exercicio` crescem estritamente; e a soma dos 2 órgãos em dezembro de `val_orcado_atualizado` não decresce de 2024 para 2025, nem a soma de `vl_orcado_atualizado` de `vw_dotacao_atual` decresce de dezembro/2025 para 2026.

**Validates: Requirements 9.6, 9.7**

### Property 7: Coerência do empenho

Para toda linha de `vw_empenho_atual`, `val_total_empenhado`, `val_anulado_empenho`, `val_liquidado` e `val_pago_exercicio` não são nulos; `0 ≤ val_anulado_empenho ≤ val_total_empenhado`; quando preenchido, `val_empenhado_liquido = val_total_empenhado - val_anulado_empenho`; o liquidado total (incluindo restos) é menor ou igual ao empenhado líquido, e o pago total (incluindo restos) é menor ou igual ao liquidado total; e `data_emissao` está dentro do `ano_empenho` e não é posterior ao último dia do mês da competência.

**Validates: Requirements 12.9**

### Property 8: Soma dos empenhos de uma dotação não excede os valores da dotação

Para toda dotação de 2026, a soma — sobre os empenhos vinculados a ela — do empenhado líquido, do liquidado total e do pago total é menor ou igual, respectivamente, a `vl_empenhado_liquido`, `vl_liquidado` e `vl_pago_exercicio` da própria dotação.

**Validates: Requirements 12.16**

### Property 9: Cobertura das cinco situações de empenho

Aplicando a função `situacao_empenho` (replicada em SQL a partir de `dashboard_processos.py`) a cada linha de `vw_empenho_atual`, o conjunto de resultados sobre todas as linhas do Estado_Pos_Seed é exatamente `{anulado, pago, pago_parcial, liquidado, empenhado}` — nenhuma categoria fica sem pelo menos um empenho.

**Validates: Requirements 12.10**

### Property 10: Formato do Processo_SEI e coerência com o ano do empenho

Para todo valor distinto de `cod_processo` presente em `vw_empenho_atual` diferente da sentinela `000000000000`, o valor tem exatamente 16 dígitos, e o ano extraído das posições 5–8 é menor ou igual ao menor `ano_empenho` entre os empenhos daquele processo.

**Validates: Requirements 12.3, 12.5**

### Property 11: Cobertura das quatro seções do detalhe do processo

Existem ao menos 3 valores distintos de `cod_processo` para os quais, fixado um `ano_empenho` comum, `vw_reserva_atual`, `vw_liquidacao`, `vw_compromisso_pagar_atual` e `vw_contrato_atual` têm cada uma ao menos 1 linha ligada àquele processo.

**Validates: Requirements 14.7**

### Property 12: Vigência do contrato é consistente com a data de referência e estável no tempo

Para todo contrato de `vw_contrato_atual`, `status = 'Vigente'` se e somente se `data_fim_vigencia ≥ CURRENT_DATE`, e `status = 'Encerrado'` se e somente se `data_fim_vigencia < CURRENT_DATE`; para todo contrato Vigente, `data_fim_vigencia - CURRENT_DATE ≥ 30`; e para todo contrato Encerrado, `data_fim_vigencia` é uma data fixa anterior a 2026-12-01. Como consequência, a classificação Vigente/Encerrado de cada contrato é a mesma em qualquer data em que o script seja aplicado dentro da janela coberta pelos 30 dias de margem.

**Validates: Requirements 13.6, 13.7, 13.8, 15.3, 15.4**

### Property 13: Cadeia de valores do contrato

Para todo contrato de `vw_contrato_atual`, `valor_principal > 0`, `valor_assinado > 0`, o valor atual (`valor_principal + valor_aditamentos + valor_reajustes - valor_anulacao`) é menor que R$ 10.000.000.000,00, e `valor_pago ≤ valor_liquidado ≤ valor_empenhado_liquido ≤` valor atual.

**Validates: Requirements 13.10**

### Property 14: Soma processo→contrato, com igualdade quando há um único contrato

Para todo Processo_SEI que tem ao menos um contrato, a soma do valor atual dos seus contratos é maior ou igual à soma de `val_empenhado_liquido` dos empenhos do mesmo processo; e, nos processos com exatamente um contrato, `valor_empenhado_liquido`, `valor_liquidado` e `valor_pago` desse contrato são exatamente iguais às somas, sobre os empenhos do processo, de `val_empenhado_liquido`, do liquidado total e do pago total.

**Validates: Requirements 13.11, 13.12**

### Property 15: Todo contrato tem um credor pessoa jurídica com empenho no mesmo processo

Para todo contrato de `vw_contrato_atual`, `cnpjs_credores` e `credores_pessoa_juridica` não são nulos, e todo CNPJ em `cnpjs_credores` pertence a um Credor_PJ que tem ao menos um empenho no `cod_processo` desse contrato.

**Validates: Requirements 13.3, 13.4**

### Property 16: Integridade e saldo não negativo da amostra de reservas, liquidações e compromissos

Para toda reserva de `vw_reserva_atual`, `vl_saldo_reserva = vl_reservado - vl_cancelado_reserva - vl_empenhado ≥ 0` e `vl_transferido_reserva = 0,00`; para toda liquidação de `vw_liquidacao`, o par `(ano_empenho, cod_empenho)` existe em `vw_empenho_atual`, `cod_processo` é o mesmo do empenho, `vl_liquido > 0`, `data_movimento ≥ data_emissao` do empenho, e a soma de `vl_liquido` sobre as liquidações de um mesmo empenho é menor ou igual ao liquidado total do empenho; para todo compromisso de `vw_compromisso_pagar_atual`, `processo_empenho` é igual ao `cod_processo` do empenho vinculado, o credor é o mesmo do empenho, `data_vencimento ≥ data_emissao`, e `val_em_aberto = val_documento - val_cancelado - val_pago ≥ 0`.

**Validates: Requirements 14.2, 14.4, 14.5, 14.6**

### Property 17: Todo CNPJ de credor tem dígitos verificadores válidos pelo módulo 11

Para toda linha de `d_credor` com `num_cpf_cnpj` de 14 dígitos, os dois últimos dígitos são exatamente o resultado do algoritmo de módulo 11 da Receita Federal aplicado aos 12 primeiros (e, por construção, a raiz é `990000NN` com NN de 01 a 19 e a ordem nas posições 9–12 é `0001`).

**Validates: Requirements 10.4, 11.1**

### Property 18: Os CPFs dos dois credores pessoa física são inválidos, e só eles têm 11 dígitos

Para toda linha de `d_credor`, `length(num_cpf_cnpj) = 11` se e somente se a linha é um dos 2 Credor_PF; para essas duas linhas, `cpf_valido(num_cpf_cnpj)` (reimplementado em SQL com o mesmo algoritmo de `lgpd.py`) é falso; e os dois valores são distintos entre si.

**Validates: Requirements 10.1, 10.2, 10.6, 11.2, 11.3**

### Property 19: Nenhum texto descritivo contém CPF formatado nem sequência longa de dígitos

Para toda linha de toda coluna listada como Texto_Descritivo (seção "Autoverificação"), o valor não casa com o padrão `NNN.NNN.NNN-NN` e não contém 11 ou mais dígitos consecutivos em nenhuma posição.

**Validates: Requirements 11.4, 11.5**

### Property 20: Mascaramento uniforme do credor pessoa física em toda view pública

Para toda linha de `vw_catalogo_credor`, `vw_empenho_atual`, `vw_liquidacao` ou `vw_compromisso_pagar_atual` cujo credor subjacente é um Credor_PF, `credor_exibicao = 'Pessoa Fisica'` e `cnpj_credor` (e, em `vw_catalogo_credor`, `nome_fantasia_publico`) é nulo; e, para toda linha de toda uma das 22 Views_API, nenhuma coluna contém o valor de `num_cpf_cnpj` de nenhum dos 2 Credor_PF.

**Validates: Requirements 11.7, 11.8, 11.9**

### Property 21: Toda carga e requisição sintética está em estado terminal coerente

Para toda linha de `controle_carga` do seed, `status = 'SUCESSO'`, `finalizado_em` é preenchido, `mensagem_erro` é nulo, `codigo_execucao` não se repete, e `qtd_requisicoes` é igual ao número de linhas de `etl_requisicao` com aquele `id_carga`; para toda linha de `etl_requisicao` do seed, `status_sof = 'OK'`, `finalidade = 'PUBLICACAO'`, `metodo` é `'FILE'` quando o endpoint é `PAINEL_*`/`CADASTRO_*` e `'GET'` quando é da API-SOF, e `hash_parametros` casa com `^[0-9a-f]{128}$`; e toda linha versionável de `d_credor` ou `d_dotacao` (e toda linha de `b_contrato_credor`) tem `versao = 1` (quando aplicável), `valido_ate` nulo e `id_carga_fim` nulo.

**Validates: Requirements 3.6, 6.1, 6.4, 6.5, 6.6, 6.7, 6.10, 6.12**

### Property 22: `d_tempo` cobre todas as datas do intervalo sem lacuna

Para toda data entre 2003-01-01 e 2100-12-31, existe exatamente uma linha de `d_tempo` com esse valor, e não existe nenhuma linha de `d_tempo` fora desse intervalo.

**Validates: Requirements 5.4, 5.5**

### Property 23: Toda view pública responde, as views das telas têm linhas, e chaves naturais são únicas

Para cada uma das 22 Views_API, uma consulta `SELECT * LIMIT 1` não lança erro; para cada uma das Views_Com_Tela e das Views_Derivadas, a view tem ao menos 1 linha (`vw_catalogo_credor` entre 20 e 25); e, em `vw_dotacao_atual`, `vw_empenho_atual`, `vw_contrato_atual` e `vw_compromisso_pagar_atual`, cada chave natural (`nk_dotacao`, `nk_empenho`, `nk_contrato`, `nk_compromisso`) aparece em exatamente uma linha.

**Validates: Requirements 16.1, 16.2, 16.3, 16.4, 16.5, 16.6, 16.7**

### Property 24: Reaplicar o script produz o mesmo estado

Para qualquer par de aplicações consecutivas do Script_Seed no mesmo dia, a contagem de linhas de cada Tabela_DW é idêntica entre as duas aplicações, e `controle_carga.id_carga`/`etl_requisicao.id_requisicao` recomeçam em 1 em ambas.

**Validates: Requirements 4.5, 4.6**

**Requisitos:** (consolidado) 3.6, 4.5, 4.6, 5.4, 5.5, 6.1–6.12, 8.2–8.13, 9.1–9.7, 10.1, 10.2, 10.4, 10.6, 11.1–11.5, 11.7–11.9, 12.2, 12.3, 12.5, 12.9, 12.10, 12.16, 13.3, 13.4, 13.6–13.8, 13.10–13.12, 14.2–14.7, 15.3, 15.4, 16.1–16.7, 17.13.

## Testing Strategy

### Por que não é teste de propriedades com 100 iterações aleatórias

O `Script_Seed` não é uma função que recebe entrada variável: é uma carga de dados única e determinística, sem aleatoriedade e sem parâmetro de execução. Não há "100 execuções com entradas diferentes" para rodar — existe **uma** execução possível, e o Estado_Pos_Seed dela é inteiramente conhecido antes de aplicar o script. Pelas regras de quando **não** usar teste de propriedades ("configuração/*setup* sem lógica que varie com a entrada" e "operação só de efeito, sem valor de retorno para verificar uma propriedade universal"), este caso se encaixa em "validação de configuração" — mas, como o seed tem dezenas de tabelas com relações cruzadas entre si (dotação ↔ empenho ↔ contrato ↔ credor), vale a pena manter as 24 Correctness Properties acima como especificação formal, só que verificadas de um jeito mais forte do que 100 amostras: **sobre 100% das linhas** do Estado_Pos_Seed, de uma só vez, pela Autoverificação. Isso é estritamente mais forte do que uma checagem por amostragem, porque a população inteira é pequena (≈575 linhas) e conhecida.

### As duas camadas de verificação desta spec

| Camada | Quando roda | O que cobre | Quem executa |
| --- | --- | --- | --- |
| Verificacao_Estatica | Nesta sessão, por leitura | Estrutura do texto do script (Requirement 1, 2, 3, 23.1, 23.14, 25); tipos e domínios; toda FK resolvida por `SELECT`, nunca número mágico; presença e coerência dos 20 literais usados nas tabelas de especificação (dotações, despesa SOF, CNPJs) contra a DDL_Referencia | O agente de implementação, antes de entregar o script, e esta revisão de design |
| Autoverificação (Bloco 8) | Em toda aplicação real do script, antes do `COMMIT` | As 24 Correctness Properties acima, cada uma como uma ou mais consultas `IF EXISTS (...) THEN RAISE EXCEPTION` sobre 100% das linhas geradas | O PostgreSQL, automaticamente, a cada `psql -f scripts/seed_painel_demo.sql` |

### Checklist de revisão estática (a aplicar na fase de implementação, antes de considerar o script pronto)

1. **Tipos**: toda coluna `dw_smdhc.valor_monetario` recebe literal com até 2 casas; toda coluna `dw_smdhc.hash_sha512` recebe `encode(sha512(...),'hex')` ou uma referência a um valor já assim calculado; toda coluna `CHAR(1)` de indicador (`ind_emnd_orcm`, `txt_tipo_natureza` etc.) recebe exatamente 1 caractere do domínio aceito pelo `CHECK` da DDL.
2. **`NOT NULL`**: as 19 colunas de valor de `f_dotacao_sof_snapshot` (Requirement 8.9) e as colunas de parâmetro obrigatório de cada `cfg_endpoint` usado (Requirement 6.9) nunca ficam de fora do `INSERT`.
3. **`CHECK`**: toda regex de código (`cod_orgao ~ '^[0-9]{1,2}$'`, `cod_cta_desp_sof ~ '^[0-9]{6,8}$'`, `num_cpf_cnpj ~ '^([0-9]{11}|[0-9]{14})$'` etc.) é satisfeita pelos literais escolhidos — conferido linha a linha contra a tabela de constraints lida da DDL_Referencia nas seções anteriores deste design.
4. **FKs**: toda coluna `sk_*`/`id_*` é resolvida por `SELECT ... WHERE <chave natural>` sobre uma tabela já populada em um bloco anterior (nunca um literal inteiro) — a ordem de blocos da seção "Visão Geral" é a prova de que a tabela-pai sempre existe antes.
5. **Gatilhos**: para cada gatilho listado na seção "Architecture"/"Components and Interfaces" (`validar_contexto_fato`, `validar_origem_requisicao`, `validar_finalizacao_carga`, `validar_ano_referencias`, `validar_hash_filtros`, sobreposição SCD2/pontes), confirmar que a ordem de blocos e os valores escolhidos satisfazem a condição do gatilho — feito uma vez por gatilho nas seções correspondentes deste documento, não precisa ser refeito por tabela.
6. **Colunas das views**: toda coluna que uma das 22 Views_API expõe e que um dos serviços Python (`dashboard.py`, `dashboard_fornecedores.py`, `dashboard_processos.py`, `dashboard_emendas.py`) lê tem, no seed, um valor que gera a saída esperada pelos Requirements 17–22 (conferido na seção "Mapeamento Tela → View").
7. **Invariante_Saldo e demais Regras_Coerencia_***: conferidas por construção (expressão SQL, não dois literais independentes) nas seções "Dotações de 2026" e "Despesa SOF", e por amostra numérica recalculada à mão neste documento.

### O que o usuário testa depois de aplicar (fora desta sessão)

A seção "Verificação Pós-Aplicação" já lista os comandos SQL, as chamadas `curl` e a conferência manual das 7 rotas — esse é o teste de aceitação real, que só é possível depois que alguém aplicar o script contra um `painel_demo` de fato, o que esta sessão não faz (Requirement 1.5).

**Requisitos:** 1.5, 25.3, 25.4, 25.5, 25.6, 25.7.

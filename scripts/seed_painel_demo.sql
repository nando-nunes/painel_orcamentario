-- =====================================================================================
-- seed_painel_demo.sql
-- Seed de demonstração pública do painel orçamentário.
-- =====================================================================================
--
-- FINALIDADE
--   Popula o banco de demonstração `painel_demo` com dados 100% sintéticos, inspirados em
--   figuras históricas da Filosofia e da Tecnologia, para exercitar as views de `api_smdhc`
--   e as sete rotas do painel (/, /sei, /fornecedores, /emendas, /contratos, /relatorios e
--   /relatorios/ver). O script só carrega dados: não altera estrutura nem permissões.
--
-- DDL DE REFERÊNCIA
--   referencias/ddl/dw_smdhc_v5.1.0.sql, versão 5.1.0 (as migrações 001 a 003 já estão
--   refletidas nela). O banco `painel_demo` é um clone `--schema-only` dessa estrutura.
--
-- TRAVAS DE SEGURANÇA (primeiro bloco executável, logo depois do BEGIN)
--   1. O banco corrente precisa ser `painel_demo`.
--   2. O papel corrente (current_user) precisa ser `demo_admin`.
--   Se qualquer trava falhar, o script aborta com RAISE EXCEPTION antes de tocar em dados.
--   O arquivo inteiro é uma única transação (BEGIN ... COMMIT): qualquer erro, inclusive da
--   autoverificação final, deixa o banco sem alteração persistida.
--
-- AVISO: ESTE SCRIPT APAGA TODOS OS DADOS DE dw_smdhc
--   Ele esvazia as 55 tabelas base do schema `dw_smdhc` (TRUNCATE ... RESTART IDENTITY
--   CASCADE) e recria o catálogo que o clone `--schema-only` não traz (d_origem_dado,
--   cfg_endpoint, membros -1 das dimensões e d_tempo). Nunca aplique em banco com dados reais.
--
-- DEPENDÊNCIA DE CURRENT_DATE
--   Os fatos têm datas fixas (competência 2026-11-01, extração 2026-12-01). A única exceção
--   são as datas de fim de vigência dos contratos vigentes, calculadas como CURRENT_DATE mais
--   N dias, com N de 30 a 240. Por isso duas aplicações em dias diferentes só divergem nessas
--   datas e nas colunas de auditoria (criado_em e atualizado_em). Os contratos encerrados têm
--   datas fixas, todas anteriores a 2026-12-01. Esse é o único uso de CURRENT_DATE nas
--   gravações do script (coluna d_contrato.data_fim_vigencia dos 11 contratos vigentes).
--   PREMISSA DE APLICAÇÃO: o script é aplicado a partir de 2026-12-01 (Data_Extracao_Seed). Com
--   essa data ou uma posterior, os encerrados (fim até 2026-08-31) continuam encerrados, os
--   vigentes (fim em CURRENT_DATE + 30 a 240 dias) continuam vigentes e nenhum fim de vigência
--   fica antes do início (o início mais recente é 2026-06-08, chk_contrato_vigencia).
--
-- PREMISSA SOBRE PRIVILÉGIOS
--   O papel `demo_admin` é dono do banco `painel_demo` e de todos os objetos de `dw_smdhc` e
--   `api_smdhc` (o restore da estrutura foi feito com --no-owner --no-privileges como
--   `demo_admin`). Como dono, ele já tem USAGE nos schemas, SELECT, INSERT, UPDATE e TRUNCATE
--   nas tabelas e EXECUTE nas funções (inclusive exibir_cnpj_publico, exibir_nome_credor_publico,
--   gerar_fingerprint_jsonb e sk_pertence_ao_ano, usadas por views, gatilhos e colunas
--   geradas). Este script, portanto, não exige nem concede nenhum privilégio adicional.
--
-- REGRA DOS CNPJs SINTÉTICOS
--   Todo CNPJ de credor pessoa jurídica segue: raiz 990000NN + ordem 0001 + dígitos
--   verificadores (módulo 11 da Receita Federal), com NN de 01 a 18 nos 18 credores PJ
--   comuns (raízes 99000001 a 99000018) e raiz 99000019 no credor da folha. Exemplo:
--   99000001 + 0001 + DV = 99000001000101. A faixa 99.000.001 a 99.000.019 é claramente
--   fictícia e evita raízes baixas como 00.000.000. Os dígitos verificadores foram calculados
--   e conferidos antes de serem gravados, e a autoverificação do fim do script valida o DV e
--   a faixa de raiz 99000001..99000019 de cada CNPJ de 14 dígitos.
--   RISCO RESIDUAL: provar que um CNPJ não pertence a empresa real exigiria consulta externa.
--   A faixa de raiz escolhida reduz esse risco, mas não o elimina.
--
-- CREDOR DA FOLHA
--   O selo "Folha de pagamento" dispara por CNPJ constante do back-end OU por razão social que
--   comece com "Folha de Pagamento" (dashboard_fornecedores.py, eh_folha_pagamento). O credor
--   da folha usa o CNPJ sintético 99000019000103 e a razão social "Folha de Pagamento ...",
--   então o selo dispara pelo nome. O CNPJ constante do back-end não é usado.
--
-- CREDORES PESSOA FÍSICA
--   Os 2 credores PF têm txt_tipo_natureza = 'F' e, só em d_credor.num_cpf_cnpj, um CPF de 11
--   dígitos com dígitos verificadores inválidos (exceção documentada à regra de 11 dígitos,
--   que vale para texto descritivo, e não para identificadores). Nenhuma outra coluna do
--   script contém sequência de 11 ou mais dígitos, exceto identificadores (CNPJ de 14 dígitos
--   e número SEI de 16 dígitos).
--
-- COMANDO DE APLICAÇÃO RECOMENDADO
--   psql -v ON_ERROR_STOP=1 -U demo_admin -d painel_demo -f scripts/seed_painel_demo.sql
--
-- CONVENÇÕES DO ARQUIVO
--   Texto UTF-8 sem BOM. SQL puro para PostgreSQL 17 ou superior, com blocos DO em PL/pgSQL.
--   Sem metacomandos do cliente psql. Todo objeto é qualificado com dw_smdhc. ou api_smdhc.,
--   sem depender de search_path. Nada aleatório. Nenhum gatilho é desativado.
--   Fora de comentários, o arquivo só usa BEGIN, COMMIT, TRUNCATE, INSERT, UPDATE, SELECT,
--   WITH e DO: sem DDL, sem ROLLBACK e sem SAVEPOINT. Há um único BEGIN (no início, antes das
--   travas) e um único COMMIT (no fim, depois da autoverificação).
--
-- ESTRUTURA DO ARQUIVO (ordem de execução; cada seção só usa o que as anteriores criaram)
--    1. Transação, travas de banco e de papel, TRUNCATE das 55 tabelas e conferência de vazias.
--    2. Catálogo: d_origem_dado (3) e cfg_endpoint (31).
--    3. Membros desconhecidos (-1), 30 dimensões, e d_tempo (35.794 datas).
--    4. Dimensões por exercício (2024, 2025 e 2026): 4.1 estrutura organizacional e
--       classificação orçamentária; 4.2 PAs, políticas e coordenações; 4.3 credores;
--       4.4 dotações.
--    5. Cargas e requisições sintéticas (controle_carga e etl_requisicao).
--    6. Fatos de dotação (6.1) e de despesa SOF (6.2).
--    7. Processos SEI e empenhos: 7.1 d_empenho; 7.2 f_empenho_snapshot_mensal; 7.3 amostra de
--       2026 (reservas, liquidações e compromissos a pagar).
--    8. Contratos: 8.1 dimensões e d_contrato; 8.2 f_contrato_evento e f_contrato_snapshot;
--       8.3 ponte b_contrato_credor.
--    9. Autoverificação (bloco DO único, com RAISE EXCEPTION): 9.1 coerência numérica;
--       9.2 identidade e LGPD; 9.3 estrutura, volume e views.
--   10. COMMIT e rodapé (resumo do que foi inserido, aplicação, idempotência, decisões e
--       comandos de verificação pós-aplicação).
-- =====================================================================================

-- =====================================================================================
-- 1. TRANSAÇÃO, TRAVAS E LIMPEZA
-- =====================================================================================

BEGIN;

-- -------------------------------------------------------------------------------------
-- Travas de banco e de papel. Nenhum TRUNCATE, INSERT ou UPDATE vem antes deste bloco.
-- -------------------------------------------------------------------------------------
DO $$
BEGIN
    IF current_database() <> 'painel_demo' THEN
        RAISE EXCEPTION 'Seed abortado: banco corrente é "%", esperado "%".',
            current_database(), 'painel_demo';
    END IF;

    IF current_user <> 'demo_admin' THEN
        RAISE EXCEPTION 'Seed abortado: papel corrente é "%", esperado "%".',
            current_user, 'demo_admin';
    END IF;
END;
$$;

-- -------------------------------------------------------------------------------------
-- Limpeza: um único TRUNCATE com as 55 tabelas base de dw_smdhc, todas qualificadas.
-- Nenhuma tabela de outro schema é citada. A lista inclui toda tabela que tem chave
-- estrangeira e toda tabela referenciada, e o CASCADE fica como rede de segurança.
-- RESTART IDENTITY faz id_carga e id_requisicao recomeçarem em 1 a cada aplicação.
-- -------------------------------------------------------------------------------------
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

-- -------------------------------------------------------------------------------------
-- Conferência: toda tabela base de dw_smdhc precisa estar vazia antes do primeiro INSERT.
-- Percorre o catálogo, e não a lista do TRUNCATE, para pegar também uma tabela que uma
-- versão futura da DDL acrescente e que o TRUNCATE acima não cite.
-- -------------------------------------------------------------------------------------
DO $$
DECLARE
    v_tabela TEXT;
    v_linhas BIGINT;
BEGIN
    FOR v_tabela IN
        SELECT t.tablename
        FROM pg_catalog.pg_tables AS t
        WHERE t.schemaname = 'dw_smdhc'
        ORDER BY t.tablename
    LOOP
        EXECUTE format('SELECT count(*) FROM dw_smdhc.%I', v_tabela) INTO v_linhas;
        IF v_linhas > 0 THEN
            RAISE EXCEPTION 'Seed abortado: a tabela dw_smdhc.% tem % linha(s) depois do TRUNCATE.',
                v_tabela, v_linhas;
        END IF;
    END LOOP;
END;
$$;

-- =====================================================================================
-- 2. CATÁLOGO: d_origem_dado e cfg_endpoint
--    Cópia literal da DDL de referência (dw_smdhc_v5.1.0.sql, L76 a L79 e L102 a L162):
--    o clone --schema-only não traz estas linhas. `ativo` fica no padrão (TRUE).
--    A base_url das linhas SOF_API é o único endereço de servidor permitido neste arquivo.
-- =====================================================================================

-- d_origem_dado: 3 linhas (SOF_API, PAINEL, CADASTRO).
INSERT INTO dw_smdhc.d_origem_dado (cod_origem_dado, desc_origem_dado) VALUES
    ('SOF_API',  'SOF API versao 4'),
    ('PAINEL',   'Painel ou planilha/CSV de execucao e gestao orcamentaria SOF'),
    ('CADASTRO', 'Cadastro administrativo interno da SMDHC');

-- cfg_endpoint: 31 linhas (7 de arquivo PAINEL/CADASTRO e 24 endpoints SOF_API).
INSERT INTO dw_smdhc.cfg_endpoint
(cod_endpoint, cod_origem_dado, base_url, caminho, nome_lista_retorno,
 nome_lista_alternativo, parametros_obrigatorios, parametros_ao_menos_um, paginado)
VALUES
    ('PAINEL_EXECUCAO', 'PAINEL', NULL, NULL, NULL, NULL, '["anoReferencia"]', '[]', FALSE),
    ('PAINEL_DOTACOES', 'PAINEL', NULL, NULL, NULL, NULL, '[]', '[]', FALSE),
    ('PAINEL_RESERVAS', 'PAINEL', NULL, NULL, NULL, NULL, '[]', '[]', FALSE),
    ('PAINEL_EMPENHOS', 'PAINEL', NULL, NULL, NULL, NULL, '[]', '[]', FALSE),
    ('PAINEL_LIQUIDACOES', 'PAINEL', NULL, NULL, NULL, NULL, '[]', '[]', FALSE),
    ('PAINEL_CONTRATOS', 'PAINEL', NULL, NULL, NULL, NULL, '[]', '[]', FALSE),
    ('CADASTRO_CONTRATOS', 'CADASTRO', NULL, NULL, NULL, NULL, '[]', '[]', FALSE),
    ('despesas', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'despesas', 'lstDespesas', NULL, '["anoDotacao","mesDotacao"]', '[]', TRUE),
    ('empenhos', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'empenhos', 'lstEmpenhos', NULL, '["anoEmpenho","mesEmpenho"]', '[]', TRUE),
    ('contratos', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'contratos', 'lstContratos', NULL, '["anoContrato"]', '[]', TRUE),
    ('despesasCredor', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'despesasCredor', 'lstDespesaCredores', 'lstCredores', '["anoExercicio","mesEmpenho"]', '[]', TRUE),
    ('liquidacoes', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'liquidacoes', 'lstLiquidacoes', NULL, '["codEmpenho","anoEmpenho","codEmpresa"]', '[]', FALSE),
    ('movimentosReceita', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'movimentosReceita', 'lstMovimentosReceita', 'lstMonvimentosReceita', '["anoExercicio"]', '[]', TRUE),
    ('credores', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'credores', 'lstCredores', NULL, '[]', '[]', TRUE),
    ('modalidades', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'modalidades', 'lstModalidades', NULL, '["anoExercicio"]', '[]', TRUE),
    ('contasReceita', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'contasReceita', 'lstReceita', NULL, '["anoExercicio"]', '[]', TRUE),
    ('funcoes', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'funcoes', 'lstFuncao', 'lstFuncoes', '["anoExercicio"]', '[]', TRUE),
    ('elementos', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'elementos', 'lstElementos', NULL, '["anoExercicio"]', '[]', TRUE),
    ('grupos', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'grupos', 'lstGrupos', NULL, '["anoExercicio"]', '[]', TRUE),
    ('categorias', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'categorias', 'lstCategorias', NULL, '["anoExercicio"]', '[]', TRUE),
    ('credoresDeContrato', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'credoresDeContrato', 'lstCredoresContrato', 'lstCredores', '["anoExercicio","codEmpresa","codContrato"]', '[]', FALSE),
    ('subElementos', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'subElementos', 'lstSubElementos', NULL,
     '["codCategoria","codGrupo","codModalidade","codElemento","anoExercicio"]', '[]', TRUE),
    ('programas', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'programas', 'lstProgramas', NULL, '["anoExercicio"]', '[]', TRUE),
    ('fonteRecursos', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'fonteRecursos', 'lstFonteRecurso', 'lstFontesRecursos', '["anoExercicio"]', '[]', TRUE),
    ('projetosAtividades', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'projetosAtividades', 'lstProjetosAtividades', NULL, '["anoExercicio"]', '[]', TRUE),
    ('empresas', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'empresas', 'lstEmpresa', 'lstEmpresas', '["anoExercicio"]', '[]', TRUE),
    ('subFuncoes', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'subFuncoes', 'lstSubFuncoes', NULL, '["anoExercicio"]', '[]', TRUE),
    ('orgaos', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'orgaos', 'lstOrgaos', NULL, '["anoExercicio", "codEmpresa"]', '[]', TRUE),
    ('itensDespesa', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'itensDespesa', 'lstItensDespesa', NULL,
     '["codCategoria","codGrupo","codModalidade","codElemento","codSubElemento","anoExercicio"]', '[]', TRUE),
    ('unidades', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'unidades', 'lstUnidades', NULL, '["codOrgao","anoExercicio"]', '[]', TRUE),
    ('compromissosPagar', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'CompromissosPagar', 'lstCompromisso', NULL, '["anoEmpenho"]', '[]', TRUE);

-- =====================================================================================
-- 3. MEMBROS DESCONHECIDOS (-1) E d_tempo
--    Os 30 membros -1 abaixo são cópia literal da seção 9 da DDL de referência
--    (dw_smdhc_v5.1.0.sql, L2843 a L2983), um por dimensão, na mesma ordem (pai antes de
--    filho). O texto 'Nao Informado' fica sem acento, como na DDL. As colunas de chave
--    substituta das dimensões são GENERATED BY DEFAULT, então o valor explícito -1 dispensa
--    OVERRIDING SYSTEM VALUE. O membro -1 de d_credor usa num_cpf_cnpj = '-1', como na DDL,
--    e não é CNPJ sintético.
-- =====================================================================================

INSERT INTO dw_smdhc.d_empresa
(sk_empresa, ano_exercicio, cod_empresa, nom_empresa)
VALUES (-1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_orgao
(sk_orgao, sk_empresa, ano_exercicio, cod_orgao, sigla_orgao, desc_orgao)
VALUES (-1, -1, -1, '-1', 'NI', 'Nao Informado');

INSERT INTO dw_smdhc.d_unidade
(sk_unidade, sk_orgao, ano_exercicio, cod_unidade, desc_unidade)
VALUES (-1, -1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_funcao
(sk_funcao, ano_exercicio, cod_funcao, desc_funcao)
VALUES (-1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_subfuncao
(sk_subfuncao, ano_exercicio, cod_subfuncao, desc_subfuncao)
VALUES (-1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_programa
(sk_programa, ano_exercicio, cod_programa, desc_programa)
VALUES (-1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_projeto_atividade
(sk_projeto_atividade, ano_exercicio, cod_projeto_atividade, desc_projeto_atividade)
VALUES (-1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_categoria_despesa
(sk_categoria_despesa, ano_exercicio, cod_categoria, desc_categoria)
VALUES (-1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_grupo_despesa
(sk_grupo_despesa, sk_categoria_despesa, ano_exercicio, cod_grupo, desc_grupo)
VALUES (-1, -1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_modalidade
(sk_modalidade, sk_grupo_despesa, ano_exercicio, cod_modalidade, desc_modalidade)
VALUES (-1, -1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_elemento
(sk_elemento, sk_modalidade, ano_exercicio, cod_elemento, desc_elemento)
VALUES (-1, -1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_subelemento
(sk_subelemento, sk_elemento, ano_exercicio, cod_subelemento, desc_subelemento)
VALUES (-1, -1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_item_despesa
(sk_item_despesa, sk_subelemento, ano_exercicio, cod_item_despesa, desc_item_despesa)
VALUES (-1, -1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_natureza_despesa
(sk_natureza_despesa, ano_exercicio, nk_natureza, cod_cta_desp_sof,
 desc_natureza, sk_categoria_despesa, sk_grupo_despesa, sk_modalidade,
 sk_elemento, sk_subelemento, sk_item_despesa)
VALUES (-1, -1, 'NAO-INFORMADO', '-1', 'Nao Informado',
        -1, -1, -1, -1, -1, -1);

INSERT INTO dw_smdhc.d_fonte_recurso
(sk_fonte_recurso, ano_exercicio, cod_fonte_recurso, desc_fonte_recurso)
VALUES (-1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_tipo_credito_orcamentario
(sk_tipo_credito_orc, ano_exercicio, cod_tipo_credito_orcamentario,
 desc_tipo_credito_orcamentario)
VALUES (-1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_emenda
(sk_emenda, ano_exercicio, cod_emenda, desc_emenda)
VALUES (-1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_administracao
(sk_administracao, cod_administracao, desc_administracao)
VALUES (-1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_conta_receita
(sk_conta_receita, ano_exercicio, cod_receita, desc_receita)
VALUES (-1, -1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_credor
(sk_credor, num_cpf_cnpj, txt_razao_social, txt_nome_fantasia,
 txt_tipo_natureza, versao, valido_de, versao_ativa)
VALUES (-1, '-1', 'Nao Informado', 'Nao Informado', NULL,
        1, TIMESTAMPTZ '1900-01-01 00:00:00+00', TRUE);

INSERT INTO dw_smdhc.d_coordenacao
(sk_coordenacao, cod_coordenacao, desc_coordenacao)
VALUES (-1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_politica
(sk_politica, cod_politica, desc_politica)
VALUES (-1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_tipo_contrato
(sk_tipo_contrato, cod_tipo_contrato, desc_tipo_contrato)
VALUES (-1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_categoria_contrato
(sk_categoria_contrato, cod_categoria_contrato, desc_categoria_contrato)
VALUES (-1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_origem_contrato
(sk_origem_contrato, cod_origem_contrato, desc_origem_contrato)
VALUES (-1, '-1', 'Nao Informado');

INSERT INTO dw_smdhc.d_dotacao
(sk_dotacao, ano_exercicio, nk_dotacao, chave_comum_sof,
 cod_dotacao_formatado, cod_idt_dota_sof, cod_origem_principal,
 sk_empresa, sk_orgao, sk_unidade, sk_funcao, sk_subfuncao,
 sk_programa, sk_projeto_atividade, sk_natureza_despesa,
 sk_fonte_recurso, sk_tipo_credito_orc, sk_emenda, sk_administracao,
 sk_orgao_origem, sk_unidade_origem, sk_funcao_origem, sk_subfuncao_origem,
 sk_programa_origem, sk_projeto_atividade_origem, sk_natureza_despesa_origem,
 sk_fonte_recurso_origem, sk_tipo_credito_orc_origem,
 versao, valido_de, versao_ativa)
VALUES (-1, -1, 'NAO-INFORMADO', NULL, 'NAO-INFORMADO', NULL, 'PAINEL',
        -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
        -1, -1, -1, -1, -1, -1, -1, -1, -1,
        1, TIMESTAMPTZ '1900-01-01 00:00:00+00', TRUE);

INSERT INTO dw_smdhc.d_reserva
(sk_reserva, nk_reserva, ano_reserva, cod_reserva_sof, historico_reserva)
VALUES (-1, 'NAO-INFORMADO', -1, -1, 'Nao Informado');

INSERT INTO dw_smdhc.d_empenho
(sk_empenho, nk_empenho, ano_empenho, sk_empresa, cod_empenho,
 objeto, situacao)
VALUES (-1, 'NAO-INFORMADO', -1, -1, -1, 'Nao Informado', 'Nao Informado');

INSERT INTO dw_smdhc.d_contrato
(sk_contrato, nk_contrato, cod_origem_principal, ano_contrato,
 sk_empresa, objeto, sk_tipo_contrato, sk_categoria_contrato,
 sk_origem_contrato)
VALUES (-1, 'NAO-INFORMADO', 'CADASTRO', -1, -1, 'Nao Informado', -1, -1, -1);

INSERT INTO dw_smdhc.d_compromisso_pagar
(sk_compromisso, nk_compromisso, ano_empenho, sk_empenho, sk_empresa,
 sk_orgao, sk_unidade, sk_credor, tipo_documento, tipo_pagamento)
VALUES (-1, 'NAO-INFORMADO', -1, -1, -1, -1, -1, -1,
        'Nao Informado', 'Nao Informado');

-- d_tempo: uma linha por dia de 2003-01-01 a 2100-12-31 (35.794 datas, sem lacuna).
-- O INSERT reproduz o corpo de dw_smdhc.popular_d_tempo (DDL L574 a L632) em vez de chamar
-- a função, porque EXECUTE nela não é garantido ao demo_admin. Os limites de generate_series
-- são TIMESTAMP, como no corpo da função: com argumentos DATE o PostgreSQL escolheria a
-- variante timestamptz, e o ::DATE de cada passo passaria a depender do fuso da sessão.
-- Só a coluna `data` entra no INSERT; sk_tempo, ano, mes, dia, nome_mes, trimestre e
-- semestre são colunas geradas. O ON CONFLICT é defensivo (a tabela está vazia após o TRUNCATE).
INSERT INTO dw_smdhc.d_tempo (data)
SELECT gs::DATE
FROM generate_series(TIMESTAMP '2003-01-01', TIMESTAMP '2100-12-31', INTERVAL '1 day') AS gs
ON CONFLICT (data) DO NOTHING;

-- =====================================================================================
-- 4. DIMENSÕES POR EXERCÍCIO (2024, 2025 e 2026)
--    4.1 Estrutura organizacional e classificação orçamentária.
--
--    Cada exercício tem a sua própria fileira de empresa, órgão, unidade, classificação
--    programática e cadeia de natureza de despesa, porque os gatilhos trg_*_validar_ano
--    (validar_ano_referencias, DDL L2574 a L2762) exigem filho e pai no mesmo exercício.
--    Toda chave substituta de um pai é resolvida por JOIN na chave natural (ano_exercicio
--    mais cod_*), nunca por inteiro escrito à mão. As colunas de chave substituta ficam fora
--    de todo INSERT (GENERATED BY DEFAULT, sem valor explícito). O ORDER BY de cada INSERT
--    fixa a ordem de geração dos identificadores, para duas aplicações darem o mesmo resultado.
--    d_subelemento, d_item_despesa e d_conta_receita ficam só com o membro -1.
--    Os textos descritivos desta seção não têm dígitos.
-- =====================================================================================

-- d_empresa: 1 empresa fictícia por exercício (cod_empresa '99', sem município real).
-- NOT NULL sem DEFAULT: ano_exercicio e cod_empresa.
INSERT INTO dw_smdhc.d_empresa (ano_exercicio, cod_empresa, nom_empresa)
SELECT a.ano_exercicio, '99', 'Município Demonstração Painel'
FROM (VALUES (2024), (2025), (2026)) AS a (ano_exercicio)
ORDER BY a.ano_exercicio;

-- d_orgao: SMFCT (cod 50) e FMEACA (cod 60) em cada exercício, ligados à empresa do ano.
-- Os dois códigos ficam fora de 08, 78 e 90, e são iguais nos três exercícios.
-- NOT NULL sem DEFAULT: ano_exercicio e cod_orgao (sk_empresa tem DEFAULT -1, mas é preenchido).
INSERT INTO dw_smdhc.d_orgao (sk_empresa, ano_exercicio, cod_orgao, sigla_orgao, desc_orgao)
SELECT e.sk_empresa, e.ano_exercicio, v.cod_orgao, v.sigla_orgao, v.desc_orgao
FROM dw_smdhc.d_empresa AS e
CROSS JOIN (VALUES
    ('50', 'SMFCT',  'Secretaria Municipal de Filosofia, Ciência e Tecnologia'),
    ('60', 'FMEACA', 'Fundo Municipal de Ética Algorítmica e Computação Aberta')
) AS v (cod_orgao, sigla_orgao, desc_orgao)
WHERE e.cod_empresa = '99'
  AND e.ano_exercicio IN (2024, 2025, 2026)
ORDER BY e.ano_exercicio, v.cod_orgao;

-- d_unidade: 2 unidades por órgão (cod 01 e 02) em cada exercício.
-- NOT NULL sem DEFAULT: ano_exercicio e cod_unidade (sk_orgao tem DEFAULT -1, mas é preenchido).
INSERT INTO dw_smdhc.d_unidade (sk_orgao, ano_exercicio, cod_unidade, desc_unidade)
SELECT o.sk_orgao, o.ano_exercicio, v.cod_unidade, v.desc_unidade
FROM dw_smdhc.d_orgao AS o
JOIN (VALUES
    ('50', '01', 'Gabinete da Filosofia Aplicada'),
    ('50', '02', 'Coordenadoria de Tecnologia Cidadã'),
    ('60', '01', 'Diretoria Executiva do Fundo'),
    ('60', '02', 'Núcleo de Auditoria Algorítmica')
) AS v (cod_orgao, cod_unidade, desc_unidade)
  ON v.cod_orgao = o.cod_orgao
WHERE o.ano_exercicio IN (2024, 2025, 2026)
ORDER BY o.ano_exercicio, v.cod_orgao, v.cod_unidade;

-- d_administracao: 2 linhas, sem ano. Direta (SMFCT) e Fundos (FMEACA); a seção 4.4
-- (dotações) liga cada dotação à administração do seu órgão por cod_administracao.
-- NOT NULL sem DEFAULT: cod_administracao e desc_administracao.
INSERT INTO dw_smdhc.d_administracao (cod_administracao, desc_administracao) VALUES
    ('DIRETA', 'Administração Direta'),
    ('FUNDOS', 'Administração de Fundos');

-- d_funcao, d_subfuncao, d_programa: 2 códigos fictícios cada, repetidos nos três exercícios.
-- Larguras: cod_funcao até 2 dígitos, cod_subfuncao até 3 e cod_programa até 4.
INSERT INTO dw_smdhc.d_funcao (ano_exercicio, cod_funcao, desc_funcao)
SELECT a.ano_exercicio, v.cod_funcao, v.desc_funcao
FROM (VALUES (2024), (2025), (2026)) AS a (ano_exercicio)
CROSS JOIN (VALUES
    ('04', 'Administração'),
    ('14', 'Direitos da Cidadania')
) AS v (cod_funcao, desc_funcao)
ORDER BY a.ano_exercicio, v.cod_funcao;

INSERT INTO dw_smdhc.d_subfuncao (ano_exercicio, cod_subfuncao, desc_subfuncao)
SELECT a.ano_exercicio, v.cod_subfuncao, v.desc_subfuncao
FROM (VALUES (2024), (2025), (2026)) AS a (ano_exercicio)
CROSS JOIN (VALUES
    ('122', 'Administração Geral'),
    ('422', 'Direitos Individuais, Coletivos e Difusos')
) AS v (cod_subfuncao, desc_subfuncao)
ORDER BY a.ano_exercicio, v.cod_subfuncao;

INSERT INTO dw_smdhc.d_programa (ano_exercicio, cod_programa, desc_programa)
SELECT a.ano_exercicio, v.cod_programa, v.desc_programa
FROM (VALUES (2024), (2025), (2026)) AS a (ano_exercicio)
CROSS JOIN (VALUES
    ('0001', 'Gestão e Apoio à Filosofia e à Tecnologia'),
    ('0002', 'Tecnologia Cidadã e Ética Algorítmica')
) AS v (cod_programa, desc_programa)
ORDER BY a.ano_exercicio, v.cod_programa;

-- d_fonte_recurso: 2 fontes por exercício. cod_fonte_recurso respeita '^[0-9]+(\.[0-9]+)*$'.
-- As demais colunas ficam nulas, e uq_fonte_recurso (NULLS NOT DISTINCT) segue único por ano e código.
INSERT INTO dw_smdhc.d_fonte_recurso (ano_exercicio, cod_fonte_recurso, desc_fonte_recurso)
SELECT a.ano_exercicio, v.cod_fonte_recurso, v.desc_fonte_recurso
FROM (VALUES (2024), (2025), (2026)) AS a (ano_exercicio)
CROSS JOIN (VALUES
    ('00', 'Tesouro Municipal'),
    ('01', 'Vinculado Federal')
) AS v (cod_fonte_recurso, desc_fonte_recurso)
ORDER BY a.ano_exercicio, v.cod_fonte_recurso;

-- d_tipo_credito_orcamentario: 1 tipo por exercício.
INSERT INTO dw_smdhc.d_tipo_credito_orcamentario
    (ano_exercicio, cod_tipo_credito_orcamentario, desc_tipo_credito_orcamentario)
SELECT a.ano_exercicio, '1', 'Orçamento Vigente'
FROM (VALUES (2024), (2025), (2026)) AS a (ano_exercicio)
ORDER BY a.ano_exercicio;

-- Cadeia da natureza de despesa: categoria, grupo, modalidade, elemento e natureza.
-- Categoria: 3 e 4 por exercício.
INSERT INTO dw_smdhc.d_categoria_despesa (ano_exercicio, cod_categoria, desc_categoria)
SELECT a.ano_exercicio, v.cod_categoria, v.desc_categoria
FROM (VALUES (2024), (2025), (2026)) AS a (ano_exercicio)
CROSS JOIN (VALUES
    ('3', 'Despesas Correntes'),
    ('4', 'Despesas de Capital')
) AS v (cod_categoria, desc_categoria)
ORDER BY a.ano_exercicio, v.cod_categoria;

-- Grupo: 1 e 3 sob a categoria 3, e 4 sob a categoria 4. O pai é resolvido por
-- (ano_exercicio, cod_categoria).
INSERT INTO dw_smdhc.d_grupo_despesa (sk_categoria_despesa, ano_exercicio, cod_grupo, desc_grupo)
SELECT c.sk_categoria_despesa, c.ano_exercicio, v.cod_grupo, v.desc_grupo
FROM dw_smdhc.d_categoria_despesa AS c
JOIN (VALUES
    ('3', '1', 'Pessoal e Encargos Sociais'),
    ('3', '3', 'Outras Despesas Correntes'),
    ('4', '4', 'Investimentos')
) AS v (cod_categoria, cod_grupo, desc_grupo)
  ON v.cod_categoria = c.cod_categoria
WHERE c.ano_exercicio IN (2024, 2025, 2026)
ORDER BY c.ano_exercicio, v.cod_grupo;

-- Modalidade: 90 (Aplicação Direta) sob cada um dos 3 grupos. O pai é o grupo do mesmo
-- exercício, alcançado pela categoria (ano_exercicio, cod_categoria, cod_grupo).
INSERT INTO dw_smdhc.d_modalidade (sk_grupo_despesa, ano_exercicio, cod_modalidade, desc_modalidade)
SELECT g.sk_grupo_despesa, g.ano_exercicio, '90', 'Aplicação Direta'
FROM dw_smdhc.d_grupo_despesa AS g
JOIN dw_smdhc.d_categoria_despesa AS c
  ON c.sk_categoria_despesa = g.sk_categoria_despesa
 AND c.ano_exercicio = g.ano_exercicio
WHERE g.ano_exercicio IN (2024, 2025, 2026)
ORDER BY g.ano_exercicio, c.cod_categoria, g.cod_grupo;

-- Elemento: 9 por exercício, sob a modalidade 90 do grupo correspondente. O pai é resolvido
-- pela cadeia natural (ano_exercicio, cod_categoria, cod_grupo, cod_modalidade).
INSERT INTO dw_smdhc.d_elemento (sk_modalidade, ano_exercicio, cod_elemento, desc_elemento)
SELECT m.sk_modalidade, m.ano_exercicio, v.cod_elemento, v.desc_elemento
FROM dw_smdhc.d_modalidade AS m
JOIN dw_smdhc.d_grupo_despesa AS g
  ON g.sk_grupo_despesa = m.sk_grupo_despesa
 AND g.ano_exercicio = m.ano_exercicio
JOIN dw_smdhc.d_categoria_despesa AS c
  ON c.sk_categoria_despesa = g.sk_categoria_despesa
 AND c.ano_exercicio = g.ano_exercicio
JOIN (VALUES
    ('3', '1', '90', '11', 'Vencimentos e Vantagens Fixas - Pessoal Civil'),
    ('3', '1', '90', '13', 'Obrigações Patronais'),
    ('3', '3', '90', '14', 'Diárias - Civil'),
    ('3', '3', '90', '30', 'Material de Consumo'),
    ('3', '3', '90', '33', 'Passagens e Despesas com Locomoção'),
    ('3', '3', '90', '36', 'Outros Serviços de Terceiros - Pessoa Física'),
    ('3', '3', '90', '39', 'Outros Serviços de Terceiros - Pessoa Jurídica'),
    ('4', '4', '90', '51', 'Obras e Instalações'),
    ('4', '4', '90', '52', 'Equipamentos e Material Permanente')
) AS v (cod_categoria, cod_grupo, cod_modalidade, cod_elemento, desc_elemento)
  ON v.cod_categoria = c.cod_categoria
 AND v.cod_grupo = g.cod_grupo
 AND v.cod_modalidade = m.cod_modalidade
WHERE m.ano_exercicio IN (2024, 2025, 2026)
ORDER BY m.ano_exercicio, v.cod_categoria, v.cod_grupo, v.cod_elemento;

-- d_natureza_despesa: 1 natureza por elemento (9 por exercício). cod_cta_desp_sof é a
-- concatenação cod_categoria || cod_grupo || cod_modalidade || cod_elemento, calculada aqui
-- e nunca digitada (6 dígitos, dentro de '^[0-9]{6,8}$'). nk_natureza repete o código, que é
-- único por exercício (uq_natureza). sk_subelemento = -1 e sk_item_despesa fica nulo.
-- Todas as chaves da cadeia vêm do próprio elemento, subindo pelas chaves estrangeiras.
-- NOT NULL sem DEFAULT: ano_exercicio e nk_natureza.
INSERT INTO dw_smdhc.d_natureza_despesa
    (ano_exercicio, nk_natureza, cod_cta_desp_sof, desc_natureza,
     sk_categoria_despesa, sk_grupo_despesa, sk_modalidade, sk_elemento, sk_subelemento)
SELECT e.ano_exercicio,
       c.cod_categoria || g.cod_grupo || m.cod_modalidade || e.cod_elemento,
       c.cod_categoria || g.cod_grupo || m.cod_modalidade || e.cod_elemento,
       e.desc_elemento,
       c.sk_categoria_despesa, g.sk_grupo_despesa, m.sk_modalidade, e.sk_elemento,
       -1
FROM dw_smdhc.d_elemento AS e
JOIN dw_smdhc.d_modalidade AS m
  ON m.sk_modalidade = e.sk_modalidade
 AND m.ano_exercicio = e.ano_exercicio
JOIN dw_smdhc.d_grupo_despesa AS g
  ON g.sk_grupo_despesa = m.sk_grupo_despesa
 AND g.ano_exercicio = m.ano_exercicio
JOIN dw_smdhc.d_categoria_despesa AS c
  ON c.sk_categoria_despesa = g.sk_categoria_despesa
 AND c.ano_exercicio = g.ano_exercicio
WHERE e.ano_exercicio IN (2024, 2025, 2026)
ORDER BY e.ano_exercicio, c.cod_categoria, g.cod_grupo, m.cod_modalidade, e.cod_elemento;

-- =====================================================================================
--    4.2 PAs, políticas e coordenações.
--
--    d_projeto_atividade: 18 PAs de 2026 (14 temáticos 5101 a 5114 e 4 de emenda 9101 a 9104)
--    mais 2 PAs simples em 2024 (5201 e 5202) e 2 em 2025 (5301 e 5302). Os códigos têm 4
--    dígitos (chk_projeto_codigo) e nunca são 2803, 3002 ou 1220, então pautaDe sempre delega
--    a pautaPorNome (front-end-next/lib/mappers.ts). Cada descrição de 2026 casa com uma
--    palavra-chave de pautaPorNome (a primeira regra que casa decide), e nenhuma cai em
--    "Outras". Conferência, código a código (regra que decide, pauta resultante):
--      5101 "administração"                 Gestão e Suporte Administrativo
--      5102 "jovens"                        Juventude
--      5103 "mulher"                        Mulheres
--      5104 "idosa"                         Pessoa Idosa
--      5105 "observatório"                  Ouvidoria e Observatório
--      5106 "segurança alimentar"           Segurança Alimentar e Nutricional
--      5107 "conselho tutelar"              Conselhos Tutelares
--      5108 "igualdade racial"              Igualdade Racial
--      5109 "educação em direitos humanos"  Educação em Direitos Humanos
--      5110 "direitos humanos"              Direitos Humanos e Cidadania
--      5111 "situação de rua"               População em Situação de Rua
--      5112 "migrante"                      Direitos Humanos e Cidadania
--      5113 "criança"                       Criança e Adolescente
--      5114 "lgbt"                          LGBTI
--      9101 "juventude"                     Juventude
--      9102 "mulheres"                      Mulheres
--      9103 "suporte"                       Gestão e Suporte Administrativo
--      9104 "criança"                       Criança e Adolescente
--    São 13 pautas distintas. As 14 Figuras_Exemplo (Turing, Ada Lovelace, Grace Hopper,
--    Margaret Hamilton, Claude Shannon, Edsger Dijkstra, Barbara Liskov, Dennis Ritchie,
--    Aristóteles, Hipátia, Kant, Spinoza, Hannah Arendt e Simone de Beauvoir) aparecem cada
--    uma em ao menos uma descrição. Os PAs que começam por 9 são os de emenda (R8.3).
--    As descrições não têm dígitos. tipo_pa e cod_idt_projeto_atividade_sof ficam nulos
--    (nenhuma tela os exige).
--    NOT NULL sem DEFAULT: ano_exercicio e cod_projeto_atividade.
-- =====================================================================================

INSERT INTO dw_smdhc.d_projeto_atividade (ano_exercicio, cod_projeto_atividade, desc_projeto_atividade)
SELECT v.ano_exercicio, v.cod_projeto_atividade, v.desc_projeto_atividade
FROM (VALUES
    (2026, '5101', 'Turing - Suporte e Tecnologia da Administração'),
    (2026, '5102', 'Ada Lovelace - Capacitação de Jovens Programadoras'),
    (2026, '5103', 'Grace Hopper - Casa da Mulher Desenvolvedora'),
    (2026, '5104', 'Margaret Hamilton - Políticas para a Pessoa Idosa'),
    (2026, '5105', 'Claude Shannon - Observatório de Dados Abertos'),
    (2026, '5106', 'Edsger Dijkstra - Rede de Segurança Alimentar'),
    (2026, '5107', 'Barbara Liskov - Conselho Tutelar Digital'),
    (2026, '5108', 'Dennis Ritchie - Igualdade Racial em Tecnologia'),
    (2026, '5109', 'Aristóteles - Educação em Direitos Humanos'),
    (2026, '5110', 'Hipátia - Direitos Humanos e Cidadania Digital'),
    (2026, '5111', 'Kant - Apoio à População em Situação de Rua'),
    (2026, '5112', 'Spinoza - Acolhimento de Pessoas Migrantes'),
    (2026, '5113', 'Hannah Arendt - Proteção da Criança e do Adolescente'),
    (2026, '5114', 'Simone de Beauvoir - Programa LGBTI Municipal'),
    (2026, '9101', 'Emenda Parlamentar - Juventude e Tecnologia (Turing)'),
    (2026, '9102', 'Emenda Parlamentar - Mulheres na Ciência (Ada Lovelace)'),
    (2026, '9103', 'Emenda Parlamentar - Suporte Administrativo (Shannon)'),
    (2026, '9104', 'Emenda Parlamentar - Criança e Adolescente (Hamilton)'),
    (2024, '5201', 'Gestão da Administração Filosófica'),
    (2024, '5202', 'Suporte Técnico à Pesquisa em Tecnologia'),
    (2025, '5301', 'Gestão da Administração Digital'),
    (2025, '5302', 'Suporte à Ética Algorítmica')
) AS v (ano_exercicio, cod_projeto_atividade, desc_projeto_atividade)
ORDER BY v.ano_exercicio, v.cod_projeto_atividade;

-- d_politica: 4 políticas fictícias (tema de Filosofia e Tecnologia), sem dígitos.
-- Sem ano e sem pai. cod_politica (até 60 caracteres) é único. ativo fica no padrão (TRUE).
-- NOT NULL sem DEFAULT: cod_politica e desc_politica.
INSERT INTO dw_smdhc.d_politica (cod_politica, desc_politica) VALUES
    ('ETICA-ALGORITMICA',   'Política Municipal de Ética Algorítmica'),
    ('DADOS-ABERTOS',       'Política Municipal de Dados Abertos e Transparência'),
    ('INCLUSAO-DIGITAL',    'Política Municipal de Inclusão Digital e Cidadania'),
    ('PENSAMENTO-CRITICO',  'Política Municipal de Pensamento Crítico e Educação Filosófica');

-- d_coordenacao: 3 coordenações fictícias, sem dígitos. cod_coordenacao (até 30 caracteres) é único.
-- NOT NULL sem DEFAULT: cod_coordenacao e desc_coordenacao.
INSERT INTO dw_smdhc.d_coordenacao (cod_coordenacao, desc_coordenacao) VALUES
    ('COORD-LOGICA',     'Coordenação de Lógica e Sistemas Abertos'),
    ('COORD-ETICA',      'Coordenação de Ética e Governança de Dados'),
    ('COORD-CIDADANIA',  'Coordenação de Cidadania Digital e Humanidades');

-- d_emenda: sem INSERT. A tabela fica só com o membro -1 (inserido na seção 3), porque nenhuma
-- view das telas lê d_emenda: as emendas aparecem pelo PA iniciado por 9 e por ind_emnd_orcm
-- da dotação, e toda dotação e todo empenho do seed usam sk_emenda = -1 (decisão do design,
-- "Riscos, Decisões e Alternativas").
-- =====================================================================================
--    4.3 Credores (d_credor): 21 linhas reais, fora o membro -1 da seção 3.
--
--    1 Credor_Folha, 2 Credor_PF e 18 Credor_PJ (11 razões sociais de exemplo e 7 temáticas),
--    na ordem da tabela 3.4 do design. Os identificadores seguem a regra do cabeçalho:
--      - Credor_PJ: CNPJ 990000NN + ordem 0001 + 2 dígitos verificadores (módulo 11), com NN
--        de 01 a 18. Credor_Folha: 99000019000103 (raiz 99000019). Os 19 valores foram
--        recalculados antes de entrarem aqui, e a autoverificação do fim do script os confere.
--      - Credor_PF: 11 dígitos (00000000001 e 00000000002) que falham no dígito verificador de
--        CPF e não são sequência de um só algarismo (src/smdhc_etl/utils/lgpd.py, cpf_valido).
--        Ficam só em num_cpf_cnpj, com txt_tipo_natureza = 'F' (chk_credor_tipo_documento exige
--        11 dígitos para 'F' e 14 para 'J'). Nenhum texto descritivo contém CPF.
--    O Credor_Folha tem razão social iniciada por "Folha de Pagamento": o selo da folha dispara
--    pelo nome (eh_folha_pagamento), já que o CNPJ não é o constante do back-end.
--    Todos: versao = 1, versao_ativa = TRUE, valido_de fixo e valido_ate e id_carga_fim nulos
--    (chk_credor_ativo, chk_credor_carga_fim e trg_credor_sem_sobreposicao: cada documento tem
--    uma única versão, então não há período sobreposto, e uq_credor_ativo fica satisfeito).
--    txt_nome_fantasia fica nulo nos 2 Credor_PF e é um apelido curto, sem dígitos, nos demais.
--    cod_idt_credor_sof, hash_atributos e id_carga_inicio ficam nulos (nenhuma view os lê).
--    Os textos descritivos não têm dígitos.
--    NOT NULL sem DEFAULT: num_cpf_cnpj. As colunas com DEFAULT versao, valido_de e
--    versao_ativa são preenchidas de forma explícita.
-- =====================================================================================
INSERT INTO dw_smdhc.d_credor
    (num_cpf_cnpj, txt_razao_social, txt_nome_fantasia, txt_tipo_natureza,
     versao, valido_de, valido_ate, versao_ativa, id_carga_fim)
SELECT v.num_cpf_cnpj, v.txt_razao_social, v.txt_nome_fantasia, v.txt_tipo_natureza,
       1, TIMESTAMPTZ '2024-01-01 00:00:00-03', NULL, TRUE, NULL
FROM (VALUES
    (1,  '99000019000103', 'Folha de Pagamento – Município Demonstração Painel', 'Folha Demonstração',  'J'),
    (2,  '00000000001',    'Pessoa Física Demonstração Um',                       NULL,                  'F'),
    (3,  '00000000002',    'Pessoa Física Demonstração Dois',                     NULL,                  'F'),
    (4,  '99000001000101', 'Bletchley Park Criptografia Ltda.',                   'Bletchley Park',      'J'),
    (5,  '99000002000148', 'Máquina Analítica Lovelace & Babbage S.A.',           'Máquina Analítica',   'J'),
    (6,  '99000003000192', 'Instituto Grace Hopper de Compiladores',              'Instituto Hopper',    'J'),
    (7,  '99000004000137', 'Teoria da Informação Shannon Ltda.',                  'Teoria Shannon',      'J'),
    (8,  '99000005000181', 'Apollo Guidance Engenharia Crítica',                  'Apollo Guidance',     'J'),
    (9,  '99000006000126', 'Imperativo Categórico Auditoria Ltda.',               'Imperativo Auditoria', 'J'),
    (10, '99000007000170', 'Caminho Mínimo Dijkstra Redes',                       'Caminho Mínimo',      'J'),
    (11, '99000008000115', 'Estoa Nuvem e Resiliência',                           'Estoa Nuvem',         'J'),
    (12, '99000009000160', 'Escola de Alexandria Acervos Digitais',               'Alexandria Digital',  'J'),
    (13, '99000010000194', 'Pólis Aberta Hannah Arendt Consultoria',              'Pólis Aberta',        'J'),
    (14, '99000011000139', 'Princípio de Liskov Arquitetura de Software',         'Princípio de Liskov', 'J'),
    (15, '99000012000183', 'Ritchie & C Linguagens de Sistema Ltda.',             'Ritchie & C',         'J'),
    (16, '99000013000128', 'Beauvoir Diversidade e Inclusão Digital',             'Beauvoir Digital',    'J'),
    (17, '99000014000172', 'Aristóteles Lógica Aplicada Serviços',                'Lógica Aplicada',     'J'),
    (18, '99000015000117', 'Hipátia Observatório de Dados S.A.',                  'Hipátia Dados',       'J'),
    (19, '99000016000161', 'Kant Imperativo Tecnológico Consultoria',             'Kant Tecnológico',    'J'),
    (20, '99000017000106', 'Spinoza Ética Algorítmica Serviços',                  'Spinoza Ética',       'J'),
    (21, '99000018000150', 'Margaret Hamilton Engenharia de Voo Ltda.',           'Hamilton Voo',        'J')
) AS v (ordem, num_cpf_cnpj, txt_razao_social, txt_nome_fantasia, txt_tipo_natureza)
ORDER BY v.ordem;

-- =====================================================================================
--    4.4 Dotações (d_dotacao): 24 linhas, fora o membro -1 da seção 3.
--
--    2026: as 20 dotações do design ("Dotações de 2026"): 13 Atividade (7 da SMFCT e 6 da
--    FMEACA), 3 Folha (1 da SMFCT e 2 da FMEACA) e 4 Emenda (2 de cada órgão), 10 por órgão.
--    2024 e 2025: 2 dotações simples por exercício (1 por órgão), só para servirem de pai aos
--    empenhos desses anos. Nenhuma delas recebe fato em f_dotacao_sof_snapshot: um ano com
--    dotação do PAINEL deixaria de ser "despesa_sof" e perderia a série mensal da API-SOF.
--
--    Código (ajuste A2): nk_dotacao e cod_dotacao_formatado seguem grupo-órgão-PA-elemento,
--    por exemplo ATIVIDADE-SMFCT-5101-39, e valem o mesmo texto. As linhas de Folha da FMEACA
--    repetem órgão e PA (5114), e só o elemento (11 e 13) as distingue. O código é único por
--    exercício (uq_dotacao_ativa) e o grupo 'ATIVIDADE', 'FOLHA' ou 'EMENDA' é o mesmo texto
--    que a seção 6.1 (fatos de dotação) usa para reencontrar a linha.
--
--    Chaves dimensionais, todas por JOIN na chave natural do próprio exercício e diferentes
--    de -1 (gatilho trg_dotacao_validar_ano, validar_ano_referencias): empresa '99', órgão por
--    sigla, unidade por código, função, subfunção, programa, PA, fonte e tipo de crédito por
--    código, natureza pelo elemento (a cadeia categoria/grupo/modalidade/elemento já está na
--    natureza, então cod_grupo '1' sai dos elementos 11 e 13 e só deles). sk_administracao vem
--    do órgão: SMFCT liga a DIRETA e FMEACA liga a FUNDOS. sk_emenda fica -1 em todas, inclusive
--    nas 4 de emenda (a emenda aparece por ind_emnd_orcm = 'S' e pelo PA iniciado por 9).
--    As colunas *_origem ficam no padrão (-1), que o gatilho aceita em qualquer exercício.
--
--    Versão: versao = 1, versao_ativa = TRUE, valido_de fixo (1 de janeiro do exercício, no
--    fuso America/Sao_Paulo) e valido_ate e id_carga_fim nulos (chk_dotacao_ativa e
--    chk_dotacao_carga_fim). Cada nk_dotacao tem uma única versão, então o gatilho
--    trg_dotacao_sem_sobreposicao (validar_scd_dotacao) não encontra período concorrente.
--    cod_idt_dota_sof, chave_comum_sof, hash_atributos e id_carga_inicio ficam nulos.
--    proj_ativ_descricao repete a descrição do PA. Os textos não têm dígitos soltos além do
--    código do PA e do elemento, que são identificadores.
--    NOT NULL sem DEFAULT: ano_exercicio e nk_dotacao. As colunas com DEFAULT (origem
--    principal, versao, valido_de e versao_ativa) são preenchidas de forma explícita.
-- =====================================================================================
INSERT INTO dw_smdhc.d_dotacao
    (ano_exercicio, nk_dotacao, cod_dotacao_formatado, cod_origem_principal,
     sk_empresa, sk_orgao, sk_unidade, sk_funcao, sk_subfuncao, sk_programa,
     sk_projeto_atividade, sk_natureza_despesa, sk_fonte_recurso, sk_tipo_credito_orc,
     sk_emenda, sk_administracao, proj_ativ_descricao, ind_emnd_orcm,
     versao, valido_de, valido_ate, versao_ativa, id_carga_fim)
SELECT v.ano_exercicio,
       v.grupo || '-' || v.sigla_orgao || '-' || v.cod_pa || '-' || v.cod_elemento,
       v.grupo || '-' || v.sigla_orgao || '-' || v.cod_pa || '-' || v.cod_elemento,
       'PAINEL',
       e.sk_empresa, o.sk_orgao, u.sk_unidade, fu.sk_funcao, sf.sk_subfuncao, pr.sk_programa,
       pa.sk_projeto_atividade, nd.sk_natureza_despesa, fr.sk_fonte_recurso, tc.sk_tipo_credito_orc,
       -1, ad.sk_administracao, pa.desc_projeto_atividade,
       CASE WHEN v.grupo = 'EMENDA' THEN 'S' ELSE 'N' END,
       1, make_timestamptz(v.ano_exercicio, 1, 1, 0, 0, 0, 'America/Sao_Paulo'), NULL, TRUE, NULL
FROM (VALUES
    -- ordem, ano, grupo, sigla_orgao, cod_pa, cod_elemento, cod_unidade, cod_funcao, cod_subfuncao, cod_programa, cod_fonte
    -- 2026: 7 Atividades da SMFCT
    ( 1, 2026, 'ATIVIDADE', 'SMFCT',  '5101', '39', '01', '04', '122', '0001', '00'),
    ( 2, 2026, 'ATIVIDADE', 'SMFCT',  '5102', '14', '02', '14', '422', '0002', '00'),
    ( 3, 2026, 'ATIVIDADE', 'SMFCT',  '5103', '30', '02', '14', '422', '0002', '00'),
    ( 4, 2026, 'ATIVIDADE', 'SMFCT',  '5104', '33', '02', '14', '422', '0002', '00'),
    ( 5, 2026, 'ATIVIDADE', 'SMFCT',  '5105', '36', '02', '14', '422', '0002', '00'),
    ( 6, 2026, 'ATIVIDADE', 'SMFCT',  '5106', '51', '02', '14', '422', '0002', '01'),
    ( 7, 2026, 'ATIVIDADE', 'SMFCT',  '5107', '52', '02', '14', '422', '0002', '00'),
    -- 2026: 6 Atividades da FMEACA
    ( 8, 2026, 'ATIVIDADE', 'FMEACA', '5108', '39', '01', '14', '422', '0002', '00'),
    ( 9, 2026, 'ATIVIDADE', 'FMEACA', '5109', '14', '02', '14', '422', '0002', '00'),
    (10, 2026, 'ATIVIDADE', 'FMEACA', '5110', '30', '02', '14', '422', '0002', '00'),
    (11, 2026, 'ATIVIDADE', 'FMEACA', '5111', '33', '02', '14', '422', '0002', '01'),
    (12, 2026, 'ATIVIDADE', 'FMEACA', '5112', '36', '02', '14', '422', '0002', '00'),
    (13, 2026, 'ATIVIDADE', 'FMEACA', '5113', '51', '02', '14', '422', '0002', '00'),
    -- 2026: 3 Folha (PA 5114 repetido, elemento 11 ou 13, grupo de despesa 1)
    (14, 2026, 'FOLHA',     'SMFCT',  '5114', '11', '01', '04', '122', '0001', '00'),
    (15, 2026, 'FOLHA',     'FMEACA', '5114', '11', '01', '04', '122', '0001', '00'),
    (16, 2026, 'FOLHA',     'FMEACA', '5114', '13', '01', '04', '122', '0001', '00'),
    -- 2026: 4 Emendas (PA iniciado por 9, ind_emnd_orcm = 'S')
    (17, 2026, 'EMENDA',    'SMFCT',  '9101', '39', '02', '14', '422', '0002', '01'),
    (18, 2026, 'EMENDA',    'SMFCT',  '9102', '36', '02', '14', '422', '0002', '01'),
    (19, 2026, 'EMENDA',    'FMEACA', '9103', '33', '01', '04', '122', '0001', '01'),
    (20, 2026, 'EMENDA',    'FMEACA', '9104', '39', '02', '14', '422', '0002', '01'),
    -- 2024 e 2025: 1 Atividade por órgão em cada exercício, sem fato de dotação
    (21, 2024, 'ATIVIDADE', 'SMFCT',  '5201', '39', '01', '04', '122', '0001', '00'),
    (22, 2024, 'ATIVIDADE', 'FMEACA', '5202', '30', '02', '14', '422', '0002', '00'),
    (23, 2025, 'ATIVIDADE', 'SMFCT',  '5301', '39', '01', '04', '122', '0001', '00'),
    (24, 2025, 'ATIVIDADE', 'FMEACA', '5302', '30', '02', '14', '422', '0002', '00')
) AS v (ordem, ano_exercicio, grupo, sigla_orgao, cod_pa, cod_elemento, cod_unidade,
        cod_funcao, cod_subfuncao, cod_programa, cod_fonte)
JOIN dw_smdhc.d_empresa AS e
  ON e.ano_exercicio = v.ano_exercicio
 AND e.cod_empresa = '99'
JOIN dw_smdhc.d_orgao AS o
  ON o.sk_empresa = e.sk_empresa
 AND o.ano_exercicio = v.ano_exercicio
 AND o.sigla_orgao = v.sigla_orgao
JOIN dw_smdhc.d_unidade AS u
  ON u.sk_orgao = o.sk_orgao
 AND u.ano_exercicio = v.ano_exercicio
 AND u.cod_unidade = v.cod_unidade
JOIN dw_smdhc.d_funcao AS fu
  ON fu.ano_exercicio = v.ano_exercicio
 AND fu.cod_funcao = v.cod_funcao
JOIN dw_smdhc.d_subfuncao AS sf
  ON sf.ano_exercicio = v.ano_exercicio
 AND sf.cod_subfuncao = v.cod_subfuncao
JOIN dw_smdhc.d_programa AS pr
  ON pr.ano_exercicio = v.ano_exercicio
 AND pr.cod_programa = v.cod_programa
JOIN dw_smdhc.d_projeto_atividade AS pa
  ON pa.ano_exercicio = v.ano_exercicio
 AND pa.cod_projeto_atividade = v.cod_pa
JOIN dw_smdhc.d_elemento AS el
  ON el.ano_exercicio = v.ano_exercicio
 AND el.cod_elemento = v.cod_elemento
JOIN dw_smdhc.d_natureza_despesa AS nd
  ON nd.ano_exercicio = v.ano_exercicio
 AND nd.sk_elemento = el.sk_elemento
JOIN dw_smdhc.d_fonte_recurso AS fr
  ON fr.ano_exercicio = v.ano_exercicio
 AND fr.cod_fonte_recurso = v.cod_fonte
JOIN dw_smdhc.d_tipo_credito_orcamentario AS tc
  ON tc.ano_exercicio = v.ano_exercicio
 AND tc.cod_tipo_credito_orcamentario = '1'
JOIN dw_smdhc.d_administracao AS ad
  ON ad.cod_administracao = CASE v.sigla_orgao
                                WHEN 'SMFCT'  THEN 'DIRETA'
                                WHEN 'FMEACA' THEN 'FUNDOS'
                            END
ORDER BY v.ano_exercicio, v.ordem;

-- =====================================================================================
-- 5. CARGAS E REQUISIÇÕES SINTÉTICAS (controle_carga e etl_requisicao)
--
--    2 cargas, ambas com status final SUCESSO: SEED-PAINEL-DEMO-PAINEL-20261201 (PAINEL) e
--    SEED-PAINEL-DEMO-SOFAPI-20261201 (SOF_API). Não há carga CADASTRO, nem linhas em
--    erro_registro_carga ou stg_raw_json. id_carga e id_requisicao são GENERATED ALWAYS e
--    nunca são escritos: as seções seguintes os obtêm por SELECT (carga pela origem,
--    requisição por endpoint e parâmetros).
--
--    Ordem (e prova dos gatilhos):
--      (a) as 2 cargas entram com status 'EM_ANDAMENTO' e finalizado_em nulo. chk_carga_status_periodo
--          exige exatamente esse par, e validar_finalizacao_carga (trg_carga_validar_finalizacao)
--          só verifica algo quando NEW.status é SUCESSO ou PARCIAL, então não age neste INSERT;
--      (b) as 20 requisições entram com status_sof = 'OK' e finalizado_em preenchido: nenhuma
--          fica PENDENTE (chk_requisicao_status_periodo). validar_origem_requisicao confere, por
--          linha, origem da carga = origem do endpoint, método (FILE no PAINEL e GET no SOF_API),
--          parâmetros escalares não vazios, parâmetros obrigatórios de cfg_endpoint e a
--          coerência de ano e mês, e preenche ano_referencia e mes_referencia a partir de
--          parametros (por isso as duas colunas ficam fora do INSERT);
--      (c) um único UPDATE finaliza as cargas: status = 'SUCESSO', finalizado_em fixo e
--          qtd_requisicoes = contagem real. Nesse ponto validar_finalizacao_carga roda com
--          NEW.status = 'SUCESSO': finalizado_em não é nulo e nenhuma requisição da carga está
--          PENDENTE (todas são 'OK' desde o passo b), então o gatilho não levanta exceção.
--          chk_carga_status_periodo (SUCESSO exige finalizado_em) e chk_carga_periodo
--          (finalizado_em >= iniciado_em) também ficam satisfeitas.
--
--    Requisições (design, "Metadados de Carga e Requisições"): 20 no total.
--      PAINEL (metodo FILE, http_status nulo): PAINEL_DOTACOES (1) e PAINEL_RESERVAS (1). Nenhum
--      dos dois tem parâmetro obrigatório em cfg_endpoint, mas o seed grava anoReferencia = '2026'
--      e mesReferencia = '11', como o ETL faz, para o gatilho preencher ano_referencia = 2026 e
--      mes_referencia = 11 (ajuste A5).
--      SOF_API (metodo GET, http_status = 200, exigido por chk_requisicao_status_http com
--      status_sof 'OK', ajuste A5): despesas (6: 2024 e 2025 nos meses 6, 9 e 12), empenhos (3:
--      12/2024, 12/2025 e 11/2026), liquidacoes (5, uma por empenho liquidado), compromissosPagar
--      (1, anoEmpenho 2026) e contratos (3: anoContrato 2024, 2025 e 2026).
--      Os endpoints PAINEL_EMPENHOS, PAINEL_LIQUIDACOES e PAINEL_CONTRATOS não recebem
--      requisição: nenhum fato do seed os usa. Os fatos de empenho, liquidação e contrato usam os
--      endpoints SOF_API 'empenhos', 'liquidacoes' e 'contratos', aceitos por validar_contexto_fato
--      (trg_fem_contexto, trg_liq_contexto, trg_fcs_contexto e trg_fce_contexto).
--
--    parametros: objeto JSON só com as chaves de parametros_obrigatorios do endpoint (despesas:
--    anoDotacao e mesDotacao; empenhos: anoEmpenho e mesEmpenho; liquidacoes: codEmpenho,
--    anoEmpenho e codEmpresa; compromissosPagar: anoEmpenho; contratos: anoContrato), valores
--    texto não vazios, sem numPagina nem token (chk_requisicao_parametros_seguros). Os fatos
--    reencontram a requisição por endpoint mais ano_referencia e mes_referencia (ou por
--    parametros ->> 'codEmpenho', nas liquidações).
--
--    hash_parametros = SHA-512 hexadecimal minúsculo (128 caracteres) de parametros::TEXT em UTF-8,
--    o mesmo cálculo da coluna gerada fingerprint_parametros (gerar_fingerprint_jsonb). Os fatos
--    que precisam dele (f_despesa_sof_snapshot.hash_filtros) o relêem da requisição, nunca o
--    recalculam. uq_requisicao_publicacao_escopo e uq_requisicao_pagina não colidem: cada linha
--    tem uma combinação própria de carga, endpoint, parâmetros e ano/mês, e num_pagina = 1.
--
--    Datas fixas, em America/Sao_Paulo (-03). Carga PAINEL: 06:00:00 a 06:05:00. Carga SOF_API:
--    06:10:00 a 06:25:00. Cada requisição começa N * 10 s depois do início da carga (N é a ordem
--    abaixo, de 1 a 18 no SOF_API) e dura 5 s, dentro da janela da própria carga.
--
--    qtd_registros = linhas de fato que a requisição cobre (f_contrato_evento não entra na
--    contagem de 'contratos'). Valores conferidos com as seções 6 a 8: PAINEL_DOTACOES 20,
--    PAINEL_RESERVAS 6, despesas 2 (um registro por órgão), compromissosPagar 6, e liquidacoes
--    (lista abaixo) com soma 8. empenhos (20, 20 e 50) e contratos (6, 7 e 5) usam a ALOCAÇÃO DE
--    REFERÊNCIA do design e das seções 7.1 e 8.1. Se a quantidade de empenhos ou de contratos de
--    um ano mudar, o qtd_registros da requisição afetada precisa mudar junto (a autoverificação,
--    bloco 21.2, confere a igualdade com as linhas de fato).
--
--    LISTAS REUTILIZADAS PELAS SEÇÕES 7.3 E 8.2
--      Liquidações (ano 2026, codEmpresa 99). cod_empenho 1 a 3 são os empenhos do processo 1,
--      4 a 6 os do processo 2 e 7 a 9 os do processo 3 (numeração da seção 7.1). Os 5 empenhos
--      liquidados e a quantidade de linhas de f_liquidacao de cada um:
--          cod_empenho 1 (processo 1): 2 liquidações     cod_empenho 2 (processo 1): 1
--          cod_empenho 4 (processo 2): 2                 cod_empenho 7 (processo 3): 1
--          cod_empenho 8 (processo 3): 2                 total: 8
--      Cada processo 1, 2 e 3 fica com pelo menos 1 liquidação. A seção 7.2 dá valor
--      liquidado maior que zero a esses 5 empenhos (e nunca aos 'anulado' e 'empenhado' modelo).
--      Contratos (anoContrato): 2024, 2025 e 2026. Alocação de referência: 2024 = 6 contratos
--      (4 encerrados da SMFCT, 1 encerrado e 1 vigente da FMEACA), 2025 = 7 (3 vigentes da SMFCT,
--      2 vigentes e 2 encerrados da FMEACA), 2026 = 5 (3 vigentes da SMFCT, entre eles os dos
--      processos 1, 2 e 3 em qualquer órgão, e 2 vigentes da FMEACA).
--
--    Colunas preenchidas de forma explícita (NOT NULL sem DEFAULT ou datas com DEFAULT):
--    controle_carga.codigo_execucao, cod_origem_dado, iniciado_em; etl_requisicao.id_carga,
--    cod_endpoint, hash_parametros, iniciado_em e finalizado_em. As demais ficam no padrão
--    (tipo_carga SNAPSHOT, parametros da carga '{}', contagens de linhas 0, num_pagina 1).
-- =====================================================================================

-- (a) Cargas em andamento. qtd_requisicoes = 0 provisório; o UPDATE final grava a contagem real.
INSERT INTO dw_smdhc.controle_carga
    (codigo_execucao, cod_origem_dado, iniciado_em, finalizado_em, status, qtd_requisicoes, mensagem_erro)
VALUES
    ('SEED-PAINEL-DEMO-PAINEL-20261201', 'PAINEL',  TIMESTAMPTZ '2026-12-01 06:00:00-03', NULL, 'EM_ANDAMENTO', 0, NULL),
    ('SEED-PAINEL-DEMO-SOFAPI-20261201', 'SOF_API', TIMESTAMPTZ '2026-12-01 06:10:00-03', NULL, 'EM_ANDAMENTO', 0, NULL);

-- (b) Requisições. A carga é resolvida pela origem, nunca por id_carga escrito à mão.
INSERT INTO dw_smdhc.etl_requisicao
    (id_carga, cod_endpoint, metodo, finalidade, parametros, hash_parametros,
     http_status, status_sof, qtd_registros, iniciado_em, finalizado_em)
SELECT c.id_carga,
       e.cod_endpoint,
       e.metodo,
       'PUBLICACAO',
       e.parametros::JSONB,
       encode(sha512(convert_to(e.parametros::JSONB::TEXT, 'UTF8')), 'hex'),
       CASE WHEN e.metodo = 'GET' THEN 200 END,
       'OK',
       e.qtd_registros,
       c.iniciado_em + e.ordem * INTERVAL '10 seconds',
       c.iniciado_em + e.ordem * INTERVAL '10 seconds' + INTERVAL '5 seconds'
FROM (VALUES
    -- ordem, origem, endpoint, método, parâmetros, qtd_registros
    -- PAINEL: 2 requisições de arquivo
    ( 1, 'PAINEL',  'PAINEL_DOTACOES', 'FILE', '{"anoReferencia": "2026", "mesReferencia": "11"}', 20),
    ( 2, 'PAINEL',  'PAINEL_RESERVAS', 'FILE', '{"anoReferencia": "2026", "mesReferencia": "11"}',  6),
    -- SOF_API: despesas, 6 requisições (2024 e 2025 nos meses 6, 9 e 12), 2 registros cada
    ( 1, 'SOF_API', 'despesas', 'GET', '{"anoDotacao": "2024", "mesDotacao": "6"}',  2),
    ( 2, 'SOF_API', 'despesas', 'GET', '{"anoDotacao": "2024", "mesDotacao": "9"}',  2),
    ( 3, 'SOF_API', 'despesas', 'GET', '{"anoDotacao": "2024", "mesDotacao": "12"}', 2),
    ( 4, 'SOF_API', 'despesas', 'GET', '{"anoDotacao": "2025", "mesDotacao": "6"}',  2),
    ( 5, 'SOF_API', 'despesas', 'GET', '{"anoDotacao": "2025", "mesDotacao": "9"}',  2),
    ( 6, 'SOF_API', 'despesas', 'GET', '{"anoDotacao": "2025", "mesDotacao": "12"}', 2),
    -- SOF_API: empenhos, 3 requisições (12/2024, 12/2025 e 11/2026), alocação de referência 20, 20 e 50
    ( 7, 'SOF_API', 'empenhos', 'GET', '{"anoEmpenho": "2024", "mesEmpenho": "12"}', 20),
    ( 8, 'SOF_API', 'empenhos', 'GET', '{"anoEmpenho": "2025", "mesEmpenho": "12"}', 20),
    ( 9, 'SOF_API', 'empenhos', 'GET', '{"anoEmpenho": "2026", "mesEmpenho": "11"}', 50),
    -- SOF_API: liquidacoes, 1 por empenho liquidado (empenhos 1, 2, 4, 7 e 8 de 2026), soma 8
    (10, 'SOF_API', 'liquidacoes', 'GET', '{"codEmpenho": "1", "anoEmpenho": "2026", "codEmpresa": "99"}', 2),
    (11, 'SOF_API', 'liquidacoes', 'GET', '{"codEmpenho": "2", "anoEmpenho": "2026", "codEmpresa": "99"}', 1),
    (12, 'SOF_API', 'liquidacoes', 'GET', '{"codEmpenho": "4", "anoEmpenho": "2026", "codEmpresa": "99"}', 2),
    (13, 'SOF_API', 'liquidacoes', 'GET', '{"codEmpenho": "7", "anoEmpenho": "2026", "codEmpresa": "99"}', 1),
    (14, 'SOF_API', 'liquidacoes', 'GET', '{"codEmpenho": "8", "anoEmpenho": "2026", "codEmpresa": "99"}', 2),
    -- SOF_API: compromissosPagar, 1 requisição (anoEmpenho 2026), 6 compromissos
    (15, 'SOF_API', 'compromissosPagar', 'GET', '{"anoEmpenho": "2026"}', 6),
    -- SOF_API: contratos, 1 por ano_contrato usado, alocação de referência 6, 7 e 5
    (16, 'SOF_API', 'contratos', 'GET', '{"anoContrato": "2024"}', 6),
    (17, 'SOF_API', 'contratos', 'GET', '{"anoContrato": "2025"}', 7),
    (18, 'SOF_API', 'contratos', 'GET', '{"anoContrato": "2026"}', 5)
) AS e (ordem, cod_origem_dado, cod_endpoint, metodo, parametros, qtd_registros)
JOIN dw_smdhc.controle_carga AS c
  ON c.cod_origem_dado = e.cod_origem_dado
ORDER BY e.cod_origem_dado, e.ordem;

-- (c) Finalização. Depois do último INSERT de requisição: status SUCESSO, finalizado_em fixo e
--     qtd_requisicoes igual à contagem real de requisições da carga (PAINEL 2 e SOF_API 18).
UPDATE dw_smdhc.controle_carga AS c
SET status = 'SUCESSO',
    finalizado_em = CASE c.cod_origem_dado
                        WHEN 'PAINEL'  THEN TIMESTAMPTZ '2026-12-01 06:05:00-03'
                        WHEN 'SOF_API' THEN TIMESTAMPTZ '2026-12-01 06:25:00-03'
                    END,
    qtd_requisicoes = (SELECT count(*)
                       FROM dw_smdhc.etl_requisicao AS r
                       WHERE r.id_carga = c.id_carga)
WHERE c.codigo_execucao IN ('SEED-PAINEL-DEMO-PAINEL-20261201', 'SEED-PAINEL-DEMO-SOFAPI-20261201');

-- =====================================================================================
-- 6. FATOS DE DOTAÇÃO E DE DESPESA SOF
--    6.1 f_dotacao_sof_snapshot: Competencia_2026 única (11/2026), 20 linhas.
--
--    Fonte de verdade. O VALUES abaixo é a ÚNICA fonte dos valores financeiros das 20 dotações
--    de 2026 e só tem 6 literais por linha: orcado_ano, congelado, reservado_liquido,
--    empenhado_liquido, liquidado e pago (tabela "As 20 dotações" do design, com o ajuste A1
--    de congelado da Folha: 24.000, 18.000 e 12.000). Todas as outras colunas financeiras são
--    expressões desses seis, calculadas uma vez só no SELECT:
--      vl_suplementado, vl_credito_especial, vl_credito_extraordinario, vl_reduzido,
--        vl_suplementado_liquido, vl_bloqueado_decreto, vl_total_cancelado_empenho = 0.00
--      vl_orcado_atualizado    = vl_orcado_ano
--      vl_congelado_liquido    = vl_congelado          (bloqueado_decreto = 0)
--      vl_descongelado         = atualizado - congelado
--      vl_disponivel           = atualizado - congelado_liquido
--      vl_total_empenhado_bruto = vl_empenhado_liquido (cancelado = 0)
--      vl_saldo_dotacao        = vl_disponivel - empenhado_liquido - reservado_liquido
--    O saldo nunca é literal. Portanto saldo = orcado_atualizado - congelado_liquido
--    - empenhado_liquido - reservado_liquido em 100% das linhas (Invariante_Saldo, R8.7), e as
--    demais Regras_Coerencia_Dotacao (R8.8) valem por construção: (1) 0 = 0+0+0-0;
--    (2) atualizado = orcado_ano + 0; (3) congelado_liquido = congelado + 0; (4) descongelado =
--    atualizado - congelado; (5) disponivel = atualizado - congelado_liquido; (6) empenhado
--    líquido = bruto - 0; (7) 0 <= pago <= liquidado <= empenhado_liquido, saldo >= 0,
--    reservado_liquido >= 0 e congelado_liquido >= 0 conforme os literais.
--
--    As 20 dotações são a fonte de verdade de empenhado, reservado, liquidado e pago. As
--    seções 7.x reproduzem (R12.16: soma menor ou igual, igualdade exata não é
--    exigida) estes TETOS por dotação de 2026, em R$ (empenhado líquido / liquidado / pago /
--    reservado líquido), na ordem do VALUES:
--      Atividade SMFCT 5101-39: 180.000 / 140.000 / 100.000 / 10.000
--      Atividade SMFCT 5102-14: 150.000 / 120.000 /  90.000 /  8.000
--      Atividade SMFCT 5103-30: 220.000 / 180.000 / 150.000 / 12.000
--      Atividade SMFCT 5104-33: 120.000 /  90.000 /  70.000 /  6.000
--      Atividade SMFCT 5105-36: 200.000 / 160.000 / 120.000 /  9.000
--      Atividade SMFCT 5106-51: 170.000 / 130.000 / 100.000 /  8.000
--      Atividade SMFCT 5107-52: 190.000 / 150.000 / 110.000 / 10.000
--      Atividade FMEACA 5108-39: 160.000 / 130.000 / 100.000 /  7.000
--      Atividade FMEACA 5109-14: 180.000 / 140.000 / 110.000 /  9.000
--      Atividade FMEACA 5110-30: 140.000 / 110.000 /  80.000 /  6.000
--      Atividade FMEACA 5111-33: 210.000 / 170.000 / 130.000 / 10.000
--      Atividade FMEACA 5112-36: 170.000 / 135.000 / 100.000 /  8.000
--      Atividade FMEACA 5113-51: 150.000 / 115.000 /  85.000 /  7.000
--      Folha SMFCT 5114-11:  2.000.000 / 2.000.000 / 1.900.000 / 0
--      Folha FMEACA 5114-11: 1.500.000 / 1.500.000 / 1.450.000 / 0
--      Folha FMEACA 5114-13: 1.000.000 / 1.000.000 /   950.000 / 0
--      Emenda SMFCT 9101-39:   150.000 / 120.000 /  90.000 / 5.000   (a menor das 4 de emenda:
--      Emenda SMFCT 9102-36:   100.000 /  80.000 /  60.000 / 3.000    dimensionar 7.2 por aqui)
--      Emenda FMEACA 9103-33:  130.000 / 100.000 /  75.000 / 4.000
--      Emenda FMEACA 9104-39:   90.000 /  70.000 /  50.000 / 2.000
--    Totais de 2026 (R$): orcado_atualizado 11.310.000 (Atividades 5.100.000, Folha 5.400.000,
--    Emendas 810.000); congelado 286.000; reservado líquido 124.000; empenhado líquido
--    7.210.000; liquidado 6.640.000; pago 5.920.000; saldo 3.690.000.
--    Reservas (seção 7.3): para cada dotação, a soma de vl_reservado das reservas ligadas a
--    ela não pode passar do reservado líquido acima. As dotações de Folha têm reservado 0, então
--    nenhuma reserva liga a elas.
--    Cada empenho (seção 7.2) aponta para a sk_dotacao da dotação cujo teto ele consome,
--    resolvida por nk_dotacao (grupo-órgão-PA-elemento) de 2026. Em cada dotação, a soma do
--    empenhado líquido, do liquidado total e do pago total dos empenhos ligados fica menor ou
--    igual aos três tetos acima (R12.16).
--
--    Colunas. As 19 colunas monetárias de R8.9 entram todas com valor não nulo (0.00 quando não
--    há valor). Ficam nulas, de propósito, as cinco colunas nullable que R8.9 não lista e que
--    nenhuma view ou tela lê: vl_suplementado_em_tramitacao, vl_reduzido_em_tramitacao,
--    vl_saldo_reserva_dotacao, vl_saldo_reservado e vl_saldo_empenhado. Em
--    vw_dotacao_sof_mensal_canonica o COALESCE de vl_empenhado_liquido e de vl_reservado_liquido
--    lê primeiro as colunas gravadas aqui, então os nulos não alteram nada.
--    NOT NULL sem DEFAULT: sk_dotacao, id_carga, id_requisicao, ano_exercicio, ano_execucao,
--    mes_referencia, data_competencia e hash_registro; data_inicial, data_final,
--    data_extracao_fonte e extraido_em têm DEFAULT CURRENT_DATE ou CURRENT_TIMESTAMP e entram
--    de forma explícita (R15.2). sk_fato_dotacao_sof é GENERATED ALWAYS e fica de fora.
--
--    Chaves, todas por SELECT na chave natural: dotação por nk_dotacao de 2026
--    (grupo-órgão-PA-elemento, igual ao texto gravado na seção 4.4); carga pela origem
--    'PAINEL'; requisição por cod_endpoint = 'PAINEL_DOTACOES' dentro da carga; coordenação por
--    cod_coordenacao e política por cod_politica. Coordenação e política são diferentes de -1.
--    Os dois literais textuais por linha (cod_coordenacao e cod_politica) não são financeiros.
--
--    Datas fixas: ano_exercicio = ano_execucao = 2026, mes_referencia = 11, data_competencia =
--    2026-11-01 (chk_fds_competencia: dia 1, ano e mês coerentes), janela 2026-11-01 a
--    2026-11-30 e data_extracao_fonte = 2026-12-01 (Data_Extracao_Seed), dentro de d_tempo
--    (fk_fds_competencia). extraido_em = 2026-12-01 06:02 -03, dentro da janela da carga
--    PAINEL (06:00 a 06:05) e depois do início da requisição PAINEL_DOTACOES (06:00:10).
--    uq_fds_snapshot (carga, dotação, data_inicial, data_final, data_extracao_fonte) é único
--    porque cada dotação aparece uma vez. Gatilho trg_fds_contexto (validar_contexto_fato):
--    a requisição pertence à carga, a origem do fato ('PAINEL') é a da carga e o endpoint é
--    PAINEL_DOTACOES. 2024 e 2025 não têm fato de dotação (R8.6).
--    hash_registro: SHA-512 hexadecimal minúsculo (128 caracteres) do nk_dotacao com a
--    competência.
-- =====================================================================================
INSERT INTO dw_smdhc.f_dotacao_sof_snapshot
    (sk_dotacao, id_carga, id_requisicao, cod_origem_dado,
     ano_exercicio, ano_execucao, mes_referencia, data_competencia,
     data_inicial, data_final, data_extracao_fonte, extraido_em, hash_registro,
     sk_coordenacao, sk_politica,
     vl_orcado_ano, vl_suplementado, vl_credito_especial, vl_credito_extraordinario,
     vl_reduzido, vl_suplementado_liquido, vl_orcado_atualizado,
     vl_congelado, vl_bloqueado_decreto, vl_descongelado, vl_congelado_liquido,
     vl_disponivel, vl_reservado_liquido,
     vl_total_empenhado_bruto, vl_total_cancelado_empenho, vl_empenhado_liquido,
     vl_liquidado, vl_pago_exercicio, vl_saldo_dotacao)
SELECT d.sk_dotacao,
       ca.id_carga,
       rq.id_requisicao,
       'PAINEL',
       2026, 2026, 11, DATE '2026-11-01',
       DATE '2026-11-01', DATE '2026-11-30', DATE '2026-12-01',
       TIMESTAMPTZ '2026-12-01 06:02:00-03',
       encode(sha512(convert_to(d.nk_dotacao || '|2026-11', 'UTF8')), 'hex'),
       co.sk_coordenacao, po.sk_politica,
       v.orcado_ano,                     -- vl_orcado_ano
       0.00, 0.00, 0.00,                 -- suplementado, crédito especial, crédito extraordinário
       0.00, 0.00,                       -- reduzido, suplementado líquido
       v.orcado_ano,                     -- vl_orcado_atualizado = orçado do ano
       v.congelado,                      -- vl_congelado
       0.00,                             -- vl_bloqueado_decreto
       v.orcado_ano - v.congelado,       -- vl_descongelado = atualizado - congelado
       v.congelado,                      -- vl_congelado_liquido = congelado + bloqueado (0)
       k.disponivel,                     -- vl_disponivel = atualizado - congelado_liquido
       v.reservado_liquido,
       v.empenhado_liquido,              -- vl_total_empenhado_bruto = líquido (cancelado = 0)
       0.00,                             -- vl_total_cancelado_empenho
       v.empenhado_liquido,
       v.liquidado,
       v.pago,
       k.disponivel - v.empenhado_liquido - v.reservado_liquido   -- vl_saldo_dotacao (derivado)
FROM (VALUES
    -- grupo, órgão, PA, elemento, cod_coordenacao, cod_politica,
    --   orçado do ano, congelado, reservado líquido, empenhado líquido, liquidado, pago
    -- 7 Atividades da SMFCT
    ('ATIVIDADE', 'SMFCT',  '5101', '39', 'COORD-LOGICA',    'ETICA-ALGORITMICA',   400000.00, 20000.00, 10000.00,  180000.00,  140000.00,  100000.00),
    ('ATIVIDADE', 'SMFCT',  '5102', '14', 'COORD-ETICA',     'DADOS-ABERTOS',       350000.00, 15000.00,  8000.00,  150000.00,  120000.00,   90000.00),
    ('ATIVIDADE', 'SMFCT',  '5103', '30', 'COORD-CIDADANIA', 'INCLUSAO-DIGITAL',    500000.00, 25000.00, 12000.00,  220000.00,  180000.00,  150000.00),
    ('ATIVIDADE', 'SMFCT',  '5104', '33', 'COORD-LOGICA',    'PENSAMENTO-CRITICO',  300000.00, 12000.00,  6000.00,  120000.00,   90000.00,   70000.00),
    ('ATIVIDADE', 'SMFCT',  '5105', '36', 'COORD-ETICA',     'ETICA-ALGORITMICA',   450000.00, 18000.00,  9000.00,  200000.00,  160000.00,  120000.00),
    ('ATIVIDADE', 'SMFCT',  '5106', '51', 'COORD-CIDADANIA', 'DADOS-ABERTOS',       380000.00, 16000.00,  8000.00,  170000.00,  130000.00,  100000.00),
    ('ATIVIDADE', 'SMFCT',  '5107', '52', 'COORD-LOGICA',    'INCLUSAO-DIGITAL',    420000.00, 20000.00, 10000.00,  190000.00,  150000.00,  110000.00),
    -- 6 Atividades da FMEACA
    ('ATIVIDADE', 'FMEACA', '5108', '39', 'COORD-ETICA',     'PENSAMENTO-CRITICO',  360000.00, 14000.00,  7000.00,  160000.00,  130000.00,  100000.00),
    ('ATIVIDADE', 'FMEACA', '5109', '14', 'COORD-CIDADANIA', 'ETICA-ALGORITMICA',   410000.00, 17000.00,  9000.00,  180000.00,  140000.00,  110000.00),
    ('ATIVIDADE', 'FMEACA', '5110', '30', 'COORD-LOGICA',    'DADOS-ABERTOS',       330000.00, 13000.00,  6000.00,  140000.00,  110000.00,   80000.00),
    ('ATIVIDADE', 'FMEACA', '5111', '33', 'COORD-ETICA',     'INCLUSAO-DIGITAL',    470000.00, 19000.00, 10000.00,  210000.00,  170000.00,  130000.00),
    ('ATIVIDADE', 'FMEACA', '5112', '36', 'COORD-CIDADANIA', 'PENSAMENTO-CRITICO',  390000.00, 15000.00,  8000.00,  170000.00,  135000.00,  100000.00),
    ('ATIVIDADE', 'FMEACA', '5113', '51', 'COORD-LOGICA',    'ETICA-ALGORITMICA',   340000.00, 13000.00,  7000.00,  150000.00,  115000.00,   85000.00),
    -- 3 Folha (congelado maior que zero, ajuste A1)
    ('FOLHA',     'SMFCT',  '5114', '11', 'COORD-CIDADANIA', 'INCLUSAO-DIGITAL',   2400000.00, 24000.00,     0.00, 2000000.00, 2000000.00, 1900000.00),
    ('FOLHA',     'FMEACA', '5114', '11', 'COORD-CIDADANIA', 'INCLUSAO-DIGITAL',   1800000.00, 18000.00,     0.00, 1500000.00, 1500000.00, 1450000.00),
    ('FOLHA',     'FMEACA', '5114', '13', 'COORD-CIDADANIA', 'INCLUSAO-DIGITAL',   1200000.00, 12000.00,     0.00, 1000000.00, 1000000.00,  950000.00),
    -- 4 Emendas
    ('EMENDA',    'SMFCT',  '9101', '39', 'COORD-LOGICA',    'DADOS-ABERTOS',       250000.00,  5000.00,  5000.00,  150000.00,  120000.00,   90000.00),
    ('EMENDA',    'SMFCT',  '9102', '36', 'COORD-ETICA',     'PENSAMENTO-CRITICO',  180000.00,  3000.00,  3000.00,  100000.00,   80000.00,   60000.00),
    ('EMENDA',    'FMEACA', '9103', '33', 'COORD-CIDADANIA', 'ETICA-ALGORITMICA',   220000.00,  4000.00,  4000.00,  130000.00,  100000.00,   75000.00),
    ('EMENDA',    'FMEACA', '9104', '39', 'COORD-LOGICA',    'DADOS-ABERTOS',       160000.00,  3000.00,  2000.00,   90000.00,   70000.00,   50000.00)
) AS v (grupo, sigla_orgao, cod_pa, cod_elemento, cod_coordenacao, cod_politica,
        orcado_ano, congelado, reservado_liquido, empenhado_liquido, liquidado, pago)
CROSS JOIN LATERAL (SELECT v.orcado_ano - v.congelado AS disponivel) AS k
JOIN dw_smdhc.d_dotacao AS d
  ON d.ano_exercicio = 2026
 AND d.nk_dotacao = v.grupo || '-' || v.sigla_orgao || '-' || v.cod_pa || '-' || v.cod_elemento
JOIN dw_smdhc.controle_carga AS ca
  ON ca.cod_origem_dado = 'PAINEL'
JOIN dw_smdhc.etl_requisicao AS rq
  ON rq.id_carga = ca.id_carga
 AND rq.cod_endpoint = 'PAINEL_DOTACOES'
JOIN dw_smdhc.d_coordenacao AS co
  ON co.cod_coordenacao = v.cod_coordenacao
JOIN dw_smdhc.d_politica AS po
  ON po.cod_politica = v.cod_politica
ORDER BY d.nk_dotacao;

-- =====================================================================================
--    6.2 f_despesa_sof_snapshot: 2024 e 2025, meses 6, 9 e 12 (12 linhas).
--
--    Fonte de verdade. O VALUES abaixo é a ÚNICA fonte dos valores financeiros e só tem 7
--    literais por linha: orçado inicial, suplementado, congelado, reservado, empenhado,
--    liquidado e pago (tabela "Despesa SOF de 2024 e 2025" do design). O suplementado é a
--    diferença entre o orçado atualizado da tabela e o orçado inicial. As demais colunas
--    financeiras são expressões desses sete, calculadas uma vez só em k:
--      val_reduzido, val_cancelado_reserva, val_anulado_empenho, val_pago_restos = 0.00
--      val_orcado_atualizado = inicial + suplementado - reduzido
--      val_descongelado = val_disponivel = atualizado - congelado
--      val_reservado_liquido = reservado - cancelado_reserva
--      val_empenhado_liquido = empenhado - anulado_empenho
--    Regras_Coerencia_Despesa (R9.4): (1) a (4) valem pelas expressões acima; (5)
--    0 <= pago <= liquidado <= empenhado líquido e (6) empenhado líquido + reservado líquido
--    <= disponível valem pelos literais (conferido linha a linha, ver totais abaixo).
--
--    Séries (R9.6 e R9.7). Em cada (órgão, ano) o orçado inicial é igual nos meses 6, 9 e 12,
--    o orçado atualizado não decresce e empenhado, liquidado e pago crescem mês a mês, com
--    inicial <= atualizado, empenhado >= liquidado >= pago. Não há regressão entre anos: o
--    orçado atualizado de dezembro soma 5.300.000 em 2024, 5.600.000 em 2025 e 11.310.000 em
--    2026 (seção 6.1).
--
--    Totais dos 2 órgãos (R$) para a verificação pós-aplicação, por ano e mês. As colunas são:
--    orçado inicial / orçado atualizado / congelado / disponível / reservado líquido /
--    empenhado líquido / liquidado / pago.
--      2024 mês  6: 5.000.000 / 5.000.000 /  80.000 / 4.920.000 /  50.000 / 1.300.000 /   980.000 /   800.000
--      2024 mês  9: 5.000.000 / 5.150.000 /  95.000 / 5.055.000 /  57.000 / 2.300.000 / 1.800.000 / 1.550.000
--      2024 mês 12: 5.000.000 / 5.300.000 / 110.000 / 5.190.000 /  65.000 / 3.300.000 / 2.750.000 / 2.400.000
--      2025 mês  6: 5.300.000 / 5.300.000 /  87.000 / 5.213.000 /  53.000 / 1.400.000 / 1.070.000 /   890.000
--      2025 mês  9: 5.300.000 / 5.450.000 / 102.000 / 5.348.000 /  60.000 / 2.450.000 / 1.950.000 / 1.640.000
--      2025 mês 12: 5.300.000 / 5.600.000 / 117.000 / 5.483.000 /  68.000 / 3.600.000 / 2.970.000 / 2.550.000
--
--    Dimensões. Só sk_empresa (empresa '99' do ano) e sk_orgao (órgão do ano, por sigla) são
--    preenchidas; sk_unidade, sk_funcao, sk_subfuncao, sk_programa, sk_projeto_atividade,
--    sk_categoria_despesa, sk_grupo_despesa, sk_modalidade, sk_elemento, sk_fonte_recurso e
--    chave_comum_sof ficam nulas. Há exatamente 1 linha por (ano, mês, órgão), todas no mesmo
--    nível de detalhe, e confirmar_sem_sobreposicao nunca encontra sobreposição. As duas
--    linhas de cada requisição 'despesas' (qtd_registros = 2) têm ordinal_registro 1 (SMFCT)
--    e 2 (FMEACA), porque uq_fso_requisicao_registro (id_requisicao, ordinal_registro) recusaria
--    o padrão 1 na segunda (ajuste A5). trg_fso_validar_ano aceita as chaves do próprio ano
--    (sk_pertence_ao_ano) e valores nulos.
--
--    Chaves, todas por SELECT na chave natural: órgão por ano_exercicio e sigla_orgao; empresa
--    por ano_exercicio e cod_empresa '99'; carga pela origem 'SOF_API'; requisição por
--    cod_endpoint = 'despesas' dentro da carga, com parametros ->> 'anoDotacao' e
--    parametros ->> 'mesDotacao' iguais ao ano e ao mês da linha (R9.3). trg_fso_contexto
--    (validar_contexto_fato('despesas')) exige que a requisição pertença à carga, que a
--    origem do fato seja a da carga ('SOF_API', também exigida por chk_fso_origem) e que o
--    endpoint seja 'despesas'.
--
--    Datas fixas. ano_dotacao e mes_dotacao vêm do VALUES; data_competencia é o dia 1 do mês
--    (chk_fso_competencia) e existe em d_tempo (fk_fso_competencia). extraido_em = 2026-12-01
--    06:12 -03, dentro da janela da carga SOF_API (06:10 a 06:25) e depois do fim das 6
--    requisições 'despesas' (a última termina às 06:11:05). hash_filtros é o hash_parametros da
--    requisição, relido e nunca recalculado (trg_fso_hash_filtros). hash_registro: SHA-512
--    hexadecimal minúsculo (128 caracteres) de 'despesa|ano-mês|sigla'.
--
--    Nas views, vw_despesa_sof_mensal_canonica escolhe uma carga por (ano, mês): só existe a
--    carga SOF_API com status SUCESSO e requisição 'OK'. Não há linha de 2026 (R9.5).
--    NOT NULL sem DEFAULT: id_carga, id_requisicao, ano_dotacao, mes_dotacao,
--    data_competencia, hash_filtros e hash_registro; origem, ordinal e extraido_em têm DEFAULT
--    e entram de forma explícita. sk_fato_despesa_sof é GENERATED ALWAYS e fica de fora.
-- =====================================================================================
INSERT INTO dw_smdhc.f_despesa_sof_snapshot
    (id_carga, id_requisicao, cod_origem_dado, ordinal_registro,
     ano_dotacao, mes_dotacao, data_competencia, extraido_em,
     hash_filtros, hash_registro,
     sk_empresa, sk_orgao,
     val_orcado_inicial, val_suplementado, val_reduzido, val_orcado_atualizado,
     val_congelado, val_descongelado, val_disponivel,
     val_reservado, val_cancelado_reserva, val_reservado_liquido,
     val_empenhado, val_anulado_empenho, val_empenhado_liquido,
     val_liquidado, val_pago_exercicio, val_pago_restos)
SELECT ca.id_carga,
       rq.id_requisicao,
       'SOF_API',
       CASE v.sigla_orgao WHEN 'SMFCT' THEN 1 ELSE 2 END,   -- uq_fso_requisicao_registro (A5)
       v.ano, v.mes, make_date(v.ano, v.mes, 1),
       TIMESTAMPTZ '2026-12-01 06:12:00-03',
       rq.hash_parametros,                                  -- hash_filtros relido da requisição
       encode(sha512(convert_to('despesa|' || v.ano || '-' || lpad(v.mes::TEXT, 2, '0')
                                || '|' || v.sigla_orgao, 'UTF8')), 'hex'),
       em.sk_empresa, o.sk_orgao,
       v.orcado_inicial,
       v.suplementado,
       z.reduzido,
       k.orcado_atualizado,                                 -- inicial + suplementado - reduzido
       v.congelado,
       k.orcado_atualizado - v.congelado,                   -- val_descongelado
       k.orcado_atualizado - v.congelado,                   -- val_disponivel
       v.reservado,
       z.cancelado_reserva,
       v.reservado - z.cancelado_reserva,                   -- val_reservado_liquido
       v.empenhado,
       z.anulado_empenho,
       v.empenhado - z.anulado_empenho,                     -- val_empenhado_liquido
       v.liquidado,
       v.pago,
       z.pago_restos
FROM (VALUES
    -- órgão, ano, mês, orçado inicial, suplementado (atualizado - inicial), congelado, reservado,
    --   empenhado, liquidado, pago
    ('SMFCT',  2024,  6, 3000000.00,       0.00, 50000.00, 30000.00,  800000.00,  600000.00,  500000.00),
    ('SMFCT',  2024,  9, 3000000.00,  100000.00, 60000.00, 35000.00, 1400000.00, 1100000.00,  950000.00),
    ('SMFCT',  2024, 12, 3000000.00,  200000.00, 70000.00, 40000.00, 2000000.00, 1700000.00, 1500000.00),
    ('FMEACA', 2024,  6, 2000000.00,       0.00, 30000.00, 20000.00,  500000.00,  380000.00,  300000.00),
    ('FMEACA', 2024,  9, 2000000.00,   50000.00, 35000.00, 22000.00,  900000.00,  700000.00,  600000.00),
    ('FMEACA', 2024, 12, 2000000.00,  100000.00, 40000.00, 25000.00, 1300000.00, 1050000.00,  900000.00),
    ('SMFCT',  2025,  6, 3200000.00,       0.00, 55000.00, 32000.00,  850000.00,  650000.00,  550000.00),
    ('SMFCT',  2025,  9, 3200000.00,  100000.00, 65000.00, 37000.00, 1500000.00, 1200000.00, 1000000.00),
    ('SMFCT',  2025, 12, 3200000.00,  200000.00, 75000.00, 42000.00, 2200000.00, 1850000.00, 1600000.00),
    ('FMEACA', 2025,  6, 2100000.00,       0.00, 32000.00, 21000.00,  550000.00,  420000.00,  340000.00),
    ('FMEACA', 2025,  9, 2100000.00,   50000.00, 37000.00, 23000.00,  950000.00,  750000.00,  640000.00),
    ('FMEACA', 2025, 12, 2100000.00,  100000.00, 42000.00, 26000.00, 1400000.00, 1120000.00,  950000.00)
) AS v (sigla_orgao, ano, mes, orcado_inicial, suplementado, congelado, reservado,
        empenhado, liquidado, pago)
CROSS JOIN LATERAL (
    SELECT 0.00::NUMERIC(18,2) AS reduzido,
           0.00::NUMERIC(18,2) AS cancelado_reserva,
           0.00::NUMERIC(18,2) AS anulado_empenho,
           0.00::NUMERIC(18,2) AS pago_restos
) AS z
CROSS JOIN LATERAL (
    SELECT v.orcado_inicial + v.suplementado - z.reduzido AS orcado_atualizado
) AS k
JOIN dw_smdhc.d_empresa AS em
  ON em.ano_exercicio = v.ano
 AND em.cod_empresa = '99'
JOIN dw_smdhc.d_orgao AS o
  ON o.ano_exercicio = v.ano
 AND o.sigla_orgao = v.sigla_orgao
JOIN dw_smdhc.controle_carga AS ca
  ON ca.cod_origem_dado = 'SOF_API'
JOIN dw_smdhc.etl_requisicao AS rq
  ON rq.id_carga = ca.id_carga
 AND rq.cod_endpoint = 'despesas'
 AND rq.parametros ->> 'anoDotacao' = v.ano::TEXT
 AND rq.parametros ->> 'mesDotacao' = v.mes::TEXT
ORDER BY v.ano, v.mes, v.sigla_orgao DESC;

-- =====================================================================================
-- 7. PROCESSOS SEI, EMPENHOS E AMOSTRA DE 2026
--    7.1 d_empenho: 90 empenhos de 30 Processo_SEI, gerados de uma tabela de especificação.
--
--    Fonte de verdade. A CTE especificacao_processos (30 linhas, uma por Processo_SEI) é a
--    única coisa escrita à mão que define processos e quantidades. Tudo o mais é calculado:
--      cod_processo = '6074' || ano_sei || numero_sei (8 dígitos, escritos na especificação),
--      16 dígitos sem pontuação, nunca a sentinela 000000000000. Exemplo: 6074 + 2026 +
--      00019360 = 6074202600019360, que as telas exibem como 6074.2026/0001936-0.
--      Cada processo tem qtd_2024, qtd_2025 e qtd_2026 empenhos; generate_series(1, qtd)
--      expande em um empenho por ordinal (qtd 0 não gera linha).
--    Processos (R12.3 a R12.6):
--      1 a 7   os 7 Processos_Exemplo (Turing 1936, Ada 1843, Shannon 1948, Hamilton/Apollo
--              1969, Kant 1781, Arendt 1951, Ritchie 1972), só em 2026, 3 empenhos cada.
--      8 a 10  multianuais: o 8 em 2024 e 2026, o 9 em 2025 e 2026 e o 10 em 2024, 2025 e 2026,
--              2 empenhos por exercício. O ano do número SEI (posições 5 a 8) é o do menor
--              exercício do processo (R12.5).
--      11 a 30 preenchimento, um exercício cada: 11 a 16 em 2024, 17 a 22 em 2025 e 23 a 30 em
--              2026, com números 0002004 a 0002023 e dígito final 0. Têm 3 empenhos, exceto os
--              processos 15, 16, 21, 22 e 30, com 2.
--    Total por exercício: 2024 = 20, 2025 = 20, 2026 = 50 (90 no total, 30 processos). São
--    exatamente a alocação de referência que a seção 5 gravou em qtd_registros da requisição
--    'empenhos' (20, 20 e 50), então nenhum UPDATE de qtd_registros é necessário.
--
--    cod_empenho. Sequencial por exercício, na ordem (seq do processo, ordinal), de 1 até o
--    total do ano (row_number sobre ano_empenho). Em 2026 os processos 1, 2 e 3 ficam com os
--    empenhos 1 a 3, 4 a 6 e 7 a 9, e o processo 29 (Folha) com 46 a 48. nk_empenho =
--    ano || '-99-' || cod_empenho com 6 dígitos (único, e uq_empenho_natural fica satisfeito
--    por (ano, empresa do ano, cod_empenho)).
--
--    data_emissao. Fixa, calculada da data-base do exercício mais (cod_empenho - 1) * passo:
--    2024 = 2024-01-08 + 17 dias por empenho (última em 2024-11-26), 2025 = 2025-01-07 + 17
--    (última em 2025-11-26) e 2026 = 2026-01-05 + 6 (última em 2026-10-26). Todas dentro do
--    ano e antes do fim do mês da competência do fato (2024-12-31, 2025-12-31 e 2026-11-30).
--
--    objeto (R12.7, R12.8, R11.6). 'Despesa com <serviço do elemento> referente ao processo
--    <SEI pontuado> — <figura>: <termo> (parcela N de M).' Em português, o número SEI só no
--    formato pontuado (no máximo 7 dígitos seguidos) e nenhum CPF. Cada empenho cita a figura
--    e o termo do próprio processo, então cada Processo_Exemplo tem objeto com a figura e o termo
--    da tabela de exemplos. Os 9 Conceitos_Exemplo aparecem: Problema da Parada (1, 15),
--    Máquina Analítica (2, 16), Teoria da Informação (3, 17), Imperativo Categórico (5, 22),
--    Esfera Pública (6, 14, 23, 28), Caminho Mínimo (8, 19), Projeto Mariposa 1947 (9, 21),
--    Substituição de Liskov (10, 20, 24) e Estoicismo (13, 25, 29). O serviço vem do elemento
--    de despesa do processo (cod_elemento da especificação, igual ao elemento dos empenhos).
--
--    Colunas. Só entram nk_empenho, ano_empenho, sk_empresa, cod_empenho, data_emissao,
--    cod_processo e objeto. NOT NULL sem DEFAULT: nk_empenho, ano_empenho e cod_empenho;
--    sk_empresa (DEFAULT -1) é a empresa '99' do próprio ano (trg_empenho_validar_ano exige
--    empresa do mesmo exercício). Ficam nulas, de propósito: cod_idt_empenho_sof,
--    id_carga_primeira e id_carga_ultima (R15), situacao (as telas a calculam por
--    situacao_empenho, a coluna da view é sempre nula na base real), dotacao_formatada* (a
--    view usa cod_dotacao_formatado da dotação do fato) e as demais colunas opcionais.
--    sk_empenho é identity BY DEFAULT e fica de fora. O membro -1 vem da seção 3.
--
--    ESPECIFICAÇÃO QUE A SEÇÃO 7.2 CONSOME (f_empenho_snapshot_mensal), 1 linha por empenho,
--    ligada a d_empenho por (ano_empenho, cod_empenho) e à empresa '99' do ano.
--      dotação = nk_dotacao (grupo-órgão-PA-elemento) do próprio ano; o órgão, a unidade, a
--                função, a subfunção, o programa, o PA e a fonte do fato saem dela. O elemento
--                do fato (coluna el) é a natureza de despesa do ano com esse cod_elemento.
--      cred    = # da linha de d_credor (seção 4.3). #1 Folha, #2 e #3 os Credor_PF (txt_tipo_
--                natureza 'F', razão social 'Pessoa Física Demonstração Um' e 'Dois') e #4 a
--                #21 os Credor_PJ. CNPJ de cada #:
--                #1=99000019000103  #4=99000001000101  #5=99000002000148  #6=99000003000192
--                #7=99000004000137  #8=99000005000181  #9=99000006000126  #10=99000007000170
--                #11=99000008000115  #12=99000009000160  #13=99000010000194  #14=99000011000139
--                #15=99000012000183  #16=99000013000128  #17=99000014000172  #18=99000015000117
--                #19=99000016000161  #20=99000017000106  #21=99000018000150
--      total, anul, liq, pago = val_total_empenhado, val_anulado_empenho, liquidado total e
--                pago total (restos nulos). val_empenhado_liquido = total - anul. Em todos,
--                0 <= anul <= total, pago <= liq <= total - anul (R12.9).
--      sit     = situacao_empenho esperada (anulado, empenhado, liquidado, pago_parcial, pago).
--      Política e coordenação do fato: sk_politica e sk_coordenacao diferentes de -1, a
--      critério da 7.2 (por exemplo, as da dotação em 2026). sk_emenda = -1.
--      Competência do fato: 12/2024, 12/2025 e 11/2026, requisição 'empenhos' do ano e mês.
--    Os 5 empenhos modelo (design 3.6) são os de 2026 cod 1 (pago_parcial, 20.000 / 15.000 /
--    6.000), 2 (pago), 3 (empenhado), 4 (liquidado, 20.000 / 8.000 / 0) e 5 (anulado, 10.000
--    anulados). Liquidações (seção 5): cod_empenho 1, 2, 4, 7 e 8 de 2026 têm liq maior que
--    zero (15.000, 20.000, 8.000, 30.000 e 22.500) e a 7.3 divide cada uma em 2, 1, 2, 1 e 2
--    linhas, sem passar do liq do empenho. Os processos 1, 2 e 3 recebem contratos (8.1).
--    Para a seção 8.1: o processo 29 é o da Folha (credor #1) e não deve receber contrato.
--    Credor_PF (#2 e #3) só aparecem nos processos 5 e 6, que também têm credor Credor_PJ.
--
--    Emendas (R12.15, R20): 6 empenhos de 2026 nas 4 Dotacao_Emenda (cod 2 e 22 em 9101,
--    cod 4 em 9104, cod 8 e 34 em 9103 e cod 15 em 9102). Nenhum empenho de 2024 ou 2025 é de
--    emenda. Folha (R12.12): cod 46, 47 e 48 de 2026, do credor #1, nas 3 dotações de Folha,
--    com elementos 11, 11 e 13. 2024 e 2025 só têm dotações de Atividade, e a 7.2 distribui
--    os empenhos delas: cod ímpar na dotação da SMFCT e cod par na da FMEACA.
--
--    Conferências da especificação (feitas na elaboração, a autoverificação as repete):
--      - 2026: soma por dotação de empenhado líquido / liquidado / pago, e teto da dotação (R12.16):
--          ATIVIDADE-SMFCT-5101-39       72.000 /    67.000 /    58.000   teto   180.000 /   140.000 /   100.000
--          ATIVIDADE-SMFCT-5102-14       49.500 /    49.500 /    49.500   teto   150.000 /   120.000 /    90.000
--          ATIVIDADE-SMFCT-5103-30      132.500 /   122.125 /   107.600   teto   220.000 /   180.000 /   150.000
--          ATIVIDADE-SMFCT-5104-33       49.500 /    49.500 /    49.500   teto   120.000 /    90.000 /    70.000
--          ATIVIDADE-SMFCT-5105-36      117.500 /   117.500 /   117.500   teto   200.000 /   160.000 /   120.000
--          ATIVIDADE-SMFCT-5106-51       79.000 /    79.000 /    79.000   teto   170.000 /   130.000 /   100.000
--          ATIVIDADE-SMFCT-5107-52      117.500 /    63.875 /    54.600   teto   190.000 /   150.000 /   110.000
--          ATIVIDADE-FMEACA-5108-39      68.500 /    45.500 /    41.300   teto   160.000 /   130.000 /   100.000
--          ATIVIDADE-FMEACA-5109-14     110.000 /    73.000 /    63.200   teto   180.000 /   140.000 /   110.000
--          ATIVIDADE-FMEACA-5110-30      38.000 /    28.500 /    15.200   teto   140.000 /   110.000 /    80.000
--          ATIVIDADE-FMEACA-5111-33      94.000 /    84.000 /    70.000   teto   210.000 /   170.000 /   130.000
--          ATIVIDADE-FMEACA-5112-36      90.000 /    90.000 /    90.000   teto   170.000 /   135.000 /   100.000
--          ATIVIDADE-FMEACA-5113-51     140.500 /    61.350 /    14.000   teto   150.000 /   115.000 /    85.000
--          FOLHA-SMFCT-5114-11           60.000 /    60.000 /    60.000   teto 2.000.000 / 2.000.000 / 1.900.000
--          FOLHA-FMEACA-5114-11          55.000 /    55.000 /    55.000   teto 1.500.000 / 1.500.000 / 1.450.000
--          FOLHA-FMEACA-5114-13          50.000 /    50.000 /    50.000   teto 1.000.000 / 1.000.000 /   950.000
--          EMENDA-SMFCT-9101-39          52.000 /    52.000 /    52.000   teto   150.000 /   120.000 /    90.000
--          EMENDA-SMFCT-9102-36          25.000 /    15.000 /         0   teto   100.000 /    80.000 /    60.000
--          EMENDA-FMEACA-9103-33         54.000 /    46.500 /    36.000   teto   130.000 /   100.000 /    75.000
--          EMENDA-FMEACA-9104-39         20.000 /     8.000 /         0   teto    90.000 /    70.000 /    50.000
--      - Totais por exercício (empenhado líquido / liquidado / pago, em R$):
--          2024 = 529.000,00 / 418.325,00 / 314.400,00
--          2025 = 572.000,00 / 476.225,00 / 400.800,00
--          2026 = 1.474.500,00 / 1.217.350,00 / 1.062.400,00
--      - 2024: 20 empenhos, 18 credores (o grupo dos 2 Credor_PF conta 1), 15 deles com empenhado,
--        liquidado e pago maiores que zero (R19.4) e 7 elementos: 14, 30, 33, 36, 39, 51, 52.
--      - 2025: 20 empenhos, 18 credores (o grupo dos 2 Credor_PF conta 1), 15 deles com empenhado,
--        liquidado e pago maiores que zero (R19.4) e 7 elementos: 14, 30, 33, 36, 39, 51, 52.
--      - 2026: 50 empenhos, 20 credores (o grupo dos 2 Credor_PF conta 1), 20 deles com empenhado,
--        liquidado e pago maiores que zero (R19.4) e 9 elementos: 11, 13, 14, 30, 33, 36, 39, 51, 52
--        (o 13 é só do cod 48, da folha).
--      - 2026: o grupo dos 2 Credor_PF (185.000 empenhado) e o Credor_Folha (#1, 165.000) ficam em 1º e 2º
--        por empenhado, entre os 10 maiores (R22.6). Os 18 Credor_PJ têm empenho em cada exercício e os 2
--        Credor_PF têm 2 empenhos cada (R12.11). Situações dos 90 empenhos: 53 pago, 21 pago_parcial, 8
--        liquidado, 7 empenhado e 1 anulado (R12.10).
--
--      ano cod seq  dotação                    el cred      total       anul        liq       pago  sit
--      2024   1   8  ATIVIDADE-SMFCT-5201-39    39 #4    12.000,00       0,00  12.000,00  12.000,00  pago
--      2024   2   8  ATIVIDADE-FMEACA-5202-30   39 #5     9.500,00       0,00   9.500,00   9.500,00  pago
--      2024   3  10  ATIVIDADE-SMFCT-5201-39    51 #6    52.000,00       0,00  39.000,00  20.800,00  pago_parcial
--      2024   4  10  ATIVIDADE-FMEACA-5202-30   51 #7    24.000,00       0,00  24.000,00  24.000,00  pago
--      2024   5  11  ATIVIDADE-SMFCT-5201-39    14 #8    26.500,00       0,00  15.900,00       0,00  liquidado
--      2024   6  11  ATIVIDADE-FMEACA-5202-30   14 #9    18.500,00       0,00  18.500,00  18.500,00  pago
--      2024   7  11  ATIVIDADE-SMFCT-5201-39    14 #10   47.000,00       0,00  35.250,00  18.800,00  pago_parcial
--      2024   8  12  ATIVIDADE-FMEACA-5202-30   30 #11   21.000,00       0,00  21.000,00  21.000,00  pago
--      2024   9  12  ATIVIDADE-SMFCT-5201-39    30 #12   38.000,00       0,00       0,00       0,00  empenhado
--      2024  10  12  ATIVIDADE-FMEACA-5202-30   30 #13   11.000,00       0,00  11.000,00  11.000,00  pago
--      2024  11  13  ATIVIDADE-SMFCT-5201-39    33 #14   25.000,00       0,00  18.750,00  10.000,00  pago_parcial
--      2024  12  13  ATIVIDADE-FMEACA-5202-30   33 #15   15.500,00       0,00  15.500,00  15.500,00  pago
--      2024  13  13  ATIVIDADE-SMFCT-5201-39    33 #16    8.500,00       0,00   8.500,00   8.500,00  pago
--      2024  14  14  ATIVIDADE-FMEACA-5202-30   36 #17   14.500,00       0,00  14.500,00  14.500,00  pago
--      2024  15  14  ATIVIDADE-SMFCT-5201-39    36 #18   49.500,00       0,00  37.125,00  19.800,00  pago_parcial
--      2024  16  14  ATIVIDADE-FMEACA-5202-30   36 #19   32.000,00       0,00  32.000,00  32.000,00  pago
--      2024  17  15  ATIVIDADE-SMFCT-5201-39    52 #20   28.000,00       0,00  16.800,00       0,00  liquidado
--      2024  18  15  ATIVIDADE-FMEACA-5202-30   52 #21   44.000,00       0,00  44.000,00  44.000,00  pago
--      2024  19  16  ATIVIDADE-SMFCT-5201-39    39 #4    30.000,00       0,00  22.500,00  12.000,00  pago_parcial
--      2024  20  16  ATIVIDADE-FMEACA-5202-30   39 #5    22.500,00       0,00  22.500,00  22.500,00  pago
--      2025   1   9  ATIVIDADE-SMFCT-5301-39    33 #10   32.000,00       0,00  19.200,00       0,00  liquidado
--      2025   2   9  ATIVIDADE-FMEACA-5302-30   33 #11   28.000,00       0,00  28.000,00  28.000,00  pago
--      2025   3  10  ATIVIDADE-SMFCT-5301-39    51 #12   44.000,00       0,00  33.000,00  17.600,00  pago_parcial
--      2025   4  10  ATIVIDADE-FMEACA-5302-30   51 #13   30.000,00       0,00  30.000,00  30.000,00  pago
--      2025   5  17  ATIVIDADE-SMFCT-5301-39    39 #14   22.500,00       0,00       0,00       0,00  empenhado
--      2025   6  17  ATIVIDADE-FMEACA-5302-30   39 #15   41.500,00       0,00  41.500,00  41.500,00  pago
--      2025   7  17  ATIVIDADE-SMFCT-5301-39    39 #16   36.500,00       0,00  27.375,00  14.600,00  pago_parcial
--      2025   8  18  ATIVIDADE-FMEACA-5302-30   14 #17   33.500,00       0,00  33.500,00  33.500,00  pago
--      2025   9  18  ATIVIDADE-SMFCT-5301-39    14 #18   19.500,00       0,00  19.500,00  19.500,00  pago
--      2025  10  18  ATIVIDADE-FMEACA-5302-30   14 #19   12.000,00       0,00  12.000,00  12.000,00  pago
--      2025  11  19  ATIVIDADE-SMFCT-5301-39    30 #20    9.500,00       0,00   7.125,00   3.800,00  pago_parcial
--      2025  12  19  ATIVIDADE-FMEACA-5302-30   30 #21   52.000,00       0,00  52.000,00  52.000,00  pago
--      2025  13  19  ATIVIDADE-SMFCT-5301-39    30 #4    24.000,00       0,00  14.400,00       0,00  liquidado
--      2025  14  20  ATIVIDADE-FMEACA-5302-30   36 #5    26.500,00       0,00  26.500,00  26.500,00  pago
--      2025  15  20  ATIVIDADE-SMFCT-5301-39    36 #6    18.500,00       0,00  13.875,00   7.400,00  pago_parcial
--      2025  16  20  ATIVIDADE-FMEACA-5302-30   36 #7    47.000,00       0,00  47.000,00  47.000,00  pago
--      2025  17  21  ATIVIDADE-SMFCT-5301-39    52 #8    21.000,00       0,00       0,00       0,00  empenhado
--      2025  18  21  ATIVIDADE-FMEACA-5302-30   52 #9    38.000,00       0,00  38.000,00  38.000,00  pago
--      2025  19  22  ATIVIDADE-SMFCT-5301-39    39 #10   11.000,00       0,00   8.250,00   4.400,00  pago_parcial
--      2025  20  22  ATIVIDADE-FMEACA-5302-30   39 #11   25.000,00       0,00  25.000,00  25.000,00  pago
--      2026   1   1  ATIVIDADE-SMFCT-5101-39    39 #16   20.000,00       0,00  15.000,00   6.000,00  pago_parcial
--      2026   2   1  EMENDA-SMFCT-9101-39       39 #17   20.000,00       0,00  20.000,00  20.000,00  pago
--      2026   3   1  ATIVIDADE-FMEACA-5108-39   39 #18   20.000,00       0,00       0,00       0,00  empenhado
--      2026   4   2  EMENDA-FMEACA-9104-39      39 #19   20.000,00       0,00   8.000,00       0,00  liquidado
--      2026   5   2  ATIVIDADE-FMEACA-5108-39   39 #20   10.000,00  10.000,00       0,00       0,00  anulado
--      2026   6   2  ATIVIDADE-FMEACA-5108-39   39 #21   21.000,00       0,00  21.000,00  21.000,00  pago
--      2026   7   3  ATIVIDADE-FMEACA-5111-33   33 #4    30.000,00       0,00  30.000,00  30.000,00  pago
--      2026   8   3  EMENDA-FMEACA-9103-33      33 #5    30.000,00       0,00  22.500,00  12.000,00  pago_parcial
--      2026   9   3  ATIVIDADE-FMEACA-5111-33   33 #6    28.000,00       0,00  21.000,00  11.200,00  pago_parcial
--      2026  10   4  ATIVIDADE-FMEACA-5109-14   14 #7    24.000,00       0,00  24.000,00  24.000,00  pago
--      2026  11   4  ATIVIDADE-SMFCT-5102-14    14 #8    49.500,00       0,00  49.500,00  49.500,00  pago
--      2026  12   4  ATIVIDADE-FMEACA-5109-14   14 #9     9.500,00       0,00   9.500,00   9.500,00  pago
--      2026  13   5  ATIVIDADE-SMFCT-5105-36    36 #2    45.000,00       0,00  45.000,00  45.000,00  pago
--      2026  14   5  ATIVIDADE-SMFCT-5105-36    36 #3    50.000,00       0,00  50.000,00  50.000,00  pago
--      2026  15   5  EMENDA-SMFCT-9102-36       36 #10   25.000,00       0,00  15.000,00       0,00  liquidado
--      2026  16   6  ATIVIDADE-FMEACA-5112-36   36 #2    42.000,00       0,00  42.000,00  42.000,00  pago
--      2026  17   6  ATIVIDADE-FMEACA-5112-36   36 #3    48.000,00       0,00  48.000,00  48.000,00  pago
--      2026  18   6  ATIVIDADE-SMFCT-5105-36    36 #11   22.500,00       0,00  22.500,00  22.500,00  pago
--      2026  19   7  ATIVIDADE-SMFCT-5107-52    52 #12   47.000,00       0,00       0,00       0,00  empenhado
--      2026  20   7  ATIVIDADE-SMFCT-5107-52    52 #13   44.000,00       0,00  44.000,00  44.000,00  pago
--      2026  21   7  ATIVIDADE-SMFCT-5107-52    52 #14   26.500,00       0,00  19.875,00  10.600,00  pago_parcial
--      2026  22   8  EMENDA-SMFCT-9101-39       39 #15   32.000,00       0,00  32.000,00  32.000,00  pago
--      2026  23   8  ATIVIDADE-SMFCT-5101-39    39 #16   52.000,00       0,00  52.000,00  52.000,00  pago
--      2026  24   9  ATIVIDADE-FMEACA-5111-33   33 #17   14.500,00       0,00  14.500,00  14.500,00  pago
--      2026  25   9  ATIVIDADE-FMEACA-5111-33   33 #18   12.000,00       0,00   9.000,00   4.800,00  pago_parcial
--      2026  26  10  ATIVIDADE-SMFCT-5106-51    51 #19   15.500,00       0,00  15.500,00  15.500,00  pago
--      2026  27  10  ATIVIDADE-FMEACA-5113-51   51 #20   33.500,00       0,00  20.100,00       0,00  liquidado
--      2026  28  23  ATIVIDADE-SMFCT-5103-30    30 #21   11.000,00       0,00  11.000,00  11.000,00  pago
--      2026  29  23  ATIVIDADE-SMFCT-5103-30    30 #4    41.500,00       0,00  31.125,00  16.600,00  pago_parcial
--      2026  30  23  ATIVIDADE-SMFCT-5103-30    30 #5    21.000,00       0,00  21.000,00  21.000,00  pago
--      2026  31  24  ATIVIDADE-FMEACA-5109-14   14 #6    30.000,00       0,00       0,00       0,00  empenhado
--      2026  32  24  ATIVIDADE-FMEACA-5109-14   14 #7    18.500,00       0,00  18.500,00  18.500,00  pago
--      2026  33  24  ATIVIDADE-FMEACA-5109-14   14 #8    28.000,00       0,00  21.000,00  11.200,00  pago_parcial
--      2026  34  25  EMENDA-FMEACA-9103-33      33 #9    24.000,00       0,00  24.000,00  24.000,00  pago
--      2026  35  25  ATIVIDADE-SMFCT-5104-33    33 #10   49.500,00       0,00  49.500,00  49.500,00  pago
--      2026  36  25  ATIVIDADE-FMEACA-5111-33   33 #11    9.500,00       0,00   9.500,00   9.500,00  pago
--      2026  37  26  ATIVIDADE-FMEACA-5113-51   51 #12    8.500,00       0,00   6.375,00   3.400,00  pago_parcial
--      2026  38  26  ATIVIDADE-SMFCT-5106-51    51 #13   19.500,00       0,00  19.500,00  19.500,00  pago
--      2026  39  26  ATIVIDADE-FMEACA-5113-51   51 #14   25.000,00       0,00  15.000,00       0,00  liquidado
--      2026  40  27  ATIVIDADE-SMFCT-5103-30    30 #15   36.500,00       0,00  36.500,00  36.500,00  pago
--      2026  41  27  ATIVIDADE-FMEACA-5110-30   30 #16   38.000,00       0,00  28.500,00  15.200,00  pago_parcial
--      2026  42  27  ATIVIDADE-SMFCT-5103-30    30 #17   22.500,00       0,00  22.500,00  22.500,00  pago
--      2026  43  28  ATIVIDADE-FMEACA-5113-51   51 #18   47.000,00       0,00       0,00       0,00  empenhado
--      2026  44  28  ATIVIDADE-SMFCT-5106-51    51 #19   44.000,00       0,00  44.000,00  44.000,00  pago
--      2026  45  28  ATIVIDADE-FMEACA-5113-51   51 #20   26.500,00       0,00  19.875,00  10.600,00  pago_parcial
--      2026  46  29  FOLHA-SMFCT-5114-11        11 #1    60.000,00       0,00  60.000,00  60.000,00  pago
--      2026  47  29  FOLHA-FMEACA-5114-11       11 #1    55.000,00       0,00  55.000,00  55.000,00  pago
--      2026  48  29  FOLHA-FMEACA-5114-13       13 #1    50.000,00       0,00  50.000,00  50.000,00  pago
--      2026  49  30  ATIVIDADE-FMEACA-5108-39   39 #21   12.000,00       0,00   9.000,00   4.800,00  pago_parcial
--      2026  50  30  ATIVIDADE-FMEACA-5108-39   39 #4    15.500,00       0,00  15.500,00  15.500,00  pago
-- =====================================================================================
INSERT INTO dw_smdhc.d_empenho
    (nk_empenho, ano_empenho, sk_empresa, cod_empenho, data_emissao, cod_processo, objeto)
WITH especificacao_processos
         (seq, ano_sei, numero_sei, qtd_2024, qtd_2025, qtd_2026, figura, termo, cod_elemento) AS (
    VALUES
        -- seq, ano do SEI, número de 8 dígitos, empenhos em 2024, 2025 e 2026, figura, termo, elemento
        -- 1 a 7: Processos_Exemplo (só 2026), 8 a 10: multianuais, 11 a 30: preenchimento
        ( 1, 2026, '00019360', 0, 0, 3, 'Turing', 'Problema da Parada', '39'),
        ( 2, 2026, '00018431', 0, 0, 3, 'Ada Lovelace', 'Máquina Analítica', '39'),
        ( 3, 2026, '00019488', 0, 0, 3, 'Claude Shannon', 'Teoria da Informação', '33'),
        ( 4, 2026, '00019699', 0, 0, 3, 'Margaret Hamilton', 'Apollo', '14'),
        ( 5, 2026, '00017810', 0, 0, 3, 'Kant', 'Imperativo Categórico', '36'),
        ( 6, 2026, '00019512', 0, 0, 3, 'Hannah Arendt', 'Esfera Pública', '36'),
        ( 7, 2026, '00019720', 0, 0, 3, 'Dennis Ritchie', 'linguagem C', '52'),
        ( 8, 2024, '00020011', 2, 0, 2, 'Grace Hopper', 'Caminho Mínimo', '39'),
        ( 9, 2025, '00020022', 0, 2, 2, 'Edsger Dijkstra', 'Projeto Mariposa 1947', '33'),
        (10, 2024, '00020033', 2, 2, 2, 'Barbara Liskov', 'Substituição de Liskov', '51'),
        (11, 2024, '00020040', 3, 0, 0, 'Aristóteles', 'Lógica Aplicada', '14'),
        (12, 2024, '00020050', 3, 0, 0, 'Hipátia', 'Observatório de Dados', '30'),
        (13, 2024, '00020060', 3, 0, 0, 'Spinoza', 'Estoicismo', '33'),
        (14, 2024, '00020070', 3, 0, 0, 'Simone de Beauvoir', 'Esfera Pública', '36'),
        (15, 2024, '00020080', 2, 0, 0, 'Turing', 'Problema da Parada', '52'),
        (16, 2024, '00020090', 2, 0, 0, 'Ada Lovelace', 'Máquina Analítica', '39'),
        (17, 2025, '00020100', 0, 3, 0, 'Claude Shannon', 'Teoria da Informação', '39'),
        (18, 2025, '00020110', 0, 3, 0, 'Margaret Hamilton', 'Apollo', '14'),
        (19, 2025, '00020120', 0, 3, 0, 'Edsger Dijkstra', 'Caminho Mínimo', '30'),
        (20, 2025, '00020130', 0, 3, 0, 'Barbara Liskov', 'Substituição de Liskov', '36'),
        (21, 2025, '00020140', 0, 2, 0, 'Grace Hopper', 'Projeto Mariposa 1947', '52'),
        (22, 2025, '00020150', 0, 2, 0, 'Kant', 'Imperativo Categórico', '39'),
        (23, 2026, '00020160', 0, 0, 3, 'Hannah Arendt', 'Esfera Pública', '30'),
        (24, 2026, '00020170', 0, 0, 3, 'Barbara Liskov', 'Substituição de Liskov', '14'),
        (25, 2026, '00020180', 0, 0, 3, 'Spinoza', 'Estoicismo', '33'),
        (26, 2026, '00020190', 0, 0, 3, 'Aristóteles', 'Lógica Aplicada', '51'),
        (27, 2026, '00020200', 0, 0, 3, 'Hipátia', 'Observatório de Dados', '30'),
        (28, 2026, '00020210', 0, 0, 3, 'Simone de Beauvoir', 'Esfera Pública', '51'),
        (29, 2026, '00020220', 0, 0, 3, 'Spinoza', 'Estoicismo', '11'),
        (30, 2026, '00020230', 0, 0, 2, 'Dennis Ritchie', 'linguagem C', '39')
),
servicos (cod_elemento, servico) AS (
    VALUES
        ('11', 'folha de pagamento de servidores'),
        ('14', 'diárias de equipe técnica em atividades de campo'),
        ('30', 'material de consumo para oficinas e laboratórios'),
        ('33', 'passagens e deslocamentos para eventos acadêmicos'),
        ('36', 'serviços de apoio técnico e instrutoria'),
        ('39', 'serviços técnicos especializados de terceiros'),
        ('51', 'obras e instalações de espaços de convivência'),
        ('52', 'equipamentos e material permanente')
),
calendario (ano_empenho, data_base, passo_dias) AS (
    VALUES
        (2024, DATE '2024-01-08', 17),
        (2025, DATE '2025-01-07', 17),
        (2026, DATE '2026-01-05',  6)
),
empenhos_expandidos AS (
    SELECT p.seq,
           a.ano_empenho,
           g.ordinal,
           a.qtd,
           '6074' || lpad(p.ano_sei::TEXT, 4, '0') || p.numero_sei AS cod_processo,
           p.figura,
           p.termo,
           p.cod_elemento,
           row_number() OVER (PARTITION BY a.ano_empenho ORDER BY p.seq, g.ordinal) AS cod_empenho
    FROM especificacao_processos AS p
    CROSS JOIN LATERAL (VALUES (2024, p.qtd_2024), (2025, p.qtd_2025), (2026, p.qtd_2026))
                       AS a (ano_empenho, qtd)
    CROSS JOIN LATERAL generate_series(1, a.qtd) AS g (ordinal)
)
SELECT x.ano_empenho || '-99-' || lpad(x.cod_empenho::TEXT, 6, '0'),
       x.ano_empenho,
       em.sk_empresa,
       x.cod_empenho,
       cal.data_base + ((x.cod_empenho - 1) * cal.passo_dias)::INT,
       x.cod_processo,
       'Despesa com ' || sv.servico || ' referente ao processo '
           || substr(x.cod_processo, 1, 4) || '.' || substr(x.cod_processo, 5, 4) || '/'
           || substr(x.cod_processo, 9, 7) || '-' || substr(x.cod_processo, 16, 1)
           || ' — ' || x.figura || ': ' || x.termo
           || ' (parcela ' || x.ordinal || ' de ' || x.qtd || ').'
FROM empenhos_expandidos AS x
JOIN servicos AS sv
  ON sv.cod_elemento = x.cod_elemento
JOIN calendario AS cal
  ON cal.ano_empenho = x.ano_empenho
JOIN dw_smdhc.d_empresa AS em
  ON em.ano_exercicio = x.ano_empenho
 AND em.cod_empresa = '99'
ORDER BY x.ano_empenho, x.cod_empenho;

-- =====================================================================================
--    7.2 f_empenho_snapshot_mensal: 90 linhas, 1 por empenho de d_empenho.
--
--    Fonte de verdade. O VALUES `v` abaixo é a tabela por empenho da seção 7.1 (ano, cod_empenho,
--    nk_dotacao, elemento, credor #, total, anulado, liquidado, pago) e só tem literais
--    financeiros nessas 4 colunas. Tudo o mais é derivado por expressão ou por JOIN:
--      val_empenhado_liquido = total - anulado, val_a_liquidar = líquido - liquidado,
--      val_a_pagar = liquidado - pago; restos (val_liquidado_restos e val_pago_restos) ficam
--      nulos, e as telas os tratam como zero (liquidado_da_linha e pago_da_linha).
--    Os 5 estados de situacao_empenho saem dos valores (a coluna da view é sempre nula):
--      anulado = 1 (2026, cod 5), empenhado = 7, liquidado = 8, pago_parcial = 21, pago = 53.
--
--    Credor: o # da tabela (1 = Credor_Folha, 2 e 3 = Credor_PF, 4 a 21 = Credor_PJ) vira o
--    documento (num_cpf_cnpj) em `credores_spec` e é resolvido em d_credor pela versão ativa.
--    Dotação: nk_dotacao do próprio exercício (d_dotacao.ano_exercicio = ano do empenho). Órgão,
--    unidade, função, subfunção, programa, PA e fonte do fato saem da dotação; o PA 91xx dos
--    empenhos de emenda sai dela e é o que vw_empenho_atual.cod_projeto_atividade devolve
--    (R20.2). Executor (órgão, unidade e fonte) repete o do fato. Natureza: a do elemento da
--    tabela, no exercício (d_elemento -> d_natureza_despesa), que coincide com o elemento do
--    serviço do processo na especificação de 7.1, salvo o cod 48 de 2026 (elemento 13,
--    obrigações patronais da folha do processo 29, que tem elemento 11). sk_emenda = -1 (d_emenda só tem o membro -1);
--    a emenda aparece por ind_emnd_orcm = 'S' da dotação em is_emenda_parlamentar.
--    Política e coordenação: em 2026, as da dotação em f_dotacao_sof_snapshot. Em 2024 e 2025
--    (dotações sem fato), rodízio determinístico pela posição de cod_politica e de
--    cod_coordenacao: posição = cod_empenho mod quantidade. Nenhuma fica em -1.
--    Competência: 12/2024, 12/2025 e 11/2026 (mês da requisição 'empenhos' do ano), data_competencia
--    no dia 1 (chk_fem_competencia). Carga SOF_API e requisição 'empenhos' resolvidas por
--    endpoint, anoEmpenho e mesEmpenho (trg_fem_contexto: endpoint 'empenhos', origem SOF_API).
--    extraido_em dentro da janela da carga (2026-12-01 06:20 -03), hash_registro =
--    SHA-512 de nk_empenho || '|' || AAAA-MM. uq_fem_snapshot (carga, empenho, ano, mês) fica
--    satisfeita: 1 linha por empenho. trg_fem_validar_ano: todas as dimensões do mesmo ano.
--    NOT NULL sem DEFAULT: sk_empenho, id_carga, id_requisicao, ano_referencia, mes_referencia,
--    data_competencia e hash_registro. cod_origem_dado e extraido_em têm DEFAULT e são explícitos.
--    sk_fato_empenho é GENERATED ALWAYS e fica de fora; nk_dotacao_origem fica nula.
--
--    Conferências (a autoverificação as repete):
--      Contagem por exercício: 2024 = 20, 2025 = 20, 2026 = 50 (90). Elementos distintos: 7, 7 e
--        9 (2026 inclui o 13). Credores com os 3 valores maiores que zero (grupo PF conta 1):
--        15, 15 e 20.
--      Totais por exercício (empenhado líquido / liquidado / pago, em R$), os mesmos de 7.1:
--        2024 = 529.000,00 / 418.325,00 / 314.400,00
--        2025 = 572.000,00 / 476.225,00 / 400.800,00
--        2026 = 1.474.500,00 / 1.217.350,00 / 1.062.400,00
--      Por credor PF mascarado ('Pessoa Fisica', cnpj_credor nulo), só em 2026, 2 empenhos cada
--        (empenhado líquido / liquidado / pago):
--        Pessoa Física Demonstração Um (#2):   cod 13 e 16 = 87.000,00 / 87.000,00 / 87.000,00
--        Pessoa Física Demonstração Dois (#3): cod 14 e 17 = 98.000,00 / 98.000,00 / 98.000,00
--        Grupo dos dois: 185.000,00 em cada coluna (4 empenhos), 1º por empenhado em 2026.
--        Credor_Folha (#1): 165.000,00 em cada coluna (3 empenhos), 2º por empenhado em 2026.
--      Emendas (2026): 6 empenhos (cod 2, 4, 8, 15, 22 e 34) nas 4 dotações de emenda.
--      Liquidados de 2026 para a seção 7.3: cod 1, 2, 4, 7 e 8 = 15.000, 20.000, 8.000,
--        30.000 e 22.500 (todos maiores que zero).
-- =====================================================================================
INSERT INTO dw_smdhc.f_empenho_snapshot_mensal
    (sk_empenho, id_carga, id_requisicao, cod_origem_dado,
     ano_referencia, mes_referencia, data_competencia, extraido_em, hash_registro,
     sk_dotacao, sk_credor, sk_orgao, sk_unidade, sk_orgao_executor, sk_unidade_executora,
     sk_funcao, sk_subfuncao, sk_programa, sk_projeto_atividade, sk_natureza_despesa,
     sk_fonte_recurso, sk_fonte_recurso_exec, sk_emenda, sk_coordenacao, sk_politica,
     val_total_empenhado, val_anulado_empenho, val_empenhado_liquido,
     val_liquidado, val_liquidado_restos, val_pago_exercicio, val_pago_restos,
     val_a_liquidar, val_a_pagar)
WITH competencias (ano_empenho, mes_referencia) AS (
    VALUES (2024, 12), (2025, 12), (2026, 11)
),
credores_spec (ordem, num_cpf_cnpj) AS (
    VALUES
        ( 1, '99000019000103'),   -- Credor_Folha
        ( 2, '00000000001'),      -- Credor_PF Um
        ( 3, '00000000002'),      -- Credor_PF Dois
        ( 4, '99000001000101'), ( 5, '99000002000148'), ( 6, '99000003000192'),
        ( 7, '99000004000137'), ( 8, '99000005000181'), ( 9, '99000006000126'),
        (10, '99000007000170'), (11, '99000008000115'), (12, '99000009000160'),
        (13, '99000010000194'), (14, '99000011000139'), (15, '99000012000183'),
        (16, '99000013000128'), (17, '99000014000172'), (18, '99000015000117'),
        (19, '99000016000161'), (20, '99000017000106'), (21, '99000018000150')
),
politicas_rodizio AS (
    SELECT p.sk_politica,
           row_number() OVER (ORDER BY p.cod_politica) - 1 AS posicao,
           count(*) OVER () AS quantidade
    FROM dw_smdhc.d_politica AS p
    WHERE p.sk_politica <> -1
),
coordenacoes_rodizio AS (
    SELECT c.sk_coordenacao,
           row_number() OVER (ORDER BY c.cod_coordenacao) - 1 AS posicao,
           count(*) OVER () AS quantidade
    FROM dw_smdhc.d_coordenacao AS c
    WHERE c.sk_coordenacao <> -1
)
SELECT e.sk_empenho,
       ca.id_carga,
       rq.id_requisicao,
       'SOF_API',
       cp.ano_empenho,
       cp.mes_referencia,
       make_date(cp.ano_empenho, cp.mes_referencia, 1),
       TIMESTAMPTZ '2026-12-01 06:20:00-03',
       encode(sha512(convert_to(e.nk_empenho || '|' || cp.ano_empenho || '-'
                                || lpad(cp.mes_referencia::TEXT, 2, '0'), 'UTF8')), 'hex'),
       d.sk_dotacao,
       cr.sk_credor,
       d.sk_orgao, d.sk_unidade, d.sk_orgao, d.sk_unidade,
       d.sk_funcao, d.sk_subfuncao, d.sk_programa, d.sk_projeto_atividade,
       nd.sk_natureza_despesa,
       d.sk_fonte_recurso, d.sk_fonte_recurso,
       -1,
       COALESCE(fds.sk_coordenacao, co_rod.sk_coordenacao),
       COALESCE(fds.sk_politica, po_rod.sk_politica),
       v.total,
       v.anulado,
       v.total - v.anulado,
       v.liquidado,
       NULL::NUMERIC(18,2),
       v.pago,
       NULL::NUMERIC(18,2),
       v.total - v.anulado - v.liquidado,
       v.liquidado - v.pago
FROM (VALUES
    -- ano, cod_empenho, nk_dotacao, elemento, credor #, total, anulado, liquidado, pago
    (2024,  1, 'ATIVIDADE-SMFCT-5201-39', '39',  4,   12000.00,      0.00,   12000.00,   12000.00),
    (2024,  2, 'ATIVIDADE-FMEACA-5202-30', '39',  5,    9500.00,      0.00,    9500.00,    9500.00),
    (2024,  3, 'ATIVIDADE-SMFCT-5201-39', '51',  6,   52000.00,      0.00,   39000.00,   20800.00),
    (2024,  4, 'ATIVIDADE-FMEACA-5202-30', '51',  7,   24000.00,      0.00,   24000.00,   24000.00),
    (2024,  5, 'ATIVIDADE-SMFCT-5201-39', '14',  8,   26500.00,      0.00,   15900.00,       0.00),
    (2024,  6, 'ATIVIDADE-FMEACA-5202-30', '14',  9,   18500.00,      0.00,   18500.00,   18500.00),
    (2024,  7, 'ATIVIDADE-SMFCT-5201-39', '14', 10,   47000.00,      0.00,   35250.00,   18800.00),
    (2024,  8, 'ATIVIDADE-FMEACA-5202-30', '30', 11,   21000.00,      0.00,   21000.00,   21000.00),
    (2024,  9, 'ATIVIDADE-SMFCT-5201-39', '30', 12,   38000.00,      0.00,       0.00,       0.00),
    (2024, 10, 'ATIVIDADE-FMEACA-5202-30', '30', 13,   11000.00,      0.00,   11000.00,   11000.00),
    (2024, 11, 'ATIVIDADE-SMFCT-5201-39', '33', 14,   25000.00,      0.00,   18750.00,   10000.00),
    (2024, 12, 'ATIVIDADE-FMEACA-5202-30', '33', 15,   15500.00,      0.00,   15500.00,   15500.00),
    (2024, 13, 'ATIVIDADE-SMFCT-5201-39', '33', 16,    8500.00,      0.00,    8500.00,    8500.00),
    (2024, 14, 'ATIVIDADE-FMEACA-5202-30', '36', 17,   14500.00,      0.00,   14500.00,   14500.00),
    (2024, 15, 'ATIVIDADE-SMFCT-5201-39', '36', 18,   49500.00,      0.00,   37125.00,   19800.00),
    (2024, 16, 'ATIVIDADE-FMEACA-5202-30', '36', 19,   32000.00,      0.00,   32000.00,   32000.00),
    (2024, 17, 'ATIVIDADE-SMFCT-5201-39', '52', 20,   28000.00,      0.00,   16800.00,       0.00),
    (2024, 18, 'ATIVIDADE-FMEACA-5202-30', '52', 21,   44000.00,      0.00,   44000.00,   44000.00),
    (2024, 19, 'ATIVIDADE-SMFCT-5201-39', '39',  4,   30000.00,      0.00,   22500.00,   12000.00),
    (2024, 20, 'ATIVIDADE-FMEACA-5202-30', '39',  5,   22500.00,      0.00,   22500.00,   22500.00),
    (2025,  1, 'ATIVIDADE-SMFCT-5301-39', '33', 10,   32000.00,      0.00,   19200.00,       0.00),
    (2025,  2, 'ATIVIDADE-FMEACA-5302-30', '33', 11,   28000.00,      0.00,   28000.00,   28000.00),
    (2025,  3, 'ATIVIDADE-SMFCT-5301-39', '51', 12,   44000.00,      0.00,   33000.00,   17600.00),
    (2025,  4, 'ATIVIDADE-FMEACA-5302-30', '51', 13,   30000.00,      0.00,   30000.00,   30000.00),
    (2025,  5, 'ATIVIDADE-SMFCT-5301-39', '39', 14,   22500.00,      0.00,       0.00,       0.00),
    (2025,  6, 'ATIVIDADE-FMEACA-5302-30', '39', 15,   41500.00,      0.00,   41500.00,   41500.00),
    (2025,  7, 'ATIVIDADE-SMFCT-5301-39', '39', 16,   36500.00,      0.00,   27375.00,   14600.00),
    (2025,  8, 'ATIVIDADE-FMEACA-5302-30', '14', 17,   33500.00,      0.00,   33500.00,   33500.00),
    (2025,  9, 'ATIVIDADE-SMFCT-5301-39', '14', 18,   19500.00,      0.00,   19500.00,   19500.00),
    (2025, 10, 'ATIVIDADE-FMEACA-5302-30', '14', 19,   12000.00,      0.00,   12000.00,   12000.00),
    (2025, 11, 'ATIVIDADE-SMFCT-5301-39', '30', 20,    9500.00,      0.00,    7125.00,    3800.00),
    (2025, 12, 'ATIVIDADE-FMEACA-5302-30', '30', 21,   52000.00,      0.00,   52000.00,   52000.00),
    (2025, 13, 'ATIVIDADE-SMFCT-5301-39', '30',  4,   24000.00,      0.00,   14400.00,       0.00),
    (2025, 14, 'ATIVIDADE-FMEACA-5302-30', '36',  5,   26500.00,      0.00,   26500.00,   26500.00),
    (2025, 15, 'ATIVIDADE-SMFCT-5301-39', '36',  6,   18500.00,      0.00,   13875.00,    7400.00),
    (2025, 16, 'ATIVIDADE-FMEACA-5302-30', '36',  7,   47000.00,      0.00,   47000.00,   47000.00),
    (2025, 17, 'ATIVIDADE-SMFCT-5301-39', '52',  8,   21000.00,      0.00,       0.00,       0.00),
    (2025, 18, 'ATIVIDADE-FMEACA-5302-30', '52',  9,   38000.00,      0.00,   38000.00,   38000.00),
    (2025, 19, 'ATIVIDADE-SMFCT-5301-39', '39', 10,   11000.00,      0.00,    8250.00,    4400.00),
    (2025, 20, 'ATIVIDADE-FMEACA-5302-30', '39', 11,   25000.00,      0.00,   25000.00,   25000.00),
    (2026,  1, 'ATIVIDADE-SMFCT-5101-39', '39', 16,   20000.00,      0.00,   15000.00,    6000.00),
    (2026,  2, 'EMENDA-SMFCT-9101-39',    '39', 17,   20000.00,      0.00,   20000.00,   20000.00),
    (2026,  3, 'ATIVIDADE-FMEACA-5108-39', '39', 18,   20000.00,      0.00,       0.00,       0.00),
    (2026,  4, 'EMENDA-FMEACA-9104-39',   '39', 19,   20000.00,      0.00,    8000.00,       0.00),
    (2026,  5, 'ATIVIDADE-FMEACA-5108-39', '39', 20,   10000.00,  10000.00,       0.00,       0.00),
    (2026,  6, 'ATIVIDADE-FMEACA-5108-39', '39', 21,   21000.00,      0.00,   21000.00,   21000.00),
    (2026,  7, 'ATIVIDADE-FMEACA-5111-33', '33',  4,   30000.00,      0.00,   30000.00,   30000.00),
    (2026,  8, 'EMENDA-FMEACA-9103-33',   '33',  5,   30000.00,      0.00,   22500.00,   12000.00),
    (2026,  9, 'ATIVIDADE-FMEACA-5111-33', '33',  6,   28000.00,      0.00,   21000.00,   11200.00),
    (2026, 10, 'ATIVIDADE-FMEACA-5109-14', '14',  7,   24000.00,      0.00,   24000.00,   24000.00),
    (2026, 11, 'ATIVIDADE-SMFCT-5102-14', '14',  8,   49500.00,      0.00,   49500.00,   49500.00),
    (2026, 12, 'ATIVIDADE-FMEACA-5109-14', '14',  9,    9500.00,      0.00,    9500.00,    9500.00),
    (2026, 13, 'ATIVIDADE-SMFCT-5105-36', '36',  2,   45000.00,      0.00,   45000.00,   45000.00),
    (2026, 14, 'ATIVIDADE-SMFCT-5105-36', '36',  3,   50000.00,      0.00,   50000.00,   50000.00),
    (2026, 15, 'EMENDA-SMFCT-9102-36',    '36', 10,   25000.00,      0.00,   15000.00,       0.00),
    (2026, 16, 'ATIVIDADE-FMEACA-5112-36', '36',  2,   42000.00,      0.00,   42000.00,   42000.00),
    (2026, 17, 'ATIVIDADE-FMEACA-5112-36', '36',  3,   48000.00,      0.00,   48000.00,   48000.00),
    (2026, 18, 'ATIVIDADE-SMFCT-5105-36', '36', 11,   22500.00,      0.00,   22500.00,   22500.00),
    (2026, 19, 'ATIVIDADE-SMFCT-5107-52', '52', 12,   47000.00,      0.00,       0.00,       0.00),
    (2026, 20, 'ATIVIDADE-SMFCT-5107-52', '52', 13,   44000.00,      0.00,   44000.00,   44000.00),
    (2026, 21, 'ATIVIDADE-SMFCT-5107-52', '52', 14,   26500.00,      0.00,   19875.00,   10600.00),
    (2026, 22, 'EMENDA-SMFCT-9101-39',    '39', 15,   32000.00,      0.00,   32000.00,   32000.00),
    (2026, 23, 'ATIVIDADE-SMFCT-5101-39', '39', 16,   52000.00,      0.00,   52000.00,   52000.00),
    (2026, 24, 'ATIVIDADE-FMEACA-5111-33', '33', 17,   14500.00,      0.00,   14500.00,   14500.00),
    (2026, 25, 'ATIVIDADE-FMEACA-5111-33', '33', 18,   12000.00,      0.00,    9000.00,    4800.00),
    (2026, 26, 'ATIVIDADE-SMFCT-5106-51', '51', 19,   15500.00,      0.00,   15500.00,   15500.00),
    (2026, 27, 'ATIVIDADE-FMEACA-5113-51', '51', 20,   33500.00,      0.00,   20100.00,       0.00),
    (2026, 28, 'ATIVIDADE-SMFCT-5103-30', '30', 21,   11000.00,      0.00,   11000.00,   11000.00),
    (2026, 29, 'ATIVIDADE-SMFCT-5103-30', '30',  4,   41500.00,      0.00,   31125.00,   16600.00),
    (2026, 30, 'ATIVIDADE-SMFCT-5103-30', '30',  5,   21000.00,      0.00,   21000.00,   21000.00),
    (2026, 31, 'ATIVIDADE-FMEACA-5109-14', '14',  6,   30000.00,      0.00,       0.00,       0.00),
    (2026, 32, 'ATIVIDADE-FMEACA-5109-14', '14',  7,   18500.00,      0.00,   18500.00,   18500.00),
    (2026, 33, 'ATIVIDADE-FMEACA-5109-14', '14',  8,   28000.00,      0.00,   21000.00,   11200.00),
    (2026, 34, 'EMENDA-FMEACA-9103-33',   '33',  9,   24000.00,      0.00,   24000.00,   24000.00),
    (2026, 35, 'ATIVIDADE-SMFCT-5104-33', '33', 10,   49500.00,      0.00,   49500.00,   49500.00),
    (2026, 36, 'ATIVIDADE-FMEACA-5111-33', '33', 11,    9500.00,      0.00,    9500.00,    9500.00),
    (2026, 37, 'ATIVIDADE-FMEACA-5113-51', '51', 12,    8500.00,      0.00,    6375.00,    3400.00),
    (2026, 38, 'ATIVIDADE-SMFCT-5106-51', '51', 13,   19500.00,      0.00,   19500.00,   19500.00),
    (2026, 39, 'ATIVIDADE-FMEACA-5113-51', '51', 14,   25000.00,      0.00,   15000.00,       0.00),
    (2026, 40, 'ATIVIDADE-SMFCT-5103-30', '30', 15,   36500.00,      0.00,   36500.00,   36500.00),
    (2026, 41, 'ATIVIDADE-FMEACA-5110-30', '30', 16,   38000.00,      0.00,   28500.00,   15200.00),
    (2026, 42, 'ATIVIDADE-SMFCT-5103-30', '30', 17,   22500.00,      0.00,   22500.00,   22500.00),
    (2026, 43, 'ATIVIDADE-FMEACA-5113-51', '51', 18,   47000.00,      0.00,       0.00,       0.00),
    (2026, 44, 'ATIVIDADE-SMFCT-5106-51', '51', 19,   44000.00,      0.00,   44000.00,   44000.00),
    (2026, 45, 'ATIVIDADE-FMEACA-5113-51', '51', 20,   26500.00,      0.00,   19875.00,   10600.00),
    (2026, 46, 'FOLHA-SMFCT-5114-11',     '11',  1,   60000.00,      0.00,   60000.00,   60000.00),
    (2026, 47, 'FOLHA-FMEACA-5114-11',    '11',  1,   55000.00,      0.00,   55000.00,   55000.00),
    (2026, 48, 'FOLHA-FMEACA-5114-13',    '13',  1,   50000.00,      0.00,   50000.00,   50000.00),
    (2026, 49, 'ATIVIDADE-FMEACA-5108-39', '39', 21,   12000.00,      0.00,    9000.00,    4800.00),
    (2026, 50, 'ATIVIDADE-FMEACA-5108-39', '39',  4,   15500.00,      0.00,   15500.00,   15500.00)
) AS v (ano_empenho, cod_empenho, nk_dotacao, cod_elemento, credor, total, anulado, liquidado, pago)
JOIN competencias AS cp
  ON cp.ano_empenho = v.ano_empenho
JOIN dw_smdhc.d_empenho AS e
  ON e.ano_empenho = v.ano_empenho
 AND e.cod_empenho = v.cod_empenho
JOIN dw_smdhc.d_dotacao AS d
  ON d.ano_exercicio = v.ano_empenho
 AND d.nk_dotacao = v.nk_dotacao
 AND d.versao_ativa
JOIN dw_smdhc.d_elemento AS el
  ON el.ano_exercicio = v.ano_empenho
 AND el.cod_elemento = v.cod_elemento
JOIN dw_smdhc.d_natureza_despesa AS nd
  ON nd.ano_exercicio = v.ano_empenho
 AND nd.sk_elemento = el.sk_elemento
JOIN credores_spec AS cs
  ON cs.ordem = v.credor
JOIN dw_smdhc.d_credor AS cr
  ON cr.num_cpf_cnpj = cs.num_cpf_cnpj
 AND cr.versao_ativa
LEFT JOIN dw_smdhc.f_dotacao_sof_snapshot AS fds
  ON fds.sk_dotacao = d.sk_dotacao
JOIN politicas_rodizio AS po_rod
  ON po_rod.posicao = v.cod_empenho % po_rod.quantidade
JOIN coordenacoes_rodizio AS co_rod
  ON co_rod.posicao = v.cod_empenho % co_rod.quantidade
JOIN dw_smdhc.controle_carga AS ca
  ON ca.cod_origem_dado = 'SOF_API'
JOIN dw_smdhc.etl_requisicao AS rq
  ON rq.id_carga = ca.id_carga
 AND rq.cod_endpoint = 'empenhos'
 AND rq.parametros ->> 'anoEmpenho' = v.ano_empenho::TEXT
 AND rq.parametros ->> 'mesEmpenho' = cp.mes_referencia::TEXT
ORDER BY v.ano_empenho, v.cod_empenho;

-- =====================================================================================
--    7.3 Amostra de 2026: reservas (6), liquidações (8) e compromissos a pagar (6).
--
--    Todos os itens ficam na Competencia_2026 e nos processos 1, 2 e 3 da seção 7.1 (Turing
--    6074202600019360, Ada Lovelace 6074202600018431 e Shannon 6074202600019488), que passam a
--    exibir reservas, liquidações, compromissos a pagar e contratos (a seção 8 dá os contratos)
--    no detalhe de /sei, para o mesmo ano_empenho 2026 (R14.7). Nenhum identificador é escrito à
--    mão: sk_* e id_* saem de SELECT em chave natural.
--
--    (a) Reservas: d_reserva (6) e f_reserva_snapshot (6), carga PAINEL, requisição
--        PAINEL_RESERVAS (qtd_registros 6, já gravado na seção 5), uma só competência (11/2026),
--        então vw_reserva_atual expõe as 6. Duas reservas por processo, em dotações de 2026 que
--        o próprio processo consome. A dotação e o processo ficam só em d_reserva
--        (dotacao_formatada = nk_dotacao de 2026), e o fato os relê de lá. Tetos da seção 6.1
--        (reservado líquido da dotação, maior ou igual à soma de vl_reservado das reservas
--        dela; nenhuma reserva em dotação de Folha, que tem reservado 0):
--          cod 1  proc 1  ATIVIDADE-SMFCT-5101-39    reservado 6.000  cancel.     0  emp. 4.000  saldo 2.000   (teto 10.000)
--          cod 2  proc 1  EMENDA-SMFCT-9101-39       reservado 3.000  cancel.   500  emp.     0  saldo 2.500   (teto  5.000)
--          cod 3  proc 2  EMENDA-FMEACA-9104-39      reservado 1.500  cancel.     0  emp. 1.000  saldo   500   (teto  2.000)
--          cod 4  proc 2  ATIVIDADE-FMEACA-5108-39   reservado 5.000  cancel. 1.000  emp. 2.000  saldo 2.000   (teto  7.000)
--          cod 5  proc 3  ATIVIDADE-FMEACA-5111-33   reservado 8.000  cancel.     0  emp. 5.000  saldo 3.000   (teto 10.000)
--          cod 6  proc 3  EMENDA-FMEACA-9103-33      reservado 3.500  cancel.     0  emp.     0  saldo 3.500   (teto  4.000)
--        vl_transferido_reserva = 0.00 e vl_saldo_reserva = reservado - cancelado - empenhado,
--        por expressão, sempre maior ou igual a zero (R14.2). cod_reserva_sof maior que zero e
--        único por ano (uq_reserva_natural, chk_reserva_codigo). Os dois sk_emenda ficam em -1,
--        como nas dotações. Dimensões do fato = as da dotação (trg_fres_validar_ano: tudo de
--        2026), coordenação e política = as do fato de dotação (f_dotacao_sof_snapshot).
--        trg_fres_contexto: origem PAINEL e endpoint PAINEL_RESERVAS. extraido_em 06:03 -03,
--        dentro da janela da carga PAINEL (06:00 a 06:05). uq_fres_snapshot (carga, reserva, ano,
--        mês) é único: 1 linha por reserva. Nulas, de propósito: processo_sof, as dotacao_*
--        além de dotacao_formatada, fonte_relatorio, eixo_tematico e criado_na_origem_em.
--
--    (b) Liquidações: f_liquidacao (8) sobre os empenhos de 2026 cod 1, 2, 4, 7 e 8 (2, 1, 2, 1
--        e 2 linhas), requisição 'liquidacoes' do próprio empenho (qtd_registros 2, 1, 2, 1 e
--        2, já gravados na seção 5). Todos os 5 empenhos têm liquidado da 7.2 (15.000, 20.000,
--        8.000, 30.000 e 22.500). Todas as parcelas, menos a última de cada empenho, têm valor
--        literal; a última é o liquidado do empenho (val_liquidado do fato de 7.2) menos as
--        anteriores, então a soma por empenho é exatamente o liquidado (R14.5, sem passar dele):
--          cod_liq 1  emp 1  parcela 1 de 2  2026-02-02   9.000
--          cod_liq 2  emp 1  parcela 2 de 2  2026-03-10   6.000   (15.000 - 9.000)
--          cod_liq 3  emp 2  parcela 1 de 1  2026-02-20  20.000   (= liquidado)
--          cod_liq 4  emp 4  parcela 1 de 2  2026-03-02   5.000
--          cod_liq 5  emp 4  parcela 2 de 2  2026-04-06   3.000   ( 8.000 - 5.000)
--          cod_liq 6  emp 7  parcela 1 de 1  2026-03-16  30.000   (= liquidado)
--          cod_liq 7  emp 8  parcela 1 de 2  2026-04-13  12.000
--          cod_liq 8  emp 8  parcela 2 de 2  2026-05-18  10.500   (22.500 - 12.000)
--        As datas são fixas, posteriores à data_emissao do empenho (emp 1 em 2026-01-05, emp 2
--        em 2026-01-11, emp 4 em 2026-01-23, emp 7 em 2026-02-10 e emp 8 em 2026-02-16) e
--        anteriores à extração (2026-12-01), todas dentro de d_tempo (fk_liq_data). cod_liquidacao
--        é único no ano (chave do vw_liquidacao_canonica por empenho, ano, cod_liquidacao e
--        ordinal_registro 1), cod_nlp = cod_liquidacao (a seção (c) o usa como ano_nlp e nr_nlp),
--        cod_idt_eph_mvto nulo. sk_credor = credor do fato de empenho. cod_processo_liquidacao
--        fica nulo: a vw_liquidacao usa o cod_processo do empenho. val_transacao = vl_liquido,
--        val_estorno_movimento = 0.00. trg_liq_contexto: origem SOF_API e endpoint 'liquidacoes'
--        (f_liquidacao não tem gatilho de ano). extraido_em 06:20 -03, dentro da janela da carga
--        SOF_API (06:10 a 06:25). Nulos: retenções, datas de realização e de pagamento,
--        processo_sof e demais colunas opcionais.
--
--    (c) Compromissos a pagar: d_compromisso_pagar (6) e f_compromisso_pagar_snapshot (6), 1 por
--        liquidação dos empenhos 1, 4 e 8 (cod_liq 1, 2, 4, 5, 7 e 8; processos 1, 2 e 3, dois
--        em cada), requisição 'compromissosPagar' (qtd_registros 6, já gravado na seção 5),
--        ordinal_registro 1. O documento é a própria liquidação (NLP = ano_liquidacao e
--        cod_liquidacao): val_documento = vl_liquido e val_cancelado = 0.00. data_emissao =
--        data_movimento da liquidação e data_vencimento = emissão + 30 dias (chk_comp_vencimento).
--        processo_empenho = cod_processo do empenho, e credor, empresa, órgão e unidade vêm do
--        empenho e do fato dele (trg_compromisso_validar_ano: todos de 2026).
--        val_pago reparte o pago do empenho (val_pago_exercicio da 7.2) pelas liquidações dele
--        em ordem de cod_liquidacao: pago_i = menor de (documento_i, maior de (0, pago do
--        empenho - documentos anteriores)). Assim a soma de val_pago por empenho é o pago do
--        empenho e a soma de val_em_aberto é o a pagar dele (liquidado - pago da 7.2):
--          emp 1 (pago 6.000):  cod_liq 1 doc 9.000 pago 6.000 aberto 3.000 | cod_liq 2 doc 6.000 pago 0 aberto 6.000
--          emp 4 (pago 0):      cod_liq 4 doc 5.000 pago 0 aberto 5.000     | cod_liq 5 doc 3.000 pago 0 aberto 3.000
--          emp 8 (pago 12.000): cod_liq 7 doc 12.000 pago 12.000 aberto 0   | cod_liq 8 doc 10.500 pago 0 aberto 10.500
--        val_em_aberto não é gravado: a vw_compromisso_pagar_atual calcula documento -
--        cancelado - pago (3.000, 6.000, 5.000, 3.000, 0 e 10.500, todos maiores ou iguais a
--        zero, soma 27.500). numero_documento = 'SEI ' mais 7 dígitos, que a view devolve em
--        numero_sei (documento SEI do compromisso, que não é o número do processo). Nenhum
--        texto tem sequência de 11 dígitos. trg_fcps_contexto: origem SOF_API e endpoint
--        'compromissosPagar'. extraido_em 06:20 -03.
--
--    Contagens esperadas: d_reserva 6, f_reserva_snapshot 6, f_liquidacao 8,
--    d_compromisso_pagar 6, f_compromisso_pagar_snapshot 6. As seis requisições já têm o
--    qtd_registros certo da seção 5 (PAINEL_RESERVAS 6, liquidacoes 2, 1, 2, 1 e 2,
--    compromissosPagar 6), então nenhum UPDATE é necessário.
-- =====================================================================================

-- (a.1) Reservas (dimensão): processo, dotação e histórico.
INSERT INTO dw_smdhc.d_reserva
    (nk_reserva, ano_reserva, cod_reserva_sof, data_efetivacao, cod_processo,
     historico_reserva, dotacao_formatada)
SELECT '2026-RES-' || lpad(v.cod_reserva_sof::TEXT, 6, '0'),
       2026,
       v.cod_reserva_sof,
       v.data_efetivacao,
       v.cod_processo,
       v.historico_reserva,
       d.cod_dotacao_formatado
FROM (VALUES
    -- cod_reserva_sof, data_efetivacao, cod_processo, nk_dotacao, historico_reserva
    (1, DATE '2026-01-02', '6074202600019360', 'ATIVIDADE-SMFCT-5101-39',
        'Reserva de dotação para serviços técnicos especializados sobre o Problema da Parada (Turing).'),
    (2, DATE '2026-01-09', '6074202600019360', 'EMENDA-SMFCT-9101-39',
        'Reserva de emenda para ações de juventude e tecnologia do processo de Turing.'),
    (3, DATE '2026-01-12', '6074202600018431', 'EMENDA-FMEACA-9104-39',
        'Reserva de emenda para a Máquina Analítica de Ada Lovelace.'),
    (4, DATE '2026-01-14', '6074202600018431', 'ATIVIDADE-FMEACA-5108-39',
        'Reserva para serviços técnicos da Máquina Analítica (Ada Lovelace).'),
    (5, DATE '2026-01-19', '6074202600019488', 'ATIVIDADE-FMEACA-5111-33',
        'Reserva de passagens e deslocamentos para eventos sobre a Teoria da Informação (Shannon).'),
    (6, DATE '2026-01-26', '6074202600019488', 'EMENDA-FMEACA-9103-33',
        'Reserva de emenda para deslocamentos da Teoria da Informação (Shannon).')
) AS v (cod_reserva_sof, data_efetivacao, cod_processo, nk_dotacao, historico_reserva)
JOIN dw_smdhc.d_dotacao AS d
  ON d.ano_exercicio = 2026
 AND d.nk_dotacao = v.nk_dotacao
 AND d.versao_ativa
ORDER BY v.cod_reserva_sof;

-- (a.2) Reservas (fato): Competencia_2026, valores e saldo derivado.
INSERT INTO dw_smdhc.f_reserva_snapshot
    (sk_reserva, id_carga, id_requisicao, cod_origem_dado,
     ano_referencia, mes_referencia, data_competencia, extraido_em, hash_registro,
     sk_dotacao, sk_orgao, sk_unidade, sk_orgao_executor, sk_unidade_executora,
     sk_funcao, sk_subfuncao, sk_programa, sk_projeto_atividade, sk_natureza_despesa,
     sk_fonte_recurso, sk_emenda, sk_coordenacao, sk_politica,
     vl_reservado, vl_transferido_reserva, vl_cancelado_reserva, vl_empenhado, vl_saldo_reserva)
SELECT r.sk_reserva,
       ca.id_carga,
       rq.id_requisicao,
       'PAINEL',
       2026, 11, DATE '2026-11-01',
       TIMESTAMPTZ '2026-12-01 06:03:00-03',
       encode(sha512(convert_to(r.nk_reserva || '|2026-11', 'UTF8')), 'hex'),
       d.sk_dotacao, d.sk_orgao, d.sk_unidade, d.sk_orgao, d.sk_unidade,
       d.sk_funcao, d.sk_subfuncao, d.sk_programa, d.sk_projeto_atividade, d.sk_natureza_despesa,
       d.sk_fonte_recurso, -1, fds.sk_coordenacao, fds.sk_politica,
       v.vl_reservado,
       0.00,
       v.vl_cancelado_reserva,
       v.vl_empenhado,
       v.vl_reservado - v.vl_cancelado_reserva - v.vl_empenhado
FROM (VALUES
    -- cod_reserva_sof, vl_reservado, vl_cancelado_reserva, vl_empenhado
    (1, 6000.00,    0.00, 4000.00),
    (2, 3000.00,  500.00,    0.00),
    (3, 1500.00,    0.00, 1000.00),
    (4, 5000.00, 1000.00, 2000.00),
    (5, 8000.00,    0.00, 5000.00),
    (6, 3500.00,    0.00,    0.00)
) AS v (cod_reserva_sof, vl_reservado, vl_cancelado_reserva, vl_empenhado)
JOIN dw_smdhc.d_reserva AS r
  ON r.ano_reserva = 2026
 AND r.cod_reserva_sof = v.cod_reserva_sof
JOIN dw_smdhc.d_dotacao AS d
  ON d.ano_exercicio = 2026
 AND d.nk_dotacao = r.dotacao_formatada
 AND d.versao_ativa
JOIN dw_smdhc.f_dotacao_sof_snapshot AS fds
  ON fds.sk_dotacao = d.sk_dotacao
JOIN dw_smdhc.controle_carga AS ca
  ON ca.cod_origem_dado = 'PAINEL'
JOIN dw_smdhc.etl_requisicao AS rq
  ON rq.id_carga = ca.id_carga
 AND rq.cod_endpoint = 'PAINEL_RESERVAS'
ORDER BY r.cod_reserva_sof;

-- (b) Liquidações: a última parcela de cada empenho é o liquidado do fato de empenho menos as
--     parcelas anteriores, então a soma por empenho é exatamente o liquidado (7.2).
INSERT INTO dw_smdhc.f_liquidacao
    (sk_empenho, sk_credor, id_carga, id_requisicao, cod_origem_dado, ordinal_registro,
     cod_liquidacao, cod_nlp, ano_empenho, cod_empenho_origem, ano_liquidacao, data_movimento,
     txt_descricao_doc_liquidado, val_transacao, val_estorno_movimento, vl_liquido,
     hash_registro, extraido_em)
SELECT x.sk_empenho,
       x.sk_credor,
       ca.id_carga,
       rq.id_requisicao,
       'SOF_API',
       1,
       x.cod_liquidacao,
       x.cod_liquidacao,
       2026,
       x.cod_empenho,
       2026,
       x.data_movimento,
       'Liquidação da parcela ' || x.parcela || ' de ' || x.qtd_parcelas
           || ' dos serviços contratados no empenho.',
       x.vl_liquido,
       0.00,
       x.vl_liquido,
       encode(sha512(convert_to(x.nk_empenho || '|LIQ|' || x.cod_liquidacao, 'UTF8')), 'hex'),
       TIMESTAMPTZ '2026-12-01 06:20:00-03'
FROM (
    SELECT p.cod_liquidacao,
           p.cod_empenho,
           p.parcela,
           p.qtd_parcelas,
           p.data_movimento,
           e.sk_empenho,
           e.nk_empenho,
           fem.sk_credor,
           COALESCE(p.valor,
                    fem.val_liquidado
                        - COALESCE(SUM(p.valor) OVER (PARTITION BY p.cod_empenho), 0)) AS vl_liquido
    FROM (VALUES
        -- cod_liquidacao, cod_empenho (2026), parcela, qtd_parcelas, valor (NULL = restante), data_movimento
        (1, 1, 1, 2,  9000.00, DATE '2026-02-02'),
        (2, 1, 2, 2,     NULL, DATE '2026-03-10'),
        (3, 2, 1, 1,     NULL, DATE '2026-02-20'),
        (4, 4, 1, 2,  5000.00, DATE '2026-03-02'),
        (5, 4, 2, 2,     NULL, DATE '2026-04-06'),
        (6, 7, 1, 1,     NULL, DATE '2026-03-16'),
        (7, 8, 1, 2, 12000.00, DATE '2026-04-13'),
        (8, 8, 2, 2,     NULL, DATE '2026-05-18')
    ) AS p (cod_liquidacao, cod_empenho, parcela, qtd_parcelas, valor, data_movimento)
    JOIN dw_smdhc.d_empenho AS e
      ON e.ano_empenho = 2026
     AND e.cod_empenho = p.cod_empenho
    JOIN dw_smdhc.f_empenho_snapshot_mensal AS fem
      ON fem.sk_empenho = e.sk_empenho
) AS x
JOIN dw_smdhc.controle_carga AS ca
  ON ca.cod_origem_dado = 'SOF_API'
JOIN dw_smdhc.etl_requisicao AS rq
  ON rq.id_carga = ca.id_carga
 AND rq.cod_endpoint = 'liquidacoes'
 AND rq.parametros ->> 'anoEmpenho' = '2026'
 AND rq.parametros ->> 'codEmpenho' = x.cod_empenho::TEXT
ORDER BY x.cod_liquidacao;

-- (c.1) Compromissos a pagar (dimensão): 1 por liquidação dos empenhos 1, 4 e 8.
INSERT INTO dw_smdhc.d_compromisso_pagar
    (nk_compromisso, ano_empenho, sk_empenho, sk_empresa, sk_orgao, sk_unidade, sk_credor,
     numero_documento, processo_empenho, ano_nlp, nr_nlp, data_emissao, data_vencimento,
     tipo_documento, tipo_pagamento)
SELECT 'CP-' || e.ano_empenho || '-' || lpad(e.cod_empenho::TEXT, 6, '0')
           || '-' || lpad(l.cod_liquidacao::TEXT, 3, '0'),
       e.ano_empenho,
       e.sk_empenho,
       e.sk_empresa,
       fem.sk_orgao,
       fem.sk_unidade,
       l.sk_credor,
       'SEI ' || lpad((480000 + l.cod_liquidacao)::TEXT, 7, '0'),
       e.cod_processo,
       l.ano_liquidacao,
       l.cod_nlp,
       l.data_movimento,
       l.data_movimento + 30,
       'Nota de Liquidação e Pagamento',
       'Ordem bancária'
FROM (VALUES (1), (2), (4), (5), (7), (8)) AS v (cod_liquidacao)
JOIN dw_smdhc.f_liquidacao AS l
  ON l.ano_liquidacao = 2026
 AND l.cod_liquidacao = v.cod_liquidacao
JOIN dw_smdhc.d_empenho AS e
  ON e.sk_empenho = l.sk_empenho
JOIN dw_smdhc.f_empenho_snapshot_mensal AS fem
  ON fem.sk_empenho = e.sk_empenho
ORDER BY l.cod_liquidacao;

-- (c.2) Compromissos a pagar (fato): documento = liquidação; o pago do empenho é repartido em
--       ordem de cod_liquidacao.
INSERT INTO dw_smdhc.f_compromisso_pagar_snapshot
    (sk_compromisso, id_carga, id_requisicao, ordinal_registro, cod_origem_dado,
     val_documento, val_cancelado, val_pago, hash_registro, extraido_em)
SELECT x.sk_compromisso,
       ca.id_carga,
       rq.id_requisicao,
       1,
       'SOF_API',
       x.val_documento,
       0.00,
       LEAST(x.val_documento, GREATEST(x.pago_empenho - x.documentos_anteriores, 0)),
       encode(sha512(convert_to(x.nk_compromisso || '|1', 'UTF8')), 'hex'),
       TIMESTAMPTZ '2026-12-01 06:20:00-03'
FROM (
    SELECT c.sk_compromisso,
           c.nk_compromisso,
           l.vl_liquido AS val_documento,
           fem.val_pago_exercicio AS pago_empenho,
           COALESCE(SUM(l.vl_liquido) OVER (PARTITION BY c.sk_empenho
                                            ORDER BY c.nr_nlp
                                            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0)
               AS documentos_anteriores
    FROM dw_smdhc.d_compromisso_pagar AS c
    JOIN dw_smdhc.f_liquidacao AS l
      ON l.sk_empenho = c.sk_empenho
     AND l.ano_liquidacao = c.ano_nlp
     AND l.cod_nlp = c.nr_nlp
    JOIN dw_smdhc.f_empenho_snapshot_mensal AS fem
      ON fem.sk_empenho = c.sk_empenho
    WHERE c.ano_empenho = 2026
) AS x
JOIN dw_smdhc.controle_carga AS ca
  ON ca.cod_origem_dado = 'SOF_API'
JOIN dw_smdhc.etl_requisicao AS rq
  ON rq.id_carga = ca.id_carga
 AND rq.cod_endpoint = 'compromissosPagar'
 AND rq.parametros ->> 'anoEmpenho' = '2026'
ORDER BY x.nk_compromisso;

-- =====================================================================================
-- 8. CONTRATOS, EVENTOS E PONTES
--    8.1 Tipos, categorias e origens de contrato, e d_contrato (18 contratos).
--
--    Esta seção cobre as dimensões e d_contrato. f_contrato_snapshot, f_contrato_evento e
--    b_contrato_credor ficam para as seções 8.2 e 8.3, que consomem a especificação abaixo.
--
--    Estrutura (R13.1, R13.2, R13.7, R13.9, R13.14). 18 contratos, cada um num Processo_SEI
--    próprio da seção 7.1, entre eles os processos 1, 2 e 3 (ano_contrato 2026). O processo 29
--    (Folha, credor #1) NÃO recebe contrato. 11 vigentes (6 da SMFCT e 5 da FMEACA) e 7
--    encerrados (4 da SMFCT e 3 da FMEACA); 10 contratos na SMFCT e 8 na FMEACA. ano_contrato =
--    ano de data_assinatura: 2024 com 6, 2025 com 7 e 2026 com 5, a alocação de referência da
--    seção 5 (requisições 'contratos' com qtd_registros 6, 7 e 5), então nenhum UPDATE de
--    qtd_registros é necessário.
--
--    Datas (R13.6, R15.1, R15.3, R15.4). data_assinatura <= data_publicacao e
--    data_assinatura <= data_inicio_vigencia <= data_fim_vigencia, todas fixas e não
--    posteriores a 2026-12-01, e a assinatura antes do primeiro empenho do processo. A ÚNICA
--    data relativa a hoje é data_fim_vigencia dos 11 vigentes: CURRENT_DATE + N, com N de 30 a
--    240 (SMFCT: 30, 45, 60, 90, 120 e 180; FMEACA: 30, 60, 90, 150 e 240). Os 7 encerrados têm
--    fim fixo anterior a 2026-12-01 (o mais tardio é 2026-08-31). Premissa: o script é aplicado
--    em data posterior à data_inicio_vigencia mais recente (2026-06-08), o que vale a partir de
--    2026-12-01 (Data_Extracao_Seed); chk_contrato_vigencia exige fim >= início.
--    Consumo: dashboard_fornecedores.py (situacao_vigencia_contrato) trata como vigente o
--    contrato com data_fim_vigencia >= hoje (America/Sao_Paulo) e ignora a coluna status, que
--    aqui é 'Vigente' ou 'Encerrado' e concorda com essa regra (R13.8).
--
--    Colunas. Só entram nk_contrato, cod_origem_principal, ano_contrato, sk_empresa, sk_orgao,
--    numero_original_contrato, cod_processo, objeto, status, as quatro datas, a modalidade de
--    licitação e as chaves de tipo, categoria e origem. NOT NULL sem DEFAULT: nk_contrato,
--    cod_origem_principal e ano_contrato. sk_empresa e sk_orgao (DEFAULT -1) são os do exercício
--    do contrato (trg_contrato_validar_ano, validar_ano_referencias, exige empresa e órgão do
--    mesmo ano_contrato). Tipo, categoria e origem saem de SELECT no código natural e nunca
--    ficam em -1 (R13.14). Ficam nulas, de propósito: id_externo, cod_contrato_sof (o índice
--    uq_contrato_sof só vale com o código preenchido), processo_sof, produto, gestor,
--    observacao, contrato_existe, criado_na_origem_em, atualizado_na_origem_em e as linhagens
--    id_carga_primeira e id_carga_ultima (R15). sk_contrato é identity BY DEFAULT e fica de fora.
--    nk_contrato = 'CT-' || ano_contrato || '-' || sequência do ano com 3 dígitos (único), e
--    numero_original_contrato = 'CT-NNN/AAAA'. Nenhum texto tem sequência de 11 dígitos nem
--    CPF. O objeto de cada contrato é distinto e cita a Figura ou o Conceito do processo (R13.5).
--
--    Leitura pelas views. vw_contrato_atual (DDL L4091 a L4169) parte de vw_contrato_snapshot_
--    atual (fato, seção 8.2) e só preenche cnpjs_credores e credores_pessoa_juridica quando há
--    vínculo ativo em b_contrato_credor com carga SUCESSO ou PARCIAL da mesma origem do fato
--    (SOF_API, seção 8.3) e credor com CNPJ público. As dimensões de tipo, categoria e origem
--    entram por LEFT JOIN (cod_tipo_contrato, desc_tipo_contrato, desc_categoria_contrato e
--    desc_origem_contrato). As telas de /contratos e de /fornecedores leem o contrato dessa view.
--
--    ESPECIFICAÇÃO QUE AS SEÇÕES 8.2 E 8.3 CONSOMEM. Um contrato por processo, então
--    cod_processo identifica o contrato. nk = nk_contrato. Valores em R$. "principal" é
--    valor_principal e valor_assinado do fato (8.2); aditamentos, reajustes e anulação partem de
--    0,00, e a 8.2 só os aumenta se criar eventos (valor atual = principal + aditamentos +
--    reajustes - anulação, sempre >= emp. líq. do processo e < R$ 10 bilhões). As colunas
--    "emp. líq., liquidado e pago" são as somas do processo na 7.2 (empenhado líquido, liquidado
--    total e pago total) e são os valor_empenhado_liquido, valor_liquidado e valor_pago do
--    contrato (R13.12, cada processo tem um só contrato); valor_total_empenhado é o total do
--    processo (anulado só no processo 2, 10.000,00). Credores: # da linha de d_credor (seção
--    4.3), todos Credor_PJ que já têm empenho no processo (CNPJ de cada # na seção 7.1); a ponte
--    da 8.3 tem 22 vínculos. Sit.: V = Vigente (fim = CURRENT_DATE + N) e E = Encerrado.
--
--      nk           proc situação órgão  assinatura  publicação  início      fim / N       principal  credores   emp. líq.   liquidado        pago
--      CT-2024-001   11   E       SMFCT   2024-02-26  2024-03-01  2024-03-04  2024-11-30      128.000  #8          92.000,00   69.650,00   37.300,00
--      CT-2024-002   12   E       SMFCT   2024-04-22  2024-04-26  2024-05-02  2024-12-31       96.000  #11         70.000,00   32.000,00   32.000,00
--      CT-2024-003   13   E       SMFCT   2024-06-10  2024-06-14  2024-06-17  2025-03-31       84.000  #14         49.000,00   42.750,00   34.000,00
--      CT-2024-004   14   E       SMFCT   2024-08-01  2024-08-06  2024-08-12  2025-06-30      310.000  #17         96.000,00   83.625,00   66.300,00
--      CT-2024-005   15   E       FMEACA  2024-09-23  2024-09-27  2024-10-01  2025-09-30      120.000  #20         72.000,00   60.800,00   44.000,00
--      CT-2024-006   10   V       FMEACA  2024-01-22  2024-01-26  2024-02-01  hoje + 240    3.850.000  #6, #7     199.000,00  161.600,00  107.900,00
--      CT-2025-001    9   V       SMFCT   2025-01-02  2025-01-06  2025-01-06  hoje + 180      275.000  #10         86.500,00   70.700,00   47.300,00
--      CT-2025-002   17   E       FMEACA  2025-03-03  2025-03-07  2025-03-10  2026-03-31      240.000  #15        100.500,00   68.875,00   56.100,00
--      CT-2025-003   18   E       FMEACA  2025-04-22  2025-04-28  2025-05-02  2026-08-31       80.000  #18         65.000,00   65.000,00   65.000,00
--      CT-2025-004   19   V       SMFCT   2025-06-09  2025-06-13  2025-06-16  hoje + 45       195.000  #4          85.500,00   73.525,00   55.800,00
--      CT-2025-005   20   V       SMFCT   2025-08-04  2025-08-08  2025-08-11  hoje + 90       405.000  #5          92.000,00   87.375,00   80.900,00
--      CT-2025-006   21   V       FMEACA  2025-09-22  2025-09-26  2025-10-01  hoje + 60        98.000  #9          59.000,00   38.000,00   38.000,00
--      CT-2025-007   22   V       FMEACA  2025-10-27  2025-10-31  2025-11-03  hoje + 150       82.000  #11         36.000,00   33.250,00   29.400,00
--      CT-2026-001    1   V       SMFCT   2026-01-02  2026-01-05  2026-01-05  hoje + 30       480.000  #16, #17    60.000,00   35.000,00   26.000,00
--      CT-2026-002    2   V       FMEACA  2026-01-12  2026-01-15  2026-01-19  hoje + 90       220.000  #19, #20    41.000,00   29.000,00   21.000,00
--      CT-2026-003    3   V       FMEACA  2026-01-30  2026-02-03  2026-02-05  hoje + 30       360.000  #4, #5      88.000,00   73.500,00   53.200,00
--      CT-2026-004    7   V       SMFCT   2026-04-06  2026-04-10  2026-04-13  hoje + 60     1.480.000  #12         117.500,00   63.875,00   54.600,00
--      CT-2026-005   23   V       SMFCT   2026-06-01  2026-06-05  2026-06-08  hoje + 120      180.000  #21         73.500,00   63.125,00   48.600,00
--
--    Processo -> cod_processo de 16 dígitos (seção 7.1): 1 = 6074202600019360, 2 = 6074202600018431,
--    3 = 6074202600019488, 7 = 6074202600019720, 23 = 6074202600020160, 9 = 6074202500020022,
--    10 = 6074202400020033, 11 a 15 = 6074202400020040, 6074202400020050, 6074202400020060,
--    6074202400020070 e 6074202400020080, 17 a 22 = 6074202500020100, 6074202500020110,
--    6074202500020120, 6074202500020130, 6074202500020140 e 6074202500020150.
--    Todo valor principal fica entre R$ 80.000 e R$ 4.000.000 e não é menor que o empenhado
--    líquido do processo (R13.10 e R13.11). Processo 2: valor_total_empenhado 51.000,00 e
--    valor_anulado_empenho 10.000,00 (o empenho cod 5 de 2026, anulado); nos demais o anulado é 0.
--    Eventos (8.2, de 3 a 10 no total): ligar aos contratos CT-2026-001, CT-2026-002 e
--    CT-2026-003 (processos 1, 2 e 3) e a mais um, sugerido CT-2026-004, com data_evento depois
--    da assinatura e até 2026-12-01.
--
--    Tipos, categorias e origens (fictícios, todos diferentes do membro -1). Tipo: Prestação de
--    Serviços Contínuos (CT-2024-001, 004, CT-2025-002, 003, 005, 007 e CT-2026-001, 002), Obras e
--    Engenharia (CT-2024-006) e Fornecimento (os demais). Categoria: Serviços ou Bens e Obras.
--    Origem: Licitação (14, modalidade 'PE', Pregão Eletrônico) ou Dispensa ou Inexigibilidade
--    (CT-2024-002, CT-2024-003, CT-2025-003 e CT-2025-007, modalidade 'DL', Dispensa de Licitação).
--
--    Contagens esperadas: d_tipo_contrato 3, d_categoria_contrato 2, d_origem_contrato 2 e
--    d_contrato 18 (11 Vigente e 7 Encerrado), sem contar os membros -1.
-- =====================================================================================

-- d_tipo_contrato: 3 tipos. NOT NULL sem DEFAULT: cod_tipo_contrato e desc_tipo_contrato.
INSERT INTO dw_smdhc.d_tipo_contrato (cod_tipo_contrato, desc_tipo_contrato)
VALUES
    ('SERVICOS_CONTINUOS', 'Prestação de Serviços Contínuos'),
    ('OBRAS_ENGENHARIA',   'Obras e Engenharia'),
    ('FORNECIMENTO',       'Fornecimento');

-- d_categoria_contrato: 2 categorias.
INSERT INTO dw_smdhc.d_categoria_contrato (cod_categoria_contrato, desc_categoria_contrato)
VALUES
    ('SERVICOS',     'Serviços'),
    ('BENS_E_OBRAS', 'Bens e Obras');

-- d_origem_contrato: 2 origens.
INSERT INTO dw_smdhc.d_origem_contrato (cod_origem_contrato, desc_origem_contrato)
VALUES
    ('LICITACAO', 'Licitação'),
    ('DISPENSA',  'Dispensa ou Inexigibilidade');

-- d_contrato: 18 contratos, um por Processo_SEI. Só os 11 vigentes usam CURRENT_DATE (fim).
INSERT INTO dw_smdhc.d_contrato
    (nk_contrato, cod_origem_principal, ano_contrato, sk_empresa, sk_orgao,
     numero_original_contrato, cod_processo, objeto, status,
     data_assinatura, data_publicacao, data_inicio_vigencia, data_fim_vigencia,
     cod_modalidade_licitacao, desc_modalidade_licitacao,
     sk_tipo_contrato, sk_categoria_contrato, sk_origem_contrato)
SELECT 'CT-' || v.ano_contrato || '-' || lpad(v.seq_ano::TEXT, 3, '0'),
       'SOF_API',
       v.ano_contrato,
       em.sk_empresa,
       o.sk_orgao,
       'CT-' || lpad(v.seq_ano::TEXT, 3, '0') || '/' || v.ano_contrato,
       v.cod_processo,
       v.objeto,
       v.situacao,
       v.data_assinatura,
       v.data_publicacao,
       v.data_inicio_vigencia,
       CASE WHEN v.situacao = 'Vigente'
            THEN CURRENT_DATE + v.dias_fim
            ELSE v.data_fim_fixa
       END,
       CASE WHEN v.cod_origem = 'LICITACAO' THEN 'PE' ELSE 'DL' END,
       CASE WHEN v.cod_origem = 'LICITACAO' THEN 'Pregão Eletrônico' ELSE 'Dispensa de Licitação' END,
       t.sk_tipo_contrato,
       c.sk_categoria_contrato,
       oc.sk_origem_contrato
FROM (VALUES
    -- seq_ano, ano_contrato, sigla_orgao, cod_processo, situacao,
    --   data_assinatura, data_publicacao, data_inicio_vigencia, data_fim_fixa, dias_fim,
    --   cod_tipo, cod_categoria, cod_origem, objeto
    (1, 2024, 'SMFCT', '6074202400020040', 'Encerrado',
        DATE '2024-02-26', DATE '2024-03-01', DATE '2024-03-04', DATE '2024-11-30', NULL,
        'SERVICOS_CONTINUOS', 'SERVICOS', 'LICITACAO',
        'Prestação de serviços de diárias e logística para a rede de debates de Lógica Aplicada de Aristóteles.'),
    (2, 2024, 'SMFCT', '6074202400020050', 'Encerrado',
        DATE '2024-04-22', DATE '2024-04-26', DATE '2024-05-02', DATE '2024-12-31', NULL,
        'FORNECIMENTO', 'BENS_E_OBRAS', 'DISPENSA',
        'Fornecimento de material de consumo para o Observatório de Dados de Hipátia de Alexandria.'),
    (3, 2024, 'SMFCT', '6074202400020060', 'Encerrado',
        DATE '2024-06-10', DATE '2024-06-14', DATE '2024-06-17', DATE '2025-03-31', NULL,
        'FORNECIMENTO', 'BENS_E_OBRAS', 'DISPENSA',
        'Fornecimento de passagens para o encontro de estudos sobre o Estoicismo e a ética de Spinoza.'),
    (4, 2024, 'SMFCT', '6074202400020070', 'Encerrado',
        DATE '2024-08-01', DATE '2024-08-06', DATE '2024-08-12', DATE '2025-06-30', NULL,
        'SERVICOS_CONTINUOS', 'SERVICOS', 'LICITACAO',
        'Prestação de serviços de apoio técnico e instrutoria em oficinas sobre a Esfera Pública, com referência a Simone de Beauvoir.'),
    (5, 2024, 'FMEACA', '6074202400020080', 'Encerrado',
        DATE '2024-09-23', DATE '2024-09-27', DATE '2024-10-01', DATE '2025-09-30', NULL,
        'FORNECIMENTO', 'BENS_E_OBRAS', 'LICITACAO',
        'Fornecimento de equipamentos e material permanente para o laboratório do Problema da Parada de Turing.'),
    (6, 2024, 'FMEACA', '6074202400020033', 'Vigente',
        DATE '2024-01-22', DATE '2024-01-26', DATE '2024-02-01', NULL, 240,
        'OBRAS_ENGENHARIA', 'BENS_E_OBRAS', 'LICITACAO',
        'Obras e instalações do Centro de Computação Aberta, com projeto guiado pela Substituição de Liskov de Barbara Liskov.'),
    (1, 2025, 'SMFCT', '6074202500020022', 'Vigente',
        DATE '2025-01-02', DATE '2025-01-06', DATE '2025-01-06', NULL, 180,
        'FORNECIMENTO', 'BENS_E_OBRAS', 'LICITACAO',
        'Fornecimento de passagens para o simpósio sobre o Projeto Mariposa 1947 e o legado de Edsger Dijkstra.'),
    (2, 2025, 'FMEACA', '6074202500020100', 'Encerrado',
        DATE '2025-03-03', DATE '2025-03-07', DATE '2025-03-10', DATE '2026-03-31', NULL,
        'SERVICOS_CONTINUOS', 'SERVICOS', 'LICITACAO',
        'Serviços técnicos especializados de análise de canais e codificação com base na Teoria da Informação de Claude Shannon.'),
    (3, 2025, 'FMEACA', '6074202500020110', 'Encerrado',
        DATE '2025-04-22', DATE '2025-04-28', DATE '2025-05-02', DATE '2026-08-31', NULL,
        'SERVICOS_CONTINUOS', 'SERVICOS', 'DISPENSA',
        'Prestação de serviços de diárias para equipes de engenharia de software de voo, inspirada no programa Apollo de Margaret Hamilton.'),
    (4, 2025, 'SMFCT', '6074202500020120', 'Vigente',
        DATE '2025-06-09', DATE '2025-06-13', DATE '2025-06-16', NULL, 45,
        'FORNECIMENTO', 'BENS_E_OBRAS', 'LICITACAO',
        'Fornecimento de material de consumo para oficinas do algoritmo de Caminho Mínimo de Edsger Dijkstra.'),
    (5, 2025, 'SMFCT', '6074202500020130', 'Vigente',
        DATE '2025-08-04', DATE '2025-08-08', DATE '2025-08-11', NULL, 90,
        'SERVICOS_CONTINUOS', 'SERVICOS', 'LICITACAO',
        'Serviços de apoio técnico e instrutoria em arquitetura de software segundo a Substituição de Liskov.'),
    (6, 2025, 'FMEACA', '6074202500020140', 'Vigente',
        DATE '2025-09-22', DATE '2025-09-26', DATE '2025-10-01', NULL, 60,
        'FORNECIMENTO', 'BENS_E_OBRAS', 'LICITACAO',
        'Fornecimento de equipamentos para a bancada de depuração do Projeto Mariposa 1947 de Grace Hopper.'),
    (7, 2025, 'FMEACA', '6074202500020150', 'Vigente',
        DATE '2025-10-27', DATE '2025-10-31', DATE '2025-11-03', NULL, 150,
        'SERVICOS_CONTINUOS', 'SERVICOS', 'DISPENSA',
        'Serviços técnicos especializados de auditoria ética de sistemas com base no Imperativo Categórico de Kant.'),
    (1, 2026, 'SMFCT', '6074202600019360', 'Vigente',
        DATE '2026-01-02', DATE '2026-01-05', DATE '2026-01-05', NULL, 30,
        'SERVICOS_CONTINUOS', 'SERVICOS', 'LICITACAO',
        'Contratação de serviços técnicos especializados para auditoria de decidibilidade de rotinas de software, inspirada no Problema da Parada de Turing.'),
    (2, 2026, 'FMEACA', '6074202600018431', 'Vigente',
        DATE '2026-01-12', DATE '2026-01-15', DATE '2026-01-19', NULL, 90,
        'SERVICOS_CONTINUOS', 'SERVICOS', 'LICITACAO',
        'Contratação de serviços técnicos para documentação e preservação da Máquina Analítica de Ada Lovelace em formato aberto.'),
    (3, 2026, 'FMEACA', '6074202600019488', 'Vigente',
        DATE '2026-01-30', DATE '2026-02-03', DATE '2026-02-05', NULL, 30,
        'FORNECIMENTO', 'BENS_E_OBRAS', 'LICITACAO',
        'Fornecimento de passagens e deslocamentos para ciclo de seminários sobre a Teoria da Informação de Claude Shannon.'),
    (4, 2026, 'SMFCT', '6074202600019720', 'Vigente',
        DATE '2026-04-06', DATE '2026-04-10', DATE '2026-04-13', NULL, 60,
        'FORNECIMENTO', 'BENS_E_OBRAS', 'LICITACAO',
        'Fornecimento de equipamentos para laboratório de programação em linguagem C, em homenagem a Dennis Ritchie.'),
    (5, 2026, 'SMFCT', '6074202600020160', 'Vigente',
        DATE '2026-06-01', DATE '2026-06-05', DATE '2026-06-08', NULL, 120,
        'FORNECIMENTO', 'BENS_E_OBRAS', 'LICITACAO',
        'Fornecimento de material de consumo para oficinas de debate na Esfera Pública de Hannah Arendt.')
) AS v (seq_ano, ano_contrato, sigla_orgao, cod_processo, situacao,
        data_assinatura, data_publicacao, data_inicio_vigencia, data_fim_fixa, dias_fim,
        cod_tipo, cod_categoria, cod_origem, objeto)
JOIN dw_smdhc.d_empresa AS em
  ON em.ano_exercicio = v.ano_contrato
 AND em.cod_empresa = '99'
JOIN dw_smdhc.d_orgao AS o
  ON o.sk_empresa = em.sk_empresa
 AND o.ano_exercicio = v.ano_contrato
 AND o.sigla_orgao = v.sigla_orgao
JOIN dw_smdhc.d_tipo_contrato AS t
  ON t.cod_tipo_contrato = v.cod_tipo
JOIN dw_smdhc.d_categoria_contrato AS c
  ON c.cod_categoria_contrato = v.cod_categoria
JOIN dw_smdhc.d_origem_contrato AS oc
  ON oc.cod_origem_contrato = v.cod_origem
ORDER BY v.ano_contrato, v.seq_ano;

-- =====================================================================================
--    8.2 f_contrato_evento (8) e f_contrato_snapshot (18).
--
--    Ordem. Os eventos entram ANTES do snapshot, porque valor_aditamentos, valor_reajustes e
--    valor_anulacao do snapshot são lidos de f_contrato_evento (soma de valor por tipo). Assim o
--    VALUES de eventos é a única fonte desses três valores e a coerência entre fato e eventos
--    vale por construção. Nenhuma das duas tabelas tem FK uma para a outra.
--
--    Contexto (trg_fcs_contexto e trg_fce_contexto, validar_contexto_fato). Os dois fatos aceitam
--    os endpoints 'contratos', 'PAINEL_CONTRATOS' e 'CADASTRO_CONTRATOS'. Todos usam a carga
--    SOF_API e a requisição 'contratos' do ano_contrato do contrato (anoContrato 2024, 2025 ou
--    2026, seção 5), resolvidas por origem, endpoint e parametros ->> 'anoContrato'. Nenhum
--    id_carga, id_requisicao ou sk_* é escrito à mão: o contrato sai de d_contrato por
--    nk_contrato. Nenhuma das duas tabelas tem gatilho de ano (validar_ano_referencias só vale
--    para d_contrato, da seção 8.1). O snapshot cobre 6, 7 e 5 contratos nos três anos, o
--    qtd_registros já gravado nas requisições 'contratos'; f_contrato_evento não entra nessa
--    contagem, e nenhum UPDATE é necessário.
--
--    Leitura pelas views. vw_contrato_snapshot_atual (DISTINCT ON contrato, origem e
--    ordinal_registro, só requisição 'OK' e carga SUCESSO ou PARCIAL) mantém as 18 linhas,
--    1 por contrato (ordinal_registro 1, uq_fcs_snapshot). vw_contrato_atual expõe valor_*
--    desse fato; /contratos e /sei calculam valor atual = principal + aditamentos + reajustes -
--    anulação (db/repositorios/dashboard.py, _valor_atual_contrato; services/dashboard_processos.py,
--    valor_atual_contrato),
--    com nulo valendo zero. As quatro parcelas ficam não nulas em todo contrato (0.00 quando não
--    há evento). vw_contrato_evento lê f_contrato_evento pela view canônica (DISTINCT ON
--    contrato, origem e nk_evento) e a tela /contratos mostra tipo_evento, data_evento,
--    tipo_aditamento, valor e descricao.
--
--    Valores do snapshot (R13.10 a R13.12).
--      valor_principal e valor_assinado = principal da tabela do VALUES (de R$ 80.000 a
--        R$ 4.000.000; 18 valores da especificação da seção 8.1).
--      valor_aditamentos, valor_reajustes e valor_anulacao = soma de f_contrato_evento.valor dos
--        eventos ADITAMENTO, REAJUSTE e ANULACAO do contrato (0.00 sem evento).
--      valor_total_empenhado, valor_anulado_empenho, valor_empenhado_liquido, valor_liquidado e
--        valor_pago = somas, sobre os empenhos do processo do contrato (d_empenho.cod_processo),
--        de val_total_empenhado, val_anulado_empenho, val_empenhado_liquido, liquidado total
--        (val_liquidado + val_liquidado_restos) e pago total (val_pago_exercicio +
--        val_pago_restos), com nulo valendo zero, lidas de f_empenho_snapshot_mensal (7.2).
--        Cada processo tem um só contrato, então a igualdade exata de R13.12 vale por construção.
--      As demais colunas (prazo_meses, dias_reajuste, data_inicial_ultimo_reajuste,
--        valor_anual_*, valor_caf, valor_total e cod_evento_sof) ficam nulas, de propósito: nenhuma
--        regra as exige e prazo_meses dos vigentes dependeria de CURRENT_DATE (R15.10).
--      Cadeia conferida à mão contra os principais abaixo: valor_pago <= valor_liquidado <=
--        valor_empenhado_liquido <= valor atual, e todo valor atual < R$ 10 bilhões. O menor
--        principal (CT-2025-003, R$ 80.000) cobre o empenhado líquido do processo (R$ 65.000).
--
--    Eventos (8, de 3 a 10; 4 contratos, os dos processos 1, 2, 3 e 7, que dão ao menos 3
--    contratos distintos, R13.13). Tipos ADITAMENTO (3), REAJUSTE (2), HISTORICO (2) e
--    ANULACAO (1), todos aceitos por chk_fce_tipo. Datas fixas, depois da assinatura e do
--    início da vigência do contrato, antes de 2026-12-01 (Data_Extracao_Seed) e dentro da
--    vigência (os vigentes terminam em CURRENT_DATE + 30 ou mais, com CURRENT_DATE >= 2026-12-01
--    pela premissa do cabeçalho). Todas existem em d_tempo (fk_fce_data). valor e descricao não
--    nulos; HISTORICO tem valor 0.00 e não altera o valor atual. Descrições sem dígitos.
--      CT-2026-001 (proc. 1, principal 480.000):   aditamento 48.000 e reajuste 12.000
--                  -> valor atual 540.000
--      CT-2026-002 (proc. 2, principal 220.000):   histórico 0 e aditamento 22.000
--                  -> valor atual 242.000
--      CT-2026-003 (proc. 3, principal 360.000):   histórico 0 e reajuste 18.000
--                  -> valor atual 378.000
--      CT-2026-004 (proc. 7, principal 1.480.000): aditamento 74.000 e anulação 14.800
--                  -> valor atual 1.539.200
--
--    Nesta seção: nk_evento = 'EV-' || nk_contrato || '-' || sequência com 2 dígitos (único por
--    contrato, uq_fce_evento). hash_registro = SHA-512 hexadecimal de nk_contrato, sequência,
--    tipo e data do evento (e, no snapshot, de nk_contrato e data_referencia). extraido_em fixo
--    em 2026-12-01 06:20 -03, dentro da janela da carga SOF_API (06:10 a 06:25), como os fatos
--    de 7.2 e 7.3. data_referencia = 2026-12-01 (Data_Extracao_Seed, existente em d_tempo).
--    Nenhum texto tem CPF nem sequência de 11 dígitos. sk_fato_contrato e sk_evento são
--    GENERATED ALWAYS e ficam fora dos INSERT.
--
--    Contagens esperadas: f_contrato_evento 8 e f_contrato_snapshot 18 (6 de 2024, 7 de 2025 e
--    5 de 2026). Totais de f_contrato_snapshot (R$): valor_principal 8.683.000,00; valor_aditamentos
--    144.000,00; valor_reajustes 30.000,00; valor_anulacao 14.800,00 (valor atual 8.842.200,00);
--    valor_total_empenhado 1.492.500,00; valor_anulado_empenho 10.000,00 (só CT-2026-002);
--    valor_empenhado_liquido 1.482.500,00; valor_liquidado 1.151.650,00; valor_pago 897.400,00.
-- =====================================================================================

-- f_contrato_evento: 8 eventos dos contratos CT-2026-001 a CT-2026-004.
INSERT INTO dw_smdhc.f_contrato_evento
    (sk_contrato, id_carga, id_requisicao, cod_origem_dado, nk_evento, tipo_evento, data_evento,
     tipo_aditamento, descricao, valor, hash_registro, extraido_em)
SELECT c.sk_contrato,
       ca.id_carga,
       rq.id_requisicao,
       'SOF_API',
       'EV-' || c.nk_contrato || '-' || lpad(v.seq::TEXT, 2, '0'),
       v.tipo_evento,
       v.data_evento,
       v.tipo_aditamento,
       v.descricao,
       v.valor,
       encode(sha512(convert_to(c.nk_contrato || '|' || v.seq || '|' || v.tipo_evento || '|'
                                || to_char(v.data_evento, 'YYYY-MM-DD'), 'UTF8')), 'hex'),
       TIMESTAMPTZ '2026-12-01 06:20:00-03'
FROM (VALUES
    -- nk_contrato, seq, tipo_evento, data_evento, tipo_aditamento, valor, descricao
    ('CT-2026-001', 1, 'ADITAMENTO', DATE '2026-06-15', 'Acréscimo quantitativo'::TEXT, 48000.00,
        'Aditamento para ampliar a auditoria de decidibilidade a novas rotinas de software, no espírito do Problema da Parada de Turing.'),
    ('CT-2026-001', 2, 'REAJUSTE',   DATE '2026-09-01', 'Reajuste de preços', 12000.00,
        'Reajuste de preços por variação do índice de custos de serviços técnicos especializados.'),
    ('CT-2026-002', 1, 'HISTORICO',  DATE '2026-03-02', NULL, 0.00,
        'Registro histórico: designação de gestor e fiscal para o contrato de preservação da Máquina Analítica de Ada Lovelace.'),
    ('CT-2026-002', 2, 'ADITAMENTO', DATE '2026-07-10', 'Acréscimo quantitativo', 22000.00,
        'Aditamento para incluir novos volumes de documentação da Máquina Analítica em formato aberto.'),
    ('CT-2026-003', 1, 'HISTORICO',  DATE '2026-05-12', NULL, 0.00,
        'Registro histórico: apostilamento de dotação orçamentária do ciclo de seminários sobre a Teoria da Informação de Shannon.'),
    ('CT-2026-003', 2, 'REAJUSTE',   DATE '2026-10-05', 'Reajuste de preços', 18000.00,
        'Reajuste de preços de passagens e deslocamentos conforme a variação de tarifas.'),
    ('CT-2026-004', 1, 'ADITAMENTO', DATE '2026-08-10', 'Acréscimo quantitativo', 74000.00,
        'Aditamento para ampliar o fornecimento de equipamentos do laboratório de programação em linguagem C de Dennis Ritchie.'),
    ('CT-2026-004', 2, 'ANULACAO',   DATE '2026-09-14', 'Supressão contratual', 14800.00,
        'Supressão de itens do fornecimento por mudança de especificação dos equipamentos do laboratório de linguagem C.')
) AS v (nk_contrato, seq, tipo_evento, data_evento, tipo_aditamento, valor, descricao)
JOIN dw_smdhc.d_contrato AS c
  ON c.nk_contrato = v.nk_contrato
JOIN dw_smdhc.controle_carga AS ca
  ON ca.cod_origem_dado = 'SOF_API'
JOIN dw_smdhc.etl_requisicao AS rq
  ON rq.id_carga = ca.id_carga
 AND rq.cod_endpoint = 'contratos'
 AND rq.parametros ->> 'anoContrato' = c.ano_contrato::TEXT
ORDER BY v.nk_contrato, v.seq;

-- f_contrato_snapshot: 18 linhas, 1 por contrato. Só o principal é literal; as demais parcelas
-- saem de f_contrato_evento (aditamentos, reajustes e anulação) e de f_empenho_snapshot_mensal
-- (empenhado, liquidado e pago do processo).
INSERT INTO dw_smdhc.f_contrato_snapshot
    (sk_contrato, id_carga, id_requisicao, cod_origem_dado, ordinal_registro,
     data_referencia, extraido_em, hash_registro,
     valor_principal, valor_aditamentos, valor_reajustes, valor_anulacao,
     valor_total_empenhado, valor_anulado_empenho, valor_empenhado_liquido,
     valor_liquidado, valor_pago, valor_assinado)
SELECT c.sk_contrato,
       ca.id_carga,
       rq.id_requisicao,
       'SOF_API',
       1,
       DATE '2026-12-01',
       TIMESTAMPTZ '2026-12-01 06:20:00-03',
       encode(sha512(convert_to(c.nk_contrato || '|2026-12-01', 'UTF8')), 'hex'),
       v.valor_principal,
       COALESCE(ev.aditamentos, 0.00),
       COALESCE(ev.reajustes, 0.00),
       COALESCE(ev.anulacao, 0.00),
       COALESCE(emp.total_empenhado, 0.00),
       COALESCE(emp.anulado_empenho, 0.00),
       COALESCE(emp.empenhado_liquido, 0.00),
       COALESCE(emp.liquidado, 0.00),
       COALESCE(emp.pago, 0.00),
       v.valor_principal
FROM (VALUES
    -- nk_contrato, valor_principal (R$), processo, órgão e situação em parênteses
    ('CT-2024-001',  128000.00),   -- proc. 11, SMFCT, encerrado
    ('CT-2024-002',   96000.00),   -- proc. 12, SMFCT, encerrado
    ('CT-2024-003',   84000.00),   -- proc. 13, SMFCT, encerrado
    ('CT-2024-004',  310000.00),   -- proc. 14, SMFCT, encerrado
    ('CT-2024-005',  120000.00),   -- proc. 15, FMEACA, encerrado
    ('CT-2024-006', 3850000.00),   -- proc. 10, FMEACA, vigente
    ('CT-2025-001',  275000.00),   -- proc. 9, SMFCT, vigente
    ('CT-2025-002',  240000.00),   -- proc. 17, FMEACA, encerrado
    ('CT-2025-003',   80000.00),   -- proc. 18, FMEACA, encerrado
    ('CT-2025-004',  195000.00),   -- proc. 19, SMFCT, vigente
    ('CT-2025-005',  405000.00),   -- proc. 20, SMFCT, vigente
    ('CT-2025-006',   98000.00),   -- proc. 21, FMEACA, vigente
    ('CT-2025-007',   82000.00),   -- proc. 22, FMEACA, vigente
    ('CT-2026-001',  480000.00),   -- proc. 1, SMFCT, vigente, com eventos
    ('CT-2026-002',  220000.00),   -- proc. 2, FMEACA, vigente, com eventos
    ('CT-2026-003',  360000.00),   -- proc. 3, FMEACA, vigente, com eventos
    ('CT-2026-004', 1480000.00),   -- proc. 7, SMFCT, vigente, com eventos
    ('CT-2026-005',  180000.00)    -- proc. 23, SMFCT, vigente
) AS v (nk_contrato, valor_principal)
JOIN dw_smdhc.d_contrato AS c
  ON c.nk_contrato = v.nk_contrato
JOIN dw_smdhc.controle_carga AS ca
  ON ca.cod_origem_dado = 'SOF_API'
JOIN dw_smdhc.etl_requisicao AS rq
  ON rq.id_carga = ca.id_carga
 AND rq.cod_endpoint = 'contratos'
 AND rq.parametros ->> 'anoContrato' = c.ano_contrato::TEXT
LEFT JOIN LATERAL (
    SELECT SUM(e.valor) FILTER (WHERE e.tipo_evento = 'ADITAMENTO') AS aditamentos,
           SUM(e.valor) FILTER (WHERE e.tipo_evento = 'REAJUSTE')   AS reajustes,
           SUM(e.valor) FILTER (WHERE e.tipo_evento = 'ANULACAO')   AS anulacao
    FROM dw_smdhc.f_contrato_evento AS e
    WHERE e.sk_contrato = c.sk_contrato
      AND e.id_carga = ca.id_carga
) AS ev ON TRUE
LEFT JOIN LATERAL (
    SELECT SUM(f.val_total_empenhado)  AS total_empenhado,
           SUM(f.val_anulado_empenho)  AS anulado_empenho,
           SUM(f.val_empenhado_liquido) AS empenhado_liquido,
           SUM(f.val_liquidado + COALESCE(f.val_liquidado_restos, 0))  AS liquidado,
           SUM(f.val_pago_exercicio + COALESCE(f.val_pago_restos, 0))  AS pago
    FROM dw_smdhc.d_empenho AS de
    JOIN dw_smdhc.f_empenho_snapshot_mensal AS f
      ON f.sk_empenho = de.sk_empenho
    WHERE de.cod_processo = c.cod_processo
) AS emp ON TRUE
ORDER BY c.ano_contrato, c.nk_contrato;

-- =====================================================================================
--    8.3 Ponte b_contrato_credor (22 vínculos) e pontes que ficam vazias.
--
--    Regra (fonte de verdade: a especificação da seção 8.1, coluna "credores"). Os vínculos são
--    EXATAMENTE os 22 listados abaixo, um VALUES literal de (nk_contrato, CNPJ do credor). Não há
--    SELECT DISTINCT sobre os empenhos do processo: cada processo tem de 2 a 6 Credor_PJ com
--    empenho (por exemplo, o processo 10 tem 6), e uma derivação ampla ligaria todos eles e
--    passaria muito de 2 vínculos por contrato. A lista fixa 1 vínculo por contrato (14
--    contratos) ou 2 vínculos (CT-2024-006, CT-2026-001, CT-2026-002 e CT-2026-003), o que dá
--    14 + 4 x 2 = 22 vínculos. A contagem é 22.
--
--    Cobertura. Todo contrato tem 1 ou 2 vínculos (R13.3), então cnpjs_credores e
--    credores_pessoa_juridica de vw_contrato_atual nunca ficam nulos. 17 Credor_PJ distintos
--    ficam ligados a contratos (R13.4 pede ao menos 8): os # 4 a 12 e 14 a 21 da seção 4.3; só o
--    # 13 (Pólis Aberta) fica sem contrato. Credor_PF (# 2 e 3) e Credor_Folha (# 1) não entram:
--    a PF teria cnpjs_credores nulo (exibir_cnpj_publico devolve NULL para 11 dígitos, e o
--    mascaramento a esconde) e a Folha não tem contrato (processo 29, sem contrato na 8.1).
--    Cada vínculo foi conferido contra a especificação de empenhos da seção 7.2: o credor tem
--    ao menos 1 empenho no mesmo cod_processo do contrato. O bloco DO ao final repete essa
--    conferência e a contagem em cima dos dados inseridos.
--
--    Colunas. NOT NULL sem DEFAULT: sk_contrato, sk_credor, cod_origem_dado e id_carga.
--    sk_contrato sai de d_contrato por nk_contrato; sk_credor sai de d_credor pelo documento
--    (num_cpf_cnpj) da versão ativa; id_carga é o da carga SOF_API, resolvido por origem
--    (SUCESSO, finalizada, mesma origem do f_contrato_snapshot: condição de vw_contrato_atual,
--    DDL L4091 a L4169, JOIN em controle_carga por id_carga e origem, status SUCESSO ou
--    PARCIAL). cod_origem_dado = 'SOF_API' e ativo = TRUE (DEFAULT, escrito de forma
--    explícita). valido_de fixo em 2026-12-01 06:20 -03, depois da assinatura de todos os
--    contratos, valido_ate e id_carga_fim nulos (chk_bcc_validade, chk_bcc_ativo e
--    chk_bcc_carga_fim: ativo exige os dois nulos). sk_contrato_credor é GENERATED ALWAYS e
--    fica fora do INSERT.
--
--    Restrições conferidas. uq_bcc_ativo (sk_contrato, sk_credor, cod_origem_dado) onde ativo:
--    nenhum par se repete na lista (o mesmo credor aparece em contratos diferentes, o que é
--    permitido: # 4, 5, 11, 17 e 20 têm 2 contratos cada). trg_bcc_sem_sobreposicao
--    (validar_intervalo_ponte, DDL L2321 a L2406) só compara linhas com a mesma tripla
--    contrato, credor e origem, então sem repetição não há sobreposição. FKs: fk_bcc_contrato,
--    fk_bcc_credor, fk_bcc_carga_origem (id_carga, cod_origem_dado) e fk_bcc_carga_fim (nula).
--    A ponte não tem gatilho de ano nem de contexto.
--
--    Consumo. vw_contrato_atual agrega os CNPJs por contrato e origem com string_agg (separador
--    '; ') e é o que dashboard_fornecedores.py (consulta_contratos_por_cnpj, via
--    string_to_array(cnpjs_credores, '; ')) e a tela /contratos leem. Nenhum CNPJ de PF entra.
--
--    Pontes vazias, de propósito. b_dotacao_coordenacao, b_dotacao_politica, b_contrato_dotacao
--    e b_contrato_coordenacao ficam com 0 linhas: nenhuma das 22 views de api_smdhc as usa
--    (a coordenação e a política das dotações vêm de f_dotacao_sof_snapshot e do fato de
--    empenho). d_emenda fica só com o membro -1 (seção 3; decisão na seção 4.2). Estão no TRUNCATE e a
--    conferência de tabelas vazias da seção 1 cobre o estado inicial; a autoverificação (seção
--    9) e os comandos de verificação do rodapé conferem o estado final.
--
--    Contagem esperada: b_contrato_credor 22 (17 credores distintos, 18 contratos).
-- =====================================================================================

INSERT INTO dw_smdhc.b_contrato_credor
    (sk_contrato, sk_credor, cod_origem_dado, id_carga, id_carga_fim,
     valido_de, valido_ate, ativo)
SELECT c.sk_contrato,
       cr.sk_credor,
       'SOF_API',
       ca.id_carga,
       NULL,
       TIMESTAMPTZ '2026-12-01 06:20:00-03',
       NULL,
       TRUE
FROM (VALUES
    -- nk_contrato, CNPJ do credor (# da seção 4.3), processo do contrato
    ('CT-2024-001', '99000005000181'),   -- #8,  proc. 11
    ('CT-2024-002', '99000008000115'),   -- #11, proc. 12
    ('CT-2024-003', '99000011000139'),   -- #14, proc. 13
    ('CT-2024-004', '99000014000172'),   -- #17, proc. 14
    ('CT-2024-005', '99000017000106'),   -- #20, proc. 15
    ('CT-2024-006', '99000003000192'),   -- #6,  proc. 10
    ('CT-2024-006', '99000004000137'),   -- #7,  proc. 10
    ('CT-2025-001', '99000007000170'),   -- #10, proc. 9
    ('CT-2025-002', '99000012000183'),   -- #15, proc. 17
    ('CT-2025-003', '99000015000117'),   -- #18, proc. 18
    ('CT-2025-004', '99000001000101'),   -- #4,  proc. 19
    ('CT-2025-005', '99000002000148'),   -- #5,  proc. 20
    ('CT-2025-006', '99000006000126'),   -- #9,  proc. 21
    ('CT-2025-007', '99000008000115'),   -- #11, proc. 22
    ('CT-2026-001', '99000013000128'),   -- #16, proc. 1
    ('CT-2026-001', '99000014000172'),   -- #17, proc. 1
    ('CT-2026-002', '99000016000161'),   -- #19, proc. 2
    ('CT-2026-002', '99000017000106'),   -- #20, proc. 2
    ('CT-2026-003', '99000001000101'),   -- #4,  proc. 3
    ('CT-2026-003', '99000002000148'),   -- #5,  proc. 3
    ('CT-2026-004', '99000009000160'),   -- #12, proc. 7
    ('CT-2026-005', '99000018000150')    -- #21, proc. 23
) AS v (nk_contrato, num_cpf_cnpj)
JOIN dw_smdhc.d_contrato AS c
  ON c.nk_contrato = v.nk_contrato
JOIN dw_smdhc.d_credor AS cr
  ON cr.num_cpf_cnpj = v.num_cpf_cnpj
 AND cr.versao_ativa
JOIN dw_smdhc.controle_carga AS ca
  ON ca.cod_origem_dado = 'SOF_API'
 AND ca.status = 'SUCESSO'
ORDER BY v.nk_contrato, v.num_cpf_cnpj;

-- Conferência local da ponte (não substitui a autoverificação da seção 9): o JOIN acima
-- descartaria em silêncio um vínculo cujo contrato ou credor não existisse, então o bloco
-- confere a contagem, o credor PJ com empenho no processo e o vazio das outras 4 pontes.
DO $$
DECLARE
    v_ligacoes   BIGINT;
    v_sem_empenho BIGINT;
    v_pf_folha   BIGINT;
    v_sem_ponte  BIGINT;
    v_distintos  BIGINT;
    v_vazias     BIGINT;
    v_emenda     BIGINT;
BEGIN
    SELECT count(*) INTO v_ligacoes FROM dw_smdhc.b_contrato_credor;
    IF v_ligacoes <> 22 THEN
        RAISE EXCEPTION 'b_contrato_credor: % linhas, esperado 22', v_ligacoes;
    END IF;

    SELECT count(*) INTO v_sem_empenho
    FROM dw_smdhc.b_contrato_credor AS b
    JOIN dw_smdhc.d_contrato AS c ON c.sk_contrato = b.sk_contrato
    WHERE NOT EXISTS (
        SELECT 1
        FROM dw_smdhc.d_empenho AS e
        JOIN dw_smdhc.f_empenho_snapshot_mensal AS f ON f.sk_empenho = e.sk_empenho
        WHERE e.cod_processo = c.cod_processo
          AND f.sk_credor = b.sk_credor
    );
    IF v_sem_empenho > 0 THEN
        RAISE EXCEPTION 'b_contrato_credor: % vinculos sem empenho do credor no processo', v_sem_empenho;
    END IF;

    SELECT count(*) INTO v_pf_folha
    FROM dw_smdhc.b_contrato_credor AS b
    JOIN dw_smdhc.d_credor AS cr ON cr.sk_credor = b.sk_credor
    WHERE cr.txt_tipo_natureza <> 'J' OR length(cr.num_cpf_cnpj) <> 14
       OR cr.num_cpf_cnpj = '99000019000103';
    IF v_pf_folha > 0 THEN
        RAISE EXCEPTION 'b_contrato_credor: % vinculos com credor PF ou Folha', v_pf_folha;
    END IF;

    SELECT count(*) INTO v_sem_ponte
    FROM dw_smdhc.d_contrato AS c
    WHERE c.sk_contrato <> -1
      AND NOT EXISTS (SELECT 1 FROM dw_smdhc.b_contrato_credor AS b WHERE b.sk_contrato = c.sk_contrato);
    IF v_sem_ponte > 0 THEN
        RAISE EXCEPTION 'b_contrato_credor: % contratos sem vinculo', v_sem_ponte;
    END IF;

    SELECT count(DISTINCT sk_credor) INTO v_distintos FROM dw_smdhc.b_contrato_credor;
    IF v_distintos < 8 THEN
        RAISE EXCEPTION 'b_contrato_credor: % credores distintos, esperado 8 ou mais', v_distintos;
    END IF;

    SELECT (SELECT count(*) FROM dw_smdhc.b_dotacao_coordenacao)
         + (SELECT count(*) FROM dw_smdhc.b_dotacao_politica)
         + (SELECT count(*) FROM dw_smdhc.b_contrato_dotacao)
         + (SELECT count(*) FROM dw_smdhc.b_contrato_coordenacao)
      INTO v_vazias;
    IF v_vazias <> 0 THEN
        RAISE EXCEPTION 'pontes que deveriam ficar vazias tem % linhas', v_vazias;
    END IF;

    SELECT count(*) INTO v_emenda FROM dw_smdhc.d_emenda WHERE sk_emenda <> -1;
    IF v_emenda <> 0 THEN
        RAISE EXCEPTION 'd_emenda tem % linhas alem do membro -1', v_emenda;
    END IF;
END;
$$;

-- =====================================================================================
-- 9. AUTOVERIFICAÇÃO (bloco único DO, depois do último INSERT e antes do COMMIT)
--
--    9.1 Checagens de coerência numérica, blocos 1 a 8 abaixo.
--    9.2 Checagens de identidade e LGPD, blocos 9 a 16 abaixo.
--    9.3 Checagens de estrutura, volume e views, mais o RAISE NOTICE final, blocos 17 a 27
--        abaixo, neste mesmo bloco DO e antes do END;. O COMMIT vem logo depois do bloco DO
--        (seção 10). Nos comentários do bloco DO, "bloco N" é o número do bloco abaixo e
--        "seção N" é a seção do arquivo (1 a 10).
--
--    Molde de cada checagem: agregação que conta as linhas em desacordo (nenhum laço) e, se a
--    contagem não for zero, RAISE EXCEPTION com o nome da checagem, o valor encontrado e o
--    esperado. As linhas em desacordo são listadas só por nk_* (dotação, empenho, reserva,
--    compromisso, contrato, evento) ou por códigos de negócio (ano/mês/sigla do órgão, ano e
--    cod_empenho), no máximo 10 por mensagem. Nunca por num_cpf_cnpj nem por outro documento,
--    e as mensagens são ASCII. Cada RAISE tem tantos % quantos argumentos.
--
--    Regras de várias linhas usam CROSS JOIN LATERAL (VALUES (regra, violação)): cada linha da
--    view gera uma linha por regra, e o GROUP BY devolve a primeira regra (ordem alfabética)
--    que alguma linha viola. Comparações de igualdade usam IS DISTINCT FROM, para que um valor
--    nulo seja violação, e desigualdades usam NOT COALESCE(condição, FALSE), pelo mesmo motivo.
--
--    Ordem: 1 contagem de linhas; 2 dotação (R8.7 a R8.10, propriedades 1 e 2); 3 despesa SOF
--    (R9.4 a R9.7, propriedades 5 e 6); 4 empenho (R12.9 e R12.10, propriedades 7 e 9); 5
--    dotação x empenho e reserva (R12.16, propriedade 8); 6 reservas, liquidações e
--    compromissos (R14.2 a R14.6, propriedade 16); 7 contratos, eventos e datas (R13.6 a
--    R13.13, R15.3 e R15.4, propriedades 12, 13 e 14); 8 competência única por exercício
--    (R8.6, R12.2 e R14.3, propriedade 3, só a unicidade por exercício).
--
--    Leitura das views. As regras de coerência leem as views públicas de api_smdhc, que é o
--    que as telas leem. Só duas checagens leem tabelas de dw_smdhc, porque a view não expõe a
--    chave: o vínculo empenho e reserva -> dotação (sk_dotacao do fato) e o credor do
--    compromisso (sk_credor). O valor liquidado total de um empenho é val_liquidado mais
--    val_liquidado_restos e o pago total é val_pago_exercicio mais val_pago_restos, com nulo
--    valendo zero, como em liquidado_da_linha e pago_da_linha de dashboard_processos.py.
--
--    Datas e CURRENT_DATE (propriedade 12): os contratos vigentes têm fim de vigência de 30 a
--    240 dias depois de CURRENT_DATE; os encerrados têm fim anterior a 2026-12-01 e a
--    CURRENT_DATE. Vale a premissa de aplicação do cabeçalho (a partir de 2026-12-01).
-- =====================================================================================

DO $$
DECLARE
    v_n     BIGINT;    -- linhas em desacordo, ou contagem encontrada
    v_lista TEXT;      -- até 10 chaves nk_* ou códigos de negócio das linhas em desacordo
    v_regra TEXT;      -- nome da regra, do grupo ou da tabela que falhou
    v_a     NUMERIC;   -- valor encontrado, quando a regra compara valores
    v_b     NUMERIC;   -- valor esperado
    v_c     NUMERIC;   -- terceiro valor (comparação entre anos)
    v_reg   RECORD;    -- linha de um laço sobre catálogo (colunas de texto, views) da seção 9.2
    v_cols  INT;       -- quantas colunas ou views o laço percorreu (evita passar por vacuidade)
    v_cpfs  TEXT[];    -- os 2 CPFs dos Credor_PF, só em memória, nunca em mensagem
    v_txt   TEXT;      -- SQLSTATE de uma view que falhou ao ser lida
    v_cont  JSONB := '{}'::JSONB;   -- linhas de cada tabela base de dw_smdhc, por nome (bloco 18)
    v_tot   BIGINT;    -- linhas fora de d_tempo (limite de 3000, R24.1)
BEGIN
    -- =================================================================================
    -- 9.1 COERÊNCIA NUMÉRICA, blocos 1 a 8. Propriedades 1, 2, 5, 6, 7, 8, 9, 13, 14 e 16.
    -- =================================================================================
    -- ---------------------------------------------------------------------------------
    -- Bloco 1. Contagem de linhas. Também evita que as regras abaixo passem por vacuidade.
    --    R8.1 (18 a 22 dotações), R9.1 (12 linhas mínimas, 12 meses x 2 anos x 2 órgãos no
    --    máximo), R12.1 (80 a 120 empenhos), R13.1 (15 a 20 contratos), R13.13 (3 a 10
    --    eventos) e R14.1 (3 a 10 reservas, liquidações e compromissos).
    -- ---------------------------------------------------------------------------------
    SELECT c.nome, c.n, c.minimo, c.maximo
      INTO v_regra, v_n, v_a, v_b
      FROM (VALUES
              ('vw_dotacao_atual',
               (SELECT count(*) FROM api_smdhc.vw_dotacao_atual), 18, 22),
              ('vw_despesa_sof',
               (SELECT count(*) FROM api_smdhc.vw_despesa_sof), 12, 48),
              ('vw_empenho_atual',
               (SELECT count(*) FROM api_smdhc.vw_empenho_atual), 80, 120),
              ('vw_reserva_atual',
               (SELECT count(*) FROM api_smdhc.vw_reserva_atual), 3, 10),
              ('vw_liquidacao',
               (SELECT count(*) FROM api_smdhc.vw_liquidacao), 3, 10),
              ('vw_compromisso_pagar_atual',
               (SELECT count(*) FROM api_smdhc.vw_compromisso_pagar_atual), 3, 10),
              ('vw_contrato_atual',
               (SELECT count(*) FROM api_smdhc.vw_contrato_atual), 15, 20),
              ('vw_contrato_evento',
               (SELECT count(*) FROM api_smdhc.vw_contrato_evento), 3, 10)
           ) AS c (nome, n, minimo, maximo)
     WHERE c.n NOT BETWEEN c.minimo AND c.maximo
     ORDER BY c.nome
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [volume_linhas]: % tem % linha(s), esperado entre % e %',
            v_regra, v_n, v_a, v_b;
    END IF;

    -- Cada view expõe todas as linhas inseridas (R12.2, R14.3): 1 linha por empenho, reserva,
    -- liquidação, compromisso, contrato e evento, e 1 linha por nk_contrato em vw_contrato_atual.
    SELECT p.nome, p.exposto, p.inserido
      INTO v_regra, v_a, v_b
      FROM (VALUES
              ('vw_dotacao_atual x f_dotacao_sof_snapshot',
               (SELECT count(*) FROM api_smdhc.vw_dotacao_atual),
               (SELECT count(*) FROM dw_smdhc.f_dotacao_sof_snapshot)),
              ('vw_despesa_sof x f_despesa_sof_snapshot',
               (SELECT count(*) FROM api_smdhc.vw_despesa_sof),
               (SELECT count(*) FROM dw_smdhc.f_despesa_sof_snapshot)),
              ('vw_empenho_atual x d_empenho',
               (SELECT count(*) FROM api_smdhc.vw_empenho_atual),
               (SELECT count(*) FROM dw_smdhc.d_empenho WHERE sk_empenho <> -1)),
              ('f_empenho_snapshot_mensal x d_empenho',
               (SELECT count(*) FROM dw_smdhc.f_empenho_snapshot_mensal),
               (SELECT count(*) FROM dw_smdhc.d_empenho WHERE sk_empenho <> -1)),
              ('vw_reserva_atual x d_reserva',
               (SELECT count(*) FROM api_smdhc.vw_reserva_atual),
               (SELECT count(*) FROM dw_smdhc.d_reserva WHERE sk_reserva <> -1)),
              ('f_reserva_snapshot x d_reserva',
               (SELECT count(*) FROM dw_smdhc.f_reserva_snapshot),
               (SELECT count(*) FROM dw_smdhc.d_reserva WHERE sk_reserva <> -1)),
              ('vw_liquidacao x f_liquidacao',
               (SELECT count(*) FROM api_smdhc.vw_liquidacao),
               (SELECT count(*) FROM dw_smdhc.f_liquidacao)),
              ('vw_compromisso_pagar_atual x d_compromisso_pagar',
               (SELECT count(*) FROM api_smdhc.vw_compromisso_pagar_atual),
               (SELECT count(*) FROM dw_smdhc.d_compromisso_pagar WHERE sk_compromisso <> -1)),
              ('f_compromisso_pagar_snapshot x d_compromisso_pagar',
               (SELECT count(*) FROM dw_smdhc.f_compromisso_pagar_snapshot),
               (SELECT count(*) FROM dw_smdhc.d_compromisso_pagar WHERE sk_compromisso <> -1)),
              ('vw_contrato_atual x d_contrato',
               (SELECT count(*) FROM api_smdhc.vw_contrato_atual),
               (SELECT count(*) FROM dw_smdhc.d_contrato WHERE sk_contrato <> -1)),
              ('vw_contrato_atual (nk_contrato distintos) x d_contrato',
               (SELECT count(DISTINCT nk_contrato) FROM api_smdhc.vw_contrato_atual),
               (SELECT count(*) FROM dw_smdhc.d_contrato WHERE sk_contrato <> -1)),
              ('f_contrato_snapshot x d_contrato',
               (SELECT count(*) FROM dw_smdhc.f_contrato_snapshot),
               (SELECT count(*) FROM dw_smdhc.d_contrato WHERE sk_contrato <> -1)),
              ('vw_contrato_evento x f_contrato_evento',
               (SELECT count(*) FROM api_smdhc.vw_contrato_evento),
               (SELECT count(*) FROM dw_smdhc.f_contrato_evento))
           ) AS p (nome, exposto, inserido)
     WHERE p.exposto <> p.inserido
     ORDER BY p.nome
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [linhas_expostas]: % tem % linha(s), esperado % (as linhas inseridas)',
            v_regra, v_a, v_b;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 2. Dotações de 2026 (vw_dotacao_atual): propriedades 1 e 2, R8.1 a R8.5, R8.7 a R8.10.
    -- ---------------------------------------------------------------------------------

    -- 2.1 Só dotações de 2026 (R8.1, R8.6).
    SELECT count(*), array_to_string((array_agg(d.nk_dotacao ORDER BY d.nk_dotacao))[1:10], ', ')
      INTO v_n, v_lista
      FROM api_smdhc.vw_dotacao_atual AS d
     WHERE d.ano_execucao IS DISTINCT FROM 2026;
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [dotacao_fora_de_2026]: % linha(s) de vw_dotacao_atual com ano_execucao diferente de 2026, esperado 0. Dotacoes: %',
            v_n, v_lista;
    END IF;

    -- 2.2 Invariante_Saldo em 100% das dotações, sem tolerância (R8.7, R23.3).
    SELECT count(*), array_to_string((array_agg(d.nk_dotacao ORDER BY d.nk_dotacao))[1:10], ', ')
      INTO v_n, v_lista
      FROM api_smdhc.vw_dotacao_atual AS d
     WHERE d.vl_saldo_dotacao IS DISTINCT FROM
           d.vl_orcado_atualizado - d.vl_congelado_liquido
           - d.vl_empenhado_liquido - d.vl_reservado_liquido;
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [saldo_dotacao]: % linha(s) de vw_dotacao_atual com vl_saldo_dotacao diferente de orcado atualizado - congelado liquido - empenhado liquido - reservado liquido, esperado 0. Dotacoes: %',
            v_n, v_lista;
    END IF;

    -- 2.3 As demais Regras_Coerencia_Dotacao (R8.8) e as 19 colunas monetárias preenchidas (R8.9).
    SELECT r.regra, count(*),
           array_to_string((array_agg(d.nk_dotacao ORDER BY d.nk_dotacao))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM api_smdhc.vw_dotacao_atual AS d
     CROSS JOIN LATERAL (VALUES
            ('suplementado_liquido',
             d.vl_suplementado_liquido IS DISTINCT FROM
             d.vl_suplementado + d.vl_credito_especial + d.vl_credito_extraordinario - d.vl_reduzido),
            ('orcado_atualizado',
             d.vl_orcado_atualizado IS DISTINCT FROM d.vl_orcado_ano + d.vl_suplementado_liquido),
            ('congelado_liquido',
             d.vl_congelado_liquido IS DISTINCT FROM d.vl_congelado + d.vl_bloqueado_decreto),
            ('descongelado',
             d.vl_descongelado IS DISTINCT FROM d.vl_orcado_atualizado - d.vl_congelado),
            ('disponivel',
             d.vl_disponivel IS DISTINCT FROM d.vl_orcado_atualizado - d.vl_congelado_liquido),
            ('empenhado_liquido',
             d.vl_empenhado_liquido IS DISTINCT FROM
             d.vl_total_empenhado_bruto - d.vl_total_cancelado_empenho),
            ('cadeia_pago_liquidado_empenhado',
             NOT COALESCE(0 <= d.vl_pago_exercicio
                          AND d.vl_pago_exercicio <= d.vl_liquidado
                          AND d.vl_liquidado <= d.vl_empenhado_liquido, FALSE)),
            ('saldo_negativo', NOT COALESCE(d.vl_saldo_dotacao >= 0, FALSE)),
            ('reservado_liquido_negativo', NOT COALESCE(d.vl_reservado_liquido >= 0, FALSE)),
            ('congelado_liquido_negativo', NOT COALESCE(d.vl_congelado_liquido >= 0, FALSE)),
            ('coluna_monetaria_nula',
             num_nulls(d.vl_orcado_ano, d.vl_suplementado, d.vl_credito_especial,
                       d.vl_credito_extraordinario, d.vl_reduzido, d.vl_suplementado_liquido,
                       d.vl_orcado_atualizado, d.vl_congelado, d.vl_bloqueado_decreto,
                       d.vl_descongelado, d.vl_congelado_liquido, d.vl_disponivel,
                       d.vl_reservado_liquido, d.vl_total_empenhado_bruto,
                       d.vl_total_cancelado_empenho, d.vl_empenhado_liquido, d.vl_liquidado,
                       d.vl_pago_exercicio, d.vl_saldo_dotacao) > 0)
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [coerencia_dotacao_%]: % linha(s) de vw_dotacao_atual em desacordo com a regra, esperado 0. Dotacoes: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 2.4 Classificação pela Regra_Classificacao (emenda, depois cod_grupo = '1', depois
    --     atividade) coerente com ind_emnd_orcm e com o PA iniciado por 9 (R8.3 a R8.5).
    SELECT r.regra, count(*),
           array_to_string((array_agg(d.nk_dotacao ORDER BY d.nk_dotacao))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM api_smdhc.vw_dotacao_atual AS d
     CROSS JOIN LATERAL (
            SELECT CASE WHEN d.is_emenda_parlamentar THEN 'Emendas'
                        WHEN d.cod_grupo = '1' THEN 'Folha'
                        ELSE 'Atividades' END AS grupo) AS g
     CROSS JOIN LATERAL (VALUES
            ('emenda_sem_indicador_S_ou_sem_PA_iniciado_por_9',
             g.grupo = 'Emendas'
             AND NOT (UPPER(COALESCE(d.ind_emnd_orcm, '')) = 'S'
                      AND COALESCE(d.cod_projeto_atividade, '') LIKE '9%')),
            ('nao_emenda_com_PA_iniciado_por_9',
             g.grupo <> 'Emendas' AND COALESCE(d.cod_projeto_atividade, '') LIKE '9%'),
            ('cod_grupo_1_fora_da_folha_ou_folha_sem_cod_grupo_1',
             COALESCE(d.cod_grupo = '1', FALSE) IS DISTINCT FROM (g.grupo = 'Folha'))
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [classificacao_dotacao_%]: % linha(s) de vw_dotacao_atual em desacordo com a Regra_Classificacao, esperado 0. Dotacoes: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 2.5 Contagem por grupo (R8.2): 12 a 14 Atividades, 2 a 3 Folha e 3 a 4 Emendas.
    SELECT x.grupo, c.n, x.minimo, x.maximo
      INTO v_regra, v_n, v_a, v_b
      FROM (VALUES ('Atividades', 12, 14), ('Folha', 2, 3), ('Emendas', 3, 4))
           AS x (grupo, minimo, maximo)
     CROSS JOIN LATERAL (
            SELECT count(*) AS n
              FROM api_smdhc.vw_dotacao_atual AS d
             WHERE CASE WHEN d.is_emenda_parlamentar THEN 'Emendas'
                        WHEN d.cod_grupo = '1' THEN 'Folha'
                        ELSE 'Atividades' END = x.grupo) AS c
     WHERE c.n NOT BETWEEN x.minimo AND x.maximo
     ORDER BY x.grupo
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [dotacao_por_grupo]: grupo % tem % dotacao(oes), esperado entre % e %',
            v_regra, v_n, v_a, v_b;
    END IF;

    -- 2.6 Dois órgãos com ao menos 4 dotações cada (R8.1).
    SELECT count(*), COALESCE(min(t.n), 0)
      INTO v_n, v_a
      FROM (SELECT d.cod_orgao, count(*) AS n
              FROM api_smdhc.vw_dotacao_atual AS d
             GROUP BY d.cod_orgao) AS t;
    IF v_n <> 2 OR v_a < 4 THEN
        RAISE EXCEPTION 'Autoverificacao [dotacao_por_orgao]: % orgao(s) com dotacao e menor contagem por orgao igual a %, esperado 2 orgaos com ao menos 4 dotacoes cada',
            v_n, v_a;
    END IF;

    -- 2.7 Soma maior que zero nas 8 métricas dos cartões, em cada um dos 3 grupos (R8.10).
    SELECT g.grupo || '/' || m.metrica, sum(m.valor)
      INTO v_regra, v_a
      FROM api_smdhc.vw_dotacao_atual AS d
     CROSS JOIN LATERAL (
            SELECT CASE WHEN d.is_emenda_parlamentar THEN 'Emendas'
                        WHEN d.cod_grupo = '1' THEN 'Folha'
                        ELSE 'Atividades' END AS grupo) AS g
     CROSS JOIN LATERAL (VALUES
            ('orcamento_inicial', d.vl_orcado_ano),
            ('congelado', d.vl_congelado_liquido),
            ('disponivel', d.vl_disponivel),
            ('atualizado', d.vl_orcado_atualizado),
            ('empenhado', d.vl_empenhado_liquido),
            ('liquidado', d.vl_liquidado),
            ('pago', d.vl_pago_exercicio),
            ('saldo', d.vl_saldo_dotacao)
     ) AS m (metrica, valor)
     GROUP BY g.grupo, m.metrica
    HAVING COALESCE(sum(m.valor), 0) <= 0
     ORDER BY g.grupo, m.metrica
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [metrica_do_grupo]: a soma de % em 2026 e %, esperado maior que zero',
            v_regra, v_a;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 3. Despesa SOF de 2024 e 2025 (vw_despesa_sof): propriedades 5 e 6, R9.1, R9.4 a R9.7.
    --    Chave de cada linha: ano-mês-sigla do órgão.
    -- ---------------------------------------------------------------------------------

    -- 3.1 Uma linha por (ano, mês, órgão) e 2 órgãos em cada (ano, mês) (R9.1).
    SELECT x.regra, count(*),
           array_to_string((array_agg(x.chave ORDER BY x.chave))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM (
            SELECT 'mais_de_uma_linha_por_orgao_e_mes' AS regra,
                   s.ano_dotacao::TEXT || '-' || lpad(s.mes_dotacao::TEXT, 2, '0') || '-'
                   || COALESCE(s.sigla_orgao, s.cod_orgao::TEXT) AS chave
              FROM api_smdhc.vw_despesa_sof AS s
             GROUP BY s.ano_dotacao, s.mes_dotacao, s.cod_orgao, s.sigla_orgao
            HAVING count(*) <> 1
            UNION ALL
            SELECT 'orgaos_por_mes_diferente_de_2',
                   s.ano_dotacao::TEXT || '-' || lpad(s.mes_dotacao::TEXT, 2, '0')
              FROM api_smdhc.vw_despesa_sof AS s
             GROUP BY s.ano_dotacao, s.mes_dotacao
            HAVING count(DISTINCT s.cod_orgao) <> 2
           ) AS x
     GROUP BY x.regra
     ORDER BY x.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [despesa_sof_%]: % combinacao(oes) de ano-mes-orgao em desacordo, esperado 0. Chaves: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 3.2 As 6 Regras_Coerencia_Despesa (R9.4), inicial <= atualizado e positividade (R9.5).
    SELECT r.regra, count(*),
           array_to_string((array_agg(k.chave ORDER BY k.chave))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM api_smdhc.vw_despesa_sof AS s
     CROSS JOIN LATERAL (
            SELECT s.ano_dotacao::TEXT || '-' || lpad(s.mes_dotacao::TEXT, 2, '0') || '-'
                   || COALESCE(s.sigla_orgao, s.cod_orgao::TEXT) AS chave) AS k
     CROSS JOIN LATERAL (VALUES
            ('orcado_atualizado',
             s.val_orcado_atualizado IS DISTINCT FROM
             s.val_orcado_inicial + s.val_suplementado - s.val_reduzido),
            ('descongelado',
             s.val_descongelado IS DISTINCT FROM s.val_orcado_atualizado - s.val_congelado),
            ('disponivel',
             s.val_disponivel IS DISTINCT FROM s.val_orcado_atualizado - s.val_congelado),
            ('reservado_liquido',
             s.val_reservado_liquido IS DISTINCT FROM s.val_reservado - s.val_cancelado_reserva),
            ('empenhado_liquido',
             s.val_empenhado_liquido IS DISTINCT FROM s.val_empenhado - s.val_anulado_empenho),
            ('cadeia_pago_liquidado_empenhado',
             NOT COALESCE(0 <= s.val_pago_exercicio
                          AND s.val_pago_exercicio <= s.val_liquidado
                          AND s.val_liquidado <= s.val_empenhado_liquido, FALSE)),
            ('empenhado_mais_reservado_acima_do_disponivel',
             NOT COALESCE(s.val_empenhado_liquido + s.val_reservado_liquido <= s.val_disponivel,
                          FALSE)),
            ('inicial_acima_do_atualizado',
             NOT COALESCE(s.val_orcado_inicial <= s.val_orcado_atualizado, FALSE)),
            ('valor_nao_positivo_ou_nulo',
             NOT COALESCE(s.val_orcado_inicial > 0 AND s.val_disponivel > 0
                          AND s.val_orcado_atualizado > 0 AND s.val_empenhado_liquido > 0
                          AND s.val_liquidado > 0 AND s.val_pago_exercicio > 0, FALSE))
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [coerencia_despesa_sof_%]: % linha(s) de vw_despesa_sof em desacordo com a regra, esperado 0. Chaves: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 3.3 Monotonicidade mensal por (órgão, ano) (R9.6): orçado inicial constante, orçado
    --     atualizado não decrescente e empenhado líquido, liquidado e pago estritamente
    --     crescentes de um mês para o seguinte.
    SELECT r.regra, count(*),
           array_to_string((array_agg(s.chave ORDER BY s.chave))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM (
            SELECT v.ano_dotacao::TEXT || '-' || lpad(v.mes_dotacao::TEXT, 2, '0') || '-'
                   || COALESCE(v.sigla_orgao, v.cod_orgao::TEXT) AS chave,
                   v.val_orcado_inicial, v.val_orcado_atualizado, v.val_empenhado_liquido,
                   v.val_liquidado, v.val_pago_exercicio,
                   lag(v.mes_dotacao) OVER w AS mes_ant,
                   lag(v.val_orcado_inicial) OVER w AS inicial_ant,
                   lag(v.val_orcado_atualizado) OVER w AS atualizado_ant,
                   lag(v.val_empenhado_liquido) OVER w AS empenhado_ant,
                   lag(v.val_liquidado) OVER w AS liquidado_ant,
                   lag(v.val_pago_exercicio) OVER w AS pago_ant
              FROM api_smdhc.vw_despesa_sof AS v
            WINDOW w AS (PARTITION BY v.cod_orgao, v.ano_dotacao ORDER BY v.mes_dotacao)
           ) AS s
     CROSS JOIN LATERAL (VALUES
            ('orcado_inicial_nao_constante', s.val_orcado_inicial IS DISTINCT FROM s.inicial_ant),
            ('orcado_atualizado_decrescente', s.val_orcado_atualizado < s.atualizado_ant),
            ('empenhado_liquido_nao_crescente', s.val_empenhado_liquido <= s.empenhado_ant),
            ('liquidado_nao_crescente', s.val_liquidado <= s.liquidado_ant),
            ('pago_nao_crescente', s.val_pago_exercicio <= s.pago_ant)
     ) AS r (regra, viola)
     WHERE s.mes_ant IS NOT NULL AND COALESCE(r.viola, FALSE)
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [despesa_sof_serie_%]: % linha(s) de vw_despesa_sof contra o mes anterior do mesmo orgao e ano, esperado 0. Chaves: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 3.4 Não regressão anual do orçamento atualizado (R9.7): soma dos 2 órgãos em dezembro
    --     de 2024, em dezembro de 2025 e a soma de vw_dotacao_atual em 2026.
    SELECT (SELECT COALESCE(sum(s.val_orcado_atualizado), 0)
              FROM api_smdhc.vw_despesa_sof AS s
             WHERE s.ano_dotacao = 2024 AND s.mes_dotacao = 12),
           (SELECT COALESCE(sum(s.val_orcado_atualizado), 0)
              FROM api_smdhc.vw_despesa_sof AS s
             WHERE s.ano_dotacao = 2025 AND s.mes_dotacao = 12),
           (SELECT COALESCE(sum(d.vl_orcado_atualizado), 0)
              FROM api_smdhc.vw_dotacao_atual AS d
             WHERE d.ano_execucao = 2026)
      INTO v_a, v_b, v_c;
    IF v_a <= 0 OR v_a > v_b OR v_b > v_c THEN
        RAISE EXCEPTION 'Autoverificacao [orcamento_regride_entre_anos]: orcado atualizado soma % em dezembro de 2024, % em dezembro de 2025 e % em 2026, esperado positivo e nao decrescente',
            v_a, v_b, v_c;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 4. Empenhos (vw_empenho_atual): propriedades 7 e 9, R12.1, R12.9 e R12.10.
    --    Chave de cada linha: nk_empenho.
    -- ---------------------------------------------------------------------------------

    -- 4.1 Só exercícios do seed e ao menos 20 empenhos em cada um (R12.1).
    SELECT count(*), array_to_string((array_agg(e.nk_empenho ORDER BY e.nk_empenho))[1:10], ', ')
      INTO v_n, v_lista
      FROM api_smdhc.vw_empenho_atual AS e
     WHERE e.ano_empenho IS NULL OR e.ano_empenho NOT IN (2024, 2025, 2026);
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [empenho_fora_dos_exercicios]: % empenho(s) com ano_empenho fora de 2024, 2025 e 2026, esperado 0. Empenhos: %',
            v_n, v_lista;
    END IF;

    SELECT y.ano, c.n
      INTO v_regra, v_n
      FROM (VALUES (2024), (2025), (2026)) AS y (ano)
     CROSS JOIN LATERAL (
            SELECT count(*) AS n
              FROM api_smdhc.vw_empenho_atual AS e
             WHERE e.ano_empenho = y.ano) AS c
     WHERE c.n < 20
     ORDER BY y.ano
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [empenhos_por_exercicio]: o exercicio % tem % empenho(s), esperado 20 ou mais',
            v_regra, v_n;
    END IF;

    -- 4.2 As 5 Regras_Coerencia_Empenho (R12.9), mais valores não negativos.
    SELECT r.regra, count(*),
           array_to_string((array_agg(e.nk_empenho ORDER BY e.nk_empenho))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM api_smdhc.vw_empenho_atual AS e
     CROSS JOIN LATERAL (
            SELECT COALESCE(e.val_empenhado_liquido, e.val_total_empenhado - e.val_anulado_empenho)
                       AS liquido,
                   e.val_liquidado + COALESCE(e.val_liquidado_restos, 0) AS liquidado,
                   e.val_pago_exercicio + COALESCE(e.val_pago_restos, 0) AS pago) AS t
     CROSS JOIN LATERAL (VALUES
            ('coluna_obrigatoria_nula',
             num_nulls(e.val_total_empenhado, e.val_anulado_empenho, e.val_liquidado,
                       e.val_pago_exercicio) > 0),
            ('anulado_fora_de_0_e_total',
             NOT COALESCE(0 <= e.val_anulado_empenho
                          AND e.val_anulado_empenho <= e.val_total_empenhado, FALSE)),
            ('empenhado_liquido_diferente_de_total_menos_anulado',
             e.val_empenhado_liquido IS NOT NULL
             AND e.val_empenhado_liquido IS DISTINCT FROM
                 e.val_total_empenhado - e.val_anulado_empenho),
            ('liquidado_total_acima_do_empenhado_liquido',
             NOT COALESCE(t.liquidado <= t.liquido, FALSE)),
            ('pago_total_acima_do_liquidado_total',
             NOT COALESCE(t.pago <= t.liquidado, FALSE)),
            ('valor_negativo',
             NOT COALESCE(0 <= e.val_total_empenhado AND 0 <= e.val_liquidado
                          AND 0 <= e.val_pago_exercicio
                          AND 0 <= COALESCE(e.val_liquidado_restos, 0)
                          AND 0 <= COALESCE(e.val_pago_restos, 0), FALSE)),
            ('data_emissao_fora_do_ano_ou_depois_da_competencia',
             NOT COALESCE(EXTRACT(YEAR FROM e.data_emissao)::INT = e.ano_empenho
                          AND e.data_emissao <= (e.data_competencia + INTERVAL '1 month')::DATE - 1,
                          FALSE))
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [coerencia_empenho_%]: % linha(s) de vw_empenho_atual em desacordo com a regra, esperado 0. Empenhos: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 4.3 Cobertura das 5 situacao_empenho, pela mesma fórmula de situacao_empenho em
    --     dashboard_processos.py (R12.10, propriedade 9).
    SELECT count(DISTINCT s.situacao),
           string_agg(DISTINCT s.situacao, ', ' ORDER BY s.situacao)
      INTO v_n, v_lista
      FROM (
            SELECT CASE
                       WHEN t.liquido <= 0 AND e.val_total_empenhado > 0 THEN 'anulado'
                       WHEN t.liquido > 0 AND t.pago >= t.liquido THEN 'pago'
                       WHEN t.liquido > 0 AND t.pago > 0 THEN 'pago_parcial'
                       WHEN t.pago = 0 AND t.liquidado > 0 THEN 'liquidado'
                       ELSE 'empenhado'
                   END AS situacao
              FROM api_smdhc.vw_empenho_atual AS e
             CROSS JOIN LATERAL (
                    SELECT COALESCE(e.val_empenhado_liquido,
                                    e.val_total_empenhado - e.val_anulado_empenho) AS liquido,
                           e.val_liquidado + COALESCE(e.val_liquidado_restos, 0) AS liquidado,
                           e.val_pago_exercicio + COALESCE(e.val_pago_restos, 0) AS pago) AS t
           ) AS s;
    IF v_n <> 5 THEN
        RAISE EXCEPTION 'Autoverificacao [situacao_empenho]: aparecem % das 5 situacoes (anulado, pago, pago_parcial, liquidado, empenhado): %, esperado 5',
            v_n, v_lista;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 5. Dotação x empenho e reserva (R12.16, propriedade 8). O vínculo é o sk_dotacao do fato,
    --    que as views não expõem; a dotação é lida em vw_dotacao_atual pelo nk_dotacao.
    -- ---------------------------------------------------------------------------------

    -- 5.1 Todo empenho e toda reserva de 2026 aponta para uma dotação de vw_dotacao_atual.
    SELECT count(*), array_to_string((array_agg(x.chave ORDER BY x.chave))[1:10], ', ')
      INTO v_n, v_lista
      FROM (
            SELECT 'empenho ' || e.nk_empenho AS chave
              FROM dw_smdhc.f_empenho_snapshot_mensal AS f
              JOIN dw_smdhc.d_empenho AS e ON e.sk_empenho = f.sk_empenho
             WHERE f.ano_referencia = 2026
               AND NOT EXISTS (SELECT 1
                                 FROM dw_smdhc.d_dotacao AS dd
                                 JOIN api_smdhc.vw_dotacao_atual AS v ON v.nk_dotacao = dd.nk_dotacao
                                WHERE dd.sk_dotacao = f.sk_dotacao)
            UNION ALL
            SELECT 'reserva ' || r.nk_reserva
              FROM dw_smdhc.f_reserva_snapshot AS fr
              JOIN dw_smdhc.d_reserva AS r ON r.sk_reserva = fr.sk_reserva
             WHERE fr.ano_referencia = 2026
               AND NOT EXISTS (SELECT 1
                                 FROM dw_smdhc.d_dotacao AS dd
                                 JOIN api_smdhc.vw_dotacao_atual AS v ON v.nk_dotacao = dd.nk_dotacao
                                WHERE dd.sk_dotacao = fr.sk_dotacao)
           ) AS x;
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [dotacao_do_fato_inexistente]: % empenho(s) ou reserva(s) de 2026 sem dotacao em vw_dotacao_atual, esperado 0. Chaves: %',
            v_n, v_lista;
    END IF;

    -- 5.2 Em cada dotação de 2026, a soma do empenhado líquido, do liquidado total e do pago
    --     total dos empenhos ligados não passa de vl_empenhado_liquido, vl_liquidado e
    --     vl_pago_exercicio; a soma de vl_reservado das reservas ligadas não passa de
    --     vl_reservado_liquido (tetos da seção 6.1).
    SELECT r.regra, count(*), max(r.soma - r.teto),
           array_to_string((array_agg(d.nk_dotacao ORDER BY d.nk_dotacao))[1:10], ', ')
      INTO v_regra, v_n, v_a, v_lista
      FROM api_smdhc.vw_dotacao_atual AS d
      LEFT JOIN (
            SELECT dd.nk_dotacao,
                   sum(COALESCE(f.val_empenhado_liquido,
                                f.val_total_empenhado - f.val_anulado_empenho)) AS empenhado_liquido,
                   sum(f.val_liquidado + COALESCE(f.val_liquidado_restos, 0)) AS liquidado,
                   sum(f.val_pago_exercicio + COALESCE(f.val_pago_restos, 0)) AS pago
              FROM dw_smdhc.f_empenho_snapshot_mensal AS f
              JOIN dw_smdhc.d_dotacao AS dd ON dd.sk_dotacao = f.sk_dotacao
             WHERE f.ano_referencia = 2026
             GROUP BY dd.nk_dotacao
           ) AS e ON e.nk_dotacao = d.nk_dotacao
      LEFT JOIN (
            SELECT dd.nk_dotacao, sum(fr.vl_reservado) AS reservado
              FROM dw_smdhc.f_reserva_snapshot AS fr
              JOIN dw_smdhc.d_dotacao AS dd ON dd.sk_dotacao = fr.sk_dotacao
             WHERE fr.ano_referencia = 2026
             GROUP BY dd.nk_dotacao
           ) AS rs ON rs.nk_dotacao = d.nk_dotacao
     CROSS JOIN LATERAL (VALUES
            ('empenhado_liquido', COALESCE(e.empenhado_liquido, 0), d.vl_empenhado_liquido),
            ('liquidado', COALESCE(e.liquidado, 0), d.vl_liquidado),
            ('pago', COALESCE(e.pago, 0), d.vl_pago_exercicio),
            ('reservado', COALESCE(rs.reservado, 0), d.vl_reservado_liquido)
     ) AS r (regra, soma, teto)
     WHERE r.soma > r.teto
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [soma_acima_da_dotacao_%]: % dotacao(oes) com soma ligada acima do teto da dotacao, maior excesso %, esperado 0. Dotacoes: %',
            v_regra, v_n, v_a, v_lista;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 6. Reservas, liquidações e compromissos a pagar (propriedade 16, R14.2 a R14.6).
    -- ---------------------------------------------------------------------------------

    -- 6.1 Reservas (chave nk_reserva): valores não nulos, transferido 0.00, saldo igual a
    --     reservado - cancelado - empenhado e não negativo, processo do seed e histórico (R14.2).
    SELECT r.regra, count(*),
           array_to_string((array_agg(v.nk_reserva ORDER BY v.nk_reserva))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM api_smdhc.vw_reserva_atual AS v
     CROSS JOIN LATERAL (VALUES
            ('coluna_monetaria_nula',
             num_nulls(v.vl_reservado, v.vl_transferido_reserva, v.vl_cancelado_reserva,
                       v.vl_empenhado, v.vl_saldo_reserva) > 0),
            ('transferido_diferente_de_zero', v.vl_transferido_reserva IS DISTINCT FROM 0),
            ('saldo_diferente_de_reservado_menos_cancelado_menos_empenhado',
             v.vl_saldo_reserva IS DISTINCT FROM
             v.vl_reservado - v.vl_cancelado_reserva - v.vl_empenhado),
            ('saldo_negativo', NOT COALESCE(v.vl_saldo_reserva >= 0, FALSE)),
            ('processo_sem_empenho_no_seed',
             NOT EXISTS (SELECT 1 FROM dw_smdhc.d_empenho AS e WHERE e.cod_processo = v.cod_processo)),
            ('historico_vazio', COALESCE(btrim(v.historico_reserva), '') = ''),
            ('codigo_da_reserva_nao_positivo', NOT COALESCE(v.cod_reserva_sof > 0, FALSE))
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [reserva_%]: % linha(s) de vw_reserva_atual em desacordo com a regra, esperado 0. Reservas: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 6.2 Liquidações (chave ano_empenho/cod_empenho/cod_liquidacao): empenho existente em
    --     vw_empenho_atual, mesmo cod_processo, vl_liquido maior que zero e data_movimento não
    --     anterior à data_emissao do empenho (R14.4).
    SELECT r.regra, count(*),
           array_to_string((array_agg(k.chave ORDER BY k.chave))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM api_smdhc.vw_liquidacao AS l
      LEFT JOIN api_smdhc.vw_empenho_atual AS e
             ON e.ano_empenho = l.ano_empenho AND e.cod_empenho = l.cod_empenho
     CROSS JOIN LATERAL (
            SELECT l.ano_empenho::TEXT || '/' || l.cod_empenho::TEXT || '/liq'
                   || l.cod_liquidacao::TEXT AS chave) AS k
     CROSS JOIN LATERAL (VALUES
            ('liquidacao_sem_empenho', e.nk_empenho IS NULL),
            ('processo_diferente_do_empenho',
             e.nk_empenho IS NOT NULL AND l.cod_processo IS DISTINCT FROM e.cod_processo),
            ('vl_liquido_nao_positivo', NOT COALESCE(l.vl_liquido > 0, FALSE)),
            ('data_movimento_antes_da_emissao_do_empenho',
             e.nk_empenho IS NOT NULL
             AND NOT COALESCE(l.data_movimento >= e.data_emissao, FALSE))
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [liquidacao_%]: % linha(s) de vw_liquidacao em desacordo com a regra, esperado 0. Liquidacoes: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 6.3 Soma de vl_liquido por empenho não passa do liquidado total do empenho (R14.5).
    SELECT count(*), COALESCE(max(s.soma - t.liquidado), 0),
           array_to_string((array_agg(s.ano_empenho::TEXT || '/' || s.cod_empenho::TEXT
                                      ORDER BY s.ano_empenho, s.cod_empenho))[1:10], ', ')
      INTO v_n, v_a, v_lista
      FROM (SELECT l.ano_empenho, l.cod_empenho, sum(l.vl_liquido) AS soma
              FROM api_smdhc.vw_liquidacao AS l
             GROUP BY l.ano_empenho, l.cod_empenho) AS s
      JOIN api_smdhc.vw_empenho_atual AS e
        ON e.ano_empenho = s.ano_empenho AND e.cod_empenho = s.cod_empenho
     CROSS JOIN LATERAL (
            SELECT e.val_liquidado + COALESCE(e.val_liquidado_restos, 0) AS liquidado) AS t
     WHERE s.soma > t.liquidado;
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [liquidacoes_acima_do_liquidado]: % empenho(s) com soma de vl_liquido acima do liquidado total, maior excesso %, esperado 0. Empenhos (ano/cod): %',
            v_n, v_a, v_lista;
    END IF;

    -- 6.4 Compromissos a pagar (chave nk_compromisso): valores não nulos, empenho existente,
    --     processo_empenho igual ao cod_processo do empenho, vencimento não anterior à emissão e
    --     val_em_aberto não negativo (R14.6).
    SELECT r.regra, count(*),
           array_to_string((array_agg(c.nk_compromisso ORDER BY c.nk_compromisso))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM api_smdhc.vw_compromisso_pagar_atual AS c
      LEFT JOIN api_smdhc.vw_empenho_atual AS e
             ON e.ano_empenho = c.ano_empenho AND e.cod_empenho = c.cod_empenho
     CROSS JOIN LATERAL (VALUES
            ('valor_nulo', num_nulls(c.val_documento, c.val_cancelado, c.val_pago) > 0),
            ('compromisso_sem_empenho', e.nk_empenho IS NULL),
            ('processo_diferente_do_empenho',
             e.nk_empenho IS NOT NULL AND c.processo_empenho IS DISTINCT FROM e.cod_processo),
            ('vencimento_antes_da_emissao',
             NOT COALESCE(c.data_vencimento >= c.data_emissao, FALSE)),
            ('em_aberto_negativo', NOT COALESCE(c.val_em_aberto >= 0, FALSE))
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [compromisso_%]: % linha(s) de vw_compromisso_pagar_atual em desacordo com a regra, esperado 0. Compromissos: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 6.5 O credor do compromisso é o do empenho (R14.6). A view não expõe o sk_credor; a
    --     comparação lê d_compromisso_pagar e o fato de empenho.
    SELECT count(*),
           array_to_string((array_agg(c.nk_compromisso ORDER BY c.nk_compromisso))[1:10], ', ')
      INTO v_n, v_lista
      FROM dw_smdhc.d_compromisso_pagar AS c
      LEFT JOIN dw_smdhc.f_empenho_snapshot_mensal AS f ON f.sk_empenho = c.sk_empenho
     WHERE c.sk_compromisso <> -1
       AND (f.sk_empenho IS NULL OR c.sk_credor IS DISTINCT FROM f.sk_credor);
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [compromisso_credor_do_empenho]: % compromisso(s) sem empenho ou com credor diferente do credor do empenho, esperado 0. Compromissos: %',
            v_n, v_lista;
    END IF;

    -- 6.6 Compromissos x pago e liquidado do empenho: a soma de val_pago dos compromissos de
    --     um empenho não passa do pago total dele, e a soma de (val_documento - val_cancelado)
    --     não passa do liquidado total.
    SELECT r.regra, count(*),
           array_to_string((array_agg(s.ano_empenho::TEXT || '/' || s.cod_empenho::TEXT
                                      ORDER BY s.ano_empenho, s.cod_empenho))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM (SELECT c.ano_empenho, c.cod_empenho,
                   sum(c.val_pago) AS pago,
                   sum(c.val_documento - c.val_cancelado) AS documento
              FROM api_smdhc.vw_compromisso_pagar_atual AS c
             GROUP BY c.ano_empenho, c.cod_empenho) AS s
      JOIN api_smdhc.vw_empenho_atual AS e
        ON e.ano_empenho = s.ano_empenho AND e.cod_empenho = s.cod_empenho
     CROSS JOIN LATERAL (VALUES
            ('pago_dos_compromissos_acima_do_pago_do_empenho',
             s.pago > e.val_pago_exercicio + COALESCE(e.val_pago_restos, 0)),
            ('documentos_acima_do_liquidado_do_empenho',
             s.documento > e.val_liquidado + COALESCE(e.val_liquidado_restos, 0))
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [compromisso_%]: % empenho(s) em desacordo com a regra, esperado 0. Empenhos (ano/cod): %',
            v_regra, v_n, v_lista;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 7. Contratos e eventos (vw_contrato_atual e vw_contrato_evento): propriedades 12, 13 e
    --    14, R13.6 a R13.13, R15.3 e R15.4. Chave de cada linha: nk_contrato ou nk_evento.
    --    Valor atual = principal + aditamentos + reajustes - anulação, com nulo valendo zero.
    -- ---------------------------------------------------------------------------------

    -- 7.1 Valores, cadeia e datas de cada contrato (R13.6, R13.8, R13.10, R15.1, R15.3, R15.4).
    SELECT r.regra, count(*),
           array_to_string((array_agg(c.nk_contrato ORDER BY c.nk_contrato))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM api_smdhc.vw_contrato_atual AS c
     CROSS JOIN LATERAL (
            SELECT COALESCE(c.valor_principal, 0) + COALESCE(c.valor_aditamentos, 0)
                   + COALESCE(c.valor_reajustes, 0) - COALESCE(c.valor_anulacao, 0) AS atual) AS a
     CROSS JOIN LATERAL (VALUES
            ('coluna_de_valor_nula',
             num_nulls(c.valor_principal, c.valor_aditamentos, c.valor_reajustes,
                       c.valor_anulacao, c.valor_total_empenhado, c.valor_anulado_empenho,
                       c.valor_empenhado_liquido, c.valor_liquidado, c.valor_pago,
                       c.valor_assinado) > 0),
            ('principal_ou_assinado_nao_positivo',
             NOT COALESCE(c.valor_principal > 0 AND c.valor_assinado > 0, FALSE)),
            ('valor_atual_de_10_bilhoes_ou_mais', a.atual >= 1E10),
            ('cadeia_pago_liquidado_empenhado_valor_atual',
             NOT COALESCE(0 <= c.valor_pago
                          AND c.valor_pago <= c.valor_liquidado
                          AND c.valor_liquidado <= c.valor_empenhado_liquido
                          AND c.valor_empenhado_liquido <= a.atual, FALSE)),
            ('datas_fora_de_ordem',
             NOT COALESCE(c.data_assinatura <= c.data_inicio_vigencia
                          AND c.data_inicio_vigencia <= c.data_fim_vigencia, FALSE)),
            ('ano_contrato_diferente_do_ano_da_assinatura',
             EXTRACT(YEAR FROM c.data_assinatura)::INT IS DISTINCT FROM c.ano_contrato),
            ('data_fixa_depois_de_2026_12_01',
             COALESCE(GREATEST(c.data_assinatura, c.data_publicacao, c.data_inicio_vigencia)
                      > DATE '2026-12-01', FALSE)),
            ('status_diferente_de_Vigente_e_Encerrado',
             c.status IS NULL OR c.status NOT IN ('Vigente', 'Encerrado')),
            ('vigente_com_fim_antes_de_hoje',
             c.status = 'Vigente' AND NOT COALESCE(c.data_fim_vigencia >= CURRENT_DATE, FALSE)),
            ('vigente_fora_da_janela_de_30_a_240_dias',
             c.status = 'Vigente'
             AND NOT COALESCE((c.data_fim_vigencia - CURRENT_DATE) BETWEEN 30 AND 240, FALSE)),
            ('encerrado_com_fim_depois_de_hoje_ou_de_2026_12_01',
             c.status = 'Encerrado'
             AND NOT COALESCE(c.data_fim_vigencia < LEAST(CURRENT_DATE, DATE '2026-12-01'), FALSE))
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [contrato_%]: % linha(s) de vw_contrato_atual em desacordo com a regra, esperado 0. Contratos: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 7.2 Ao menos 8 contratos Vigentes e 4 Encerrados (R13.7).
    SELECT count(*) FILTER (WHERE c.status = 'Vigente'),
           count(*) FILTER (WHERE c.status = 'Encerrado')
      INTO v_n, v_a
      FROM api_smdhc.vw_contrato_atual AS c;
    IF v_n < 8 OR v_a < 4 THEN
        RAISE EXCEPTION 'Autoverificacao [contratos_por_status]: % Vigente(s) e % Encerrado(s), esperado ao menos 8 e 4',
            v_n, v_a;
    END IF;

    -- 7.3 Soma processo -> contrato e eventos (R13.11, R13.12, propriedade 14). Cada contrato é
    --     comparado com as somas dos empenhos do próprio cod_processo e dos contratos do mesmo
    --     processo. A igualdade exata vale nos processos com um só contrato. Os valores
    --     valor_aditamentos, valor_reajustes e valor_anulacao são a soma dos eventos do mesmo tipo.
    SELECT r.regra, count(*),
           array_to_string((array_agg(c.nk_contrato ORDER BY c.nk_contrato))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM api_smdhc.vw_contrato_atual AS c
      LEFT JOIN (
            SELECT e.cod_processo,
                   sum(COALESCE(e.val_empenhado_liquido,
                                e.val_total_empenhado - e.val_anulado_empenho)) AS liquido,
                   sum(e.val_liquidado + COALESCE(e.val_liquidado_restos, 0)) AS liquidado,
                   sum(e.val_pago_exercicio + COALESCE(e.val_pago_restos, 0)) AS pago
              FROM api_smdhc.vw_empenho_atual AS e
             GROUP BY e.cod_processo
           ) AS emp ON emp.cod_processo = c.cod_processo
      LEFT JOIN (
            SELECT c2.cod_processo,
                   count(*) AS contratos,
                   sum(COALESCE(c2.valor_principal, 0) + COALESCE(c2.valor_aditamentos, 0)
                       + COALESCE(c2.valor_reajustes, 0) - COALESCE(c2.valor_anulacao, 0))
                       AS valor_atual
              FROM api_smdhc.vw_contrato_atual AS c2
             GROUP BY c2.cod_processo
           ) AS prc ON prc.cod_processo = c.cod_processo
      LEFT JOIN (
            SELECT ev.nk_contrato,
                   sum(ev.valor) FILTER (WHERE ev.tipo_evento = 'ADITAMENTO') AS aditamentos,
                   sum(ev.valor) FILTER (WHERE ev.tipo_evento = 'REAJUSTE') AS reajustes,
                   sum(ev.valor) FILTER (WHERE ev.tipo_evento = 'ANULACAO') AS anulacao
              FROM api_smdhc.vw_contrato_evento AS ev
             GROUP BY ev.nk_contrato
           ) AS evt ON evt.nk_contrato = c.nk_contrato
     CROSS JOIN LATERAL (VALUES
            ('valor_atual_dos_contratos_do_processo_abaixo_do_empenhado_liquido',
             prc.valor_atual < COALESCE(emp.liquido, 0)),
            ('empenhado_liquido_diferente_da_soma_do_processo',
             prc.contratos = 1 AND c.valor_empenhado_liquido IS DISTINCT FROM COALESCE(emp.liquido, 0)),
            ('liquidado_diferente_da_soma_do_processo',
             prc.contratos = 1 AND c.valor_liquidado IS DISTINCT FROM COALESCE(emp.liquidado, 0)),
            ('pago_diferente_da_soma_do_processo',
             prc.contratos = 1 AND c.valor_pago IS DISTINCT FROM COALESCE(emp.pago, 0)),
            ('aditamentos_diferente_da_soma_dos_eventos',
             c.valor_aditamentos IS DISTINCT FROM COALESCE(evt.aditamentos, 0)),
            ('reajustes_diferente_da_soma_dos_eventos',
             c.valor_reajustes IS DISTINCT FROM COALESCE(evt.reajustes, 0)),
            ('anulacao_diferente_da_soma_dos_eventos',
             c.valor_anulacao IS DISTINCT FROM COALESCE(evt.anulacao, 0))
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [contrato_processo_%]: % contrato(s) em desacordo com a regra, esperado 0. Contratos: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 7.4 Eventos (R13.13): descrição e valor não nulos e data_evento entre a assinatura do
    --     contrato e 2026-12-01.
    SELECT r.regra, count(*),
           array_to_string((array_agg(ev.nk_evento ORDER BY ev.nk_evento))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM api_smdhc.vw_contrato_evento AS ev
      LEFT JOIN api_smdhc.vw_contrato_atual AS c ON c.nk_contrato = ev.nk_contrato
     CROSS JOIN LATERAL (VALUES
            ('descricao_ou_valor_nulo', num_nulls(ev.descricao, ev.valor) > 0),
            ('data_evento_fora_de_assinatura_e_2026_12_01',
             NOT COALESCE(ev.data_evento BETWEEN c.data_assinatura AND DATE '2026-12-01', FALSE))
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [contrato_evento_%]: % evento(s) de vw_contrato_evento em desacordo com a regra, esperado 0. Eventos: %',
            v_regra, v_n, v_lista;
    END IF;

    -- Eventos ligados a ao menos 3 contratos e com ao menos 2 valores de tipo_evento (R13.13).
    SELECT count(DISTINCT ev.nk_contrato), count(DISTINCT ev.tipo_evento)
      INTO v_n, v_a
      FROM api_smdhc.vw_contrato_evento AS ev;
    IF v_n < 3 OR v_a < 2 THEN
        RAISE EXCEPTION 'Autoverificacao [contrato_evento_cobertura]: eventos em % contrato(s) e % tipo(s) de evento, esperado ao menos 3 contratos e 2 tipos',
            v_n, v_a;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 8. Competência única por exercício (propriedade 3, R8.6, R12.2 e R14.3): em cada fato de
    --    dotação, empenho e reserva, cada exercício tem uma só data_competencia. A competência
    --    esperada de cada exercício, a data de extração e os meses de vw_despesa_sof ficam no
    --    bloco 20.
    -- ---------------------------------------------------------------------------------
    SELECT x.tabela || ' ' || x.ano, x.n
      INTO v_regra, v_n
      FROM (
            SELECT 'f_dotacao_sof_snapshot' AS tabela, f.ano_exercicio::TEXT AS ano,
                   count(DISTINCT f.data_competencia) AS n
              FROM dw_smdhc.f_dotacao_sof_snapshot AS f
             GROUP BY f.ano_exercicio
            UNION ALL
            SELECT 'f_empenho_snapshot_mensal', f.ano_referencia::TEXT,
                   count(DISTINCT f.data_competencia)
              FROM dw_smdhc.f_empenho_snapshot_mensal AS f
             GROUP BY f.ano_referencia
            UNION ALL
            SELECT 'f_reserva_snapshot', f.ano_referencia::TEXT,
                   count(DISTINCT f.data_competencia)
              FROM dw_smdhc.f_reserva_snapshot AS f
             GROUP BY f.ano_referencia
           ) AS x
     WHERE x.n <> 1
     ORDER BY x.tabela, x.ano
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [competencia_unica]: % tem % competencia(s) distinta(s), esperado 1 por exercicio',
            v_regra, v_n;
    END IF;

    -- =================================================================================
    -- 9.2 IDENTIDADE E LGPD, blocos 9 a 16. Propriedades 17 a 20; R10.1, R10.2, R10.4 a R10.6,
    --     R11.1 a R11.5, R11.7 a R11.9, R23.5 a R23.7, R23.12 e R23.14. As mensagens nunca
    --     trazem num_cpf_cnpj: só nome da regra, contagem e chaves sk_* ou nk_*.
    -- =================================================================================

    -- ---------------------------------------------------------------------------------
    -- Bloco 9. Credores: contagens e unicidade (R10.1, R10.2, R10.4 a R10.6, R11.1 a R11.3).
    --    O membro -1 de d_credor (documento '-1') fica fora de todas as contagens.
    -- ---------------------------------------------------------------------------------
    SELECT r.regra, r.encontrado, r.esperado
      INTO v_regra, v_a, v_b
      FROM (
            SELECT count(*) AS total,
                   count(*) FILTER (WHERE length(cr.num_cpf_cnpj) = 14) AS com_14,
                   count(*) FILTER (WHERE length(cr.num_cpf_cnpj) = 14
                                      AND cr.txt_tipo_natureza = 'J') AS com_14_tipo_j,
                   count(*) FILTER (WHERE cr.txt_tipo_natureza = 'F') AS tipo_f,
                   count(*) FILTER (WHERE cr.txt_tipo_natureza = 'F'
                                      AND length(cr.num_cpf_cnpj) = 11) AS tipo_f_com_11,
                   count(*) FILTER (WHERE length(cr.num_cpf_cnpj) = 11) AS com_11,
                   count(*) FILTER (WHERE cr.txt_tipo_natureza = 'F'
                                      AND cr.txt_nome_fantasia IS NOT NULL) AS pf_com_fantasia,
                   count(*) FILTER (WHERE cr.txt_tipo_natureza = 'F'
                                      AND NOT COALESCE(cr.txt_razao_social
                                                       LIKE 'Pessoa Física Demonstração%', FALSE))
                       AS pf_nome_fora_do_padrao,
                   count(*) FILTER (WHERE lower(cr.txt_razao_social) LIKE 'folha de pagamento%')
                       AS folha,
                   count(*) FILTER (WHERE lower(cr.txt_razao_social) LIKE 'folha de pagamento%'
                                      AND cr.num_cpf_cnpj = '99000019000103') AS folha_cnpj,
                   count(DISTINCT cr.num_cpf_cnpj) AS documentos,
                   count(DISTINCT cr.txt_razao_social) AS razoes_sociais,
                   count(*) FILTER (WHERE NOT cr.versao_ativa) AS sem_versao_ativa,
                   count(*) FILTER (WHERE cr.txt_razao_social IS NULL
                                       OR btrim(cr.txt_razao_social) = '') AS sem_razao_social
              FROM dw_smdhc.d_credor AS cr
             WHERE cr.sk_credor <> -1
           ) AS c
     CROSS JOIN LATERAL (VALUES
            ('cnpjs_de_14_digitos_esperado_19_pj_e_folha', c.com_14, 19),
            ('credores_de_14_digitos_com_tipo_J', c.com_14_tipo_j, 19),
            ('credores_pf_tipo_F', c.tipo_f, 2),
            ('credores_pf_com_11_digitos', c.tipo_f_com_11, 2),
            ('documentos_de_11_digitos', c.com_11, 2),
            ('credores_fora_de_pf_e_cnpj', c.total, c.com_14 + c.tipo_f),
            ('credores_pf_com_nome_fantasia', c.pf_com_fantasia, 0),
            ('credores_pf_com_razao_social_fora_do_padrao', c.pf_nome_fora_do_padrao, 0),
            ('credores_de_folha_de_pagamento', c.folha, 1),
            ('credor_de_folha_com_cnpj_99000019000103', c.folha_cnpj, 1),
            ('documentos_distintos', c.documentos, c.total),
            ('razoes_sociais_distintas', c.razoes_sociais, c.total),
            ('credores_sem_versao_ativa', c.sem_versao_ativa, 0),
            ('credores_sem_razao_social', c.sem_razao_social, 0)
     ) AS r (regra, encontrado, esperado)
     WHERE r.encontrado IS DISTINCT FROM r.esperado
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [credores_%]: encontrado %, esperado %',
            v_regra, v_a, v_b;
    END IF;

    -- Credor_Folha sem contrato (o processo da folha não recebe contrato).
    SELECT count(*) INTO v_n
      FROM dw_smdhc.b_contrato_credor AS b
      JOIN dw_smdhc.d_credor AS cr ON cr.sk_credor = b.sk_credor
     WHERE lower(cr.txt_razao_social) LIKE 'folha de pagamento%';
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [credor_folha_com_contrato]: % ligacao(oes) de contrato ao Credor_Folha, esperado 0',
            v_n;
    END IF;

    -- Versão ativa única por documento (credor) e por nk_dotacao no exercício (dotação),
    -- sem credor duplicado ativo (uq_credor_ativo e uq_dotacao_ativa as impõem; aqui se confere).
    SELECT count(*), array_to_string((array_agg(x.sk_credor ORDER BY x.sk_credor))[1:10], ', ')
      INTO v_n, v_lista
      FROM (
            SELECT min(cr.sk_credor) AS sk_credor
              FROM dw_smdhc.d_credor AS cr
             WHERE cr.sk_credor <> -1
             GROUP BY cr.num_cpf_cnpj
            HAVING count(*) FILTER (WHERE cr.versao_ativa) <> 1
           ) AS x;
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [credor_versao_ativa_unica]: % documento(s) de d_credor sem exatamente 1 versao ativa, esperado 0. Credores: %',
            v_n, v_lista;
    END IF;

    SELECT count(*), array_to_string((array_agg(x.nk_dotacao ORDER BY x.nk_dotacao))[1:10], ', ')
      INTO v_n, v_lista
      FROM (
            SELECT d.nk_dotacao
              FROM dw_smdhc.d_dotacao AS d
             WHERE d.sk_dotacao <> -1
             GROUP BY d.ano_exercicio, d.nk_dotacao
            HAVING count(*) FILTER (WHERE d.versao_ativa) <> 1
           ) AS x;
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [dotacao_versao_ativa_unica]: % nk_dotacao sem exatamente 1 versao ativa no exercicio, esperado 0. Dotacoes: %',
            v_n, v_lista;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 10. CNPJ sintético (propriedade 17; R10.4, R11.1, R23.5). Recalcula os 2 dígitos
    --     verificadores de todo d_credor de 14 dígitos pelo módulo 11 da Receita Federal,
    --     sem função: DV1 sobre os 12 primeiros dígitos com pesos 5,4,3,2,9,8,7,6,5,4,3,2 e
    --     DV2 sobre os 12 mais o DV1 com pesos 6,5,4,3,2,9,8,7,6,5,4,3,2 (o 13o peso, 2, vai
    --     para o DV1). DV = 0 se o resto da soma por 11 for 0 ou 1, senão 11 menos o resto.
    --     Confere também raiz 99000001 a 99000019, ordem 0001 e a lista de CNPJs reais
    --     conhecidos (Banco do Brasil e o zerado, usados em testes do repositório, e o CNPJ da
    --     folha constante do back-end, que o seed não usa).
    -- ---------------------------------------------------------------------------------
    SELECT r.regra, count(*),
           array_to_string((array_agg(x.sk_credor ORDER BY x.sk_credor))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM (
            SELECT cr.sk_credor, cr.num_cpf_cnpj, d1.dv AS dv1,
                   CASE WHEN s2.soma % 11 < 2 THEN 0 ELSE 11 - s2.soma % 11 END AS dv2
              FROM dw_smdhc.d_credor AS cr
             CROSS JOIN LATERAL (
                   SELECT CASE WHEN s1.soma % 11 < 2 THEN 0 ELSE 11 - s1.soma % 11 END AS dv
                     FROM (
                           SELECT sum(substr(cr.num_cpf_cnpj, p.idx, 1)::INT * p.peso) AS soma
                             FROM (VALUES (1, 5), (2, 4), (3, 3), (4, 2), (5, 9), (6, 8),
                                          (7, 7), (8, 6), (9, 5), (10, 4), (11, 3), (12, 2))
                                  AS p (idx, peso)
                          ) AS s1
                  ) AS d1
             CROSS JOIN LATERAL (
                   SELECT sum(substr(cr.num_cpf_cnpj, p.idx, 1)::INT * p.peso) + d1.dv * 2 AS soma
                     FROM (VALUES (1, 6), (2, 5), (3, 4), (4, 3), (5, 2), (6, 9),
                                  (7, 8), (8, 7), (9, 6), (10, 5), (11, 4), (12, 3))
                          AS p (idx, peso)
                  ) AS s2
             WHERE cr.sk_credor <> -1
               AND cr.num_cpf_cnpj ~ '^[0-9]{14}$'
           ) AS x
     CROSS JOIN LATERAL (VALUES
            ('digito_verificador_invalido',
             substr(x.num_cpf_cnpj, 13, 2) IS DISTINCT FROM x.dv1::TEXT || x.dv2::TEXT),
            ('raiz_fora_de_99000001_a_99000019',
             substr(x.num_cpf_cnpj, 1, 8) NOT BETWEEN '99000001' AND '99000019'),
            ('ordem_diferente_de_0001',
             substr(x.num_cpf_cnpj, 9, 4) <> '0001'),
            ('cnpj_real_conhecido',
             x.num_cpf_cnpj IN ('00000000000191', '00000000000000', '00000000999962'))
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [cnpj_%]: % credor(es) de 14 digitos em desacordo com a regra, esperado 0. Credores (sk_credor): %',
            v_regra, v_n, v_lista;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 11. CPF inválido dos 2 Credor_PF (propriedade 18; R10.6, R11.2, R23.6). Mesmo cálculo
    --     de cpf_valido (lgpd.py): DV1 = (soma dos 9 primeiros dígitos com pesos 10 a 2 x 10)
    --     mod 11 mod 10 e DV2 = (soma dos 10 primeiros com pesos 11 a 2 x 10) mod 11 mod 10.
    --     cpf_valido também recusa sequência de um só algarismo; o seed exige que os CPFs
    --     reprovem pelo dígito verificador, então um CPF de um só algarismo também é violação.
    --     Os 2 valores são distintos (verificado em "documentos_distintos" acima).
    -- ---------------------------------------------------------------------------------
    SELECT r.regra, count(*),
           array_to_string((array_agg(x.sk_credor ORDER BY x.sk_credor))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM (
            SELECT cr.sk_credor, cr.num_cpf_cnpj, a.dv1, b.dv2,
                   (SELECT count(DISTINCT substr(cr.num_cpf_cnpj, g, 1))
                      FROM generate_series(1, 11) AS g) AS algarismos
              FROM dw_smdhc.d_credor AS cr
             CROSS JOIN LATERAL (
                   SELECT (sum(substr(cr.num_cpf_cnpj, g, 1)::INT * (11 - g)) * 10) % 11 % 10 AS dv1
                     FROM generate_series(1, 9) AS g
                  ) AS a
             CROSS JOIN LATERAL (
                   SELECT (sum(substr(cr.num_cpf_cnpj, g, 1)::INT * (12 - g)) * 10) % 11 % 10 AS dv2
                     FROM generate_series(1, 10) AS g
                  ) AS b
             WHERE cr.sk_credor <> -1
               AND cr.txt_tipo_natureza = 'F'
               AND cr.num_cpf_cnpj ~ '^[0-9]{11}$'
           ) AS x
     CROSS JOIN LATERAL (VALUES
            ('cpf_com_digitos_verificadores_corretos',
             substr(x.num_cpf_cnpj, 10, 1)::INT = x.dv1 AND substr(x.num_cpf_cnpj, 11, 1)::INT = x.dv2),
            ('cpf_de_um_so_algarismo', x.algarismos = 1)
     ) AS r (regra, viola)
     WHERE r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [cpf_%]: % Credor_PF em desacordo com a regra, esperado 0. Credores (sk_credor): %',
            v_regra, v_n, v_lista;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 12. Texto descritivo sem CPF e sem 11 ou mais dígitos (propriedade 19; R11.4, R11.5,
    --     R23.7). Varredura genérica sobre information_schema: todas as colunas text, varchar
    --     e char das tabelas base de dw_smdhc (um EXECUTE agregado por coluna).
    --     12.1 CPF formatado NNN.NNN.NNN-NN em TODA coluna textual, sem exceção (R11.5). O
    --          padrão tem pontuação, então nenhum identificador (CNPJ, SEI, hash) o contém.
    --     12.2 Sequência de 11 ou mais dígitos só em Texto_Descritivo. Ficam fora os
    --          Identificador_Documental, por nome de coluna:
    --            num_cpf_cnpj        CNPJ de 14 dígitos e, nos 2 Credor_PF, o CPF (exceção
    --                                de R11.3, conferida nos blocos 9 a 11 acima);
    --            cod_*               códigos de negócio, entre eles cod_processo, de 16 dígitos
    --                                (cod_processo_liquidacao, cod_processo_ne, cod_idt_*);
    --            nk_*                chaves naturais;
    --            hash_*, fingerprint_*  SHA-512 em 128 caracteres hexadecimais;
    --            codigo_execucao     código da carga (letras e a data da carga);
    --            processo_empenho    Numero_SEI de 16 dígitos do compromisso a pagar.
    --          Colunas jsonb (etl_requisicao.parametros, cfg_endpoint.parametros_*) não são
    --          text e ficam fora pelo tipo: guardam só nomes de parâmetros e valores curtos
    --          (ano, mês, código de empenho), conferidos na seção 5 do script. numero_documento
    --          (compromisso a pagar) e as demais colunas de texto são varridas.
    --     Cada contagem é por coluna; a mensagem cita tabela e coluna, nunca o valor.
    -- ---------------------------------------------------------------------------------
    v_cols := 0;
    FOR v_reg IN
        SELECT c.table_name, c.column_name
          FROM information_schema.columns AS c
          JOIN information_schema.tables AS t
            ON t.table_schema = c.table_schema
           AND t.table_name = c.table_name
         WHERE c.table_schema = 'dw_smdhc'
           AND t.table_type = 'BASE TABLE'
           AND c.data_type IN ('text', 'character varying', 'character')
         ORDER BY c.table_name, c.ordinal_position
    LOOP
        v_cols := v_cols + 1;
        EXECUTE format('SELECT count(*) FROM dw_smdhc.%I WHERE %I::TEXT ~ $1',
                       v_reg.table_name, v_reg.column_name)
           INTO v_n
          USING '[0-9]{3}[.][0-9]{3}[.][0-9]{3}-[0-9]{2}';
        IF v_n <> 0 THEN
            RAISE EXCEPTION 'Autoverificacao [cpf_formatado]: % valor(es) da coluna %.% com o padrao NNN.NNN.NNN-NN, esperado 0',
                v_n, v_reg.table_name, v_reg.column_name;
        END IF;
    END LOOP;
    IF v_cols < 150 THEN
        RAISE EXCEPTION 'Autoverificacao [cpf_formatado]: varredura percorreu so % coluna(s) de texto de dw_smdhc, esperado 150 ou mais',
            v_cols;
    END IF;

    v_cols := 0;
    FOR v_reg IN
        SELECT c.table_name, c.column_name
          FROM information_schema.columns AS c
          JOIN information_schema.tables AS t
            ON t.table_schema = c.table_schema
           AND t.table_name = c.table_name
         WHERE c.table_schema = 'dw_smdhc'
           AND t.table_type = 'BASE TABLE'
           AND c.data_type IN ('text', 'character varying', 'character')
           AND c.column_name !~ '^(cod_|nk_|hash_|fingerprint_)'
           AND c.column_name NOT IN ('num_cpf_cnpj', 'codigo_execucao', 'processo_empenho')
         ORDER BY c.table_name, c.ordinal_position
    LOOP
        v_cols := v_cols + 1;
        EXECUTE format('SELECT count(*) FROM dw_smdhc.%I WHERE %I::TEXT ~ $1',
                       v_reg.table_name, v_reg.column_name)
           INTO v_n
          USING '[0-9]{11}';
        IF v_n <> 0 THEN
            RAISE EXCEPTION 'Autoverificacao [onze_digitos]: % valor(es) da coluna %.% com 11 ou mais digitos seguidos, esperado 0',
                v_n, v_reg.table_name, v_reg.column_name;
        END IF;
    END LOOP;
    IF v_cols < 100 THEN
        RAISE EXCEPTION 'Autoverificacao [onze_digitos]: varredura percorreu so % coluna(s) de texto descritivo de dw_smdhc, esperado 100 ou mais',
            v_cols;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 13. Mascaramento dos Credor_PF (propriedade 20; R11.7, R11.8, R23.12) e nenhum PJ
    --     mascarado. Cada linha das 4 views é ligada ao seu credor por chave substituta (a
    --     view não a expõe, então vem da tabela de origem de cada uma): Credor_PF devolve
    --     'Pessoa Fisica', cnpj_credor nulo e, no catálogo, nome_fantasia_publico nulo; os
    --     demais devolvem a razão social e o próprio CNPJ (e o nome fantasia, no catálogo).
    -- ---------------------------------------------------------------------------------
    SELECT x.vista, count(*),
           array_to_string((array_agg(cr.sk_credor ORDER BY cr.sk_credor))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM (
            SELECT 'vw_catalogo_credor' AS vista, v.sk_credor, v.credor_exibicao,
                   v.cnpj_credor, v.nome_fantasia_publico
              FROM api_smdhc.vw_catalogo_credor AS v
            UNION ALL
            SELECT 'vw_empenho_atual', f.sk_credor, v.credor_exibicao,
                   v.cnpj_credor, NULL::VARCHAR
              FROM api_smdhc.vw_empenho_atual AS v
              JOIN dw_smdhc.f_empenho_snapshot_mensal AS f
                ON f.sk_fato_empenho = v.sk_fato_empenho
            UNION ALL
            SELECT 'vw_liquidacao', f.sk_credor, v.credor_exibicao,
                   v.cnpj_credor, NULL::VARCHAR
              FROM api_smdhc.vw_liquidacao AS v
              JOIN dw_smdhc.f_liquidacao AS f
                ON f.sk_liquidacao = v.sk_liquidacao
            UNION ALL
            SELECT 'vw_compromisso_pagar_atual', c.sk_credor, v.credor_exibicao,
                   v.cnpj_credor, NULL::VARCHAR
              FROM api_smdhc.vw_compromisso_pagar_atual AS v
              JOIN dw_smdhc.d_compromisso_pagar AS c
                ON c.sk_compromisso = v.sk_compromisso
           ) AS x
      JOIN dw_smdhc.d_credor AS cr
        ON cr.sk_credor = x.sk_credor
     WHERE CASE WHEN cr.txt_tipo_natureza = 'F'
                THEN x.credor_exibicao IS DISTINCT FROM 'Pessoa Fisica'
                     OR x.cnpj_credor IS NOT NULL
                     OR x.nome_fantasia_publico IS NOT NULL
                ELSE x.credor_exibicao IS DISTINCT FROM cr.txt_razao_social
                     OR x.cnpj_credor IS DISTINCT FROM cr.num_cpf_cnpj
                     OR (x.vista = 'vw_catalogo_credor'
                         AND x.nome_fantasia_publico IS DISTINCT FROM cr.txt_nome_fantasia)
           END
     GROUP BY x.vista
     ORDER BY x.vista
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [mascaramento_credor_%]: % linha(s) com credor mascarado de forma errada (PF exposto ou PJ mascarado), esperado 0. Credores (sk_credor): %',
            v_regra, v_n, v_lista;
    END IF;

    -- O catálogo traz os 2 Credor_PF, e cada um tem ao menos 2 empenhos (R12.11), para a
    -- checagem acima não passar por vacuidade.
    SELECT count(*) INTO v_n
      FROM api_smdhc.vw_catalogo_credor AS v
     WHERE v.txt_tipo_natureza = 'F';
    IF v_n <> 2 THEN
        RAISE EXCEPTION 'Autoverificacao [mascaramento_credor_catalogo]: vw_catalogo_credor tem % Credor_PF, esperado 2',
            v_n;
    END IF;

    SELECT count(*), array_to_string((array_agg(cr.sk_credor ORDER BY cr.sk_credor))[1:10], ', ')
      INTO v_n, v_lista
      FROM dw_smdhc.d_credor AS cr
     WHERE cr.sk_credor <> -1
       AND cr.txt_tipo_natureza = 'F'
       AND (SELECT count(*)
              FROM dw_smdhc.f_empenho_snapshot_mensal AS f
             WHERE f.sk_credor = cr.sk_credor) < 2;
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [mascaramento_credor_empenhos]: % Credor_PF com menos de 2 empenhos, esperado 0. Credores (sk_credor): %',
            v_n, v_lista;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 14. Os 2 CPFs não aparecem em nenhuma coluna de nenhuma linha das views de api_smdhc
    --     (propriedade 20; R11.9). Busca textual (position) sobre row_to_json de cada linha,
    --     um EXECUTE por view de pg_views. Os CPFs ficam só em v_cpfs. Uma view que falha ao
    --     ser lida aborta citando só o nome e o SQLSTATE; o RAISE fica fora do bloco de
    --     exceção para não ser capturado por ele.
    -- ---------------------------------------------------------------------------------
    SELECT array_agg(cr.num_cpf_cnpj ORDER BY cr.sk_credor)
      INTO v_cpfs
      FROM dw_smdhc.d_credor AS cr
     WHERE cr.sk_credor <> -1
       AND cr.txt_tipo_natureza = 'F';

    v_cols := 0;
    FOR v_reg IN
        SELECT w.viewname
          FROM pg_catalog.pg_views AS w
         WHERE w.schemaname = 'api_smdhc'
         ORDER BY w.viewname
    LOOP
        v_cols := v_cols + 1;
        v_txt := NULL;
        BEGIN
            EXECUTE format('SELECT count(*) FROM api_smdhc.%I AS t '
                           'WHERE EXISTS (SELECT 1 FROM unnest($1) AS d (doc) '
                           'WHERE position(d.doc IN row_to_json(t)::TEXT) > 0)',
                           v_reg.viewname)
               INTO v_n
              USING v_cpfs;
        EXCEPTION WHEN OTHERS THEN
            v_n := NULL;
            v_txt := SQLSTATE;
        END;
        IF v_txt IS NOT NULL THEN
            RAISE EXCEPTION 'Autoverificacao [cpf_nas_views]: a view % falhou ao ser lida, SQLSTATE %',
                v_reg.viewname, v_txt;
        END IF;
        IF v_n <> 0 THEN
            RAISE EXCEPTION 'Autoverificacao [cpf_nas_views]: % linha(s) da view % contem o documento de um Credor_PF, esperado 0',
                v_n, v_reg.viewname;
        END IF;
    END LOOP;
    IF v_cols < 22 THEN
        RAISE EXCEPTION 'Autoverificacao [cpf_nas_views]: varredura percorreu so % view(s) de api_smdhc, esperado 22',
            v_cols;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 15. Processos SEI (R12.3 a R12.5, R11.6). 16 dígitos sem pontuação: 4 do órgão, 4 do ano
    --     (2024 a 2026) e 8 de sequência (7 mais o dígito final, como formatar_numero_sei,
    --     que só reparte os 16 dígitos e não recalcula dígito). Nunca a sentinela
    --     000000000000. As mensagens citam nk_* ou a ordem do exemplo, não o número.
    -- ---------------------------------------------------------------------------------
    SELECT count(*), array_to_string((array_agg(e.nk_empenho ORDER BY e.nk_empenho))[1:10], ', ')
      INTO v_n, v_lista
      FROM api_smdhc.vw_empenho_atual AS e
     WHERE e.cod_processo IS NULL
        OR e.cod_processo !~ '^[0-9]{4}(2024|2025|2026)[0-9]{8}$'
        OR e.cod_processo = '000000000000';
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [sei_formato]: % empenho(s) com cod_processo fora do formato de 16 digitos (4 do orgao, ano de 2024 a 2026, 8 de sequencia) ou sentinela, esperado 0. Empenhos: %',
            v_n, v_lista;
    END IF;

    SELECT count(DISTINCT e.cod_processo) INTO v_n
      FROM api_smdhc.vw_empenho_atual AS e;
    IF v_n <> 30 THEN
        RAISE EXCEPTION 'Autoverificacao [sei_processos_distintos]: % Processo_SEI distintos em vw_empenho_atual, esperado 30',
            v_n;
    END IF;

    -- Os 7 Processos_Exemplo (R12.4): número pontuado igual ao que formatar_numero_sei
    -- devolve, ao menos 2 empenhos e todos em 2026.
    SELECT count(*), string_agg(p.ordem::TEXT, ', ' ORDER BY p.ordem)
      INTO v_n, v_lista
      FROM (VALUES (1, '6074.2026/0001936-0'), (2, '6074.2026/0001843-1'),
                   (3, '6074.2026/0001948-8'), (4, '6074.2026/0001969-9'),
                   (5, '6074.2026/0001781-0'), (6, '6074.2026/0001951-2'),
                   (7, '6074.2026/0001972-0')) AS p (ordem, sei)
      CROSS JOIN LATERAL (
            SELECT count(*) AS empenhos, bool_and(e.ano_empenho = 2026) AS so_2026
              FROM api_smdhc.vw_empenho_atual AS e
             WHERE substr(e.cod_processo, 1, 4) || '.' || substr(e.cod_processo, 5, 4) || '/'
                   || substr(e.cod_processo, 9, 7) || '-' || substr(e.cod_processo, 16, 1) = p.sei
           ) AS x
     WHERE x.empenhos < 2
        OR x.so_2026 IS NOT TRUE;
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [sei_processos_exemplo]: % dos 7 Processos_Exemplo sem 2 ou mais empenhos, todos em 2026, esperado 0. Ordem dos exemplos: %',
            v_n, v_lista;
    END IF;

    -- O mesmo formato de 16 dígitos nos processos de contratos, reservas, liquidações e
    -- compromissos a pagar (nunca a sentinela).
    SELECT p.origem, count(*), array_to_string((array_agg(p.chave ORDER BY p.chave))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM (
            SELECT 'd_contrato' AS origem, c.nk_contrato AS chave, c.cod_processo
              FROM dw_smdhc.d_contrato AS c
             WHERE c.sk_contrato <> -1
            UNION ALL
            SELECT 'd_reserva', r.nk_reserva, r.cod_processo
              FROM dw_smdhc.d_reserva AS r
             WHERE r.sk_reserva <> -1
            UNION ALL
            SELECT 'vw_liquidacao', l.sk_liquidacao::TEXT, l.cod_processo
              FROM api_smdhc.vw_liquidacao AS l
            UNION ALL
            SELECT 'vw_compromisso_pagar_atual', c.nk_compromisso, c.processo_empenho
              FROM api_smdhc.vw_compromisso_pagar_atual AS c
           ) AS p
     WHERE p.cod_processo IS NULL
        OR p.cod_processo !~ '^[0-9]{4}(2024|2025|2026)[0-9]{8}$'
     GROUP BY p.origem
     ORDER BY p.origem
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [sei_formato_%]: % linha(s) com numero de processo fora do formato de 16 digitos, esperado 0. Chaves: %',
            v_regra, v_n, v_lista;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 16. Nomes temáticos (R8.12, R8.13, R17.13). Os PAs de 2026 são os de vw_dotacao_atual.
    --     16.1 As 14 Figuras_Exemplo aparecem na descrição de ao menos um PA.
    -- ---------------------------------------------------------------------------------
    SELECT count(*), string_agg(f.figura, ', ' ORDER BY f.figura)
      INTO v_n, v_lista
      FROM (VALUES ('Turing'), ('Ada Lovelace'), ('Grace Hopper'), ('Margaret Hamilton'),
                   ('Claude Shannon'), ('Edsger Dijkstra'), ('Barbara Liskov'),
                   ('Dennis Ritchie'), ('Aristóteles'), ('Hipátia'), ('Kant'), ('Spinoza'),
                   ('Hannah Arendt'), ('Simone de Beauvoir')) AS f (figura)
     WHERE NOT EXISTS (SELECT 1
                         FROM api_smdhc.vw_dotacao_atual AS d
                        WHERE position(f.figura IN d.desc_projeto_atividade) > 0);
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [figuras_nos_pas]: % das 14 Figuras_Exemplo sem PA de 2026 que a cite, esperado 0. Figuras: %',
            v_n, v_lista;
    END IF;

    --     16.2 Pautas: reproduz pautaPorNome (front-end-next/lib/mappers.ts), regra por regra
    --          e na mesma ordem (a primeira que casa vale), sobre o nome em minúsculas. O que não
    --          casa vira 'Outras', como em pautaDe. Os PAs 2803, 3002 e 1220 (regra por órgão)
    --          não existem no seed (16.4). Esperado: 14 PAs ou mais, nenhum 'Outras' e 9 ou
    --          mais pautas distintas.
    SELECT count(*), count(*) FILTER (WHERE p.pauta = 'Outras'), count(DISTINCT p.pauta)
      INTO v_n, v_a, v_b
      FROM (
            SELECT DISTINCT d.cod_projeto_atividade AS cod_pa,
                   CASE
                       WHEN t.nome LIKE ANY (ARRAY['%conselho tutelar%', '%conselhos tutelares%',
                                                   '%conselheiros tutelares%'])
                           THEN 'Conselhos Tutelares'
                       WHEN t.nome LIKE ANY (ARRAY['%educação em direitos humanos%',
                                                   '%educacao em direitos humanos%'])
                           THEN 'Educação em Direitos Humanos'
                       WHEN t.nome LIKE ANY (ARRAY['%ouvidoria%', '%observatório%', '%observatorio%'])
                           THEN 'Ouvidoria e Observatório'
                       WHEN t.nome LIKE ANY (ARRAY['%povos indígenas%', '%povos indigenas%',
                                                   '%indígena%', '%indigena%'])
                           THEN 'Povos Indígenas'
                       WHEN t.nome LIKE ANY (ARRAY['%igualdade racial%', '%antirracista%',
                                                   '%antirracismo%', '%racial%', '%gordofobia%'])
                           THEN 'Igualdade Racial'
                       WHEN t.nome LIKE '%lgbt%'
                           THEN 'LGBTI'
                       WHEN t.nome LIKE ANY (ARRAY['%juventude%', '%jovens%', '%jovem%'])
                           THEN 'Juventude'
                       WHEN t.nome LIKE ANY (ARRAY['%situação de rua%', '%população de rua%',
                                                   '%pop rua%', '%chapelaria%'])
                           THEN 'População em Situação de Rua'
                       WHEN t.nome LIKE ANY (ARRAY['%segurança alimentar%', '%cozinha%',
                                                   '%banco de alimentos%', '%cresan%', '%horta%'])
                           THEN 'Segurança Alimentar e Nutricional'
                       WHEN t.nome LIKE ANY (ARRAY['%imigrante%', '%migrante%', '%refugiad%',
                                                   '%trabalho decente%'])
                           THEN 'Direitos Humanos e Cidadania'
                       WHEN t.nome LIKE ANY (ARRAY['%idosa%', '%idoso%', '%terceira idade%',
                                                   '%3ª idade%', '%jomi%', '%velhice%'])
                           THEN 'Pessoa Idosa'
                       WHEN t.nome LIKE ANY (ARRAY['%criança%', '%crianca%', '%adolescente%',
                                                   '%menores%', '%gestante%', '%socioeducativ%'])
                           THEN 'Criança e Adolescente'
                       WHEN t.nome LIKE ANY (ARRAY['%mulher%', '%mulheres%', '%feminic%',
                                                   '%casa da mulher%'])
                           THEN 'Mulheres'
                       WHEN t.nome LIKE ANY (ARRAY['%memória%', '%verdade%', '%desaparecid%',
                                                   '%egresso%', '%álcool%', '%drogas%',
                                                   '%economia solidária%', '%direitos humanos%'])
                           THEN 'Direitos Humanos e Cidadania'
                       WHEN t.nome LIKE ANY (ARRAY['%administração%', '%estágio%', '%ciee%',
                                                   '%tecnologia%', '%capacitação%', '%suporte%',
                                                   '%prédios administrativos%'])
                           THEN 'Gestão e Suporte Administrativo'
                       ELSE 'Outras'
                   END AS pauta
              FROM api_smdhc.vw_dotacao_atual AS d
             CROSS JOIN LATERAL (SELECT lower(COALESCE(d.desc_projeto_atividade, '')) AS nome) AS t
           ) AS p;
    IF v_n < 14 OR v_a <> 0 OR v_b < 9 THEN
        RAISE EXCEPTION 'Autoverificacao [pautas_dos_pas]: % PA(s) em 2026 (esperado 14 ou mais), % em Outras (esperado 0), % pauta(s) distinta(s) (esperado 9 ou mais)',
            v_n, v_a, v_b;
    END IF;

    --     16.3 Emendas: o PA da dotação começa por 9 se, e somente se, ind_emnd_orcm = 'S'.
    SELECT count(*), array_to_string((array_agg(d.nk_dotacao ORDER BY d.nk_dotacao))[1:10], ', ')
      INTO v_n, v_lista
      FROM api_smdhc.vw_dotacao_atual AS d
     WHERE (upper(COALESCE(d.ind_emnd_orcm, '')) = 'S')
           IS DISTINCT FROM (COALESCE(d.cod_projeto_atividade, '') LIKE '9%');
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [pa_de_emenda_com_9]: % dotacao(oes) cujo PA de emenda nao comeca por 9 (ou PA 9 sem emenda), esperado 0. Dotacoes: %',
            v_n, v_lista;
    END IF;

    --     16.4 Nenhum PA fictício usa os códigos da regra especial de pautaDe, e todo PA tem
    --          4 dígitos (R8.12). O membro -1 fica fora.
    SELECT count(*), array_to_string((array_agg(pa.sk_projeto_atividade ORDER BY pa.sk_projeto_atividade))[1:10], ', ')
      INTO v_n, v_lista
      FROM dw_smdhc.d_projeto_atividade AS pa
     WHERE pa.sk_projeto_atividade <> -1
       AND (pa.cod_projeto_atividade IN ('2803', '3002', '1220')
            OR pa.cod_projeto_atividade !~ '^[0-9]{4}$');
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [pa_codigo_invalido]: % PA(s) com codigo 2803, 3002, 1220 ou fora de 4 digitos, esperado 0. PAs (sk_projeto_atividade): %',
            v_n, v_lista;
    END IF;

    -- =================================================================================
    -- 9.3 ESTRUTURA, VOLUME E VIEWS, blocos 17 a 27. Propriedades 3, 10, 11, 12,
    --     15, 21, 22 e 23; R5.4, R6.1, R6.4 a R6.7, R6.10, R7.1, R8.1, R8.6, R9.1, R9.2, R10.1,
    --     R12.1 a R12.5, R13.1, R13.3, R14.1, R14.7, R15.3, R15.4, R16.1 a R16.7, R23.8 a R23.11,
    --     R23.13, R23.15 e R24.1. O que 9.1 e 9.2 já cobrem fica fora e vem citado (blocos):
    --       - faixas de dotações (18 a 22), de empenhos (80 a 120, 20 ou mais por exercício), de
    --         contratos (15 a 20) e de dotações por grupo (12 a 14, 2 a 3 e 3 a 4): blocos 1, 2.5
    --         e 4.1; de 3 a 10 reservas, liquidações, compromissos e eventos: bloco 1;
    --       - 30 Processo_SEI e os 7 Processos_Exemplo: bloco 15; credores (21, 19 CNPJs e 2 CPFs),
    --         versão ativa única e mascaramento: blocos 9 a 13; as 22 views sem o CPF dos PF:
    --         bloco 14; soma por grupo maior que zero nos 8 cartões de 2026: bloco 2.7; pautas dos
    --         PAs: bloco 16; coerência de vigência e de status dos contratos: bloco 7.1.
    --     As mensagens são ASCII e não trazem documento nem número de processo SEI.
    -- =================================================================================

    -- ---------------------------------------------------------------------------------
    -- Bloco 17. Catálogo, d_tempo e os 30 membros -1 (R5.1 a R5.5), no modelo da seção 14 da DDL.
    -- ---------------------------------------------------------------------------------
    SELECT r.regra, r.encontrado, r.esperado
      INTO v_regra, v_a, v_b
      FROM (VALUES
              ('d_origem_dado',
               (SELECT count(*) FROM dw_smdhc.d_origem_dado), 3),
              ('cfg_endpoint',
               (SELECT count(*) FROM dw_smdhc.cfg_endpoint), 31),
              ('cfg_endpoint_de_origem_SOF_API',
               (SELECT count(*) FROM dw_smdhc.cfg_endpoint AS c WHERE c.cod_origem_dado = 'SOF_API'), 24),
              ('d_tempo_linhas',
               (SELECT count(*) FROM dw_smdhc.d_tempo), DATE '2101-01-01' - DATE '2003-01-01'),
              ('d_tempo_lacunas',
               (SELECT max(t.data) - min(t.data) + 1 - count(*) FROM dw_smdhc.d_tempo AS t), 0),
              ('d_tempo_primeira_data_menos_2003_01_01',
               (SELECT min(t.data) - DATE '2003-01-01' FROM dw_smdhc.d_tempo AS t), 0),
              ('d_tempo_2100_12_31_menos_ultima_data',
               (SELECT DATE '2100-12-31' - max(t.data) FROM dw_smdhc.d_tempo AS t), 0)
           ) AS r (regra, encontrado, esperado)
     WHERE r.encontrado IS DISTINCT FROM r.esperado
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [catalogo_%]: encontrado %, esperado %',
            v_regra, v_a, v_b;
    END IF;

    -- Cada uma das 30 dimensões tem exatamente um membro -1 (R5.3).
    FOR v_reg IN
        SELECT m.tabela, m.coluna
          FROM (VALUES
                ('d_empresa', 'sk_empresa'), ('d_orgao', 'sk_orgao'), ('d_unidade', 'sk_unidade'),
                ('d_funcao', 'sk_funcao'), ('d_subfuncao', 'sk_subfuncao'),
                ('d_programa', 'sk_programa'),
                ('d_projeto_atividade', 'sk_projeto_atividade'),
                ('d_categoria_despesa', 'sk_categoria_despesa'),
                ('d_grupo_despesa', 'sk_grupo_despesa'), ('d_modalidade', 'sk_modalidade'),
                ('d_elemento', 'sk_elemento'), ('d_subelemento', 'sk_subelemento'),
                ('d_item_despesa', 'sk_item_despesa'),
                ('d_natureza_despesa', 'sk_natureza_despesa'),
                ('d_fonte_recurso', 'sk_fonte_recurso'),
                ('d_tipo_credito_orcamentario', 'sk_tipo_credito_orc'),
                ('d_emenda', 'sk_emenda'), ('d_administracao', 'sk_administracao'),
                ('d_conta_receita', 'sk_conta_receita'), ('d_credor', 'sk_credor'),
                ('d_coordenacao', 'sk_coordenacao'), ('d_politica', 'sk_politica'),
                ('d_tipo_contrato', 'sk_tipo_contrato'),
                ('d_categoria_contrato', 'sk_categoria_contrato'),
                ('d_origem_contrato', 'sk_origem_contrato'), ('d_dotacao', 'sk_dotacao'),
                ('d_reserva', 'sk_reserva'), ('d_empenho', 'sk_empenho'),
                ('d_contrato', 'sk_contrato'), ('d_compromisso_pagar', 'sk_compromisso')
               ) AS m (tabela, coluna)
         ORDER BY m.tabela
    LOOP
        EXECUTE format('SELECT count(*) FROM dw_smdhc.%I WHERE %I = -1', v_reg.tabela, v_reg.coluna)
           INTO v_n;
        IF v_n <> 1 THEN
            RAISE EXCEPTION 'Autoverificacao [membro_desconhecido]: a tabela % tem % linha(s) com % = -1, esperado 1',
                v_reg.tabela, v_n, v_reg.coluna;
        END IF;
    END LOOP;

    -- ---------------------------------------------------------------------------------
    -- Bloco 18. Volume por tabela (R23.8, R24.1). O laço sobre pg_tables lê todas as tabelas base de
    --     dw_smdhc sem lista manual e guarda as contagens em v_cont (também alimenta o NOTICE
    --     final). A lista abaixo traz as linhas reais do seed e os membros -1 de cada tabela;
    --     uma tabela fora dela, ou ausente do banco, é falha. As faixas por entidade são as de
    --     R23.8, nos blocos 1, 2, 4 e 19 (2 cargas valem na faixa de 2 a 3).
    -- ---------------------------------------------------------------------------------
    v_cont := '{}'::JSONB;
    FOR v_reg IN
        SELECT t.tablename::TEXT AS tabela
          FROM pg_catalog.pg_tables AS t
         WHERE t.schemaname = 'dw_smdhc'
         ORDER BY t.tablename
    LOOP
        EXECUTE format('SELECT count(*) FROM dw_smdhc.%I', v_reg.tabela) INTO v_n;
        v_cont := v_cont || jsonb_build_object(v_reg.tabela, v_n);
    END LOOP;

    SELECT COALESCE(x.tabela, k.tabela), COALESCE(k.linhas::BIGINT, -1), COALESCE(x.reais + x.membro, -1)
      INTO v_regra, v_n, v_b
      FROM (VALUES
              -- tabela, linhas reais do seed, membro -1 (1 nas 30 dimensões)
              ('b_contrato_coordenacao', 0, 0), ('b_contrato_credor', 22, 0),
              ('b_contrato_dotacao', 0, 0), ('b_dotacao_coordenacao', 0, 0),
              ('b_dotacao_politica', 0, 0), ('cfg_endpoint', 31, 0), ('controle_carga', 2, 0),
              ('d_administracao', 2, 1), ('d_categoria_contrato', 2, 1),
              ('d_categoria_despesa', 6, 1), ('d_compromisso_pagar', 6, 1),
              ('d_conta_receita', 0, 1), ('d_contrato', 18, 1), ('d_coordenacao', 3, 1),
              ('d_credor', 21, 1), ('d_dotacao', 24, 1), ('d_elemento', 27, 1),
              ('d_emenda', 0, 1), ('d_empenho', 90, 1), ('d_empresa', 3, 1),
              ('d_fonte_recurso', 6, 1), ('d_funcao', 6, 1), ('d_grupo_despesa', 9, 1),
              ('d_item_despesa', 0, 1), ('d_modalidade', 9, 1), ('d_natureza_despesa', 27, 1),
              ('d_orgao', 6, 1), ('d_origem_contrato', 2, 1), ('d_origem_dado', 3, 0),
              ('d_politica', 4, 1), ('d_programa', 6, 1), ('d_projeto_atividade', 22, 1),
              ('d_reserva', 6, 1), ('d_subelemento', 0, 1), ('d_subfuncao', 6, 1),
              ('d_tempo', 35794, 0), ('d_tipo_contrato', 3, 1),
              ('d_tipo_credito_orcamentario', 3, 1), ('d_unidade', 12, 1),
              ('erro_registro_carga', 0, 0), ('etl_requisicao', 20, 0),
              ('f_compromisso_pagar_snapshot', 6, 0), ('f_contrato_evento', 8, 0),
              ('f_contrato_indice_anual', 0, 0), ('f_contrato_mensal', 0, 0),
              ('f_contrato_snapshot', 18, 0), ('f_despesa_credor_sof_snapshot', 0, 0),
              ('f_despesa_sof_snapshot', 12, 0), ('f_dotacao_sof_snapshot', 20, 0),
              ('f_empenho_snapshot_mensal', 90, 0), ('f_execucao_painel_snapshot', 0, 0),
              ('f_liquidacao', 8, 0), ('f_movimento_receita_snapshot', 0, 0),
              ('f_reserva_snapshot', 6, 0), ('stg_raw_json', 0, 0)
           ) AS x (tabela, reais, membro)
      FULL JOIN jsonb_each_text(v_cont) AS k (tabela, linhas)
             ON k.tabela = x.tabela
     WHERE x.tabela IS NULL OR k.tabela IS NULL OR k.linhas::BIGINT <> x.reais + x.membro
     ORDER BY COALESCE(x.tabela, k.tabela)
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [volume_tabela]: a tabela % tem % linha(s), esperado % (-1 indica tabela ausente do banco ou fora da lista)',
            v_regra, v_n, v_b;
    END IF;

    -- Total fora de d_tempo (R24.1).
    SELECT COALESCE(sum(k.linhas::BIGINT), 0)
      INTO v_tot
      FROM jsonb_each_text(v_cont) AS k (tabela, linhas)
     WHERE k.tabela <> 'd_tempo';
    IF v_tot > 3000 THEN
        RAISE EXCEPTION 'Autoverificacao [volume_total]: % linha(s) fora de d_tempo, esperado no maximo 3000',
            v_tot;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 19. Volume por entidade (R23.8), além do que os blocos 1, 2 e 4 já conferem.
    -- ---------------------------------------------------------------------------------

    -- 19.1 Por exercício: 2 órgãos e 8 a 12 elementos de despesa reais (sem -1), também em 2024
    --      e 2025 (premissa da spec), e uma natureza de despesa por elemento.
    SELECT x.regra || ' em ' || y.ano::TEXT, c.n, x.minimo, x.maximo
      INTO v_regra, v_n, v_a, v_b
      FROM (VALUES (2024), (2025), (2026)) AS y (ano)
     CROSS JOIN (VALUES ('orgaos', 2, 2),
                        ('elementos de despesa reais', 8, 12),
                        ('naturezas de despesa', 8, 12)) AS x (regra, minimo, maximo)
     CROSS JOIN LATERAL (
            SELECT CASE x.regra
                       WHEN 'orgaos' THEN
                           (SELECT count(*) FROM dw_smdhc.d_orgao AS o
                             WHERE o.sk_orgao <> -1 AND o.ano_exercicio = y.ano)
                       WHEN 'elementos de despesa reais' THEN
                           (SELECT count(*) FROM dw_smdhc.d_elemento AS el
                             WHERE el.sk_elemento <> -1 AND el.cod_elemento <> '-1'
                               AND el.ano_exercicio = y.ano)
                       ELSE
                           (SELECT count(*) FROM dw_smdhc.d_natureza_despesa AS nd
                             WHERE nd.sk_natureza_despesa <> -1 AND nd.ano_exercicio = y.ano)
                   END AS n) AS c
     WHERE c.n NOT BETWEEN x.minimo AND x.maximo
     ORDER BY y.ano, x.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [volume_por_exercicio]: % tem %, esperado entre % e %',
            v_regra, v_n, v_a, v_b;
    END IF;

    -- 19.2 Elementos de despesa dos empenhos (R19.5, R22.7): ao menos 6 por exercício e de 8 a
    --      12 em 2026, nenhum -1 nem sem descrição (a tela mostraria "Elemento não informado").
    SELECT y.ano::TEXT, c.n, c.invalidos
      INTO v_regra, v_n, v_a
      FROM (VALUES (2024), (2025), (2026)) AS y (ano)
     CROSS JOIN LATERAL (
            SELECT count(DISTINCT e.cod_elemento) AS n,
                   count(*) FILTER (WHERE e.cod_elemento IS NULL OR e.cod_elemento = '-1'
                                      OR COALESCE(btrim(e.desc_elemento), '') = '') AS invalidos
              FROM api_smdhc.vw_empenho_atual AS e
             WHERE e.ano_empenho = y.ano) AS c
     WHERE c.invalidos <> 0 OR c.n < 6 OR (y.ano = 2026 AND c.n NOT BETWEEN 8 AND 12)
     ORDER BY y.ano
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [elementos_dos_empenhos]: o exercicio % tem % elemento(s) distinto(s) e % empenho(s) sem elemento real, esperado 6 ou mais (8 a 12 em 2026) e 0',
            v_regra, v_n, v_a;
    END IF;

    -- 19.3 Dotações por grupo no valor do seed (13 Atividades, 3 Folha e 4 Emendas); o bloco 2.5
    --      confere só as faixas.
    SELECT x.grupo, c.n, x.esperado
      INTO v_regra, v_n, v_a
      FROM (VALUES ('Atividades', 13), ('Folha', 3), ('Emendas', 4)) AS x (grupo, esperado)
     CROSS JOIN LATERAL (
            SELECT count(*) AS n
              FROM api_smdhc.vw_dotacao_atual AS d
             WHERE CASE WHEN d.is_emenda_parlamentar THEN 'Emendas'
                        WHEN d.cod_grupo = '1' THEN 'Folha'
                        ELSE 'Atividades' END = x.grupo) AS c
     WHERE c.n <> x.esperado
     ORDER BY x.grupo
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [dotacao_por_grupo_do_seed]: grupo % tem % dotacao(oes), esperado %',
            v_regra, v_n, v_a;
    END IF;

    -- 19.4 Contratos (R13.1, R13.7, R21.2): 11 Vigentes e 7 Encerrados, 6, 7 e 5 por ano de
    --      contrato, 10 no órgão SMFCT e 8 no FMEACA (ao menos 3 em cada, R21.2). O bloco 7.2
    --      confere só os mínimos de 8 e de 4.
    SELECT r.regra, r.encontrado, r.esperado
      INTO v_regra, v_a, v_b
      FROM (VALUES
              ('Vigente', (SELECT count(*) FROM api_smdhc.vw_contrato_atual AS c
                            WHERE c.status = 'Vigente'), 11),
              ('Encerrado', (SELECT count(*) FROM api_smdhc.vw_contrato_atual AS c
                              WHERE c.status = 'Encerrado'), 7),
              ('ano_contrato 2024', (SELECT count(*) FROM api_smdhc.vw_contrato_atual AS c
                                      WHERE c.ano_contrato = 2024), 6),
              ('ano_contrato 2025', (SELECT count(*) FROM api_smdhc.vw_contrato_atual AS c
                                      WHERE c.ano_contrato = 2025), 7),
              ('ano_contrato 2026', (SELECT count(*) FROM api_smdhc.vw_contrato_atual AS c
                                      WHERE c.ano_contrato = 2026), 5),
              ('orgao SMFCT', (SELECT count(*) FROM api_smdhc.vw_contrato_atual AS c
                                WHERE c.sigla_orgao = 'SMFCT'), 10),
              ('orgao FMEACA', (SELECT count(*) FROM api_smdhc.vw_contrato_atual AS c
                                 WHERE c.sigla_orgao = 'FMEACA'), 8)
           ) AS r (regra, encontrado, esperado)
     WHERE r.encontrado IS DISTINCT FROM r.esperado
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [contratos_do_seed]: contratos com %: encontrado %, esperado %',
            v_regra, v_a, v_b;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 20. Competências e datas (R23.10, R8.6, R9.1, R9.2, R12.2, R14.3, R15.3).
    -- ---------------------------------------------------------------------------------

    -- 20.1 Dotação: uma só competência (11/2026), extração em 2026-12-01 e 2024 e 2025 sem fato
    --      de dotação (o ano trocaria de fonte). O bloco 2.1 confere o ano da view.
    SELECT r.regra, r.encontrado, r.esperado
      INTO v_regra, v_a, v_b
      FROM (VALUES
              ('f_dotacao_sof_snapshot_fora_da_competencia_11_2026',
               (SELECT count(*) FROM dw_smdhc.f_dotacao_sof_snapshot AS f
                 WHERE f.ano_exercicio IS DISTINCT FROM 2026 OR f.ano_execucao IS DISTINCT FROM 2026
                    OR f.mes_referencia IS DISTINCT FROM 11
                    OR f.data_competencia IS DISTINCT FROM DATE '2026-11-01'), 0),
              ('f_dotacao_sof_snapshot_competencias_distintas',
               (SELECT count(DISTINCT f.data_competencia) FROM dw_smdhc.f_dotacao_sof_snapshot AS f), 1),
              ('f_dotacao_sof_snapshot_com_extracao_diferente_de_2026_12_01',
               (SELECT count(*) FROM dw_smdhc.f_dotacao_sof_snapshot AS f
                 WHERE f.data_extracao_fonte IS DISTINCT FROM DATE '2026-12-01'), 0),
              ('vw_dotacao_atual_maior_data_extracao_fonte_menos_2026_12_01',
               (SELECT max(d.data_extracao_fonte) - DATE '2026-12-01'
                  FROM api_smdhc.vw_dotacao_atual AS d), 0),
              ('vw_dotacao_atual_fora_da_competencia_11_2026',
               (SELECT count(*) FROM api_smdhc.vw_dotacao_atual AS d
                 WHERE d.ano_execucao IS DISTINCT FROM 2026 OR d.mes_referencia IS DISTINCT FROM 11
                    OR d.data_competencia IS DISTINCT FROM DATE '2026-11-01'), 0)
           ) AS r (regra, encontrado, esperado)
     WHERE r.encontrado IS DISTINCT FROM r.esperado
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [competencia_dotacao_%]: encontrado %, esperado %',
            v_regra, v_a, v_b;
    END IF;

    -- 20.2 Despesa SOF: só 2024 e 2025, só os meses 6, 9 e 12 (6 combinações), nenhuma linha de
    --      2026 e data_competencia no dia 1 do mês. Os blocos 3.1 a 3.3 conferem órgãos e séries.
    SELECT r.regra, r.encontrado, r.esperado
      INTO v_regra, v_a, v_b
      FROM (VALUES
              ('linhas_de_2026',
               (SELECT count(*) FROM api_smdhc.vw_despesa_sof AS s WHERE s.ano_dotacao = 2026), 0),
              ('linhas_fora_de_2024_e_2025_ou_dos_meses_6_9_12',
               (SELECT count(*) FROM api_smdhc.vw_despesa_sof AS s
                 WHERE s.ano_dotacao NOT IN (2024, 2025) OR s.mes_dotacao NOT IN (6, 9, 12)), 0),
              ('combinacoes_de_ano_e_mes',
               (SELECT count(*) FROM (SELECT DISTINCT s.ano_dotacao, s.mes_dotacao
                                        FROM api_smdhc.vw_despesa_sof AS s) AS t), 6),
              ('data_competencia_fora_do_dia_1_do_mes',
               (SELECT count(*) FROM api_smdhc.vw_despesa_sof AS s
                 WHERE s.data_competencia IS DISTINCT FROM make_date(s.ano_dotacao, s.mes_dotacao, 1)), 0),
              ('f_despesa_sof_snapshot_de_2026',
               (SELECT count(*) FROM dw_smdhc.f_despesa_sof_snapshot AS f WHERE f.ano_dotacao = 2026), 0)
           ) AS r (regra, encontrado, esperado)
     WHERE r.encontrado IS DISTINCT FROM r.esperado
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [despesa_sof_%]: encontrado %, esperado %',
            v_regra, v_a, v_b;
    END IF;

    -- 20.3 Empenhos e reservas: as competências são 12/2024, 12/2025 e 11/2026 (empenhos) e
    --      11/2026 (reservas), com data_competencia no dia 1. O bloco 8 confere só a unicidade
    --      por exercício.
    SELECT x.tabela, count(*)
      INTO v_regra, v_n
      FROM (
            SELECT 'f_empenho_snapshot_mensal' AS tabela, f.ano_referencia,
                   f.mes_referencia::INT AS mes, f.data_competencia
              FROM dw_smdhc.f_empenho_snapshot_mensal AS f
            UNION ALL
            SELECT 'f_reserva_snapshot', f.ano_referencia, f.mes_referencia::INT, f.data_competencia
              FROM dw_smdhc.f_reserva_snapshot AS f
           ) AS x
     WHERE NOT COALESCE(
               (x.tabela = 'f_empenho_snapshot_mensal'
                AND (x.ano_referencia, x.mes) IN ((2024, 12), (2025, 12), (2026, 11))
                AND x.data_competencia = make_date(x.ano_referencia, x.mes, 1))
               OR (x.tabela = 'f_reserva_snapshot' AND x.ano_referencia = 2026 AND x.mes = 11
                   AND x.data_competencia = DATE '2026-11-01'),
               FALSE)
     GROUP BY x.tabela
     ORDER BY x.tabela
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [competencia_fora_do_esperado]: % linha(s) de % fora da competencia esperada (empenhos 12/2024, 12/2025 e 11/2026; reservas 11/2026), esperado 0',
            v_n, v_regra;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 21. Cargas e requisições (R6.1, R6.4 a R6.7, R6.10, R23.11).
    -- ---------------------------------------------------------------------------------

    -- 21.1 Estado das cargas e das requisições, formato do hash, método por origem e endpoints
    --      usados pelo seed (PAINEL_DOTACOES 1, PAINEL_RESERVAS 1, despesas 6, empenhos 3,
    --      liquidacoes 5, compromissosPagar 1 e contratos 3, ver seção 5).
    SELECT r.regra, r.encontrado, r.esperado
      INTO v_regra, v_a, v_b
      FROM (VALUES
              ('cargas_com_status_diferente_de_SUCESSO',
               (SELECT count(*) FROM dw_smdhc.controle_carga AS c
                 WHERE c.status IS DISTINCT FROM 'SUCESSO'), 0),
              ('cargas_sem_finalizado_em',
               (SELECT count(*) FROM dw_smdhc.controle_carga AS c WHERE c.finalizado_em IS NULL), 0),
              ('cargas_com_mensagem_de_erro',
               (SELECT count(*) FROM dw_smdhc.controle_carga AS c WHERE c.mensagem_erro IS NOT NULL), 0),
              ('codigo_execucao_repetido',
               (SELECT count(*) - count(DISTINCT c.codigo_execucao) FROM dw_smdhc.controle_carga AS c), 0),
              ('origens_PAINEL_e_SOF_API_com_carga',
               (SELECT count(DISTINCT c.cod_origem_dado) FROM dw_smdhc.controle_carga AS c
                 WHERE c.cod_origem_dado IN ('PAINEL', 'SOF_API')), 2),
              ('cargas_com_qtd_requisicoes_diferente_da_contagem',
               (SELECT count(*) FROM dw_smdhc.controle_carga AS c
                 WHERE c.qtd_requisicoes IS DISTINCT FROM
                       (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r WHERE r.id_carga = c.id_carga)), 0),
              ('requisicoes_com_status_sof_diferente_de_OK',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                 WHERE r.status_sof IS DISTINCT FROM 'OK'), 0),
              ('requisicoes_PENDENTE',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r WHERE r.status_sof = 'PENDENTE'), 0),
              ('requisicoes_sem_finalizado_em',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r WHERE r.finalizado_em IS NULL), 0),
              ('requisicoes_com_finalidade_diferente_de_PUBLICACAO',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                 WHERE r.finalidade IS DISTINCT FROM 'PUBLICACAO'), 0),
              ('requisicoes_sem_ano_referencia',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r WHERE r.ano_referencia IS NULL), 0),
              ('hash_parametros_fora_do_formato_de_128_hexadecimais',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                 WHERE r.hash_parametros::TEXT !~ '^[0-9a-f]{128}$'), 0),
              ('hash_parametros_diferente_do_sha512_dos_parametros',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                 WHERE r.hash_parametros::TEXT IS DISTINCT FROM
                       encode(sha512(convert_to(r.parametros::TEXT, 'UTF8')), 'hex')), 0),
              ('requisicoes_com_metodo_diferente_do_da_origem',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                  JOIN dw_smdhc.controle_carga AS c ON c.id_carga = r.id_carga
                 WHERE r.metodo IS DISTINCT FROM CASE c.cod_origem_dado
                                                     WHEN 'SOF_API' THEN 'GET' ELSE 'FILE' END), 0),
              ('requisicoes_com_http_status_incoerente_com_o_metodo',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                 WHERE (r.metodo = 'GET' AND NOT COALESCE(r.http_status BETWEEN 200 AND 299, FALSE))
                    OR (r.metodo = 'FILE' AND r.http_status IS NOT NULL)), 0),
              ('requisicoes_de_endpoint_que_o_seed_nao_usa',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                 WHERE r.cod_endpoint NOT IN ('PAINEL_DOTACOES', 'PAINEL_RESERVAS', 'despesas',
                                              'empenhos', 'liquidacoes', 'compromissosPagar',
                                              'contratos')), 0),
              ('requisicoes_PAINEL_DOTACOES',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                 WHERE r.cod_endpoint = 'PAINEL_DOTACOES'), 1),
              ('requisicoes_PAINEL_RESERVAS',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                 WHERE r.cod_endpoint = 'PAINEL_RESERVAS'), 1),
              ('requisicoes_despesas',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r WHERE r.cod_endpoint = 'despesas'), 6),
              ('requisicoes_empenhos',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r WHERE r.cod_endpoint = 'empenhos'), 3),
              ('requisicoes_liquidacoes',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                 WHERE r.cod_endpoint = 'liquidacoes'), 5),
              ('requisicoes_compromissosPagar',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                 WHERE r.cod_endpoint = 'compromissosPagar'), 1),
              ('requisicoes_contratos',
               (SELECT count(*) FROM dw_smdhc.etl_requisicao AS r
                 WHERE r.cod_endpoint = 'contratos'), 3)
           ) AS r (regra, encontrado, esperado)
     WHERE r.encontrado IS DISTINCT FROM r.esperado
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [carga_requisicao_%]: encontrado %, esperado %',
            v_regra, v_a, v_b;
    END IF;

    -- 21.2 qtd_registros de cada requisição igual às linhas de fato que ela cobre. Os eventos de
    --      contrato (f_contrato_evento) não entram na contagem de 'contratos' (seção 5).
    SELECT count(*),
           array_to_string((array_agg(r.cod_endpoint || ' #' || r.id_requisicao::TEXT
                                      ORDER BY r.id_requisicao))[1:10], ', ')
      INTO v_n, v_lista
      FROM dw_smdhc.etl_requisicao AS r
      LEFT JOIN (
            SELECT u.id_requisicao, count(*) AS linhas
              FROM (SELECT f.id_requisicao FROM dw_smdhc.f_dotacao_sof_snapshot AS f
                    UNION ALL SELECT f.id_requisicao FROM dw_smdhc.f_reserva_snapshot AS f
                    UNION ALL SELECT f.id_requisicao FROM dw_smdhc.f_despesa_sof_snapshot AS f
                    UNION ALL SELECT f.id_requisicao FROM dw_smdhc.f_empenho_snapshot_mensal AS f
                    UNION ALL SELECT f.id_requisicao FROM dw_smdhc.f_liquidacao AS f
                    UNION ALL SELECT f.id_requisicao FROM dw_smdhc.f_compromisso_pagar_snapshot AS f
                    UNION ALL SELECT f.id_requisicao FROM dw_smdhc.f_contrato_snapshot AS f) AS u
             GROUP BY u.id_requisicao
           ) AS q ON q.id_requisicao = r.id_requisicao
     WHERE r.qtd_registros IS DISTINCT FROM COALESCE(q.linhas, 0);
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [requisicao_qtd_registros]: % requisicao(oes) com qtd_registros diferente das linhas de fato, esperado 0. Requisicoes: %',
            v_n, v_lista;
    END IF;

    -- 21.3 Cada fato aponta para a requisição do seu endpoint, da sua carga e do seu ano e mês
    --      (ano_referencia e mes_referencia da requisição vêm dos parâmetros, ver seção 5). As
    --      liquidações conferem também o codEmpenho dos parâmetros.
    SELECT x.tabela, count(*),
           array_to_string((array_agg(x.chave ORDER BY x.chave))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM (
            SELECT 'f_dotacao_sof_snapshot' AS tabela, f.sk_fato_dotacao_sof::TEXT AS chave,
                   f.id_carga, f.id_requisicao, 'PAINEL_DOTACOES' AS endpoint,
                   f.ano_execucao AS ano, f.mes_referencia::INT AS mes, NULL::TEXT AS cod_extra
              FROM dw_smdhc.f_dotacao_sof_snapshot AS f
            UNION ALL
            SELECT 'f_reserva_snapshot', f.sk_fato_reserva::TEXT, f.id_carga, f.id_requisicao,
                   'PAINEL_RESERVAS', f.ano_referencia, f.mes_referencia::INT, NULL
              FROM dw_smdhc.f_reserva_snapshot AS f
            UNION ALL
            SELECT 'f_despesa_sof_snapshot', f.sk_fato_despesa_sof::TEXT, f.id_carga, f.id_requisicao,
                   'despesas', f.ano_dotacao, f.mes_dotacao::INT, NULL
              FROM dw_smdhc.f_despesa_sof_snapshot AS f
            UNION ALL
            SELECT 'f_empenho_snapshot_mensal', f.sk_fato_empenho::TEXT, f.id_carga, f.id_requisicao,
                   'empenhos', f.ano_referencia, f.mes_referencia::INT, NULL
              FROM dw_smdhc.f_empenho_snapshot_mensal AS f
            UNION ALL
            SELECT 'f_liquidacao', f.sk_liquidacao::TEXT, f.id_carga, f.id_requisicao,
                   'liquidacoes', e.ano_empenho, NULL, e.cod_empenho::TEXT
              FROM dw_smdhc.f_liquidacao AS f
              JOIN dw_smdhc.d_empenho AS e ON e.sk_empenho = f.sk_empenho
            UNION ALL
            SELECT 'f_compromisso_pagar_snapshot', f.sk_fato_compromisso::TEXT, f.id_carga,
                   f.id_requisicao, 'compromissosPagar', c.ano_empenho, NULL, NULL
              FROM dw_smdhc.f_compromisso_pagar_snapshot AS f
              JOIN dw_smdhc.d_compromisso_pagar AS c ON c.sk_compromisso = f.sk_compromisso
            UNION ALL
            SELECT 'f_contrato_snapshot', f.sk_fato_contrato::TEXT, f.id_carga, f.id_requisicao,
                   'contratos', c.ano_contrato, NULL, NULL
              FROM dw_smdhc.f_contrato_snapshot AS f
              JOIN dw_smdhc.d_contrato AS c ON c.sk_contrato = f.sk_contrato
            UNION ALL
            SELECT 'f_contrato_evento', f.sk_evento::TEXT, f.id_carga, f.id_requisicao,
                   'contratos', c.ano_contrato, NULL, NULL
              FROM dw_smdhc.f_contrato_evento AS f
              JOIN dw_smdhc.d_contrato AS c ON c.sk_contrato = f.sk_contrato
           ) AS x
      JOIN dw_smdhc.etl_requisicao AS r
        ON r.id_requisicao = x.id_requisicao
     WHERE r.id_carga IS DISTINCT FROM x.id_carga
        OR r.cod_endpoint IS DISTINCT FROM x.endpoint
        OR r.ano_referencia IS DISTINCT FROM x.ano
        OR r.mes_referencia::INT IS DISTINCT FROM x.mes
        OR (x.cod_extra IS NOT NULL AND r.parametros ->> 'codEmpenho' IS DISTINCT FROM x.cod_extra)
     GROUP BY x.tabela
     ORDER BY x.tabela
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [fato_requisicao_%]: % linha(s) apontam para requisicao de outra carga, de outro endpoint ou de outro ano e mes, esperado 0. Chaves: %',
            v_regra, v_n, v_lista;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 22. Versionamento (R6.12, R15.2): nenhuma linha com versao_ativa falsa, versao 1,
    --     valido_ate e id_carga_fim nulos em d_credor e d_dotacao (membros -1 fora), e ponte de
    --     contrato e credor ativa, aberta e ligada a carga SUCESSO ou PARCIAL da mesma origem.
    -- ---------------------------------------------------------------------------------
    SELECT r.regra, r.encontrado, r.esperado
      INTO v_regra, v_a, v_b
      FROM (VALUES
              ('d_credor_com_versao_ativa_falsa',
               (SELECT count(*) FROM dw_smdhc.d_credor AS c
                 WHERE c.sk_credor <> -1 AND c.versao_ativa IS NOT TRUE), 0),
              ('d_credor_fora_de_versao_1_com_valido_ate_e_id_carga_fim_nulos',
               (SELECT count(*) FROM dw_smdhc.d_credor AS c
                 WHERE c.sk_credor <> -1
                   AND (c.versao = 1 AND c.valido_ate IS NULL AND c.id_carga_fim IS NULL) IS NOT TRUE), 0),
              ('d_dotacao_com_versao_ativa_falsa',
               (SELECT count(*) FROM dw_smdhc.d_dotacao AS d
                 WHERE d.sk_dotacao <> -1 AND d.versao_ativa IS NOT TRUE), 0),
              ('d_dotacao_fora_de_versao_1_com_valido_ate_e_id_carga_fim_nulos',
               (SELECT count(*) FROM dw_smdhc.d_dotacao AS d
                 WHERE d.sk_dotacao <> -1
                   AND (d.versao = 1 AND d.valido_ate IS NULL AND d.id_carga_fim IS NULL) IS NOT TRUE), 0),
              ('b_contrato_credor_inativo_ou_encerrado',
               (SELECT count(*) FROM dw_smdhc.b_contrato_credor AS b
                 WHERE (b.ativo AND b.valido_ate IS NULL AND b.id_carga_fim IS NULL) IS NOT TRUE), 0),
              ('b_contrato_credor_sem_carga_SUCESSO_ou_PARCIAL_da_mesma_origem',
               (SELECT count(*) FROM dw_smdhc.b_contrato_credor AS b
                 WHERE NOT EXISTS (SELECT 1 FROM dw_smdhc.controle_carga AS c
                                    WHERE c.id_carga = b.id_carga
                                      AND c.cod_origem_dado = b.cod_origem_dado
                                      AND c.status IN ('SUCESSO', 'PARCIAL'))), 0)
           ) AS r (regra, encontrado, esperado)
     WHERE r.encontrado IS DISTINCT FROM r.esperado
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [versionamento_%]: % linha(s), esperado %',
            v_regra, v_a, v_b;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 23. Chaves -1 e identidades.
    -- ---------------------------------------------------------------------------------

    -- 23.1 Nenhuma chave estrangeira cai em -1 (nem fica nula) onde o design exige membro real.
    --      Ficam de fora, por desenho, sk_emenda (d_emenda só tem o membro -1) e sk_subelemento
    --      de d_natureza_despesa (-1), e as chaves nulas de f_despesa_sof_snapshot, que não são
    --      de empresa nem de órgão.
    FOR v_reg IN
        SELECT m.tabela, m.pk, c.coluna
          FROM (VALUES
                ('d_orgao', 'sk_orgao', ARRAY['sk_empresa']),
                ('d_unidade', 'sk_unidade', ARRAY['sk_orgao']),
                ('d_grupo_despesa', 'sk_grupo_despesa', ARRAY['sk_categoria_despesa']),
                ('d_modalidade', 'sk_modalidade', ARRAY['sk_grupo_despesa']),
                ('d_elemento', 'sk_elemento', ARRAY['sk_modalidade']),
                ('d_natureza_despesa', 'sk_natureza_despesa',
                 ARRAY['sk_categoria_despesa', 'sk_grupo_despesa', 'sk_modalidade', 'sk_elemento']),
                ('d_dotacao', 'sk_dotacao',
                 ARRAY['sk_empresa', 'sk_orgao', 'sk_unidade', 'sk_funcao', 'sk_subfuncao',
                       'sk_programa', 'sk_projeto_atividade', 'sk_natureza_despesa',
                       'sk_fonte_recurso', 'sk_tipo_credito_orc', 'sk_administracao']),
                ('d_empenho', 'sk_empenho', ARRAY['sk_empresa']),
                ('d_contrato', 'sk_contrato',
                 ARRAY['sk_empresa', 'sk_orgao', 'sk_tipo_contrato', 'sk_categoria_contrato',
                       'sk_origem_contrato']),
                ('d_compromisso_pagar', 'sk_compromisso',
                 ARRAY['sk_empenho', 'sk_empresa', 'sk_orgao', 'sk_unidade', 'sk_credor']),
                ('f_dotacao_sof_snapshot', 'sk_fato_dotacao_sof',
                 ARRAY['sk_dotacao', 'sk_coordenacao', 'sk_politica']),
                ('f_reserva_snapshot', 'sk_fato_reserva',
                 ARRAY['sk_reserva', 'sk_dotacao', 'sk_orgao', 'sk_unidade', 'sk_orgao_executor',
                       'sk_unidade_executora', 'sk_funcao', 'sk_subfuncao', 'sk_programa',
                       'sk_projeto_atividade', 'sk_natureza_despesa', 'sk_fonte_recurso',
                       'sk_coordenacao', 'sk_politica']),
                ('f_despesa_sof_snapshot', 'sk_fato_despesa_sof', ARRAY['sk_empresa', 'sk_orgao']),
                ('f_empenho_snapshot_mensal', 'sk_fato_empenho',
                 ARRAY['sk_empenho', 'sk_dotacao', 'sk_credor', 'sk_orgao', 'sk_unidade',
                       'sk_orgao_executor', 'sk_unidade_executora', 'sk_funcao', 'sk_subfuncao',
                       'sk_programa', 'sk_projeto_atividade', 'sk_natureza_despesa',
                       'sk_fonte_recurso', 'sk_fonte_recurso_exec', 'sk_coordenacao',
                       'sk_politica']),
                ('f_liquidacao', 'sk_liquidacao', ARRAY['sk_empenho', 'sk_credor']),
                ('f_compromisso_pagar_snapshot', 'sk_fato_compromisso', ARRAY['sk_compromisso']),
                ('f_contrato_snapshot', 'sk_fato_contrato', ARRAY['sk_contrato']),
                ('f_contrato_evento', 'sk_evento', ARRAY['sk_contrato']),
                ('b_contrato_credor', 'sk_contrato_credor', ARRAY['sk_contrato', 'sk_credor'])
               ) AS m (tabela, pk, colunas)
         CROSS JOIN LATERAL unnest(m.colunas) AS c (coluna)
         ORDER BY m.tabela, c.coluna
    LOOP
        EXECUTE format('SELECT count(*) FROM dw_smdhc.%I WHERE %I <> -1 AND COALESCE(%I, -1) = -1',
                       v_reg.tabela, v_reg.pk, v_reg.coluna)
           INTO v_n;
        IF v_n <> 0 THEN
            RAISE EXCEPTION 'Autoverificacao [chave_menos_um_indevida]: % linha(s) de % com % igual a -1 ou nula, esperado 0',
                v_n, v_reg.tabela, v_reg.coluna;
        END IF;
    END LOOP;

    -- 23.2 Identidades coerentes com RESTART IDENTITY (seção 1): em toda coluna de identidade de
    --      dw_smdhc, as linhas reais (chave diferente de -1) têm chaves de 1 a N, sem lacuna.
    v_cols := 0;
    FOR v_reg IN
        SELECT c.table_name::TEXT AS tabela, c.column_name::TEXT AS coluna
          FROM information_schema.columns AS c
          JOIN information_schema.tables AS t
            ON t.table_schema = c.table_schema
           AND t.table_name = c.table_name
         WHERE c.table_schema = 'dw_smdhc'
           AND t.table_type = 'BASE TABLE'
           AND c.is_identity = 'YES'
         ORDER BY c.table_name, c.column_name
    LOOP
        v_cols := v_cols + 1;
        EXECUTE format('SELECT count(*), COALESCE(min(%1$I), 0), COALESCE(max(%1$I), 0) '
                       'FROM dw_smdhc.%2$I WHERE %1$I <> -1',
                       v_reg.coluna, v_reg.tabela)
           INTO v_n, v_a, v_b;
        IF v_n > 0 AND (v_a <> 1 OR v_b <> v_n) THEN
            RAISE EXCEPTION 'Autoverificacao [identidade_%]: a coluna % tem % linha(s) reais com chaves de % a %, esperado de 1 a %',
                v_reg.tabela, v_reg.coluna, v_n, v_a, v_b, v_n;
        END IF;
    END LOOP;
    IF v_cols < 40 THEN
        RAISE EXCEPTION 'Autoverificacao [identidade]: varredura percorreu so % coluna(s) de identidade de dw_smdhc, esperado 40 ou mais',
            v_cols;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 24. Processos SEI e contratos (R12.5, R12.6, R14.7, R23.13). O bloco 15 confere o
    --     formato, os 30 processos e os 7 Processos_Exemplo.
    -- ---------------------------------------------------------------------------------

    -- 24.1 O ano do número SEI (posições 5 a 8) é menor ou igual ao menor ano_empenho do
    --      processo, e ao menos 3 processos têm empenhos em 2 exercícios ou mais.
    SELECT count(*) FILTER (WHERE p.ano_sei > p.menor_ano),
           count(*) FILTER (WHERE p.anos >= 2)
      INTO v_n, v_a
      FROM (SELECT e.cod_processo,
                   substr(e.cod_processo, 5, 4)::INT AS ano_sei,
                   min(e.ano_empenho) AS menor_ano,
                   count(DISTINCT e.ano_empenho) AS anos
              FROM api_smdhc.vw_empenho_atual AS e
             GROUP BY e.cod_processo) AS p;
    IF v_n <> 0 OR v_a < 3 THEN
        RAISE EXCEPTION 'Autoverificacao [processos_sei_anos]: % processo(s) com ano do SEI posterior ao primeiro empenho (esperado 0) e % processo(s) com empenhos em 2 exercicios ou mais (esperado 3 ou mais)',
            v_n, v_a;
    END IF;

    -- 24.2 Cada contrato tem Processo_SEI com empenho e ao menos um Credor_PJ ligado que tem
    --      empenho nesse processo, e nenhum vínculo é de credor sem empenho no processo, de
    --      Credor_PF nem do Credor_Folha (R13.3, R23.13).
    SELECT r.regra, count(*),
           array_to_string((array_agg(c.nk_contrato ORDER BY c.nk_contrato))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM dw_smdhc.d_contrato AS c
     CROSS JOIN LATERAL (VALUES
            ('processo_sem_empenho',
             NOT EXISTS (SELECT 1 FROM dw_smdhc.d_empenho AS e
                          WHERE e.cod_processo = c.cod_processo)),
            ('sem_credor_pj_ligado_com_empenho_no_processo',
             NOT EXISTS (SELECT 1
                           FROM dw_smdhc.b_contrato_credor AS b
                           JOIN dw_smdhc.d_credor AS cr ON cr.sk_credor = b.sk_credor
                           JOIN dw_smdhc.f_empenho_snapshot_mensal AS f ON f.sk_credor = b.sk_credor
                           JOIN dw_smdhc.d_empenho AS e ON e.sk_empenho = f.sk_empenho
                          WHERE b.sk_contrato = c.sk_contrato
                            AND e.cod_processo = c.cod_processo
                            AND cr.txt_tipo_natureza = 'J'
                            AND length(cr.num_cpf_cnpj) = 14)),
            ('vinculo_de_credor_sem_empenho_no_processo',
             EXISTS (SELECT 1
                       FROM dw_smdhc.b_contrato_credor AS b
                      WHERE b.sk_contrato = c.sk_contrato
                        AND NOT EXISTS (SELECT 1
                                          FROM dw_smdhc.f_empenho_snapshot_mensal AS f
                                          JOIN dw_smdhc.d_empenho AS e ON e.sk_empenho = f.sk_empenho
                                         WHERE f.sk_credor = b.sk_credor
                                           AND e.cod_processo = c.cod_processo))),
            ('vinculo_com_credor_pf_ou_folha',
             EXISTS (SELECT 1
                       FROM dw_smdhc.b_contrato_credor AS b
                       JOIN dw_smdhc.d_credor AS cr ON cr.sk_credor = b.sk_credor
                      WHERE b.sk_contrato = c.sk_contrato
                        AND (cr.txt_tipo_natureza IS DISTINCT FROM 'J'
                             OR length(cr.num_cpf_cnpj) <> 14
                             OR lower(cr.txt_razao_social) LIKE 'folha de pagamento%')))
     ) AS r (regra, viola)
     WHERE c.sk_contrato <> -1
       AND r.viola
     GROUP BY r.regra
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [contrato_%]: % contrato(s) em desacordo com a regra, esperado 0. Contratos: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 24.3 Ao menos 3 processos exibem, para o mesmo ano_empenho, itens nas quatro seções do
    --      detalhe de /sei: reservas, liquidações, compromissos a pagar e contratos (R14.7).
    SELECT count(*)
      INTO v_n
      FROM (SELECT DISTINCT e.cod_processo, e.ano_empenho
              FROM api_smdhc.vw_empenho_atual AS e) AS p
     WHERE EXISTS (SELECT 1 FROM api_smdhc.vw_reserva_atual AS r
                    WHERE r.cod_processo = p.cod_processo AND r.ano_reserva = p.ano_empenho)
       AND EXISTS (SELECT 1 FROM api_smdhc.vw_liquidacao AS l
                    WHERE l.cod_processo = p.cod_processo AND l.ano_empenho = p.ano_empenho)
       AND EXISTS (SELECT 1 FROM api_smdhc.vw_compromisso_pagar_atual AS c
                    WHERE c.processo_empenho = p.cod_processo AND c.ano_empenho = p.ano_empenho)
       AND EXISTS (SELECT 1 FROM api_smdhc.vw_contrato_atual AS k
                    WHERE k.cod_processo = p.cod_processo AND k.ano_contrato = p.ano_empenho);
    IF v_n < 3 THEN
        RAISE EXCEPTION 'Autoverificacao [sei_quatro_secoes]: % processo(s) com reservas, liquidacoes, compromissos e contratos no mesmo ano_empenho, esperado 3 ou mais',
            v_n;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 25. Views de api_smdhc (R16.1 a R16.7, R23.9). Para cada uma das 22 views: responde sem
    --     erro (um EXECUTE com tratamento de exceção, que relança com o nome da view) e tem a
    --     contagem de linhas do seed. As 9 Views_Com_Tela e as 6 Views_Derivadas têm contagem
    --     esperada (portanto maior que zero); as 7 Views_Opcionais só precisam responder
    --     (esperado nulo). O bloco 14 já leu cada view inteira, mas só a procura do CPF.
    -- ---------------------------------------------------------------------------------
    v_cols := 0;
    FOR v_reg IN
        SELECT w.nome, w.esperado
          FROM (VALUES
                -- Views_Com_Tela
                ('vw_dotacao_atual', 20), ('vw_despesa_sof', 12), ('vw_catalogo_orgao_unidade', 12),
                ('vw_empenho_atual', 90), ('vw_reserva_atual', 6), ('vw_contrato_atual', 18),
                ('vw_contrato_evento', 8), ('vw_liquidacao', 8), ('vw_compromisso_pagar_atual', 6),
                -- Views_Derivadas (vw_empenho_mensal tem 1 competência por exercício, igual a
                -- vw_empenho_atual, R16.6; vw_catalogo_credor fica de 20 a 25, R16.3)
                ('vw_execucao_orgao', 2), ('vw_empenho_mensal', 90),
                ('vw_catalogo_programatico', 40), ('vw_catalogo_natureza_despesa', 27),
                ('vw_catalogo_fonte_recurso', 6), ('vw_catalogo_credor', 21),
                -- Views_Opcionais (podem ficar vazias)
                ('vw_movimento_receita', NULL), ('vw_catalogo_conta_receita', NULL),
                ('vw_despesa_credor', NULL), ('vw_execucao_anual', NULL),
                ('vw_contrato_mensal', NULL), ('vw_contrato_indice_anual', NULL),
                ('vw_reconciliacao_painel_api_sof', NULL)
               ) AS w (nome, esperado)
         ORDER BY w.nome
    LOOP
        v_cols := v_cols + 1;
        v_n := NULL;
        v_txt := NULL;
        BEGIN
            EXECUTE format('SELECT count(*) FROM api_smdhc.%I', v_reg.nome) INTO v_n;
        EXCEPTION WHEN OTHERS THEN
            v_n := NULL;
            v_txt := SQLSTATE;
        END;
        IF v_txt IS NOT NULL THEN
            RAISE EXCEPTION 'Autoverificacao [view_com_erro]: a view % falhou ao ser lida, SQLSTATE %',
                v_reg.nome, v_txt;
        END IF;
        IF v_reg.esperado IS NOT NULL AND v_n = 0 THEN
            RAISE EXCEPTION 'Autoverificacao [view_vazia]: a view % esta vazia, esperado % linha(s)',
                v_reg.nome, v_reg.esperado;
        END IF;
        IF v_reg.esperado IS NOT NULL AND v_n <> v_reg.esperado THEN
            RAISE EXCEPTION 'Autoverificacao [view_linhas]: a view % tem % linha(s), esperado %',
                v_reg.nome, v_n, v_reg.esperado;
        END IF;
    END LOOP;
    IF v_cols <> 22 THEN
        RAISE EXCEPTION 'Autoverificacao [view_lista]: % view(s) na lista de verificacao, esperado 22',
            v_cols;
    END IF;

    SELECT count(*) INTO v_n
      FROM pg_catalog.pg_views AS w
     WHERE w.schemaname = 'api_smdhc';
    IF v_n <> 22 THEN
        RAISE EXCEPTION 'Autoverificacao [view_lista]: % view(s) em api_smdhc, esperado 22',
            v_n;
    END IF;

    -- vw_catalogo_credor de 20 a 25 (R16.3, R23.8): a contagem exata de 21 acima já vale.
    -- Chaves naturais únicas (R16.7).
    SELECT r.regra, r.encontrado
      INTO v_regra, v_a
      FROM (VALUES
              ('nk_dotacao em vw_dotacao_atual',
               (SELECT count(*) - count(DISTINCT d.nk_dotacao) FROM api_smdhc.vw_dotacao_atual AS d)),
              ('nk_empenho em vw_empenho_atual',
               (SELECT count(*) - count(DISTINCT e.nk_empenho) FROM api_smdhc.vw_empenho_atual AS e)),
              ('nk_contrato em vw_contrato_atual',
               (SELECT count(*) - count(DISTINCT c.nk_contrato) FROM api_smdhc.vw_contrato_atual AS c)),
              ('nk_compromisso em vw_compromisso_pagar_atual',
               (SELECT count(*) - count(DISTINCT c.nk_compromisso)
                  FROM api_smdhc.vw_compromisso_pagar_atual AS c))
           ) AS r (regra, encontrado)
     WHERE r.encontrado <> 0
     ORDER BY r.regra
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [chave_natural_repetida]: % tem % chave(s) repetida(s) ou nula(s), esperado 0',
            v_regra, v_a;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 26. Telas (R16.5, R17 a R22). Mapeamento do design: / lê dotação, despesa SOF e catálogo
    --     de órgão e unidade; /sei lê empenho, reserva, contrato, liquidação e compromisso;
    --     /fornecedores lê empenho e contrato; /emendas lê empenho e dotação; /contratos lê
    --     contrato e evento; /relatorios usa todas. Os blocos de /relatorios que já têm
    --     conferência: composição por grupo (bloco 2.7), pautas do mapa de PAs (bloco 16),
    --     séries e positividade da despesa SOF em 2024 e 2025 (bloco 3).
    -- ---------------------------------------------------------------------------------

    -- 26.1 / e /relatorios: catálogo de órgão e unidade com os 2 órgãos em cada exercício.
    SELECT y.ano::TEXT || ' ' || s.sigla
      INTO v_regra
      FROM (VALUES (2024), (2025), (2026)) AS y (ano)
     CROSS JOIN (VALUES ('SMFCT'), ('FMEACA')) AS s (sigla)
     WHERE NOT EXISTS (SELECT 1
                         FROM api_smdhc.vw_catalogo_orgao_unidade AS c
                        WHERE c.ano_exercicio = y.ano
                          AND c.sigla_orgao = s.sigla
                          AND num_nulls(c.cod_orgao, c.desc_orgao, c.cod_unidade, c.desc_unidade) = 0)
     ORDER BY y.ano, s.sigla
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [catalogo_orgao_unidade]: o exercicio e orgao % nao tem linha completa em vw_catalogo_orgao_unidade, esperado 1 ou mais',
            v_regra;
    END IF;

    -- 26.2 / e /emendas: coordenação e política reais (nunca o membro -1, que a tela mostraria
    --      como "Não informada") em cada dotação e em cada empenho (R19.7, R20.6).
    SELECT x.vista, count(*),
           array_to_string((array_agg(x.chave ORDER BY x.chave))[1:10], ', ')
      INTO v_regra, v_n, v_lista
      FROM (
            SELECT 'vw_dotacao_atual' AS vista, d.nk_dotacao::TEXT AS chave,
                   d.cod_coordenacao::TEXT AS cod_coordenacao, d.desc_coordenacao::TEXT AS desc_coordenacao,
                   d.cod_politica::TEXT AS cod_politica, d.desc_politica::TEXT AS desc_politica
              FROM api_smdhc.vw_dotacao_atual AS d
            UNION ALL
            SELECT 'vw_empenho_atual', e.nk_empenho::TEXT,
                   e.cod_coordenacao::TEXT, e.desc_coordenacao::TEXT,
                   e.cod_politica::TEXT, e.desc_politica::TEXT
              FROM api_smdhc.vw_empenho_atual AS e
           ) AS x
     WHERE NOT EXISTS (SELECT 1 FROM dw_smdhc.d_coordenacao AS co
                        WHERE co.sk_coordenacao <> -1
                          AND co.cod_coordenacao = x.cod_coordenacao
                          AND co.desc_coordenacao = x.desc_coordenacao)
        OR NOT EXISTS (SELECT 1 FROM dw_smdhc.d_politica AS po
                        WHERE po.sk_politica <> -1
                          AND po.cod_politica = x.cod_politica
                          AND po.desc_politica = x.desc_politica)
     GROUP BY x.vista
     ORDER BY x.vista
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [coordenacao_politica_%]: % linha(s) sem coordenacao ou politica real, esperado 0. Chaves: %',
            v_regra, v_n, v_lista;
    END IF;

    -- 26.3 / e /relatorios (mapa de PAs): cada dotação tem natureza de despesa e unidade, e ao
    --      menos 14 PAs de 2026 têm orçado atualizado maior que zero (R17.3, R17.8, R22.4).
    SELECT count(*), array_to_string((array_agg(d.nk_dotacao ORDER BY d.nk_dotacao))[1:10], ', ')
      INTO v_n, v_lista
      FROM api_smdhc.vw_dotacao_atual AS d
     WHERE num_nulls(d.cod_orgao, d.sigla_orgao, d.desc_orgao, d.cod_unidade, d.desc_unidade,
                     d.cod_funcao, d.cod_subfuncao, d.cod_programa, d.cod_projeto_atividade,
                     d.desc_projeto_atividade, d.cod_cta_desp_sof, d.desc_natureza,
                     d.cod_elemento, d.desc_elemento, d.cod_grupo, d.cod_fonte_recurso) > 0
        OR d.cod_cta_desp_sof !~ '^[0-9]{6,8}$';
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [dotacao_campos_da_tela]: % dotacao(oes) com campo obrigatorio da tela nulo ou natureza invalida, esperado 0. Dotacoes: %',
            v_n, v_lista;
    END IF;

    SELECT (SELECT count(*)
              FROM (SELECT d.cod_projeto_atividade
                      FROM api_smdhc.vw_dotacao_atual AS d
                     WHERE d.ano_execucao = 2026
                     GROUP BY d.cod_projeto_atividade
                    HAVING sum(d.vl_orcado_atualizado) > 0) AS p),
           (SELECT count(*)
              FROM api_smdhc.vw_catalogo_programatico AS c
             WHERE c.tipo_classificador = 'PROJETO_ATIVIDADE' AND c.ano_exercicio = 2026)
      INTO v_n, v_a;
    IF v_n < 14 OR v_a < 14 THEN
        RAISE EXCEPTION 'Autoverificacao [mapa_de_pas]: % PA(s) de 2026 com orcado atualizado maior que zero e % PA(s) no catalogo programatico de 2026, esperado 14 ou mais em cada',
            v_n, v_a;
    END IF;

    -- 26.4 /relatorios (execução por órgão, resumo e execução orçamentária em 2026): cada um dos
    --      2 órgãos tem as 8 métricas dos cartões maiores que zero em vw_execucao_orgao.
    SELECT count(*),
           count(*) FILTER (WHERE NOT COALESCE(o.vl_orcado_inicial > 0 AND o.vl_congelado_liquido > 0
                                               AND o.vl_disponivel > 0 AND o.vl_orcado_atualizado > 0
                                               AND o.vl_empenhado_liquido > 0 AND o.vl_liquidado > 0
                                               AND o.vl_pago_exercicio > 0 AND o.vl_saldo_dotacao > 0,
                                               FALSE)),
           count(DISTINCT o.sigla_orgao) FILTER (WHERE o.ano_execucao = 2026)
      INTO v_n, v_a, v_b
      FROM api_smdhc.vw_execucao_orgao AS o;
    IF v_n <> 2 OR v_a <> 0 OR v_b <> 2 THEN
        RAISE EXCEPTION 'Autoverificacao [execucao_por_orgao]: vw_execucao_orgao tem % linha(s), % com metrica nao positiva e % orgao(s) em 2026, esperado 2, 0 e 2',
            v_n, v_a, v_b;
    END IF;

    -- 26.5 /relatorios (evolução anual): 3 pontos (2024, 2025 e 2026) com empenhado, liquidado e
    --      pago maiores que zero. 2024 e 2025 usam o mês 12 de vw_despesa_sof, e 2026 usa
    --      vw_dotacao_atual.
    SELECT count(DISTINCT p.ano),
           count(*) FILTER (WHERE NOT COALESCE(p.empenhado > 0 AND p.liquidado > 0 AND p.pago > 0, FALSE))
      INTO v_n, v_a
      FROM (
            SELECT s.ano_dotacao AS ano,
                   sum(s.val_empenhado_liquido) AS empenhado,
                   sum(s.val_liquidado) AS liquidado,
                   sum(s.val_pago_exercicio) AS pago
              FROM api_smdhc.vw_despesa_sof AS s
             WHERE s.mes_dotacao = 12
             GROUP BY s.ano_dotacao
            UNION ALL
            SELECT d.ano_execucao,
                   sum(d.vl_empenhado_liquido),
                   sum(d.vl_liquidado),
                   sum(d.vl_pago_exercicio)
              FROM api_smdhc.vw_dotacao_atual AS d
             GROUP BY d.ano_execucao
           ) AS p;
    IF v_n <> 3 OR v_a <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [evolucao_anual]: % ano(s) com ponto e % ponto(s) sem empenhado, liquidado e pago positivos, esperado 3 e 0',
            v_n, v_a;
    END IF;

    -- 26.6 /sei, /fornecedores e /relatorios (empenhos): campos que a tela exige e objeto em
    --      português preenchido (sem o aviso "Objeto não informado" nem tag vazia, R18.4, R18.9).
    SELECT count(*), array_to_string((array_agg(e.nk_empenho ORDER BY e.nk_empenho))[1:10], ', ')
      INTO v_n, v_lista
      FROM api_smdhc.vw_empenho_atual AS e
     WHERE num_nulls(e.cod_orgao, e.sigla_orgao, e.desc_orgao, e.cod_unidade, e.desc_unidade,
                     e.cod_projeto_atividade, e.desc_projeto_atividade, e.cod_elemento,
                     e.desc_elemento, e.cod_dotacao_formatado, e.cod_processo, e.objeto,
                     e.credor_exibicao, e.data_emissao) > 0
        OR btrim(e.objeto) = '';
    IF v_n <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [empenho_campos_da_tela]: % empenho(s) com campo obrigatorio da tela nulo ou objeto vazio, esperado 0. Empenhos: %',
            v_n, v_lista;
    END IF;

    -- 26.7 /emendas: ao menos 4 empenhos de emenda em ao menos 2 PAs iniciados por 9, todos de
    --      2026, e nenhum empenho fora de emenda num PA iniciado por 9 (R12.15, R20.2).
    SELECT count(*) FILTER (WHERE e.is_emenda_parlamentar),
           count(DISTINCT e.cod_projeto_atividade) FILTER (WHERE e.is_emenda_parlamentar),
           count(*) FILTER (WHERE e.is_emenda_parlamentar
                              AND (COALESCE(e.cod_projeto_atividade, '') NOT LIKE '9%'
                                   OR e.ano_empenho <> 2026)),
           count(*) FILTER (WHERE NOT e.is_emenda_parlamentar
                              AND COALESCE(e.cod_projeto_atividade, '') LIKE '9%')
      INTO v_n, v_a, v_b, v_c
      FROM api_smdhc.vw_empenho_atual AS e;
    IF v_n < 4 OR v_a < 2 OR v_b <> 0 OR v_c <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [emendas_empenhos]: % empenho(s) de emenda em % PA(s) (esperado 4 ou mais em 2 ou mais), % de emenda fora de 2026 ou de PA iniciado por 9 e % fora de emenda em PA iniciado por 9 (esperado 0 e 0)',
            v_n, v_a, v_b, v_c;
    END IF;

    -- 26.8 /fornecedores e /relatorios (ranking): em cada exercício ao menos 10 fornecedores com
    --      empenhado, liquidado e pago maiores que zero (o grupo dos Credor_PF, sem CNPJ, conta
    --      como 1), e em 2026 o Credor_Folha e o grupo dos Credor_PF entre os 10 maiores por
    --      empenhado (R19.4, R22.5, R22.6). O Credor_Folha tem ao menos 2 empenhos em dotações
    --      de Folha (grupo de despesa 1) em 2026 (R12.12).
    SELECT g.ano::TEXT,
           count(*) FILTER (WHERE g.empenhado > 0 AND g.liquidado > 0 AND g.pago > 0)
      INTO v_regra, v_n
      FROM (SELECT e.ano_empenho AS ano,
                   COALESCE(e.cnpj_credor, 'PF') AS credor,
                   sum(COALESCE(e.val_empenhado_liquido,
                                e.val_total_empenhado - e.val_anulado_empenho)) AS empenhado,
                   sum(e.val_liquidado + COALESCE(e.val_liquidado_restos, 0)) AS liquidado,
                   sum(e.val_pago_exercicio + COALESCE(e.val_pago_restos, 0)) AS pago
              FROM api_smdhc.vw_empenho_atual AS e
             GROUP BY e.ano_empenho, COALESCE(e.cnpj_credor, 'PF')) AS g
     GROUP BY g.ano
    HAVING count(*) FILTER (WHERE g.empenhado > 0 AND g.liquidado > 0 AND g.pago > 0) < 10
     ORDER BY g.ano
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Autoverificacao [fornecedores_por_exercicio]: o exercicio % tem % fornecedor(es) com empenhado, liquidado e pago positivos, esperado 10 ou mais',
            v_regra, v_n;
    END IF;

    SELECT count(*) FILTER (WHERE r.folha AND r.posicao <= 10),
           count(*) FILTER (WHERE r.credor = 'PF' AND r.posicao <= 10),
           (SELECT count(*)
              FROM api_smdhc.vw_empenho_atual AS e
             WHERE e.ano_empenho = 2026
               AND lower(COALESCE(e.credor_exibicao, '')) LIKE 'folha de pagamento%'
               AND e.cod_grupo = '1')
      INTO v_n, v_a, v_b
      FROM (SELECT g.credor, g.folha,
                   rank() OVER (ORDER BY g.empenhado DESC) AS posicao
              FROM (SELECT COALESCE(e.cnpj_credor, 'PF') AS credor,
                           bool_or(lower(COALESCE(e.credor_exibicao, '')) LIKE 'folha de pagamento%')
                               AS folha,
                           sum(COALESCE(e.val_empenhado_liquido,
                                        e.val_total_empenhado - e.val_anulado_empenho)) AS empenhado
                      FROM api_smdhc.vw_empenho_atual AS e
                     WHERE e.ano_empenho = 2026
                     GROUP BY COALESCE(e.cnpj_credor, 'PF')) AS g) AS r;
    IF v_n <> 1 OR v_a <> 1 OR v_b < 2 THEN
        RAISE EXCEPTION 'Autoverificacao [ranking_2026]: % Credor_Folha e % grupo(s) de Credor_PF entre os 10 maiores por empenhado (esperado 1 e 1) e % empenho(s) da folha em dotacao de Folha (esperado 2 ou mais)',
            v_n, v_a, v_b;
    END IF;

    -- 26.9 /contratos: ao menos 2 anos de contrato, os 2 órgãos com 3 contratos ou mais, e os
    --      campos que a tela lista não nulos (R21.2, R21.3). O bloco 19.4 já fixa as contagens.
    SELECT count(DISTINCT c.ano_contrato),
           count(DISTINCT c.sigla_orgao),
           COALESCE(min(o.n), 0),
           count(*) FILTER (WHERE num_nulls(c.numero_original_contrato, c.objeto,
                                            c.credores_pessoa_juridica, c.cnpjs_credores,
                                            c.cod_origem_dado, c.status, c.data_assinatura,
                                            c.data_inicio_vigencia, c.data_fim_vigencia,
                                            c.valor_assinado, c.cod_orgao, c.desc_orgao,
                                            c.desc_tipo_contrato, c.desc_categoria_contrato,
                                            c.desc_origem_contrato) > 0)
      INTO v_n, v_a, v_b, v_c
      FROM api_smdhc.vw_contrato_atual AS c
      JOIN (SELECT k.sigla_orgao, count(*) AS n
              FROM api_smdhc.vw_contrato_atual AS k
             GROUP BY k.sigla_orgao) AS o
        ON o.sigla_orgao = c.sigla_orgao;
    IF v_n < 2 OR v_a <> 2 OR v_b < 3 OR v_c <> 0 THEN
        RAISE EXCEPTION 'Autoverificacao [contratos_da_tela]: % ano(s) de contrato (esperado 2 ou mais), % orgao(s) (esperado 2), menor contagem por orgao % (esperado 3 ou mais) e % contrato(s) com campo da tela nulo (esperado 0)',
            v_n, v_a, v_b, v_c;
    END IF;

    -- ---------------------------------------------------------------------------------
    -- Bloco 27. Tudo passou: resumo de sucesso (R23.15), ASCII, só contagens. As linhas de cada
    --     tabela vêm do laço do bloco 18, sem lista manual, e as dimensões incluem o membro -1.
    --     Não há número de processo SEI nem documento.
    -- ---------------------------------------------------------------------------------
    SELECT string_agg(k.tabela || '=' || k.linhas, ', ' ORDER BY k.tabela)
      INTO v_lista
      FROM jsonb_each_text(v_cont) AS k (tabela, linhas)
     WHERE k.linhas::BIGINT > 0;

    RAISE NOTICE 'Autoverificacao OK: % linhas fora de d_tempo (limite 3000), dotacoes=%, empenhos=%, contratos=%, credores=%, reservas=%, liquidacoes=%, compromissos=%, eventos=%, cargas=%, requisicoes=%.',
        v_tot,
        v_cont ->> 'f_dotacao_sof_snapshot', v_cont ->> 'f_empenho_snapshot_mensal',
        v_cont ->> 'f_contrato_snapshot', (v_cont ->> 'd_credor')::BIGINT - 1,
        v_cont ->> 'f_reserva_snapshot', v_cont ->> 'f_liquidacao',
        v_cont ->> 'f_compromisso_pagar_snapshot', v_cont ->> 'f_contrato_evento',
        v_cont ->> 'controle_carga', v_cont ->> 'etl_requisicao';
    RAISE NOTICE 'Linhas por tabela de dw_smdhc (tabelas vazias omitidas, dimensoes com o membro -1): %',
        v_lista;
END;
$$;

-- =====================================================================================
-- 10. COMMIT E RODAPÉ
--     O COMMIT é o último comando executável do arquivo. Só chega aqui quem passou pelas
--     travas, pelo TRUNCATE, por todos os gatilhos da DDL e pela autoverificação da seção 9.
--     Qualquer erro antes deste ponto deixa o banco sem alteração persistida.
-- =====================================================================================

COMMIT;

-- =====================================================================================
-- RODAPÉ (somente comentários; nada abaixo é executado)
-- =====================================================================================
--
-- O QUE O SCRIPT INSERIU (resumo por tabela, sem contar d_tempo)
--   Catálogo e controle ........ d_origem_dado 3; cfg_endpoint 31; controle_carga 2;
--                                etl_requisicao 20.
--   Membros desconhecidos ...... 30 linhas com chave -1, uma em cada dimensão.
--   d_tempo .................... 35.794 datas, de 2003-01-01 a 2100-12-31, sem lacuna.
--   Estrutura e classificação .. d_empresa 3; d_orgao 6; d_unidade 12; d_funcao 6;
--     (3 exercícios)             d_subfuncao 6; d_programa 6; d_fonte_recurso 6;
--                                d_tipo_credito_orcamentario 3; d_categoria_despesa 6;
--                                d_grupo_despesa 9; d_modalidade 9; d_elemento 27;
--                                d_natureza_despesa 27; d_administracao 2.
--   PAs, políticas, coordenações d_projeto_atividade 22 (18 em 2026, 2 em 2024 e 2 em 2025);
--                                d_politica 4; d_coordenacao 3.
--   Credores ................... d_credor 21 (1 da folha, 2 pessoas físicas e 18 pessoas
--                                jurídicas).
--   Dotações ................... d_dotacao 24 (20 em 2026, 2 em 2024 e 2 em 2025);
--                                f_dotacao_sof_snapshot 20, só na competência 11/2026.
--   Despesa SOF ................ f_despesa_sof_snapshot 12 (2 órgãos, 2024 e 2025, meses 6, 9
--                                e 12).
--   Empenhos ................... d_empenho 90 e f_empenho_snapshot_mensal 90, de 30 processos SEI
--                                (20 empenhos em 2024, 20 em 2025 e 50 em 2026).
--   Amostra de 2026 ............ d_reserva 6 e f_reserva_snapshot 6; f_liquidacao 8;
--                                d_compromisso_pagar 6 e f_compromisso_pagar_snapshot 6.
--   Contratos .................. d_tipo_contrato 3; d_categoria_contrato 2; d_origem_contrato 2;
--                                d_contrato 18 (11 vigentes e 7 encerrados); f_contrato_snapshot
--                                18; f_contrato_evento 8; b_contrato_credor 22.
--   Total fora de d_tempo ...... 605 linhas (575 reais e 30 membros -1), abaixo do limite de
--                                3.000. A autoverificação confere a contagem de cada uma das
--                                55 tabelas.
--
-- DECISÕES REGISTRADAS
--   - Carga CADASTRO ausente: o seed grava só as cargas PAINEL e SOF_API, ambas com status
--     SUCESSO, e deixa erro_registro_carga e stg_raw_json vazias.
--   - d_emenda fica só com o membro -1: nenhuma tela exibe parlamentar ou entidade. A emenda
--     aparece pelo PA iniciado por 9 e por ind_emnd_orcm = 'S' na dotação.
--   - As quatro pontes b_dotacao_coordenacao, b_dotacao_politica, b_contrato_dotacao e
--     b_contrato_coordenacao ficam vazias: nenhuma das 22 views de api_smdhc as usa. Só
--     b_contrato_credor recebe linhas.
--   - sigla_orgao é preenchida nos 6 órgãos (SMFCT e FMEACA, nos 3 exercícios).
--   - Ficam vazias, por não terem tela: as tabelas de receita, despesa por credor, execução do
--     painel, contrato mensal e índice anual de contrato.
--
-- QUANDO E COMO APLICAR
--   - Aplicar a partir de 2026-12-01 (Data_Extracao_Seed). Os contratos vigentes terminam de 30
--     a 240 dias depois de CURRENT_DATE, e os encerrados terminam em datas fixas anteriores a
--     2026-12-01.
--   - O script é idempotente: o TRUNCATE inicial leva as tabelas de dw_smdhc ao zero e a carga
--     seguinte recria o mesmo conteúdo. Duas aplicações no mesmo dia dão as mesmas linhas, e só
--     criado_em e atualizado_em mudam.
--   - Reaplicar o script periodicamente (por exemplo, uma vez por mês) mantém os contratos
--     vigentes, porque a data de fim de vigência deles acompanha CURRENT_DATE. Sem reaplicação,
--     o prazo mais curto (30 dias) vence e o contrato passa a encerrado nas telas.
--   - Comando, com parada no primeiro erro (a transação inteira é desfeita se algo falhar):
--       psql -v ON_ERROR_STOP=1 -U demo_admin -d painel_demo -f scripts/seed_painel_demo.sql
--   - Para medir o tempo (meta de 30 segundos), usar o comando \timing do psql na primeira
--     aplicação.
--
-- RISCO RESIDUAL DOS CNPJs SINTÉTICOS
--   Os 19 CNPJs (raiz 99000001 a 99000019, ordem 0001, dígitos verificadores válidos) foram
--   escolhidos numa faixa claramente fictícia. Provar que nenhum deles pertence a uma empresa
--   real exigiria consulta externa, que não foi feita. O risco é baixo, mas não é zero.
--
-- COMANDOS DE VERIFICAÇÃO PÓS-APLICAÇÃO (rodar no psql, conectado ao painel_demo)
--   Cada comando traz o resultado esperado.
--
--   1. Contagem por tabela (55 linhas; conferir contra o resumo acima):
--      SELECT t.table_name,
--             (xpath('/row/n/text()', query_to_xml(
--                 format('SELECT count(*) AS n FROM dw_smdhc.%I', t.table_name),
--                 false, true, '')))[1]::TEXT::BIGINT AS linhas
--        FROM information_schema.tables AS t
--       WHERE t.table_schema = 'dw_smdhc' AND t.table_type = 'BASE TABLE'
--       ORDER BY t.table_name;
--
--   2. Invariante_Saldo (esperado: 0):
--      SELECT count(*) FROM api_smdhc.vw_dotacao_atual
--       WHERE vl_saldo_dotacao IS DISTINCT FROM
--             vl_orcado_atualizado - vl_congelado_liquido - vl_empenhado_liquido - vl_reservado_liquido;
--
--   3. CNPJ sintético: 19 CNPJs de 14 dígitos, todos na faixa e com ordem 0001. O cálculo dos
--      dígitos verificadores é conferido pela autoverificação (esperado: 19 e 0):
--      SELECT count(*) FILTER (WHERE length(num_cpf_cnpj) = 14) AS cnpjs,
--             count(*) FILTER (WHERE length(num_cpf_cnpj) = 14
--                                AND num_cpf_cnpj !~ '^990000(0[1-9]|1[0-9])0001[0-9]{2}$') AS fora_da_faixa
--        FROM dw_smdhc.d_credor;
--
--   4. Nenhuma coluna de texto de dw_smdhc com CPF formatado (esperado: nenhuma linha):
--      SELECT c.table_name, c.column_name
--        FROM information_schema.columns AS c
--        JOIN information_schema.tables AS t
--          ON t.table_schema = c.table_schema AND t.table_name = c.table_name
--       WHERE c.table_schema = 'dw_smdhc' AND t.table_type = 'BASE TABLE'
--         AND c.data_type IN ('text', 'character varying', 'character', 'jsonb')
--         AND (xpath('/row/n/text()', query_to_xml(
--                 format('SELECT count(*) AS n FROM dw_smdhc.%I WHERE %I::TEXT ~ %L',
--                        c.table_name, c.column_name,
--                        '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}'),
--                 false, true, '')))[1]::TEXT::BIGINT > 0;
--
--   5. Nenhum texto descritivo com 11 ou mais dígitos seguidos (esperado: 0 em cada linha):
--      SELECT 'd_credor.txt_razao_social' AS coluna, count(*) FROM dw_smdhc.d_credor
--       WHERE txt_razao_social ~ '[0-9]{11,}'
--      UNION ALL SELECT 'd_credor.txt_nome_fantasia', count(*) FROM dw_smdhc.d_credor
--       WHERE txt_nome_fantasia ~ '[0-9]{11,}'
--      UNION ALL SELECT 'd_empenho.objeto', count(*) FROM dw_smdhc.d_empenho
--       WHERE objeto ~ '[0-9]{11,}'
--      UNION ALL SELECT 'd_contrato.objeto', count(*) FROM dw_smdhc.d_contrato
--       WHERE objeto ~ '[0-9]{11,}'
--      UNION ALL SELECT 'd_reserva.historico_reserva', count(*) FROM dw_smdhc.d_reserva
--       WHERE historico_reserva ~ '[0-9]{11,}'
--      UNION ALL SELECT 'd_projeto_atividade.desc_projeto_atividade', count(*)
--        FROM dw_smdhc.d_projeto_atividade WHERE desc_projeto_atividade ~ '[0-9]{11,}';
--
--   6. Mascaramento dos 2 credores pessoa física: o rótulo 'Pessoa Fisica' aparece, e nenhum
--      CNPJ nem nome fantasia (esperado: linhas > 0 e com_cnpj = 0 na primeira consulta, e 0 na
--      segunda):
--      SELECT count(*) AS linhas, count(cnpj_credor) AS com_cnpj
--        FROM api_smdhc.vw_empenho_atual WHERE credor_exibicao = 'Pessoa Fisica';
--      SELECT count(*) FROM api_smdhc.vw_catalogo_credor
--       WHERE credor_exibicao = 'Pessoa Fisica'
--         AND (cnpj_credor IS NOT NULL OR nome_fantasia_publico IS NOT NULL);
--
--   7. Linhas em cada uma das 9 views que as telas leem (esperado: dotação 20, despesa SOF 12,
--      catálogo de órgão e unidade 12, empenho 90, reserva 6, contrato 18, evento 8,
--      liquidação 8 e compromisso a pagar 6):
--      SELECT 'vw_dotacao_atual' AS visao, count(*) FROM api_smdhc.vw_dotacao_atual
--      UNION ALL SELECT 'vw_despesa_sof', count(*) FROM api_smdhc.vw_despesa_sof
--      UNION ALL SELECT 'vw_catalogo_orgao_unidade', count(*) FROM api_smdhc.vw_catalogo_orgao_unidade
--      UNION ALL SELECT 'vw_empenho_atual', count(*) FROM api_smdhc.vw_empenho_atual
--      UNION ALL SELECT 'vw_reserva_atual', count(*) FROM api_smdhc.vw_reserva_atual
--      UNION ALL SELECT 'vw_contrato_atual', count(*) FROM api_smdhc.vw_contrato_atual
--      UNION ALL SELECT 'vw_contrato_evento', count(*) FROM api_smdhc.vw_contrato_evento
--      UNION ALL SELECT 'vw_liquidacao', count(*) FROM api_smdhc.vw_liquidacao
--      UNION ALL SELECT 'vw_compromisso_pagar_atual', count(*) FROM api_smdhc.vw_compromisso_pagar_atual;
--
--   8. Os 7 processos SEI de exemplo presentes nos empenhos (esperado: 7):
--      SELECT count(DISTINCT cod_processo) FROM api_smdhc.vw_empenho_atual
--       WHERE cod_processo IN ('6074202600019360', '6074202600018431', '6074202600019488',
--                              '6074202600019699', '6074202600017810', '6074202600019512',
--                              '6074202600019720');
--
--   9. Data de extração mostrada no selo de competência (esperado: 2026-12-01):
--      SELECT max(data_extracao_fonte) FROM api_smdhc.vw_dotacao_atual;
--
--  10. Idempotência: aplicar o script uma segunda vez e repetir o comando 1. As contagens
--      precisam ser idênticas às da primeira aplicação.
-- =====================================================================================

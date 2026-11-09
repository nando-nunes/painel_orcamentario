-- ============================================================================
-- PROJETO : DW SMDHC - Execucao Orcamentaria, Contratos, SOF e API-SOF v4
-- SGBD    : PostgreSQL 17+ / Supabase
-- VERSAO  : 5.1.0 (PARTE 1 DE 3 - Secoes 0 a 4)
-- DATA    : 2026-11-03
--
-- PRINCIPIOS DESTA VERSAO
--   1. O schema dw_smdhc e privado; api_smdhc contem somente a superficie publica.
--   2. CSVs/Relatorios SOF (PAINEL) e API-SOF v4 (SOF_API) possuem fatos separados por grao.
--   3. Orquestracao, procedures de ETL, parsing, deduplicacao e SHA-512 ficam no Python.
--   4. O banco de dados atua exclusivamente para armazenar com integridade e buscar dados.
--   5. Valores ausentes sao NULL; zero significa zero informado pela fonte.
--   6. Empenhos, reservas e compromissos preservam snapshots, sem somar competencias.
--   7. Liquidacoes (API e CSV SOF) e compromissos a pagar sao fatos distintos.
--   8. Contratos usam pontes N:N para credores, dotacoes e coordenacoes.
--   9. Codigos de negocio sao texto para preservar zeros a esquerda e mascaras SOF.
-- ============================================================================

DROP SCHEMA IF EXISTS api_smdhc CASCADE;
DROP SCHEMA IF EXISTS dw_smdhc CASCADE;

SET check_function_bodies = off;

-- ==========================================================================
-- 0. SCHEMAS, DOMINIOS E FUNCAO IMUTAVEL DE FINGERPRINT
-- ==========================================================================

CREATE SCHEMA IF NOT EXISTS dw_smdhc;
CREATE SCHEMA IF NOT EXISTS api_smdhc;

REVOKE CREATE ON SCHEMA dw_smdhc FROM PUBLIC;
REVOKE CREATE ON SCHEMA api_smdhc FROM PUBLIC;

CREATE DOMAIN dw_smdhc.hash_sha512 AS VARCHAR(128)
    CHECK (VALUE ~ '^[0-9a-f]{128}$');

COMMENT ON DOMAIN dw_smdhc.hash_sha512 IS
    'SHA-512 hexadecimal (128 caracteres) calculado pelo processo de ingestao em Python; nunca deve conter segredos.';

CREATE DOMAIN dw_smdhc.valor_monetario AS NUMERIC(18,2)
    CHECK (VALUE IS NULL OR VALUE::TEXT NOT IN ('NaN', 'Infinity', '-Infinity'));

COMMENT ON DOMAIN dw_smdhc.valor_monetario IS
    'Valor financeiro finito com duas casas decimais.';

-- Wrapper IMMUTABLE para permitir o calculo de SHA-512 sobre JSONB em colunas GENERATED STORED
CREATE OR REPLACE FUNCTION dw_smdhc.gerar_fingerprint_jsonb(p_payload JSONB)
    RETURNS CHAR(128)
    LANGUAGE plpgsql
    IMMUTABLE
    STRICT
    PARALLEL SAFE
    SECURITY INVOKER
    SET search_path = ''
AS $$
BEGIN
    RETURN pg_catalog.encode(
            pg_catalog.sha512(
                    pg_catalog.convert_to(p_payload::TEXT, 'UTF8')
            ),
            'hex'
           )::CHAR(128);
END;
$$;

-- ==========================================================================
-- 1. FONTES, ENDPOINTS, CONTROLE DE CARGA E AUDITORIA DE PAYLOAD BRUTO
-- ==========================================================================

CREATE TABLE dw_smdhc.d_origem_dado (
                                        cod_origem_dado VARCHAR(20) PRIMARY KEY,
                                        desc_origem_dado VARCHAR(120) NOT NULL,
                                        ativo BOOLEAN NOT NULL DEFAULT TRUE
);

INSERT INTO dw_smdhc.d_origem_dado (cod_origem_dado, desc_origem_dado) VALUES
                                                                           ('SOF_API',  'SOF API versao 4'),
                                                                           ('PAINEL',   'Painel ou planilha/CSV de execucao e gestao orcamentaria SOF'),
                                                                           ('CADASTRO', 'Cadastro administrativo interno da SMDHC');

CREATE TABLE dw_smdhc.cfg_endpoint (
                                       cod_endpoint VARCHAR(60) PRIMARY KEY,
                                       cod_origem_dado VARCHAR(20) NOT NULL
                                           REFERENCES dw_smdhc.d_origem_dado (cod_origem_dado),
                                       base_url TEXT,
                                       caminho TEXT,
                                       nome_lista_retorno VARCHAR(80),
                                       nome_lista_alternativo VARCHAR(80),
                                       parametros_obrigatorios JSONB NOT NULL DEFAULT '[]'::JSONB,
                                       parametros_ao_menos_um JSONB NOT NULL DEFAULT '[]'::JSONB,
                                       paginado BOOLEAN NOT NULL DEFAULT TRUE,
                                       ativo BOOLEAN NOT NULL DEFAULT TRUE,
                                       CONSTRAINT chk_cfg_parametros_array
                                           CHECK (jsonb_typeof(parametros_obrigatorios) = 'array'),
                                       CONSTRAINT chk_cfg_parametros_ao_menos_um_array
                                           CHECK (jsonb_typeof(parametros_ao_menos_um) = 'array')
);

COMMENT ON TABLE dw_smdhc.cfg_endpoint IS
    'Catalogo dos 26 endpoints do Manual SOF API v4 e das 7 fontes de arquivo CSV/planilha SOF consumidos pelo extrator Python.';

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
     'orgaos', 'lstOrgaos', NULL, '["anoExercicio"]', '[]', TRUE),
    ('itensDespesa', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'itensDespesa', 'lstItensDespesa', NULL,
     '["codCategoria","codGrupo","codModalidade","codElemento","codSubElemento","anoExercicio"]', '[]', TRUE),
    ('unidades', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'unidades', 'lstUnidades', NULL, '["codOrgao","anoExercicio"]', '[]', TRUE),
    ('movimentoCartoesDeDespesa', 'SOF_API',
     'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'movimentoCartoesDeDespesa', 'lstConsultaMovimentoCartao', NULL, '["dataInicio","dataFinal"]', '[]', TRUE),
    ('cartoesDeDespesas', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'cartoesDeDespesas', 'lstCartoes', NULL, '[]', '["cpfPortador","nmPortador","numCartao"]', TRUE),
    ('compromissosPagar', 'SOF_API', 'https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4',
     'compromissosPagar', 'lstCompromisso', NULL, '["anoEmpenho"]', '[]', TRUE);

CREATE TABLE dw_smdhc.controle_carga (
                                         id_carga BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                         codigo_execucao VARCHAR(100) NOT NULL UNIQUE,
                                         cod_origem_dado VARCHAR(20) NOT NULL,
                                         iniciado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                         finalizado_em TIMESTAMPTZ,
                                         status VARCHAR(20) NOT NULL DEFAULT 'EM_ANDAMENTO',
                                         tipo_carga VARCHAR(20) NOT NULL DEFAULT 'SNAPSHOT',
                                         janela_inicial DATE,
                                         janela_final DATE,
                                         parametros JSONB NOT NULL DEFAULT '{}'::JSONB,
                                         qtd_requisicoes BIGINT NOT NULL DEFAULT 0,
                                         qtd_linhas_lidas BIGINT NOT NULL DEFAULT 0,
                                         qtd_linhas_inseridas BIGINT NOT NULL DEFAULT 0,
                                         qtd_linhas_atualizadas BIGINT NOT NULL DEFAULT 0,
                                         qtd_linhas_rejeitadas BIGINT NOT NULL DEFAULT 0,
                                         mensagem_erro TEXT,
                                         CONSTRAINT fk_carga_origem
                                             FOREIGN KEY (cod_origem_dado)
                                                 REFERENCES dw_smdhc.d_origem_dado (cod_origem_dado),
                                         CONSTRAINT uq_carga_origem UNIQUE (id_carga, cod_origem_dado),
                                         CONSTRAINT chk_carga_status
                                             CHECK (status IN ('EM_ANDAMENTO', 'SUCESSO', 'PARCIAL', 'ERRO', 'CANCELADO')),
                                         CONSTRAINT chk_carga_tipo CHECK (tipo_carga IN ('SNAPSHOT', 'INCREMENTAL')),
                                         CONSTRAINT chk_carga_status_periodo
                                             CHECK ((status = 'EM_ANDAMENTO' AND finalizado_em IS NULL)
                                                 OR (status <> 'EM_ANDAMENTO' AND finalizado_em IS NOT NULL)),
                                         CONSTRAINT chk_carga_janela
                                             CHECK (janela_final IS NULL OR janela_inicial IS NULL OR janela_final >= janela_inicial),
                                         CONSTRAINT chk_carga_periodo
                                             CHECK (finalizado_em IS NULL OR finalizado_em >= iniciado_em),
                                         CONSTRAINT chk_carga_contagens
                                             CHECK (qtd_requisicoes >= 0 AND qtd_linhas_lidas >= 0
                                                 AND qtd_linhas_inseridas >= 0 AND qtd_linhas_atualizadas >= 0
                                                 AND qtd_linhas_rejeitadas >= 0)
);

CREATE INDEX idx_controle_carga_origem_data
    ON dw_smdhc.controle_carga (cod_origem_dado, iniciado_em DESC);
CREATE INDEX idx_controle_carga_status
    ON dw_smdhc.controle_carga (status, iniciado_em DESC);

CREATE TABLE dw_smdhc.etl_requisicao (
                                         id_requisicao BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                         id_carga BIGINT NOT NULL,
                                         cod_endpoint VARCHAR(60) NOT NULL,
                                         metodo VARCHAR(8) NOT NULL DEFAULT 'GET',
                                         finalidade VARCHAR(20) NOT NULL DEFAULT 'DIAGNOSTICO',
                                         url_sem_credencial TEXT,
                                         parametros JSONB NOT NULL DEFAULT '{}'::JSONB,
                                         hash_parametros dw_smdhc.hash_sha512 NOT NULL,
                                         fingerprint_parametros CHAR(128) GENERATED ALWAYS AS (
                                             dw_smdhc.gerar_fingerprint_jsonb(parametros)
                                             ) STORED,
                                         num_pagina INT NOT NULL DEFAULT 1,
                                         ano_referencia INT,
                                         mes_referencia SMALLINT,
                                         qtd_paginas INT,
                                         http_status SMALLINT,
                                         status_sof VARCHAR(20) NOT NULL DEFAULT 'PENDENTE',
                                         mensagem_sof TEXT,
                                         qtd_registros INT,
                                         iniciado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                         finalizado_em TIMESTAMPTZ,
                                         CONSTRAINT fk_requisicao_carga
                                             FOREIGN KEY (id_carga) REFERENCES dw_smdhc.controle_carga (id_carga),
                                         CONSTRAINT fk_requisicao_endpoint
                                             FOREIGN KEY (cod_endpoint) REFERENCES dw_smdhc.cfg_endpoint (cod_endpoint),
                                         CONSTRAINT uq_requisicao_carga UNIQUE (id_requisicao, id_carga),
                                         CONSTRAINT uq_requisicao_pagina
                                             UNIQUE (id_carga, cod_endpoint, fingerprint_parametros, num_pagina),
                                         CONSTRAINT chk_requisicao_metodo CHECK (metodo IN ('GET', 'FILE')),
                                         CONSTRAINT chk_requisicao_finalidade
                                             CHECK (finalidade IN ('PUBLICACAO', 'RECONCILIACAO', 'DIAGNOSTICO')),
                                         CONSTRAINT chk_requisicao_pagina CHECK (num_pagina > 0),
                                         CONSTRAINT chk_requisicao_ano
                                             CHECK (ano_referencia IS NULL OR ano_referencia BETWEEN 2000 AND 2100),
                                         CONSTRAINT chk_requisicao_mes
                                             CHECK (mes_referencia IS NULL OR mes_referencia BETWEEN 1 AND 12),
                                         CONSTRAINT chk_requisicao_parametros_seguros
                                             CHECK (NOT (parametros ?| ARRAY['numPagina', 'token', 'access_token', 'authorization', 'Authorization'])),
                                         CONSTRAINT chk_requisicao_qtd_paginas CHECK (qtd_paginas IS NULL OR qtd_paginas >= 0),
                                         CONSTRAINT chk_requisicao_http CHECK (http_status IS NULL OR http_status BETWEEN 100 AND 599),
                                         CONSTRAINT chk_requisicao_status
                                             CHECK (status_sof IN ('PENDENTE', 'OK', 'SEM_REGISTROS', 'ERRO_HTTP', 'ERRO_SOF')),
                                         CONSTRAINT chk_requisicao_status_periodo
                                             CHECK ((status_sof = 'PENDENTE' AND finalizado_em IS NULL)
                                                 OR (status_sof <> 'PENDENTE' AND finalizado_em IS NOT NULL)),
                                         CONSTRAINT chk_requisicao_status_http
                                             CHECK (metodo = 'FILE'
                                                 OR status_sof NOT IN ('OK', 'SEM_REGISTROS')
                                                 OR (http_status IS NOT NULL AND http_status BETWEEN 200 AND 299)),
                                         CONSTRAINT chk_requisicao_qtd_registros
                                             CHECK (qtd_registros IS NULL OR qtd_registros >= 0),
                                         CONSTRAINT chk_requisicao_periodo
                                             CHECK (finalizado_em IS NULL OR finalizado_em >= iniciado_em)
);

CREATE UNIQUE INDEX uq_requisicao_publicacao_escopo
    ON dw_smdhc.etl_requisicao
        (id_carga, cod_endpoint, fingerprint_parametros, ano_referencia, mes_referencia, num_pagina)
    NULLS NOT DISTINCT
    WHERE finalidade = 'PUBLICACAO';

CREATE INDEX idx_requisicao_carga
    ON dw_smdhc.etl_requisicao (id_carga, cod_endpoint, num_pagina);
CREATE INDEX idx_requisicao_status
    ON dw_smdhc.etl_requisicao (status_sof, iniciado_em DESC);

CREATE OR REPLACE FUNCTION dw_smdhc.validar_origem_requisicao()
    RETURNS TRIGGER
    LANGUAGE plpgsql
    SECURITY INVOKER
    SET search_path = ''
AS $$
DECLARE
    v_origem_carga VARCHAR(20);
    v_origem_endpoint VARCHAR(20);
    v_ao_menos_um JSONB;
    v_chave_ano TEXT;
    v_chave_mes TEXT;
    v_ano_texto TEXT;
    v_mes_texto TEXT;
    v_ano_int INT;
    v_mes_int SMALLINT;
BEGIN
    SELECT cod_origem_dado INTO v_origem_carga
    FROM dw_smdhc.controle_carga
    WHERE id_carga = NEW.id_carga;

    SELECT cod_origem_dado, parametros_ao_menos_um
    INTO v_origem_endpoint, v_ao_menos_um
    FROM dw_smdhc.cfg_endpoint
    WHERE cod_endpoint = NEW.cod_endpoint;

    IF v_origem_carga IS NULL OR v_origem_endpoint IS NULL
        OR v_origem_carga <> v_origem_endpoint THEN
        RAISE EXCEPTION 'Origem da carga (%) incompativel com endpoint % (%)',
            v_origem_carga, NEW.cod_endpoint, v_origem_endpoint;
    END IF;

    IF (v_origem_endpoint = 'SOF_API' AND NEW.metodo <> 'GET')
        OR (v_origem_endpoint <> 'SOF_API' AND NEW.metodo <> 'FILE') THEN
        RAISE EXCEPTION 'Metodo % incompativel com origem %', NEW.metodo, v_origem_endpoint;
    END IF;

    IF jsonb_typeof(NEW.parametros) <> 'object' THEN
        RAISE EXCEPTION 'parametros deve ser um objeto JSON na requisicao do endpoint %',
            NEW.cod_endpoint;
    END IF;

    IF EXISTS (
        SELECT 1
        FROM jsonb_each(NEW.parametros) AS kv(chave, valor)
        WHERE jsonb_typeof(kv.valor) NOT IN ('string', 'number')
           OR NULLIF(pg_catalog.btrim(NEW.parametros ->> kv.chave), '') IS NULL
           OR lower(pg_catalog.btrim(NEW.parametros ->> kv.chave)) = 'null'
    ) THEN
        RAISE EXCEPTION 'Parametros contem valores nulos, vazios ou nao escalares para endpoint %',
            NEW.cod_endpoint;
    END IF;

    IF EXISTS (
        SELECT 1
        FROM dw_smdhc.cfg_endpoint c
                 CROSS JOIN LATERAL jsonb_array_elements_text(c.parametros_obrigatorios) AS p(chave)
        WHERE c.cod_endpoint = NEW.cod_endpoint
          AND (NOT (NEW.parametros ? p.chave)
            OR jsonb_typeof(NEW.parametros -> p.chave) NOT IN ('string', 'number')
            OR NULLIF(pg_catalog.btrim(NEW.parametros ->> p.chave), '') IS NULL)
    ) THEN
        RAISE EXCEPTION 'Parametros obrigatorios ausentes ou invalidos para endpoint %',
            NEW.cod_endpoint;
    END IF;

    IF jsonb_array_length(COALESCE(v_ao_menos_um, '[]'::JSONB)) > 0 AND NOT EXISTS (
        SELECT 1
        FROM jsonb_array_elements_text(v_ao_menos_um) AS p(chave)
        WHERE NEW.parametros ? p.chave
          AND jsonb_typeof(NEW.parametros -> p.chave) IN ('string', 'number')
          AND NULLIF(pg_catalog.btrim(NEW.parametros ->> p.chave), '') IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Pelo menos um parametro de filtro (%s) deve ser informado para o endpoint %',
            v_ao_menos_um::TEXT, NEW.cod_endpoint;
    END IF;

    v_chave_ano := CASE
                       WHEN NEW.cod_endpoint IN (
                                                 'PAINEL_EXECUCAO', 'PAINEL_DOTACOES', 'PAINEL_RESERVAS',
                                                 'PAINEL_EMPENHOS', 'PAINEL_LIQUIDACOES', 'PAINEL_CONTRATOS',
                                                 'CADASTRO_CONTRATOS'
                           ) THEN 'anoReferencia'
                       WHEN NEW.cod_endpoint = 'despesas'
                           THEN 'anoDotacao'
                       WHEN NEW.cod_endpoint IN ('empenhos', 'liquidacoes', 'compromissosPagar')
                           THEN 'anoEmpenho'
                       WHEN NEW.cod_endpoint = 'contratos'
                           THEN 'anoContrato'
                       WHEN NEW.cod_endpoint IN (
                                                 'despesasCredor', 'movimentosReceita', 'modalidades',
                                                 'contasReceita', 'funcoes', 'elementos', 'grupos', 'categorias',
                                                 'credoresDeContrato', 'subElementos', 'programas', 'fonteRecursos',
                                                 'projetosAtividades', 'empresas', 'subFuncoes', 'orgaos',
                                                 'itensDespesa', 'unidades'
                           ) THEN 'anoExercicio'
                       ELSE NULL
        END;

    v_chave_mes := CASE
                       WHEN NEW.cod_endpoint IN ('PAINEL_DOTACOES', 'PAINEL_RESERVAS', 'PAINEL_EMPENHOS')
                           THEN 'mesReferencia'
                       WHEN NEW.cod_endpoint = 'despesas'
                           THEN 'mesDotacao'
                       WHEN NEW.cod_endpoint IN ('empenhos', 'despesasCredor')
                           THEN 'mesEmpenho'
                       WHEN NEW.cod_endpoint = 'movimentosReceita'
                           THEN 'mesAteMovimento'
                       ELSE NULL
        END;

    v_ano_texto := CASE
                       WHEN v_chave_ano IS NOT NULL AND (NEW.parametros ? v_chave_ano)
                           THEN pg_catalog.btrim(NEW.parametros ->> v_chave_ano)
                       ELSE NULL
        END;

    v_mes_texto := CASE
                       WHEN v_chave_mes IS NOT NULL AND (NEW.parametros ? v_chave_mes)
                           THEN pg_catalog.btrim(NEW.parametros ->> v_chave_mes)
                       ELSE NULL
        END;

    IF v_ano_texto IS NOT NULL THEN
        IF v_ano_texto !~ '^[0-9]{4}$' THEN
            RAISE EXCEPTION 'Parametro de ano invalido para endpoint %', NEW.cod_endpoint;
        END IF;
        v_ano_int := v_ano_texto::INT;
        IF NEW.ano_referencia IS NULL THEN
            NEW.ano_referencia := v_ano_int;
        ELSIF NEW.ano_referencia IS DISTINCT FROM v_ano_int THEN
            RAISE EXCEPTION 'ano_referencia diverge dos parametros do endpoint %', NEW.cod_endpoint;
        END IF;
    END IF;

    IF v_mes_texto IS NOT NULL THEN
        IF v_mes_texto !~ '^[0-9]{1,2}$' THEN
            RAISE EXCEPTION 'Parametro de mes invalido para endpoint %', NEW.cod_endpoint;
        END IF;
        v_mes_int := v_mes_texto::SMALLINT;
        IF NEW.mes_referencia IS NULL THEN
            NEW.mes_referencia := v_mes_int;
        ELSIF NEW.mes_referencia IS DISTINCT FROM v_mes_int THEN
            RAISE EXCEPTION 'mes_referencia diverge dos parametros do endpoint %', NEW.cod_endpoint;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_requisicao_validar_origem
    BEFORE INSERT OR UPDATE
    ON dw_smdhc.etl_requisicao
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_origem_requisicao();

CREATE OR REPLACE FUNCTION dw_smdhc.validar_contexto_fato()
    RETURNS TRIGGER
    LANGUAGE plpgsql
    SECURITY INVOKER
    SET search_path = ''
AS $$
DECLARE
    v_endpoint VARCHAR(60);
    v_origem VARCHAR(20);
BEGIN
    SELECT r.cod_endpoint, c.cod_origem_dado
    INTO v_endpoint, v_origem
    FROM dw_smdhc.etl_requisicao AS r
             JOIN dw_smdhc.controle_carga AS c ON c.id_carga = r.id_carga
    WHERE r.id_requisicao = NEW.id_requisicao
      AND r.id_carga = NEW.id_carga;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Requisicao % nao pertence a carga %',
            NEW.id_requisicao, NEW.id_carga;
    END IF;
    IF NEW.cod_origem_dado <> v_origem THEN
        RAISE EXCEPTION 'Origem do fato (%) difere da origem da carga (%)',
            NEW.cod_origem_dado, v_origem;
    END IF;
    IF NOT (v_endpoint = ANY(TG_ARGV)) THEN
        RAISE EXCEPTION 'Endpoint % invalido para tabela %, esperado um de %',
            v_endpoint, TG_TABLE_NAME, TG_ARGV;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TABLE dw_smdhc.stg_raw_json (
                                       sk_staging BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                       id_requisicao BIGINT NOT NULL,
                                       id_carga BIGINT NOT NULL,
                                       payload JSONB NOT NULL,
                                       hash_payload dw_smdhc.hash_sha512 NOT NULL,
                                       fingerprint_payload CHAR(128) GENERATED ALWAYS AS (
                                           dw_smdhc.gerar_fingerprint_jsonb(payload)
                                           ) STORED,
                                       ingerido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                       CONSTRAINT fk_stg_requisicao_carga
                                           FOREIGN KEY (id_requisicao, id_carga)
                                               REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                       CONSTRAINT uq_stg_requisicao UNIQUE (id_requisicao),
                                       CONSTRAINT chk_stg_payload_tipo
                                           CHECK (jsonb_typeof(payload) IN ('object', 'array'))
);

CREATE INDEX idx_stg_carga ON dw_smdhc.stg_raw_json (id_carga);
CREATE INDEX idx_stg_requisicao ON dw_smdhc.stg_raw_json (id_requisicao);
CREATE INDEX idx_stg_ingestao ON dw_smdhc.stg_raw_json (ingerido_em DESC);

-- Validacao leve da finalizacao da carga (a reconciliacao de linhas/paginas fica no Python)
CREATE OR REPLACE FUNCTION dw_smdhc.validar_finalizacao_carga()
    RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $$
BEGIN
    IF NEW.status IN ('SUCESSO', 'PARCIAL') THEN
        IF NEW.finalizado_em IS NULL THEN
            NEW.finalizado_em := CURRENT_TIMESTAMP;
        END IF;

        IF EXISTS (
            SELECT 1 FROM dw_smdhc.etl_requisicao r
            WHERE r.id_carga = NEW.id_carga
              AND r.status_sof = 'PENDENTE'
        ) THEN
            RAISE EXCEPTION 'Carga % possui requisicoes ainda com status PENDENTE', NEW.id_carga;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_carga_validar_finalizacao
    BEFORE INSERT OR UPDATE
    ON dw_smdhc.controle_carga
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_finalizacao_carga();

CREATE TABLE dw_smdhc.erro_registro_carga (
                                              id_erro BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                              id_carga BIGINT NOT NULL,
                                              id_requisicao BIGINT,
                                              tabela_destino VARCHAR(120) NOT NULL,
                                              chave_registro TEXT,
                                              dados_rejeitados JSONB NOT NULL,
                                              motivo_erro TEXT NOT NULL,
                                              categoria_erro VARCHAR(40),
                                              criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                              status_correcao VARCHAR(20) NOT NULL DEFAULT 'PENDENTE',
                                              corrigido_em TIMESTAMPTZ,
                                              id_carga_reprocessamento BIGINT,
                                              CONSTRAINT fk_erro_carga
                                                  FOREIGN KEY (id_carga) REFERENCES dw_smdhc.controle_carga (id_carga),
                                              CONSTRAINT fk_erro_requisicao_carga
                                                  FOREIGN KEY (id_requisicao, id_carga)
                                                      REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                              CONSTRAINT fk_erro_reprocessamento
                                                  FOREIGN KEY (id_carga_reprocessamento) REFERENCES dw_smdhc.controle_carga (id_carga),
                                              CONSTRAINT chk_erro_status
                                                  CHECK (status_correcao IN ('PENDENTE', 'IGNORADO', 'CORRIGIDO', 'REPROCESSADO')),
                                              CONSTRAINT chk_erro_correcao_data
                                                  CHECK ((status_correcao IN ('CORRIGIDO', 'REPROCESSADO') AND corrigido_em IS NOT NULL)
                                                      OR (status_correcao IN ('PENDENTE', 'IGNORADO')))
);

CREATE INDEX idx_erro_carga_status
    ON dw_smdhc.erro_registro_carga (id_carga, status_correcao);
CREATE INDEX idx_erro_tabela
    ON dw_smdhc.erro_registro_carga (tabela_destino, criado_em DESC);

-- ==========================================================================
-- 2. DIMENSAO TEMPO E FUNCOES DE MASCARAMENTO LGPD (CAMADA DE LEITURA)
-- ==========================================================================

CREATE TABLE dw_smdhc.d_tempo (
                                  data DATE PRIMARY KEY,
                                  sk_tempo INT GENERATED ALWAYS AS (
                                      EXTRACT(YEAR FROM data)::INT * 10000
                                          + EXTRACT(MONTH FROM data)::INT * 100
                                          + EXTRACT(DAY FROM data)::INT
                                      ) STORED UNIQUE,
                                  ano SMALLINT GENERATED ALWAYS AS (EXTRACT(YEAR FROM data)::SMALLINT) STORED,
                                  mes SMALLINT GENERATED ALWAYS AS (EXTRACT(MONTH FROM data)::SMALLINT) STORED,
                                  dia SMALLINT GENERATED ALWAYS AS (EXTRACT(DAY FROM data)::SMALLINT) STORED,
                                  nome_mes VARCHAR(20) GENERATED ALWAYS AS (
                                      CASE EXTRACT(MONTH FROM data)::INT
                                          WHEN 1 THEN 'Janeiro' WHEN 2 THEN 'Fevereiro' WHEN 3 THEN 'Marco'
                                          WHEN 4 THEN 'Abril' WHEN 5 THEN 'Maio' WHEN 6 THEN 'Junho'
                                          WHEN 7 THEN 'Julho' WHEN 8 THEN 'Agosto' WHEN 9 THEN 'Setembro'
                                          WHEN 10 THEN 'Outubro' WHEN 11 THEN 'Novembro' ELSE 'Dezembro'
                                          END
                                      ) STORED,
                                  trimestre SMALLINT GENERATED ALWAYS AS (EXTRACT(QUARTER FROM data)::SMALLINT) STORED,
                                  semestre SMALLINT GENERATED ALWAYS AS (
                                      CASE WHEN EXTRACT(MONTH FROM data)::INT <= 6 THEN 1 ELSE 2 END
                                      ) STORED
);

CREATE INDEX idx_tempo_ano_mes ON dw_smdhc.d_tempo (ano, mes);

CREATE OR REPLACE FUNCTION dw_smdhc.popular_d_tempo(p_data_inicio DATE, p_data_fim DATE)
    RETURNS VOID
    LANGUAGE plpgsql
    SECURITY INVOKER
    SET search_path = ''
AS $$
BEGIN
    IF p_data_inicio IS NULL OR p_data_fim IS NULL OR p_data_fim < p_data_inicio THEN
        RAISE EXCEPTION 'Intervalo de datas invalido: % a %', p_data_inicio, p_data_fim;
    END IF;

    INSERT INTO dw_smdhc.d_tempo (data)
    SELECT gs::DATE
    FROM pg_catalog.generate_series(
                 p_data_inicio::TIMESTAMP,
                 p_data_fim::TIMESTAMP,
                 INTERVAL '1 day'
         ) AS gs
    ON CONFLICT (data) DO NOTHING;
END;
$$;

CREATE OR REPLACE FUNCTION dw_smdhc.exibir_cnpj_publico(
    p_cpf_cnpj VARCHAR,
    p_tipo_natureza CHAR(1)
)
    RETURNS VARCHAR(14)
    LANGUAGE sql
    IMMUTABLE
    SECURITY INVOKER
    SET search_path = ''
AS $$
SELECT CASE
           WHEN length(p_cpf_cnpj) = 14 AND COALESCE(p_tipo_natureza, 'J') IN ('J', 'C', 'E')
               THEN p_cpf_cnpj
           ELSE NULL
           END;
$$;

CREATE OR REPLACE FUNCTION dw_smdhc.exibir_nome_credor_publico(
    p_sk_credor INT,
    p_cpf_cnpj VARCHAR,
    p_tipo_natureza CHAR(1),
    p_razao_social VARCHAR
)
    RETURNS VARCHAR(255)
    LANGUAGE sql
    IMMUTABLE
    SECURITY INVOKER
    SET search_path = ''
AS $$
SELECT CASE
           WHEN p_sk_credor = -1 OR p_cpf_cnpj = '-1' THEN 'Nao Informado'
           WHEN length(p_cpf_cnpj) = 14 AND COALESCE(p_tipo_natureza, 'J') IN ('J', 'C', 'E')
               THEN p_razao_social
           ELSE 'Pessoa Fisica'
           END;
$$;

SELECT dw_smdhc.popular_d_tempo(DATE '2003-01-01', DATE '2100-12-31');

-- ==========================================================================
-- 3. DIMENSOES ADMINISTRATIVAS E ORCAMENTARIAS
-- ==========================================================================

CREATE TABLE dw_smdhc.d_empresa (
                                    sk_empresa INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                    ano_exercicio INT NOT NULL,
                                    cod_empresa VARCHAR(2) NOT NULL,
                                    nom_empresa VARCHAR(255),
                                    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                    CONSTRAINT uq_empresa UNIQUE (ano_exercicio, cod_empresa),
                                    CONSTRAINT chk_empresa_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                    CONSTRAINT chk_empresa_codigo CHECK (cod_empresa = '-1' OR cod_empresa ~ '^[0-9]{1,2}$')
);

CREATE TABLE dw_smdhc.d_orgao (
                                  sk_orgao INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                  sk_empresa INT NOT NULL DEFAULT -1,
                                  ano_exercicio INT NOT NULL,
                                  cod_orgao VARCHAR(2) NOT NULL,
                                  sigla_orgao VARCHAR(30),
                                  desc_orgao VARCHAR(255),
                                  criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                  atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                  CONSTRAINT fk_orgao_empresa FOREIGN KEY (sk_empresa)
                                      REFERENCES dw_smdhc.d_empresa (sk_empresa),
                                  CONSTRAINT uq_orgao UNIQUE (ano_exercicio, sk_empresa, cod_orgao),
                                  CONSTRAINT chk_orgao_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                  CONSTRAINT chk_orgao_codigo CHECK (cod_orgao = '-1' OR cod_orgao ~ '^[0-9]{1,2}$')
);

CREATE INDEX idx_orgao_sigla ON dw_smdhc.d_orgao (sigla_orgao);
CREATE INDEX idx_orgao_empresa ON dw_smdhc.d_orgao (sk_empresa, ano_exercicio);

CREATE TABLE dw_smdhc.d_unidade (
                                    sk_unidade INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                    sk_orgao INT NOT NULL DEFAULT -1,
                                    ano_exercicio INT NOT NULL,
                                    cod_unidade VARCHAR(2) NOT NULL,
                                    desc_unidade VARCHAR(255),
                                    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                    CONSTRAINT fk_unidade_orgao FOREIGN KEY (sk_orgao)
                                        REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                    CONSTRAINT uq_unidade UNIQUE (ano_exercicio, sk_orgao, cod_unidade),
                                    CONSTRAINT chk_unidade_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                    CONSTRAINT chk_unidade_codigo CHECK (cod_unidade = '-1' OR cod_unidade ~ '^[0-9]{1,2}$')
);

CREATE INDEX idx_unidade_orgao ON dw_smdhc.d_unidade (sk_orgao, ano_exercicio);

CREATE TABLE dw_smdhc.d_funcao (
                                   sk_funcao INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                   ano_exercicio INT NOT NULL,
                                   cod_funcao VARCHAR(2) NOT NULL,
                                   desc_funcao VARCHAR(255),
                                   cod_idt_funcao_sof INT,
                                   CONSTRAINT uq_funcao UNIQUE (ano_exercicio, cod_funcao),
                                   CONSTRAINT chk_funcao_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                   CONSTRAINT chk_funcao_codigo CHECK (cod_funcao = '-1' OR cod_funcao ~ '^[0-9]{1,2}$')
);

CREATE TABLE dw_smdhc.d_subfuncao (
                                      sk_subfuncao INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                      ano_exercicio INT NOT NULL,
                                      cod_subfuncao VARCHAR(3) NOT NULL,
                                      desc_subfuncao VARCHAR(255),
                                      cod_idt_subfuncao_sof INT,
                                      CONSTRAINT uq_subfuncao UNIQUE (ano_exercicio, cod_subfuncao),
                                      CONSTRAINT chk_subfuncao_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                      CONSTRAINT chk_subfuncao_codigo CHECK (cod_subfuncao = '-1' OR cod_subfuncao ~ '^[0-9]{1,3}$')
);

CREATE TABLE dw_smdhc.d_programa (
                                     sk_programa INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                     ano_exercicio INT NOT NULL,
                                     cod_programa VARCHAR(4) NOT NULL,
                                     desc_programa VARCHAR(255),
                                     cod_idt_programa_sof INT,
                                     CONSTRAINT uq_programa UNIQUE (ano_exercicio, cod_programa),
                                     CONSTRAINT chk_programa_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                     CONSTRAINT chk_programa_codigo CHECK (cod_programa = '-1' OR cod_programa ~ '^[0-9]{1,4}$')
);

CREATE TABLE dw_smdhc.d_projeto_atividade (
                                              sk_projeto_atividade INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                              ano_exercicio INT NOT NULL,
                                              cod_projeto_atividade VARCHAR(4) NOT NULL,
                                              desc_projeto_atividade VARCHAR(500),
                                              tipo_pa VARCHAR(30),
                                              cod_idt_projeto_atividade_sof INT,
                                              CONSTRAINT uq_projeto_atividade UNIQUE (ano_exercicio, cod_projeto_atividade),
                                              CONSTRAINT chk_projeto_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                              CONSTRAINT chk_projeto_codigo
                                                  CHECK (cod_projeto_atividade = '-1' OR cod_projeto_atividade ~ '^[0-9]{1,4}$')
);

CREATE TABLE dw_smdhc.d_categoria_despesa (
                                              sk_categoria_despesa INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                              ano_exercicio INT NOT NULL,
                                              cod_categoria VARCHAR(2) NOT NULL,
                                              desc_categoria VARCHAR(255),
                                              CONSTRAINT uq_categoria UNIQUE (ano_exercicio, cod_categoria),
                                              CONSTRAINT chk_categoria_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                              CONSTRAINT chk_categoria_codigo CHECK (cod_categoria = '-1' OR cod_categoria ~ '^[0-9]{1,2}$')
);

CREATE TABLE dw_smdhc.d_grupo_despesa (
                                          sk_grupo_despesa INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                          sk_categoria_despesa INT NOT NULL DEFAULT -1,
                                          ano_exercicio INT NOT NULL,
                                          cod_grupo VARCHAR(2) NOT NULL,
                                          desc_grupo VARCHAR(255),
                                          CONSTRAINT fk_grupo_categoria FOREIGN KEY (sk_categoria_despesa)
                                              REFERENCES dw_smdhc.d_categoria_despesa (sk_categoria_despesa),
                                          CONSTRAINT uq_grupo UNIQUE (ano_exercicio, sk_categoria_despesa, cod_grupo),
                                          CONSTRAINT chk_grupo_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                          CONSTRAINT chk_grupo_codigo CHECK (cod_grupo = '-1' OR cod_grupo ~ '^[0-9]{1,2}$')
);

CREATE TABLE dw_smdhc.d_modalidade (
                                       sk_modalidade INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                       sk_grupo_despesa INT NOT NULL DEFAULT -1,
                                       ano_exercicio INT NOT NULL,
                                       cod_modalidade VARCHAR(2) NOT NULL,
                                       desc_modalidade VARCHAR(255),
                                       CONSTRAINT fk_modalidade_grupo FOREIGN KEY (sk_grupo_despesa)
                                           REFERENCES dw_smdhc.d_grupo_despesa (sk_grupo_despesa),
                                       CONSTRAINT uq_modalidade UNIQUE (ano_exercicio, sk_grupo_despesa, cod_modalidade),
                                       CONSTRAINT chk_modalidade_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                       CONSTRAINT chk_modalidade_codigo
                                           CHECK (cod_modalidade = '-1' OR cod_modalidade ~ '^[0-9]{1,2}$')
);

CREATE TABLE dw_smdhc.d_elemento (
                                     sk_elemento INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                     sk_modalidade INT NOT NULL DEFAULT -1,
                                     ano_exercicio INT NOT NULL,
                                     cod_elemento VARCHAR(2) NOT NULL,
                                     desc_elemento VARCHAR(255),
                                     CONSTRAINT fk_elemento_modalidade FOREIGN KEY (sk_modalidade)
                                         REFERENCES dw_smdhc.d_modalidade (sk_modalidade),
                                     CONSTRAINT uq_elemento UNIQUE (ano_exercicio, sk_modalidade, cod_elemento),
                                     CONSTRAINT chk_elemento_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                     CONSTRAINT chk_elemento_codigo CHECK (cod_elemento = '-1' OR cod_elemento ~ '^[0-9]{1,2}$')
);

CREATE TABLE dw_smdhc.d_subelemento (
                                        sk_subelemento INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                        sk_elemento INT NOT NULL DEFAULT -1,
                                        ano_exercicio INT NOT NULL,
                                        cod_subelemento VARCHAR(4) NOT NULL,
                                        desc_subelemento VARCHAR(255),
                                        cod_idt_subelemento_sof INT,
                                        CONSTRAINT fk_subelemento_elemento FOREIGN KEY (sk_elemento)
                                            REFERENCES dw_smdhc.d_elemento (sk_elemento),
                                        CONSTRAINT uq_subelemento UNIQUE (ano_exercicio, sk_elemento, cod_subelemento),
                                        CONSTRAINT chk_subelemento_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                        CONSTRAINT chk_subelemento_codigo
                                            CHECK (cod_subelemento = '-1' OR cod_subelemento ~ '^[0-9]{1,4}$')
);

CREATE TABLE dw_smdhc.d_item_despesa (
                                         sk_item_despesa INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                         sk_subelemento INT NOT NULL DEFAULT -1,
                                         ano_exercicio INT NOT NULL,
                                         cod_item_despesa VARCHAR(20) NOT NULL,
                                         desc_item_despesa VARCHAR(255),
                                         cod_idt_item_despesa_sof INT,
                                         CONSTRAINT fk_item_subelemento FOREIGN KEY (sk_subelemento)
                                             REFERENCES dw_smdhc.d_subelemento (sk_subelemento),
                                         CONSTRAINT uq_item_despesa UNIQUE (ano_exercicio, sk_subelemento, cod_item_despesa),
                                         CONSTRAINT chk_item_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                         CONSTRAINT chk_item_codigo
                                             CHECK (cod_item_despesa = '-1' OR cod_item_despesa ~ '^[0-9]+$')
);

CREATE TABLE dw_smdhc.d_natureza_despesa (
                                             sk_natureza_despesa INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                             ano_exercicio INT NOT NULL,
                                             nk_natureza VARCHAR(180) NOT NULL,
                                             cod_cta_desp_sof VARCHAR(8),
                                             desc_natureza VARCHAR(500),
                                             cod_idt_cta_desp_sof INT,
                                             ind_cta_sint_anlt CHAR(1),
                                             cod_sub_elem_conta_desp INT,
                                             sk_categoria_despesa INT NOT NULL DEFAULT -1,
                                             sk_grupo_despesa INT NOT NULL DEFAULT -1,
                                             sk_modalidade INT NOT NULL DEFAULT -1,
                                             sk_elemento INT NOT NULL DEFAULT -1,
                                             sk_subelemento INT NOT NULL DEFAULT -1,
                                             sk_item_despesa INT,
                                             CONSTRAINT fk_nat_categoria FOREIGN KEY (sk_categoria_despesa)
                                                 REFERENCES dw_smdhc.d_categoria_despesa (sk_categoria_despesa),
                                             CONSTRAINT fk_nat_grupo FOREIGN KEY (sk_grupo_despesa)
                                                 REFERENCES dw_smdhc.d_grupo_despesa (sk_grupo_despesa),
                                             CONSTRAINT fk_nat_modalidade FOREIGN KEY (sk_modalidade)
                                                 REFERENCES dw_smdhc.d_modalidade (sk_modalidade),
                                             CONSTRAINT fk_nat_elemento FOREIGN KEY (sk_elemento)
                                                 REFERENCES dw_smdhc.d_elemento (sk_elemento),
                                             CONSTRAINT fk_nat_subelemento FOREIGN KEY (sk_subelemento)
                                                 REFERENCES dw_smdhc.d_subelemento (sk_subelemento),
                                             CONSTRAINT fk_nat_item FOREIGN KEY (sk_item_despesa)
                                                 REFERENCES dw_smdhc.d_item_despesa (sk_item_despesa),
                                             CONSTRAINT uq_natureza UNIQUE (ano_exercicio, nk_natureza),
                                             CONSTRAINT chk_nat_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                             CONSTRAINT chk_nat_codigo_sof
                                                 CHECK (cod_cta_desp_sof IS NULL OR cod_cta_desp_sof = '-1' OR cod_cta_desp_sof ~ '^[0-9]{6,8}$')
);

CREATE INDEX idx_natureza_codigo
    ON dw_smdhc.d_natureza_despesa (ano_exercicio, cod_cta_desp_sof);

CREATE TABLE dw_smdhc.d_fonte_recurso (
                                          sk_fonte_recurso INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                          ano_exercicio INT NOT NULL,
                                          cod_fonte_recurso VARCHAR(30) NOT NULL,
                                          desc_fonte_recurso VARCHAR(255),
                                          cod_idt_fonte_sof INT,
                                          cod_exercicio_fonte VARCHAR(10),
                                          desc_exercicio_fonte VARCHAR(255),
                                          cod_referencia VARCHAR(10),
                                          cod_destinacao_recurso VARCHAR(10),
                                          desc_destinacao_recurso VARCHAR(255),
                                          cod_vinculacao_recurso VARCHAR(10),
                                          cod_vinculacao_pmsp VARCHAR(10),
                                          desc_vinculacao_pmsp VARCHAR(255),
                                          cod_reduzido_fonte VARCHAR(10),
                                          desc_reduzido_fonte VARCHAR(255),
                                          CONSTRAINT uq_fonte_recurso UNIQUE NULLS NOT DISTINCT (
                                                                                                 ano_exercicio, cod_fonte_recurso, cod_exercicio_fonte, cod_referencia,
                                                                                                 cod_destinacao_recurso, cod_vinculacao_recurso, cod_vinculacao_pmsp,
                                                                                                 cod_reduzido_fonte
                                              ),
                                          CONSTRAINT chk_fonte_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                          CONSTRAINT chk_fonte_codigo
                                              CHECK (cod_fonte_recurso = '-1' OR cod_fonte_recurso ~ '^[0-9]+(\.[0-9]+)*$')
);

CREATE INDEX idx_fonte_codigo
    ON dw_smdhc.d_fonte_recurso (ano_exercicio, cod_fonte_recurso);

CREATE TABLE dw_smdhc.d_tipo_credito_orcamentario (
                                                      sk_tipo_credito_orc INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                                      ano_exercicio INT NOT NULL,
                                                      cod_tipo_credito_orcamentario VARCHAR(10) NOT NULL,
                                                      desc_tipo_credito_orcamentario VARCHAR(255),
                                                      CONSTRAINT uq_tipo_credito UNIQUE (ano_exercicio, cod_tipo_credito_orcamentario),
                                                      CONSTRAINT chk_tipo_credito_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100)
);

CREATE TABLE dw_smdhc.d_emenda (
                                   sk_emenda INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                   ano_exercicio INT NOT NULL,
                                   cod_emenda VARCHAR(40) NOT NULL,
                                   desc_emenda VARCHAR(500),
                                   nome_parlamentar VARCHAR(150),
                                   cod_vinculacao_pmsp VARCHAR(10),
                                   tipo_emenda VARCHAR(40),
                                   entidade_beneficiada VARCHAR(255),
                                   CONSTRAINT uq_emenda UNIQUE (ano_exercicio, cod_emenda),
                                   CONSTRAINT chk_emenda_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100)
);

CREATE INDEX idx_emenda_parlamentar
    ON dw_smdhc.d_emenda (ano_exercicio, nome_parlamentar);
CREATE INDEX idx_emenda_vinculacao
    ON dw_smdhc.d_emenda (ano_exercicio, cod_vinculacao_pmsp);

CREATE TABLE dw_smdhc.d_administracao (
                                          sk_administracao INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                          cod_administracao VARCHAR(40) NOT NULL UNIQUE,
                                          desc_administracao VARCHAR(120) NOT NULL
);

CREATE TABLE dw_smdhc.d_conta_receita (
                                          sk_conta_receita INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                          ano_exercicio INT NOT NULL,
                                          cod_receita VARCHAR(30) NOT NULL,
                                          desc_receita VARCHAR(255),
                                          CONSTRAINT uq_conta_receita UNIQUE (ano_exercicio, cod_receita),
                                          CONSTRAINT chk_conta_receita_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100)
);

-- ==========================================================================
-- 4. DIMENSOES DE CREDOR, GESTAO, DOTACAO, RESERVA, EMPENHO E CONTRATO
-- ==========================================================================

CREATE TABLE dw_smdhc.d_credor (
                                   sk_credor INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                   num_cpf_cnpj VARCHAR(14) NOT NULL,
                                   cod_idt_credor_sof BIGINT,
                                   txt_razao_social VARCHAR(255),
                                   txt_nome_fantasia VARCHAR(255),
                                   txt_tipo_natureza CHAR(1),
                                   versao INT NOT NULL DEFAULT 1,
                                   valido_de TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                   valido_ate TIMESTAMPTZ,
                                   versao_ativa BOOLEAN NOT NULL DEFAULT TRUE,
                                   hash_atributos dw_smdhc.hash_sha512,
                                   id_carga_inicio BIGINT,
                                   id_carga_fim BIGINT,
                                   CONSTRAINT fk_credor_carga_inicio FOREIGN KEY (id_carga_inicio)
                                       REFERENCES dw_smdhc.controle_carga (id_carga),
                                   CONSTRAINT fk_credor_carga_fim FOREIGN KEY (id_carga_fim)
                                       REFERENCES dw_smdhc.controle_carga (id_carga),
                                   CONSTRAINT uq_credor_versao UNIQUE (num_cpf_cnpj, versao),
                                   CONSTRAINT chk_credor_documento
                                       CHECK (num_cpf_cnpj = '-1' OR num_cpf_cnpj ~ '^([0-9]{11}|[0-9]{14})$'),
                                   CONSTRAINT chk_credor_tipo
                                       CHECK (txt_tipo_natureza IS NULL OR txt_tipo_natureza IN ('F', 'J', 'E', 'C')),
                                   CONSTRAINT chk_credor_tipo_documento
                                       CHECK (num_cpf_cnpj = '-1' OR txt_tipo_natureza IS NULL
                                           OR (txt_tipo_natureza = 'F' AND length(num_cpf_cnpj) = 11)
                                           OR (txt_tipo_natureza IN ('J', 'C') AND length(num_cpf_cnpj) = 14)
                                           OR (txt_tipo_natureza = 'E' AND length(num_cpf_cnpj) IN (11, 14))),
                                   CONSTRAINT chk_credor_carga_fim
                                       CHECK ((versao_ativa AND id_carga_fim IS NULL)
                                           OR (NOT versao_ativa AND id_carga_fim IS NOT NULL)),
                                   CONSTRAINT chk_credor_versao CHECK (versao > 0),
                                   CONSTRAINT chk_credor_validade
                                       CHECK (valido_ate IS NULL OR valido_ate > valido_de),
                                   CONSTRAINT chk_credor_ativo
                                       CHECK ((versao_ativa AND valido_ate IS NULL)
                                           OR (NOT versao_ativa AND valido_ate IS NOT NULL))
);

CREATE UNIQUE INDEX uq_credor_ativo
    ON dw_smdhc.d_credor (num_cpf_cnpj)
    WHERE versao_ativa;
CREATE INDEX idx_credor_documento
    ON dw_smdhc.d_credor (num_cpf_cnpj);

CREATE TABLE dw_smdhc.d_coordenacao (
                                        sk_coordenacao INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                        cod_coordenacao VARCHAR(30) NOT NULL UNIQUE,
                                        desc_coordenacao VARCHAR(255) NOT NULL,
                                        ativo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE dw_smdhc.d_politica (
                                     sk_politica INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                     cod_politica VARCHAR(60) NOT NULL UNIQUE,
                                     desc_politica VARCHAR(255) NOT NULL,
                                     ativo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE dw_smdhc.d_tipo_contrato (
                                          sk_tipo_contrato INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                          cod_tipo_contrato VARCHAR(60) NOT NULL UNIQUE,
                                          desc_tipo_contrato VARCHAR(255) NOT NULL
);

CREATE TABLE dw_smdhc.d_categoria_contrato (
                                               sk_categoria_contrato INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                               cod_categoria_contrato VARCHAR(80) NOT NULL UNIQUE,
                                               desc_categoria_contrato VARCHAR(255) NOT NULL
);

CREATE TABLE dw_smdhc.d_origem_contrato (
                                            sk_origem_contrato INT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                            cod_origem_contrato VARCHAR(80) NOT NULL UNIQUE,
                                            desc_origem_contrato VARCHAR(255) NOT NULL
);

CREATE TABLE dw_smdhc.d_dotacao (
                                    sk_dotacao BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                    ano_exercicio INT NOT NULL,
                                    nk_dotacao VARCHAR(240) NOT NULL,
                                    chave_comum_sof VARCHAR(240),
                                    cod_dotacao_formatado VARCHAR(80),
                                    dotacao_formatada_resumida VARCHAR(80),
                                    dotacao_origem VARCHAR(80),
                                    dotacao_resumida VARCHAR(80),
                                    cod_idt_dota_sof BIGINT,
                                    cod_origem_principal VARCHAR(20) NOT NULL DEFAULT 'PAINEL',

                                    sk_empresa INT NOT NULL DEFAULT -1,
                                    sk_orgao INT NOT NULL DEFAULT -1,
                                    sk_unidade INT NOT NULL DEFAULT -1,
                                    sk_funcao INT NOT NULL DEFAULT -1,
                                    sk_subfuncao INT NOT NULL DEFAULT -1,
                                    sk_programa INT NOT NULL DEFAULT -1,
                                    sk_projeto_atividade INT NOT NULL DEFAULT -1,
                                    sk_natureza_despesa INT NOT NULL DEFAULT -1,
                                    sk_fonte_recurso INT NOT NULL DEFAULT -1,
                                    sk_tipo_credito_orc INT NOT NULL DEFAULT -1,
                                    sk_emenda INT NOT NULL DEFAULT -1,
                                    sk_administracao INT NOT NULL DEFAULT -1,

    -- Chaves dimensionais da classificacao original (DOTACAO_ORIGEM / DOTACAO_RESUMIDA do CSV)
                                    sk_orgao_origem INT NOT NULL DEFAULT -1,
                                    sk_unidade_origem INT NOT NULL DEFAULT -1,
                                    sk_funcao_origem INT NOT NULL DEFAULT -1,
                                    sk_subfuncao_origem INT NOT NULL DEFAULT -1,
                                    sk_programa_origem INT NOT NULL DEFAULT -1,
                                    sk_projeto_atividade_origem INT NOT NULL DEFAULT -1,
                                    sk_natureza_despesa_origem INT NOT NULL DEFAULT -1,
                                    sk_fonte_recurso_origem INT NOT NULL DEFAULT -1,
                                    sk_tipo_credito_orc_origem INT NOT NULL DEFAULT -1,

                                    pa VARCHAR(50),
                                    papa VARCHAR(50),
                                    proj_ativ_descricao VARCHAR(500),

                                    dt_cria_dotacao DATE,
                                    ind_actc_redc CHAR(1),
                                    ind_cntr_cota_pesl CHAR(1),
                                    ind_cota_pesl CHAR(1),
                                    ind_dota_lqdd_pago CHAR(1),
                                    ind_emnd_orcm CHAR(1),
                                    ind_dvda_pubc CHAR(1),
                                    ind_lanc_rcta CHAR(1),
                                    criado_na_origem_em TIMESTAMPTZ,

                                    versao INT NOT NULL DEFAULT 1,
                                    valido_de TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                    valido_ate TIMESTAMPTZ,
                                    versao_ativa BOOLEAN NOT NULL DEFAULT TRUE,
                                    hash_atributos dw_smdhc.hash_sha512,
                                    id_carga_inicio BIGINT,
                                    id_carga_fim BIGINT,

                                    CONSTRAINT fk_dot_origem FOREIGN KEY (cod_origem_principal)
                                        REFERENCES dw_smdhc.d_origem_dado (cod_origem_dado),
                                    CONSTRAINT fk_dot_empresa FOREIGN KEY (sk_empresa)
                                        REFERENCES dw_smdhc.d_empresa (sk_empresa),
                                    CONSTRAINT fk_dot_orgao FOREIGN KEY (sk_orgao)
                                        REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                    CONSTRAINT fk_dot_unidade FOREIGN KEY (sk_unidade)
                                        REFERENCES dw_smdhc.d_unidade (sk_unidade),
                                    CONSTRAINT fk_dot_funcao FOREIGN KEY (sk_funcao)
                                        REFERENCES dw_smdhc.d_funcao (sk_funcao),
                                    CONSTRAINT fk_dot_subfuncao FOREIGN KEY (sk_subfuncao)
                                        REFERENCES dw_smdhc.d_subfuncao (sk_subfuncao),
                                    CONSTRAINT fk_dot_programa FOREIGN KEY (sk_programa)
                                        REFERENCES dw_smdhc.d_programa (sk_programa),
                                    CONSTRAINT fk_dot_projeto FOREIGN KEY (sk_projeto_atividade)
                                        REFERENCES dw_smdhc.d_projeto_atividade (sk_projeto_atividade),
                                    CONSTRAINT fk_dot_natureza FOREIGN KEY (sk_natureza_despesa)
                                        REFERENCES dw_smdhc.d_natureza_despesa (sk_natureza_despesa),
                                    CONSTRAINT fk_dot_fonte FOREIGN KEY (sk_fonte_recurso)
                                        REFERENCES dw_smdhc.d_fonte_recurso (sk_fonte_recurso),
                                    CONSTRAINT fk_dot_tipo_credito FOREIGN KEY (sk_tipo_credito_orc)
                                        REFERENCES dw_smdhc.d_tipo_credito_orcamentario (sk_tipo_credito_orc),
                                    CONSTRAINT fk_dot_emenda FOREIGN KEY (sk_emenda)
                                        REFERENCES dw_smdhc.d_emenda (sk_emenda),
                                    CONSTRAINT fk_dot_administracao FOREIGN KEY (sk_administracao)
                                        REFERENCES dw_smdhc.d_administracao (sk_administracao),
                                    CONSTRAINT fk_dot_orgao_orig FOREIGN KEY (sk_orgao_origem)
                                        REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                    CONSTRAINT fk_dot_unidade_orig FOREIGN KEY (sk_unidade_origem)
                                        REFERENCES dw_smdhc.d_unidade (sk_unidade),
                                    CONSTRAINT fk_dot_funcao_orig FOREIGN KEY (sk_funcao_origem)
                                        REFERENCES dw_smdhc.d_funcao (sk_funcao),
                                    CONSTRAINT fk_dot_subfuncao_orig FOREIGN KEY (sk_subfuncao_origem)
                                        REFERENCES dw_smdhc.d_subfuncao (sk_subfuncao),
                                    CONSTRAINT fk_dot_programa_orig FOREIGN KEY (sk_programa_origem)
                                        REFERENCES dw_smdhc.d_programa (sk_programa),
                                    CONSTRAINT fk_dot_projeto_orig FOREIGN KEY (sk_projeto_atividade_origem)
                                        REFERENCES dw_smdhc.d_projeto_atividade (sk_projeto_atividade),
                                    CONSTRAINT fk_dot_natureza_orig FOREIGN KEY (sk_natureza_despesa_origem)
                                        REFERENCES dw_smdhc.d_natureza_despesa (sk_natureza_despesa),
                                    CONSTRAINT fk_dot_fonte_orig FOREIGN KEY (sk_fonte_recurso_origem)
                                        REFERENCES dw_smdhc.d_fonte_recurso (sk_fonte_recurso),
                                    CONSTRAINT fk_dot_tipo_credito_orig FOREIGN KEY (sk_tipo_credito_orc_origem)
                                        REFERENCES dw_smdhc.d_tipo_credito_orcamentario (sk_tipo_credito_orc),
                                    CONSTRAINT fk_dot_carga_inicio FOREIGN KEY (id_carga_inicio)
                                        REFERENCES dw_smdhc.controle_carga (id_carga),
                                    CONSTRAINT fk_dot_carga_fim FOREIGN KEY (id_carga_fim)
                                        REFERENCES dw_smdhc.controle_carga (id_carga),
                                    CONSTRAINT uq_dotacao_versao UNIQUE (ano_exercicio, nk_dotacao, versao),
                                    CONSTRAINT chk_dotacao_ano CHECK (ano_exercicio = -1 OR ano_exercicio BETWEEN 2000 AND 2100),
                                    CONSTRAINT chk_dotacao_versao CHECK (versao > 0),
                                    CONSTRAINT chk_dotacao_carga_fim
                                        CHECK ((versao_ativa AND id_carga_fim IS NULL)
                                            OR (NOT versao_ativa AND id_carga_fim IS NOT NULL)),
                                    CONSTRAINT chk_dotacao_validade
                                        CHECK (valido_ate IS NULL OR valido_ate > valido_de),
                                    CONSTRAINT chk_dotacao_ativa
                                        CHECK ((versao_ativa AND valido_ate IS NULL)
                                            OR (NOT versao_ativa AND valido_ate IS NOT NULL))
);

CREATE UNIQUE INDEX uq_dotacao_ativa
    ON dw_smdhc.d_dotacao (ano_exercicio, nk_dotacao)
    WHERE versao_ativa;
CREATE UNIQUE INDEX uq_dotacao_idt_sof_ativo
    ON dw_smdhc.d_dotacao (ano_exercicio, cod_idt_dota_sof)
    WHERE versao_ativa AND cod_idt_dota_sof IS NOT NULL;
CREATE INDEX idx_dotacao_chave_comum
    ON dw_smdhc.d_dotacao (ano_exercicio, chave_comum_sof);
CREATE INDEX idx_dotacao_formatada
    ON dw_smdhc.d_dotacao (ano_exercicio, cod_dotacao_formatado);
CREATE INDEX idx_dotacao_origem
    ON dw_smdhc.d_dotacao (ano_exercicio, dotacao_origem);
CREATE INDEX idx_dotacao_orgao
    ON dw_smdhc.d_dotacao (sk_orgao);

ALTER TABLE dw_smdhc.d_empresa
    ADD CONSTRAINT uq_empresa_sk_ano UNIQUE (sk_empresa, ano_exercicio);
ALTER TABLE dw_smdhc.d_orgao
    ADD CONSTRAINT uq_orgao_sk_ano UNIQUE (sk_orgao, ano_exercicio),
    ADD CONSTRAINT uq_orgao_sk_empresa_ano UNIQUE (sk_orgao, sk_empresa, ano_exercicio);
ALTER TABLE dw_smdhc.d_unidade
    ADD CONSTRAINT uq_unidade_sk_ano UNIQUE (sk_unidade, ano_exercicio),
    ADD CONSTRAINT uq_unidade_sk_orgao_ano UNIQUE (sk_unidade, sk_orgao, ano_exercicio);

ALTER TABLE dw_smdhc.d_categoria_despesa
    ADD CONSTRAINT uq_categoria_sk_ano UNIQUE (sk_categoria_despesa, ano_exercicio);
ALTER TABLE dw_smdhc.d_grupo_despesa
    ADD CONSTRAINT uq_grupo_sk_ano UNIQUE (sk_grupo_despesa, ano_exercicio),
    ADD CONSTRAINT uq_grupo_sk_cat_ano
        UNIQUE (sk_grupo_despesa, sk_categoria_despesa, ano_exercicio);
ALTER TABLE dw_smdhc.d_modalidade
    ADD CONSTRAINT uq_modalidade_sk_ano UNIQUE (sk_modalidade, ano_exercicio),
    ADD CONSTRAINT uq_modalidade_sk_grupo_ano
        UNIQUE (sk_modalidade, sk_grupo_despesa, ano_exercicio);
ALTER TABLE dw_smdhc.d_elemento
    ADD CONSTRAINT uq_elemento_sk_ano UNIQUE (sk_elemento, ano_exercicio),
    ADD CONSTRAINT uq_elemento_sk_modalidade_ano
        UNIQUE (sk_elemento, sk_modalidade, ano_exercicio);
ALTER TABLE dw_smdhc.d_subelemento
    ADD CONSTRAINT uq_subelemento_sk_ano UNIQUE (sk_subelemento, ano_exercicio),
    ADD CONSTRAINT uq_subelemento_sk_elemento_ano
        UNIQUE (sk_subelemento, sk_elemento, ano_exercicio);
ALTER TABLE dw_smdhc.d_item_despesa
    ADD CONSTRAINT uq_item_sk_ano UNIQUE (sk_item_despesa, ano_exercicio),
    ADD CONSTRAINT uq_item_sk_subelemento_ano
        UNIQUE (sk_item_despesa, sk_subelemento, ano_exercicio);

ALTER TABLE dw_smdhc.d_natureza_despesa
    ADD CONSTRAINT uq_natureza_sk_ano UNIQUE (sk_natureza_despesa, ano_exercicio);

ALTER TABLE dw_smdhc.d_funcao
    ADD CONSTRAINT uq_funcao_sk_ano UNIQUE (sk_funcao, ano_exercicio);
ALTER TABLE dw_smdhc.d_subfuncao
    ADD CONSTRAINT uq_subfuncao_sk_ano UNIQUE (sk_subfuncao, ano_exercicio);
ALTER TABLE dw_smdhc.d_programa
    ADD CONSTRAINT uq_programa_sk_ano UNIQUE (sk_programa, ano_exercicio);
ALTER TABLE dw_smdhc.d_projeto_atividade
    ADD CONSTRAINT uq_projeto_sk_ano UNIQUE (sk_projeto_atividade, ano_exercicio);
ALTER TABLE dw_smdhc.d_fonte_recurso
    ADD CONSTRAINT uq_fonte_sk_ano UNIQUE (sk_fonte_recurso, ano_exercicio);
ALTER TABLE dw_smdhc.d_tipo_credito_orcamentario
    ADD CONSTRAINT uq_tipo_credito_sk_ano UNIQUE (sk_tipo_credito_orc, ano_exercicio);
ALTER TABLE dw_smdhc.d_emenda
    ADD CONSTRAINT uq_emenda_sk_ano UNIQUE (sk_emenda, ano_exercicio);

ALTER TABLE dw_smdhc.d_dotacao
    ADD CONSTRAINT uq_dotacao_sk_ano UNIQUE (sk_dotacao, ano_exercicio);

CREATE TABLE dw_smdhc.b_dotacao_coordenacao (
                                                sk_dotacao_coordenacao BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                                sk_dotacao BIGINT NOT NULL,
                                                sk_coordenacao INT NOT NULL,
                                                percentual_alocacao NUMERIC(9,6),
                                                valido_de TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                                valido_ate TIMESTAMPTZ,
                                                ativo BOOLEAN NOT NULL DEFAULT TRUE,
                                                id_carga BIGINT NOT NULL,
                                                id_carga_fim BIGINT,
                                                CONSTRAINT fk_bdc_dotacao FOREIGN KEY (sk_dotacao)
                                                    REFERENCES dw_smdhc.d_dotacao (sk_dotacao),
                                                CONSTRAINT fk_bdc_coordenacao FOREIGN KEY (sk_coordenacao)
                                                    REFERENCES dw_smdhc.d_coordenacao (sk_coordenacao),
                                                CONSTRAINT fk_bdc_carga FOREIGN KEY (id_carga)
                                                    REFERENCES dw_smdhc.controle_carga (id_carga),
                                                CONSTRAINT fk_bdc_carga_fim FOREIGN KEY (id_carga_fim)
                                                    REFERENCES dw_smdhc.controle_carga (id_carga),
                                                CONSTRAINT chk_bdc_percentual
                                                    CHECK (percentual_alocacao IS NULL OR percentual_alocacao BETWEEN 0 AND 1),
                                                CONSTRAINT chk_bdc_validade CHECK (valido_ate IS NULL OR valido_ate > valido_de),
                                                CONSTRAINT chk_bdc_ativo
                                                    CHECK ((ativo AND valido_ate IS NULL) OR (NOT ativo AND valido_ate IS NOT NULL)),
                                                CONSTRAINT chk_bdc_carga_fim
                                                    CHECK ((ativo AND id_carga_fim IS NULL) OR (NOT ativo AND id_carga_fim IS NOT NULL))
);

CREATE UNIQUE INDEX uq_bdc_ativa
    ON dw_smdhc.b_dotacao_coordenacao (sk_dotacao, sk_coordenacao)
    WHERE ativo;

CREATE TABLE dw_smdhc.b_dotacao_politica (
                                             sk_dotacao_politica BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                             sk_dotacao BIGINT NOT NULL,
                                             sk_politica INT NOT NULL,
                                             percentual_alocacao NUMERIC(9,6),
                                             valido_de TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                             valido_ate TIMESTAMPTZ,
                                             ativo BOOLEAN NOT NULL DEFAULT TRUE,
                                             id_carga BIGINT NOT NULL,
                                             id_carga_fim BIGINT,
                                             CONSTRAINT fk_bdp_dotacao FOREIGN KEY (sk_dotacao)
                                                 REFERENCES dw_smdhc.d_dotacao (sk_dotacao),
                                             CONSTRAINT fk_bdp_politica FOREIGN KEY (sk_politica)
                                                 REFERENCES dw_smdhc.d_politica (sk_politica),
                                             CONSTRAINT fk_bdp_carga FOREIGN KEY (id_carga)
                                                 REFERENCES dw_smdhc.controle_carga (id_carga),
                                             CONSTRAINT fk_bdp_carga_fim FOREIGN KEY (id_carga_fim)
                                                 REFERENCES dw_smdhc.controle_carga (id_carga),
                                             CONSTRAINT chk_bdp_percentual
                                                 CHECK (percentual_alocacao IS NULL OR percentual_alocacao BETWEEN 0 AND 1),
                                             CONSTRAINT chk_bdp_validade CHECK (valido_ate IS NULL OR valido_ate > valido_de),
                                             CONSTRAINT chk_bdp_ativo
                                                 CHECK ((ativo AND valido_ate IS NULL) OR (NOT ativo AND valido_ate IS NOT NULL)),
                                             CONSTRAINT chk_bdp_carga_fim
                                                 CHECK ((ativo AND id_carga_fim IS NULL) OR (NOT ativo AND id_carga_fim IS NOT NULL))
);

CREATE UNIQUE INDEX uq_bdp_ativa
    ON dw_smdhc.b_dotacao_politica (sk_dotacao, sk_politica)
    WHERE ativo;

CREATE TABLE dw_smdhc.d_reserva (
                                    sk_reserva BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                    nk_reserva VARCHAR(120) NOT NULL UNIQUE,
                                    ano_reserva INT NOT NULL,
                                    cod_reserva_sof BIGINT NOT NULL,
                                    data_efetivacao DATE,
                                    cod_processo VARCHAR(80),
                                    processo_sof BIGINT,
                                    historico_reserva TEXT,
                                    dotacao_formatada VARCHAR(80),
                                    dotacao_formatada_resumida VARCHAR(80),
                                    dotacao_origem VARCHAR(80),
                                    dotacao_resumida VARCHAR(80),
                                    fonte_relatorio VARCHAR(60),
                                    eixo_tematico VARCHAR(150),
                                    criado_na_origem_em TIMESTAMPTZ,
                                    id_carga_primeira BIGINT,
                                    id_carga_ultima BIGINT,
                                    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                    CONSTRAINT fk_reserva_carga_primeira FOREIGN KEY (id_carga_primeira)
                                        REFERENCES dw_smdhc.controle_carga (id_carga),
                                    CONSTRAINT fk_reserva_carga_ultima FOREIGN KEY (id_carga_ultima)
                                        REFERENCES dw_smdhc.controle_carga (id_carga),
                                    CONSTRAINT uq_reserva_natural UNIQUE (ano_reserva, cod_reserva_sof),
                                    CONSTRAINT uq_reserva_sk_ano UNIQUE (sk_reserva, ano_reserva),
                                    CONSTRAINT chk_reserva_ano CHECK (ano_reserva = -1 OR ano_reserva BETWEEN 2000 AND 2100),
                                    CONSTRAINT chk_reserva_codigo CHECK (cod_reserva_sof = -1 OR cod_reserva_sof > 0)
);

CREATE INDEX idx_reserva_processo ON dw_smdhc.d_reserva (processo_sof);
CREATE INDEX idx_reserva_data ON dw_smdhc.d_reserva (data_efetivacao);

CREATE TABLE dw_smdhc.d_empenho (
                                    sk_empenho BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                    nk_empenho VARCHAR(120) NOT NULL UNIQUE,
                                    ano_empenho INT NOT NULL,
                                    sk_empresa INT NOT NULL DEFAULT -1,
                                    cod_empenho BIGINT NOT NULL,
                                    cod_idt_empenho_sof BIGINT,
                                    cod_tipo_empenho_sof VARCHAR(5),
                                    cod_tipo_documento VARCHAR(5),
                                    cod_idt_modalidade_licitacao INT,
                                    cod_modalidade_licitacao_sof INT,
                                    desc_modalidade_licitacao VARCHAR(120),
                                    data_emissao DATE,
                                    num_reserva BIGINT,
                                    cod_processo VARCHAR(80),
                                    processo_sof BIGINT,
                                    num_contrato VARCHAR(80),
                                    ano_contrato INT,
                                    objeto TEXT,
                                    situacao VARCHAR(80),
                                    acao VARCHAR(255),
                                    fonte_recurso_texto VARCHAR(255),
                                    cod_car VARCHAR(40),
                                    desc_car VARCHAR(255),
                                    fonte_relatorio VARCHAR(60),
                                    eixo_tematico VARCHAR(150),
                                    dotacao_formatada VARCHAR(80),
                                    dotacao_formatada_resumida VARCHAR(80),
                                    dotacao_origem VARCHAR(80),
                                    dotacao_resumida VARCHAR(80),
                                    criado_na_origem_em TIMESTAMPTZ,
                                    atualizado_na_origem_em TIMESTAMPTZ,
                                    id_carga_primeira BIGINT,
                                    id_carga_ultima BIGINT,
                                    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                    CONSTRAINT fk_empenho_empresa FOREIGN KEY (sk_empresa)
                                        REFERENCES dw_smdhc.d_empresa (sk_empresa),
                                    CONSTRAINT fk_empenho_carga_primeira FOREIGN KEY (id_carga_primeira)
                                        REFERENCES dw_smdhc.controle_carga (id_carga),
                                    CONSTRAINT fk_empenho_carga_ultima FOREIGN KEY (id_carga_ultima)
                                        REFERENCES dw_smdhc.controle_carga (id_carga),
                                    CONSTRAINT uq_empenho_natural UNIQUE (ano_empenho, sk_empresa, cod_empenho),
                                    CONSTRAINT chk_empenho_ano CHECK (ano_empenho = -1 OR ano_empenho BETWEEN 2000 AND 2100),
                                    CONSTRAINT chk_empenho_codigo CHECK (cod_empenho = -1 OR cod_empenho > 0)
);

CREATE UNIQUE INDEX uq_empenho_idt_sof
    ON dw_smdhc.d_empenho (cod_idt_empenho_sof)
    WHERE cod_idt_empenho_sof IS NOT NULL;
CREATE INDEX idx_empenho_processo ON dw_smdhc.d_empenho (cod_processo);
CREATE INDEX idx_empenho_processo_sof ON dw_smdhc.d_empenho (processo_sof);
CREATE INDEX idx_empenho_contrato ON dw_smdhc.d_empenho (ano_contrato, num_contrato);
CREATE INDEX idx_empenho_data ON dw_smdhc.d_empenho (data_emissao);
ALTER TABLE dw_smdhc.d_empenho
    ADD CONSTRAINT uq_empenho_sk_ano UNIQUE (sk_empenho, ano_empenho),
    ADD CONSTRAINT uq_empenho_sk_emp_ano UNIQUE (sk_empenho, sk_empresa, ano_empenho);

CREATE TABLE dw_smdhc.d_contrato (
                                     sk_contrato BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                     nk_contrato VARCHAR(180) NOT NULL UNIQUE,
                                     id_externo UUID,
                                     cod_origem_principal VARCHAR(20) NOT NULL,
                                     ano_contrato INT NOT NULL,
                                     sk_empresa INT NOT NULL DEFAULT -1,
                                     sk_orgao INT NOT NULL DEFAULT -1,
                                     cod_contrato_sof BIGINT,
                                     numero_original_contrato VARCHAR(100),
                                     cod_processo VARCHAR(80),
                                     processo_sof BIGINT,
                                     objeto TEXT,
                                     produto VARCHAR(255),
                                     gestor VARCHAR(120),
                                     status VARCHAR(80),
                                     observacao TEXT,
                                     contrato_existe BOOLEAN,
                                     data_assinatura DATE,
                                     data_publicacao DATE,
                                     data_inicio_vigencia DATE,
                                     data_fim_vigencia DATE,
                                     cod_modalidade_licitacao VARCHAR(20),
                                     desc_modalidade_licitacao VARCHAR(255),
                                     sk_tipo_contrato INT NOT NULL DEFAULT -1,
                                     sk_categoria_contrato INT NOT NULL DEFAULT -1,
                                     sk_origem_contrato INT NOT NULL DEFAULT -1,
                                     criado_na_origem_em TIMESTAMPTZ,
                                     atualizado_na_origem_em TIMESTAMPTZ,
                                     id_carga_primeira BIGINT,
                                     id_carga_ultima BIGINT,
                                     criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                     atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                     CONSTRAINT fk_contrato_origem_dado FOREIGN KEY (cod_origem_principal)
                                         REFERENCES dw_smdhc.d_origem_dado (cod_origem_dado),
                                     CONSTRAINT fk_contrato_empresa FOREIGN KEY (sk_empresa)
                                         REFERENCES dw_smdhc.d_empresa (sk_empresa),
                                     CONSTRAINT fk_contrato_orgao FOREIGN KEY (sk_orgao)
                                         REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                     CONSTRAINT fk_contrato_tipo FOREIGN KEY (sk_tipo_contrato)
                                         REFERENCES dw_smdhc.d_tipo_contrato (sk_tipo_contrato),
                                     CONSTRAINT fk_contrato_categoria FOREIGN KEY (sk_categoria_contrato)
                                         REFERENCES dw_smdhc.d_categoria_contrato (sk_categoria_contrato),
                                     CONSTRAINT fk_contrato_origem FOREIGN KEY (sk_origem_contrato)
                                         REFERENCES dw_smdhc.d_origem_contrato (sk_origem_contrato),
                                     CONSTRAINT fk_contrato_carga_primeira FOREIGN KEY (id_carga_primeira)
                                         REFERENCES dw_smdhc.controle_carga (id_carga),
                                     CONSTRAINT fk_contrato_carga_ultima FOREIGN KEY (id_carga_ultima)
                                         REFERENCES dw_smdhc.controle_carga (id_carga),
                                     CONSTRAINT chk_contrato_ano CHECK (ano_contrato = -1 OR ano_contrato BETWEEN 2000 AND 2100),
                                     CONSTRAINT chk_contrato_vigencia
                                         CHECK (data_fim_vigencia IS NULL OR data_inicio_vigencia IS NULL
                                             OR data_fim_vigencia >= data_inicio_vigencia)
);

CREATE UNIQUE INDEX uq_contrato_id_externo
    ON dw_smdhc.d_contrato (id_externo)
    WHERE id_externo IS NOT NULL;
CREATE UNIQUE INDEX uq_contrato_sof
    ON dw_smdhc.d_contrato (ano_contrato, sk_empresa, cod_contrato_sof)
    WHERE cod_contrato_sof IS NOT NULL;
CREATE INDEX idx_contrato_orgao ON dw_smdhc.d_contrato (sk_orgao, ano_contrato);
CREATE INDEX idx_contrato_processo ON dw_smdhc.d_contrato (cod_processo);
CREATE INDEX idx_contrato_processo_sof ON dw_smdhc.d_contrato (processo_sof);
CREATE INDEX idx_contrato_vigencia ON dw_smdhc.d_contrato (data_fim_vigencia);

CREATE TABLE dw_smdhc.d_compromisso_pagar (
                                              sk_compromisso BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                              nk_compromisso VARCHAR(240) NOT NULL UNIQUE,
                                              ano_empenho INT NOT NULL,
                                              sk_empenho BIGINT NOT NULL DEFAULT -1,
                                              sk_empresa INT NOT NULL DEFAULT -1,
                                              sk_orgao INT NOT NULL DEFAULT -1,
                                              sk_unidade INT NOT NULL DEFAULT -1,
                                              sk_credor INT NOT NULL DEFAULT -1,
                                              identificador_empenho BIGINT,
                                              numero_documento VARCHAR(80),
                                              processo_empenho VARCHAR(80),
                                              ano_nlp INT,
                                              nr_nlp BIGINT,
                                              data_emissao DATE,
                                              data_vencimento DATE,
                                              tipo_documento VARCHAR(120),
                                              tipo_pagamento VARCHAR(120),
                                              id_carga_primeira BIGINT,
                                              id_carga_ultima BIGINT,
                                              criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                              atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                              CONSTRAINT fk_comp_empenho FOREIGN KEY (sk_empenho)
                                                  REFERENCES dw_smdhc.d_empenho (sk_empenho),
                                              CONSTRAINT fk_comp_empresa FOREIGN KEY (sk_empresa)
                                                  REFERENCES dw_smdhc.d_empresa (sk_empresa),
                                              CONSTRAINT fk_comp_orgao FOREIGN KEY (sk_orgao)
                                                  REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                              CONSTRAINT fk_comp_unidade FOREIGN KEY (sk_unidade)
                                                  REFERENCES dw_smdhc.d_unidade (sk_unidade),
                                              CONSTRAINT fk_comp_credor FOREIGN KEY (sk_credor)
                                                  REFERENCES dw_smdhc.d_credor (sk_credor),
                                              CONSTRAINT fk_comp_carga_primeira FOREIGN KEY (id_carga_primeira)
                                                  REFERENCES dw_smdhc.controle_carga (id_carga),
                                              CONSTRAINT fk_comp_carga_ultima FOREIGN KEY (id_carga_ultima)
                                                  REFERENCES dw_smdhc.controle_carga (id_carga),
                                              CONSTRAINT chk_comp_ano
                                                  CHECK (ano_empenho = -1 OR ano_empenho BETWEEN 2000 AND 2100),
                                              CONSTRAINT chk_comp_vencimento
                                                  CHECK (data_vencimento IS NULL OR data_emissao IS NULL OR data_vencimento >= data_emissao)
);

CREATE INDEX idx_comp_empenho ON dw_smdhc.d_compromisso_pagar (sk_empenho);
CREATE INDEX idx_comp_nlp ON dw_smdhc.d_compromisso_pagar (ano_nlp, nr_nlp);
CREATE INDEX idx_comp_vencimento ON dw_smdhc.d_compromisso_pagar (data_vencimento);

CREATE TABLE dw_smdhc.d_cartao_despesa (
                                           sk_cartao_despesa BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                                           nk_cartao VARCHAR(180) NOT NULL UNIQUE,
                                           num_cartao_mascarado VARCHAR(40),
                                           ultimos_quatro_cartao CHAR(4),
                                           cpf_portador_mascarado VARCHAR(20),
                                           hash_cpf_portador dw_smdhc.hash_sha512,
                                           nome_portador VARCHAR(255),
                                           cod_convenio VARCHAR(40),
                                           nome_convenio VARCHAR(255),
                                           cod_centro_custo VARCHAR(60),
                                           nome_centro_custo VARCHAR(255),
                                           cod_unidade_faturamento VARCHAR(40),
                                           nome_unidade_faturamento VARCHAR(255),
                                           num_unidade_faturamento VARCHAR(100),
                                           cod_orgao VARCHAR(20),
                                           nome_orgao VARCHAR(255),
                                           cnpj_estabelecimento VARCHAR(14),
                                           nome_estabelecimento VARCHAR(255),
                                           id_carga_primeira BIGINT,
                                           id_carga_ultima BIGINT,
                                           criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                           atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                           CONSTRAINT fk_cartao_carga_primeira FOREIGN KEY (id_carga_primeira)
                                               REFERENCES dw_smdhc.controle_carga (id_carga),
                                           CONSTRAINT fk_cartao_carga_ultima FOREIGN KEY (id_carga_ultima)
                                               REFERENCES dw_smdhc.controle_carga (id_carga),
                                           CONSTRAINT chk_cartao_ultimos4
                                               CHECK (ultimos_quatro_cartao IS NULL OR ultimos_quatro_cartao ~ '^[0-9xX*]{4}$'),
                                           CONSTRAINT chk_cartao_cnpj_estab
                                               CHECK (cnpj_estabelecimento IS NULL OR cnpj_estabelecimento ~ '^[0-9]{14}$')
);

CREATE INDEX idx_cartao_orgao ON dw_smdhc.d_cartao_despesa (cod_orgao);
CREATE INDEX idx_cartao_portador ON dw_smdhc.d_cartao_despesa (nome_portador);

-- ============================================================================
-- PROJETO : DW SMDHC - Execucao Orcamentaria, Contratos, SOF e API-SOF v4
-- SGBD    : PostgreSQL 17+ / Supabase
-- VERSAO  : 5.1.0 (PARTE 2 DE 3 - Secoes 5 a 9)
-- DATA    : 2026-11-03
-- ============================================================================

-- ==========================================================================
-- 5. FATOS DE DOTACAO (CSV SOF DETALHADO E API-SOF AGREGADO) E RESERVAS
-- ==========================================================================

-- Grao: uma dotacao detalhada do CSV/Relatorio SOF (PAINEL_DOTACOES).
CREATE TABLE dw_smdhc.f_dotacao_sof_snapshot (
                                                 sk_fato_dotacao_sof BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                                 sk_dotacao BIGINT NOT NULL,
                                                 id_carga BIGINT NOT NULL,
                                                 id_requisicao BIGINT NOT NULL,
                                                 cod_origem_dado VARCHAR(20) NOT NULL DEFAULT 'PAINEL',
                                                 ano_exercicio INT NOT NULL,
                                                 ano_execucao INT NOT NULL,
                                                 mes_referencia SMALLINT NOT NULL,
                                                 data_competencia DATE NOT NULL,
                                                 data_inicial DATE NOT NULL DEFAULT CURRENT_DATE,
                                                 data_final DATE NOT NULL DEFAULT CURRENT_DATE,
                                                 data_extracao_fonte DATE NOT NULL DEFAULT CURRENT_DATE,
                                                 extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                                 hash_registro dw_smdhc.hash_sha512 NOT NULL,

                                                 sk_coordenacao INT NOT NULL DEFAULT -1,
                                                 sk_politica INT NOT NULL DEFAULT -1,

                                                 vl_orcado_ano dw_smdhc.valor_monetario,
                                                 vl_suplementado dw_smdhc.valor_monetario,
                                                 vl_credito_especial dw_smdhc.valor_monetario,
                                                 vl_credito_extraordinario dw_smdhc.valor_monetario,
                                                 vl_reduzido dw_smdhc.valor_monetario,
                                                 vl_suplementado_liquido dw_smdhc.valor_monetario,
                                                 vl_suplementado_em_tramitacao dw_smdhc.valor_monetario,
                                                 vl_reduzido_em_tramitacao dw_smdhc.valor_monetario,
                                                 vl_orcado_atualizado dw_smdhc.valor_monetario,
                                                 vl_congelado dw_smdhc.valor_monetario,
                                                 vl_bloqueado_decreto dw_smdhc.valor_monetario,
                                                 vl_descongelado dw_smdhc.valor_monetario,
                                                 vl_congelado_liquido dw_smdhc.valor_monetario,
                                                 vl_disponivel dw_smdhc.valor_monetario,
                                                 vl_saldo_reserva_dotacao dw_smdhc.valor_monetario,
                                                 vl_reservado_liquido dw_smdhc.valor_monetario,
                                                 vl_saldo_reservado dw_smdhc.valor_monetario,
                                                 vl_total_empenhado_bruto dw_smdhc.valor_monetario,
                                                 vl_total_cancelado_empenho dw_smdhc.valor_monetario,
                                                 vl_empenhado_liquido dw_smdhc.valor_monetario,
                                                 vl_saldo_empenhado dw_smdhc.valor_monetario,
                                                 vl_liquidado dw_smdhc.valor_monetario,
                                                 vl_pago_exercicio dw_smdhc.valor_monetario,
                                                 vl_saldo_dotacao dw_smdhc.valor_monetario,

                                                 CONSTRAINT fk_fds_dotacao FOREIGN KEY (sk_dotacao)
                                                     REFERENCES dw_smdhc.d_dotacao (sk_dotacao),
                                                 CONSTRAINT fk_fds_dotacao_ano FOREIGN KEY (sk_dotacao, ano_exercicio)
                                                     REFERENCES dw_smdhc.d_dotacao (sk_dotacao, ano_exercicio),
                                                 CONSTRAINT fk_fds_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                     REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                                 CONSTRAINT fk_fds_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                     REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                                 CONSTRAINT fk_fds_competencia FOREIGN KEY (data_competencia)
                                                     REFERENCES dw_smdhc.d_tempo (data),
                                                 CONSTRAINT fk_fds_coordenacao FOREIGN KEY (sk_coordenacao)
                                                     REFERENCES dw_smdhc.d_coordenacao (sk_coordenacao),
                                                 CONSTRAINT fk_fds_politica FOREIGN KEY (sk_politica)
                                                     REFERENCES dw_smdhc.d_politica (sk_politica),
                                                 CONSTRAINT uq_fds_snapshot UNIQUE
                                                     (id_carga, sk_dotacao, data_inicial, data_final, data_extracao_fonte),
                                                 CONSTRAINT chk_fds_origem CHECK (cod_origem_dado IN ('PAINEL', 'SOF_API')),
                                                 CONSTRAINT chk_fds_mes CHECK (mes_referencia BETWEEN 1 AND 12),
                                                 CONSTRAINT chk_fds_janela CHECK (data_final >= data_inicial),
                                                 CONSTRAINT chk_fds_competencia
                                                     CHECK (EXTRACT(DAY FROM data_competencia) = 1
                                                         AND EXTRACT(YEAR FROM data_competencia)::INT = ano_execucao
                                                         AND EXTRACT(MONTH FROM data_competencia)::INT = mes_referencia)
);

CREATE INDEX idx_fds_dotacao
    ON dw_smdhc.f_dotacao_sof_snapshot (sk_dotacao, data_final DESC);
CREATE INDEX idx_fds_competencia
    ON dw_smdhc.f_dotacao_sof_snapshot (ano_execucao, mes_referencia);
CREATE INDEX idx_fds_politica
    ON dw_smdhc.f_dotacao_sof_snapshot (sk_politica, ano_execucao, mes_referencia);
CREATE INDEX idx_fds_coordenacao
    ON dw_smdhc.f_dotacao_sof_snapshot (sk_coordenacao, ano_execucao, mes_referencia);
CREATE INDEX idx_fds_carga ON dw_smdhc.f_dotacao_sof_snapshot (id_carga);

-- Snapshot de Reservas Orcamentarias (gestao_orcamentaria_reservas.csv)
CREATE TABLE dw_smdhc.f_reserva_snapshot (
                                             sk_fato_reserva BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                             sk_reserva BIGINT NOT NULL,
                                             id_carga BIGINT NOT NULL,
                                             id_requisicao BIGINT NOT NULL,
                                             cod_origem_dado VARCHAR(20) NOT NULL DEFAULT 'PAINEL',
                                             ano_referencia INT NOT NULL,
                                             mes_referencia SMALLINT NOT NULL,
                                             data_competencia DATE NOT NULL,
                                             extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                             hash_registro dw_smdhc.hash_sha512 NOT NULL,

                                             sk_dotacao BIGINT NOT NULL DEFAULT -1,
                                             sk_orgao INT NOT NULL DEFAULT -1,
                                             sk_unidade INT NOT NULL DEFAULT -1,
                                             sk_orgao_executor INT NOT NULL DEFAULT -1,
                                             sk_unidade_executora INT NOT NULL DEFAULT -1,
                                             sk_funcao INT NOT NULL DEFAULT -1,
                                             sk_subfuncao INT NOT NULL DEFAULT -1,
                                             sk_programa INT NOT NULL DEFAULT -1,
                                             sk_projeto_atividade INT NOT NULL DEFAULT -1,
                                             sk_natureza_despesa INT NOT NULL DEFAULT -1,
                                             sk_fonte_recurso INT NOT NULL DEFAULT -1,
                                             sk_emenda INT NOT NULL DEFAULT -1,
                                             sk_coordenacao INT NOT NULL DEFAULT -1,
                                             sk_politica INT NOT NULL DEFAULT -1,

                                             vl_reservado dw_smdhc.valor_monetario,
                                             vl_transferido_reserva dw_smdhc.valor_monetario,
                                             vl_cancelado_reserva dw_smdhc.valor_monetario,
                                             vl_empenhado dw_smdhc.valor_monetario,
                                             vl_saldo_reserva dw_smdhc.valor_monetario,

                                             CONSTRAINT fk_fres_reserva FOREIGN KEY (sk_reserva)
                                                 REFERENCES dw_smdhc.d_reserva (sk_reserva),
                                             CONSTRAINT fk_fres_reserva_ano FOREIGN KEY (sk_reserva, ano_referencia)
                                                 REFERENCES dw_smdhc.d_reserva (sk_reserva, ano_reserva),
                                             CONSTRAINT fk_fres_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                 REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                             CONSTRAINT fk_fres_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                 REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                             CONSTRAINT fk_fres_competencia FOREIGN KEY (data_competencia)
                                                 REFERENCES dw_smdhc.d_tempo (data),
                                             CONSTRAINT fk_fres_dotacao FOREIGN KEY (sk_dotacao)
                                                 REFERENCES dw_smdhc.d_dotacao (sk_dotacao),
                                             CONSTRAINT fk_fres_orgao FOREIGN KEY (sk_orgao)
                                                 REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                             CONSTRAINT fk_fres_unidade FOREIGN KEY (sk_unidade)
                                                 REFERENCES dw_smdhc.d_unidade (sk_unidade),
                                             CONSTRAINT fk_fres_orgao_exec FOREIGN KEY (sk_orgao_executor)
                                                 REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                             CONSTRAINT fk_fres_unidade_exec FOREIGN KEY (sk_unidade_executora)
                                                 REFERENCES dw_smdhc.d_unidade (sk_unidade),
                                             CONSTRAINT fk_fres_funcao FOREIGN KEY (sk_funcao)
                                                 REFERENCES dw_smdhc.d_funcao (sk_funcao),
                                             CONSTRAINT fk_fres_subfuncao FOREIGN KEY (sk_subfuncao)
                                                 REFERENCES dw_smdhc.d_subfuncao (sk_subfuncao),
                                             CONSTRAINT fk_fres_programa FOREIGN KEY (sk_programa)
                                                 REFERENCES dw_smdhc.d_programa (sk_programa),
                                             CONSTRAINT fk_fres_projeto FOREIGN KEY (sk_projeto_atividade)
                                                 REFERENCES dw_smdhc.d_projeto_atividade (sk_projeto_atividade),
                                             CONSTRAINT fk_fres_natureza FOREIGN KEY (sk_natureza_despesa)
                                                 REFERENCES dw_smdhc.d_natureza_despesa (sk_natureza_despesa),
                                             CONSTRAINT fk_fres_fonte FOREIGN KEY (sk_fonte_recurso)
                                                 REFERENCES dw_smdhc.d_fonte_recurso (sk_fonte_recurso),
                                             CONSTRAINT fk_fres_emenda FOREIGN KEY (sk_emenda)
                                                 REFERENCES dw_smdhc.d_emenda (sk_emenda),
                                             CONSTRAINT fk_fres_coordenacao FOREIGN KEY (sk_coordenacao)
                                                 REFERENCES dw_smdhc.d_coordenacao (sk_coordenacao),
                                             CONSTRAINT fk_fres_politica FOREIGN KEY (sk_politica)
                                                 REFERENCES dw_smdhc.d_politica (sk_politica),
                                             CONSTRAINT uq_fres_snapshot
                                                 UNIQUE (id_carga, sk_reserva, ano_referencia, mes_referencia),
                                             CONSTRAINT chk_fres_origem CHECK (cod_origem_dado IN ('PAINEL', 'SOF_API')),
                                             CONSTRAINT chk_fres_mes CHECK (mes_referencia BETWEEN 1 AND 12),
                                             CONSTRAINT chk_fres_competencia
                                                 CHECK (EXTRACT(DAY FROM data_competencia) = 1
                                                     AND EXTRACT(YEAR FROM data_competencia)::INT = ano_referencia
                                                     AND EXTRACT(MONTH FROM data_competencia)::INT = mes_referencia)
);

CREATE INDEX idx_fres_reserva_competencia
    ON dw_smdhc.f_reserva_snapshot (sk_reserva, ano_referencia, mes_referencia);
CREATE INDEX idx_fres_dotacao ON dw_smdhc.f_reserva_snapshot (sk_dotacao);
CREATE INDEX idx_fres_emenda ON dw_smdhc.f_reserva_snapshot (sk_emenda);
CREATE INDEX idx_fres_orgao_competencia
    ON dw_smdhc.f_reserva_snapshot (sk_orgao, ano_referencia, mes_referencia);
CREATE INDEX idx_fres_carga ON dw_smdhc.f_reserva_snapshot (id_carga);

-- Grao: resultado retornado por /despesas para o conjunto exato de filtros da requisicao.
CREATE TABLE dw_smdhc.f_despesa_sof_snapshot (
                                                 sk_fato_despesa_sof BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                                 id_carga BIGINT NOT NULL,
                                                 id_requisicao BIGINT NOT NULL,
                                                 cod_origem_dado VARCHAR(20) NOT NULL DEFAULT 'SOF_API',
                                                 ordinal_registro INT NOT NULL DEFAULT 1,
                                                 ano_dotacao INT NOT NULL,
                                                 mes_dotacao SMALLINT NOT NULL,
                                                 data_competencia DATE NOT NULL,
                                                 extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                                 hash_filtros dw_smdhc.hash_sha512 NOT NULL,
                                                 hash_registro dw_smdhc.hash_sha512 NOT NULL,
                                                 chave_comum_sof VARCHAR(240),

                                                 sk_empresa INT,
                                                 sk_orgao INT,
                                                 sk_unidade INT,
                                                 sk_funcao INT,
                                                 sk_subfuncao INT,
                                                 sk_programa INT,
                                                 sk_projeto_atividade INT,
                                                 sk_categoria_despesa INT,
                                                 sk_grupo_despesa INT,
                                                 sk_modalidade INT,
                                                 sk_elemento INT,
                                                 sk_fonte_recurso INT,

                                                 val_orcado_inicial dw_smdhc.valor_monetario,
                                                 val_suplementado dw_smdhc.valor_monetario,
                                                 val_reduzido dw_smdhc.valor_monetario,
                                                 val_orcado_atualizado dw_smdhc.valor_monetario,
                                                 val_congelado dw_smdhc.valor_monetario,
                                                 val_descongelado dw_smdhc.valor_monetario,
                                                 val_disponivel dw_smdhc.valor_monetario,
                                                 val_reservado dw_smdhc.valor_monetario,
                                                 val_cancelado_reserva dw_smdhc.valor_monetario,
                                                 val_reservado_liquido dw_smdhc.valor_monetario,
                                                 val_empenhado dw_smdhc.valor_monetario,
                                                 val_anulado_empenho dw_smdhc.valor_monetario,
                                                 val_empenhado_liquido dw_smdhc.valor_monetario,
                                                 val_liquidado dw_smdhc.valor_monetario,
                                                 val_pago_exercicio dw_smdhc.valor_monetario,
                                                 val_pago_restos dw_smdhc.valor_monetario,

                                                 CONSTRAINT fk_fso_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                     REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                                 CONSTRAINT fk_fso_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                     REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                                 CONSTRAINT fk_fso_competencia FOREIGN KEY (data_competencia)
                                                     REFERENCES dw_smdhc.d_tempo (data),
                                                 CONSTRAINT fk_fso_empresa FOREIGN KEY (sk_empresa)
                                                     REFERENCES dw_smdhc.d_empresa (sk_empresa),
                                                 CONSTRAINT fk_fso_orgao FOREIGN KEY (sk_orgao)
                                                     REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                                 CONSTRAINT fk_fso_unidade FOREIGN KEY (sk_unidade)
                                                     REFERENCES dw_smdhc.d_unidade (sk_unidade),
                                                 CONSTRAINT fk_fso_funcao FOREIGN KEY (sk_funcao)
                                                     REFERENCES dw_smdhc.d_funcao (sk_funcao),
                                                 CONSTRAINT fk_fso_subfuncao FOREIGN KEY (sk_subfuncao)
                                                     REFERENCES dw_smdhc.d_subfuncao (sk_subfuncao),
                                                 CONSTRAINT fk_fso_programa FOREIGN KEY (sk_programa)
                                                     REFERENCES dw_smdhc.d_programa (sk_programa),
                                                 CONSTRAINT fk_fso_projeto FOREIGN KEY (sk_projeto_atividade)
                                                     REFERENCES dw_smdhc.d_projeto_atividade (sk_projeto_atividade),
                                                 CONSTRAINT fk_fso_categoria FOREIGN KEY (sk_categoria_despesa)
                                                     REFERENCES dw_smdhc.d_categoria_despesa (sk_categoria_despesa),
                                                 CONSTRAINT fk_fso_grupo FOREIGN KEY (sk_grupo_despesa)
                                                     REFERENCES dw_smdhc.d_grupo_despesa (sk_grupo_despesa),
                                                 CONSTRAINT fk_fso_modalidade FOREIGN KEY (sk_modalidade)
                                                     REFERENCES dw_smdhc.d_modalidade (sk_modalidade),
                                                 CONSTRAINT fk_fso_elemento FOREIGN KEY (sk_elemento)
                                                     REFERENCES dw_smdhc.d_elemento (sk_elemento),
                                                 CONSTRAINT fk_fso_fonte FOREIGN KEY (sk_fonte_recurso)
                                                     REFERENCES dw_smdhc.d_fonte_recurso (sk_fonte_recurso),
                                                 CONSTRAINT uq_fso_requisicao_registro UNIQUE (id_requisicao, ordinal_registro),
                                                 CONSTRAINT chk_fso_origem CHECK (cod_origem_dado = 'SOF_API'),
                                                 CONSTRAINT chk_fso_ordinal CHECK (ordinal_registro > 0),
                                                 CONSTRAINT chk_fso_mes CHECK (mes_dotacao BETWEEN 1 AND 12),
                                                 CONSTRAINT chk_fso_competencia
                                                     CHECK (EXTRACT(DAY FROM data_competencia) = 1
                                                         AND EXTRACT(YEAR FROM data_competencia)::INT = ano_dotacao
                                                         AND EXTRACT(MONTH FROM data_competencia)::INT = mes_dotacao)
);

CREATE INDEX idx_fso_competencia
    ON dw_smdhc.f_despesa_sof_snapshot (ano_dotacao, mes_dotacao);
CREATE INDEX idx_fso_filtro
    ON dw_smdhc.f_despesa_sof_snapshot (hash_filtros, extraido_em DESC);
CREATE INDEX idx_fso_chave_comum
    ON dw_smdhc.f_despesa_sof_snapshot (ano_dotacao, mes_dotacao, chave_comum_sof)
    WHERE chave_comum_sof IS NOT NULL;
CREATE INDEX idx_fso_orgao
    ON dw_smdhc.f_despesa_sof_snapshot (sk_orgao, ano_dotacao, mes_dotacao);

-- Grao: resultado retornado por /despesasCredor preservando as dimensoes filtradas na requisicao.
CREATE TABLE dw_smdhc.f_despesa_credor_sof_snapshot (
                                                        sk_fato_despesa_credor BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                                        id_carga BIGINT NOT NULL,
                                                        id_requisicao BIGINT NOT NULL,
                                                        cod_origem_dado VARCHAR(20) NOT NULL DEFAULT 'SOF_API',
                                                        ordinal_registro INT NOT NULL DEFAULT 1,
                                                        ano_exercicio INT NOT NULL,
                                                        mes_empenho SMALLINT NOT NULL,
                                                        data_competencia DATE NOT NULL,
                                                        sk_credor INT NOT NULL DEFAULT -1,
                                                        hash_filtros dw_smdhc.hash_sha512 NOT NULL,
                                                        hash_registro dw_smdhc.hash_sha512 NOT NULL,
                                                        chave_comum_sof VARCHAR(240),
                                                        extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- Dimensoes opcionais oriundas dos filtros eletivos da consulta /despesasCredor
                                                        sk_empresa INT,
                                                        sk_orgao INT,
                                                        sk_unidade INT,
                                                        sk_funcao INT,
                                                        sk_subfuncao INT,
                                                        sk_programa INT,
                                                        sk_projeto_atividade INT,
                                                        sk_categoria_despesa INT,
                                                        sk_grupo_despesa INT,
                                                        sk_modalidade INT,
                                                        sk_elemento INT,
                                                        sk_subelemento INT,
                                                        sk_item_despesa INT,
                                                        sk_fonte_recurso INT,

                                                        val_total_empenhado dw_smdhc.valor_monetario,
                                                        val_anulado_empenho dw_smdhc.valor_monetario,
                                                        val_liquidado dw_smdhc.valor_monetario,
                                                        val_liquidado_restos dw_smdhc.valor_monetario,
                                                        val_empenhado_liquido dw_smdhc.valor_monetario,
                                                        val_pago_exercicio dw_smdhc.valor_monetario,
                                                        val_pago_restos dw_smdhc.valor_monetario,

                                                        CONSTRAINT fk_fdc_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                            REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                                        CONSTRAINT fk_fdc_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                            REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                                        CONSTRAINT fk_fdc_competencia FOREIGN KEY (data_competencia)
                                                            REFERENCES dw_smdhc.d_tempo (data),
                                                        CONSTRAINT fk_fdc_credor FOREIGN KEY (sk_credor)
                                                            REFERENCES dw_smdhc.d_credor (sk_credor),
                                                        CONSTRAINT fk_fdc_empresa FOREIGN KEY (sk_empresa)
                                                            REFERENCES dw_smdhc.d_empresa (sk_empresa),
                                                        CONSTRAINT fk_fdc_orgao FOREIGN KEY (sk_orgao)
                                                            REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                                        CONSTRAINT fk_fdc_unidade FOREIGN KEY (sk_unidade)
                                                            REFERENCES dw_smdhc.d_unidade (sk_unidade),
                                                        CONSTRAINT fk_fdc_funcao FOREIGN KEY (sk_funcao)
                                                            REFERENCES dw_smdhc.d_funcao (sk_funcao),
                                                        CONSTRAINT fk_fdc_subfuncao FOREIGN KEY (sk_subfuncao)
                                                            REFERENCES dw_smdhc.d_subfuncao (sk_subfuncao),
                                                        CONSTRAINT fk_fdc_programa FOREIGN KEY (sk_programa)
                                                            REFERENCES dw_smdhc.d_programa (sk_programa),
                                                        CONSTRAINT fk_fdc_projeto FOREIGN KEY (sk_projeto_atividade)
                                                            REFERENCES dw_smdhc.d_projeto_atividade (sk_projeto_atividade),
                                                        CONSTRAINT fk_fdc_categoria FOREIGN KEY (sk_categoria_despesa)
                                                            REFERENCES dw_smdhc.d_categoria_despesa (sk_categoria_despesa),
                                                        CONSTRAINT fk_fdc_grupo FOREIGN KEY (sk_grupo_despesa)
                                                            REFERENCES dw_smdhc.d_grupo_despesa (sk_grupo_despesa),
                                                        CONSTRAINT fk_fdc_modalidade FOREIGN KEY (sk_modalidade)
                                                            REFERENCES dw_smdhc.d_modalidade (sk_modalidade),
                                                        CONSTRAINT fk_fdc_elemento FOREIGN KEY (sk_elemento)
                                                            REFERENCES dw_smdhc.d_elemento (sk_elemento),
                                                        CONSTRAINT fk_fdc_subelemento FOREIGN KEY (sk_subelemento)
                                                            REFERENCES dw_smdhc.d_subelemento (sk_subelemento),
                                                        CONSTRAINT fk_fdc_item FOREIGN KEY (sk_item_despesa)
                                                            REFERENCES dw_smdhc.d_item_despesa (sk_item_despesa),
                                                        CONSTRAINT fk_fdc_fonte FOREIGN KEY (sk_fonte_recurso)
                                                            REFERENCES dw_smdhc.d_fonte_recurso (sk_fonte_recurso),
                                                        CONSTRAINT uq_fdc_requisicao_registro UNIQUE (id_requisicao, ordinal_registro),
                                                        CONSTRAINT chk_fdc_origem CHECK (cod_origem_dado = 'SOF_API'),
                                                        CONSTRAINT chk_fdc_ordinal CHECK (ordinal_registro > 0),
                                                        CONSTRAINT chk_fdc_mes CHECK (mes_empenho BETWEEN 1 AND 12),
                                                        CONSTRAINT chk_fdc_competencia
                                                            CHECK (EXTRACT(DAY FROM data_competencia) = 1
                                                                AND EXTRACT(YEAR FROM data_competencia)::INT = ano_exercicio
                                                                AND EXTRACT(MONTH FROM data_competencia)::INT = mes_empenho)
);

CREATE INDEX idx_fdc_credor_competencia
    ON dw_smdhc.f_despesa_credor_sof_snapshot (sk_credor, ano_exercicio, mes_empenho);
CREATE INDEX idx_fdc_orgao_competencia
    ON dw_smdhc.f_despesa_credor_sof_snapshot (sk_orgao, ano_exercicio, mes_empenho);
CREATE INDEX idx_fdc_filtro
    ON dw_smdhc.f_despesa_credor_sof_snapshot (hash_filtros, extraido_em DESC);

-- ==========================================================================
-- 6. EMPENHOS, LIQUIDACOES E COMPROMISSOS A PAGAR
-- ==========================================================================

CREATE TABLE dw_smdhc.f_empenho_snapshot_mensal (
                                                    sk_fato_empenho BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                                    sk_empenho BIGINT NOT NULL,
                                                    id_carga BIGINT NOT NULL,
                                                    id_requisicao BIGINT NOT NULL,
                                                    cod_origem_dado VARCHAR(20) NOT NULL DEFAULT 'SOF_API',
                                                    ano_referencia INT NOT NULL,
                                                    mes_referencia SMALLINT NOT NULL,
                                                    data_competencia DATE NOT NULL,
                                                    extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                                    hash_registro dw_smdhc.hash_sha512 NOT NULL,

                                                    sk_dotacao BIGINT NOT NULL DEFAULT -1,
                                                    sk_credor INT NOT NULL DEFAULT -1,
                                                    sk_orgao INT NOT NULL DEFAULT -1,
                                                    sk_unidade INT NOT NULL DEFAULT -1,
                                                    sk_orgao_executor INT NOT NULL DEFAULT -1,
                                                    sk_unidade_executora INT NOT NULL DEFAULT -1,
                                                    sk_funcao INT NOT NULL DEFAULT -1,
                                                    sk_subfuncao INT NOT NULL DEFAULT -1,
                                                    sk_programa INT NOT NULL DEFAULT -1,
                                                    sk_projeto_atividade INT NOT NULL DEFAULT -1,
                                                    sk_natureza_despesa INT NOT NULL DEFAULT -1,
                                                    sk_fonte_recurso INT NOT NULL DEFAULT -1,
                                                    sk_fonte_recurso_exec INT NOT NULL DEFAULT -1,
                                                    sk_emenda INT NOT NULL DEFAULT -1,
                                                    sk_coordenacao INT NOT NULL DEFAULT -1,
                                                    sk_politica INT NOT NULL DEFAULT -1,
                                                    nk_dotacao_origem VARCHAR(240),

                                                    val_total_empenhado dw_smdhc.valor_monetario,
                                                    val_anulado_empenho dw_smdhc.valor_monetario,
                                                    val_empenhado_liquido dw_smdhc.valor_monetario,
                                                    val_liquidado dw_smdhc.valor_monetario,
                                                    val_liquidado_restos dw_smdhc.valor_monetario,
                                                    val_pago_exercicio dw_smdhc.valor_monetario,
                                                    val_pago_restos dw_smdhc.valor_monetario,
                                                    val_a_liquidar dw_smdhc.valor_monetario,
                                                    val_a_pagar dw_smdhc.valor_monetario,

                                                    CONSTRAINT fk_fem_empenho FOREIGN KEY (sk_empenho)
                                                        REFERENCES dw_smdhc.d_empenho (sk_empenho),
                                                    CONSTRAINT fk_fem_empenho_ano FOREIGN KEY (sk_empenho, ano_referencia)
                                                        REFERENCES dw_smdhc.d_empenho (sk_empenho, ano_empenho),
                                                    CONSTRAINT fk_fem_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                        REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                                    CONSTRAINT fk_fem_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                        REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                                    CONSTRAINT fk_fem_competencia FOREIGN KEY (data_competencia)
                                                        REFERENCES dw_smdhc.d_tempo (data),
                                                    CONSTRAINT fk_fem_dotacao FOREIGN KEY (sk_dotacao)
                                                        REFERENCES dw_smdhc.d_dotacao (sk_dotacao),
                                                    CONSTRAINT fk_fem_credor FOREIGN KEY (sk_credor)
                                                        REFERENCES dw_smdhc.d_credor (sk_credor),
                                                    CONSTRAINT fk_fem_orgao FOREIGN KEY (sk_orgao)
                                                        REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                                    CONSTRAINT fk_fem_unidade FOREIGN KEY (sk_unidade)
                                                        REFERENCES dw_smdhc.d_unidade (sk_unidade),
                                                    CONSTRAINT fk_fem_orgao_exec FOREIGN KEY (sk_orgao_executor)
                                                        REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                                    CONSTRAINT fk_fem_unidade_exec FOREIGN KEY (sk_unidade_executora)
                                                        REFERENCES dw_smdhc.d_unidade (sk_unidade),
                                                    CONSTRAINT fk_fem_funcao FOREIGN KEY (sk_funcao)
                                                        REFERENCES dw_smdhc.d_funcao (sk_funcao),
                                                    CONSTRAINT fk_fem_subfuncao FOREIGN KEY (sk_subfuncao)
                                                        REFERENCES dw_smdhc.d_subfuncao (sk_subfuncao),
                                                    CONSTRAINT fk_fem_programa FOREIGN KEY (sk_programa)
                                                        REFERENCES dw_smdhc.d_programa (sk_programa),
                                                    CONSTRAINT fk_fem_projeto FOREIGN KEY (sk_projeto_atividade)
                                                        REFERENCES dw_smdhc.d_projeto_atividade (sk_projeto_atividade),
                                                    CONSTRAINT fk_fem_natureza FOREIGN KEY (sk_natureza_despesa)
                                                        REFERENCES dw_smdhc.d_natureza_despesa (sk_natureza_despesa),
                                                    CONSTRAINT fk_fem_fonte FOREIGN KEY (sk_fonte_recurso)
                                                        REFERENCES dw_smdhc.d_fonte_recurso (sk_fonte_recurso),
                                                    CONSTRAINT fk_fem_fonte_exec FOREIGN KEY (sk_fonte_recurso_exec)
                                                        REFERENCES dw_smdhc.d_fonte_recurso (sk_fonte_recurso),
                                                    CONSTRAINT fk_fem_emenda FOREIGN KEY (sk_emenda)
                                                        REFERENCES dw_smdhc.d_emenda (sk_emenda),
                                                    CONSTRAINT fk_fem_coordenacao FOREIGN KEY (sk_coordenacao)
                                                        REFERENCES dw_smdhc.d_coordenacao (sk_coordenacao),
                                                    CONSTRAINT fk_fem_politica FOREIGN KEY (sk_politica)
                                                        REFERENCES dw_smdhc.d_politica (sk_politica),
                                                    CONSTRAINT uq_fem_snapshot
                                                        UNIQUE (id_carga, sk_empenho, ano_referencia, mes_referencia),
                                                    CONSTRAINT chk_fem_origem CHECK (cod_origem_dado IN ('SOF_API', 'PAINEL')),
                                                    CONSTRAINT chk_fem_mes CHECK (mes_referencia BETWEEN 1 AND 12),
                                                    CONSTRAINT chk_fem_competencia
                                                        CHECK (EXTRACT(DAY FROM data_competencia) = 1
                                                            AND EXTRACT(YEAR FROM data_competencia)::INT = ano_referencia
                                                            AND EXTRACT(MONTH FROM data_competencia)::INT = mes_referencia)
);

CREATE INDEX idx_fem_empenho_competencia
    ON dw_smdhc.f_empenho_snapshot_mensal (sk_empenho, ano_referencia, mes_referencia);
CREATE INDEX idx_fem_orgao_competencia
    ON dw_smdhc.f_empenho_snapshot_mensal (sk_orgao, ano_referencia, mes_referencia);
CREATE INDEX idx_fem_orgao_exec_competencia
    ON dw_smdhc.f_empenho_snapshot_mensal (sk_orgao_executor, ano_referencia, mes_referencia);
CREATE INDEX idx_fem_credor ON dw_smdhc.f_empenho_snapshot_mensal (sk_credor);
CREATE INDEX idx_fem_dotacao ON dw_smdhc.f_empenho_snapshot_mensal (sk_dotacao);
CREATE INDEX idx_fem_emenda ON dw_smdhc.f_empenho_snapshot_mensal (sk_emenda);
CREATE INDEX idx_fem_carga ON dw_smdhc.f_empenho_snapshot_mensal (id_carga);

-- f_liquidacao contempla o endpoint /liquidacoes e gestao_orcamentaria_liquidacoes.csv
CREATE TABLE dw_smdhc.f_liquidacao (
                                       sk_liquidacao BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                       sk_empenho BIGINT NOT NULL,
                                       sk_credor INT NOT NULL DEFAULT -1,
                                       id_carga BIGINT NOT NULL,
                                       id_requisicao BIGINT NOT NULL,
                                       cod_origem_dado VARCHAR(20) NOT NULL DEFAULT 'SOF_API',
                                       ordinal_registro INT NOT NULL DEFAULT 1,
                                       cod_liquidacao BIGINT NOT NULL,
                                       cod_idt_eph_mvto BIGINT,
                                       cod_nlp BIGINT,
                                       cod_nlp_canc BIGINT,
                                       ano_empenho INT,
                                       cod_empenho_origem BIGINT,
                                       ano_liquidacao INT NOT NULL,
                                       data_movimento DATE,
                                       data_inicio_realizacao DATE,
                                       data_fim_realizacao DATE,
                                       data_previsao_pagamento DATE,
                                       data_pagamento DATE,
                                       cod_processo_liquidacao VARCHAR(80),
                                       processo_sof BIGINT,
                                       cod_processo_ne VARCHAR(80),
                                       processo_sof_ne BIGINT,
                                       orgao_unidade_origem VARCHAR(20),
                                       orgao_unidade_executora VARCHAR(20),
                                       cod_receita_sof INT,
                                       cod_conta_despesa VARCHAR(8),
                                       cod_subelemento_despesa INT,
                                       txt_descricao_doc_liquidado TEXT,
                                       ind_b3 CHAR(1),
                                       ind_b2 CHAR(1),
                                       situacao_nlp VARCHAR(80),

                                       val_transacao dw_smdhc.valor_monetario,
                                       val_estorno_movimento dw_smdhc.valor_monetario,
                                       vl_inss dw_smdhc.valor_monetario,
                                       vl_irrf dw_smdhc.valor_monetario,
                                       vl_iss dw_smdhc.valor_monetario,
                                       vl_outros dw_smdhc.valor_monetario,
                                       vl_liquido dw_smdhc.valor_monetario,
                                       vl_liquido_canc dw_smdhc.valor_monetario,
                                       valor_bruto_canc dw_smdhc.valor_monetario,
                                       val_bruto_pagamento dw_smdhc.valor_monetario,
                                       val_desconto_pagamento dw_smdhc.valor_monetario,
                                       retencoes_json JSONB,

                                       codigo_retencao_ir INT,
                                       descricao_retencao_ir VARCHAR(150),
                                       numero_lancamento_ir BIGINT,
                                       ano_lancamento_ir INT,
                                       numero_guia_ir BIGINT,
                                       ano_guia_ir INT,
                                       codigo_motivo_isencao_ir INT,
                                       texto_motivo_isencao_ir VARCHAR(150),
                                       cod_idt_operador VARCHAR(30),
                                       atualizado_por VARCHAR(60),
                                       atualizado_na_origem_em TIMESTAMPTZ,

                                       hash_registro dw_smdhc.hash_sha512 NOT NULL,
                                       extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                       CONSTRAINT fk_liq_empenho FOREIGN KEY (sk_empenho)
                                           REFERENCES dw_smdhc.d_empenho (sk_empenho),
                                       CONSTRAINT fk_liq_credor FOREIGN KEY (sk_credor)
                                           REFERENCES dw_smdhc.d_credor (sk_credor),
                                       CONSTRAINT fk_liq_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                           REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                       CONSTRAINT fk_liq_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                           REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                       CONSTRAINT fk_liq_data FOREIGN KEY (data_movimento)
                                           REFERENCES dw_smdhc.d_tempo (data),
                                       CONSTRAINT uq_liquidacao_natural
                                           UNIQUE (id_carga, sk_empenho, ano_liquidacao, cod_liquidacao, ordinal_registro),
                                       CONSTRAINT chk_liq_origem CHECK (cod_origem_dado IN ('SOF_API', 'PAINEL')),
                                       CONSTRAINT chk_liq_ordinal CHECK (ordinal_registro > 0),
                                       CONSTRAINT chk_liq_ano_data
                                           CHECK (data_movimento IS NULL OR EXTRACT(YEAR FROM data_movimento)::INT BETWEEN 2000 AND 2100)
);

CREATE INDEX idx_liq_data ON dw_smdhc.f_liquidacao (data_movimento);
CREATE INDEX idx_liq_carga ON dw_smdhc.f_liquidacao (id_carga);
CREATE INDEX idx_liq_mvto_sof ON dw_smdhc.f_liquidacao (cod_idt_eph_mvto)
    WHERE cod_idt_eph_mvto IS NOT NULL;
CREATE INDEX idx_liq_nlp ON dw_smdhc.f_liquidacao (ano_liquidacao, cod_nlp)
    WHERE cod_nlp IS NOT NULL;

CREATE TABLE dw_smdhc.f_compromisso_pagar_snapshot (
                                                       sk_fato_compromisso BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                                       sk_compromisso BIGINT NOT NULL,
                                                       id_carga BIGINT NOT NULL,
                                                       id_requisicao BIGINT NOT NULL,
                                                       ordinal_registro INT NOT NULL DEFAULT 1,
                                                       cod_origem_dado VARCHAR(20) NOT NULL DEFAULT 'SOF_API',
                                                       val_documento dw_smdhc.valor_monetario,
                                                       val_cancelado dw_smdhc.valor_monetario,
                                                       val_pago dw_smdhc.valor_monetario,
                                                       hash_registro dw_smdhc.hash_sha512 NOT NULL,
                                                       extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                                       payload_extra JSONB,
                                                       CONSTRAINT fk_fcps_compromisso FOREIGN KEY (sk_compromisso)
                                                           REFERENCES dw_smdhc.d_compromisso_pagar (sk_compromisso),
                                                       CONSTRAINT fk_fcps_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                           REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                                       CONSTRAINT fk_fcps_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                           REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                                       CONSTRAINT uq_fcps_snapshot UNIQUE (id_carga, sk_compromisso, ordinal_registro),
                                                       CONSTRAINT chk_fcps_origem CHECK (cod_origem_dado = 'SOF_API'),
                                                       CONSTRAINT chk_fcps_ordinal CHECK (ordinal_registro > 0)
);

CREATE INDEX idx_fcps_compromisso_data
    ON dw_smdhc.f_compromisso_pagar_snapshot (sk_compromisso, extraido_em DESC);
CREATE INDEX idx_fcps_carga ON dw_smdhc.f_compromisso_pagar_snapshot (id_carga);

-- ==========================================================================
-- 7. CONTRATOS, EVENTOS, CRONOGRAMAS E RELACOES N:N
-- ==========================================================================

CREATE TABLE dw_smdhc.f_contrato_snapshot (
                                              sk_fato_contrato BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                              sk_contrato BIGINT NOT NULL,
                                              id_carga BIGINT NOT NULL,
                                              id_requisicao BIGINT NOT NULL,
                                              cod_origem_dado VARCHAR(20) NOT NULL,
                                              ordinal_registro INT NOT NULL DEFAULT 1,
                                              cod_evento_sof BIGINT,
                                              data_referencia DATE NOT NULL DEFAULT CURRENT_DATE,
                                              extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                              hash_registro dw_smdhc.hash_sha512 NOT NULL,
                                              prazo_meses INT,
                                              dias_reajuste INT,
                                              data_inicial_ultimo_reajuste DATE,
                                              valor_principal dw_smdhc.valor_monetario,
                                              valor_aditamentos dw_smdhc.valor_monetario,
                                              valor_reajustes dw_smdhc.valor_monetario,
                                              valor_anulacao dw_smdhc.valor_monetario,
                                              valor_total_empenhado dw_smdhc.valor_monetario,
                                              valor_anulado_empenho dw_smdhc.valor_monetario,
                                              valor_empenhado_liquido dw_smdhc.valor_monetario,
                                              valor_liquidado dw_smdhc.valor_monetario,
                                              valor_pago dw_smdhc.valor_monetario,
                                              valor_assinado dw_smdhc.valor_monetario,
                                              valor_anual_assinado dw_smdhc.valor_monetario,
                                              valor_anual_corrigido dw_smdhc.valor_monetario,
                                              valor_caf dw_smdhc.valor_monetario,
                                              valor_total dw_smdhc.valor_monetario,
                                              CONSTRAINT fk_fcs_contrato FOREIGN KEY (sk_contrato)
                                                  REFERENCES dw_smdhc.d_contrato (sk_contrato),
                                              CONSTRAINT fk_fcs_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                  REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                              CONSTRAINT fk_fcs_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                  REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                              CONSTRAINT fk_fcs_data FOREIGN KEY (data_referencia)
                                                  REFERENCES dw_smdhc.d_tempo (data),
                                              CONSTRAINT uq_fcs_snapshot
                                                  UNIQUE (id_carga, sk_contrato, cod_origem_dado, data_referencia, ordinal_registro),
                                              CONSTRAINT chk_fcs_ordinal CHECK (ordinal_registro > 0),
                                              CONSTRAINT chk_fcs_prazo CHECK (prazo_meses IS NULL OR prazo_meses >= 0)
);

CREATE INDEX idx_fcs_contrato_data
    ON dw_smdhc.f_contrato_snapshot (sk_contrato, data_referencia DESC, extraido_em DESC);
CREATE INDEX idx_fcs_carga ON dw_smdhc.f_contrato_snapshot (id_carga);

CREATE TABLE dw_smdhc.f_contrato_mensal (
                                            sk_contrato_mensal BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                            sk_contrato BIGINT NOT NULL,
                                            id_carga BIGINT NOT NULL,
                                            id_requisicao BIGINT NOT NULL,
                                            cod_origem_dado VARCHAR(20) NOT NULL,
                                            mes_referencia DATE NOT NULL,
                                            valor_mes dw_smdhc.valor_monetario,
                                            hash_registro dw_smdhc.hash_sha512 NOT NULL,
                                            atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                            CONSTRAINT fk_fcm_contrato FOREIGN KEY (sk_contrato)
                                                REFERENCES dw_smdhc.d_contrato (sk_contrato) ON DELETE CASCADE,
                                            CONSTRAINT fk_fcm_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                            CONSTRAINT fk_fcm_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                            CONSTRAINT fk_fcm_mes FOREIGN KEY (mes_referencia)
                                                REFERENCES dw_smdhc.d_tempo (data),
                                            CONSTRAINT uq_fcm_mes UNIQUE
                                                (id_carga, sk_contrato, cod_origem_dado, mes_referencia),
                                            CONSTRAINT chk_fcm_primeiro_dia CHECK (EXTRACT(DAY FROM mes_referencia) = 1)
);

CREATE INDEX idx_fcm_mes ON dw_smdhc.f_contrato_mensal (mes_referencia, sk_contrato);

CREATE TABLE dw_smdhc.f_contrato_evento (
                                            sk_evento BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                            sk_contrato BIGINT NOT NULL,
                                            id_carga BIGINT NOT NULL,
                                            id_requisicao BIGINT NOT NULL,
                                            cod_origem_dado VARCHAR(20) NOT NULL,
                                            nk_evento VARCHAR(200) NOT NULL,
                                            cod_evento_sof BIGINT,
                                            tipo_evento VARCHAR(40) NOT NULL,
                                            data_evento DATE,
                                            tipo_aditamento VARCHAR(80),
                                            descricao TEXT,
                                            percentual NUMERIC(12,6),
                                            valor dw_smdhc.valor_monetario,
                                            novo_valor_anual dw_smdhc.valor_monetario,
                                            novo_valor_assinado dw_smdhc.valor_monetario,
                                            reforma BOOLEAN,
                                            observacao TEXT,
                                            payload_extra JSONB,
                                            hash_registro dw_smdhc.hash_sha512 NOT NULL,
                                            extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                            CONSTRAINT fk_fce_contrato FOREIGN KEY (sk_contrato)
                                                REFERENCES dw_smdhc.d_contrato (sk_contrato) ON DELETE CASCADE,
                                            CONSTRAINT fk_fce_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                            CONSTRAINT fk_fce_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                            CONSTRAINT fk_fce_data FOREIGN KEY (data_evento)
                                                REFERENCES dw_smdhc.d_tempo (data),
                                            CONSTRAINT uq_fce_evento UNIQUE
                                                (id_carga, sk_contrato, cod_origem_dado, nk_evento),
                                            CONSTRAINT chk_fce_tipo
                                                CHECK (tipo_evento IN ('EVENTO_SOF', 'ADITAMENTO', 'REAJUSTE', 'ANULACAO', 'HISTORICO', 'OUTRO'))
);

CREATE INDEX idx_fce_contrato_data
    ON dw_smdhc.f_contrato_evento (sk_contrato, data_evento DESC);
CREATE INDEX idx_fce_codigo_sof
    ON dw_smdhc.f_contrato_evento (cod_evento_sof)
    WHERE cod_evento_sof IS NOT NULL;

CREATE TABLE dw_smdhc.f_contrato_indice_anual (
                                                  sk_contrato_indice BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                                  sk_contrato BIGINT NOT NULL,
                                                  id_carga BIGINT NOT NULL,
                                                  id_requisicao BIGINT NOT NULL,
                                                  cod_origem_dado VARCHAR(20) NOT NULL,
                                                  ano_referencia INT NOT NULL,
                                                  indice_reajuste NUMERIC(12,8),
                                                  valor_anual_base dw_smdhc.valor_monetario,
                                                  valor_anual_reajustado dw_smdhc.valor_monetario,
                                                  hash_registro dw_smdhc.hash_sha512 NOT NULL,
                                                  atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                                  CONSTRAINT fk_fcia_contrato FOREIGN KEY (sk_contrato)
                                                      REFERENCES dw_smdhc.d_contrato (sk_contrato) ON DELETE CASCADE,
                                                  CONSTRAINT fk_fcia_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                      REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                                  CONSTRAINT fk_fcia_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                      REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                                  CONSTRAINT uq_fcia_ano UNIQUE
                                                      (id_carga, sk_contrato, cod_origem_dado, ano_referencia),
                                                  CONSTRAINT chk_fcia_ano CHECK (ano_referencia BETWEEN 2000 AND 2100)
);

CREATE TABLE dw_smdhc.b_contrato_credor (
                                            sk_contrato_credor BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                            sk_contrato BIGINT NOT NULL,
                                            sk_credor INT NOT NULL,
                                            cod_origem_dado VARCHAR(20) NOT NULL,
                                            id_carga BIGINT NOT NULL,
                                            id_carga_fim BIGINT,
                                            valido_de TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                            valido_ate TIMESTAMPTZ,
                                            ativo BOOLEAN NOT NULL DEFAULT TRUE,
                                            CONSTRAINT fk_bcc_contrato FOREIGN KEY (sk_contrato)
                                                REFERENCES dw_smdhc.d_contrato (sk_contrato) ON DELETE CASCADE,
                                            CONSTRAINT fk_bcc_credor FOREIGN KEY (sk_credor)
                                                REFERENCES dw_smdhc.d_credor (sk_credor),
                                            CONSTRAINT fk_bcc_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                            CONSTRAINT fk_bcc_carga_fim FOREIGN KEY (id_carga_fim)
                                                REFERENCES dw_smdhc.controle_carga (id_carga),
                                            CONSTRAINT chk_bcc_validade CHECK (valido_ate IS NULL OR valido_ate > valido_de),
                                            CONSTRAINT chk_bcc_ativo
                                                CHECK ((ativo AND valido_ate IS NULL) OR (NOT ativo AND valido_ate IS NOT NULL)),
                                            CONSTRAINT chk_bcc_carga_fim
                                                CHECK ((ativo AND id_carga_fim IS NULL) OR (NOT ativo AND id_carga_fim IS NOT NULL))
);

CREATE UNIQUE INDEX uq_bcc_ativo
    ON dw_smdhc.b_contrato_credor (sk_contrato, sk_credor, cod_origem_dado)
    WHERE ativo;

CREATE TABLE dw_smdhc.b_contrato_dotacao (
                                             sk_contrato_dotacao BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                             sk_contrato BIGINT NOT NULL,
                                             sk_dotacao BIGINT NOT NULL,
                                             cod_origem_dado VARCHAR(20) NOT NULL,
                                             id_carga BIGINT NOT NULL,
                                             id_carga_fim BIGINT,
                                             percentual_alocacao NUMERIC(9,6),
                                             valor_alocado dw_smdhc.valor_monetario,
                                             valido_de TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                             valido_ate TIMESTAMPTZ,
                                             ativo BOOLEAN NOT NULL DEFAULT TRUE,
                                             CONSTRAINT fk_bcd_contrato FOREIGN KEY (sk_contrato)
                                                 REFERENCES dw_smdhc.d_contrato (sk_contrato) ON DELETE CASCADE,
                                             CONSTRAINT fk_bcd_dotacao FOREIGN KEY (sk_dotacao)
                                                 REFERENCES dw_smdhc.d_dotacao (sk_dotacao),
                                             CONSTRAINT fk_bcd_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                 REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                             CONSTRAINT fk_bcd_carga_fim FOREIGN KEY (id_carga_fim)
                                                 REFERENCES dw_smdhc.controle_carga (id_carga),
                                             CONSTRAINT chk_bcd_percentual
                                                 CHECK (percentual_alocacao IS NULL OR percentual_alocacao BETWEEN 0 AND 1),
                                             CONSTRAINT chk_bcd_validade CHECK (valido_ate IS NULL OR valido_ate > valido_de),
                                             CONSTRAINT chk_bcd_ativo
                                                 CHECK ((ativo AND valido_ate IS NULL) OR (NOT ativo AND valido_ate IS NOT NULL)),
                                             CONSTRAINT chk_bcd_carga_fim
                                                 CHECK ((ativo AND id_carga_fim IS NULL) OR (NOT ativo AND id_carga_fim IS NOT NULL))
);

CREATE UNIQUE INDEX uq_bcd_ativo
    ON dw_smdhc.b_contrato_dotacao (sk_contrato, sk_dotacao, cod_origem_dado)
    WHERE ativo;

CREATE TABLE dw_smdhc.b_contrato_coordenacao (
                                                 sk_contrato_coordenacao BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                                 sk_contrato BIGINT NOT NULL,
                                                 sk_coordenacao INT NOT NULL,
                                                 id_carga BIGINT NOT NULL,
                                                 id_carga_fim BIGINT,
                                                 valido_de TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                                 valido_ate TIMESTAMPTZ,
                                                 ativo BOOLEAN NOT NULL DEFAULT TRUE,
                                                 CONSTRAINT fk_bcco_contrato FOREIGN KEY (sk_contrato)
                                                     REFERENCES dw_smdhc.d_contrato (sk_contrato) ON DELETE CASCADE,
                                                 CONSTRAINT fk_bcco_coordenacao FOREIGN KEY (sk_coordenacao)
                                                     REFERENCES dw_smdhc.d_coordenacao (sk_coordenacao),
                                                 CONSTRAINT fk_bcco_carga FOREIGN KEY (id_carga)
                                                     REFERENCES dw_smdhc.controle_carga (id_carga),
                                                 CONSTRAINT fk_bcco_carga_fim FOREIGN KEY (id_carga_fim)
                                                     REFERENCES dw_smdhc.controle_carga (id_carga),
                                                 CONSTRAINT chk_bcco_validade CHECK (valido_ate IS NULL OR valido_ate > valido_de),
                                                 CONSTRAINT chk_bcco_ativo
                                                     CHECK ((ativo AND valido_ate IS NULL) OR (NOT ativo AND valido_ate IS NOT NULL)),
                                                 CONSTRAINT chk_bcco_carga_fim
                                                     CHECK ((ativo AND id_carga_fim IS NULL) OR (NOT ativo AND id_carga_fim IS NOT NULL))
);

CREATE UNIQUE INDEX uq_bcco_ativo
    ON dw_smdhc.b_contrato_coordenacao (sk_contrato, sk_coordenacao)
    WHERE ativo;

CREATE OR REPLACE FUNCTION dw_smdhc.validar_scd_credor()
    RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $$
BEGIN
    PERFORM pg_catalog.pg_advisory_xact_lock(
            pg_catalog.hashtextextended('credor|' || NEW.num_cpf_cnpj, 0));
    IF EXISTS (
        SELECT 1 FROM dw_smdhc.d_credor AS x
        WHERE x.num_cpf_cnpj = NEW.num_cpf_cnpj
          AND x.sk_credor <> COALESCE(NEW.sk_credor, -9223372036854775807)
          AND tstzrange(x.valido_de, x.valido_ate, '[)')
            && tstzrange(NEW.valido_de, NEW.valido_ate, '[)')
    ) THEN
        RAISE EXCEPTION 'Periodo SCD2 sobreposto para credor %', NEW.num_cpf_cnpj;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_credor_sem_sobreposicao
    BEFORE INSERT OR UPDATE OF num_cpf_cnpj, valido_de, valido_ate
    ON dw_smdhc.d_credor FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_scd_credor();

CREATE OR REPLACE FUNCTION dw_smdhc.validar_scd_dotacao()
    RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $$
BEGIN
    PERFORM pg_catalog.pg_advisory_xact_lock(
            pg_catalog.hashtextextended('dotacao|' || NEW.ano_exercicio || '|' || NEW.nk_dotacao, 0));
    IF EXISTS (
        SELECT 1 FROM dw_smdhc.d_dotacao AS x
        WHERE x.ano_exercicio = NEW.ano_exercicio
          AND x.nk_dotacao = NEW.nk_dotacao
          AND x.sk_dotacao <> COALESCE(NEW.sk_dotacao, -9223372036854775807)
          AND tstzrange(x.valido_de, x.valido_ate, '[)')
            && tstzrange(NEW.valido_de, NEW.valido_ate, '[)')
    ) THEN
        RAISE EXCEPTION 'Periodo SCD2 sobreposto para dotacao %/%',
            NEW.ano_exercicio, NEW.nk_dotacao;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_dotacao_sem_sobreposicao
    BEFORE INSERT OR UPDATE OF ano_exercicio, nk_dotacao, valido_de, valido_ate
    ON dw_smdhc.d_dotacao FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_scd_dotacao();

CREATE OR REPLACE FUNCTION dw_smdhc.validar_intervalo_ponte()
    RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $$
DECLARE
    v_conflito BOOLEAN := FALSE;
    v_lock TEXT;
BEGIN
    CASE TG_TABLE_NAME
        WHEN 'b_dotacao_coordenacao' THEN
            v_lock := concat(TG_TABLE_NAME, '|', NEW.sk_dotacao, '|', NEW.sk_coordenacao);
            PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(v_lock, 0));
            SELECT EXISTS (
                SELECT 1 FROM dw_smdhc.b_dotacao_coordenacao x
                WHERE x.sk_dotacao = NEW.sk_dotacao
                  AND x.sk_coordenacao = NEW.sk_coordenacao
                  AND x.sk_dotacao_coordenacao <> COALESCE(NEW.sk_dotacao_coordenacao, -1)
                  AND tstzrange(x.valido_de, x.valido_ate, '[)')
                    && tstzrange(NEW.valido_de, NEW.valido_ate, '[)'))
            INTO v_conflito;
        WHEN 'b_dotacao_politica' THEN
            v_lock := concat(TG_TABLE_NAME, '|', NEW.sk_dotacao, '|', NEW.sk_politica);
            PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(v_lock, 0));
            SELECT EXISTS (
                SELECT 1 FROM dw_smdhc.b_dotacao_politica x
                WHERE x.sk_dotacao = NEW.sk_dotacao
                  AND x.sk_politica = NEW.sk_politica
                  AND x.sk_dotacao_politica <> COALESCE(NEW.sk_dotacao_politica, -1)
                  AND tstzrange(x.valido_de, x.valido_ate, '[)')
                    && tstzrange(NEW.valido_de, NEW.valido_ate, '[)'))
            INTO v_conflito;
        WHEN 'b_contrato_credor' THEN
            v_lock := concat(TG_TABLE_NAME, '|', NEW.sk_contrato, '|', NEW.sk_credor,
                             '|', NEW.cod_origem_dado);
            PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(v_lock, 0));
            SELECT EXISTS (
                SELECT 1 FROM dw_smdhc.b_contrato_credor x
                WHERE x.sk_contrato = NEW.sk_contrato
                  AND x.sk_credor = NEW.sk_credor
                  AND x.cod_origem_dado = NEW.cod_origem_dado
                  AND x.sk_contrato_credor <> COALESCE(NEW.sk_contrato_credor, -1)
                  AND tstzrange(x.valido_de, x.valido_ate, '[)')
                    && tstzrange(NEW.valido_de, NEW.valido_ate, '[)'))
            INTO v_conflito;
        WHEN 'b_contrato_dotacao' THEN
            v_lock := concat(TG_TABLE_NAME, '|', NEW.sk_contrato, '|', NEW.sk_dotacao,
                             '|', NEW.cod_origem_dado);
            PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(v_lock, 0));
            SELECT EXISTS (
                SELECT 1 FROM dw_smdhc.b_contrato_dotacao x
                WHERE x.sk_contrato = NEW.sk_contrato
                  AND x.sk_dotacao = NEW.sk_dotacao
                  AND x.cod_origem_dado = NEW.cod_origem_dado
                  AND x.sk_contrato_dotacao <> COALESCE(NEW.sk_contrato_dotacao, -1)
                  AND tstzrange(x.valido_de, x.valido_ate, '[)')
                    && tstzrange(NEW.valido_de, NEW.valido_ate, '[)'))
            INTO v_conflito;
        WHEN 'b_contrato_coordenacao' THEN
            v_lock := concat(TG_TABLE_NAME, '|', NEW.sk_contrato, '|', NEW.sk_coordenacao);
            PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(v_lock, 0));
            SELECT EXISTS (
                SELECT 1 FROM dw_smdhc.b_contrato_coordenacao x
                WHERE x.sk_contrato = NEW.sk_contrato
                  AND x.sk_coordenacao = NEW.sk_coordenacao
                  AND x.sk_contrato_coordenacao <> COALESCE(NEW.sk_contrato_coordenacao, -1)
                  AND tstzrange(x.valido_de, x.valido_ate, '[)')
                    && tstzrange(NEW.valido_de, NEW.valido_ate, '[)'))
            INTO v_conflito;
        ELSE
            RAISE EXCEPTION 'Ponte temporal nao suportada: %', TG_TABLE_NAME;
        END CASE;

    IF v_conflito THEN
        RAISE EXCEPTION 'Periodo sobreposto em % para chave %', TG_TABLE_NAME, v_lock;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_bdc_sem_sobreposicao BEFORE INSERT OR UPDATE
    ON dw_smdhc.b_dotacao_coordenacao FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_intervalo_ponte();
CREATE TRIGGER trg_bdp_sem_sobreposicao BEFORE INSERT OR UPDATE
    ON dw_smdhc.b_dotacao_politica FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_intervalo_ponte();
CREATE TRIGGER trg_bcc_sem_sobreposicao BEFORE INSERT OR UPDATE
    ON dw_smdhc.b_contrato_credor FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_intervalo_ponte();
CREATE TRIGGER trg_bcd_sem_sobreposicao BEFORE INSERT OR UPDATE
    ON dw_smdhc.b_contrato_dotacao FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_intervalo_ponte();
CREATE TRIGGER trg_bcco_sem_sobreposicao BEFORE INSERT OR UPDATE
    ON dw_smdhc.b_contrato_coordenacao FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_intervalo_ponte();

-- ==========================================================================
-- 8. RECEITA, CARTAO DE DESPESA E PAINEL CONSOLIDADO DE EXECUCAO SOF
-- ==========================================================================

CREATE TABLE dw_smdhc.f_movimento_receita_snapshot (
                                                       sk_movimento_receita BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                                       id_carga BIGINT NOT NULL,
                                                       id_requisicao BIGINT NOT NULL,
                                                       cod_origem_dado VARCHAR(20) NOT NULL DEFAULT 'SOF_API',
                                                       ordinal_registro INT NOT NULL DEFAULT 1,
                                                       ano_exercicio INT NOT NULL,
                                                       mes_ate_movimento SMALLINT,
                                                       data_competencia DATE,
                                                       sk_empresa INT NOT NULL DEFAULT -1,
                                                       sk_conta_receita INT NOT NULL DEFAULT -1,
                                                       cod_movimento_receita VARCHAR(30) NOT NULL,
                                                       desc_movimento_receita VARCHAR(255),
                                                       val_orcado_inicial dw_smdhc.valor_monetario,
                                                       val_realizado dw_smdhc.valor_monetario,
                                                       hash_registro dw_smdhc.hash_sha512 NOT NULL,
                                                       extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                                       CONSTRAINT fk_fmr_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                           REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                                       CONSTRAINT fk_fmr_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                           REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                                       CONSTRAINT fk_fmr_empresa FOREIGN KEY (sk_empresa)
                                                           REFERENCES dw_smdhc.d_empresa (sk_empresa),
                                                       CONSTRAINT fk_fmr_conta FOREIGN KEY (sk_conta_receita)
                                                           REFERENCES dw_smdhc.d_conta_receita (sk_conta_receita),
                                                       CONSTRAINT fk_fmr_competencia FOREIGN KEY (data_competencia)
                                                           REFERENCES dw_smdhc.d_tempo (data),
                                                       CONSTRAINT uq_fmr_requisicao_registro UNIQUE (id_requisicao, ordinal_registro),
                                                       CONSTRAINT chk_fmr_origem CHECK (cod_origem_dado = 'SOF_API'),
                                                       CONSTRAINT chk_fmr_mes CHECK (mes_ate_movimento IS NULL OR mes_ate_movimento BETWEEN 1 AND 12),
                                                       CONSTRAINT chk_fmr_competencia
                                                           CHECK ((data_competencia IS NULL AND mes_ate_movimento IS NULL)
                                                               OR (data_competencia IS NOT NULL AND mes_ate_movimento IS NOT NULL
                                                                   AND EXTRACT(DAY FROM data_competencia) = 1
                                                                   AND EXTRACT(YEAR FROM data_competencia)::INT = ano_exercicio
                                                                   AND EXTRACT(MONTH FROM data_competencia)::INT = mes_ate_movimento))
);

CREATE INDEX idx_fmr_competencia
    ON dw_smdhc.f_movimento_receita_snapshot (ano_exercicio, mes_ate_movimento);

CREATE TABLE dw_smdhc.f_movimento_cartao (
                                             sk_movimento_cartao BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                             sk_cartao_despesa BIGINT NOT NULL DEFAULT -1,
                                             sk_orgao INT NOT NULL DEFAULT -1,
                                             id_carga BIGINT NOT NULL,
                                             id_requisicao BIGINT NOT NULL,
                                             cod_origem_dado VARCHAR(20) NOT NULL DEFAULT 'SOF_API',
                                             nk_movimento VARCHAR(240) NOT NULL,
                                             data_transacao DATE NOT NULL,
                                             tipo_transacao VARCHAR(40),
                                             nome_portador VARCHAR(255),
                                             cpf_portador_mascarado VARCHAR(20),
                                             hash_cpf_portador dw_smdhc.hash_sha512,
                                             num_cartao_mascarado VARCHAR(40),
                                             cod_convenio VARCHAR(40),
                                             nome_convenio VARCHAR(255),
                                             cod_centro_custo VARCHAR(60),
                                             nome_centro_custo VARCHAR(255),
                                             cod_unidade_faturamento VARCHAR(40),
                                             nome_unidade_faturamento VARCHAR(255),
                                             cnpj_estabelecimento VARCHAR(14),
                                             nome_estabelecimento VARCHAR(255),
                                             moeda VARCHAR(10),
                                             valor_transacao dw_smdhc.valor_monetario,
                                             hash_registro dw_smdhc.hash_sha512 NOT NULL,
                                             extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                             CONSTRAINT fk_fmc_cartao FOREIGN KEY (sk_cartao_despesa)
                                                 REFERENCES dw_smdhc.d_cartao_despesa (sk_cartao_despesa),
                                             CONSTRAINT fk_fmc_orgao FOREIGN KEY (sk_orgao)
                                                 REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                             CONSTRAINT fk_fmc_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                 REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                             CONSTRAINT fk_fmc_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                 REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                             CONSTRAINT fk_fmc_data FOREIGN KEY (data_transacao)
                                                 REFERENCES dw_smdhc.d_tempo (data),
                                             CONSTRAINT uq_fmc_movimento UNIQUE (id_carga, nk_movimento),
                                             CONSTRAINT chk_fmc_origem CHECK (cod_origem_dado = 'SOF_API'),
                                             CONSTRAINT chk_fmc_cnpj
                                                 CHECK (cnpj_estabelecimento IS NULL OR cnpj_estabelecimento ~ '^[0-9]{14}$')
);

CREATE INDEX idx_fmc_data ON dw_smdhc.f_movimento_cartao (data_transacao);
CREATE INDEX idx_fmc_estabelecimento ON dw_smdhc.f_movimento_cartao (cnpj_estabelecimento);
CREATE INDEX idx_fmc_orgao ON dw_smdhc.f_movimento_cartao (sk_orgao, data_transacao DESC);

-- Contempla o Relatorio de Execucao Orcamentaria SMDHC (Orgao, Coordenacao, Politica/Tematica, PA e Detalhe)
CREATE TABLE dw_smdhc.f_execucao_painel_snapshot (
                                                     sk_execucao_painel BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                                     id_carga BIGINT NOT NULL,
                                                     id_requisicao BIGINT NOT NULL,
                                                     cod_origem_dado VARCHAR(20) NOT NULL DEFAULT 'PAINEL',
                                                     nk_linha VARCHAR(240) NOT NULL,
                                                     ano_referencia INT NOT NULL,
                                                     data_referencia DATE NOT NULL,
                                                     extraido_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                                     hash_registro dw_smdhc.hash_sha512 NOT NULL,
                                                     sk_orgao INT NOT NULL DEFAULT -1,
                                                     sk_coordenacao INT NOT NULL DEFAULT -1,
                                                     sk_politica INT NOT NULL DEFAULT -1,
                                                     sk_programa INT NOT NULL DEFAULT -1,
                                                     sk_projeto_atividade INT NOT NULL DEFAULT -1,
                                                     sk_natureza_despesa INT NOT NULL DEFAULT -1,
                                                     sk_fonte_recurso INT NOT NULL DEFAULT -1,
                                                     pa VARCHAR(40),
                                                     pa_nome VARCHAR(255),
                                                     detalhe TEXT,
                                                     coordenacao_nome_origem VARCHAR(255),
                                                     politica_nome_origem VARCHAR(255),
                                                     programa_nome_origem VARCHAR(255),
                                                     rubrica_nome_origem VARCHAR(255),
                                                     fonte_nome_origem VARCHAR(255),
                                                     tipo_pa VARCHAR(40),
                                                     vinculacao_pmsp VARCHAR(160),
                                                     orgao_sigla_origem VARCHAR(30),
                                                     orgao_nome_origem VARCHAR(255),
                                                     vl_inicial dw_smdhc.valor_monetario,
                                                     vl_atualizado dw_smdhc.valor_monetario,
                                                     vl_congelado dw_smdhc.valor_monetario,
                                                     vl_descongelado dw_smdhc.valor_monetario,
                                                     vl_empenhado dw_smdhc.valor_monetario,
                                                     vl_liquidado dw_smdhc.valor_monetario,
                                                     vl_pago dw_smdhc.valor_monetario,
                                                     vl_saldo dw_smdhc.valor_monetario,
                                                     CONSTRAINT fk_fep_carga_origem FOREIGN KEY (id_carga, cod_origem_dado)
                                                         REFERENCES dw_smdhc.controle_carga (id_carga, cod_origem_dado),
                                                     CONSTRAINT fk_fep_requisicao_carga FOREIGN KEY (id_requisicao, id_carga)
                                                         REFERENCES dw_smdhc.etl_requisicao (id_requisicao, id_carga),
                                                     CONSTRAINT fk_fep_data FOREIGN KEY (data_referencia)
                                                         REFERENCES dw_smdhc.d_tempo (data),
                                                     CONSTRAINT fk_fep_orgao FOREIGN KEY (sk_orgao)
                                                         REFERENCES dw_smdhc.d_orgao (sk_orgao),
                                                     CONSTRAINT fk_fep_coordenacao FOREIGN KEY (sk_coordenacao)
                                                         REFERENCES dw_smdhc.d_coordenacao (sk_coordenacao),
                                                     CONSTRAINT fk_fep_politica FOREIGN KEY (sk_politica)
                                                         REFERENCES dw_smdhc.d_politica (sk_politica),
                                                     CONSTRAINT fk_fep_programa FOREIGN KEY (sk_programa)
                                                         REFERENCES dw_smdhc.d_programa (sk_programa),
                                                     CONSTRAINT fk_fep_projeto FOREIGN KEY (sk_projeto_atividade)
                                                         REFERENCES dw_smdhc.d_projeto_atividade (sk_projeto_atividade),
                                                     CONSTRAINT fk_fep_natureza FOREIGN KEY (sk_natureza_despesa)
                                                         REFERENCES dw_smdhc.d_natureza_despesa (sk_natureza_despesa),
                                                     CONSTRAINT fk_fep_fonte FOREIGN KEY (sk_fonte_recurso)
                                                         REFERENCES dw_smdhc.d_fonte_recurso (sk_fonte_recurso),
                                                     CONSTRAINT uq_fep_snapshot UNIQUE (id_carga, ano_referencia, nk_linha),
                                                     CONSTRAINT chk_fep_origem CHECK (cod_origem_dado = 'PAINEL'),
                                                     CONSTRAINT chk_fep_ano_data
                                                         CHECK (EXTRACT(YEAR FROM data_referencia)::INT = ano_referencia)
);

CREATE INDEX idx_fep_linha_data
    ON dw_smdhc.f_execucao_painel_snapshot (ano_referencia, nk_linha, extraido_em DESC);
CREATE INDEX idx_fep_orgao
    ON dw_smdhc.f_execucao_painel_snapshot (sk_orgao, ano_referencia);
CREATE INDEX idx_fep_politica
    ON dw_smdhc.f_execucao_painel_snapshot (sk_politica, ano_referencia);
CREATE INDEX idx_fep_coordenacao
    ON dw_smdhc.f_execucao_painel_snapshot (sk_coordenacao, ano_referencia);

CREATE OR REPLACE FUNCTION dw_smdhc.qtd_fatos_requisicao(p_id_requisicao BIGINT)
    RETURNS BIGINT LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path = '' AS $$
DECLARE
    v_total BIGINT;
BEGIN
    SELECT
        (SELECT COUNT(*) FROM dw_smdhc.f_dotacao_sof_snapshot WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_reserva_snapshot WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_despesa_sof_snapshot WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_despesa_credor_sof_snapshot WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_empenho_snapshot_mensal WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_liquidacao WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_compromisso_pagar_snapshot WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_contrato_snapshot WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_contrato_mensal WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_contrato_evento WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_contrato_indice_anual WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_movimento_receita_snapshot WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_movimento_cartao WHERE id_requisicao = p_id_requisicao)
            + (SELECT COUNT(*) FROM dw_smdhc.f_execucao_painel_snapshot WHERE id_requisicao = p_id_requisicao)
    INTO v_total;

    RETURN COALESCE(v_total, 0);
END;
$$;

CREATE OR REPLACE FUNCTION dw_smdhc.sk_pertence_ao_ano(
    p_tabela REGCLASS, p_coluna TEXT, p_sk BIGINT, p_ano INT)
    RETURNS BOOLEAN LANGUAGE plpgsql STABLE SECURITY INVOKER SET search_path = '' AS $$
DECLARE
    v_resultado BOOLEAN;
BEGIN
    IF p_sk IS NULL OR p_sk = -1 THEN
        RETURN TRUE;
    END IF;
    EXECUTE format(
            'SELECT EXISTS (SELECT 1 FROM %s WHERE %I = $1 AND ano_exercicio = $2)',
            p_tabela, p_coluna)
        INTO v_resultado USING p_sk, p_ano;
    RETURN COALESCE(v_resultado, FALSE);
END;
$$;

CREATE OR REPLACE FUNCTION dw_smdhc.validar_ano_referencias()
    RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $$
DECLARE
    v_ok BOOLEAN := TRUE;
BEGIN
    CASE TG_TABLE_NAME
        WHEN 'd_orgao' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_empresa', 'sk_empresa',
                                                NEW.sk_empresa, NEW.ano_exercicio);
        WHEN 'd_unidade' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao',
                                                NEW.sk_orgao, NEW.ano_exercicio);
        WHEN 'd_grupo_despesa' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_categoria_despesa', 'sk_categoria_despesa',
                                                NEW.sk_categoria_despesa, NEW.ano_exercicio);
        WHEN 'd_modalidade' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_grupo_despesa', 'sk_grupo_despesa',
                                                NEW.sk_grupo_despesa, NEW.ano_exercicio);
        WHEN 'd_elemento' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_modalidade', 'sk_modalidade',
                                                NEW.sk_modalidade, NEW.ano_exercicio);
        WHEN 'd_subelemento' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_elemento', 'sk_elemento',
                                                NEW.sk_elemento, NEW.ano_exercicio);
        WHEN 'd_item_despesa' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_subelemento', 'sk_subelemento',
                                                NEW.sk_subelemento, NEW.ano_exercicio);
        WHEN 'd_natureza_despesa' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_categoria_despesa', 'sk_categoria_despesa', NEW.sk_categoria_despesa, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_grupo_despesa', 'sk_grupo_despesa', NEW.sk_grupo_despesa, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_modalidade', 'sk_modalidade', NEW.sk_modalidade, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_elemento', 'sk_elemento', NEW.sk_elemento, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_subelemento', 'sk_subelemento', NEW.sk_subelemento, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_item_despesa', 'sk_item_despesa', NEW.sk_item_despesa, NEW.ano_exercicio);
        WHEN 'd_dotacao' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_empresa', 'sk_empresa', NEW.sk_empresa, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao', NEW.sk_orgao, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_unidade', 'sk_unidade', NEW.sk_unidade, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_funcao', 'sk_funcao', NEW.sk_funcao, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_subfuncao', 'sk_subfuncao', NEW.sk_subfuncao, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_programa', 'sk_programa', NEW.sk_programa, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_projeto_atividade', 'sk_projeto_atividade', NEW.sk_projeto_atividade, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_natureza_despesa', 'sk_natureza_despesa', NEW.sk_natureza_despesa, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_fonte_recurso', 'sk_fonte_recurso', NEW.sk_fonte_recurso, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_tipo_credito_orcamentario', 'sk_tipo_credito_orc', NEW.sk_tipo_credito_orc, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_emenda', 'sk_emenda', NEW.sk_emenda, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao', NEW.sk_orgao_origem, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_unidade', 'sk_unidade', NEW.sk_unidade_origem, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_funcao', 'sk_funcao', NEW.sk_funcao_origem, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_subfuncao', 'sk_subfuncao', NEW.sk_subfuncao_origem, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_programa', 'sk_programa', NEW.sk_programa_origem, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_projeto_atividade', 'sk_projeto_atividade', NEW.sk_projeto_atividade_origem, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_natureza_despesa', 'sk_natureza_despesa', NEW.sk_natureza_despesa_origem, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_fonte_recurso', 'sk_fonte_recurso', NEW.sk_fonte_recurso_origem, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_tipo_credito_orcamentario', 'sk_tipo_credito_orc', NEW.sk_tipo_credito_orc_origem, NEW.ano_exercicio);
        WHEN 'd_empenho' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_empresa', 'sk_empresa',
                                                NEW.sk_empresa, NEW.ano_empenho);
        WHEN 'd_contrato' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_empresa', 'sk_empresa',
                                                NEW.sk_empresa, NEW.ano_contrato)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao',
                                                NEW.sk_orgao, NEW.ano_contrato);
        WHEN 'd_compromisso_pagar' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_empresa', 'sk_empresa', NEW.sk_empresa, NEW.ano_empenho)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao', NEW.sk_orgao, NEW.ano_empenho)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_unidade', 'sk_unidade', NEW.sk_unidade, NEW.ano_empenho);
        WHEN 'f_reserva_snapshot' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_dotacao', 'sk_dotacao', NEW.sk_dotacao, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao', NEW.sk_orgao, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_unidade', 'sk_unidade', NEW.sk_unidade, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao', NEW.sk_orgao_executor, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_unidade', 'sk_unidade', NEW.sk_unidade_executora, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_funcao', 'sk_funcao', NEW.sk_funcao, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_subfuncao', 'sk_subfuncao', NEW.sk_subfuncao, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_programa', 'sk_programa', NEW.sk_programa, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_projeto_atividade', 'sk_projeto_atividade', NEW.sk_projeto_atividade, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_natureza_despesa', 'sk_natureza_despesa', NEW.sk_natureza_despesa, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_fonte_recurso', 'sk_fonte_recurso', NEW.sk_fonte_recurso, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_emenda', 'sk_emenda', NEW.sk_emenda, NEW.ano_referencia);
        WHEN 'f_despesa_sof_snapshot' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_empresa', 'sk_empresa', NEW.sk_empresa, NEW.ano_dotacao)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao', NEW.sk_orgao, NEW.ano_dotacao)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_unidade', 'sk_unidade', NEW.sk_unidade, NEW.ano_dotacao)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_funcao', 'sk_funcao', NEW.sk_funcao, NEW.ano_dotacao)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_subfuncao', 'sk_subfuncao', NEW.sk_subfuncao, NEW.ano_dotacao)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_programa', 'sk_programa', NEW.sk_programa, NEW.ano_dotacao)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_projeto_atividade', 'sk_projeto_atividade', NEW.sk_projeto_atividade, NEW.ano_dotacao)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_categoria_despesa', 'sk_categoria_despesa', NEW.sk_categoria_despesa, NEW.ano_dotacao)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_grupo_despesa', 'sk_grupo_despesa', NEW.sk_grupo_despesa, NEW.ano_dotacao)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_modalidade', 'sk_modalidade', NEW.sk_modalidade, NEW.ano_dotacao)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_elemento', 'sk_elemento', NEW.sk_elemento, NEW.ano_dotacao)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_fonte_recurso', 'sk_fonte_recurso', NEW.sk_fonte_recurso, NEW.ano_dotacao);
        WHEN 'f_despesa_credor_sof_snapshot' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_empresa', 'sk_empresa', NEW.sk_empresa, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao', NEW.sk_orgao, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_unidade', 'sk_unidade', NEW.sk_unidade, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_funcao', 'sk_funcao', NEW.sk_funcao, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_subfuncao', 'sk_subfuncao', NEW.sk_subfuncao, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_programa', 'sk_programa', NEW.sk_programa, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_projeto_atividade', 'sk_projeto_atividade', NEW.sk_projeto_atividade, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_categoria_despesa', 'sk_categoria_despesa', NEW.sk_categoria_despesa, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_grupo_despesa', 'sk_grupo_despesa', NEW.sk_grupo_despesa, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_modalidade', 'sk_modalidade', NEW.sk_modalidade, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_elemento', 'sk_elemento', NEW.sk_elemento, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_subelemento', 'sk_subelemento', NEW.sk_subelemento, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_item_despesa', 'sk_item_despesa', NEW.sk_item_despesa, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_fonte_recurso', 'sk_fonte_recurso', NEW.sk_fonte_recurso, NEW.ano_exercicio);
        WHEN 'f_empenho_snapshot_mensal' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_dotacao', 'sk_dotacao', NEW.sk_dotacao, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao', NEW.sk_orgao, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_unidade', 'sk_unidade', NEW.sk_unidade, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao', NEW.sk_orgao_executor, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_unidade', 'sk_unidade', NEW.sk_unidade_executora, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_funcao', 'sk_funcao', NEW.sk_funcao, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_subfuncao', 'sk_subfuncao', NEW.sk_subfuncao, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_programa', 'sk_programa', NEW.sk_programa, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_projeto_atividade', 'sk_projeto_atividade', NEW.sk_projeto_atividade, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_natureza_despesa', 'sk_natureza_despesa', NEW.sk_natureza_despesa, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_fonte_recurso', 'sk_fonte_recurso', NEW.sk_fonte_recurso, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_fonte_recurso', 'sk_fonte_recurso', NEW.sk_fonte_recurso_exec, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_emenda', 'sk_emenda', NEW.sk_emenda, NEW.ano_referencia);
        WHEN 'f_execucao_painel_snapshot' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_orgao', 'sk_orgao', NEW.sk_orgao, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_programa', 'sk_programa', NEW.sk_programa, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_projeto_atividade', 'sk_projeto_atividade', NEW.sk_projeto_atividade, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_natureza_despesa', 'sk_natureza_despesa', NEW.sk_natureza_despesa, NEW.ano_referencia)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_fonte_recurso', 'sk_fonte_recurso', NEW.sk_fonte_recurso, NEW.ano_referencia);
        WHEN 'f_movimento_receita_snapshot' THEN
            v_ok := dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_empresa', 'sk_empresa', NEW.sk_empresa, NEW.ano_exercicio)
                AND dw_smdhc.sk_pertence_ao_ano('dw_smdhc.d_conta_receita', 'sk_conta_receita', NEW.sk_conta_receita, NEW.ano_exercicio);
        WHEN 'b_contrato_dotacao' THEN
            SELECT EXISTS (
                SELECT 1
                FROM dw_smdhc.d_contrato c
                         JOIN dw_smdhc.d_dotacao d ON d.sk_dotacao = NEW.sk_dotacao
                WHERE c.sk_contrato = NEW.sk_contrato
                  AND (c.ano_contrato = -1 OR d.ano_exercicio = -1 OR d.ano_exercicio >= c.ano_contrato)
            ) INTO v_ok;
        ELSE
            NULL;
        END CASE;

    IF NOT v_ok THEN
        RAISE EXCEPTION 'Referencia dimensional fora do exercicio/ramo em %', TG_TABLE_NAME;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_orgao_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_orgao
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_unidade_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_unidade
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_grupo_despesa_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_grupo_despesa
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_modalidade_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_modalidade
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_elemento_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_elemento
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_subelemento_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_subelemento
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_item_despesa_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_item_despesa
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_natureza_despesa_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_natureza_despesa
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_dotacao_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_dotacao
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_empenho_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_empenho
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_contrato_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_contrato
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_compromisso_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.d_compromisso_pagar
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_fres_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.f_reserva_snapshot
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_fso_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.f_despesa_sof_snapshot
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_fdc_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.f_despesa_credor_sof_snapshot
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_fem_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.f_empenho_snapshot_mensal
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_fep_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.f_execucao_painel_snapshot
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_fmr_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.f_movimento_receita_snapshot
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();
CREATE TRIGGER trg_bcd_validar_ano BEFORE INSERT OR UPDATE ON dw_smdhc.b_contrato_dotacao
    FOR EACH ROW EXECUTE FUNCTION dw_smdhc.validar_ano_referencias();

CREATE OR REPLACE FUNCTION dw_smdhc.validar_hash_filtros()
    RETURNS TRIGGER LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $$
DECLARE
    v_hash dw_smdhc.hash_sha512;
BEGIN
    SELECT hash_parametros INTO v_hash
    FROM dw_smdhc.etl_requisicao
    WHERE id_requisicao = NEW.id_requisicao AND id_carga = NEW.id_carga;
    IF v_hash IS NULL OR NEW.hash_filtros <> v_hash THEN
        RAISE EXCEPTION 'hash_filtros nao corresponde aos parametros da requisicao %',
            NEW.id_requisicao;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_fso_hash_filtros BEFORE INSERT OR UPDATE OF id_carga, id_requisicao, hash_filtros
    ON dw_smdhc.f_despesa_sof_snapshot FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_hash_filtros();
CREATE TRIGGER trg_fdc_hash_filtros BEFORE INSERT OR UPDATE OF id_carga, id_requisicao, hash_filtros
    ON dw_smdhc.f_despesa_credor_sof_snapshot FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_hash_filtros();

-- Cada fato aceita somente os endpoints autorizados (API-SOF v4 e CSVs/Relatorios SOF)
CREATE TRIGGER trg_fds_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_dotacao_sof_snapshot FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('PAINEL_DOTACOES');

CREATE TRIGGER trg_fres_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_reserva_snapshot FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('PAINEL_RESERVAS');

CREATE TRIGGER trg_fso_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_despesa_sof_snapshot FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('despesas');

CREATE TRIGGER trg_fdc_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_despesa_credor_sof_snapshot FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('despesasCredor');

CREATE TRIGGER trg_fem_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_empenho_snapshot_mensal FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('empenhos', 'PAINEL_EMPENHOS');

CREATE TRIGGER trg_liq_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_liquidacao FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('liquidacoes', 'PAINEL_LIQUIDACOES');

CREATE TRIGGER trg_fcps_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_compromisso_pagar_snapshot FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('compromissosPagar');

CREATE TRIGGER trg_fcs_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_contrato_snapshot FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('contratos', 'PAINEL_CONTRATOS', 'CADASTRO_CONTRATOS');

CREATE TRIGGER trg_fcm_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_contrato_mensal FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('PAINEL_CONTRATOS', 'CADASTRO_CONTRATOS');

CREATE TRIGGER trg_fce_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_contrato_evento FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('contratos', 'PAINEL_CONTRATOS', 'CADASTRO_CONTRATOS');

CREATE TRIGGER trg_fcia_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_contrato_indice_anual FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('PAINEL_CONTRATOS', 'CADASTRO_CONTRATOS');

CREATE TRIGGER trg_fmr_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_movimento_receita_snapshot FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('movimentosReceita');

CREATE TRIGGER trg_fmc_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_movimento_cartao FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('movimentoCartoesDeDespesa');

CREATE TRIGGER trg_fep_contexto BEFORE INSERT OR UPDATE
    ON dw_smdhc.f_execucao_painel_snapshot FOR EACH ROW
EXECUTE FUNCTION dw_smdhc.validar_contexto_fato('PAINEL_EXECUCAO');

-- ==========================================================================
-- 9. MEMBROS DESCONHECIDOS (-1)
-- ==========================================================================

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

INSERT INTO dw_smdhc.d_cartao_despesa
(sk_cartao_despesa, nk_cartao, nome_portador)
VALUES (-1, 'NAO-INFORMADO', 'Nao Informado');

-- ============================================================================
-- PROJETO : DW SMDHC - Execucao Orcamentaria, Contratos, SOF e API-SOF v4
-- SGBD    : PostgreSQL 17+ / Supabase
-- VERSAO  : 5.1.0 (PARTE 3 DE 3 - Secoes 10 a 14)
-- DATA    : 2026-11-03
-- ============================================================================

-- ==========================================================================
-- 10. VIEWS CANONICAS PRIVADAS
-- ==========================================================================

CREATE VIEW dw_smdhc.vw_dotacao_sof_mensal_canonica AS
WITH cargas AS (
    SELECT f.ano_execucao,
           f.mes_referencia,
           f.id_carga,
           ROW_NUMBER() OVER (
               PARTITION BY f.ano_execucao, f.mes_referencia
               ORDER BY
                   CASE WHEN r.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
                   MAX(COALESCE(c.finalizado_em, c.iniciado_em)) DESC,
                   f.id_carga DESC
               ) AS rn
    FROM dw_smdhc.f_dotacao_sof_snapshot AS f
             JOIN dw_smdhc.etl_requisicao AS r
                  ON r.id_requisicao = f.id_requisicao AND r.id_carga = f.id_carga
             JOIN dw_smdhc.controle_carga AS c
                  ON c.id_carga = f.id_carga
    WHERE c.status IN ('SUCESSO', 'PARCIAL')
      AND r.status_sof = 'OK'
    GROUP BY f.ano_execucao, f.mes_referencia, f.id_carga, r.finalidade
), escolhida AS (
    SELECT * FROM cargas WHERE rn = 1
)
SELECT
    f.sk_fato_dotacao_sof,
    f.sk_dotacao,
    f.id_carga,
    f.id_requisicao,
    f.cod_origem_dado,
    f.ano_exercicio,
    f.ano_execucao,
    f.mes_referencia,
    f.data_competencia,
    f.data_inicial,
    f.data_final,
    f.data_extracao_fonte,
    f.extraido_em,
    f.hash_registro,
    f.sk_coordenacao,
    f.sk_politica,
    f.vl_orcado_ano,
    f.vl_suplementado,
    f.vl_credito_especial,
    f.vl_credito_extraordinario,
    f.vl_reduzido,
    COALESCE(
            f.vl_suplementado_liquido,
            COALESCE(f.vl_suplementado, 0) + COALESCE(f.vl_credito_especial, 0) + COALESCE(f.vl_credito_extraordinario, 0) - COALESCE(f.vl_reduzido, 0)
    )::dw_smdhc.valor_monetario AS vl_suplementado_liquido,
    f.vl_suplementado_em_tramitacao,
    f.vl_reduzido_em_tramitacao,
    f.vl_orcado_atualizado,
    f.vl_congelado,
    f.vl_bloqueado_decreto,
    COALESCE(
            f.vl_descongelado,
            f.vl_orcado_atualizado - COALESCE(f.vl_congelado, 0)
    )::dw_smdhc.valor_monetario AS vl_descongelado,
    COALESCE(
            f.vl_congelado_liquido,
            COALESCE(f.vl_congelado, 0) + COALESCE(f.vl_bloqueado_decreto, 0)
    )::dw_smdhc.valor_monetario AS vl_congelado_liquido,
    f.vl_disponivel,
    f.vl_saldo_reserva_dotacao,
    COALESCE(
            f.vl_reservado_liquido,
            f.vl_saldo_reservado
    )::dw_smdhc.valor_monetario AS vl_reservado_liquido,
    f.vl_saldo_reservado,
    f.vl_total_empenhado_bruto,
    f.vl_total_cancelado_empenho,
    COALESCE(
            f.vl_empenhado_liquido,
            f.vl_saldo_empenhado,
            f.vl_total_empenhado_bruto - COALESCE(f.vl_total_cancelado_empenho, 0)
    )::dw_smdhc.valor_monetario AS vl_empenhado_liquido,
    f.vl_saldo_empenhado,
    f.vl_liquidado,
    f.vl_pago_exercicio,
    f.vl_saldo_dotacao
FROM dw_smdhc.f_dotacao_sof_snapshot AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN escolhida AS e
              ON e.id_carga = f.id_carga
                  AND e.ano_execucao = f.ano_execucao
                  AND e.mes_referencia = f.mes_referencia;

CREATE VIEW dw_smdhc.vw_dotacao_sof_atual AS
WITH ultima_competencia AS (
    SELECT f.ano_execucao,
           MAX(f.data_competencia) AS data_competencia
    FROM dw_smdhc.vw_dotacao_sof_mensal_canonica AS f
    GROUP BY f.ano_execucao
)
SELECT f.*
FROM dw_smdhc.vw_dotacao_sof_mensal_canonica AS f
         JOIN ultima_competencia AS u
              ON u.ano_execucao = f.ano_execucao
                  AND u.data_competencia = f.data_competencia;

CREATE VIEW dw_smdhc.vw_reserva_mensal_canonica AS
WITH cargas AS (
    SELECT f.ano_referencia,
           f.mes_referencia,
           f.id_carga,
           ROW_NUMBER() OVER (
               PARTITION BY f.ano_referencia, f.mes_referencia
               ORDER BY
                   CASE WHEN r.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
                   MAX(COALESCE(c.finalizado_em, c.iniciado_em)) DESC,
                   f.id_carga DESC
               ) AS rn
    FROM dw_smdhc.f_reserva_snapshot AS f
             JOIN dw_smdhc.etl_requisicao AS r
                  ON r.id_requisicao = f.id_requisicao AND r.id_carga = f.id_carga
             JOIN dw_smdhc.controle_carga AS c
                  ON c.id_carga = f.id_carga
    WHERE c.status IN ('SUCESSO', 'PARCIAL')
      AND r.status_sof = 'OK'
    GROUP BY f.ano_referencia, f.mes_referencia, f.id_carga, r.finalidade
), escolhida AS (
    SELECT * FROM cargas WHERE rn = 1
)
SELECT f.*
FROM dw_smdhc.f_reserva_snapshot AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN escolhida AS e
              ON e.id_carga = f.id_carga
                  AND e.ano_referencia = f.ano_referencia
                  AND e.mes_referencia = f.mes_referencia;

CREATE VIEW dw_smdhc.vw_reserva_atual AS
WITH ultima_competencia AS (
    SELECT f.ano_referencia,
           MAX(f.data_competencia) AS data_competencia
    FROM dw_smdhc.vw_reserva_mensal_canonica AS f
    GROUP BY f.ano_referencia
)
SELECT f.*
FROM dw_smdhc.vw_reserva_mensal_canonica AS f
         JOIN ultima_competencia AS u
              ON u.ano_referencia = f.ano_referencia
                  AND u.data_competencia = f.data_competencia;

CREATE VIEW dw_smdhc.vw_despesa_sof_mensal_canonica AS
WITH candidatos AS (
    SELECT f.ano_dotacao,
           f.mes_dotacao,
           f.id_carga,
           ROW_NUMBER() OVER (
               PARTITION BY f.ano_dotacao, f.mes_dotacao
               ORDER BY
                   CASE WHEN r.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
                   MAX(COALESCE(c.finalizado_em, c.iniciado_em)) DESC,
                   f.id_carga DESC
               ) AS rn
    FROM dw_smdhc.f_despesa_sof_snapshot AS f
             JOIN dw_smdhc.etl_requisicao AS r
                  ON r.id_requisicao = f.id_requisicao AND r.id_carga = f.id_carga
             JOIN dw_smdhc.controle_carga AS c
                  ON c.id_carga = f.id_carga
    WHERE c.status IN ('SUCESSO', 'PARCIAL')
      AND r.status_sof = 'OK'
    GROUP BY f.ano_dotacao, f.mes_dotacao, f.id_carga, r.finalidade
), escolhida AS (
    SELECT * FROM candidatos WHERE rn = 1
)
SELECT f.*
FROM dw_smdhc.f_despesa_sof_snapshot AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN escolhida AS e
              ON e.id_carga = f.id_carga
                  AND e.ano_dotacao = f.ano_dotacao
                  AND e.mes_dotacao = f.mes_dotacao;

CREATE VIEW dw_smdhc.vw_despesa_credor_mensal_canonica AS
WITH candidatos AS (
    SELECT f.ano_exercicio,
           f.mes_empenho,
           f.id_carga,
           ROW_NUMBER() OVER (
               PARTITION BY f.ano_exercicio, f.mes_empenho
               ORDER BY
                   CASE WHEN r.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
                   MAX(COALESCE(c.finalizado_em, c.iniciado_em)) DESC,
                   f.id_carga DESC
               ) AS rn
    FROM dw_smdhc.f_despesa_credor_sof_snapshot AS f
             JOIN dw_smdhc.etl_requisicao AS r
                  ON r.id_requisicao = f.id_requisicao AND r.id_carga = f.id_carga
             JOIN dw_smdhc.controle_carga AS c
                  ON c.id_carga = f.id_carga
    WHERE c.status IN ('SUCESSO', 'PARCIAL')
      AND r.status_sof = 'OK'
    GROUP BY f.ano_exercicio, f.mes_empenho, f.id_carga, r.finalidade
), escolhida AS (
    SELECT * FROM candidatos WHERE rn = 1
)
SELECT f.*
FROM dw_smdhc.f_despesa_credor_sof_snapshot AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN escolhida AS e
              ON e.id_carga = f.id_carga
                  AND e.ano_exercicio = f.ano_exercicio
                  AND e.mes_empenho = f.mes_empenho;

CREATE VIEW dw_smdhc.vw_empenho_mensal_canonico AS
WITH cargas AS (
    SELECT f.cod_origem_dado,
           f.ano_referencia,
           f.mes_referencia,
           f.id_carga,
           ROW_NUMBER() OVER (
               PARTITION BY f.ano_referencia, f.mes_referencia
               ORDER BY
                   CASE WHEN f.cod_origem_dado = 'PAINEL' THEN 1 ELSE 2 END ASC,
                   CASE WHEN r.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
                   MAX(COALESCE(c.finalizado_em, c.iniciado_em)) DESC,
                   f.id_carga DESC
               ) AS rn
    FROM dw_smdhc.f_empenho_snapshot_mensal AS f
             JOIN dw_smdhc.etl_requisicao AS r
                  ON r.id_requisicao = f.id_requisicao AND r.id_carga = f.id_carga
             JOIN dw_smdhc.controle_carga AS c
                  ON c.id_carga = f.id_carga
    WHERE c.status IN ('SUCESSO', 'PARCIAL')
      AND r.status_sof = 'OK'
    GROUP BY f.cod_origem_dado, f.ano_referencia, f.mes_referencia, f.id_carga, r.finalidade
), escolhida AS (
    SELECT * FROM cargas WHERE rn = 1
)
SELECT f.*
FROM dw_smdhc.f_empenho_snapshot_mensal AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN escolhida AS e
              ON e.id_carga = f.id_carga
                  AND e.cod_origem_dado = f.cod_origem_dado
                  AND e.ano_referencia = f.ano_referencia
                  AND e.mes_referencia = f.mes_referencia;

CREATE VIEW dw_smdhc.vw_empenho_atual AS
WITH ultima_competencia AS (
    SELECT f.ano_referencia,
           MAX(f.data_competencia) AS data_competencia
    FROM dw_smdhc.vw_empenho_mensal_canonico AS f
    GROUP BY f.ano_referencia
)
SELECT f.*
FROM dw_smdhc.vw_empenho_mensal_canonico AS f
         JOIN ultima_competencia AS u
              ON u.ano_referencia = f.ano_referencia
                  AND u.data_competencia = f.data_competencia;

CREATE VIEW dw_smdhc.vw_compromisso_pagar_atual AS
WITH cargas AS (
    SELECT cp.ano_empenho,
           f.id_carga,
           ROW_NUMBER() OVER (
               PARTITION BY cp.ano_empenho
               ORDER BY
                   CASE WHEN r.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
                   MAX(COALESCE(c.finalizado_em, c.iniciado_em)) DESC,
                   f.id_carga DESC
               ) AS rn
    FROM dw_smdhc.f_compromisso_pagar_snapshot AS f
             JOIN dw_smdhc.d_compromisso_pagar AS cp ON cp.sk_compromisso = f.sk_compromisso
             JOIN dw_smdhc.etl_requisicao AS r
                  ON r.id_requisicao = f.id_requisicao AND r.id_carga = f.id_carga
             JOIN dw_smdhc.controle_carga AS c
                  ON c.id_carga = f.id_carga
    WHERE c.status IN ('SUCESSO', 'PARCIAL')
      AND r.status_sof = 'OK'
    GROUP BY cp.ano_empenho, f.id_carga, r.finalidade
), escolhida AS (
    SELECT * FROM cargas WHERE rn = 1
)
SELECT f.*
FROM dw_smdhc.f_compromisso_pagar_snapshot AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN dw_smdhc.d_compromisso_pagar AS cp ON cp.sk_compromisso = f.sk_compromisso
         JOIN escolhida AS e ON e.id_carga = f.id_carga AND e.ano_empenho = cp.ano_empenho;

CREATE VIEW dw_smdhc.vw_contrato_snapshot_atual AS
SELECT DISTINCT ON (f.sk_contrato, f.cod_origem_dado, f.ordinal_registro)
    f.*
FROM dw_smdhc.f_contrato_snapshot AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN dw_smdhc.controle_carga AS c
              ON c.id_carga = f.id_carga
WHERE c.status IN ('SUCESSO', 'PARCIAL')
ORDER BY f.sk_contrato,
         f.cod_origem_dado,
         f.ordinal_registro,
         CASE WHEN fr.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
         f.data_referencia DESC,
         COALESCE(c.finalizado_em, c.iniciado_em) DESC,
         f.id_carga DESC;

CREATE VIEW dw_smdhc.vw_execucao_painel_atual AS
WITH cargas AS (
    SELECT f.ano_referencia,
           f.id_carga,
           ROW_NUMBER() OVER (
               PARTITION BY f.ano_referencia
               ORDER BY
                   CASE WHEN r.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
                   MAX(COALESCE(c.finalizado_em, c.iniciado_em)) DESC,
                   f.id_carga DESC
               ) AS rn
    FROM dw_smdhc.f_execucao_painel_snapshot AS f
             JOIN dw_smdhc.etl_requisicao AS r
                  ON r.id_requisicao = f.id_requisicao AND r.id_carga = f.id_carga
             JOIN dw_smdhc.controle_carga AS c
                  ON c.id_carga = f.id_carga
    WHERE c.status IN ('SUCESSO', 'PARCIAL')
      AND r.status_sof = 'OK'
    GROUP BY f.ano_referencia, f.id_carga, r.finalidade
), escolhida AS (
    SELECT * FROM cargas WHERE rn = 1
)
SELECT f.*
FROM dw_smdhc.f_execucao_painel_snapshot AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN escolhida AS e ON e.id_carga = f.id_carga AND e.ano_referencia = f.ano_referencia;

CREATE VIEW dw_smdhc.vw_contrato_mensal_canonico AS
SELECT DISTINCT ON (f.sk_contrato, f.cod_origem_dado, f.mes_referencia)
    f.*
FROM dw_smdhc.f_contrato_mensal AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN dw_smdhc.controle_carga AS c
              ON c.id_carga = f.id_carga
WHERE c.status IN ('SUCESSO', 'PARCIAL')
ORDER BY f.sk_contrato,
         f.cod_origem_dado,
         f.mes_referencia,
         CASE WHEN fr.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
         COALESCE(c.finalizado_em, c.iniciado_em) DESC,
         f.id_carga DESC;

CREATE VIEW dw_smdhc.vw_contrato_evento_canonico AS
SELECT DISTINCT ON (f.sk_contrato, f.cod_origem_dado, f.nk_evento)
    f.*
FROM dw_smdhc.f_contrato_evento AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN dw_smdhc.controle_carga AS c
              ON c.id_carga = f.id_carga
WHERE c.status IN ('SUCESSO', 'PARCIAL')
ORDER BY f.sk_contrato,
         f.cod_origem_dado,
         f.nk_evento,
         CASE WHEN fr.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
         COALESCE(c.finalizado_em, c.iniciado_em) DESC,
         f.id_carga DESC;

CREATE VIEW dw_smdhc.vw_contrato_indice_anual_canonico AS
SELECT DISTINCT ON (f.sk_contrato, f.cod_origem_dado, f.ano_referencia)
    f.*
FROM dw_smdhc.f_contrato_indice_anual AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN dw_smdhc.controle_carga AS c
              ON c.id_carga = f.id_carga
WHERE c.status IN ('SUCESSO', 'PARCIAL')
ORDER BY f.sk_contrato,
         f.cod_origem_dado,
         f.ano_referencia,
         CASE WHEN fr.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
         COALESCE(c.finalizado_em, c.iniciado_em) DESC,
         f.id_carga DESC;

CREATE VIEW dw_smdhc.vw_liquidacao_canonica AS
WITH ranked AS (
    SELECT f.*,
           ROW_NUMBER() OVER (
               PARTITION BY
                   f.cod_origem_dado,
                   f.sk_empenho,
                   f.ano_liquidacao,
                   f.cod_liquidacao,
                   COALESCE(f.cod_idt_eph_mvto, f.ordinal_registro::BIGINT)
               ORDER BY
                   CASE WHEN r.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
                   COALESCE(c.finalizado_em, c.iniciado_em) DESC,
                   f.id_carga DESC,
                   f.sk_liquidacao DESC
               ) AS rn
    FROM dw_smdhc.f_liquidacao AS f
             JOIN dw_smdhc.controle_carga AS c ON c.id_carga = f.id_carga
             JOIN dw_smdhc.etl_requisicao AS r
                  ON r.id_requisicao = f.id_requisicao
                      AND r.id_carga = f.id_carga
    WHERE c.status IN ('SUCESSO', 'PARCIAL')
      AND r.status_sof = 'OK'
)
SELECT * FROM ranked WHERE rn = 1;

CREATE VIEW dw_smdhc.vw_movimento_receita_canonico AS
WITH cargas AS (
    SELECT f.ano_exercicio,
           f.mes_ate_movimento,
           f.id_carga,
           ROW_NUMBER() OVER (
               PARTITION BY f.ano_exercicio, f.mes_ate_movimento
               ORDER BY
                   CASE WHEN r.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
                   MAX(COALESCE(c.finalizado_em, c.iniciado_em)) DESC,
                   f.id_carga DESC
               ) AS rn
    FROM dw_smdhc.f_movimento_receita_snapshot AS f
             JOIN dw_smdhc.etl_requisicao AS r
                  ON r.id_requisicao = f.id_requisicao AND r.id_carga = f.id_carga
             JOIN dw_smdhc.controle_carga AS c
                  ON c.id_carga = f.id_carga
    WHERE c.status IN ('SUCESSO', 'PARCIAL')
      AND r.status_sof = 'OK'
    GROUP BY f.ano_exercicio, f.mes_ate_movimento, f.id_carga, r.finalidade
), escolhida AS (
    SELECT * FROM cargas WHERE rn = 1
)
SELECT f.*
FROM dw_smdhc.f_movimento_receita_snapshot AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN escolhida AS e
              ON e.id_carga = f.id_carga
                  AND e.ano_exercicio = f.ano_exercicio
                  AND e.mes_ate_movimento IS NOT DISTINCT FROM f.mes_ate_movimento;

CREATE VIEW dw_smdhc.vw_movimento_cartao_canonico AS
SELECT DISTINCT ON (f.nk_movimento)
    f.*
FROM dw_smdhc.f_movimento_cartao AS f
         JOIN dw_smdhc.etl_requisicao AS fr
              ON fr.id_requisicao = f.id_requisicao
                  AND fr.id_carga = f.id_carga
                  AND fr.status_sof = 'OK'
         JOIN dw_smdhc.controle_carga AS c
              ON c.id_carga = f.id_carga
WHERE c.status IN ('SUCESSO', 'PARCIAL')
ORDER BY f.nk_movimento,
         CASE WHEN fr.finalidade = 'PUBLICACAO' THEN 1 ELSE 2 END ASC,
         COALESCE(c.finalizado_em, c.iniciado_em) DESC,
         f.id_carga DESC;

CREATE VIEW dw_smdhc.vw_qualidade_carga AS
SELECT
    c.id_carga,
    c.codigo_execucao,
    c.cod_origem_dado,
    c.iniciado_em,
    c.finalizado_em,
    c.status,
    c.qtd_requisicoes AS qtd_requisicoes_declarada,
    COUNT(DISTINCT r.id_requisicao) AS qtd_requisicoes_registrada,
    COUNT(DISTINCT CASE WHEN r.status_sof = 'OK' THEN r.id_requisicao END) AS qtd_requisicoes_ok,
    COUNT(DISTINCT CASE WHEN r.status_sof IN ('ERRO_HTTP', 'ERRO_SOF') THEN r.id_requisicao END)
        AS qtd_requisicoes_erro,
    COUNT(DISTINCT e.id_erro) FILTER (WHERE e.status_correcao = 'PENDENTE') AS erros_pendentes
FROM dw_smdhc.controle_carga AS c
         LEFT JOIN dw_smdhc.etl_requisicao AS r ON r.id_carga = c.id_carga
         LEFT JOIN dw_smdhc.erro_registro_carga AS e ON e.id_carga = c.id_carga
GROUP BY c.id_carga, c.codigo_execucao, c.cod_origem_dado,
         c.iniciado_em, c.finalizado_em, c.status, c.qtd_requisicoes;

-- ==========================================================================
-- 11. VIEWS ANALITICAS E DE CATALOGO PUBLICAS (SEM CPF DE PESSOA FISICA)
-- ==========================================================================

CREATE VIEW api_smdhc.vw_dotacao_atual
            WITH (security_barrier = true) AS
SELECT
    f.sk_fato_dotacao_sof,
    f.cod_origem_dado,
    f.ano_exercicio,
    f.ano_execucao,
    f.mes_referencia,
    f.data_competencia,
    f.data_inicial,
    f.data_final,
    f.data_extracao_fonte,
    d.nk_dotacao,
    d.chave_comum_sof,
    d.cod_dotacao_formatado,
    d.dotacao_formatada_resumida,
    d.dotacao_origem,
    d.dotacao_resumida,
    d.cod_idt_dota_sof,
    d.dt_cria_dotacao,
    d.ind_actc_redc,
    d.ind_cntr_cota_pesl,
    d.ind_cota_pesl,
    d.ind_dota_lqdd_pago,
    d.ind_emnd_orcm,
    d.ind_dvda_pubc,
    d.ind_lanc_rcta,
    e.cod_empresa,
    e.nom_empresa,
    o.cod_orgao,
    o.sigla_orgao,
    o.desc_orgao,
    u.cod_unidade,
    u.desc_unidade,
    co.cod_coordenacao,
    co.desc_coordenacao,
    po.cod_politica,
    po.desc_politica,
    fu.cod_funcao,
    fu.desc_funcao,
    sf.cod_subfuncao,
    sf.desc_subfuncao,
    pr.cod_programa,
    pr.desc_programa,
    pa.cod_projeto_atividade,
    pa.desc_projeto_atividade,
    nd.cod_cta_desp_sof,
    nd.desc_natureza,
    cat.cod_categoria,
    cat.desc_categoria,
    gr.cod_grupo,
    gr.desc_grupo,
    mo.cod_modalidade,
    mo.desc_modalidade,
    el.cod_elemento,
    el.desc_elemento,
    fr.cod_fonte_recurso,
    fr.desc_fonte_recurso,
    fr.cod_exercicio_fonte,
    fr.cod_destinacao_recurso,
    fr.desc_destinacao_recurso,
    fr.cod_vinculacao_pmsp,
    fr.desc_vinculacao_pmsp,
    fr.cod_reduzido_fonte,
    tc.cod_tipo_credito_orcamentario,
    tc.desc_tipo_credito_orcamentario,
    -- Classificacao original da dotacao (DOTACAO_ORIGEM / DOTACAO_RESUMIDA)
    oo.cod_orgao AS cod_orgao_origem,
    oo.desc_orgao AS desc_orgao_origem,
    uo.cod_unidade AS cod_unidade_origem,
    uo.desc_unidade AS desc_unidade_origem,
    fuo.cod_funcao AS cod_funcao_origem,
    fuo.desc_funcao AS desc_funcao_origem,
    sfo.cod_subfuncao AS cod_subfuncao_origem,
    sfo.desc_subfuncao AS desc_subfuncao_origem,
    pro.cod_programa AS cod_programa_origem,
    pro.desc_programa AS desc_programa_origem,
    pao.cod_projeto_atividade AS cod_projeto_atividade_origem,
    pao.desc_projeto_atividade AS desc_projeto_atividade_origem,
    ndo.cod_cta_desp_sof AS cod_cta_desp_sof_origem,
    ndo.desc_natureza AS desc_natureza_origem,
    fro.cod_fonte_recurso AS cod_fonte_recurso_origem,
    fro.desc_fonte_recurso AS desc_fonte_recurso_origem,
    tco.cod_tipo_credito_orcamentario AS cod_tipo_credito_orc_origem,
    tco.desc_tipo_credito_orcamentario AS desc_tipo_credito_orc_origem,
    NULLIF(em.cod_emenda, '-1') AS cod_emenda,
    em.desc_emenda,
    em.tipo_emenda,
    em.entidade_beneficiada,
    em.nome_parlamentar,
    (UPPER(COALESCE(d.ind_emnd_orcm, '')) = 'S' OR d.sk_emenda <> -1) AS is_emenda_parlamentar,
    ad.desc_administracao,
    d.pa,
    d.papa,
    d.proj_ativ_descricao,
    f.vl_orcado_ano,
    f.vl_suplementado,
    f.vl_credito_especial,
    f.vl_credito_extraordinario,
    f.vl_reduzido,
    f.vl_suplementado_liquido,
    f.vl_suplementado_em_tramitacao,
    f.vl_reduzido_em_tramitacao,
    f.vl_orcado_atualizado,
    f.vl_congelado,
    f.vl_bloqueado_decreto,
    f.vl_descongelado,
    f.vl_congelado_liquido,
    f.vl_disponivel,
    f.vl_saldo_reserva_dotacao,
    f.vl_reservado_liquido,
    f.vl_saldo_reservado,
    f.vl_total_empenhado_bruto,
    f.vl_total_cancelado_empenho,
    f.vl_empenhado_liquido,
    f.vl_saldo_empenhado,
    f.vl_liquidado,
    f.vl_pago_exercicio,
    f.vl_saldo_dotacao
FROM dw_smdhc.vw_dotacao_sof_atual AS f
         JOIN dw_smdhc.d_dotacao AS d ON d.sk_dotacao = f.sk_dotacao
         LEFT JOIN dw_smdhc.d_empresa AS e ON e.sk_empresa = d.sk_empresa
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = d.sk_orgao
         LEFT JOIN dw_smdhc.d_unidade AS u ON u.sk_unidade = d.sk_unidade
         LEFT JOIN dw_smdhc.d_coordenacao AS co ON co.sk_coordenacao = f.sk_coordenacao
         LEFT JOIN dw_smdhc.d_politica AS po ON po.sk_politica = f.sk_politica
         LEFT JOIN dw_smdhc.d_funcao AS fu ON fu.sk_funcao = d.sk_funcao
         LEFT JOIN dw_smdhc.d_subfuncao AS sf ON sf.sk_subfuncao = d.sk_subfuncao
         LEFT JOIN dw_smdhc.d_programa AS pr ON pr.sk_programa = d.sk_programa
         LEFT JOIN dw_smdhc.d_projeto_atividade AS pa
                   ON pa.sk_projeto_atividade = d.sk_projeto_atividade
         LEFT JOIN dw_smdhc.d_natureza_despesa AS nd
                   ON nd.sk_natureza_despesa = d.sk_natureza_despesa
         LEFT JOIN dw_smdhc.d_categoria_despesa AS cat
                   ON cat.sk_categoria_despesa = nd.sk_categoria_despesa
         LEFT JOIN dw_smdhc.d_grupo_despesa AS gr
                   ON gr.sk_grupo_despesa = nd.sk_grupo_despesa
         LEFT JOIN dw_smdhc.d_modalidade AS mo ON mo.sk_modalidade = nd.sk_modalidade
         LEFT JOIN dw_smdhc.d_elemento AS el ON el.sk_elemento = nd.sk_elemento
         LEFT JOIN dw_smdhc.d_fonte_recurso AS fr
                   ON fr.sk_fonte_recurso = d.sk_fonte_recurso
         LEFT JOIN dw_smdhc.d_tipo_credito_orcamentario AS tc
                   ON tc.sk_tipo_credito_orc = d.sk_tipo_credito_orc
         LEFT JOIN dw_smdhc.d_orgao AS oo ON oo.sk_orgao = d.sk_orgao_origem
         LEFT JOIN dw_smdhc.d_unidade AS uo ON uo.sk_unidade = d.sk_unidade_origem
         LEFT JOIN dw_smdhc.d_funcao AS fuo ON fuo.sk_funcao = d.sk_funcao_origem
         LEFT JOIN dw_smdhc.d_subfuncao AS sfo ON sfo.sk_subfuncao = d.sk_subfuncao_origem
         LEFT JOIN dw_smdhc.d_programa AS pro ON pro.sk_programa = d.sk_programa_origem
         LEFT JOIN dw_smdhc.d_projeto_atividade AS pao
                   ON pao.sk_projeto_atividade = d.sk_projeto_atividade_origem
         LEFT JOIN dw_smdhc.d_natureza_despesa AS ndo
                   ON ndo.sk_natureza_despesa = d.sk_natureza_despesa_origem
         LEFT JOIN dw_smdhc.d_fonte_recurso AS fro
                   ON fro.sk_fonte_recurso = d.sk_fonte_recurso_origem
         LEFT JOIN dw_smdhc.d_tipo_credito_orcamentario AS tco
                   ON tco.sk_tipo_credito_orc = d.sk_tipo_credito_orc_origem
         LEFT JOIN dw_smdhc.d_emenda AS em ON em.sk_emenda = d.sk_emenda
         LEFT JOIN dw_smdhc.d_administracao AS ad
                   ON ad.sk_administracao = d.sk_administracao;

CREATE VIEW api_smdhc.vw_execucao_orgao
            WITH (security_barrier = true) AS
SELECT
    f.ano_execucao,
    f.mes_referencia,
    f.data_competencia,
    o.sigla_orgao,
    o.desc_orgao,
    SUM(f.vl_orcado_ano) AS vl_orcado_inicial,
    SUM(f.vl_orcado_atualizado) AS vl_orcado_atualizado,
    SUM(f.vl_congelado_liquido) AS vl_congelado_liquido,
    SUM(f.vl_disponivel) AS vl_disponivel,
    SUM(f.vl_reservado_liquido) AS vl_reservado_liquido,
    SUM(f.vl_empenhado_liquido) AS vl_empenhado_liquido,
    SUM(f.vl_liquidado) AS vl_liquidado,
    SUM(f.vl_pago_exercicio) AS vl_pago_exercicio,
    SUM(f.vl_saldo_dotacao) AS vl_saldo_dotacao
FROM dw_smdhc.vw_dotacao_sof_atual AS f
         JOIN dw_smdhc.d_dotacao AS d ON d.sk_dotacao = f.sk_dotacao
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = d.sk_orgao
GROUP BY f.ano_execucao, f.mes_referencia, f.data_competencia,
         o.sigla_orgao, o.desc_orgao;

CREATE VIEW api_smdhc.vw_reserva_atual
            WITH (security_barrier = true) AS
SELECT
    f.sk_fato_reserva,
    f.cod_origem_dado,
    r.nk_reserva,
    r.ano_reserva,
    r.cod_reserva_sof,
    r.data_efetivacao,
    f.ano_referencia,
    f.mes_referencia,
    f.data_competencia,
    r.cod_processo,
    r.processo_sof,
    r.historico_reserva,
    r.dotacao_formatada,
    r.dotacao_formatada_resumida,
    r.dotacao_origem,
    r.dotacao_resumida,
    r.fonte_relatorio,
    r.eixo_tematico,
    o.cod_orgao,
    o.sigla_orgao,
    o.desc_orgao,
    u.cod_unidade,
    u.desc_unidade,
    oe.cod_orgao AS cod_orgao_executor,
    oe.desc_orgao AS desc_orgao_executor,
    ue.cod_unidade AS cod_unidade_executora,
    ue.desc_unidade AS desc_unidade_executora,
    fu.cod_funcao,
    fu.desc_funcao,
    sf.cod_subfuncao,
    sf.desc_subfuncao,
    pr.cod_programa,
    pr.desc_programa,
    pa.cod_projeto_atividade,
    pa.desc_projeto_atividade,
    nd.cod_cta_desp_sof,
    nd.desc_natureza,
    fr.cod_fonte_recurso,
    fr.desc_fonte_recurso,
    fr.cod_vinculacao_pmsp,
    NULLIF(em.cod_emenda, '-1') AS cod_emenda,
    em.desc_emenda,
    em.nome_parlamentar,
    (f.sk_emenda <> -1) AS is_emenda_parlamentar,
    co.cod_coordenacao,
    co.desc_coordenacao,
    po.cod_politica,
    po.desc_politica,
    f.vl_reservado,
    f.vl_transferido_reserva,
    f.vl_cancelado_reserva,
    f.vl_empenhado,
    f.vl_saldo_reserva
FROM dw_smdhc.vw_reserva_atual AS f
         JOIN dw_smdhc.d_reserva AS r ON r.sk_reserva = f.sk_reserva
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = f.sk_orgao
         LEFT JOIN dw_smdhc.d_unidade AS u ON u.sk_unidade = f.sk_unidade
         LEFT JOIN dw_smdhc.d_orgao AS oe ON oe.sk_orgao = f.sk_orgao_executor
         LEFT JOIN dw_smdhc.d_unidade AS ue ON ue.sk_unidade = f.sk_unidade_executora
         LEFT JOIN dw_smdhc.d_funcao AS fu ON fu.sk_funcao = f.sk_funcao
         LEFT JOIN dw_smdhc.d_subfuncao AS sf ON sf.sk_subfuncao = f.sk_subfuncao
         LEFT JOIN dw_smdhc.d_programa AS pr ON pr.sk_programa = f.sk_programa
         LEFT JOIN dw_smdhc.d_projeto_atividade AS pa ON pa.sk_projeto_atividade = f.sk_projeto_atividade
         LEFT JOIN dw_smdhc.d_natureza_despesa AS nd ON nd.sk_natureza_despesa = f.sk_natureza_despesa
         LEFT JOIN dw_smdhc.d_fonte_recurso AS fr ON fr.sk_fonte_recurso = f.sk_fonte_recurso
         LEFT JOIN dw_smdhc.d_emenda AS em ON em.sk_emenda = f.sk_emenda
         LEFT JOIN dw_smdhc.d_coordenacao AS co ON co.sk_coordenacao = f.sk_coordenacao
         LEFT JOIN dw_smdhc.d_politica AS po ON po.sk_politica = f.sk_politica;

CREATE VIEW api_smdhc.vw_despesa_sof
            WITH (security_barrier = true) AS
SELECT
    f.ano_dotacao,
    f.mes_dotacao,
    f.data_competencia,
    f.chave_comum_sof,
    e.cod_empresa,
    o.cod_orgao,
    o.sigla_orgao,
    u.cod_unidade,
    fu.cod_funcao,
    sf.cod_subfuncao,
    p.cod_programa,
    pa.cod_projeto_atividade,
    cat.cod_categoria,
    gr.cod_grupo,
    mo.cod_modalidade,
    el.cod_elemento,
    fr.cod_fonte_recurso,
    f.val_orcado_inicial,
    f.val_suplementado,
    f.val_reduzido,
    f.val_orcado_atualizado,
    f.val_congelado,
    f.val_descongelado,
    f.val_disponivel,
    f.val_reservado,
    f.val_cancelado_reserva,
    f.val_reservado_liquido,
    f.val_empenhado,
    f.val_anulado_empenho,
    f.val_empenhado_liquido,
    f.val_liquidado,
    f.val_pago_exercicio,
    f.val_pago_restos
FROM dw_smdhc.vw_despesa_sof_mensal_canonica AS f
         LEFT JOIN dw_smdhc.d_empresa AS e ON e.sk_empresa = f.sk_empresa
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = f.sk_orgao
         LEFT JOIN dw_smdhc.d_unidade AS u ON u.sk_unidade = f.sk_unidade
         LEFT JOIN dw_smdhc.d_funcao AS fu ON fu.sk_funcao = f.sk_funcao
         LEFT JOIN dw_smdhc.d_subfuncao AS sf ON sf.sk_subfuncao = f.sk_subfuncao
         LEFT JOIN dw_smdhc.d_programa AS p ON p.sk_programa = f.sk_programa
         LEFT JOIN dw_smdhc.d_projeto_atividade AS pa ON pa.sk_projeto_atividade = f.sk_projeto_atividade
         LEFT JOIN dw_smdhc.d_categoria_despesa AS cat ON cat.sk_categoria_despesa = f.sk_categoria_despesa
         LEFT JOIN dw_smdhc.d_grupo_despesa AS gr ON gr.sk_grupo_despesa = f.sk_grupo_despesa
         LEFT JOIN dw_smdhc.d_modalidade AS mo ON mo.sk_modalidade = f.sk_modalidade
         LEFT JOIN dw_smdhc.d_elemento AS el ON el.sk_elemento = f.sk_elemento
         LEFT JOIN dw_smdhc.d_fonte_recurso AS fr ON fr.sk_fonte_recurso = f.sk_fonte_recurso;

CREATE VIEW api_smdhc.vw_despesa_credor
            WITH (security_barrier = true) AS
SELECT
    f.ano_exercicio,
    f.mes_empenho,
    f.data_competencia,
    f.chave_comum_sof,
    e.cod_empresa,
    o.cod_orgao,
    o.sigla_orgao,
    o.desc_orgao,
    u.cod_unidade,
    u.desc_unidade,
    fu.cod_funcao,
    fu.desc_funcao,
    sf.cod_subfuncao,
    sf.desc_subfuncao,
    p.cod_programa,
    p.desc_programa,
    pa.cod_projeto_atividade,
    pa.desc_projeto_atividade,
    cat.cod_categoria,
    cat.desc_categoria,
    gr.cod_grupo,
    gr.desc_grupo,
    mo.cod_modalidade,
    mo.desc_modalidade,
    el.cod_elemento,
    el.desc_elemento,
    se.cod_subelemento,
    se.desc_subelemento,
    it.cod_item_despesa,
    it.desc_item_despesa,
    fr.cod_fonte_recurso,
    fr.desc_fonte_recurso,
    dw_smdhc.exibir_cnpj_publico(cr.num_cpf_cnpj, cr.txt_tipo_natureza) AS cnpj_credor,
    dw_smdhc.exibir_nome_credor_publico(
            cr.sk_credor, cr.num_cpf_cnpj, cr.txt_tipo_natureza, cr.txt_razao_social
    ) AS credor_exibicao,
    f.val_total_empenhado,
    f.val_anulado_empenho,
    f.val_liquidado,
    f.val_liquidado_restos,
    f.val_empenhado_liquido,
    f.val_pago_exercicio,
    f.val_pago_restos
FROM dw_smdhc.vw_despesa_credor_mensal_canonica AS f
         LEFT JOIN dw_smdhc.d_credor AS cr ON cr.sk_credor = f.sk_credor
         LEFT JOIN dw_smdhc.d_empresa AS e ON e.sk_empresa = f.sk_empresa
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = f.sk_orgao
         LEFT JOIN dw_smdhc.d_unidade AS u ON u.sk_unidade = f.sk_unidade
         LEFT JOIN dw_smdhc.d_funcao AS fu ON fu.sk_funcao = f.sk_funcao
         LEFT JOIN dw_smdhc.d_subfuncao AS sf ON sf.sk_subfuncao = f.sk_subfuncao
         LEFT JOIN dw_smdhc.d_programa AS p ON p.sk_programa = f.sk_programa
         LEFT JOIN dw_smdhc.d_projeto_atividade AS pa ON pa.sk_projeto_atividade = f.sk_projeto_atividade
         LEFT JOIN dw_smdhc.d_categoria_despesa AS cat ON cat.sk_categoria_despesa = f.sk_categoria_despesa
         LEFT JOIN dw_smdhc.d_grupo_despesa AS gr ON gr.sk_grupo_despesa = f.sk_grupo_despesa
         LEFT JOIN dw_smdhc.d_modalidade AS mo ON mo.sk_modalidade = f.sk_modalidade
         LEFT JOIN dw_smdhc.d_elemento AS el ON el.sk_elemento = f.sk_elemento
         LEFT JOIN dw_smdhc.d_subelemento AS se ON se.sk_subelemento = f.sk_subelemento
         LEFT JOIN dw_smdhc.d_item_despesa AS it ON it.sk_item_despesa = f.sk_item_despesa
         LEFT JOIN dw_smdhc.d_fonte_recurso AS fr ON fr.sk_fonte_recurso = f.sk_fonte_recurso;

CREATE VIEW api_smdhc.vw_empenho_mensal
            WITH (security_barrier = true) AS
SELECT
    f.sk_fato_empenho,
    f.cod_origem_dado,
    e.nk_empenho,
    e.ano_empenho,
    e.cod_empenho,
    e.cod_idt_empenho_sof,
    e.cod_tipo_empenho_sof,
    e.cod_tipo_documento,
    e.cod_modalidade_licitacao_sof,
    e.desc_modalidade_licitacao,
    e.data_emissao,
    e.num_reserva,
    f.ano_referencia,
    f.mes_referencia,
    f.data_competencia,
    o.cod_orgao,
    o.sigla_orgao,
    o.desc_orgao,
    u.cod_unidade,
    u.desc_unidade,
    oe.cod_orgao AS cod_orgao_executor,
    oe.sigla_orgao AS sigla_orgao_executor,
    oe.desc_orgao AS desc_orgao_executor,
    ue.cod_unidade AS cod_unidade_executora,
    ue.desc_unidade AS desc_unidade_executora,
    fu.cod_funcao,
    fu.desc_funcao,
    sf.cod_subfuncao,
    sf.desc_subfuncao,
    pr.cod_programa,
    pr.desc_programa,
    pa.cod_projeto_atividade,
    pa.desc_projeto_atividade,
    nd.cod_cta_desp_sof,
    nd.desc_natureza,
    cat.cod_categoria,
    cat.desc_categoria,
    gr.cod_grupo,
    gr.desc_grupo,
    mo.cod_modalidade,
    mo.desc_modalidade,
    el.cod_elemento,
    el.desc_elemento,
    se.cod_subelemento,
    se.desc_subelemento,
    it.cod_item_despesa,
    it.desc_item_despesa,
    fr.cod_fonte_recurso,
    fr.desc_fonte_recurso,
    fr.cod_vinculacao_pmsp,
    fre.cod_fonte_recurso AS cod_fonte_recurso_exec,
    fre.desc_fonte_recurso AS desc_fonte_recurso_exec,
    NULLIF(em.cod_emenda, '-1') AS cod_emenda,
    em.desc_emenda,
    em.nome_parlamentar,
    (f.sk_emenda <> -1 OR UPPER(COALESCE(d.ind_emnd_orcm, '')) = 'S') AS is_emenda_parlamentar,
    co.cod_coordenacao,
    co.desc_coordenacao,
    p.cod_politica,
    p.desc_politica,
    COALESCE(d.cod_dotacao_formatado, e.dotacao_formatada) AS cod_dotacao_formatado,
    COALESCE(d.dotacao_formatada_resumida, e.dotacao_formatada_resumida) AS dotacao_formatada_resumida,
    e.dotacao_origem,
    e.dotacao_resumida,
    f.nk_dotacao_origem,
    e.cod_processo,
    e.processo_sof,
    e.num_contrato,
    e.ano_contrato,
    e.objeto,
    e.situacao,
    e.fonte_relatorio,
    e.eixo_tematico,
    dw_smdhc.exibir_cnpj_publico(cr.num_cpf_cnpj, cr.txt_tipo_natureza) AS cnpj_credor,
    dw_smdhc.exibir_nome_credor_publico(
            cr.sk_credor, cr.num_cpf_cnpj, cr.txt_tipo_natureza, cr.txt_razao_social
    ) AS credor_exibicao,
    f.val_total_empenhado,
    f.val_anulado_empenho,
    f.val_empenhado_liquido,
    f.val_liquidado,
    f.val_liquidado_restos,
    f.val_pago_exercicio,
    f.val_pago_restos,
    f.val_a_liquidar,
    f.val_a_pagar
FROM dw_smdhc.vw_empenho_mensal_canonico AS f
         JOIN dw_smdhc.d_empenho AS e ON e.sk_empenho = f.sk_empenho
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = f.sk_orgao
         LEFT JOIN dw_smdhc.d_unidade AS u ON u.sk_unidade = f.sk_unidade
         LEFT JOIN dw_smdhc.d_orgao AS oe ON oe.sk_orgao = f.sk_orgao_executor
         LEFT JOIN dw_smdhc.d_unidade AS ue ON ue.sk_unidade = f.sk_unidade_executora
         LEFT JOIN dw_smdhc.d_funcao AS fu ON fu.sk_funcao = f.sk_funcao
         LEFT JOIN dw_smdhc.d_subfuncao AS sf ON sf.sk_subfuncao = f.sk_subfuncao
         LEFT JOIN dw_smdhc.d_programa AS pr ON pr.sk_programa = f.sk_programa
         LEFT JOIN dw_smdhc.d_projeto_atividade AS pa ON pa.sk_projeto_atividade = f.sk_projeto_atividade
         LEFT JOIN dw_smdhc.d_natureza_despesa AS nd ON nd.sk_natureza_despesa = f.sk_natureza_despesa
         LEFT JOIN dw_smdhc.d_categoria_despesa AS cat ON cat.sk_categoria_despesa = nd.sk_categoria_despesa
         LEFT JOIN dw_smdhc.d_grupo_despesa AS gr ON gr.sk_grupo_despesa = nd.sk_grupo_despesa
         LEFT JOIN dw_smdhc.d_modalidade AS mo ON mo.sk_modalidade = nd.sk_modalidade
         LEFT JOIN dw_smdhc.d_elemento AS el ON el.sk_elemento = nd.sk_elemento
         LEFT JOIN dw_smdhc.d_subelemento AS se ON se.sk_subelemento = nd.sk_subelemento
         LEFT JOIN dw_smdhc.d_item_despesa AS it ON it.sk_item_despesa = nd.sk_item_despesa
         LEFT JOIN dw_smdhc.d_fonte_recurso AS fr ON fr.sk_fonte_recurso = f.sk_fonte_recurso
         LEFT JOIN dw_smdhc.d_fonte_recurso AS fre ON fre.sk_fonte_recurso = f.sk_fonte_recurso_exec
         LEFT JOIN dw_smdhc.d_emenda AS em ON em.sk_emenda = f.sk_emenda
         LEFT JOIN dw_smdhc.d_coordenacao AS co ON co.sk_coordenacao = f.sk_coordenacao
         LEFT JOIN dw_smdhc.d_politica AS p ON p.sk_politica = f.sk_politica
         LEFT JOIN dw_smdhc.d_dotacao AS d ON d.sk_dotacao = f.sk_dotacao
         LEFT JOIN dw_smdhc.d_credor AS cr ON cr.sk_credor = f.sk_credor;

CREATE VIEW api_smdhc.vw_empenho_atual
            WITH (security_barrier = true) AS
SELECT m.*
FROM api_smdhc.vw_empenho_mensal AS m
         JOIN (
    SELECT ano_referencia, MAX(data_competencia) AS data_competencia
    FROM dw_smdhc.vw_empenho_mensal_canonico
    GROUP BY ano_referencia
) AS u
              ON u.ano_referencia = m.ano_referencia
                  AND u.data_competencia = m.data_competencia;

CREATE VIEW api_smdhc.vw_contrato_atual
            WITH (security_barrier = true) AS
WITH credores_juridicos AS (
    SELECT
        b.sk_contrato,
        b.cod_origem_dado,
        string_agg(DISTINCT cr.num_cpf_cnpj, '; ' ORDER BY cr.num_cpf_cnpj) AS cnpjs_credores,
        string_agg(DISTINCT cr.txt_razao_social, '; ' ORDER BY cr.txt_razao_social) AS credores
    FROM dw_smdhc.b_contrato_credor AS b
             JOIN dw_smdhc.controle_carga AS cg
                  ON cg.id_carga = b.id_carga
                      AND cg.cod_origem_dado = b.cod_origem_dado
             JOIN dw_smdhc.d_credor AS cr
                  ON cr.sk_credor = b.sk_credor
    WHERE b.ativo
      AND cg.status IN ('SUCESSO', 'PARCIAL')
      AND dw_smdhc.exibir_cnpj_publico(cr.num_cpf_cnpj, cr.txt_tipo_natureza) IS NOT NULL
    GROUP BY b.sk_contrato, b.cod_origem_dado
)
SELECT
    c.sk_contrato,
    c.nk_contrato,
    c.ano_contrato,
    e.cod_empresa,
    e.nom_empresa,
    o.cod_orgao,
    o.sigla_orgao,
    o.desc_orgao,
    c.cod_contrato_sof,
    c.numero_original_contrato,
    c.cod_processo,
    c.processo_sof,
    c.objeto,
    c.produto,
    c.status,
    c.data_assinatura,
    c.data_publicacao,
    c.data_inicio_vigencia,
    c.data_fim_vigencia,
    c.cod_modalidade_licitacao,
    c.desc_modalidade_licitacao,
    tc.cod_tipo_contrato,
    tc.desc_tipo_contrato,
    cc.desc_categoria_contrato,
    oc.desc_origem_contrato,
    f.cod_origem_dado,
    f.ordinal_registro,
    f.cod_evento_sof,
    f.data_referencia,
    cj.cnpjs_credores,
    cj.credores AS credores_pessoa_juridica,
    f.valor_principal,
    f.valor_aditamentos,
    f.valor_reajustes,
    f.valor_anulacao,
    f.valor_total_empenhado,
    f.valor_anulado_empenho,
    f.valor_empenhado_liquido,
    f.valor_liquidado,
    f.valor_pago,
    f.valor_assinado,
    f.valor_anual_assinado,
    f.valor_anual_corrigido,
    f.valor_caf,
    f.valor_total
FROM dw_smdhc.vw_contrato_snapshot_atual AS f
         JOIN dw_smdhc.d_contrato AS c ON c.sk_contrato = f.sk_contrato
         LEFT JOIN dw_smdhc.d_empresa AS e ON e.sk_empresa = c.sk_empresa
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = c.sk_orgao
         LEFT JOIN dw_smdhc.d_tipo_contrato AS tc
                   ON tc.sk_tipo_contrato = c.sk_tipo_contrato
         LEFT JOIN dw_smdhc.d_categoria_contrato AS cc
                   ON cc.sk_categoria_contrato = c.sk_categoria_contrato
         LEFT JOIN dw_smdhc.d_origem_contrato AS oc
                   ON oc.sk_origem_contrato = c.sk_origem_contrato
         LEFT JOIN credores_juridicos AS cj
                   ON cj.sk_contrato = c.sk_contrato
                       AND cj.cod_origem_dado = f.cod_origem_dado;

CREATE VIEW api_smdhc.vw_contrato_mensal
            WITH (security_barrier = true) AS
SELECT
    c.sk_contrato,
    c.nk_contrato,
    o.cod_orgao,
    o.sigla_orgao,
    o.desc_orgao,
    c.numero_original_contrato,
    c.cod_processo,
    c.processo_sof,
    c.objeto,
    m.cod_origem_dado,
    m.mes_referencia,
    EXTRACT(YEAR FROM m.mes_referencia)::INT AS ano_referencia,
    EXTRACT(MONTH FROM m.mes_referencia)::INT AS mes_numero,
    m.valor_mes
FROM dw_smdhc.vw_contrato_mensal_canonico AS m
         JOIN dw_smdhc.d_contrato AS c ON c.sk_contrato = m.sk_contrato
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = c.sk_orgao;

CREATE VIEW api_smdhc.vw_contrato_evento
            WITH (security_barrier = true) AS
SELECT
    ev.sk_evento,
    c.sk_contrato,
    c.nk_contrato,
    c.ano_contrato,
    o.cod_orgao,
    o.sigla_orgao,
    o.desc_orgao,
    c.cod_contrato_sof,
    c.numero_original_contrato,
    c.cod_processo,
    ev.cod_origem_dado,
    ev.nk_evento,
    ev.cod_evento_sof,
    ev.tipo_evento,
    ev.data_evento,
    ev.tipo_aditamento,
    ev.descricao,
    ev.percentual,
    ev.valor,
    ev.novo_valor_anual,
    ev.novo_valor_assinado,
    ev.reforma,
    ev.observacao
FROM dw_smdhc.vw_contrato_evento_canonico AS ev
         JOIN dw_smdhc.d_contrato AS c ON c.sk_contrato = ev.sk_contrato
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = c.sk_orgao;

CREATE VIEW api_smdhc.vw_contrato_indice_anual
            WITH (security_barrier = true) AS
SELECT
    ia.sk_contrato_indice,
    c.sk_contrato,
    c.nk_contrato,
    c.ano_contrato,
    o.cod_orgao,
    o.sigla_orgao,
    o.desc_orgao,
    c.cod_contrato_sof,
    c.numero_original_contrato,
    c.cod_processo,
    ia.cod_origem_dado,
    ia.ano_referencia,
    ia.indice_reajuste,
    ia.valor_anual_base,
    ia.valor_anual_reajustado
FROM dw_smdhc.vw_contrato_indice_anual_canonico AS ia
         JOIN dw_smdhc.d_contrato AS c ON c.sk_contrato = ia.sk_contrato
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = c.sk_orgao;

CREATE VIEW api_smdhc.vw_compromisso_pagar_atual
            WITH (security_barrier = true) AS
SELECT
    c.sk_compromisso,
    c.nk_compromisso,
    c.ano_empenho,
    e.cod_empenho,
    c.identificador_empenho,
    c.ano_nlp,
    c.nr_nlp,
    c.processo_empenho,
    c.numero_documento,
    c.tipo_documento,
    c.tipo_pagamento,
    c.data_emissao,
    c.data_vencimento,
    o.sigla_orgao,
    o.desc_orgao,
    u.cod_unidade,
    u.desc_unidade,
    dw_smdhc.exibir_cnpj_publico(cr.num_cpf_cnpj, cr.txt_tipo_natureza) AS cnpj_credor,
    dw_smdhc.exibir_nome_credor_publico(
            cr.sk_credor, cr.num_cpf_cnpj, cr.txt_tipo_natureza, cr.txt_razao_social
    ) AS credor_exibicao,
    f.val_documento,
    f.val_cancelado,
    f.val_pago,
    CASE
        WHEN f.val_documento IS NULL OR f.val_cancelado IS NULL OR f.val_pago IS NULL
            THEN NULL
        ELSE f.val_documento - f.val_cancelado - f.val_pago
        END AS val_em_aberto,
    f.extraido_em
FROM dw_smdhc.vw_compromisso_pagar_atual AS f
         JOIN dw_smdhc.d_compromisso_pagar AS c
              ON c.sk_compromisso = f.sk_compromisso
         LEFT JOIN dw_smdhc.d_empenho AS e ON e.sk_empenho = c.sk_empenho
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = c.sk_orgao
         LEFT JOIN dw_smdhc.d_unidade AS u ON u.sk_unidade = c.sk_unidade
         LEFT JOIN dw_smdhc.d_credor AS cr ON cr.sk_credor = c.sk_credor;

CREATE VIEW api_smdhc.vw_execucao_anual
            WITH (security_barrier = true) AS
SELECT
    x.ano_referencia,
    COALESCE(o.sigla_orgao, x.orgao_sigla_origem) AS sigla_orgao,
    COALESCE(o.desc_orgao, x.orgao_nome_origem) AS desc_orgao,
    COALESCE(co.desc_coordenacao, x.coordenacao_nome_origem) AS coordenacao_nome,
    COALESCE(po.desc_politica, x.politica_nome_origem) AS politica_nome,
    COALESCE(p.desc_programa, x.programa_nome_origem) AS programa_nome,
    x.pa,
    x.pa_nome,
    x.detalhe,
    x.rubrica_nome_origem AS rubrica_nome,
    x.fonte_nome_origem AS fonte_nome,
    x.tipo_pa,
    x.vinculacao_pmsp,
    SUM(x.vl_inicial) AS vl_inicial,
    SUM(x.vl_atualizado) AS vl_atualizado,
    SUM(x.vl_congelado) AS vl_congelado,
    SUM(x.vl_descongelado) AS vl_descongelado,
    SUM(x.vl_empenhado) AS vl_empenhado,
    SUM(x.vl_liquidado) AS vl_liquidado,
    SUM(x.vl_pago) AS vl_pago,
    SUM(x.vl_saldo) AS vl_saldo
FROM dw_smdhc.vw_execucao_painel_atual AS x
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = x.sk_orgao
         LEFT JOIN dw_smdhc.d_coordenacao AS co ON co.sk_coordenacao = x.sk_coordenacao
         LEFT JOIN dw_smdhc.d_politica AS po ON po.sk_politica = x.sk_politica
         LEFT JOIN dw_smdhc.d_programa AS p ON p.sk_programa = x.sk_programa
GROUP BY x.ano_referencia,
         COALESCE(o.sigla_orgao, x.orgao_sigla_origem),
         COALESCE(o.desc_orgao, x.orgao_nome_origem),
         COALESCE(co.desc_coordenacao, x.coordenacao_nome_origem),
         COALESCE(po.desc_politica, x.politica_nome_origem),
         COALESCE(p.desc_programa, x.programa_nome_origem),
         x.pa, x.pa_nome, x.detalhe, x.rubrica_nome_origem,
         x.fonte_nome_origem, x.tipo_pa, x.vinculacao_pmsp;

CREATE VIEW api_smdhc.vw_liquidacao
            WITH (security_barrier = true) AS
SELECT
    l.sk_liquidacao,
    l.cod_origem_dado,
    COALESCE(e.ano_empenho, l.ano_empenho) AS ano_empenho,
    COALESCE(e.cod_empenho, l.cod_empenho_origem) AS cod_empenho,
    COALESCE(l.cod_processo_liquidacao, e.cod_processo) AS cod_processo,
    l.cod_processo_ne,
    l.processo_sof,
    l.processo_sof_ne,
    l.ano_liquidacao,
    l.cod_liquidacao,
    l.cod_idt_eph_mvto,
    l.cod_nlp,
    l.cod_nlp_canc,
    l.situacao_nlp,
    l.data_movimento,
    l.data_inicio_realizacao,
    l.data_fim_realizacao,
    l.data_previsao_pagamento,
    l.data_pagamento,
    l.orgao_unidade_origem,
    l.orgao_unidade_executora,
    l.cod_conta_despesa,
    l.cod_subelemento_despesa,
    dw_smdhc.exibir_cnpj_publico(cr.num_cpf_cnpj, cr.txt_tipo_natureza) AS cnpj_credor,
    dw_smdhc.exibir_nome_credor_publico(
            cr.sk_credor, cr.num_cpf_cnpj, cr.txt_tipo_natureza, cr.txt_razao_social
    ) AS credor_exibicao,
    l.val_transacao,
    l.val_estorno_movimento,
    l.vl_inss,
    l.vl_irrf,
    l.vl_iss,
    l.vl_outros,
    l.vl_liquido,
    l.vl_liquido_canc,
    l.valor_bruto_canc,
    l.val_bruto_pagamento,
    l.val_desconto_pagamento,
    l.codigo_retencao_ir,
    l.descricao_retencao_ir,
    l.codigo_motivo_isencao_ir,
    l.texto_motivo_isencao_ir
FROM dw_smdhc.vw_liquidacao_canonica AS l
         JOIN dw_smdhc.d_empenho AS e ON e.sk_empenho = l.sk_empenho
         LEFT JOIN dw_smdhc.d_credor AS cr ON cr.sk_credor = l.sk_credor;

CREATE VIEW api_smdhc.vw_movimento_receita
            WITH (security_barrier = true) AS
SELECT
    f.ano_exercicio,
    f.mes_ate_movimento,
    f.data_competencia,
    e.cod_empresa,
    e.nom_empresa,
    r.cod_receita,
    r.desc_receita,
    f.cod_movimento_receita,
    f.desc_movimento_receita,
    f.val_orcado_inicial,
    f.val_realizado
FROM dw_smdhc.vw_movimento_receita_canonico AS f
         LEFT JOIN dw_smdhc.d_empresa AS e ON e.sk_empresa = f.sk_empresa
         LEFT JOIN dw_smdhc.d_conta_receita AS r
                   ON r.sk_conta_receita = f.sk_conta_receita;

CREATE VIEW api_smdhc.vw_cartao_despesa
            WITH (security_barrier = true) AS
SELECT
    cd.sk_cartao_despesa,
    cd.nk_cartao,
    cd.num_cartao_mascarado,
    cd.ultimos_quatro_cartao,
    cd.cpf_portador_mascarado,
    cd.nome_portador,
    cd.cod_convenio,
    cd.nome_convenio,
    cd.cod_centro_custo,
    cd.nome_centro_custo,
    cd.cod_unidade_faturamento,
    COALESCE(cd.nome_unidade_faturamento, cd.num_unidade_faturamento) AS nome_unidade_faturamento,
    cd.cod_orgao,
    cd.nome_orgao,
    cd.cnpj_estabelecimento,
    cd.nome_estabelecimento
FROM dw_smdhc.d_cartao_despesa AS cd
WHERE cd.sk_cartao_despesa <> -1;

CREATE VIEW api_smdhc.vw_movimento_cartao
            WITH (security_barrier = true) AS
SELECT
    mc.sk_movimento_cartao,
    mc.nk_movimento,
    mc.data_transacao,
    mc.tipo_transacao,
    COALESCE(mc.nome_portador, cd.nome_portador) AS nome_portador,
    COALESCE(mc.cpf_portador_mascarado, cd.cpf_portador_mascarado) AS cpf_portador_mascarado,
    COALESCE(mc.num_cartao_mascarado, cd.num_cartao_mascarado) AS num_cartao_mascarado,
    COALESCE(mc.cod_convenio, cd.cod_convenio) AS cod_convenio,
    COALESCE(mc.nome_convenio, cd.nome_convenio) AS nome_convenio,
    COALESCE(mc.cod_centro_custo, cd.cod_centro_custo) AS cod_centro_custo,
    COALESCE(mc.nome_centro_custo, cd.nome_centro_custo) AS nome_centro_custo,
    COALESCE(mc.cod_unidade_faturamento, cd.cod_unidade_faturamento) AS cod_unidade_faturamento,
    COALESCE(mc.nome_unidade_faturamento, cd.nome_unidade_faturamento, cd.num_unidade_faturamento) AS nome_unidade_faturamento,
    COALESCE(o.cod_orgao, cd.cod_orgao) AS cod_orgao,
    COALESCE(o.desc_orgao, cd.nome_orgao) AS nome_orgao,
    mc.cnpj_estabelecimento,
    mc.nome_estabelecimento,
    mc.moeda,
    mc.valor_transacao
FROM dw_smdhc.vw_movimento_cartao_canonico AS mc
         LEFT JOIN dw_smdhc.d_cartao_despesa AS cd ON cd.sk_cartao_despesa = mc.sk_cartao_despesa
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = mc.sk_orgao;

CREATE VIEW api_smdhc.vw_catalogo_orgao_unidade
            WITH (security_barrier = true) AS
SELECT
    o.ano_exercicio,
    e.cod_empresa,
    e.nom_empresa,
    o.cod_orgao,
    o.sigla_orgao,
    o.desc_orgao,
    u.cod_unidade,
    u.desc_unidade
FROM dw_smdhc.d_orgao AS o
         LEFT JOIN dw_smdhc.d_empresa AS e ON e.sk_empresa = o.sk_empresa
         LEFT JOIN dw_smdhc.d_unidade AS u
                   ON u.sk_orgao = o.sk_orgao AND u.ano_exercicio = o.ano_exercicio
WHERE o.sk_orgao <> -1;

CREATE VIEW api_smdhc.vw_catalogo_programatico
            WITH (security_barrier = true) AS
SELECT
    'FUNCAO'::VARCHAR(30) AS tipo_classificador,
    f.ano_exercicio,
    f.cod_funcao AS codigo,
    f.desc_funcao AS descricao,
    NULL::VARCHAR(30) AS tipo_pa
FROM dw_smdhc.d_funcao AS f
WHERE f.sk_funcao <> -1
UNION ALL
SELECT
    'SUBFUNCAO'::VARCHAR(30),
    sf.ano_exercicio,
    sf.cod_subfuncao,
    sf.desc_subfuncao,
    NULL::VARCHAR(30)
FROM dw_smdhc.d_subfuncao AS sf
WHERE sf.sk_subfuncao <> -1
UNION ALL
SELECT
    'PROGRAMA'::VARCHAR(30),
    p.ano_exercicio,
    p.cod_programa,
    p.desc_programa,
    NULL::VARCHAR(30)
FROM dw_smdhc.d_programa AS p
WHERE p.sk_programa <> -1
UNION ALL
SELECT
    'PROJETO_ATIVIDADE'::VARCHAR(30),
    pa.ano_exercicio,
    pa.cod_projeto_atividade,
    pa.desc_projeto_atividade,
    pa.tipo_pa
FROM dw_smdhc.d_projeto_atividade AS pa
WHERE pa.sk_projeto_atividade <> -1;

CREATE VIEW api_smdhc.vw_catalogo_natureza_despesa
            WITH (security_barrier = true) AS
SELECT
    nd.ano_exercicio,
    nd.nk_natureza,
    nd.cod_cta_desp_sof,
    nd.desc_natureza,
    cat.cod_categoria,
    cat.desc_categoria,
    gr.cod_grupo,
    gr.desc_grupo,
    mo.cod_modalidade,
    mo.desc_modalidade,
    el.cod_elemento,
    el.desc_elemento,
    se.cod_subelemento,
    se.desc_subelemento,
    it.cod_item_despesa,
    it.desc_item_despesa
FROM dw_smdhc.d_natureza_despesa AS nd
         LEFT JOIN dw_smdhc.d_categoria_despesa AS cat ON cat.sk_categoria_despesa = nd.sk_categoria_despesa
         LEFT JOIN dw_smdhc.d_grupo_despesa AS gr ON gr.sk_grupo_despesa = nd.sk_grupo_despesa
         LEFT JOIN dw_smdhc.d_modalidade AS mo ON mo.sk_modalidade = nd.sk_modalidade
         LEFT JOIN dw_smdhc.d_elemento AS el ON el.sk_elemento = nd.sk_elemento
         LEFT JOIN dw_smdhc.d_subelemento AS se ON se.sk_subelemento = nd.sk_subelemento
         LEFT JOIN dw_smdhc.d_item_despesa AS it ON it.sk_item_despesa = nd.sk_item_despesa
WHERE nd.sk_natureza_despesa <> -1;

CREATE VIEW api_smdhc.vw_catalogo_fonte_recurso
            WITH (security_barrier = true) AS
SELECT
    fr.ano_exercicio,
    fr.cod_fonte_recurso,
    fr.desc_fonte_recurso,
    fr.cod_exercicio_fonte,
    fr.desc_exercicio_fonte,
    fr.cod_referencia,
    fr.cod_destinacao_recurso,
    fr.desc_destinacao_recurso,
    fr.cod_vinculacao_recurso,
    fr.cod_vinculacao_pmsp,
    fr.desc_vinculacao_pmsp,
    fr.cod_reduzido_fonte,
    fr.desc_reduzido_fonte
FROM dw_smdhc.d_fonte_recurso AS fr
WHERE fr.sk_fonte_recurso <> -1;

CREATE VIEW api_smdhc.vw_catalogo_conta_receita
            WITH (security_barrier = true) AS
SELECT
    cr.ano_exercicio,
    cr.cod_receita,
    cr.desc_receita
FROM dw_smdhc.d_conta_receita AS cr
WHERE cr.sk_conta_receita <> -1;

CREATE VIEW api_smdhc.vw_catalogo_credor
            WITH (security_barrier = true) AS
SELECT
    c.sk_credor,
    dw_smdhc.exibir_cnpj_publico(c.num_cpf_cnpj, c.txt_tipo_natureza) AS cnpj_credor,
    dw_smdhc.exibir_nome_credor_publico(
            c.sk_credor, c.num_cpf_cnpj, c.txt_tipo_natureza, c.txt_razao_social
    ) AS credor_exibicao,
    CASE
        WHEN length(c.num_cpf_cnpj) = 14 AND COALESCE(c.txt_tipo_natureza, 'J') IN ('J', 'C', 'E')
            THEN c.txt_nome_fantasia
        ELSE NULL
        END AS nome_fantasia_publico,
    c.txt_tipo_natureza,
    c.versao,
    c.versao_ativa
FROM dw_smdhc.d_credor AS c
WHERE c.sk_credor <> -1
  AND c.versao_ativa;

CREATE VIEW api_smdhc.vw_reconciliacao_painel_api_sof
            WITH (security_barrier = true) AS
WITH painel AS (
    SELECT
        f.ano_execucao AS ano_referencia,
        f.mes_referencia,
        d.chave_comum_sof,
        SUM(f.vl_orcado_ano) AS painel_orcado_inicial,
        SUM(f.vl_suplementado) AS painel_suplementado,
        SUM(f.vl_reduzido) AS painel_reduzido,
        SUM(f.vl_orcado_atualizado) AS painel_orcado_atualizado,
        SUM(f.vl_congelado) AS painel_congelado,
        SUM(f.vl_descongelado) AS painel_descongelado,
        SUM(f.vl_disponivel) AS painel_disponivel,
        SUM(f.vl_reservado_liquido) AS painel_reservado_liquido,
        SUM(f.vl_empenhado_liquido) AS painel_empenhado_liquido,
        SUM(f.vl_liquidado) AS painel_liquidado,
        SUM(f.vl_pago_exercicio) AS painel_pago_exercicio
    FROM dw_smdhc.vw_dotacao_sof_mensal_canonica AS f
             JOIN dw_smdhc.d_dotacao AS d ON d.sk_dotacao = f.sk_dotacao
    WHERE d.chave_comum_sof IS NOT NULL
    GROUP BY f.ano_execucao, f.mes_referencia, d.chave_comum_sof
),
     api_sof AS (
         SELECT
             f.ano_dotacao,
             f.mes_dotacao,
             f.chave_comum_sof,
             SUM(f.val_orcado_inicial) AS val_orcado_inicial,
             SUM(f.val_suplementado) AS val_suplementado,
             SUM(f.val_reduzido) AS val_reduzido,
             SUM(f.val_orcado_atualizado) AS val_orcado_atualizado,
             SUM(f.val_congelado) AS val_congelado,
             SUM(f.val_descongelado) AS val_descongelado,
             SUM(f.val_disponivel) AS val_disponivel,
             SUM(f.val_reservado_liquido) AS val_reservado_liquido,
             SUM(f.val_empenhado_liquido) AS val_empenhado_liquido,
             SUM(f.val_liquidado) AS val_liquidado,
             SUM(f.val_pago_exercicio) AS val_pago_exercicio
         FROM dw_smdhc.vw_despesa_sof_mensal_canonica AS f
         WHERE f.chave_comum_sof IS NOT NULL
         GROUP BY f.ano_dotacao, f.mes_dotacao, f.chave_comum_sof
     )
SELECT
    COALESCE(painel.ano_referencia, api_sof.ano_dotacao) AS ano_referencia,
    COALESCE(painel.mes_referencia, api_sof.mes_dotacao) AS mes_referencia,
    COALESCE(painel.chave_comum_sof, api_sof.chave_comum_sof) AS chave_comum_sof,
    painel.painel_orcado_inicial,
    api_sof.val_orcado_inicial AS sof_orcado_inicial,
    painel.painel_orcado_inicial - api_sof.val_orcado_inicial AS dif_orcado_inicial,
    painel.painel_suplementado,
    api_sof.val_suplementado AS sof_suplementado,
    painel.painel_suplementado - api_sof.val_suplementado AS dif_suplementado,
    painel.painel_reduzido,
    api_sof.val_reduzido AS sof_reduzido,
    painel.painel_reduzido - api_sof.val_reduzido AS dif_reduzido,
    painel.painel_orcado_atualizado,
    api_sof.val_orcado_atualizado AS sof_orcado_atualizado,
    painel.painel_orcado_atualizado - api_sof.val_orcado_atualizado AS dif_orcado_atualizado,
    painel.painel_congelado,
    api_sof.val_congelado AS sof_congelado,
    painel.painel_congelado - api_sof.val_congelado AS dif_congelado,
    painel.painel_descongelado,
    api_sof.val_descongelado AS sof_descongelado,
    painel.painel_descongelado - api_sof.val_descongelado AS dif_descongelado,
    painel.painel_disponivel,
    api_sof.val_disponivel AS sof_disponivel,
    painel.painel_disponivel - api_sof.val_disponivel AS dif_disponivel,
    painel.painel_reservado_liquido,
    api_sof.val_reservado_liquido AS sof_reservado_liquido,
    painel.painel_reservado_liquido - api_sof.val_reservado_liquido AS dif_reservado_liquido,
    painel.painel_empenhado_liquido,
    api_sof.val_empenhado_liquido AS sof_empenhado_liquido,
    painel.painel_empenhado_liquido - api_sof.val_empenhado_liquido AS dif_empenhado_liquido,
    painel.painel_liquidado,
    api_sof.val_liquidado AS sof_liquidado,
    painel.painel_liquidado - api_sof.val_liquidado AS dif_liquidado,
    painel.painel_pago_exercicio,
    api_sof.val_pago_exercicio AS sof_pago_exercicio,
    painel.painel_pago_exercicio - api_sof.val_pago_exercicio AS dif_pago_exercicio,
    CASE
        WHEN painel.chave_comum_sof IS NULL OR api_sof.chave_comum_sof IS NULL
            THEN 'SEM_CORRESPONDENCIA'
        WHEN pg_catalog.num_nonnulls(
                     painel.painel_orcado_inicial, api_sof.val_orcado_inicial,
                     painel.painel_suplementado, api_sof.val_suplementado,
                     painel.painel_reduzido, api_sof.val_reduzido,
                     painel.painel_orcado_atualizado, api_sof.val_orcado_atualizado,
                     painel.painel_congelado, api_sof.val_congelado,
                     painel.painel_descongelado, api_sof.val_descongelado,
                     painel.painel_disponivel, api_sof.val_disponivel,
                     painel.painel_reservado_liquido, api_sof.val_reservado_liquido,
                     painel.painel_empenhado_liquido, api_sof.val_empenhado_liquido,
                     painel.painel_liquidado, api_sof.val_liquidado,
                     painel.painel_pago_exercicio, api_sof.val_pago_exercicio
             ) < 22 THEN 'INCOMPLETO'
        WHEN ABS(painel.painel_orcado_inicial - api_sof.val_orcado_inicial) <= 0.01
            AND ABS(painel.painel_suplementado - api_sof.val_suplementado) <= 0.01
            AND ABS(painel.painel_reduzido - api_sof.val_reduzido) <= 0.01
            AND ABS(painel.painel_orcado_atualizado - api_sof.val_orcado_atualizado) <= 0.01
            AND ABS(painel.painel_congelado - api_sof.val_congelado) <= 0.01
            AND ABS(painel.painel_descongelado - api_sof.val_descongelado) <= 0.01
            AND ABS(painel.painel_disponivel - api_sof.val_disponivel) <= 0.01
            AND ABS(painel.painel_reservado_liquido - api_sof.val_reservado_liquido) <= 0.01
            AND ABS(painel.painel_empenhado_liquido - api_sof.val_empenhado_liquido) <= 0.01
            AND ABS(painel.painel_liquidado - api_sof.val_liquidado) <= 0.01
            AND ABS(painel.painel_pago_exercicio - api_sof.val_pago_exercicio) <= 0.01
            THEN 'OK'
        ELSE 'DIVERGENTE'
        END AS status_reconciliacao
FROM painel
         FULL JOIN api_sof
                   ON api_sof.ano_dotacao = painel.ano_referencia
                       AND api_sof.mes_dotacao = painel.mes_referencia
                       AND api_sof.chave_comum_sof = painel.chave_comum_sof;

-- ==========================================================================
-- 12. DOCUMENTACAO DE CATALOGO
-- ==========================================================================

COMMENT ON SCHEMA dw_smdhc IS
    'Camada privada do Data Warehouse SMDHC. Nao expor diretamente no PostgREST.';
COMMENT ON SCHEMA api_smdhc IS
    'Superficie de leitura do dashboard e API, sem payload bruto nem CPF de pessoa fisica.';
COMMENT ON TABLE dw_smdhc.controle_carga IS
    'Execucoes de ETL gerenciadas pelo Python com origem, janela, status e contagens.';
COMMENT ON TABLE dw_smdhc.etl_requisicao IS
    'Uma requisicao por endpoint, filtros e pagina. Nao armazena token Bearer.';
COMMENT ON TABLE dw_smdhc.stg_raw_json IS
    'Payload JSONB associado a requisicao e checksum SHA-512.';
COMMENT ON TABLE dw_smdhc.erro_registro_carga IS
    'DLQ de registros rejeitados, com rastreabilidade de correcao e reprocessamento.';
COMMENT ON TABLE dw_smdhc.d_fonte_recurso IS
    'Fonte detalhada: codigo curto ou estruturado SOF (ex: 00.1.500.9001), exercicio, destinacao e vinculacao PMSP.';
COMMENT ON TABLE dw_smdhc.d_natureza_despesa IS
    'Combinacao conformada da hierarquia categoria/grupo/modalidade/elemento/subelemento/item.';
COMMENT ON TABLE dw_smdhc.d_credor IS
    'Credor SCD2. CPF/CNPJ completo permanece apenas no schema privado.';
COMMENT ON TABLE dw_smdhc.d_dotacao IS
    'Dotacao SCD2 com todos os atributos, indicadores e chaves de classificacao atual e de origem do SOF.';
COMMENT ON TABLE dw_smdhc.d_reserva IS
    'Dimensao de Reservas Orcamentarias do SOF (gestao_orcamentaria_reservas.csv).';
COMMENT ON TABLE dw_smdhc.f_dotacao_sof_snapshot IS
    'Snapshot detalhado do CSV/Relatorio de Dotacoes do SOF por competencia.';
COMMENT ON TABLE dw_smdhc.f_reserva_snapshot IS
    'Snapshot de saldos e movimentacoes de Reservas Orcamentarias do SOF.';
COMMENT ON TABLE dw_smdhc.f_despesa_sof_snapshot IS
    'Resultado agregado de /despesas da API-SOF v4 no grao exato dos filtros da requisicao.';
COMMENT ON TABLE dw_smdhc.f_despesa_credor_sof_snapshot IS
    'Resultado de /despesasCredor da API-SOF v4 preservando as chaves dimensionais filtradas.';
COMMENT ON TABLE dw_smdhc.f_empenho_snapshot_mensal IS
    'Valores acumulados e saldos a liquidar/pagar de empenho por competencia. Nao somar competencias.';
COMMENT ON TABLE dw_smdhc.f_liquidacao IS
    'Transacoes do endpoint /liquidacoes e do CSV gestao_orcamentaria_liquidacoes.csv (incluindo Restos a Pagar e retencoes).';
COMMENT ON TABLE dw_smdhc.f_compromisso_pagar_snapshot IS
    'Evolucao de valor, cancelamento e pagamento de documentos/NLP (/compromissosPagar).';
COMMENT ON TABLE dw_smdhc.f_contrato_indice_anual IS
    'Indices e valores reajustados por ano, sem colunas fixas de exercicio.';
COMMENT ON TABLE dw_smdhc.f_execucao_painel_snapshot IS
    'Snapshot consolidado do Relatorio de Execucao Orcamentaria SOF/SMDHC por Orgao, Coordenacao, Politica/Tematica e PA.';
COMMENT ON TABLE dw_smdhc.d_cartao_despesa IS
    'Cadastro de cartoes de despesa (/cartoesDeDespesas) com suporte a mascaras da API-SOF e dados do estabelecimento.';
COMMENT ON VIEW api_smdhc.vw_reserva_atual IS
    'Visao publica das reservas orcamentarias do SOF na competencia mais recente.';
COMMENT ON VIEW api_smdhc.vw_reconciliacao_painel_api_sof IS
    'Reconcilia medidas e competencias comuns entre o Painel/CSV de Dotacoes do SOF e o endpoint /despesas da API-SOF v4.';

-- ==========================================================================
-- 13. PERMISSOES SUPABASE (DATA API / POSTGREST)
-- ==========================================================================

REVOKE ALL ON SCHEMA dw_smdhc FROM PUBLIC;
REVOKE ALL ON SCHEMA api_smdhc FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA dw_smdhc FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA api_smdhc FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA dw_smdhc FROM PUBLIC;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA dw_smdhc FROM PUBLIC;

ALTER DEFAULT PRIVILEGES IN SCHEMA dw_smdhc
    REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA dw_smdhc
    REVOKE ALL ON TABLES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA dw_smdhc
    REVOKE ALL ON SEQUENCES FROM PUBLIC;

DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'service_role')
            OR NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'anon')
            OR NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'authenticated') THEN
            RAISE WARNING 'Papeis Supabase ausentes; grants da Data API serao aplicados somente aos papeis existentes.';
        END IF;

        IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'service_role') THEN
            GRANT USAGE ON SCHEMA dw_smdhc, api_smdhc TO service_role;
            GRANT SELECT, INSERT, UPDATE, DELETE, REFERENCES, TRIGGER
                ON ALL TABLES IN SCHEMA dw_smdhc TO service_role;
            GRANT USAGE, SELECT, UPDATE
                ON ALL SEQUENCES IN SCHEMA dw_smdhc TO service_role;
            GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA dw_smdhc TO service_role;
            GRANT SELECT ON ALL TABLES IN SCHEMA api_smdhc TO service_role;

            ALTER DEFAULT PRIVILEGES IN SCHEMA dw_smdhc
                GRANT SELECT, INSERT, UPDATE, DELETE, REFERENCES, TRIGGER
                ON TABLES TO service_role;
            ALTER DEFAULT PRIVILEGES IN SCHEMA dw_smdhc
                GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO service_role;
            ALTER DEFAULT PRIVILEGES IN SCHEMA dw_smdhc
                GRANT EXECUTE ON FUNCTIONS TO service_role;
        END IF;

        IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'anon') THEN
            GRANT USAGE ON SCHEMA api_smdhc TO anon;
            GRANT EXECUTE ON FUNCTION
                dw_smdhc.exibir_cnpj_publico(VARCHAR, CHAR),
                dw_smdhc.exibir_nome_credor_publico(INT, VARCHAR, CHAR, VARCHAR)
                TO anon;
            GRANT SELECT ON
                api_smdhc.vw_dotacao_atual,
                api_smdhc.vw_execucao_orgao,
                api_smdhc.vw_reserva_atual,
                api_smdhc.vw_despesa_sof,
                api_smdhc.vw_despesa_credor,
                api_smdhc.vw_empenho_mensal,
                api_smdhc.vw_empenho_atual,
                api_smdhc.vw_contrato_atual,
                api_smdhc.vw_contrato_mensal,
                api_smdhc.vw_contrato_evento,
                api_smdhc.vw_contrato_indice_anual,
                api_smdhc.vw_compromisso_pagar_atual,
                api_smdhc.vw_execucao_anual,
                api_smdhc.vw_liquidacao,
                api_smdhc.vw_movimento_receita,
                api_smdhc.vw_cartao_despesa,
                api_smdhc.vw_movimento_cartao,
                api_smdhc.vw_catalogo_orgao_unidade,
                api_smdhc.vw_catalogo_programatico,
                api_smdhc.vw_catalogo_natureza_despesa,
                api_smdhc.vw_catalogo_fonte_recurso,
                api_smdhc.vw_catalogo_conta_receita,
                api_smdhc.vw_catalogo_credor,
                api_smdhc.vw_reconciliacao_painel_api_sof
                TO anon;
        END IF;

        IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'authenticated') THEN
            GRANT USAGE ON SCHEMA api_smdhc TO authenticated;
            GRANT EXECUTE ON FUNCTION
                dw_smdhc.exibir_cnpj_publico(VARCHAR, CHAR),
                dw_smdhc.exibir_nome_credor_publico(INT, VARCHAR, CHAR, VARCHAR)
                TO authenticated;
            GRANT SELECT ON
                api_smdhc.vw_dotacao_atual,
                api_smdhc.vw_execucao_orgao,
                api_smdhc.vw_reserva_atual,
                api_smdhc.vw_despesa_sof,
                api_smdhc.vw_despesa_credor,
                api_smdhc.vw_empenho_mensal,
                api_smdhc.vw_empenho_atual,
                api_smdhc.vw_contrato_atual,
                api_smdhc.vw_contrato_mensal,
                api_smdhc.vw_contrato_evento,
                api_smdhc.vw_contrato_indice_anual,
                api_smdhc.vw_compromisso_pagar_atual,
                api_smdhc.vw_execucao_anual,
                api_smdhc.vw_liquidacao,
                api_smdhc.vw_movimento_receita,
                api_smdhc.vw_cartao_despesa,
                api_smdhc.vw_movimento_cartao,
                api_smdhc.vw_catalogo_orgao_unidade,
                api_smdhc.vw_catalogo_programatico,
                api_smdhc.vw_catalogo_natureza_despesa,
                api_smdhc.vw_catalogo_fonte_recurso,
                api_smdhc.vw_catalogo_conta_receita,
                api_smdhc.vw_catalogo_credor,
                api_smdhc.vw_reconciliacao_painel_api_sof
                TO authenticated;
        END IF;
    END;
$$;

-- ==========================================================================
-- 14. VALIDACAO FINAL: FALHA SE O BASELINE ESTIVER INCOMPLETO
-- ==========================================================================

DO $$
    DECLARE
        v_origens INT;
        v_endpoints INT;
        v_ghosts INT;
        v_datas INT;
        v_datas_esperadas INT := DATE '2101-01-01' - DATE '2003-01-01';
        v_views_api INT;
    BEGIN
        SELECT COUNT(*) INTO v_origens FROM dw_smdhc.d_origem_dado;
        IF v_origens <> 3 THEN
            RAISE EXCEPTION 'Origens invalidas: encontrado %, esperado 3', v_origens;
        END IF;

        SELECT COUNT(*) INTO v_endpoints FROM dw_smdhc.cfg_endpoint;
        IF v_endpoints <> 33 THEN
            RAISE EXCEPTION 'Catalogo de endpoints invalido: encontrado %, esperado 33', v_endpoints;
        END IF;

        SELECT COUNT(*) INTO v_datas FROM dw_smdhc.d_tempo;
        IF v_datas <> v_datas_esperadas THEN
            RAISE EXCEPTION 'D_TEMPO incompleta: encontrado %, esperado %', v_datas, v_datas_esperadas;
        END IF;

        v_ghosts :=
                (SELECT COUNT(*) FROM dw_smdhc.d_empresa WHERE sk_empresa = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_orgao WHERE sk_orgao = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_unidade WHERE sk_unidade = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_funcao WHERE sk_funcao = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_subfuncao WHERE sk_subfuncao = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_programa WHERE sk_programa = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_projeto_atividade WHERE sk_projeto_atividade = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_categoria_despesa WHERE sk_categoria_despesa = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_grupo_despesa WHERE sk_grupo_despesa = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_modalidade WHERE sk_modalidade = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_elemento WHERE sk_elemento = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_subelemento WHERE sk_subelemento = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_item_despesa WHERE sk_item_despesa = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_natureza_despesa WHERE sk_natureza_despesa = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_fonte_recurso WHERE sk_fonte_recurso = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_tipo_credito_orcamentario WHERE sk_tipo_credito_orc = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_emenda WHERE sk_emenda = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_administracao WHERE sk_administracao = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_conta_receita WHERE sk_conta_receita = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_credor WHERE sk_credor = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_coordenacao WHERE sk_coordenacao = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_politica WHERE sk_politica = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_tipo_contrato WHERE sk_tipo_contrato = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_categoria_contrato WHERE sk_categoria_contrato = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_origem_contrato WHERE sk_origem_contrato = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_dotacao WHERE sk_dotacao = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_reserva WHERE sk_reserva = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_empenho WHERE sk_empenho = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_contrato WHERE sk_contrato = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_compromisso_pagar WHERE sk_compromisso = -1)
                    + (SELECT COUNT(*) FROM dw_smdhc.d_cartao_despesa WHERE sk_cartao_despesa = -1);

        IF v_ghosts <> 31 THEN
            RAISE EXCEPTION 'Ghost members invalidos: encontrado %, esperado 31', v_ghosts;
        END IF;

        SELECT COUNT(*) INTO v_views_api
        FROM pg_catalog.pg_views
        WHERE schemaname = 'api_smdhc';

        IF v_views_api <> 24 THEN
            RAISE EXCEPTION 'Views publicas invalidas: encontrado %, esperado 24', v_views_api;
        END IF;

        RAISE NOTICE 'DW SMDHC v5.1.0 validado com sucesso: % origens, % endpoints, % datas, % ghosts, % views publicas.',
            v_origens, v_endpoints, v_datas, v_ghosts, v_views_api;
    END;
$$;

SET check_function_bodies = on;
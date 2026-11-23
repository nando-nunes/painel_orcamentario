-- ============================================================================
-- 002_grants.sql — Reaplicação idempotente das permissões (Seção 13 do DDL)
-- ============================================================================
-- Garante que:
--   - PUBLIC não tem acesso nem a dw_smdhc nem a api_smdhc;
--   - service_role (e etl_smdhc_user / smdhc_etl) opera sobre dw_smdhc e lê api_smdhc;
--   - anon e authenticated (e api_smdhc_leitura) têm apenas SELECT nas 22 views
--     de api_smdhc e EXECUTE nas funções públicas de mascaramento de credor.
-- ============================================================================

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
        REVOKE ALL ON SCHEMA dw_smdhc FROM anon;
        REVOKE ALL ON ALL TABLES IN SCHEMA dw_smdhc FROM anon;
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
        REVOKE ALL ON SCHEMA dw_smdhc FROM authenticated;
        REVOKE ALL ON ALL TABLES IN SCHEMA dw_smdhc FROM authenticated;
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
            api_smdhc.vw_catalogo_orgao_unidade,
            api_smdhc.vw_catalogo_programatico,
            api_smdhc.vw_catalogo_natureza_despesa,
            api_smdhc.vw_catalogo_fonte_recurso,
            api_smdhc.vw_catalogo_conta_receita,
            api_smdhc.vw_catalogo_credor,
            api_smdhc.vw_reconciliacao_painel_api_sof
            TO authenticated;
    END IF;

    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'etl_smdhc_user')
       AND EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'service_role') THEN
        GRANT service_role TO etl_smdhc_user;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'smdhc_etl')
       AND EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'service_role') THEN
        GRANT service_role TO smdhc_etl;
    END IF;

    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'api_smdhc_leitura')
       AND EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'authenticated') THEN
        GRANT authenticated TO api_smdhc_leitura;
        ALTER ROLE api_smdhc_leitura SET default_transaction_read_only = on;
    END IF;
    -- Sem o papel de grupo ``authenticated`` (como no banco da EC2), o login de leitura recebe os
    -- privilégios direto: sem EXECUTE nas funções de mascaramento, sete views falham ao ler as
    -- colunas de credor ("permission denied for function exibir_cnpj_publico").
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'api_smdhc_leitura') THEN
        GRANT USAGE ON SCHEMA api_smdhc TO api_smdhc_leitura;
        GRANT EXECUTE ON FUNCTION
            dw_smdhc.exibir_cnpj_publico(VARCHAR, CHAR),
            dw_smdhc.exibir_nome_credor_publico(INT, VARCHAR, CHAR, VARCHAR)
            TO api_smdhc_leitura;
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
            api_smdhc.vw_catalogo_orgao_unidade,
            api_smdhc.vw_catalogo_programatico,
            api_smdhc.vw_catalogo_natureza_despesa,
            api_smdhc.vw_catalogo_fonte_recurso,
            api_smdhc.vw_catalogo_conta_receita,
            api_smdhc.vw_catalogo_credor,
            api_smdhc.vw_reconciliacao_painel_api_sof
            TO api_smdhc_leitura;
    END IF;
END;
$$;


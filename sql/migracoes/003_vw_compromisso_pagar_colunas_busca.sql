-- ============================================================================
-- 003_vw_compromisso_pagar_colunas_busca.sql
-- ============================================================================
-- Executar com o login DONO dos objetos (pgadmin_user), por exemplo:
--   psql -h <host> -U pgadmin_user -d <banco> -v ON_ERROR_STOP=1 \
--        -f sql/migracoes/003_vw_compromisso_pagar_colunas_busca.sql
-- Idempotente: pode ser reaplicada. Não apaga nem altera dados nem chaves.
--
-- Mantém dw_smdhc.d_compromisso_pagar.numero_documento e nk_compromisso
-- fiéis à API-SOF e acrescenta duas colunas derivadas ao final de
-- api_smdhc.vw_compromisso_pagar_atual (preservando posição das 24 colunas
-- existentes e os privilégios já concedidos à view):
--
-- 1. numero_sei (TEXT): extrai apenas os dígitos do número SEI quando
--    numero_documento referencia um documento/processo SEI (ex.: "SEI nº
--    087773723" -> "087773723", "SEInº 113572301" -> "113572301", "SEI nº
--    108090365 - 2" -> "108090365", "SEI 6074.2023/000012" -> "60742023000012").
--    Devolve NULL quando não é SEI ou quando não há dígitos ("SEI nº", "SEI").
-- 2. numero_documento_digitos (TEXT): mantém apenas os dígitos de
--    numero_documento para facilitar buscas/filtros numéricos; devolve NULL
--    quando o campo não contém dígitos (ex.: "S/Nº").
-- ============================================================================
BEGIN;

CREATE OR REPLACE VIEW api_smdhc.vw_compromisso_pagar_atual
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
    f.extraido_em,
    CASE
        WHEN c.numero_documento ~* '(^|[^A-Za-z])(?:SE)?SEI($|[^A-Za-z]|n[^A-Za-z])'
            THEN COALESCE(
                regexp_replace(
                    (regexp_match(c.numero_documento, '[0-9]{4}\.[0-9]{4}/[0-9]+'))[1],
                    '[^0-9]',
                    '',
                    'g'
                ),
                (regexp_match(c.numero_documento, '[0-9]{6,}'))[1],
                NULLIF(regexp_replace(c.numero_documento, '[^0-9]', '', 'g'), '')
            )
        ELSE NULL
        END AS numero_sei,
    NULLIF(regexp_replace(c.numero_documento, '[^0-9]', '', 'g'), '') AS numero_documento_digitos
FROM dw_smdhc.vw_compromisso_pagar_atual AS f
         JOIN dw_smdhc.d_compromisso_pagar AS c
              ON c.sk_compromisso = f.sk_compromisso
         LEFT JOIN dw_smdhc.d_empenho AS e ON e.sk_empenho = c.sk_empenho
         LEFT JOIN dw_smdhc.d_orgao AS o ON o.sk_orgao = c.sk_orgao
         LEFT JOIN dw_smdhc.d_unidade AS u ON u.sk_unidade = c.sk_unidade
         LEFT JOIN dw_smdhc.d_credor AS cr ON cr.sk_credor = c.sk_credor;

COMMIT;

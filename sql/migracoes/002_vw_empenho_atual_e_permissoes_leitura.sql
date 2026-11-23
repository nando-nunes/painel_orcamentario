-- ============================================================================
-- 002_vw_empenho_atual_e_permissoes_leitura.sql
-- ============================================================================
-- Executar com o login DONO dos objetos (pgadmin_user), por exemplo:
--   psql -h <host> -U pgadmin_user -d <banco> -v ON_ERROR_STOP=1 \
--        -f sql/migracoes/002_vw_empenho_atual_e_permissoes_leitura.sql
-- Idempotente: pode ser reaplicada. Não apaga nem altera dados.
--
-- 1. O login de leitura não tinha EXECUTE nas funções de mascaramento do credor
--    (dw_smdhc.exibir_cnpj_publico e dw_smdhc.exibir_nome_credor_publico). Sete views
--    (vw_despesa_credor, vw_empenho_mensal, vw_empenho_atual, vw_contrato_atual,
--    vw_compromisso_pagar_atual, vw_liquidacao e vw_catalogo_credor) falhavam com
--    "permission denied for function exibir_cnpj_publico" assim que uma consulta lia as colunas
--    de credor (COUNT(*) não lê, por isso o teste de contagem não percebia).
-- 2. vw_empenho_atual não terminava com o volume real (mais de 120 s); agora responde em
--    cerca de 4 a 8 s. O resultado é o mesmo (44.083 linhas na medição de 19/11/2026).
-- ============================================================================
BEGIN;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'api_smdhc_leitura') THEN
        GRANT EXECUTE ON FUNCTION
            dw_smdhc.exibir_cnpj_publico(VARCHAR, CHAR),
            dw_smdhc.exibir_nome_credor_publico(INT, VARCHAR, CHAR, VARCHAR)
            TO api_smdhc_leitura;
    END IF;
END;
$$;

-- vw_empenho_atual: a competência mais recente de cada ano é calculada uma vez (CTE materializada)
-- e usada para filtrar a tabela de fatos ANTES das 22 junções com as dimensões. A versão anterior
-- (SELECT m.* FROM vw_empenho_mensal JOIN (...)) montava as 312 mil linhas de todas as competências
-- e só depois descartava as que não eram as mais recentes; com volume real, não terminava.
CREATE OR REPLACE VIEW api_smdhc.vw_empenho_atual
            WITH (security_barrier = true) AS
WITH ultima_competencia AS MATERIALIZED (
    SELECT ano_referencia, MAX(data_competencia) AS data_competencia
    FROM dw_smdhc.vw_empenho_mensal_canonico
    GROUP BY ano_referencia
)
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
         JOIN ultima_competencia AS uc
              ON uc.ano_referencia = f.ano_referencia
                  AND uc.data_competencia = f.data_competencia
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

COMMIT;
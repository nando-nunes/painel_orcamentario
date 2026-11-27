-- ============================================================================
-- 001_caminho_compromissos_pagar.sql — rota de compromissosPagar no gateway
-- ============================================================================
-- Para bancos criados com o DDL v5.1.0 anterior a esta correção. Idempotente.
-- O gateway WSO2 da API-SOF diferencia maiúsculas: /compromissosPagar responde
-- HTTP 404 ("No matching resource found") e a rota publicada é /CompromissosPagar.
-- O código do endpoint (cod_endpoint) continua 'compromissosPagar'.
-- ============================================================================
UPDATE dw_smdhc.cfg_endpoint
SET caminho = 'CompromissosPagar'
WHERE cod_endpoint = 'compromissosPagar'
  AND caminho IS DISTINCT FROM 'CompromissosPagar';

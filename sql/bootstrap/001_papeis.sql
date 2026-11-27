-- ============================================================================
-- 001_papeis.sql — Criação idempotente de papéis e logins do DW SMDHC v5.1.0
-- ============================================================================
-- Pode ser executado múltiplas vezes com psql (-v ON_ERROR_STOP=1).
-- Cria:
--   1. Papéis de grupo NOLOGIN: service_role, anon, authenticated
--   2. Logins de escrita (membros de service_role):
--        etl_smdhc_user  login padrão do .env (SMDHC_DB_ESCRITA_USUARIO)
--        smdhc_etl       nome histórico, mantido por compatibilidade
--   3. Login de leitura: api_smdhc_leitura (membro de authenticated, read-only)
-- As senhas nunca ficam neste script; são definidas depois com \password.
-- ============================================================================

SELECT 'CREATE ROLE service_role NOLOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'service_role')
\gexec

SELECT 'CREATE ROLE anon NOLOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'anon')
\gexec

SELECT 'CREATE ROLE authenticated NOLOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'authenticated')
\gexec

SELECT 'CREATE ROLE etl_smdhc_user LOGIN INHERIT'
WHERE NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'etl_smdhc_user')
\gexec
SELECT 'CREATE ROLE smdhc_etl LOGIN INHERIT'
WHERE NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'smdhc_etl')
\gexec

SELECT 'CREATE ROLE api_smdhc_leitura LOGIN INHERIT'
WHERE NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'api_smdhc_leitura')
\gexec

GRANT service_role TO etl_smdhc_user;
GRANT service_role TO smdhc_etl;
GRANT authenticated TO api_smdhc_leitura;

ALTER ROLE api_smdhc_leitura SET default_transaction_read_only = on;


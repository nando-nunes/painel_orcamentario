---

## Guia de Acesso ao Banco de Dados pela VPC

O PostgreSQL 18.6 roda em uma instância EC2 dedicada, dentro da VPC da AWS. O acesso é feito por conexão TCP direta a partir de instâncias ou máquinas da mesma VPC, com a porta liberada no painel administrativo.

Host, porta, nome do banco, usuários e senhas não ficam no código nem neste repositório. Eles são informados no arquivo `.env` (ou no ambiente), conforme a seção 2.

---

### 1. Pré-requisitos

* A máquina que executa o ETL ou a API precisa estar na mesma VPC, ou em rede com rota para ela.
* A porta TCP do PostgreSQL precisa estar liberada, no painel administrativo e no grupo de segurança da EC2 do banco, para o IP ou grupo de segurança de origem.
* As credenciais de escrita e de leitura devem estar no `.env` local. O arquivo `.env` não é versionado.

---

### 2. Configuração no `.env`

Preencha as variáveis de banco com os valores fornecidos pelo administrador:

```env
SMDHC_DB_HOST=<host-privado-do-banco-na-vpc>
SMDHC_DB_PORTA=5432
SMDHC_DB_NOME=<nome-do-banco>
SMDHC_DB_SSLMODE=disable
SMDHC_DB_ESCRITA_USUARIO=<usuario-de-escrita>
SMDHC_DB_ESCRITA_SENHA=<senha-de-escrita>
SMDHC_DB_LEITURA_USUARIO=<usuario-de-leitura>
SMDHC_DB_LEITURA_SENHA=<senha-de-leitura>
```

* `SMDHC_DB_HOST`, `SMDHC_DB_NOME` e os dois usuários não têm valor padrão. Se estiverem vazios, o código recusa abrir o pool e informa qual variável falta.
* Para usar um `.env` que não está na pasta de execução, defina `SMDHC_ENV_FILE` com o caminho completo do arquivo. Sem essa variável, o código lê `.env` do diretório atual.
* Ferramentas como DataGrip ou pgAdmin usam as mesmas informações: host, porta, banco e o login escolhido.

---

### 3. Verificação de conectividade

Teste primeiro se a porta responde a partir da máquina de execução:

```bash
nc -vz <host-privado-do-banco-na-vpc> 5432
```

Depois, confira a configuração e as permissões do banco (somente leitura):

```bash
.venv/bin/smdhc-etl verificar-banco
```

---

### 4. Solução de problemas

| Sintoma | Causa provável | Ação |
| --- | --- | --- |
| `Configuração ausente: defina SMDHC_DB_HOST` (ou outra variável) | Variável vazia, ou `.env` não encontrado | Preencha a variável, ou defina `SMDHC_ENV_FILE` com o caminho do `.env`. |
| `Credencial ausente: defina SMDHC_DB_..._SENHA` | Senha não informada | Preencha a senha no `.env` ou no ambiente. |
| `nc` não conecta (timeout ou recusa) | Porta fechada no painel, no grupo de segurança ou fora da VPC | Confira a regra de entrada para a origem da conexão. |
| Conecta, mas falha na autenticação | Usuário ou senha incorretos | Confira o par usuário e senha com o administrador do banco. |

---

## Pacote `smdhc_etl`

O pacote `smdhc_etl` implementa a estrutura de ETL do Data Warehouse `dw_smdhc` (v5.1.0) — alimentado pela API-SOF v4 e pelos arquivos CSV exportados do Painel Orçamentário — e a API HTTP de leitura (`FastAPI`) sobre as **22 views** de `api_smdhc`.

Para detalhes de camadas, invariantes do banco e mapeamento de contratos, consulte:
- [docs/arquitetura.md](docs/arquitetura.md)
- [docs/contratos.md](docs/contratos.md)

### 1. Instalação (Ambiente de Desenvolvimento)

```bash
python3.14 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env
```

### 2. Variáveis de Ambiente (`Configuracao`)

Todas as variáveis utilizam o prefixo `SMDHC_` e podem ser definidas no ambiente ou no arquivo `.env`. Os segredos (`SecretStr`) só são exigidos no momento de abrir um pool de banco ou chamar a API-SOF, permitindo rodar `smdhc-etl --help` e a suíte de testes sem `.env`:

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `SMDHC_AMBIENTE` | `desenvolvimento` | Nome do ambiente de execução (`desenvolvimento`, `homologacao`, `producao`). |
| `SMDHC_FUSO` | `America/Sao_Paulo` | Fuso horário IANA usado na interpretação de datas e carimbos de tempo sem offset. |
| `SMDHC_DB_HOST` | *(nenhum — obrigatório ao abrir o pool)* | Host ou IP privado do PostgreSQL na VPC. |
| `SMDHC_DB_PORTA` | `5432` | Porta TCP do PostgreSQL. |
| `SMDHC_DB_NOME` | *(nenhum — obrigatório ao abrir o pool)* | Nome do banco de dados PostgreSQL. |
| `SMDHC_DB_SSLMODE` | `disable` | Modo SSL do `libpq` (`disable`, `allow`, `prefer`, `require`, `verify-ca`, `verify-full`). |
| `SMDHC_DB_ESCRITA_USUARIO` | *(nenhum — obrigatório ao abrir o pool de escrita)* | Usuário PostgreSQL do pool de escrita (membro de `service_role`). |
| `SMDHC_DB_ESCRITA_SENHA` | *(nenhum — `SecretStr`)* | Senha do usuário de escrita (exigida apenas ao abrir o pool de escrita). |
| `SMDHC_DB_LEITURA_USUARIO` | *(nenhum — obrigatório ao abrir o pool de leitura)* | Usuário PostgreSQL do pool de leitura da API (membro de `authenticated`, `read-only`). |
| `SMDHC_DB_LEITURA_SENHA` | *(nenhum — `SecretStr`)* | Senha do usuário de leitura (exigida apenas ao abrir o pool de leitura). |
| `SMDHC_DB_POOL_MIN` | `2` | Número mínimo de conexões mantidas em cada pool. |
| `SMDHC_DB_POOL_MAX` | `10` | Número máximo de conexões em cada pool (`>= SMDHC_DB_POOL_MIN`). |
| `SMDHC_DB_STATEMENT_TIMEOUT_MS` | `30000` | `statement_timeout` (em milissegundos) aplicado às conexões dos pools. |
| `SMDHC_SOF_API_BASE_URL` | `https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4` | URL base da API-SOF v4. |
| `SMDHC_SOF_API_TOKEN` | *(nenhum — `SecretStr`)* | Token `Bearer` da API-SOF v4 (enviado apenas no header `Authorization`). |
| `SMDHC_SOF_API_TIMEOUT_S` | `30` | Timeout HTTP por requisição à API-SOF (em segundos). |
| `SMDHC_SOF_API_MAX_TENTATIVAS` | `3` | Número máximo de tentativas por página em erros de rede, timeout, HTTP 408, 429 ou 5xx (espera exponencial de 1 s, 2 s, 4 s...). |
| `SMDHC_SOF_API_REQUISICOES_POR_SEGUNDO` | `5` | Limite de requisições por segundo à API-SOF, somando todas as requisições simultâneas. O gateway da Prefeitura responde HTTP 429 a rajadas sem espaçamento; 8 por segundo, espaçadas, foram aceitas sem 429 em teste de nov/2026. |
| `SMDHC_SOF_API_CONCORRENCIA` | `4` | Quantos pedidos da API-SOF são baixados ao mesmo tempo numa carga (por exemplo, um empenho por pedido em `liquidacoes` e `compromissosPagar`). Só o download é paralelo; a gravação segue a ordem dos pedidos. `1` volta ao modo sequencial. |
| `SMDHC_SOF_API_RODADAS_REPESCAGEM` | `3` | Rodadas de repescagem ao fim da carga: os pedidos que ficaram `ERRO_HTTP` por falha transitória são repetidos a partir da página que falhou, e a página recuperada substitui a linha `ERRO_HTTP` em `etl_requisicao`. `0` desliga. HTTP 4xx (exceto 408 e 429) não é repetido. |
| `SMDHC_SOF_API_ESPERA_REPESCAGEM_S` | `60` | Espera base, em segundos, antes de cada rodada de repescagem; a rodada *k* espera *k* × este valor. |
| `SMDHC_ESCOPO_EMPRESA` | `01` | Código da empresa PMSP de 2 dígitos considerada nas cargas. |
| `SMDHC_ESCOPO_ORGAOS` | `["08","34","78","90"]` | Lista JSON dos códigos de órgão de 2 dígitos no escopo das cargas. |
| `SMDHC_PAINEL_DIRETORIO` | `.` | Diretório padrão onde ficam os arquivos CSV exportados do Painel (`gestao-orcamentaria-*.csv`). |
| `SMDHC_API_HOST` | `127.0.0.1` | Endereço de bind do servidor HTTP FastAPI. |
| `SMDHC_API_PORTA` | `8000` | Porta TCP do servidor HTTP FastAPI. |
| `SMDHC_API_CORS_ORIGENS` | `[]` | Lista JSON de origens permitidas no middleware CORS da API. |
| `SMDHC_OPERADOR_LOCAL` | `operador-local@prefeitura.sp.gov.br` | Identificador do operador retornado por `obter_operador()` enquanto o login Entra ID não está ativo. |
| `SMDHC_DASHBOARD_CACHE_TTL_S` | `1800` | Validade, em segundos (`>= 1`), do cache em memória do catálogo de processos usado por `/v1/dashboard/processos`. Depois desse prazo, uma requisição recarrega `vw_empenho_atual` (cerca de 8 s) enquanto as demais seguem com o snapshot anterior. |
| `SMDHC_ENV_FILE` | *(nenhum — lê `.env` do diretório atual)* | Caminho completo do arquivo `.env` a ser lido. Não é um campo de `Configuracao`: é lida diretamente do ambiente por `carregar_configuracao()`. |

### 3. Comandos da CLI (`smdhc-etl`)

```bash
# Exibir ajuda geral e de cada subcomando
.venv/bin/smdhc-etl --help
.venv/bin/smdhc-etl carregar --help

# Carregar um arquivo CSV do Painel Orçamentário (UTF-8, separador ";", vírgula decimal)
.venv/bin/smdhc-etl carregar painel "/caminho/gestao-orcamentaria-dotacoes (5).csv" --data-extracao 2026-10-31

# Carregar um endpoint específico da API-SOF v4
.venv/bin/smdhc-etl carregar sof --endpoint despesas --ano 2026 --mes 10

# Executar todas as 4 ondas (ORDEM_EXECUCAO) de uma competência
.venv/bin/smdhc-etl carregar competencia --ano 2026 --mes 10 --diretorio-painel /caminho/csv

# Consultar o histórico recente em dw_smdhc.vw_qualidade_carga
.venv/bin/smdhc-etl status --ultimas 20

# Verificar integridade estrutural e permissões do banco (somente leitura)
.venv/bin/smdhc-etl verificar-banco

# Iniciar a API HTTP local em 127.0.0.1:8000
.venv/bin/smdhc-etl api servir --host 127.0.0.1 --porta 8000
```

Também é possível subir a API diretamente pelo `uvicorn` usando a factory:

```bash
.venv/bin/uvicorn --factory smdhc_etl.api.app:create_app --host 127.0.0.1 --port 8000
```

### 4. Testes e Verificação de Qualidade

```bash
# Suíte de testes (arquitetura, oráculo do DDL, contratos e especificações xfail)
.venv/bin/pytest

# Testes de integração com PostgreSQL: usam os logins do .env (criar_pool_escrita/criar_pool_leitura)
# ou, se definida, SMDHC_TEST_DATABASE_URL (login dono/superusuário, com SET ROLE). Cada teste
# termina em ROLLBACK. O banco precisa ter o DDL v5.1.0 e os papéis; nunca rode o DDL em banco com dados.
.venv/bin/pytest -m integracao -v

# Linter, formatação, tipagem estrita e contratos de camadas
.venv/bin/ruff check
.venv/bin/ruff format --check
.venv/bin/mypy src tests
.venv/bin/lint-imports
```

---

## Guia de Conexão SSH e Acesso ao Banco de Dados

Este projeto utiliza uma arquitetura segura onde o PostgreSQL 18.6 roda isolado em uma instância EC2 dedicada (ou via Docker com IP restrito), acessível externamente apenas através de túneis SSH criptografados.

---

### 1. Pré-requisitos

* Possuir a chave privada SSH (`id_etl_tunnel` ou sua chave `.pem`) com permissões restritas no seu computador/servidor:
```bash
chmod 600 ~/.ssh/id_etl_tunnel

```


* Ter as credenciais de acesso configuradas no arquivo `.env` do projeto.

---

### 2. Opção A: Criar um Túnel SSH Manual (Desenvolvimento Local)

Se você precisa conectar ferramentas como o **DataGrip**, **pgAdmin** ou rodar scripts localmente na sua máquina, abra um terminal e execute o comando de redirecionamento de porta (*Port Forwarding*):

```bash
ssh -i ~/.ssh/id_etl_tunnel -N \
  -L 127.0.0.1:54321:127.0.0.1:5432 ubuntu@<IP_PUBLICO_OU_PRIVADO_EC2_BANCO>

```

* **O que o comando faz:** Cria uma "porta mágica" `54321` no seu computador local que encaminha todo o tráfego de forma segura para a porta `5432` do PostgreSQL na EC2 remota.
* **String de Conexão (DataGrip / `.env` local):**
```text
postgresql+psycopg://etl_smdhc_user:SUA_SENHA@127.0.0.1:54321/app_production

```



---

### 3. Opção B: Configurar o Túnel SSH Persistente via `systemd` (Servidor de ETL / Produção)

Para manter o túnel ativo ininterruptamente em uma segunda instância EC2 (garantindo que o pipeline Python nunca falhe por queda de conexão), configure-o como um serviço do sistema operacional:

1. Crie o arquivo de configuração do serviço na EC2 do Python:
```bash
sudo nano /etc/systemd/system/pg-ssh-tunnel.service

```


2. Cole o conteúdo abaixo (substituindo `<IP_DA_EC2_DO_BANCO>` pelo IP real):
```ini
[Unit]
Description=Tunel SSH Persistente para PostgreSQL 18.6 (DW SMDHC)
After=network-online.target
Wants=network-online.target

[Service]
User=ubuntu
ExecStart=/usr/bin/ssh -i /home/ubuntu/.ssh/id_etl_tunnel -N \
  -o StrictHostKeyChecking=accept-new \
  -o ServerAliveInterval=30 \
  -o ServerAliveCountMax=3 \
  -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:54321:127.0.0.1:5432 ubuntu@<IP_DA_EC2_DO_BANCO>
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target

```


3. Ative e inicie o serviço:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now pg-ssh-tunnel

```


4. **Verificação de sucesso:**
```bash
sudo systemctl status pg-ssh-tunnel

```


*Critério de êxito:* O status deve retornar `Active: active (running)` em verde e a porta local `54321` deve estar escutando (`ss -tlnp | grep 54321`).

---

### 4. Configuração Integrada no `.env`

No ambiente de produção (com o túnel `systemd` ativo) ou local (com o túnel manual aberto), configure as variáveis de ambiente do back-end Python da seguinte forma:

```env
DB_HOST=127.0.0.1
DB_PORT=54321
DB_NAME=app_production
DB_USER=etl_smdhc_user
DB_PASSWORD=TroquePorUmaSenhaForte_ETL2026

```

---

## Pacote `smdhc_etl`

O pacote `smdhc_etl` implementa a estrutura de ETL do Data Warehouse `dw_smdhc` (v5.1.0) — alimentado pela API-SOF v4 e pelos arquivos JSON exportados do Painel Orçamentário — e a API HTTP de leitura (`FastAPI`) sobre as **22 views** de `api_smdhc`.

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
| `SMDHC_DB_HOST` | `127.0.0.1` | Host do PostgreSQL (padrão alinhado ao túnel SSH local). |
| `SMDHC_DB_PORTA` | `54321` | Porta do PostgreSQL (padrão alinhado ao túnel SSH local). |
| `SMDHC_DB_NOME` | `app_production` | Nome do banco de dados PostgreSQL. |
| `SMDHC_DB_SSLMODE` | `disable` | Modo SSL do `libpq` (`disable`, `allow`, `prefer`, `require`, `verify-ca`, `verify-full`). |
| `SMDHC_DB_ESCRITA_USUARIO` | `smdhc_etl` | Usuário PostgreSQL do pool de escrita (membro de `service_role`). |
| `SMDHC_DB_ESCRITA_SENHA` | *(nenhum — `SecretStr`)* | Senha do usuário de escrita (exigida apenas ao abrir o pool de escrita). |
| `SMDHC_DB_LEITURA_USUARIO` | `smdhc_api_leitura` | Usuário PostgreSQL do pool de leitura da API (membro de `authenticated`, `read-only`). |
| `SMDHC_DB_LEITURA_SENHA` | *(nenhum — `SecretStr`)* | Senha do usuário de leitura (exigida apenas ao abrir o pool de leitura). |
| `SMDHC_DB_POOL_MIN` | `2` | Número mínimo de conexões mantidas em cada pool. |
| `SMDHC_DB_POOL_MAX` | `10` | Número máximo de conexões em cada pool (`>= SMDHC_DB_POOL_MIN`). |
| `SMDHC_DB_STATEMENT_TIMEOUT_MS` | `30000` | `statement_timeout` (em milissegundos) aplicado às conexões dos pools. |
| `SMDHC_SOF_API_BASE_URL` | `https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4` | URL base da API-SOF v4. |
| `SMDHC_SOF_API_TOKEN` | *(nenhum — `SecretStr`)* | Token `Bearer` da API-SOF v4 (enviado apenas no header `Authorization`). |
| `SMDHC_SOF_API_TIMEOUT_S` | `30` | Timeout HTTP por requisição à API-SOF (em segundos). |
| `SMDHC_SOF_API_MAX_TENTATIVAS` | `3` | Número máximo de tentativas em erros de rede, HTTP 429 ou 5xx. |
| `SMDHC_SOF_API_REQUISICOES_POR_SEGUNDO` | `5` | Limite de taxa de requisições por segundo à API-SOF. |
| `SMDHC_SOF_API_CONCORRENCIA` | `4` | Número máximo de requisições concorrentes à API-SOF. |
| `SMDHC_ESCOPO_EMPRESA` | `01` | Código da empresa PMSP de 2 dígitos considerada nas cargas. |
| `SMDHC_ESCOPO_ORGAOS` | `["08","34","78","90"]` | Lista JSON dos códigos de órgão de 2 dígitos no escopo das cargas. |
| `SMDHC_PAINEL_DIRETORIO` | `.` | Diretório padrão onde ficam os arquivos JSON exportados do Painel. |
| `SMDHC_API_HOST` | `127.0.0.1` | Endereço de bind do servidor HTTP FastAPI. |
| `SMDHC_API_PORTA` | `8000` | Porta TCP do servidor HTTP FastAPI. |
| `SMDHC_API_CORS_ORIGENS` | `[]` | Lista JSON de origens permitidas no middleware CORS da API. |
| `SMDHC_OPERADOR_LOCAL` | `operador-local@prefeitura.sp.gov.br` | Identificador do operador retornado por `obter_operador()` enquanto o login Entra ID não está ativo. |

### 3. Comandos da CLI (`smdhc-etl`)

```bash
# Exibir ajuda geral e de cada subcomando
.venv/bin/smdhc-etl --help
.venv/bin/smdhc-etl carregar --help

# Carregar um arquivo JSON do Painel Orçamentário
.venv/bin/smdhc-etl carregar painel /caminho/gestao_orcamentaria_dotacoes.json --data-extracao 2026-10-31

# Carregar um endpoint específico da API-SOF v4
.venv/bin/smdhc-etl carregar sof --endpoint despesas --ano 2026 --mes 10

# Executar todas as 4 ondas (ORDEM_EXECUCAO) de uma competência
.venv/bin/smdhc-etl carregar competencia --ano 2026 --mes 10 --diretorio-painel /caminho/json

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

# Testes de integração com PostgreSQL (exige SMDHC_TEST_DATABASE_URL apontando para banco *_teste)
.venv/bin/pytest -m integracao -v

# Linter, formatação, tipagem estrita e contratos de camadas
.venv/bin/ruff check
.venv/bin/ruff format --check
.venv/bin/mypy src tests
.venv/bin/lint-imports
```

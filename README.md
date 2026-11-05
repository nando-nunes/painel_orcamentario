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
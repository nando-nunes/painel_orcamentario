"""Configuração do pacote smdhc_etl por ambiente."""

from pydantic import BaseModel, SecretStr


class Configuracao(BaseModel):
    """Configuração do pacote smdhc_etl."""

    ambiente: str = "desenvolvimento"
    fuso: str = "America/Sao_Paulo"

    db_host: str = "127.0.0.1"
    db_porta: int = 54321
    db_nome: str
    db_sslmode: str = "disable"
    db_escrita_usuario: str
    db_escrita_senha: SecretStr
    db_leitura_usuario: str
    db_leitura_senha: SecretStr
    db_pool_min: int = 2
    db_pool_max: int = 10
    db_statement_timeout_ms: int = 30000

    sof_api_base_url: str = "https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4"
    sof_api_token: SecretStr
    sof_api_timeout_s: float = 30.0
    sof_api_max_tentativas: int = 3
    sof_api_requisicoes_por_segundo: float = 5.0
    sof_api_concorrencia: int = 4

    escopo_empresa: str = "01"
    escopo_orgaos: tuple[str, ...] = ("08", "34", "78", "90")

    painel_diretorio: str | None = None
    hmac_cpf_chave: SecretStr

    api_host: str = "127.0.0.1"
    api_porta: int = 8000
    api_cors_origens: list[str] = []
    operador_local: str = "operador-local@prefeitura.sp.gov.br"


def carregar_configuracao() -> Configuracao:
    """Carrega a configuração a partir de variáveis de ambiente."""
    raise NotImplementedError("Implementação futura")

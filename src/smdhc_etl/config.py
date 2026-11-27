"""Configuração por ambiente: variáveis com prefixo ``SMDHC_`` e ``.env`` opcional.

Os dados de conexão do banco (host, nome e usuários) e os segredos não têm valor padrão no
código: ficam ``None`` até serem informados, e a exigência aparece só quando um pool é criado ou
a API-SOF é chamada. Assim ``--help`` e os testes rodam sem ``.env``, e uma configuração
incompleta falha com a mensagem do campo faltante.

O arquivo ``.env`` é lido do caminho em ``SMDHC_ENV_FILE`` (se definida) ou do diretório de
execução. Importa do pacote apenas ``smdhc_etl.errors``.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from smdhc_etl.errors import ErroConfiguracao

_PREFIXO = "SMDHC_"
_CODIGO_DOIS_DIGITOS = r"^\d{2}$"
_ARQUIVO_ENV_PADRAO = ".env"

SslMode = Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"]
"""Valores de ``sslmode`` aceitos pelo libpq."""


class Configuracao(BaseSettings):
    """Configuração do ``smdhc_etl``, lida de ``SMDHC_<CAMPO_EM_MAIUSCULAS>``.

    Valores não definidos usam os defaults abaixo. Linhas vazias (``SMDHC_DB_ESCRITA_SENHA=``)
    contam como não definidas. As variáveis do ambiente têm precedência sobre o ``.env``, e
    variáveis desconhecidas do ``.env`` são ignoradas.
    """

    model_config = SettingsConfigDict(
        env_prefix=_PREFIXO,
        env_file=_ARQUIVO_ENV_PADRAO,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        frozen=True,
    )

    # Geral
    ambiente: str = Field(default="desenvolvimento", min_length=1)
    fuso: str = "America/Sao_Paulo"

    # Banco: PostgreSQL em EC2 na VPC, acesso TCP direto (sem túnel SSH).
    # Host, nome e usuários não têm padrão: são obrigatórios ao abrir um pool.
    db_host: str | None = Field(default=None, min_length=1)
    db_porta: int = Field(default=5432, ge=1, le=65535)
    db_nome: str | None = Field(default=None, min_length=1)
    db_sslmode: SslMode = "disable"
    db_escrita_usuario: str | None = Field(default=None, min_length=1)
    db_escrita_senha: SecretStr | None = None
    db_leitura_usuario: str | None = Field(default=None, min_length=1)
    db_leitura_senha: SecretStr | None = None
    db_pool_min: int = Field(default=2, ge=1)
    db_pool_max: int = Field(default=10, ge=1)
    db_statement_timeout_ms: int = Field(default=30000, ge=1)

    # API-SOF v4
    sof_api_base_url: str = "https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4"
    sof_api_token: SecretStr | None = None
    sof_api_timeout_s: float = Field(default=30, gt=0)
    sof_api_max_tentativas: int = Field(default=3, ge=1)
    sof_api_requisicoes_por_segundo: float = Field(default=5, gt=0)
    sof_api_concorrencia: int = Field(default=4, ge=1)
    # Repescagem: ao fim da carga, os pedidos que falharam por erro transitório (rede, timeout,
    # HTTP 408, 429 ou 5xx) são repetidos a partir da página que falhou, em até N rodadas. Antes
    # da rodada k, o pipeline espera k * espera_s segundos (a API-SOF tem quedas de minutos).
    sof_api_rodadas_repescagem: int = Field(default=3, ge=0)
    sof_api_espera_repescagem_s: float = Field(default=60, ge=0)

    # Escopo das cargas
    escopo_empresa: str = Field(default="01", pattern=_CODIGO_DOIS_DIGITOS)
    escopo_orgaos: tuple[str, ...] = Field(default=("08", "34", "78", "90"), min_length=1)

    # Arquivos
    painel_diretorio: Path = Path(".")

    # API HTTP: só em 127.0.0.1 nesta fase, sem login
    api_host: str = Field(default="127.0.0.1", min_length=1)
    api_porta: int = Field(default=8000, ge=1, le=65535)
    api_cors_origens: list[str] = Field(default_factory=list)
    operador_local: str = Field(default="operador-local@prefeitura.sp.gov.br", min_length=1)
    # Validade, em segundos, do cache em memória do catálogo de processos (tela Processo SEI).
    dashboard_cache_ttl_s: float = Field(default=1800, ge=1)

    @field_validator("db_escrita_senha", "db_leitura_senha", "sof_api_token", mode="before")
    @classmethod
    def _segredo_vazio_vira_ausente(cls, valor: object) -> object:
        """Trata segredo vazio como não informado."""
        if isinstance(valor, SecretStr):
            return valor if valor.get_secret_value() else None
        return None if valor == "" else valor

    @field_validator("fuso")
    @classmethod
    def _fuso_existente(cls, valor: str) -> str:
        """Exige um fuso IANA presente no banco de fusos do sistema."""
        try:
            ZoneInfo(valor)
        except (KeyError, ValueError, OSError):  # KeyError: ZoneInfoNotFoundError
            raise ValueError("fuso IANA desconhecido") from None
        return valor

    @field_validator("sof_api_base_url")
    @classmethod
    def _url_http(cls, valor: str) -> str:
        """Exige URL ``http(s)://`` e remove a barra final para facilitar a composição."""
        resto = valor.removeprefix("https://").removeprefix("http://")
        if resto == valor or not resto.strip("/"):
            raise ValueError("a URL deve começar com https:// ou http://")
        return valor.rstrip("/")

    @field_validator("escopo_orgaos")
    @classmethod
    def _orgaos_dois_digitos(cls, valor: tuple[str, ...]) -> tuple[str, ...]:
        """Exige códigos de órgão com dois dígitos, sem repetição."""
        if any(len(o) != 2 or not o.isascii() or not o.isdigit() for o in valor):
            raise ValueError("cada órgão deve ter exatamente dois dígitos (por exemplo, '08')")
        if len(set(valor)) != len(valor):
            raise ValueError("órgãos repetidos")
        return valor

    @model_validator(mode="after")
    def _pool_min_ate_max(self) -> Configuracao:
        """Exige ``db_pool_min <= db_pool_max``."""
        if self.db_pool_min > self.db_pool_max:
            raise ValueError("db_pool_min não pode ser maior que db_pool_max")
        return self

    def host_banco(self) -> str:
        """Devolve o host do PostgreSQL.

        Raises:
            ErroConfiguracao: se ``SMDHC_DB_HOST`` não foi informada.
        """
        return _exigir_texto(self.db_host, "DB_HOST")

    def nome_banco(self) -> str:
        """Devolve o nome do banco de dados.

        Raises:
            ErroConfiguracao: se ``SMDHC_DB_NOME`` não foi informada.
        """
        return _exigir_texto(self.db_nome, "DB_NOME")

    def usuario_escrita(self) -> str:
        """Devolve o usuário do pool de escrita.

        Raises:
            ErroConfiguracao: se ``SMDHC_DB_ESCRITA_USUARIO`` não foi informada.
        """
        return _exigir_texto(self.db_escrita_usuario, "DB_ESCRITA_USUARIO")

    def usuario_leitura(self) -> str:
        """Devolve o usuário do pool de leitura.

        Raises:
            ErroConfiguracao: se ``SMDHC_DB_LEITURA_USUARIO`` não foi informada.
        """
        return _exigir_texto(self.db_leitura_usuario, "DB_LEITURA_USUARIO")

    def credenciais_escrita(self) -> tuple[str, str]:
        """Devolve ``(usuário, senha)`` do login de escrita do ETL.

        Raises:
            ErroConfiguracao: se o usuário ou ``SMDHC_DB_ESCRITA_SENHA`` não foi informado.
        """
        senha = _exigir(self.db_escrita_senha, "DB_ESCRITA_SENHA")
        return self.usuario_escrita(), senha

    def credenciais_leitura(self) -> tuple[str, str]:
        """Devolve ``(usuário, senha)`` do login de leitura da API.

        Raises:
            ErroConfiguracao: se o usuário ou ``SMDHC_DB_LEITURA_SENHA`` não foi informada.
        """
        senha = _exigir(self.db_leitura_senha, "DB_LEITURA_SENHA")
        return self.usuario_leitura(), senha

    def token_sof(self) -> str:
        """Devolve o token da API-SOF, para o header ``Authorization: Bearer``.

        Raises:
            ErroConfiguracao: se ``SMDHC_SOF_API_TOKEN`` não foi informado.
        """
        return _exigir(self.sof_api_token, "SOF_API_TOKEN")


def _exigir_texto(valor: str | None, variavel: str) -> str:
    """Devolve o valor ou levanta ``ErroConfiguracao`` citando só o nome da variável."""
    if valor is None:
        raise ErroConfiguracao(
            f"Configuração ausente: defina {_PREFIXO}{variavel} no ambiente ou no arquivo .env."
        )
    return valor


def _exigir(segredo: SecretStr | None, variavel: str) -> str:
    """Revela o segredo ou levanta ``ErroConfiguracao`` citando só o nome da variável."""
    if segredo is None:
        raise ErroConfiguracao(
            f"Credencial ausente: defina {_PREFIXO}{variavel} no ambiente ou no arquivo .env."
        )
    return segredo.get_secret_value()


def caminho_arquivo_env() -> str:
    """Caminho do ``.env`` lido por ``carregar_configuracao``.

    Usa ``SMDHC_ENV_FILE`` quando definida. Sem ela, usa ``.env`` no diretório de execução.

    Raises:
        ErroConfiguracao: se ``SMDHC_ENV_FILE`` aponta para um arquivo que não existe.
    """
    informado = os.environ.get(f"{_PREFIXO}ENV_FILE", "").strip()
    if not informado:
        return _ARQUIVO_ENV_PADRAO
    if not Path(informado).is_file():
        raise ErroConfiguracao(f"{_PREFIXO}ENV_FILE aponta para um arquivo inexistente.")
    return informado


def carregar_configuracao() -> Configuracao:
    """Lê a configuração do ambiente e do arquivo ``.env`` indicado por ``caminho_arquivo_env``.

    Raises:
        ErroConfiguracao: se algum valor for inválido ou se ``SMDHC_ENV_FILE`` não existir. A
            mensagem lista os campos e os motivos, sem repetir os valores informados (podem ser
            segredos).
    """
    arquivo = caminho_arquivo_env()
    try:
        return Configuracao(_env_file=arquivo)
    except ValidationError as erro:
        problemas = "; ".join(
            (f"{_PREFIXO}{'.'.join(str(p) for p in e['loc']).upper()}: " if e["loc"] else "")
            + e["msg"].removeprefix("Value error, ")
            for e in erro.errors(include_input=False, include_url=False, include_context=False)
        )
        raise ErroConfiguracao(f"Configuração inválida: {problemas}") from None

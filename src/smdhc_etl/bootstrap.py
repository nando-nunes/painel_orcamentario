"""Composição da aplicação: cria pools, repositórios, serviços e pipelines.

Expõe dois contextos independentes:

- ``ContextoApi``: usado pela API HTTP (somente leitura, sem credencial nem pool de escrita).
- ``ContextoEtl``: usado pela CLI ``smdhc-etl`` para executar cargas, consultar status e verificar
  o banco.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Protocol

from smdhc_etl.audit import GerenciadorAuditoria, RegistradorCarga
from smdhc_etl.config import Configuracao, carregar_configuracao
from smdhc_etl.db.pools import PoolConexoes, criar_pool_escrita, criar_pool_leitura
from smdhc_etl.db.repositorios.leitura import RepositorioLeitura, RepositorioLeituraPsycopg
from smdhc_etl.db.schema_api import EspecView
from smdhc_etl.db.uow import UnidadeDeTrabalho, UnidadeDeTrabalhoPsycopg
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.enums import OrigemDado
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.domain.tipos import Competencia
from smdhc_etl.errors import ErroIntegridadeInterna
from smdhc_etl.extractors.base import Extrator
from smdhc_etl.extractors.painel_json import LeitorArquivoPainel
from smdhc_etl.extractors.sof_api import ClienteSofApi
from smdhc_etl.pipelines.base import PedidoCarga, Pipeline
from smdhc_etl.pipelines.orquestrador import ORDEM_EXECUCAO, PIPELINES
from smdhc_etl.pipelines.planejamento import PlanejadorRequisicoes, PlanejadorRequisicoesSof
from smdhc_etl.services.cadastro_contratos import (
    Operador,
    ServicoCadastroContratos,
    ServicoCadastroContratosPadrao,
)
from smdhc_etl.services.leitura import ServicoLeitura, ServicoLeituraPadrao

__all__ = [
    "ContextoApi",
    "ContextoEtl",
    "PoolGerenciavel",
    "criar_contexto_api",
    "criar_contexto_etl",
]


class PoolGerenciavel(Protocol):
    """Protocolo mínimo de ciclo de vida de um pool de conexões usado pelo ``lifespan``."""

    def open(self, wait: bool = False, timeout: float = 30.0) -> None:
        """Abre o pool de conexões."""
        ...

    def close(self, timeout: float = 5.0) -> None:
        """Fecha o pool de conexões."""
        ...


class _RepositorioLeituraTardio:
    """Repositório de leitura que adia a exigência de credencial até o momento do I/O.

    Permite subir a aplicação ou inspecionar o OpenAPI e ``/saude`` sem ``.env``, mantendo a
    exigência de ``SMDHC_DB_LEITURA_SENHA`` quando ``verificar_conexao`` é chamado.
    """

    def __init__(self, cfg: Configuracao) -> None:
        self._cfg = cfg

    def __repr__(self) -> str:
        return f"{type(self).__name__}(db_host={self._cfg.db_host!r})"

    def listar(
        self,
        view: EspecView,
        filtros: Mapping[str, Any],
        ordenar_por: Sequence[str],
        limite: int,
        deslocamento: int,
    ) -> list[dict[str, Any]]:
        raise NotImplementedError("A leitura das views no banco ainda não foi implementada.")

    def contar(self, view: EspecView, filtros: Mapping[str, Any]) -> int:
        raise NotImplementedError("A contagem das views no banco ainda não foi implementada.")

    def verificar_conexao(self) -> None:
        self._cfg.credenciais_leitura()
        raise NotImplementedError("A verificação de conexão ainda não foi implementada.")


@dataclass
class ContextoApi:
    """Dependências da API HTTP de leitura (sem acesso a credenciais ou pool de escrita).

    Attributes:
        cfg: configuração carregada do ambiente.
        servico_leitura: serviço que lista e descreve as 22 views de ``api_smdhc``.
        operador_local: operador retornado por ``obter_operador`` nesta fase.
        pool_leitura: pool de conexões somente leitura, aberto no ``lifespan`` com ``wait=False``.
    """

    cfg: Configuracao
    servico_leitura: ServicoLeitura
    operador_local: Operador
    pool_leitura: PoolGerenciavel | None = None

    def abrir(self) -> None:
        """Abre o pool de leitura sem bloquear a subida da aplicação (``wait=False``)."""
        if self.pool_leitura is not None:
            self.pool_leitura.open(wait=False)

    def fechar(self) -> None:
        """Fecha o pool de leitura no encerramento da aplicação."""
        if self.pool_leitura is not None:
            self.pool_leitura.close()


@dataclass
class ContextoEtl:
    """Dependências compostas para execução dos pipelines de ETL e comandos da CLI.

    Attributes:
        cfg: configuração carregada do ambiente.
        registrador: gerenciador de auditoria do ciclo de vida das cargas.
        fabrica_uow: fábrica de unidades de trabalho sobre o pool de escrita.
        extratores: extratores indexados por ``OrigemDado`` (``SOF_API`` e ``PAINEL``).
        planejador: planejador de requisições da API-SOF v4.
        pipelines: instâncias de ``Pipeline`` indexadas pelos 28 ``Endpoint`` em escopo.
        servico_cadastro: serviço de cadastro manual de contratos (Regra 6).
        servico_leitura: serviço de leitura das views públicas.
        pool_escrita: pool de escrita do ETL, quando a credencial de escrita está configurada.
        pool_leitura: pool de leitura, quando a credencial de leitura está configurada.
    """

    cfg: Configuracao
    registrador: RegistradorCarga
    fabrica_uow: Callable[[], UnidadeDeTrabalho]
    extratores: Mapping[OrigemDado, Extrator]
    planejador: PlanejadorRequisicoes
    pipelines: Mapping[Endpoint, Pipeline]
    servico_cadastro: ServicoCadastroContratos
    servico_leitura: ServicoLeitura
    pool_escrita: PoolConexoes | None = None
    pool_leitura: PoolConexoes | None = None

    def obter_pipeline(self, endpoint: Endpoint) -> Pipeline:
        """Devolve o pipeline responsável por ``endpoint``.

        Raises:
            ErroIntegridadeInterna: se ``endpoint`` não pertence ao escopo da Fase 1.
        """
        pipeline = self.pipelines.get(endpoint)
        if pipeline is None:
            raise ErroIntegridadeInterna(
                f"O endpoint {endpoint.value!r} não possui pipeline registrado no escopo da Fase 1."
            )
        return pipeline

    def executar_pedido(self, pedido: PedidoCarga) -> ResumoCarga:
        """Executa o pipeline correspondente a ``pedido.endpoint``."""
        return self.obter_pipeline(pedido.endpoint).executar(pedido)

    def carregar_competencia(self, competencia: Competencia) -> list[ResumoCarga]:
        """Executa a carga completa de uma competência seguindo ``ORDEM_EXECUCAO`` (stub).

        Raises:
            NotImplementedError: sempre, nesta fase.
        """
        _ = (competencia, ORDEM_EXECUCAO)
        raise NotImplementedError(
            "A orquestração completa de competência não está implementada nesta fase."
        )

    def consultar_status(
        self, *, id_carga: int | None = None, ultimas: int = 10
    ) -> list[dict[str, Any]]:
        """Consulta ``dw_smdhc.vw_qualidade_carga`` para o subcomando ``status`` (stub).

        Raises:
            NotImplementedError: sempre, nesta fase.
        """
        _ = (id_carga, ultimas)
        raise NotImplementedError(
            "A consulta de status de cargas não está implementada nesta fase."
        )

    def verificar_banco(self) -> dict[str, Any]:
        """Confere endpoints, views, membros ``-1`` e permissões do banco (stub).

        Raises:
            NotImplementedError: sempre, nesta fase.
        """
        raise NotImplementedError("A verificação do banco não está implementada nesta fase.")

    def fechar(self) -> None:
        """Fecha os pools de conexão criados no contexto."""
        if self.pool_escrita is not None:
            self.pool_escrita.close()
        if self.pool_leitura is not None:
            self.pool_leitura.close()


def criar_contexto_api(cfg: Configuracao | None = None) -> ContextoApi:
    """Compõe o ``ContextoApi`` a partir de ``cfg`` (ou do ambiente).

    Se ``db_leitura_senha`` estiver configurada, cria o pool de leitura com ``open=False`` para que
    o ``lifespan`` do FastAPI o abra com ``open(wait=False)``. Se a senha não estiver definida,
    mantém ``pool_leitura=None`` e usa um repositório tardio para que ``/saude``, ``/v1/views`` e
    ``/docs`` funcionem sem ``.env``.
    """
    config = cfg if cfg is not None else carregar_configuracao()
    pool_leitura: PoolConexoes | None = None
    repositorio: RepositorioLeitura
    if config.db_leitura_senha is not None:
        pool_leitura = criar_pool_leitura(config)
        repositorio = RepositorioLeituraPsycopg(pool_leitura)
    else:
        repositorio = _RepositorioLeituraTardio(config)
    servico_leitura = ServicoLeituraPadrao(repositorio)
    operador = Operador(identificador=config.operador_local)
    return ContextoApi(
        cfg=config,
        servico_leitura=servico_leitura,
        operador_local=operador,
        pool_leitura=pool_leitura,
    )


def criar_contexto_etl(cfg: Configuracao | None = None) -> ContextoEtl:
    """Compõe o ``ContextoEtl`` ligando extratores, planejador, auditoria e todos os pipelines."""
    config = cfg if cfg is not None else carregar_configuracao()
    pool_escrita: PoolConexoes | None = None
    if config.db_escrita_senha is not None:
        pool_escrita = criar_pool_escrita(config)

    def _criar_uow() -> UnidadeDeTrabalho:
        pool = pool_escrita if pool_escrita is not None else criar_pool_escrita(config)
        return UnidadeDeTrabalhoPsycopg(pool)

    pool_leitura: PoolConexoes | None = None
    repositorio_leitura: RepositorioLeitura
    if config.db_leitura_senha is not None:
        pool_leitura = criar_pool_leitura(config)
        repositorio_leitura = RepositorioLeituraPsycopg(pool_leitura)
    else:
        repositorio_leitura = _RepositorioLeituraTardio(config)

    registrador = GerenciadorAuditoria(_criar_uow)
    extratores: Mapping[OrigemDado, Extrator] = MappingProxyType(
        {
            OrigemDado.SOF_API: ClienteSofApi(config),
            OrigemDado.PAINEL: LeitorArquivoPainel(config),
        }
    )
    planejador = PlanejadorRequisicoesSof(
        cod_empresa=config.escopo_empresa,
        orgaos=config.escopo_orgaos,
    )

    instancias_por_classe: dict[type[Pipeline], Pipeline] = {}
    mapa_pipelines: dict[Endpoint, Pipeline] = {}
    for endpoint, classe_pipeline in PIPELINES.items():
        instancia = instancias_por_classe.get(classe_pipeline)
        if instancia is None:
            # Todas as classes concretas de PIPELINES herdam de PipelineBase.
            instancia = classe_pipeline(  # type: ignore[call-arg]
                registrador=registrador,
                fabrica_uow=_criar_uow,
                extratores=extratores,
                planejador=planejador,
                cod_empresa_escopo=config.escopo_empresa,
            )
            instancias_por_classe[classe_pipeline] = instancia
        mapa_pipelines[endpoint] = instancia

    servico_cadastro = ServicoCadastroContratosPadrao(_criar_uow, registrador=registrador)
    servico_leitura = ServicoLeituraPadrao(repositorio_leitura)
    return ContextoEtl(
        cfg=config,
        registrador=registrador,
        fabrica_uow=_criar_uow,
        extratores=extratores,
        planejador=planejador,
        pipelines=MappingProxyType(mapa_pipelines),
        servico_cadastro=servico_cadastro,
        servico_leitura=servico_leitura,
        pool_escrita=pool_escrita,
        pool_leitura=pool_leitura,
    )

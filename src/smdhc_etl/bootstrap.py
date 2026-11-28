"""Composição da aplicação: cria pools, repositórios, serviços e pipelines.

Expõe dois contextos independentes:

- ``ContextoApi``: usado pela API HTTP (somente leitura, sem credencial nem pool de escrita).
- ``ContextoEtl``: usado pela CLI ``smdhc-etl`` para executar cargas, consultar status e verificar
  o banco.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Protocol

from smdhc_etl.audit import GerenciadorAuditoria, RegistradorCarga
from smdhc_etl.config import Configuracao, carregar_configuracao
from smdhc_etl.db.pools import PoolConexoes, criar_pool_escrita, criar_pool_leitura
from smdhc_etl.db.repositorios.consultas import RepositorioConsultas, RepositorioConsultasPsycopg
from smdhc_etl.db.repositorios.dashboard import (
    RepositorioDashboardPsycopg,
    RepositorioFornecedoresPsycopg,
    RepositorioProcessosPsycopg,
)
from smdhc_etl.db.repositorios.leitura import RepositorioLeitura, RepositorioLeituraPsycopg
from smdhc_etl.db.schema_api import EspecView
from smdhc_etl.db.uow import UnidadeDeTrabalho, UnidadeDeTrabalhoPsycopg
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.enums import FinalidadeRequisicao, OrigemDado
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.domain.tipos import Competencia
from smdhc_etl.errors import ErroConfiguracao, ErroIntegridadeInterna
from smdhc_etl.extractors.base import Extrator
from smdhc_etl.extractors.painel_csv import LeitorArquivoPainel
from smdhc_etl.extractors.sof_api import ClienteSofApi
from smdhc_etl.pipelines.base import PedidoCarga, Pipeline
from smdhc_etl.pipelines.orquestrador import (
    PIPELINES,
    executar_competencia,
    localizar_arquivos_painel,
)
from smdhc_etl.pipelines.planejamento import PlanejadorRequisicoes, PlanejadorRequisicoesSof
from smdhc_etl.services.cadastro_contratos import (
    Operador,
    ServicoCadastroContratos,
    ServicoCadastroContratosPadrao,
)
from smdhc_etl.services.dashboard import ServicoDashboard, ServicoDashboardPadrao
from smdhc_etl.services.leitura import ServicoLeitura, ServicoLeituraPadrao
from smdhc_etl.services.painel_cargas import ServicoPainelCargas, ServicoPainelCargasPadrao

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
    """Repositório de leitura usado quando não há credencial de leitura configurada.

    Permite subir a aplicação ou inspecionar o OpenAPI e ``/saude`` sem ``.env``. Toda leitura
    exige ``SMDHC_DB_LEITURA_SENHA`` e, sem ela, levanta ``ErroConfiguracao`` (a API responde
    503); a mensagem cita só o nome da variável.
    """

    def __init__(self, cfg: Configuracao) -> None:
        self._cfg = cfg

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def _exigir_credencial(self) -> ErroConfiguracao:
        self._cfg.credenciais_leitura()
        return ErroConfiguracao(  # pragma: no cover - a credencial ausente já levantou acima
            "O repositório de leitura foi criado sem credencial; recrie o contexto da API."
        )

    def listar(
        self,
        view: EspecView,
        filtros: Mapping[str, Any],
        ordenar_por: Sequence[str],
        limite: int,
        deslocamento: int,
    ) -> list[dict[str, Any]]:
        _ = (view, filtros, ordenar_por, limite, deslocamento)
        raise self._exigir_credencial()

    def contar(self, view: EspecView, filtros: Mapping[str, Any]) -> int:
        _ = (view, filtros)
        raise self._exigir_credencial()

    def verificar_conexao(self) -> None:
        raise self._exigir_credencial()


class _PoolTardio:
    """Abre o pool de escrita do ETL na primeira vez que alguém precisa de conexão.

    Sem a credencial de escrita, ``obter`` levanta ``ErroConfiguracao`` (pela mesma regra de
    ``criar_pool_escrita``). O pool é aberto com ``wait=True``: um banco inacessível falha logo,
    com o erro do pool, em vez de na primeira consulta.
    """

    def __init__(self, cfg: Configuracao, pool: PoolConexoes | None) -> None:
        self._cfg = cfg
        self._pool = pool

    def __repr__(self) -> str:
        return f"{type(self).__name__}(pool_criado={self._pool is not None})"

    def obter(self) -> PoolConexoes:
        if self._pool is None:
            self._pool = criar_pool_escrita(self._cfg)
        if self._pool.closed:
            self._pool.open(wait=True)
        return self._pool

    @property
    def pool(self) -> PoolConexoes | None:
        return self._pool


@dataclass
class ContextoApi:
    """Dependências da API HTTP de leitura (sem acesso a credenciais ou pool de escrita).

    Attributes:
        cfg: configuração carregada do ambiente.
        servico_leitura: serviço que lista e descreve as 22 views de ``api_smdhc``.
        operador_local: operador retornado por ``obter_operador`` nesta fase.
        pool_leitura: pool de conexões somente leitura, aberto no ``lifespan`` com ``wait=False``.
        servico_painel: painel de cargas do ETL, que lê ``dw_smdhc`` pelo pool de escrita.
        servico_dashboard: Visão Executiva (``/v1/dashboard``), sobre o pool de leitura; ``None``
            sem a credencial de leitura.
    """

    cfg: Configuracao
    servico_leitura: ServicoLeitura
    operador_local: Operador
    pool_leitura: PoolGerenciavel | None = None
    servico_painel: ServicoPainelCargas | None = None
    servico_dashboard: ServicoDashboard | None = None
    _pool_tardio_painel: _PoolTardio | None = None

    def abrir(self) -> None:
        """Abre o pool de leitura sem bloquear a subida da aplicação (``wait=False``)."""
        if self.pool_leitura is not None:
            self.pool_leitura.open(wait=False)

    def fechar(self) -> None:
        """Fecha o pool de leitura no encerramento da aplicação."""
        if self._pool_tardio_painel is not None and self._pool_tardio_painel.pool is not None:
            self._pool_tardio_painel.pool.close()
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
        consultas: leituras do ETL em ``dw_smdhc`` (planejamento, status e verificação).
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
    consultas: RepositorioConsultas | None = None
    pool_escrita: PoolConexoes | None = None
    pool_leitura: PoolConexoes | None = None
    _pool_tardio: _PoolTardio | None = None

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

    def carregar_competencia(
        self,
        competencia: Competencia,
        *,
        diretorio_painel: Path | None = None,
        finalidade: FinalidadeRequisicao = FinalidadeRequisicao.PUBLICACAO,
    ) -> list[ResumoCarga]:
        """Executa a carga completa de uma competência seguindo ``ORDEM_EXECUCAO``.

        Os CSVs do PAINEL são procurados em ``diretorio_painel`` (ou em
        ``Configuracao.painel_diretorio``); os que não existem são pulados.

        Raises:
            ErroCarga: se o diretório do PAINEL não existe.
        """
        diretorio = diretorio_painel if diretorio_painel is not None else self.cfg.painel_diretorio
        return executar_competencia(
            self.pipelines,
            competencia,
            arquivos_painel=localizar_arquivos_painel(diretorio),
            finalidade=finalidade,
        )

    def _exigir_consultas(self) -> RepositorioConsultas:
        if self.consultas is None:
            self.cfg.credenciais_escrita()
            raise ErroConfiguracao(  # pragma: no cover - a credencial ausente já levantou acima
                "O contexto do ETL foi criado sem acesso ao banco."
            )
        return self.consultas

    def consultar_status(
        self, *, id_carga: int | None = None, ultimas: int = 10
    ) -> list[dict[str, Any]]:
        """Consulta ``dw_smdhc.vw_qualidade_carga`` para o subcomando ``status``.

        Raises:
            ErroConfiguracao: se a credencial de escrita do ETL não está configurada.
        """
        return self._exigir_consultas().consultar_status(id_carga=id_carga, ultimas=ultimas)

    def verificar_banco(self) -> dict[str, Any]:
        """Confere endpoints, views, membros ``-1`` e permissões do banco (só leitura).

        Raises:
            ErroConfiguracao: se a credencial de escrita do ETL não está configurada.
        """
        return self._exigir_consultas().verificar_banco(usuario_leitura=self.cfg.usuario_leitura())

    def fechar(self) -> None:
        """Fecha o cliente HTTP da API-SOF e os pools de conexão criados no contexto."""
        for extrator in self.extratores.values():
            fechar_extrator = getattr(extrator, "fechar", None)
            if callable(fechar_extrator):
                fechar_extrator()
        pool_tardio = self._pool_tardio.pool if self._pool_tardio is not None else None
        if pool_tardio is not None and pool_tardio is not self.pool_escrita:
            pool_tardio.close()
        if self.pool_escrita is not None:
            self.pool_escrita.close()
        if self.pool_leitura is not None:
            self.pool_leitura.close()


def criar_contexto_api(cfg: Configuracao | None = None) -> ContextoApi:
    """Compõe o ``ContextoApi`` a partir de ``cfg`` (ou do ambiente).

    Se ``db_leitura_senha`` estiver configurada, cria o pool de leitura com ``open=False`` para que
    o ``lifespan`` do FastAPI o abra com ``open(wait=False)``. Se a senha não estiver definida,
    mantém ``pool_leitura=None`` e usa um repositório tardio para que ``/saude``, ``/v1/views`` e
    ``/docs`` funcionem sem ``.env``. O ``ServicoDashboard`` usa o mesmo pool de leitura, nos três
    repositórios (Visão Executiva, Processo SEI e Fornecedores). A validade do cache do catálogo
    vem de ``dashboard_cache_ttl_s`` e a data de referência dos contratos do fornecedor, de
    ``fuso``; sem a senha, o serviço fica ``None`` e ``/v1/dashboard/*`` responde 503.
    """
    config = cfg if cfg is not None else carregar_configuracao()
    pool_leitura: PoolConexoes | None = None
    repositorio: RepositorioLeitura
    servico_dashboard: ServicoDashboard | None = None
    if config.db_leitura_senha is not None:
        pool_leitura = criar_pool_leitura(config)
        repositorio = RepositorioLeituraPsycopg(pool_leitura)
        servico_dashboard = ServicoDashboardPadrao(
            RepositorioDashboardPsycopg(pool_leitura),
            RepositorioProcessosPsycopg(pool_leitura),
            RepositorioFornecedoresPsycopg(pool_leitura),
            ttl_cache_s=config.dashboard_cache_ttl_s,
            fuso=config.fuso,
        )
    else:
        repositorio = _RepositorioLeituraTardio(config)
    servico_leitura = ServicoLeituraPadrao(repositorio)
    pool_tardio_painel = _PoolTardio(config, None)
    servico_painel = ServicoPainelCargasPadrao(
        RepositorioConsultasPsycopg(pool_tardio_painel.obter)
    )
    operador = Operador(identificador=config.operador_local)
    return ContextoApi(
        cfg=config,
        servico_leitura=servico_leitura,
        operador_local=operador,
        pool_leitura=pool_leitura,
        servico_painel=servico_painel,
        servico_dashboard=servico_dashboard,
        _pool_tardio_painel=pool_tardio_painel,
    )


def criar_contexto_etl(cfg: Configuracao | None = None) -> ContextoEtl:
    """Compõe o ``ContextoEtl`` ligando extratores, planejador, auditoria e todos os pipelines.

    Não conecta: o pool de escrita é aberto na primeira unidade de trabalho ou consulta. Sem a
    credencial de escrita, o contexto é criado mesmo assim (``--help`` e os testes não precisam
    de ``.env``), e a primeira operação no banco levanta ``ErroConfiguracao``.
    """
    config = cfg if cfg is not None else carregar_configuracao()
    pool_escrita: PoolConexoes | None = None
    if config.db_escrita_senha is not None:
        pool_escrita = criar_pool_escrita(config)
    pool_tardio = _PoolTardio(config, pool_escrita)

    def _criar_uow() -> UnidadeDeTrabalho:
        return UnidadeDeTrabalhoPsycopg(pool_tardio.obter())

    consultas: RepositorioConsultas | None = None
    if pool_escrita is not None:
        consultas = RepositorioConsultasPsycopg(pool_tardio.obter)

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
        fonte=consultas,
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
                fuso=config.fuso,
                diretorio_painel=config.painel_diretorio,
                rodadas_repescagem=config.sof_api_rodadas_repescagem,
                espera_repescagem_s=config.sof_api_espera_repescagem_s,
                concorrencia=config.sof_api_concorrencia,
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
        consultas=consultas,
        pool_escrita=pool_escrita,
        pool_leitura=pool_leitura,
        _pool_tardio=pool_tardio,
    )

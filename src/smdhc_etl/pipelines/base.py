"""Contratos dos pipelines: ``PedidoCarga``, ``Pipeline`` e a base ``PipelineBase``.

``PedidoCarga`` descreve **o que** carregar (um endpoint, a competência e, nas fontes de arquivo, o
arquivo). ``Pipeline`` é o contrato de quem sabe **como** carregar um grupo de endpoints.
Os dois ficam aqui, e não em ``domain/modelos.py``, porque pertencem à camada de orquestração.
``PipelineBase`` só guarda as dependências que todos os pipelines por domínio recebem, para que
as classes concretas não repitam o construtor.

Decisões que o plano ou o DDL não fixam
---------------------------------------
- **Arquivo** (coerente com ``PedidoExtracao``): obrigatório quando o método do endpoint em
  ``ESPECIFICACOES`` é ``FILE`` e proibido quando é ``GET``.
- **Data de extração** (``data_extracao``): só faz sentido nos JSONs do PAINEL (``FILE``), onde a
  competência vem da data de extração. É opcional: se faltar, o pipeline a deriva do arquivo
  (por exemplo do nome ou do conteúdo) antes de transformar; essa derivação não é feita aqui.
  Em endpoints ``GET`` o campo é aceito e ignorado.
- **Competência obrigatória**: **não** é imposta aqui. Os endpoints de ``ESPECIFICACOES`` não
  permitem uma regra única: 30 dos 33 têm ``chave_ano``, mas só 7 têm também ``chave_mes``;
  três (``credores``, ``movimentoCartoesDeDespesa`` e ``cartoesDeDespesas``) não têm ``chave_ano``
  e não dependem de competência; e nos JSONs do PAINEL a competência pode vir da data de extração.
  Pendência: quem planeja as requisições (``PlanejadorRequisicoes``, Task 10.2) deve recusar
  ``competencia is None`` nos endpoints cujos parâmetros obrigatórios incluem ano ou mês, e o
  pipeline deve recusá-la quando não puder derivá-la de ``data_extracao``.
- **Finalidade**: ``PUBLICACAO`` por padrão; só cargas de publicação alimentam as views canônicas.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path
from typing import ClassVar, Protocol

from pydantic import BaseModel, ConfigDict, model_validator

from smdhc_etl.audit import RegistradorCarga
from smdhc_etl.db.uow import UnidadeDeTrabalho
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.enums import FinalidadeRequisicao, MetodoRequisicao, OrigemDado
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.domain.tipos import Competencia
from smdhc_etl.extractors.base import Extrator
from smdhc_etl.pipelines.planejamento import PlanejadorRequisicoes

__all__ = ["PedidoCarga", "Pipeline", "PipelineBase"]


class PedidoCarga(BaseModel):
    """O que carregar: um endpoint, a competência e, nas fontes de arquivo, o arquivo.

    - ``endpoint``: endpoint (ou fonte de arquivo) a carregar.
    - ``competencia``: mês de competência; ``None`` para endpoints sem competência ou quando o
      pipeline a deriva de ``data_extracao`` (ver a docstring do módulo sobre a pendência).
    - ``arquivo``: JSON de entrada; obrigatório no método ``FILE`` e proibido no método ``GET``.
    - ``data_extracao``: data de extração do JSON do PAINEL; opcional (derivada depois quando
      falta) e ignorada em ``GET``.
    - ``finalidade``: finalidade das requisições da carga.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    endpoint: Endpoint
    competencia: Competencia | None = None
    arquivo: Path | None = None
    data_extracao: date | None = None
    finalidade: FinalidadeRequisicao = FinalidadeRequisicao.PUBLICACAO

    @model_validator(mode="after")
    def _validar_arquivo(self) -> PedidoCarga:
        metodo = ESPECIFICACOES[self.endpoint].metodo
        if metodo is MetodoRequisicao.FILE and self.arquivo is None:
            raise ValueError(f"o endpoint {self.endpoint.value} é de arquivo e exige 'arquivo'")
        if metodo is MetodoRequisicao.GET and self.arquivo is not None:
            raise ValueError(f"o endpoint {self.endpoint.value} é da API e não aceita 'arquivo'")
        return self


class Pipeline(Protocol):
    """Carrega um grupo de endpoints: do pedido até a carga finalizada.

    ``endpoints`` é o conjunto de endpoints que a classe atende (atributo de classe, lido sem
    instanciar); ``PIPELINES`` em ``pipelines/orquestrador.py`` mapeia cada endpoint para a classe
    cujo ``endpoints`` o contém, e cada endpoint de ``escopo_fase1`` tem exatamente uma.
    """

    endpoints: ClassVar[frozenset[Endpoint]]

    def executar(self, pedido: PedidoCarga) -> ResumoCarga:
        """Executa a carga do ``pedido`` e devolve o resumo da carga finalizada.

        Fluxo esperado (cada etapa é detalhada na classe concreta; nada é implementado aqui):

        1. **Planejar**: validar que ``pedido.endpoint`` está em ``endpoints`` e montar os
           ``PedidoExtracao`` (parâmetros por endpoint) com o ``PlanejadorRequisicoes``; nas
           fontes de arquivo, o pedido de extração leva o ``arquivo``.
        2. **Abrir** a carga com ``RegistradorCarga.abrir`` (unidade própria, commit imediato).
        3. **Extrair**: obter as ``PaginaBruta`` (páginas da API-SOF ou o arquivo inteiro).
        4. **Registrar**: ``RegistradorCarga.registrar_pagina`` para cada página, com o status
           final e o payload; nunca ``PENDENTE``.
        5. **Transformar**: converter os registros em linhas de dimensão e de fato; registros
           inválidos viram ``RegistroRejeitado`` e vão para
           ``RegistradorCarga.registrar_rejeitados``.
        6. **Resolver dimensões**: obter as chaves substitutas (``sk``) em
           ``UnidadeDeTrabalho.dimensoes``; chave sem membro declarado é erro de programação
           (``ErroIntegridadeInterna``), nunca ``NULL`` nem ``-1`` em silêncio.
        7. **Inserir fatos**: gravar em ``UnidadeDeTrabalho.fatos`` numa transação de dados única
           para a carga (commit se tudo deu certo, rollback se houve exceção).
        8. **Finalizar**: depois do commit ou do rollback, ``RegistradorCarga.finalizar`` com
           as linhas inseridas e atualizadas (zero após rollback) e a exceção, se houve; devolve
           o ``ResumoCarga`` com ``SUCESSO``, ``PARCIAL`` ou ``ERRO`` (regras em ``audit``).

        Args:
            pedido: o que carregar; o ``endpoint`` tem de estar em ``endpoints``.

        Returns:
            O resumo da carga finalizada.

        Raises:
            ErroIntegridadeInterna: se ``pedido.endpoint`` não é atendido por este pipeline.
            ErroCarga: se a gravação ou a finalização da carga falha.
        """
        ...


class PipelineBase:
    """Dependências comuns dos pipelines por domínio (``pipelines/{catalogos,dotacoes,...}.py``).

    O construtor só guarda o que recebe, sem abrir conexão, arquivo nem rede. Cada subclasse
    declara ``endpoints`` e implementa ``executar``; as dependências que não usa (por exemplo, o
    extrator do PAINEL num pipeline só de API) ficam sem uso.

    Attributes:
        endpoints: endpoints atendidos pela subclasse; a base declara o conjunto vazio.
    """

    endpoints: ClassVar[frozenset[Endpoint]] = frozenset()

    def __init__(
        self,
        *,
        registrador: RegistradorCarga,
        fabrica_uow: Callable[[], UnidadeDeTrabalho],
        extratores: Mapping[OrigemDado, Extrator],
        planejador: PlanejadorRequisicoes,
        cod_empresa_escopo: str,
    ) -> None:
        """Guarda as dependências, sem I/O.

        Args:
            registrador: ciclo de vida da carga (``abrir``, ``registrar_pagina``,
                ``registrar_rejeitados`` e ``finalizar``).
            fabrica_uow: devolve uma ``UnidadeDeTrabalho`` nova por transação de dados; o
                pipeline a usa com ``with`` (uma transação por carga, na etapa 7 de
                ``Pipeline.executar``).
            extratores: extrator de cada origem usada pelo pipeline, escolhido por
                ``ESPECIFICACOES[endpoint].origem`` (``SOF_API`` e ``PAINEL``).
            planejador: gera os ``PedidoExtracao`` dos endpoints da API-SOF; os endpoints do
                PAINEL não passam por ele.
            cod_empresa_escopo: empresa do escopo (``Configuracao.escopo_empresa``), que vai para
                ``ContextoCarga`` e ``ContextoTransformacao``; os transformadores não leem a
                configuração.
        """
        self._registrador = registrador
        self._fabrica_uow = fabrica_uow
        self._extratores = extratores
        self._planejador = planejador
        self._cod_empresa_escopo = cod_empresa_escopo

    def __repr__(self) -> str:
        return f"{type(self).__name__}(endpoints={len(self.endpoints)})"

"""DTOs trocados entre as camadas.

``PedidoExtracao``, ``PaginaBruta``, ``RegistroRejeitado``, ``ContextoCarga``,
``ReferenciaRequisicao``, ``ContagensCarga``, ``ResumoCarga`` e ``ContextoTransformacao``.

``PedidoCarga`` e ``Pipeline`` não ficam aqui: pertencem a ``pipelines/base.py``. ``ChaveNatural``
e ``MembroDimensao`` ficam em ``domain/dimensoes.py``.

Fonte única das colunas e dos limites: ``referencias/ddl/dw_smdhc_v5.1.0.sql`` (``controle_carga``,
``etl_requisicao`` e ``erro_registro_carga``). Os modelos recusam campos extras
(``extra="forbid"``) e não fazem coerção: ``strict=True`` rejeita, por exemplo, ``"1"`` onde se
espera ``int`` e ``datetime`` sem fuso onde se espera ``AwareDatetime``. ``PedidoExtracao`` e
``ReferenciaRequisicao`` são congelados.

Decisões que o DDL ou o plano não fixam
---------------------------------------
- **Parâmetros do pedido** (``PedidoExtracao.parametros``): sempre texto. Valem as regras de
  ``etl_requisicao``: sem ``numPagina`` nem chave que sugira credencial (a constraint
  ``chk_requisicao_parametros_seguros`` lista ``numPagina``, ``token``, ``access_token`` e
  ``authorization``; aqui a checagem é mais larga e inclui ``senha``, ``password`` e similares, sem
  diferenciar maiúsculas) e sem valor vazio ou ``null`` (``validar_origem_requisicao``). Os
  parâmetros obrigatórios de cada endpoint continuam a cargo do banco e do planejador de
  requisições, e não são conferidos aqui.
- **Arquivo**: obrigatório quando o método do endpoint (``ESPECIFICACOES``) é ``FILE`` e proibido
  quando é ``GET``.
- **Página**: o método da página é o do endpoint (o trigger rejeita outro). ``status_sof`` nunca é
  ``PENDENTE`` (estado de uma requisição ainda sem resposta; a página só nasce com resultado e
  ``finalizado_em``). Com método ``GET``, ``OK`` e ``SEM_REGISTROS`` exigem ``http_status`` 2xx
  (``chk_requisicao_status_http``). ``payload`` é ``None`` apenas em ``ERRO_HTTP``. A quantidade de
  registros da coluna ``qtd_registros`` não é campo: é ``len(registros)``.
- **Rejeitado**: os campos têm o nome das colunas de ``erro_registro_carga``. ``id_requisicao`` e
  ``id_carga`` ficam de fora: o transformador, que produz o rejeitado, não conhece esses ids, e o
  repositório os preenche ao gravar (``inserir_rejeitados(id_carga=..., id_requisicao=...)``).
  ``criado_em``, ``status_correcao`` (default ``PENDENTE``), ``corrigido_em`` e
  ``id_carga_reprocessamento`` pertencem ao banco e ao fluxo de correção. A categoria é
  ``CategoriaErro``; embora a coluna ``VARCHAR(40)`` não tenha ``CHECK`` e aceite ``NULL``, o DTO
  exige uma categoria do vocabulário do projeto para toda rejeição.
- **Contagens**: os cinco contadores de ``controle_carga`` (``chk_carga_contagens``), limitados ao
  máximo de ``BIGINT``.
- **Contexto de carga**: a origem tem de ser a do endpoint (``validar_origem_requisicao`` rejeita
  endpoint de outra origem).
- **Resumo**: descreve uma carga já finalizada, então o status não é ``EM_ANDAMENTO``
  (``chk_carga_status_periodo``).
- **Contexto de transformação**: ``data_extracao`` existe porque, nos CSVs do PAINEL, a
  competência vem da data de extração. ``parametros`` são os da requisição; ``/liquidacoes`` só
  traz ``codLiquidacao``, ``anoLiquidacao``, ``datMovimento`` e ``valTransacao`` nos itens, e o
  transformador monta a chave do empenho com os parâmetros.

Valores JSON: ``payload``, ``registros`` e ``dados_rejeitados`` usam ``ValorJson``, que aceita o
que ``json.loads(..., parse_float=Decimal)`` produz (``Decimal`` no lugar de ``float``) e recusa
``float`` nativo.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Annotated, Final
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.enums import (
    CategoriaErro,
    FinalidadeRequisicao,
    MetodoRequisicao,
    OrigemDado,
    StatusCarga,
    StatusSof,
)
from smdhc_etl.domain.tipos import Competencia, ValorJson

_BIGINT_MAX: Final = 2**63 - 1

_IdBanco = Annotated[int, Field(strict=True, gt=0, le=_BIGINT_MAX)]
"""Chave de identidade ``BIGINT GENERATED ALWAYS AS IDENTITY`` (começa em 1)."""

_Contador = Annotated[int, Field(strict=True, ge=0, le=_BIGINT_MAX)]
"""Contador ``BIGINT NOT NULL`` com ``CHECK (... >= 0)``."""

_CodEmpresa = Annotated[str, Field(strict=True, pattern=r"^[0-9]{1,2}$")]
"""Código de empresa com 1 a 2 dígitos (``"1"``, ``"01"``, ``"08"``)."""
_CHAVES_PROIBIDAS: Final = ("numpagina",)
_FRAGMENTOS_CREDENCIAL: Final = (
    "token",
    "authorization",
    "senha",
    "password",
    "passwd",
    "secret",
    "apikey",
    "credencial",
    "credential",
    "bearer",
)
_NAO_ALFANUMERICO: Final = re.compile(r"[^a-z0-9]")


def _normalizar_chave(chave: str) -> str:
    return _NAO_ALFANUMERICO.sub("", chave.lower())


def _sugere_credencial(chave: str) -> bool:
    """Indica se o nome sugere credencial (sem diferenciar maiúsculas nem separadores)."""
    normalizada = _normalizar_chave(chave)
    return any(fragmento in normalizada for fragmento in _FRAGMENTOS_CREDENCIAL)


class PedidoExtracao(BaseModel):
    """O que extrair: um endpoint com seus parâmetros (uma requisição lógica, sem paginação).

    - ``parametros``: sempre texto; sem ``numPagina`` (a paginação é do extrator), sem chave que
      sugira credencial e sem valor vazio ou ``null``.
    - ``arquivo``: caminho do CSV nas fontes de método ``FILE``; proibido no método ``GET``.
    - ``pagina_inicial``: primeira página a pedir (1 por padrão). A repescagem da carga usa um
      valor maior para retomar um pedido paginado na página que falhou, sem repetir as páginas
      já gravadas. No método ``FILE`` vale sempre 1.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    endpoint: Endpoint
    parametros: dict[str, str]
    finalidade: FinalidadeRequisicao = FinalidadeRequisicao.PUBLICACAO
    arquivo: Path | None = None
    pagina_inicial: int = Field(default=1, ge=1, le=2**31 - 1)

    @field_validator("parametros")
    @classmethod
    def _validar_parametros(cls, parametros: dict[str, str]) -> dict[str, str]:
        for chave, valor in parametros.items():
            if _normalizar_chave(chave) in _CHAVES_PROIBIDAS:
                raise ValueError(f"o parâmetro {chave!r} não pode constar do pedido")
            if _sugere_credencial(chave):
                raise ValueError(f"o parâmetro {chave!r} sugere credencial e não é aceito")
            if not valor.strip() or valor.strip().lower() == "null":
                raise ValueError(f"o parâmetro {chave!r} está vazio ou é nulo")
        return parametros

    @model_validator(mode="after")
    def _validar_arquivo(self) -> PedidoExtracao:
        metodo = ESPECIFICACOES[self.endpoint].metodo
        if metodo is MetodoRequisicao.FILE and self.arquivo is None:
            raise ValueError(f"o endpoint {self.endpoint.value} é de arquivo e exige 'arquivo'")
        if metodo is MetodoRequisicao.GET and self.arquivo is not None:
            raise ValueError(f"o endpoint {self.endpoint.value} é da API e não aceita 'arquivo'")
        if metodo is MetodoRequisicao.FILE and self.pagina_inicial != 1:
            raise ValueError(f"o endpoint {self.endpoint.value} é de arquivo: pagina_inicial é 1")
        return self


class PaginaBruta(BaseModel):
    """Resposta bruta de uma página (ou do arquivo inteiro, no método ``FILE``).

    Corresponde a uma linha de ``etl_requisicao`` já com resultado final: ``status_sof`` nunca é
    ``PENDENTE`` e ``finalizado_em`` sempre existe.

    - ``payload``: corpo JSON da resposta; ``None`` só em ``ERRO_HTTP`` sem corpo JSON.
    - ``registros``: itens extraídos da lista de retorno (vazia quando não há lista).
    - ``url_sem_credencial``: nunca contém usuário, senha nem parâmetro de credencial.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    pedido: PedidoExtracao
    num_pagina: int = Field(gt=0, le=2**31 - 1)
    metodo: MetodoRequisicao
    url_sem_credencial: str | None
    http_status: int | None = Field(ge=100, le=599)
    status_sof: StatusSof
    mensagem_sof: str | None
    qtd_paginas: int | None = Field(ge=0, le=2**31 - 1)
    payload: dict[str, ValorJson] | list[ValorJson] | None
    registros: list[dict[str, ValorJson]]
    iniciado_em: AwareDatetime
    finalizado_em: AwareDatetime

    @field_validator("status_sof")
    @classmethod
    def _recusar_pendente(cls, status: StatusSof) -> StatusSof:
        if status is StatusSof.PENDENTE:
            raise ValueError("uma página já respondida não pode ter status_sof PENDENTE")
        return status

    @field_validator("url_sem_credencial")
    @classmethod
    def _recusar_credencial_na_url(cls, url: str | None) -> str | None:
        if url is None:
            return url
        partes = urlsplit(url)
        if partes.username is not None or partes.password is not None or "@" in partes.netloc:
            raise ValueError("a URL não pode conter usuário nem senha")
        for chave, _ in parse_qsl(partes.query, keep_blank_values=True):
            if _sugere_credencial(chave):
                raise ValueError(f"a URL não pode conter o parâmetro de credencial {chave!r}")
        return url

    @model_validator(mode="after")
    def _validar_coerencia(self) -> PaginaBruta:
        esperado = ESPECIFICACOES[self.pedido.endpoint].metodo
        if self.metodo is not esperado:
            raise ValueError(
                f"o método {self.metodo.value} difere do método do endpoint "
                f"{self.pedido.endpoint.value} ({esperado.value})"
            )
        if self.finalizado_em < self.iniciado_em:
            raise ValueError("finalizado_em não pode ser anterior a iniciado_em")
        sucesso = self.status_sof in (StatusSof.OK, StatusSof.SEM_REGISTROS)
        if (
            sucesso
            and self.metodo is MetodoRequisicao.GET
            and (self.http_status is None or not 200 <= self.http_status <= 299)
        ):
            raise ValueError(f"{self.status_sof.value} exige http_status 2xx no método GET")
        if self.payload is None and self.status_sof is not StatusSof.ERRO_HTTP:
            raise ValueError("payload só pode ser None em ERRO_HTTP")
        return self


class RegistroRejeitado(BaseModel):
    """Registro de origem recusado pelo transformador (linha futura de ``erro_registro_carga``).

    Os campos têm o nome das colunas. ``id_carga`` e ``id_requisicao`` não constam: o
    transformador não os conhece, e o repositório os preenche ao gravar.

    - ``tabela_destino``: ``VARCHAR(120)``.
    - ``chave_registro``: identificação do registro na origem, quando houver.
    - ``dados_rejeitados``: o registro como veio.
    - ``motivo_erro``: texto da causa, não vazio.
    - ``categoria_erro``: ``VARCHAR(40)``; ``CategoriaErro`` do vocabulário do projeto. A coluna
      não tem ``CHECK``, mas o DTO restringe os valores aos membros do enum.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    tabela_destino: str = Field(min_length=1, max_length=120)
    chave_registro: str | None = None
    dados_rejeitados: dict[str, ValorJson]
    motivo_erro: str = Field(min_length=1)
    categoria_erro: CategoriaErro


class ContextoCarga(BaseModel):
    """Carga aberta: linha de ``controle_carga`` já criada.

    ``codigo_execucao`` é ``VARCHAR(100)`` único; a origem tem de ser a do endpoint.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    id_carga: _IdBanco
    origem: OrigemDado
    endpoint: Endpoint
    competencia: Competencia | None
    codigo_execucao: str = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _validar_origem(self) -> ContextoCarga:
        esperada = ESPECIFICACOES[self.endpoint].origem
        if self.origem is not esperada:
            raise ValueError(
                f"a origem {self.origem.value} difere da origem do endpoint "
                f"{self.endpoint.value} ({esperada.value})"
            )
        return self


class ReferenciaRequisicao(BaseModel):
    """Requisição gravada: ``id_requisicao`` e a carga a que pertence (``uq_requisicao_carga``)."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    id_requisicao: _IdBanco
    id_carga: _IdBanco


class ContagensCarga(BaseModel):
    """Contadores de ``controle_carga``, todos ``>= 0`` (``chk_carga_contagens``)."""

    model_config = ConfigDict(strict=True, extra="forbid")

    qtd_requisicoes: _Contador = 0
    qtd_linhas_lidas: _Contador = 0
    qtd_linhas_inseridas: _Contador = 0
    qtd_linhas_atualizadas: _Contador = 0
    qtd_linhas_rejeitadas: _Contador = 0


class ResumoCarga(BaseModel):
    """Resultado de uma carga finalizada: o status nunca é ``EM_ANDAMENTO``."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id_carga: _IdBanco
    status: StatusCarga
    codigos_execucao: list[str]
    contagens: ContagensCarga
    mensagens: list[str]

    @field_validator("status")
    @classmethod
    def _recusar_em_andamento(cls, status: StatusCarga) -> StatusCarga:
        if status is StatusCarga.EM_ANDAMENTO:
            raise ValueError("o resumo descreve uma carga finalizada")
        return status


class ContextoTransformacao(BaseModel):
    """O que o transformador precisa saber além dos registros.

    - ``competencia``: ``None`` quando o endpoint não tem competência.
    - ``data_extracao``: data da extração do CSV do PAINEL, de onde vem a competência.
    - ``parametros``: parâmetros da requisição (vazio por padrão).
    - ``cod_empresa_escopo``: empresa do escopo da carga (``SMDHC_ESCOPO_EMPRESA``, 1 a 2 dígitos,
      ``"01"`` por padrão). Os transformadores usam essa empresa quando a fonte não traz uma; eles
      não leem a configuração.
    - ``fuso``: fuso IANA da fonte (``SMDHC_FUSO``, ``"America/Sao_Paulo"`` por padrão), aplicado
      aos instantes sem deslocamento (``CRIADO_EM``, ``ATUALIZADO_EM``) ao convertê-los para
      ``TIMESTAMPTZ``. Pelo mesmo motivo da empresa, chega pelo contexto.
    - ``offset_ordinal``: quantos registros a carga já processou em páginas anteriores. Os
      transformadores das tabelas cujo UNIQUE usa ``id_carga`` (``f_contrato_snapshot``,
      ``f_compromisso_pagar_snapshot`` e ``f_liquidacao``) numeram ``ordinal_registro`` a partir
      de ``offset_ordinal + 1``, para que o ordinal nunca reinicie em 1 entre páginas da mesma
      carga (``uq_fcs_snapshot``, ``uq_fcps_snapshot`` e ``uq_liquidacao_natural``).
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    id_carga: _IdBanco
    endpoint: Endpoint
    competencia: Competencia | None
    data_extracao: date | None = None
    cod_empresa_escopo: _CodEmpresa = "01"
    fuso: str = "America/Sao_Paulo"
    offset_ordinal: int = Field(default=0, ge=0, le=2**31 - 2)
    parametros: Mapping[str, str] = Field(default_factory=dict)

    @field_validator("fuso")
    @classmethod
    def _validar_fuso(cls, fuso: str) -> str:
        try:
            ZoneInfo(fuso)
        except (KeyError, ValueError, OSError):  # KeyError: ZoneInfoNotFoundError
            raise ValueError(f"fuso IANA desconhecido: {fuso!r}") from None
        return fuso

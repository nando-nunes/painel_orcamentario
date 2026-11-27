"""Especificação do status final da carga e do código de execução.

O status final é ``SUCESSO``, ``PARCIAL`` ou ``ERRO``.

Os casos fixam o comportamento de ``calcular_status``, ``gerar_codigo_execucao`` e
``GerenciadorAuditoria``, sem rede nem banco.

``GerenciadorAuditoria`` é exercitado com uma fábrica de ``UnidadeDeTrabalho`` falsa (``Banco``,
``RepositorioCargaFalso``, ``UnidadeFalsa`` e ``FabricaFalsa`` abaixo): ela guarda tudo em memória e
registra quantas unidades foram abertas, quantos ``commit`` e ``rollback`` houve.

Dependência pendente (``encerrar_orfas``): ``RepositorioCarga`` ainda NÃO tem o método
``encerrar_orfas(*, iniciadas_antes_de, mensagem_erro) -> int`` que ``GerenciadorAuditoria``
precisa para fechar cargas órfãs (ver a docstring de ``smdhc_etl.audit``). Enquanto o ``Protocol``
não o declara, o fake o oferece como atributo extra de ``RepositorioCargaFalso``. Quando o método
entrar no ``Protocol``, o fake continua válido sem mudança.
"""

import re
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from itertools import product
from typing import Final, Self

import pytest

from smdhc_etl.audit import GerenciadorAuditoria, calcular_status, gerar_codigo_execucao
from smdhc_etl.db.repositorios.dimensoes import RepositorioDimensoes
from smdhc_etl.db.repositorios.fatos import RepositorioFatos
from smdhc_etl.db.uow import UnidadeDeTrabalho
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.enums import (
    CategoriaErro,
    MetodoRequisicao,
    OrigemDado,
    StatusCarga,
    StatusSof,
    TipoCarga,
)
from smdhc_etl.domain.modelos import (
    ContagensCarga,
    ContextoCarga,
    PaginaBruta,
    PedidoExtracao,
    ReferenciaRequisicao,
    RegistroRejeitado,
    ResumoCarga,
)
from smdhc_etl.domain.tipos import Competencia, HashSha512, ValorJson
from smdhc_etl.errors import ErroCarga, ErroIntegridadeInterna
from smdhc_etl.utils.hashes import hash_parametros, hash_payload

_FORMATO_CODIGO: Final = re.compile(r"^[A-Z_]+:[^:]+:(\d{4}-\d{2}|sem-competencia):[0-9a-f]{8}$")
_MENSAGEM_ORFA: Final = "carga interrompida: encerrada como órfã"
_AGORA: Final = datetime(2026, 3, 31, 12, 0, tzinfo=UTC)
_UUID_FIXO: Final = uuid.UUID("a1b2c3d4-0000-4000-8000-000000000000")
_COMPETENCIA: Final = Competencia(ano=2026, mes=3)

# --- calcular_status ------------------------------------------------------------------------------

S = StatusSof
_CASOS_STATUS: Final[list[tuple[dict[StatusSof, int], int, bool, StatusCarga]]] = [
    ({S.OK: 3}, 0, False, StatusCarga.SUCESSO),
    ({S.OK: 2, S.SEM_REGISTROS: 1}, 0, False, StatusCarga.SUCESSO),
    ({S.SEM_REGISTROS: 1}, 0, False, StatusCarga.SUCESSO),
    ({S.OK: 3}, 5, False, StatusCarga.PARCIAL),
    ({S.OK: 2, S.ERRO_HTTP: 1}, 0, False, StatusCarga.PARCIAL),
    ({S.OK: 2, S.ERRO_SOF: 1}, 4, False, StatusCarga.PARCIAL),
    ({S.ERRO_HTTP: 2}, 0, False, StatusCarga.ERRO),
    ({}, 0, False, StatusCarga.ERRO),
    ({S.OK: 3}, 0, True, StatusCarga.ERRO),
    ({S.OK: 3, S.ERRO_SOF: 1}, 2, True, StatusCarga.ERRO),
]
_IDS_STATUS: Final = [
    "tudo-ok",
    "ok-e-sem-registros",
    "so-sem-registros",
    "ok-com-rejeitados",
    "ok-e-erro-http",
    "ok-erro-sof-e-rejeitados",
    "so-erro-http",
    "zero-paginas",
    "excecao-com-paginas-ok",
    "excecao-vence-parcial",
]


@pytest.mark.parametrize(
    ("paginas", "rejeitados", "excecao", "esperado"), _CASOS_STATUS, ids=_IDS_STATUS
)
def test_calcular_status_exemplos_da_docstring(
    paginas: dict[StatusSof, int], rejeitados: int, excecao: bool, esperado: StatusCarga
) -> None:
    status = calcular_status(
        paginas_por_status=paginas, qtd_rejeitados=rejeitados, houve_excecao=excecao
    )
    assert status is esperado


def test_calcular_status_sem_registros_conta_como_pagina_bem_sucedida() -> None:
    """Uma competência sem movimento (só ``SEM_REGISTROS``) não é ``ERRO``."""
    status = calcular_status(
        paginas_por_status={S.SEM_REGISTROS: 2}, qtd_rejeitados=0, houve_excecao=False
    )
    assert status is StatusCarga.SUCESSO


def test_calcular_status_nunca_devolve_em_andamento_nem_cancelado() -> None:
    contagens = (0, 1, 3)
    for ok, sem, erro_http, erro_sof, rejeitados, excecao in product(
        contagens, (0, 2), (0, 1), (0, 1), (0, 5), (False, True)
    ):
        status = calcular_status(
            paginas_por_status={
                S.OK: ok,
                S.SEM_REGISTROS: sem,
                S.ERRO_HTTP: erro_http,
                S.ERRO_SOF: erro_sof,
            },
            qtd_rejeitados=rejeitados,
            houve_excecao=excecao,
        )
        assert status in {StatusCarga.SUCESSO, StatusCarga.PARCIAL, StatusCarga.ERRO}


@pytest.mark.parametrize(
    ("paginas", "rejeitados"),
    [
        ({S.OK: 1}, -1),
        ({S.OK: -1}, 0),
        ({S.OK: 1, S.ERRO_HTTP: -2}, 0),
        ({S.OK: 1, S.PENDENTE: 1}, 0),
    ],
    ids=["rejeitados-negativo", "pagina-negativa", "erro-negativo", "pagina-pendente"],
)
def test_calcular_status_recusa_valores_invalidos(
    paginas: dict[StatusSof, int], rejeitados: int
) -> None:
    with pytest.raises(ErroIntegridadeInterna):
        calcular_status(paginas_por_status=paginas, qtd_rejeitados=rejeitados, houve_excecao=False)


# --- gerar_codigo_execucao ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("origem", "endpoint", "competencia", "identificador", "esperado"),
    [
        (
            OrigemDado.SOF_API,
            Endpoint.EMPENHOS,
            Competencia(ano=2026, mes=3),
            _UUID_FIXO,
            "SOF_API:empenhos:2026-03:a1b2c3d4",
        ),
        (
            OrigemDado.SOF_API,
            Endpoint.CREDORES,
            None,
            _UUID_FIXO,
            "SOF_API:credores:sem-competencia:a1b2c3d4",
        ),
        (
            OrigemDado.PAINEL,
            Endpoint.PAINEL_DOTACOES,
            Competencia(ano=2026, mes=11),
            uuid.UUID("00ff00ff-0000-4000-8000-000000000000"),
            "PAINEL:PAINEL_DOTACOES:2026-11:00ff00ff",
        ),
    ],
    ids=["com-competencia", "sem-competencia", "painel"],
)
def test_gerar_codigo_execucao_exemplos_da_docstring(
    origem: OrigemDado,
    endpoint: Endpoint,
    competencia: Competencia | None,
    identificador: uuid.UUID,
    esperado: str,
) -> None:
    codigo = gerar_codigo_execucao(
        origem=origem, endpoint=endpoint, competencia=competencia, identificador=identificador
    )
    assert codigo == esperado


def test_gerar_codigo_execucao_usa_hexadecimal_minusculo() -> None:
    codigo = gerar_codigo_execucao(
        origem=OrigemDado.SOF_API,
        endpoint=Endpoint.EMPENHOS,
        competencia=_COMPETENCIA,
        identificador=uuid.UUID("A1B2C3D4-0000-4000-8000-00000000ABCD"),
    )
    assert codigo.endswith(":a1b2c3d4")


def test_gerar_codigo_execucao_formato_e_tamanho_para_todos_os_endpoints() -> None:
    for endpoint in Endpoint:
        for competencia in (None, _COMPETENCIA):
            codigo = gerar_codigo_execucao(
                origem=ESPECIFICACOES[endpoint].origem,
                endpoint=endpoint,
                competencia=competencia,
                identificador=_UUID_FIXO,
            )
            assert _FORMATO_CODIGO.fullmatch(codigo), codigo
            assert len(codigo) <= 100, codigo


def test_gerar_codigo_execucao_e_unico_para_uuids_diferentes() -> None:
    codigos = {
        gerar_codigo_execucao(
            origem=OrigemDado.SOF_API,
            endpoint=Endpoint.EMPENHOS,
            competencia=_COMPETENCIA,
            identificador=uuid.UUID(f"{n:08x}-0000-4000-8000-000000000000"),
        )
        for n in range(50)
    }
    assert len(codigos) == 50


def test_gerar_codigo_execucao_e_deterministico() -> None:
    def gerar() -> str:
        return gerar_codigo_execucao(
            origem=OrigemDado.SOF_API,
            endpoint=Endpoint.EMPENHOS,
            competencia=_COMPETENCIA,
            identificador=_UUID_FIXO,
        )

    assert gerar() == gerar()


# --- Fakes de UnidadeDeTrabalho -------------------------------------------------------------------


@dataclass
class CargaFalsa:
    """Linha de ``controle_carga`` na memória do fake."""

    id_carga: int
    iniciado_em: datetime
    codigo_execucao: str = ""
    origem: OrigemDado | None = None
    tipo: TipoCarga | None = None
    janela: tuple[date, date] | None = None
    parametros: Mapping[str, ValorJson] = field(default_factory=dict)
    status: StatusCarga = StatusCarga.EM_ANDAMENTO
    contagens: ContagensCarga = field(default_factory=ContagensCarga)
    mensagem_erro: str | None = None
    finalizado_em: datetime | None = None


@dataclass
class RequisicaoFalsa:
    """Linha de ``etl_requisicao`` na memória do fake."""

    id_requisicao: int
    id_carga: int
    pagina: PaginaBruta
    hash_parametros: HashSha512


@dataclass
class PayloadFalso:
    """Linha de ``stg_raw_json`` na memória do fake."""

    id_carga: int
    id_requisicao: int
    payload: ValorJson
    hash_payload: HashSha512


@dataclass
class RejeitadosFalsos:
    """Lote gravado em ``erro_registro_carga`` na memória do fake."""

    id_carga: int
    id_requisicao: int
    rejeitados: Sequence[RegistroRejeitado]


@dataclass
class Banco:
    """Estado compartilhado pelas unidades de trabalho falsas, com o relógio do banco falso."""

    agora: datetime = _AGORA
    cargas: dict[int, CargaFalsa] = field(default_factory=dict)
    requisicoes: list[RequisicaoFalsa] = field(default_factory=list)
    payloads: list[PayloadFalso] = field(default_factory=list)
    rejeitados: list[RejeitadosFalsos] = field(default_factory=list)
    avisos: list[RejeitadosFalsos] = field(default_factory=list)
    unidades_abertas: int = 0
    commits: int = 0
    rollbacks: int = 0

    def semear_carga(
        self,
        id_carga: int,
        *,
        iniciado_em: datetime,
        status: StatusCarga = StatusCarga.EM_ANDAMENTO,
    ) -> CargaFalsa:
        """Cria uma carga deixada por uma execução anterior (para ``encerrar_orfas``)."""
        carga = CargaFalsa(id_carga=id_carga, iniciado_em=iniciado_em, status=status)
        self.cargas[id_carga] = carga
        return carga


class RepositorioCargaFalso:
    """Implementa ``RepositorioCarga`` na memória, mais ``encerrar_orfas`` (ver o módulo)."""

    def __init__(self, banco: Banco) -> None:
        self._banco = banco

    def inserir_carga(
        self,
        *,
        codigo_execucao: str,
        origem: OrigemDado,
        tipo: TipoCarga,
        janela: tuple[date, date] | None,
        parametros: Mapping[str, ValorJson],
    ) -> int:
        id_carga = max(self._banco.cargas, default=0) + 1
        self._banco.cargas[id_carga] = CargaFalsa(
            id_carga=id_carga,
            iniciado_em=self._banco.agora,
            codigo_execucao=codigo_execucao,
            origem=origem,
            tipo=tipo,
            janela=janela,
            parametros=parametros,
        )
        return id_carga

    def inserir_requisicao(
        self, *, id_carga: int, pagina: PaginaBruta, hash_parametros: HashSha512
    ) -> int:
        id_requisicao = len(self._banco.requisicoes) + 1
        self._banco.requisicoes.append(
            RequisicaoFalsa(id_requisicao, id_carga, pagina, hash_parametros)
        )
        return id_requisicao

    def inserir_payload(
        self, *, id_carga: int, id_requisicao: int, payload: ValorJson, hash_payload: HashSha512
    ) -> int:
        self._banco.payloads.append(PayloadFalso(id_carga, id_requisicao, payload, hash_payload))
        return len(self._banco.payloads)

    def inserir_rejeitados(
        self, *, id_carga: int, id_requisicao: int, rejeitados: Sequence[RegistroRejeitado]
    ) -> int:
        self._banco.rejeitados.append(RejeitadosFalsos(id_carga, id_requisicao, rejeitados))
        return len(rejeitados)

    def inserir_avisos(
        self, *, id_carga: int, id_requisicao: int, avisos: Sequence[RegistroRejeitado]
    ) -> int:
        self._banco.avisos.append(RejeitadosFalsos(id_carga, id_requisicao, avisos))
        return len(avisos)

    def atualizar_status(
        self,
        *,
        id_carga: int,
        status: StatusCarga,
        contagens: ContagensCarga,
        mensagem_erro: str | None,
    ) -> None:
        carga = self._banco.cargas[id_carga]
        carga.status = status
        carga.contagens = contagens
        carga.mensagem_erro = mensagem_erro
        carga.finalizado_em = self._banco.agora

    def encerrar_orfas(self, *, iniciadas_antes_de: datetime, mensagem_erro: str) -> int:
        """Método ainda ausente do ``Protocol`` ``RepositorioCarga`` (ver a docstring do módulo)."""
        fechadas = 0
        for carga in self._banco.cargas.values():
            if carga.status is StatusCarga.EM_ANDAMENTO and carga.iniciado_em < iniciadas_antes_de:
                carga.status = StatusCarga.ERRO
                carga.mensagem_erro = mensagem_erro
                carga.finalizado_em = self._banco.agora
                fechadas += 1
        return fechadas


class UnidadeFalsa:
    """Implementa ``UnidadeDeTrabalho``: conta ``commit`` e ``rollback`` e só expõe ``carga``."""

    def __init__(self, banco: Banco) -> None:
        self._banco = banco
        self._carga = RepositorioCargaFalso(banco)
        self.dentro = False

    @property
    def carga(self) -> RepositorioCargaFalso:
        assert self.dentro, "repositório usado fora do bloco 'with'"
        return self._carga

    @property
    def dimensoes(self) -> RepositorioDimensoes:
        raise AssertionError("a auditoria não usa o repositório de dimensões")

    @property
    def fatos(self) -> RepositorioFatos:
        raise AssertionError("a auditoria não usa o repositório de fatos")

    def __enter__(self) -> Self:
        self.dentro = True
        self._banco.unidades_abertas += 1
        return self

    def __exit__(self, *exc: object) -> None:
        self.dentro = False
        if exc[0] is None:
            self._banco.commits += 1
        else:
            self._banco.rollbacks += 1


class FabricaFalsa:
    """Fábrica de unidades de trabalho falsas, que conta as chamadas."""

    def __init__(self, banco: Banco) -> None:
        self._banco = banco
        self.chamadas = 0

    def __call__(self) -> UnidadeDeTrabalho:
        self.chamadas += 1
        return UnidadeFalsa(self._banco)


@dataclass
class Cenario:
    """Gerenciador pronto para uso, com o banco e a fábrica falsos que ele usa."""

    banco: Banco
    fabrica: FabricaFalsa
    gerenciador: GerenciadorAuditoria


def _cenario(*, agora: datetime = _AGORA) -> Cenario:
    banco = Banco(agora=agora)
    fabrica = FabricaFalsa(banco)
    gerenciador = GerenciadorAuditoria(
        fabrica, relogio=lambda: agora, gerador_uuid=lambda: _UUID_FIXO
    )
    return Cenario(banco, fabrica, gerenciador)


def _abrir(
    cenario: Cenario,
    *,
    origem: OrigemDado = OrigemDado.SOF_API,
    endpoint: Endpoint = Endpoint.EMPENHOS,
    competencia: Competencia | None = _COMPETENCIA,
) -> ContextoCarga:
    return cenario.gerenciador.abrir(
        origem=origem,
        endpoint=endpoint,
        competencia=competencia,
        tipo=TipoCarga.SNAPSHOT,
        janela=(date(2026, 3, 1), date(2026, 3, 31)),
        parametros={"anoEmpenho": "2026", "mesEmpenho": "3"},
    )


def _pagina(status: StatusSof, *, registros: int = 2, num_pagina: int = 1) -> PaginaBruta:
    """Página de ``empenhos`` com o ``status_sof`` pedido, válida para ``PaginaBruta``."""
    itens: list[dict[str, ValorJson]] = [{"nrEmpenho": n} for n in range(registros)]
    sucesso = status in (StatusSof.OK, StatusSof.SEM_REGISTROS)
    erro_http = status is StatusSof.ERRO_HTTP
    corpo: dict[str, ValorJson] = {"metadados": {"qtdPaginas": 1}, "lstEmpenhos": list(itens)}
    return PaginaBruta(
        pedido=PedidoExtracao(
            endpoint=Endpoint.EMPENHOS,
            parametros={"anoEmpenho": "2026", "mesEmpenho": "3", "codEmpresa": "01"},
        ),
        num_pagina=num_pagina,
        metodo=MetodoRequisicao.GET,
        url_sem_credencial="https://sof.exemplo.invalid/v4/empenhos",
        http_status=200 if sucesso or status is StatusSof.ERRO_SOF else 500,
        status_sof=status,
        mensagem_sof=None if sucesso else "falha simulada",
        qtd_paginas=1,
        payload=None if erro_http else corpo,
        registros=[] if not sucesso else itens,
        iniciado_em=_AGORA - timedelta(seconds=2),
        finalizado_em=_AGORA - timedelta(seconds=1),
    )


def _rejeitado(chave: str) -> RegistroRejeitado:
    return RegistroRejeitado(
        tabela_destino="f_empenho_snapshot_mensal",
        chave_registro=chave,
        dados_rejeitados={"nrEmpenho": chave},
        motivo_erro="valor inválido",
        categoria_erro=CategoriaErro.NORMALIZACAO_VALOR,
    )


def _rodar(
    cenario: Cenario,
    paginas: Iterable[PaginaBruta],
    *,
    rejeitados: Sequence[RegistroRejeitado] = (),
    linhas_inseridas: int = 0,
    linhas_atualizadas: int = 0,
    erro: BaseException | None = None,
) -> tuple[ContextoCarga, ResumoCarga]:
    """Abre, registra as páginas (e os rejeitados na primeira) e finaliza uma carga."""
    contexto = _abrir(cenario)
    for indice, pagina in enumerate(paginas):
        referencia = cenario.gerenciador.registrar_pagina(contexto, pagina)
        cenario.gerenciador.registrar_rejeitados(
            contexto, referencia, rejeitados if indice == 0 else []
        )
    resumo = cenario.gerenciador.finalizar(
        contexto,
        linhas_inseridas=linhas_inseridas,
        linhas_atualizadas=linhas_atualizadas,
        erro=erro,
    )
    return contexto, resumo


# --- GerenciadorAuditoria.abrir -------------------------------------------------------------------


def test_abrir_usa_unidade_propria_com_commit_imediato() -> None:
    cenario = _cenario()
    contexto = _abrir(cenario)

    assert cenario.fabrica.chamadas == 1
    assert (cenario.banco.unidades_abertas, cenario.banco.commits, cenario.banco.rollbacks) == (
        1,
        1,
        0,
    )
    carga = cenario.banco.cargas[contexto.id_carga]
    assert carga.status is StatusCarga.EM_ANDAMENTO
    assert carga.origem is OrigemDado.SOF_API
    assert carga.tipo is TipoCarga.SNAPSHOT
    assert carga.janela == (date(2026, 3, 1), date(2026, 3, 31))
    assert carga.parametros == {"anoEmpenho": "2026", "mesEmpenho": "3"}
    assert carga.codigo_execucao == contexto.codigo_execucao


def test_abrir_devolve_contexto_com_codigo_execucao_no_formato() -> None:
    cenario = _cenario()
    contexto = _abrir(cenario)

    assert contexto.origem is OrigemDado.SOF_API
    assert contexto.endpoint is Endpoint.EMPENHOS
    assert contexto.competencia == _COMPETENCIA
    assert contexto.codigo_execucao == "SOF_API:empenhos:2026-03:a1b2c3d4"
    assert _FORMATO_CODIGO.fullmatch(contexto.codigo_execucao)
    assert repr(cenario.gerenciador) == "GerenciadorAuditoria(cargas_abertas=1)"


def test_abrir_endpoint_sem_competencia_usa_o_literal_sem_competencia() -> None:
    cenario = _cenario()
    contexto = _abrir(cenario, endpoint=Endpoint.CREDORES, competencia=None)

    assert contexto.competencia is None
    assert contexto.codigo_execucao == "SOF_API:credores:sem-competencia:a1b2c3d4"


def test_abrir_com_origem_divergente_do_endpoint_nao_chama_a_fabrica() -> None:
    cenario = _cenario()
    with pytest.raises(ErroIntegridadeInterna):
        _abrir(cenario, origem=OrigemDado.PAINEL, endpoint=Endpoint.EMPENHOS)

    assert cenario.fabrica.chamadas == 0
    assert cenario.banco.cargas == {}
    assert cenario.banco.commits == 0


# --- GerenciadorAuditoria.registrar_pagina --------------------------------------------------------


def test_registrar_pagina_grava_requisicao_com_hash_e_payload() -> None:
    cenario = _cenario()
    contexto = _abrir(cenario)
    pagina = _pagina(StatusSof.OK, registros=3)

    referencia = cenario.gerenciador.registrar_pagina(contexto, pagina)

    assert referencia == ReferenciaRequisicao(id_requisicao=1, id_carga=contexto.id_carga)
    assert cenario.fabrica.chamadas == 2  # abrir + registrar_pagina, cada um na sua unidade
    assert cenario.banco.commits == 2
    (requisicao,) = cenario.banco.requisicoes
    assert requisicao.id_carga == contexto.id_carga
    assert requisicao.pagina == pagina
    assert requisicao.hash_parametros == hash_parametros(pagina.pedido.parametros)
    (payload,) = cenario.banco.payloads
    assert payload.id_requisicao == referencia.id_requisicao
    assert payload.payload == pagina.payload
    assert payload.hash_payload == hash_payload(pagina.payload)


def test_registrar_pagina_sem_payload_nao_grava_stg_raw_json() -> None:
    cenario = _cenario()
    contexto = _abrir(cenario)
    pagina = _pagina(StatusSof.ERRO_HTTP)
    assert pagina.payload is None

    cenario.gerenciador.registrar_pagina(contexto, pagina)

    assert len(cenario.banco.requisicoes) == 1
    assert cenario.banco.payloads == []
    assert cenario.banco.commits == 2


# --- GerenciadorAuditoria.registrar_rejeitados ----------------------------------------------------


def test_registrar_rejeitados_vazio_devolve_zero_sem_abrir_unidade() -> None:
    cenario = _cenario()
    contexto = _abrir(cenario)
    referencia = cenario.gerenciador.registrar_pagina(contexto, _pagina(StatusSof.OK))
    chamadas_antes = cenario.fabrica.chamadas

    assert cenario.gerenciador.registrar_rejeitados(contexto, referencia, []) == 0

    assert cenario.fabrica.chamadas == chamadas_antes
    assert cenario.banco.rejeitados == []


def test_registrar_rejeitados_grava_o_lote_e_devolve_a_quantidade() -> None:
    cenario = _cenario()
    contexto = _abrir(cenario)
    referencia = cenario.gerenciador.registrar_pagina(contexto, _pagina(StatusSof.OK))
    lote = [_rejeitado("1"), _rejeitado("2")]
    unidades_antes = cenario.banco.unidades_abertas

    assert cenario.gerenciador.registrar_rejeitados(contexto, referencia, lote) == 2

    assert cenario.banco.unidades_abertas == unidades_antes + 1
    assert cenario.banco.commits == unidades_antes + 1
    (gravado,) = cenario.banco.rejeitados
    assert gravado.id_carga == contexto.id_carga
    assert gravado.id_requisicao == referencia.id_requisicao
    assert list(gravado.rejeitados) == lote


# --- GerenciadorAuditoria.finalizar ---------------------------------------------------------------


def _aviso(chave: str) -> RegistroRejeitado:
    return RegistroRejeitado(
        tabela_destino="f_compromisso_pagar_snapshot",
        chave_registro=chave,
        dados_rejeitados={"dataVencimento": chave},
        motivo_erro="dataVencimento anterior a dataEmissao: gravada como NULL.",
        categoria_erro=CategoriaErro.AVISO_QUALIDADE,
    )


def test_registrar_avisos_grava_em_unidade_propria_sem_contar_rejeicao() -> None:
    cenario = _cenario()
    contexto = _abrir(cenario)
    referencia = cenario.gerenciador.registrar_pagina(contexto, _pagina(StatusSof.OK))

    gravados = cenario.gerenciador.registrar_avisos(
        contexto, referencia, [_aviso("a"), _aviso("b")]
    )
    resumo = cenario.gerenciador.finalizar(contexto, linhas_inseridas=2)

    assert gravados == 2
    assert [len(item.rejeitados) for item in cenario.banco.avisos] == [2]
    assert cenario.banco.rejeitados == []
    assert resumo.status is StatusCarga.SUCESSO
    assert resumo.contagens.qtd_linhas_rejeitadas == 0


def test_registrar_avisos_vazio_nao_abre_unidade_e_recusa_categoria_errada() -> None:
    cenario = _cenario()
    contexto = _abrir(cenario)
    referencia = cenario.gerenciador.registrar_pagina(contexto, _pagina(StatusSof.OK))
    abertas = cenario.banco.unidades_abertas

    assert cenario.gerenciador.registrar_avisos(contexto, referencia, []) == 0
    assert cenario.banco.unidades_abertas == abertas
    with pytest.raises(ErroIntegridadeInterna, match="AVISO_QUALIDADE"):
        cenario.gerenciador.registrar_avisos(contexto, referencia, [_rejeitado("x")])
    assert cenario.banco.avisos == []


def test_finalizar_sucesso_grava_status_contagens_e_resumo() -> None:
    cenario = _cenario()
    contexto, resumo = _rodar(
        cenario,
        [_pagina(StatusSof.OK, registros=3), _pagina(StatusSof.OK, registros=2, num_pagina=2)],
        linhas_inseridas=4,
        linhas_atualizadas=1,
    )

    esperadas = ContagensCarga(
        qtd_requisicoes=2,
        qtd_linhas_lidas=5,
        qtd_linhas_inseridas=4,
        qtd_linhas_atualizadas=1,
        qtd_linhas_rejeitadas=0,
    )
    assert resumo.id_carga == contexto.id_carga
    assert resumo.status is StatusCarga.SUCESSO
    assert resumo.codigos_execucao == [contexto.codigo_execucao]
    assert resumo.contagens == esperadas
    assert resumo.mensagens == []
    carga = cenario.banco.cargas[contexto.id_carga]
    assert carga.status is StatusCarga.SUCESSO
    assert carga.contagens == esperadas
    assert carga.mensagem_erro is None
    assert carga.finalizado_em is not None
    assert repr(cenario.gerenciador) == "GerenciadorAuditoria(cargas_abertas=0)"


def test_finalizar_usa_unidade_propria_com_commit() -> None:
    cenario = _cenario()
    contexto = _abrir(cenario)
    cenario.gerenciador.registrar_pagina(contexto, _pagina(StatusSof.OK))
    unidades_antes = cenario.banco.unidades_abertas

    cenario.gerenciador.finalizar(contexto)

    assert cenario.banco.unidades_abertas == unidades_antes + 1
    assert cenario.banco.commits == unidades_antes + 1
    assert cenario.banco.rollbacks == 0


def test_finalizar_so_com_sem_registros_e_sucesso() -> None:
    cenario = _cenario()
    _, resumo = _rodar(cenario, [_pagina(StatusSof.SEM_REGISTROS, registros=0)])

    assert resumo.status is StatusCarga.SUCESSO
    assert resumo.contagens.qtd_requisicoes == 1
    assert resumo.contagens.qtd_linhas_lidas == 0


def test_finalizar_parcial_com_paginas_de_erro_resume_as_quantidades() -> None:
    cenario = _cenario()
    contexto, resumo = _rodar(
        cenario,
        [
            _pagina(StatusSof.OK),
            _pagina(StatusSof.ERRO_HTTP, num_pagina=2),
            _pagina(StatusSof.ERRO_SOF, num_pagina=3),
        ],
    )

    assert resumo.status is StatusCarga.PARCIAL
    carga = cenario.banco.cargas[contexto.id_carga]
    assert carga.status is StatusCarga.PARCIAL
    assert carga.mensagem_erro is not None
    assert "2" in carga.mensagem_erro  # duas páginas com erro
    assert resumo.mensagens == [carga.mensagem_erro]


def test_finalizar_parcial_com_linhas_rejeitadas_conta_as_rejeicoes() -> None:
    cenario = _cenario()
    contexto, resumo = _rodar(
        cenario,
        [_pagina(StatusSof.OK)],
        rejeitados=[_rejeitado("1"), _rejeitado("2"), _rejeitado("3")],
    )

    assert resumo.status is StatusCarga.PARCIAL
    assert resumo.contagens.qtd_linhas_rejeitadas == 3
    assert cenario.banco.cargas[contexto.id_carga].contagens.qtd_linhas_rejeitadas == 3
    mensagem = cenario.banco.cargas[contexto.id_carga].mensagem_erro
    assert mensagem is not None
    assert "3" in mensagem


def test_pagina_recuperada_substitui_o_erro_http_da_mesma_pagina() -> None:
    """Repescagem: ``ERRO_HTTP`` seguido de ``OK`` na mesma página conta uma requisição OK."""
    _, resumo = _rodar(_cenario(), [_pagina(StatusSof.ERRO_HTTP), _pagina(StatusSof.OK)])
    assert resumo.status is StatusCarga.SUCESSO
    assert resumo.contagens.qtd_requisicoes == 1


def test_pagina_que_volta_a_falhar_na_repescagem_continua_um_erro() -> None:
    _, resumo = _rodar(
        _cenario(),
        [
            _pagina(StatusSof.ERRO_HTTP),
            _pagina(StatusSof.ERRO_HTTP),
            _pagina(StatusSof.OK, num_pagina=2),
        ],
    )
    assert resumo.status is StatusCarga.PARCIAL
    assert resumo.contagens.qtd_requisicoes == 2


def test_finalizar_erro_sem_pagina_bem_sucedida() -> None:
    cenario = _cenario()
    contexto, resumo = _rodar(cenario, [_pagina(StatusSof.ERRO_HTTP)])

    assert resumo.status is StatusCarga.ERRO
    assert resumo.mensagens == ["nenhuma página bem-sucedida"]
    assert cenario.banco.cargas[contexto.id_carga].mensagem_erro == "nenhuma página bem-sucedida"


def test_finalizar_erro_sem_nenhuma_pagina_registrada() -> None:
    cenario = _cenario()
    _, resumo = _rodar(cenario, [])

    assert resumo.status is StatusCarga.ERRO
    assert resumo.contagens == ContagensCarga()


def test_finalizar_erro_com_excecao_do_projeto_inclui_classe_e_texto() -> None:
    cenario = _cenario()
    contexto, resumo = _rodar(
        cenario, [_pagina(StatusSof.OK)], erro=ErroCarga("falha ao gravar o lote")
    )

    assert resumo.status is StatusCarga.ERRO
    assert resumo.mensagens == ["ErroCarga: falha ao gravar o lote"]
    assert cenario.banco.cargas[contexto.id_carga].status is StatusCarga.ERRO
    assert (
        cenario.banco.cargas[contexto.id_carga].mensagem_erro == "ErroCarga: falha ao gravar o lote"
    )


def test_finalizar_erro_com_excecao_externa_so_registra_a_classe() -> None:
    """Texto de exceções de terceiros pode trazer credencial ou parâmetro: nunca vai à mensagem."""
    cenario = _cenario()
    _, resumo = _rodar(
        cenario,
        [_pagina(StatusSof.OK)],
        erro=ValueError("host=banco password=segredo-xyz"),
    )

    assert resumo.status is StatusCarga.ERRO
    assert resumo.mensagens == ["ValueError"]


def test_finalizar_excecao_vence_paginas_ok_e_rejeitados() -> None:
    cenario = _cenario()
    _, resumo = _rodar(
        cenario,
        [_pagina(StatusSof.OK), _pagina(StatusSof.ERRO_SOF, num_pagina=2)],
        rejeitados=[_rejeitado("1")],
        erro=KeyboardInterrupt(),
    )

    assert resumo.status is StatusCarga.ERRO


def test_finalizar_nunca_produz_cancelado_nem_em_andamento() -> None:
    cenarios: list[tuple[list[StatusSof], int, BaseException | None]] = [
        ([StatusSof.OK], 0, None),
        ([StatusSof.OK, StatusSof.ERRO_HTTP], 0, None),
        ([StatusSof.OK], 2, None),
        ([StatusSof.ERRO_SOF], 0, None),
        ([], 0, None),
        ([StatusSof.OK], 0, KeyboardInterrupt()),
    ]
    for statuses, qtd_rejeitados, erro in cenarios:
        cenario = _cenario()
        paginas = [_pagina(s, num_pagina=n) for n, s in enumerate(statuses, start=1)]
        rejeitados = [_rejeitado(str(n)) for n in range(qtd_rejeitados)]
        _, resumo = _rodar(cenario, paginas, rejeitados=rejeitados, erro=erro)
        assert resumo.status in {StatusCarga.SUCESSO, StatusCarga.PARCIAL, StatusCarga.ERRO}


def test_finalizar_duas_vezes_ou_com_contagem_negativa_e_erro_de_programacao() -> None:
    cenario = _cenario()
    contexto = _abrir(cenario)
    cenario.gerenciador.registrar_pagina(contexto, _pagina(StatusSof.OK))

    with pytest.raises(ErroIntegridadeInterna):
        cenario.gerenciador.finalizar(contexto, linhas_inseridas=-1)
    cenario.gerenciador.finalizar(contexto, linhas_inseridas=1)
    with pytest.raises(ErroIntegridadeInterna):
        cenario.gerenciador.finalizar(contexto)


# --- GerenciadorAuditoria.encerrar_orfas ----------------------------------------------------------


def _semear_orfas(banco: Banco) -> None:
    """Quatro cargas: duas antigas ``EM_ANDAMENTO``, uma recente e uma antiga já ``SUCESSO``."""
    banco.semear_carga(1, iniciado_em=_AGORA - timedelta(hours=9))
    banco.semear_carga(2, iniciado_em=_AGORA - timedelta(hours=1))
    banco.semear_carga(3, iniciado_em=_AGORA - timedelta(hours=9), status=StatusCarga.SUCESSO)
    banco.semear_carga(4, iniciado_em=_AGORA - timedelta(hours=6, minutes=1))


def test_encerrar_orfas_fecha_como_erro_so_as_antigas_em_andamento() -> None:
    cenario = _cenario()
    _semear_orfas(cenario.banco)

    fechadas = cenario.gerenciador.encerrar_orfas(idade_maxima=timedelta(hours=6))

    assert fechadas == 2
    cargas = cenario.banco.cargas
    for id_carga in (1, 4):
        assert cargas[id_carga].status is StatusCarga.ERRO
        assert cargas[id_carga].mensagem_erro == _MENSAGEM_ORFA
        assert cargas[id_carga].finalizado_em is not None
    assert cargas[2].status is StatusCarga.EM_ANDAMENTO
    assert cargas[3].status is StatusCarga.SUCESSO
    assert all(c.status is not StatusCarga.CANCELADO for c in cargas.values())


def test_encerrar_orfas_usa_unidade_propria_com_commit_e_e_repetivel() -> None:
    cenario = _cenario()
    _semear_orfas(cenario.banco)

    cenario.gerenciador.encerrar_orfas(idade_maxima=timedelta(hours=6))

    assert cenario.fabrica.chamadas == 1
    assert (cenario.banco.commits, cenario.banco.rollbacks) == (1, 0)
    assert cenario.gerenciador.encerrar_orfas(idade_maxima=timedelta(hours=6)) == 0


def test_encerrar_orfas_sem_cargas_antigas_devolve_zero() -> None:
    cenario = _cenario()
    cenario.banco.semear_carga(1, iniciado_em=_AGORA - timedelta(minutes=5))

    assert cenario.gerenciador.encerrar_orfas(idade_maxima=timedelta(hours=6)) == 0
    assert cenario.banco.cargas[1].status is StatusCarga.EM_ANDAMENTO


@pytest.mark.parametrize("idade", [timedelta(0), timedelta(hours=-1)], ids=["zero", "negativa"])
def test_encerrar_orfas_recusa_idade_nao_positiva(idade: timedelta) -> None:
    cenario = _cenario()
    _semear_orfas(cenario.banco)

    with pytest.raises(ErroIntegridadeInterna):
        cenario.gerenciador.encerrar_orfas(idade_maxima=idade)

    assert cenario.fabrica.chamadas == 0
    assert cenario.banco.cargas[1].status is StatusCarga.EM_ANDAMENTO


def test_o_fake_satisfaz_unidade_de_trabalho_e_repositorio_de_carga() -> None:
    """Conformidade estática (mypy) dos fakes com ``UnidadeDeTrabalho`` e ``RepositorioCarga``."""
    fabrica: Callable[[], UnidadeDeTrabalho] = FabricaFalsa(Banco())
    with fabrica() as uow:
        assert (
            uow.carga.inserir_carga(
                codigo_execucao="X:y:sem-competencia:00000000",
                origem=OrigemDado.SOF_API,
                tipo=TipoCarga.SNAPSHOT,
                janela=None,
                parametros={},
            )
            == 1
        )

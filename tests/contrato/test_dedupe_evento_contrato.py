"""``f_contrato_evento``: o mesmo evento em páginas distintas da carga é gravado uma só vez."""

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.dimensoes import MembroDimensao
from smdhc_etl.domain.enums import MetodoRequisicao, OrigemDado, StatusSof
from smdhc_etl.domain.modelos import (
    ContextoCarga,
    PaginaBruta,
    PedidoExtracao,
    ReferenciaRequisicao,
)
from smdhc_etl.domain.tipos import Competencia, ValorJson
from smdhc_etl.pipelines.base import _Totais
from smdhc_etl.pipelines.contratos import PipelineContratos
from smdhc_etl.transformers.registro import TRANSFORMADORES

_SKS: dict[Any, int] = {}
_AGORA = datetime(2026, 3, 10, 12, tzinfo=UTC)


def _item(cod_contrato: int, cod_evento: int) -> dict[str, ValorJson]:
    return {
        "anoContrato": 2026,
        "codEmpresa": "01",
        "codContrato": cod_contrato,
        "codEvento": cod_evento,
    }


def _pagina(num: int, itens: list[dict[str, ValorJson]]) -> PaginaBruta:
    return PaginaBruta(
        pedido=PedidoExtracao(endpoint=Endpoint.CONTRATOS, parametros={"anoContrato": "2026"}),
        num_pagina=num,
        metodo=MetodoRequisicao.GET,
        url_sem_credencial=None,
        http_status=200,
        status_sof=StatusSof.OK,
        mensagem_sof=None,
        qtd_paginas=2,
        payload=[dict(i) for i in itens],
        registros=itens,
        iniciado_em=_AGORA,
        finalizado_em=_AGORA,
    )


class _Uow:
    def __init__(self, gravados: list[dict[str, Any]], falhar: bool) -> None:
        self.dimensoes = MagicMock()
        self.dimensoes.resolver.side_effect = lambda membros, **_: {
            m.chave: _SKS.setdefault(m.chave, len(_SKS) + 1) for m in _unicos(membros)
        }
        self.fatos = MagicMock()
        self.fatos.inserir.side_effect = self._inserir
        self._gravados = gravados
        self._falhar = falhar

    def _inserir(self, tabela: str, linhas: Sequence[Mapping[str, Any]]) -> int:
        if self._falhar:
            raise RuntimeError("falha simulada")
        if tabela == "f_contrato_evento":
            self._gravados.extend(dict(linha) for linha in linhas)
        return len(linhas)


def _unicos(membros: Sequence[MembroDimensao]) -> list[MembroDimensao]:
    vistos: dict[Any, MembroDimensao] = {}
    for membro in membros:
        vistos.setdefault(membro.chave, membro)
    return list(vistos.values())


def _pipeline(gravados: list[dict[str, Any]], falhar: bool = False) -> PipelineContratos:
    registrador = MagicMock()
    registrador.registrar_pagina.return_value = ReferenciaRequisicao(id_requisicao=7, id_carga=1)

    @contextmanager
    def fabrica() -> Iterator[_Uow]:
        yield _Uow(gravados, falhar)

    return PipelineContratos(
        registrador=registrador,
        fabrica_uow=fabrica,  # type: ignore[arg-type]
        extratores={},
        planejador=MagicMock(),
        cod_empresa_escopo="01",
        diretorio_painel=Path("."),
    )


def _contexto() -> ContextoCarga:
    return ContextoCarga(
        id_carga=1,
        origem=OrigemDado.SOF_API,
        endpoint=Endpoint.CONTRATOS,
        competencia=Competencia(ano=2026, mes=3),
        codigo_execucao="TESTE:dedupe",
    )


def _processar(pipeline: PipelineContratos, totais: _Totais, num: int, itens: Any) -> None:
    pipeline._processar_pagina(
        _contexto(),
        TRANSFORMADORES[Endpoint.CONTRATOS](),
        _pagina(num, itens),
        Competencia(ano=2026, mes=3),
        date(2026, 3, 10),
        totais,
    )


def test_evento_repetido_em_paginas_diferentes_da_mesma_carga_e_gravado_uma_vez() -> None:
    gravados: list[dict[str, Any]] = []
    pipeline = _pipeline(gravados)
    totais = _Totais()
    _processar(pipeline, totais, 1, [_item(5, 10), _item(6, 10)])
    _processar(pipeline, totais, 2, [_item(5, 10), _item(5, 11)])  # (5, 10) repete a página 1
    chaves = [(g["sk_contrato"], g["cod_origem_dado"], g["nk_evento"]) for g in gravados]
    assert len(chaves) == 3
    assert len(set(chaves)) == 3


def test_evento_igual_em_contratos_diferentes_nao_e_duplicata() -> None:
    gravados: list[dict[str, Any]] = []
    pipeline = _pipeline(gravados)
    totais = _Totais()
    _processar(pipeline, totais, 1, [_item(5, 10)])
    _processar(pipeline, totais, 2, [_item(6, 10)])
    assert len(gravados) == 2


def test_pagina_que_falha_nao_marca_a_chave_como_vista() -> None:
    gravados: list[dict[str, Any]] = []
    totais = _Totais()
    with pytest.raises(RuntimeError):
        _processar(_pipeline(gravados, falhar=True), totais, 1, [_item(5, 10)])
    assert totais.chaves_unicas == set()
    _processar(_pipeline(gravados), totais, 1, [_item(5, 10)])
    assert len(gravados) == 1

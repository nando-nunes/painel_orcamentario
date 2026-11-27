"""``ServicoPainelCargas``: agrega os resultados das cargas de ETL para o painel visual Web.

Consome ``RepositorioConsultas`` (somente leitura) para montar:

- histórico completo de ``controle_carga`` unido a ``vw_qualidade_carga``;
- KPIs consolidados de execuções, requisições, linhas lidas/inseridas/atualizadas/rejeitadas;
- matriz de cobertura dos 28 endpoints em escopo na Fase 1;
- inventário de contagens das 30 dimensões, 13 tabelas fato e 5 pontes de ``dw_smdhc``;
- detalhamento de ``etl_requisicao`` e ``erro_registro_carga`` por ``id_carga``.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Protocol, runtime_checkable

from smdhc_etl.db.repositorios.consultas import RepositorioConsultas
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.enums import StatusCarga
from smdhc_etl.errors import ErroIntegridadeInterna
from smdhc_etl.utils.lgpd import mascarar_json, mascarar_texto

__all__ = [
    "FormatoExportacao",
    "ServicoPainelCargas",
    "ServicoPainelCargasPadrao",
    "TipoExportacao",
    "extrair_competencia_codigo",
    "extrair_endpoint_codigo",
    "serializar_csv_exportacao",
    "serializar_json_exportacao",
]

type TipoExportacao = Literal["cargas", "requisicoes", "erros"]
type FormatoExportacao = Literal["json", "csv"]


def extrair_endpoint_codigo(
    codigo_execucao: str, parametros: dict[str, Any] | None = None
) -> str | None:
    """Extrai o código do endpoint a partir de ``codigo_execucao`` (``ORIGEM:EP:COMP:SUFIXO``)."""
    partes = codigo_execucao.split(":")
    if len(partes) >= 2 and partes[1]:
        return partes[1]
    if isinstance(parametros, dict) and isinstance(parametros.get("endpoint"), str):
        return str(parametros["endpoint"])
    return None


def extrair_competencia_codigo(codigo_execucao: str) -> str | None:
    """Extrai a competência (``AAAA-MM``) de ``codigo_execucao``, ou ``None`` se sem competência."""
    partes = codigo_execucao.split(":")
    if len(partes) >= 3 and partes[2] and partes[2] != "SEM_COMPETENCIA":
        return partes[2]
    return None


def _calcular_duracao_segundos(iniciado_em: Any, finalizado_em: Any) -> float | None:
    if isinstance(iniciado_em, datetime) and isinstance(finalizado_em, datetime):
        return round(max(0.0, (finalizado_em - iniciado_em).total_seconds()), 2)
    return None


LIMITE_EXPORTACAO_PADRAO = 1000
"""Linhas exportadas sem ``limite`` nem ``id_carga`` (as mais recentes)."""


def _enriquecer_carga(linha: dict[str, Any]) -> dict[str, Any]:
    codigo = str(linha.get("codigo_execucao") or "")
    parametros = linha.get("parametros")
    params_dict = parametros if isinstance(parametros, dict) else None
    iniciado_em = linha.get("iniciado_em")
    finalizado_em = linha.get("finalizado_em")
    return {
        **linha,
        "endpoint": extrair_endpoint_codigo(codigo, params_dict),
        "competencia": extrair_competencia_codigo(codigo),
        "duracao_segundos": _calcular_duracao_segundos(iniciado_em, finalizado_em),
    }


def _proteger_erro(erro: dict[str, Any]) -> dict[str, Any]:
    """Tira CPF e nome de pessoa física de uma linha de ``erro_registro_carga`` (LGPD).

    ``dados_rejeitados`` é a linha bruta da fonte, com o documento e o nome do credor. A chave do
    registro e o motivo do erro são texto livre. Só as linhas de erro passam por aqui: cargas e
    requisições não têm dado pessoal, e a máscara por valor estragaria os hashes (161 hashes
    de ``etl_requisicao`` têm 11 dígitos seguidos que passam na conta do CPF).
    """
    protegido = dict(erro)
    if "dados_rejeitados" in protegido:
        protegido["dados_rejeitados"] = mascarar_json(protegido["dados_rejeitados"])
    for coluna in ("chave_registro", "motivo_erro"):
        valor = protegido.get(coluna)
        if isinstance(valor, str):
            protegido[coluna] = mascarar_texto(valor)
    return protegido


def _serializar_escalar(valor: Any) -> Any:
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return str(valor)
    return str(valor)


def serializar_json_exportacao(linhas: Sequence[dict[str, Any]]) -> str:
    """Serializa ``linhas`` em JSON formatado UTF-8 (datas em ISO 8601 e ``Decimal`` como texto)."""
    return json.dumps(list(linhas), ensure_ascii=False, indent=2, default=_serializar_escalar)


def serializar_csv_exportacao(linhas: Sequence[dict[str, Any]]) -> str:
    """Serializa ``linhas`` em CSV UTF-8 com BOM (objetos/listas JSON em texto compacto)."""
    buffer = io.StringIO()
    buffer.write("\ufeff")
    if not linhas:
        return buffer.getvalue()
    colunas: list[str] = []
    vistas: set[str] = set()
    for linha in linhas:
        for chave in linha:
            if chave not in vistas:
                vistas.add(chave)
                colunas.append(chave)
    escritor = csv.DictWriter(buffer, fieldnames=colunas, lineterminator="\n")
    escritor.writeheader()
    for linha in linhas:
        linha_plana: dict[str, str] = {}
        for col in colunas:
            val = linha.get(col)
            if val is None:
                linha_plana[col] = ""
            elif isinstance(val, (dict, list)):
                linha_plana[col] = json.dumps(val, ensure_ascii=False, default=_serializar_escalar)
            elif isinstance(val, (datetime, date)):
                linha_plana[col] = val.isoformat()
            else:
                linha_plana[col] = str(val)
        escritor.writerow(linha_plana)
    return buffer.getvalue()


@runtime_checkable
class ServicoPainelCargas(Protocol):
    """Contrato do serviço de consulta do painel gráfico de cargas."""

    def obter_resumo(self, *, ultimas: int = 200) -> dict[str, Any]:
        """Devolve KPIs, lista de cargas, matriz dos 28 endpoints e contagens de ``dw_smdhc``."""
        ...

    def detalhar_carga(self, id_carga: int, *, limite_itens: int = 500) -> dict[str, Any]:
        """Devolve os detalhes da carga ``id_carga``, suas requisições e registros rejeitados."""
        ...

    def exportar(
        self,
        tipo: TipoExportacao,
        *,
        formato: FormatoExportacao = "json",
        id_carga: int | None = None,
        limite: int | None = None,
    ) -> tuple[str, str, str]:
        """Exporta ``cargas``, ``requisicoes`` ou ``erros`` em ``json`` ou ``csv``."""
        ...


class ServicoPainelCargasPadrao:
    """Implementação padrão de ``ServicoPainelCargas`` sobre ``RepositorioConsultas``."""

    def __init__(self, consultas: RepositorioConsultas) -> None:
        self._consultas = consultas

    def __repr__(self) -> str:
        return f"{type(self).__name__}(consultas={self._consultas!r})"

    def obter_resumo(self, *, ultimas: int = 200) -> dict[str, Any]:
        """Agrega histórico de cargas, KPIs, cobertura dos endpoints e contagens de ``dw_smdhc``."""
        brutas = self._consultas.listar_cargas(ultimas=ultimas)
        cargas = [_enriquecer_carga(item) for item in brutas]
        tabelas_dw = self._consultas.contar_tabelas_dw()

        por_status: dict[str, int] = {status.value: 0 for status in StatusCarga}
        total_req = 0
        total_lidas = 0
        total_ins = 0
        total_atu = 0
        total_rej = 0

        por_endpoint: dict[str, list[dict[str, Any]]] = {}
        for carga in cargas:
            st = str(carga.get("status") or "")
            por_status[st] = por_status.get(st, 0) + 1
            total_req += int(carga.get("qtd_requisicoes") or 0)
            total_lidas += int(carga.get("qtd_linhas_lidas") or 0)
            total_ins += int(carga.get("qtd_linhas_inseridas") or 0)
            total_atu += int(carga.get("qtd_linhas_atualizadas") or 0)
            total_rej += int(carga.get("qtd_linhas_rejeitadas") or 0)
            ep_nome = carga.get("endpoint")
            if isinstance(ep_nome, str) and ep_nome:
                por_endpoint.setdefault(ep_nome, []).append(carga)

        endpoints_escopo = [ep for ep in Endpoint if ESPECIFICACOES[ep].escopo_fase1]
        cobertura: list[dict[str, Any]] = []
        executados = 0
        for ep in endpoints_escopo:
            espec = ESPECIFICACOES[ep]
            historico_ep = por_endpoint.get(ep.value, [])
            ultima = historico_ep[0] if historico_ep else None
            if ultima is not None:
                executados += 1
            cobertura.append(
                {
                    "endpoint": ep.value,
                    "origem": espec.origem.value,
                    "metodo": espec.metodo.value,
                    "tabelas_destino": list(espec.tabelas_destino),
                    "qtd_execucoes": len(historico_ep),
                    "ultimo_id_carga": ultima["id_carga"] if ultima else None,
                    "ultimo_status": ultima["status"] if ultima else None,
                    "ultima_competencia": ultima["competencia"] if ultima else None,
                    "ultimo_finalizado_em": (
                        ultima["finalizado_em"] or ultima["iniciado_em"] if ultima else None
                    ),
                    "total_lidas": sum(int(c.get("qtd_linhas_lidas") or 0) for c in historico_ep),
                    "total_inseridas": sum(
                        int(c.get("qtd_linhas_inseridas") or 0) for c in historico_ep
                    ),
                    "total_atualizadas": sum(
                        int(c.get("qtd_linhas_atualizadas") or 0) for c in historico_ep
                    ),
                    "total_rejeitadas": sum(
                        int(c.get("qtd_linhas_rejeitadas") or 0) for c in historico_ep
                    ),
                }
            )

        return {
            "kpis": {
                "total_cargas": len(cargas),
                "por_status": por_status,
                "total_requisicoes": total_req,
                "total_linhas_lidas": total_lidas,
                "total_linhas_inseridas": total_ins,
                "total_linhas_atualizadas": total_atu,
                "total_linhas_rejeitadas": total_rej,
                "endpoints_em_escopo": len(endpoints_escopo),
                "endpoints_executados": executados,
            },
            "cargas": cargas,
            "cobertura_endpoints": cobertura,
            "tabelas_dw": tabelas_dw,
        }

    def detalhar_carga(self, id_carga: int, *, limite_itens: int = 500) -> dict[str, Any]:
        """Devolve a carga ``id_carga`` enriquecida, suas requisições e erros de registro."""
        detalhe = self._consultas.detalhar_carga(id_carga, limite_itens=limite_itens)
        carga_bruta = detalhe.get("carga")
        return {
            "carga": _enriquecer_carga(carga_bruta) if isinstance(carga_bruta, dict) else None,
            "requisicoes": detalhe.get("requisicoes", []),
            "rejeitados": [_proteger_erro(erro) for erro in detalhe.get("rejeitados", [])],
        }

    def exportar(
        self,
        tipo: TipoExportacao,
        *,
        formato: FormatoExportacao = "json",
        id_carga: int | None = None,
        limite: int | None = None,
    ) -> tuple[str, str, str]:
        """Exporta ``cargas``, ``requisicoes`` ou ``erros`` como ``(conteudo, tipo, arquivo)``.

        Sem ``limite``: com ``id_carga``, exporta todas as linhas da carga (requisições e erros);
        sem ``id_carga``, as ``LIMITE_EXPORTACAO_PADRAO`` mais recentes.
        """
        limite_efetivo = (
            limite
            if limite is not None
            else (None if id_carga is not None else LIMITE_EXPORTACAO_PADRAO)
        )
        if tipo == "cargas":
            if id_carga is not None:
                carga = self._consultas.detalhar_carga(id_carga, limite_itens=1).get("carga")
                linhas = [] if carga is None else [_enriquecer_carga(carga)]
            else:
                brutas = self._consultas.listar_cargas(
                    ultimas=limite_efetivo or LIMITE_EXPORTACAO_PADRAO
                )
                linhas = [_enriquecer_carga(item) for item in brutas]
        elif tipo == "requisicoes":
            linhas = self._consultas.listar_requisicoes(id_carga=id_carga, limite=limite_efetivo)
        elif tipo == "erros":
            linhas = [
                _proteger_erro(erro)
                for erro in self._consultas.listar_erros(id_carga=id_carga, limite=limite_efetivo)
            ]
        else:
            raise ErroIntegridadeInterna(f"Tipo de exportação desconhecido: {tipo!r}.")

        sufixo_carga = f"_carga_{id_carga}" if id_carga is not None else ""
        if formato == "json":
            return (
                serializar_json_exportacao(linhas),
                "application/json; charset=utf-8",
                f"smdhc_{tipo}{sufixo_carga}.json",
            )
        if formato == "csv":
            return (
                serializar_csv_exportacao(linhas),
                "text/csv; charset=utf-8",
                f"smdhc_{tipo}{sufixo_carga}.csv",
            )
        raise ErroIntegridadeInterna(f"Formato de exportação desconhecido: {formato!r}.")

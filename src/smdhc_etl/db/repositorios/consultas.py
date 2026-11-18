"""``RepositorioConsultas``: leituras do ETL em ``dw_smdhc`` (planejamento, status e verificação).

Usado pelo planejador de requisições (combinações que só existem depois de outra carga), pela CLI
``smdhc-etl status`` (``vw_qualidade_carga``) e por ``smdhc-etl verificar-banco``. Só faz
``SELECT``: cada chamada pega uma conexão do pool de escrita do ETL, lê e desfaz a transação
(``rollback``) antes de devolvê-la, sem gravar nada.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any, Final, Protocol

from sqlalchemy import ColumnElement, Select, func, literal, select, text, union_all
from sqlalchemy.sql import Executable

from smdhc_etl.db.pools import PoolConexoes
from smdhc_etl.db.schema_api import SCHEMA_API, VIEWS_API
from smdhc_etl.db.schema_dw import (
    CFG_ENDPOINT,
    CONTROLE_CARGA,
    D_CATEGORIA_DESPESA,
    D_CONTRATO,
    D_CREDOR,
    D_ELEMENTO,
    D_EMPENHO,
    D_EMPRESA,
    D_GRUPO_DESPESA,
    D_MODALIDADE,
    D_SUBELEMENTO,
    ERRO_REGISTRO_CARGA,
    ETL_REQUISICAO,
    F_EMPENHO_SNAPSHOT_MENSAL,
    SCHEMA_DW,
    TABELAS,
    VIEW_QUALIDADE_CARGA,
)
from smdhc_etl.db.sql import compilar
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.dimensoes import DIMENSOES, Dimensao
from smdhc_etl.domain.enums import StatusCorrecao, StatusSof
from smdhc_etl.domain.tipos import MEMBRO_DESCONHECIDO
from smdhc_etl.errors import ErroIntegridadeInterna

__all__ = ["NIVEIS_NATUREZA", "RepositorioConsultas", "RepositorioConsultasPsycopg"]

NIVEIS_NATUREZA: Final[Mapping[Dimensao, int]] = MappingProxyType(
    {
        Dimensao.CATEGORIA_DESPESA: 1,
        Dimensao.GRUPO_DESPESA: 2,
        Dimensao.MODALIDADE: 3,
        Dimensao.ELEMENTO: 4,
        Dimensao.SUBELEMENTO: 5,
    }
)
"""Profundidade de cada nível da natureza: quantos códigos o caminho até ele tem."""


class RepositorioConsultas(Protocol):
    """Leituras do ETL sobre ``dw_smdhc``, sem gravação."""

    def caminhos_natureza(self, ano: int, nivel: Dimensao) -> list[tuple[str, ...]]:
        """Caminhos de códigos (categoria até ``nivel``) gravados no exercício ``ano``."""
        ...

    def empenhos_da_competencia(self, ano: int, mes: int) -> list[tuple[int, str, int]]:
        """``(ano_empenho, cod_empresa, cod_empenho)`` do snapshot mensal da competência."""
        ...

    def contratos_do_exercicio(self, ano: int) -> list[tuple[int, str, int]]:
        """``(ano_contrato, cod_empresa, cod_contrato_sof)`` dos contratos do exercício."""
        ...

    def credores_inferidos(self) -> list[str]:
        """CNPJ (14 dígitos) dos credores cuja versão ativa ainda é só inferida."""
        ...

    def consultar_status(self, *, id_carga: int | None, ultimas: int) -> list[dict[str, Any]]:
        """Linhas de ``vw_qualidade_carga``: a carga pedida ou as ``ultimas`` mais recentes."""
        ...

    def verificar_banco(self, *, usuario_leitura: str) -> dict[str, Any]:
        """Confere endpoints, views, membros -1 e permissões; ``"ok"`` resume o resultado."""
        ...

    def listar_cargas(self, *, ultimas: int = 200) -> list[dict[str, Any]]:
        """``controle_carga`` das ``ultimas`` cargas, com requisições e erros agregados só delas."""
        ...

    def detalhar_carga(self, id_carga: int, *, limite_itens: int = 500) -> dict[str, Any]:
        """Devolve a carga, suas requisições (``etl_requisicao``) e rejeições."""
        ...

    def listar_requisicoes(
        self, *, id_carga: int | None = None, limite: int | None = 1000
    ) -> list[dict[str, Any]]:
        """Requisições de ``etl_requisicao`` (de ``id_carga`` ou as últimas; ``None``: todas)."""
        ...

    def listar_erros(
        self, *, id_carga: int | None = None, limite: int | None = 1000
    ) -> list[dict[str, Any]]:
        """Rejeições de ``erro_registro_carga`` (de ``id_carga`` ou últimas; ``None``: todas)."""
        ...

    def contar_tabelas_dw(self) -> list[dict[str, Any]]:
        """Devolve a contagem de registros das dimensões, fatos e pontes de ``dw_smdhc``."""
        ...


def _caminho_natureza(ano: int, nivel: Dimensao) -> Select[Any]:
    """``SELECT`` dos códigos da categoria até ``nivel``, subindo pelas ``sk_*`` dos pais."""
    profundidade = NIVEIS_NATUREZA.get(nivel)
    if profundidade is None:
        raise ErroIntegridadeInterna(f"{nivel!r} não é um nível da natureza da despesa.")
    cat, grp, mod, ele, sub = (
        D_CATEGORIA_DESPESA,
        D_GRUPO_DESPESA,
        D_MODALIDADE,
        D_ELEMENTO,
        D_SUBELEMENTO,
    )
    colunas: list[ColumnElement[Any]] = [cat.c.cod_categoria]
    origem: Any = cat
    filtro: list[ColumnElement[bool]] = [cat.c.sk_categoria_despesa > 0]
    niveis = (
        (grp, grp.c.cod_grupo, grp.c.sk_categoria_despesa == cat.c.sk_categoria_despesa),
        (mod, mod.c.cod_modalidade, mod.c.sk_grupo_despesa == grp.c.sk_grupo_despesa),
        (ele, ele.c.cod_elemento, ele.c.sk_modalidade == mod.c.sk_modalidade),
        (sub, sub.c.cod_subelemento, sub.c.sk_elemento == ele.c.sk_elemento),
    )
    ultimo = cat
    for tabela, coluna, juncao in niveis[: profundidade - 1]:
        origem = origem.join(tabela, juncao)
        colunas.append(coluna)
        ultimo = tabela
    filtro.append(ultimo.c.ano_exercicio == ano)
    filtro.append(ultimo.c[DIMENSOES[nivel].coluna_sk] > 0)
    return select(*colunas).select_from(origem).where(*filtro).distinct().order_by(*colunas)


class RepositorioConsultasPsycopg:
    """Implementação psycopg de ``RepositorioConsultas`` sobre o pool de escrita do ETL.

    O construtor recebe uma função que devolve o pool já aberto (a composição o abre na primeira
    chamada) e não conecta. O ``repr`` não expõe o pool nem dados de acesso.
    """

    def __init__(self, obter_pool: Callable[[], PoolConexoes]) -> None:
        """Guarda a fábrica do pool, sem conectar."""
        self._obter_pool = obter_pool

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def _ler(self, consulta: Executable) -> list[tuple[Any, ...]]:
        sql_txt, params = compilar(consulta)
        pool = self._obter_pool()
        conexao = pool.getconn()
        try:
            with conexao.cursor() as cur:
                cur.execute(sql_txt, params)
                return [tuple(linha) for linha in cur.fetchall()]
        finally:
            try:
                conexao.rollback()
            finally:
                pool.putconn(conexao)

    def caminhos_natureza(self, ano: int, nivel: Dimensao) -> list[tuple[str, ...]]:
        """Caminhos de códigos (categoria até ``nivel``) gravados no exercício ``ano``.

        Raises:
            ErroIntegridadeInterna: se ``nivel`` não é categoria, grupo, modalidade, elemento ou
                subelemento.
        """
        return [tuple(str(v) for v in linha) for linha in self._ler(_caminho_natureza(ano, nivel))]

    def empenhos_da_competencia(self, ano: int, mes: int) -> list[tuple[int, str, int]]:
        """Empenhos do snapshot mensal da competência, de qualquer carga e origem."""
        fato, empenho, empresa = F_EMPENHO_SNAPSHOT_MENSAL, D_EMPENHO, D_EMPRESA
        consulta = (
            select(empenho.c.ano_empenho, empresa.c.cod_empresa, empenho.c.cod_empenho)
            .select_from(
                fato.join(empenho, fato.c.sk_empenho == empenho.c.sk_empenho).join(
                    empresa, empenho.c.sk_empresa == empresa.c.sk_empresa
                )
            )
            .where(
                fato.c.ano_referencia == ano,
                fato.c.mes_referencia == mes,
                empenho.c.sk_empenho > 0,
                empresa.c.sk_empresa > 0,
            )
            .distinct()
            .order_by(empenho.c.ano_empenho, empresa.c.cod_empresa, empenho.c.cod_empenho)
        )
        return [(int(a), str(e), int(c)) for a, e, c in self._ler(consulta)]

    def contratos_do_exercicio(self, ano: int) -> list[tuple[int, str, int]]:
        """Contratos do exercício com código SOF, para ``credoresDeContrato``."""
        contrato, empresa = D_CONTRATO, D_EMPRESA
        consulta = (
            select(contrato.c.ano_contrato, empresa.c.cod_empresa, contrato.c.cod_contrato_sof)
            .select_from(contrato.join(empresa, contrato.c.sk_empresa == empresa.c.sk_empresa))
            .where(
                contrato.c.ano_contrato == ano,
                contrato.c.cod_contrato_sof.is_not(None),
                contrato.c.sk_contrato > 0,
                empresa.c.sk_empresa > 0,
            )
            .distinct()
            .order_by(empresa.c.cod_empresa, contrato.c.cod_contrato_sof)
        )
        return [(int(a), str(e), int(c)) for a, e, c in self._ler(consulta)]

    def credores_inferidos(self) -> list[str]:
        """CNPJ de credores ativos sem atributos (``hash_atributos`` nulo); nunca CPF."""
        credor = D_CREDOR
        consulta = (
            select(credor.c.num_cpf_cnpj)
            .where(
                credor.c.versao_ativa.is_(True),
                credor.c.hash_atributos.is_(None),
                credor.c.sk_credor > 0,
                func.length(credor.c.num_cpf_cnpj) == 14,
            )
            .distinct()
            .order_by(credor.c.num_cpf_cnpj)
        )
        return [str(linha[0]) for linha in self._ler(consulta)]

    def consultar_status(self, *, id_carga: int | None, ultimas: int) -> list[dict[str, Any]]:
        """Lê ``dw_smdhc.vw_qualidade_carga`` (a carga ``id_carga`` ou as ``ultimas``)."""
        if ultimas < 1:
            raise ErroIntegridadeInterna(f"ultimas deve ser >= 1 (recebido: {ultimas}).")
        vista = VIEW_QUALIDADE_CARGA
        consulta = select(*vista.c)
        if id_carga is not None:
            consulta = consulta.where(vista.c.id_carga == id_carga)
        consulta = consulta.order_by(vista.c.id_carga.desc()).limit(ultimas)
        nomes = [coluna.name for coluna in vista.c]
        return [dict(zip(nomes, linha, strict=True)) for linha in self._ler(consulta)]

    def verificar_banco(self, *, usuario_leitura: str) -> dict[str, Any]:
        """Confere, só com ``SELECT``, o que o código espera do banco.

        - ``endpoints``: as linhas de ``cfg_endpoint`` contra ``Endpoint``;
        - ``views``: as views de ``api_smdhc`` contra ``VIEWS_API``;
        - ``membros_desconhecidos``: o membro -1 de cada uma das 30 dimensões;
        - ``permissoes``: o login do ETL grava em ``controle_carga``; o login de leitura lê
          ``api_smdhc`` e não lê ``dw_smdhc``.

        Returns:
            Um dicionário por verificação, cada um com ``"ok"``, e ``"ok"`` geral.
        """
        esperados_ep = {ep.value for ep in Endpoint}
        encontrados_ep = {str(linha[0]) for linha in self._ler(select(CFG_ENDPOINT.c.cod_endpoint))}
        consulta_views = text(
            "SELECT table_name FROM information_schema.views WHERE table_schema = :schema"
        ).bindparams(schema=SCHEMA_API)
        encontradas_vw = {str(linha[0]) for linha in self._ler(consulta_views)}
        esperadas_vw = set(VIEWS_API)

        sem_membro: list[str] = []
        for espec in DIMENSOES.values():
            tabela = TABELAS[espec.tabela]
            contagem = self._ler(
                select(func.count())
                .select_from(tabela)
                .where(tabela.c[espec.coluna_sk] == MEMBRO_DESCONHECIDO)
            )
            if not contagem or int(contagem[0][0]) != 1:
                sem_membro.append(espec.tabela)

        permissoes = self._verificar_permissoes(usuario_leitura)
        resultado: dict[str, Any] = {
            "endpoints": {
                "esperados": len(esperados_ep),
                "encontrados": len(encontrados_ep),
                "faltando": sorted(esperados_ep - encontrados_ep),
                "sobrando": sorted(encontrados_ep - esperados_ep),
                "ok": encontrados_ep == esperados_ep,
            },
            "views": {
                "esperadas": len(esperadas_vw),
                "encontradas": len(encontradas_vw & esperadas_vw),
                "faltando": sorted(esperadas_vw - encontradas_vw),
                "ok": esperadas_vw <= encontradas_vw,
            },
            "membros_desconhecidos": {
                "dimensoes": len(DIMENSOES),
                "sem_membro": sem_membro,
                "ok": not sem_membro,
            },
            "permissoes": permissoes,
        }
        resultado["ok"] = all(item["ok"] for item in resultado.values())
        return resultado

    def _verificar_permissoes(self, usuario_leitura: str) -> dict[str, Any]:
        tabela_carga = f"{SCHEMA_DW}.controle_carga"
        view_publica = f"{SCHEMA_API}.{next(iter(VIEWS_API))}"
        [(etl_grava,)] = self._ler(
            text("SELECT has_table_privilege(current_user, :tabela, 'INSERT')").bindparams(
                tabela=tabela_carga
            )
        )
        [(existe,)] = self._ler(
            text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :usuario)").bindparams(
                usuario=usuario_leitura
            )
        )
        leitura_api = leitura_dw = None
        if existe:
            [(leitura_api, leitura_dw)] = self._ler(
                text(
                    "SELECT has_table_privilege(:usuario, :view, 'SELECT'), "
                    "has_table_privilege(:usuario, :tabela, 'SELECT')"
                ).bindparams(usuario=usuario_leitura, view=view_publica, tabela=tabela_carga)
            )
        return {
            "etl_grava_controle_carga": bool(etl_grava),
            "login_leitura_existe": bool(existe),
            "leitura_le_api_smdhc": leitura_api,
            "leitura_bloqueada_em_dw_smdhc": None if leitura_dw is None else not leitura_dw,
            "ok": bool(etl_grava) and bool(existe) and bool(leitura_api) and not leitura_dw,
        }

    def listar_cargas(self, *, ultimas: int = 200) -> list[dict[str, Any]]:
        """``controle_carga`` das ``ultimas`` cargas, com requisições e erros agregados só delas.

        Não usa ``vw_qualidade_carga``: essa view agrega ``etl_requisicao`` e
        ``erro_registro_carga`` sobre todo o histórico de cargas antes de qualquer ``LIMIT``, o
        que já causou ``QueryCanceled`` por ``statement_timeout`` com ``ultimas=250``. Aqui, uma
        CTE escolhe primeiro as ``ultimas`` cargas (``ORDER BY id_carga DESC LIMIT``) e só então
        agrega requisições e erros, cada um em sua própria CTE, para os ``id_carga`` resultantes;
        cargas sem requisições ou sem erros continuam aparecendo, com as contagens em 0
        (``COALESCE``), igual ao que ``vw_qualidade_carga`` já devolvia.
        """
        if ultimas < 1:
            raise ErroIntegridadeInterna(f"ultimas deve ser >= 1 (recebido: {ultimas}).")
        cc, req, err = CONTROLE_CARGA, ETL_REQUISICAO, ERRO_REGISTRO_CARGA
        colunas_cc = [
            cc.c.id_carga,
            cc.c.codigo_execucao,
            cc.c.cod_origem_dado,
            cc.c.iniciado_em,
            cc.c.finalizado_em,
            cc.c.status,
            cc.c.tipo_carga,
            cc.c.janela_inicial,
            cc.c.janela_final,
            cc.c.parametros,
            cc.c.qtd_requisicoes,
            cc.c.qtd_linhas_lidas,
            cc.c.qtd_linhas_inseridas,
            cc.c.qtd_linhas_atualizadas,
            cc.c.qtd_linhas_rejeitadas,
            cc.c.mensagem_erro,
        ]
        recentes = (
            select(*colunas_cc).order_by(cc.c.id_carga.desc()).limit(ultimas).cte("cargas_recentes")
        )
        requisicoes = (
            select(
                req.c.id_carga,
                func.count(req.c.id_requisicao).label("qtd_requisicoes_registrada"),
                func.count(req.c.id_requisicao)
                .filter(req.c.status_sof == StatusSof.OK.value)
                .label("qtd_requisicoes_ok"),
                func.count(req.c.id_requisicao)
                .filter(req.c.status_sof.in_((StatusSof.ERRO_HTTP.value, StatusSof.ERRO_SOF.value)))
                .label("qtd_requisicoes_erro"),
            )
            .select_from(req.join(recentes, req.c.id_carga == recentes.c.id_carga))
            .group_by(req.c.id_carga)
            .cte("requisicoes_das_recentes")
        )
        erros = (
            select(
                err.c.id_carga,
                func.count(err.c.id_erro)
                .filter(err.c.status_correcao == StatusCorrecao.PENDENTE.value)
                .label("erros_pendentes"),
            )
            .select_from(err.join(recentes, err.c.id_carga == recentes.c.id_carga))
            .group_by(err.c.id_carga)
            .cte("erros_das_recentes")
        )
        colunas = [
            *[recentes.c[coluna.name] for coluna in colunas_cc],
            func.coalesce(requisicoes.c.qtd_requisicoes_registrada, 0).label(
                "qtd_requisicoes_registrada"
            ),
            func.coalesce(requisicoes.c.qtd_requisicoes_ok, 0).label("qtd_requisicoes_ok"),
            func.coalesce(requisicoes.c.qtd_requisicoes_erro, 0).label("qtd_requisicoes_erro"),
            func.coalesce(erros.c.erros_pendentes, 0).label("erros_pendentes"),
        ]
        consulta = (
            select(*colunas)
            .select_from(
                recentes.outerjoin(
                    requisicoes, recentes.c.id_carga == requisicoes.c.id_carga
                ).outerjoin(erros, recentes.c.id_carga == erros.c.id_carga)
            )
            .order_by(recentes.c.id_carga.desc())
        )
        nomes = [coluna.name for coluna in colunas_cc] + [
            "qtd_requisicoes_registrada",
            "qtd_requisicoes_ok",
            "qtd_requisicoes_erro",
            "erros_pendentes",
        ]
        return [dict(zip(nomes, linha, strict=True)) for linha in self._ler(consulta)]

    def detalhar_carga(self, id_carga: int, *, limite_itens: int = 500) -> dict[str, Any]:
        """Devolve a carga, suas requisições (``etl_requisicao``) e rejeições."""
        if id_carga < 1 or limite_itens < 1:
            raise ErroIntegridadeInterna("id_carga e limite_itens devem ser >= 1.")
        cc, vq = CONTROLE_CARGA, VIEW_QUALIDADE_CARGA
        colunas_carga = [
            cc.c.id_carga,
            cc.c.codigo_execucao,
            cc.c.cod_origem_dado,
            cc.c.iniciado_em,
            cc.c.finalizado_em,
            cc.c.status,
            cc.c.tipo_carga,
            cc.c.janela_inicial,
            cc.c.janela_final,
            cc.c.parametros,
            cc.c.qtd_requisicoes,
            cc.c.qtd_linhas_lidas,
            cc.c.qtd_linhas_inseridas,
            cc.c.qtd_linhas_atualizadas,
            cc.c.qtd_linhas_rejeitadas,
            cc.c.mensagem_erro,
            vq.c.qtd_requisicoes_registrada,
            vq.c.qtd_requisicoes_ok,
            vq.c.qtd_requisicoes_erro,
            vq.c.erros_pendentes,
        ]
        consulta_carga = (
            select(*colunas_carga)
            .select_from(cc.outerjoin(vq, cc.c.id_carga == vq.c.id_carga))
            .where(cc.c.id_carga == id_carga)
        )
        nomes_carga = [col.name for col in colunas_carga]
        linhas_carga = [
            dict(zip(nomes_carga, linha, strict=True)) for linha in self._ler(consulta_carga)
        ]

        return {
            "carga": linhas_carga[0] if linhas_carga else None,
            "requisicoes": self.listar_requisicoes(id_carga=id_carga, limite=limite_itens),
            "rejeitados": self.listar_erros(id_carga=id_carga, limite=limite_itens),
        }

    def listar_requisicoes(
        self, *, id_carga: int | None = None, limite: int | None = 1000
    ) -> list[dict[str, Any]]:
        """Lista requisições de ``etl_requisicao`` (de ``id_carga`` ou as últimas).

        ``limite=None`` devolve todas (uso: exportar uma carga inteira).
        """
        if limite is not None and limite < 1:
            raise ErroIntegridadeInterna("limite deve ser >= 1.")
        req = ETL_REQUISICAO
        colunas_req = [
            req.c.id_requisicao,
            req.c.id_carga,
            req.c.cod_endpoint,
            req.c.metodo,
            req.c.finalidade,
            req.c.url_sem_credencial,
            req.c.parametros,
            req.c.num_pagina,
            req.c.ano_referencia,
            req.c.mes_referencia,
            req.c.qtd_paginas,
            req.c.http_status,
            req.c.status_sof,
            req.c.mensagem_sof,
            req.c.qtd_registros,
            req.c.iniciado_em,
            req.c.finalizado_em,
        ]
        consulta_req = select(*colunas_req)
        if id_carga is not None:
            consulta_req = consulta_req.where(req.c.id_carga == id_carga).order_by(
                req.c.id_requisicao.asc()
            )
        else:
            consulta_req = consulta_req.order_by(req.c.id_requisicao.desc())
        if limite is not None:
            consulta_req = consulta_req.limit(limite)
        nomes_req = [col.name for col in colunas_req]
        return [dict(zip(nomes_req, linha, strict=True)) for linha in self._ler(consulta_req)]

    def listar_erros(
        self, *, id_carga: int | None = None, limite: int | None = 1000
    ) -> list[dict[str, Any]]:
        """Lista rejeições de ``erro_registro_carga`` (de ``id_carga`` ou as últimas).

        ``limite=None`` devolve todas (uso: exportar uma carga inteira).
        """
        if limite is not None and limite < 1:
            raise ErroIntegridadeInterna("limite deve ser >= 1.")
        err = ERRO_REGISTRO_CARGA
        colunas_err = [
            err.c.id_erro,
            err.c.id_carga,
            err.c.id_requisicao,
            err.c.tabela_destino,
            err.c.chave_registro,
            err.c.dados_rejeitados,
            err.c.motivo_erro,
            err.c.categoria_erro,
            err.c.criado_em,
            err.c.status_correcao,
        ]
        consulta_err = select(*colunas_err)
        if id_carga is not None:
            consulta_err = consulta_err.where(err.c.id_carga == id_carga).order_by(
                err.c.id_erro.asc()
            )
        else:
            consulta_err = consulta_err.order_by(err.c.id_erro.desc())
        if limite is not None:
            consulta_err = consulta_err.limit(limite)
        nomes_err = [col.name for col in colunas_err]
        return [dict(zip(nomes_err, linha, strict=True)) for linha in self._ler(consulta_err)]

    def contar_tabelas_dw(self) -> list[dict[str, Any]]:
        """Devolve a contagem de registros das dimensões, fatos e pontes de ``dw_smdhc``."""
        subconsultas: list[Select[Any]] = []
        for espec in DIMENSOES.values():
            tabela = TABELAS[espec.tabela]
            subconsultas.append(
                select(
                    literal(espec.tabela).label("tabela"),
                    literal("DIMENSAO").label("tipo"),
                    func.count().label("total"),
                )
                .select_from(tabela)
                .where(tabela.c[espec.coluna_sk] > 0)
            )
        for nome_tabela, tabela in TABELAS.items():
            if nome_tabela.startswith("f_"):
                subconsultas.append(
                    select(
                        literal(nome_tabela).label("tabela"),
                        literal("FATO").label("tipo"),
                        func.count().label("total"),
                    ).select_from(tabela)
                )
            elif nome_tabela.startswith("b_"):
                subconsultas.append(
                    select(
                        literal(nome_tabela).label("tabela"),
                        literal("PONTE").label("tipo"),
                        func.count().label("total"),
                    ).select_from(tabela)
                )
        linhas = self._ler(union_all(*subconsultas))
        return [
            {"tabela": str(nome), "tipo": str(tipo), "total": int(total)}
            for nome, tipo, total in linhas
        ]

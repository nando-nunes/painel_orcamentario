"""``ServicoCadastroContratos``: cadastro manual de contratos numa transação auditada.

Implementa a interface da Regra 6 do banco: toda alteração manual em contratos ocorre dentro de
uma única transação auditada (``controle_carga`` com origem ``CADASTRO``, ``etl_requisicao`` com
``CADASTRO_CONTRATOS``, método ``FILE`` e status ``OK``, ``stg_raw_json`` com o comando bruto,
gravação de ``d_contrato`` e das tabelas de fato/ponte de contrato e finalização da carga).
Não possui rota HTTP nesta fase.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from smdhc_etl.audit import RegistradorCarga
from smdhc_etl.db.uow import UnidadeDeTrabalho
from smdhc_etl.domain.tipos import ValorJson, ValorMonetario

__all__ = [
    "ComandoCadastroContrato",
    "Operador",
    "ResultadoMutacao",
    "ServicoCadastroContratos",
    "ServicoCadastroContratosPadrao",
]


class Operador(BaseModel):
    """Operador autenticado que requisita uma leitura ou mutação.

    Nesta fase, ``obter_operador`` devolve o operador configurado em ``SMDHC_OPERADOR_LOCAL``;
    posteriormente será preenchido pela integração com o Microsoft Entra ID.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    identificador: str = Field(min_length=1)


class ComandoCadastroContrato(BaseModel):
    """Comando de cadastro ou atualização manual de contrato (origem ``CADASTRO``).

    Attributes:
        ano_contrato: exercício do contrato (2000 a 2100).
        nk_contrato: chave natural do contrato em ``d_contrato``.
        cod_empresa: código da empresa de escopo (2 dígitos).
        cod_orgao: código do órgão responsável (2 dígitos).
        objeto_contrato: descrição textual do objeto contratual.
        data_assinatura: data de assinatura do contrato, quando informada.
        data_inicio_vigencia: início da vigência contratual, quando informada.
        data_fim_vigencia: término da vigência contratual, quando informada.
        val_original_contrato: valor original contratado.
        atributos_extras: campos complementares para fatos e pontes de contrato, serializados em
            ``stg_raw_json``.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    ano_contrato: int = Field(ge=2000, le=2100)
    nk_contrato: str = Field(min_length=1, max_length=160)
    cod_empresa: str = Field(default="01", pattern=r"^[0-9]{1,2}$")
    cod_orgao: str = Field(pattern=r"^[0-9]{1,2}$")
    objeto_contrato: str | None = None
    data_assinatura: date | None = None
    data_inicio_vigencia: date | None = None
    data_fim_vigencia: date | None = None
    val_original_contrato: ValorMonetario | None = None
    atributos_extras: dict[str, ValorJson] = Field(default_factory=dict)


class ResultadoMutacao(BaseModel):
    """Resultado da aplicação transacional de um ``ComandoCadastroContrato``.

    Attributes:
        id_carga: identificador da carga ``CADASTRO`` criada em ``controle_carga``.
        id_requisicao: identificador da requisição gravada em ``etl_requisicao``.
        codigo_execucao: código único de execução da carga.
        sk_contrato: chave substituta do contrato em ``d_contrato``.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    id_carga: int = Field(gt=0)
    id_requisicao: int = Field(gt=0)
    codigo_execucao: str = Field(min_length=1, max_length=100)
    sk_contrato: int = Field(gt=0)


@runtime_checkable
class ServicoCadastroContratos(Protocol):
    """Contrato do serviço de cadastro manual de contratos (sem rota HTTP nesta fase)."""

    def aplicar(self, comando: ComandoCadastroContrato, operador: Operador) -> ResultadoMutacao:
        """Executa o cadastro manual do contrato numa única transação auditada."""
        ...


class ServicoCadastroContratosPadrao:
    """Implementação padrão de ``ServicoCadastroContratos`` (stub nesta fase).

    Documenta a Regra 6 do banco, executada numa única transação sobre o pool de escrita:

    1. Inserir ``controle_carga`` com ``cod_origem_dado = 'CADASTRO'`` e parâmetros identificando
       o ``operador``.
    2. Inserir ``etl_requisicao`` com ``cod_endpoint = 'CADASTRO_CONTRATOS'``,
       ``metodo_http = 'FILE'`` e ``status_sof = 'OK'``.
    3. Inserir ``stg_raw_json`` com o payload JSON canônico do ``comando`` e seu ``hash_payload``.
    4. Resolver e gravar ``d_contrato`` e as tabelas de fato e ponte de contrato
       (``f_contrato_snapshot``, ``f_contrato_mensal``, ``f_contrato_evento``,
       ``f_contrato_indice_anual``, ``b_contrato_credor``, ``b_contrato_dotacao`` e
       ``b_contrato_coordenacao``).
    5. Finalizar a carga como ``SUCESSO`` na mesma transação; qualquer erro desfaz todas as 5
       etapas (rollback integral).
    """

    def __init__(
        self,
        fabrica_uow: Callable[[], UnidadeDeTrabalho],
        *,
        registrador: RegistradorCarga | None = None,
    ) -> None:
        """Guarda a fábrica de unidades de trabalho e o registrador opcional, sem realizar I/O."""
        self._fabrica_uow = fabrica_uow
        self._registrador = registrador

    def __repr__(self) -> str:
        return f"{type(self).__name__}(registrador_definido={self._registrador is not None})"

    def aplicar(self, comando: ComandoCadastroContrato, operador: Operador) -> ResultadoMutacao:
        """Aplica ``comando`` em nome de ``operador`` (ainda não implementado).

        Raises:
            NotImplementedError: sempre, nesta fase.
        """
        raise NotImplementedError("O cadastro manual de contratos ainda não foi implementado.")

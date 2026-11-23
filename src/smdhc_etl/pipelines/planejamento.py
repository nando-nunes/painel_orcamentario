"""``PlanejadorRequisicoes``: gera os ``PedidoExtracao`` de um endpoint numa competência.

O planejador responde a uma pergunta: com quais combinações de parâmetros cada endpoint da
API-SOF v4 deve ser chamado para cobrir **todo o escopo da competência** (as views canônicas
escolhem uma carga por competência, então a carga tem de cobrir todos os órgãos e combinações).
Cada combinação vira um ``PedidoExtracao`` (uma requisição lógica, sem ``numPagina``: a paginação é
do extrator). Os quatro endpoints do PAINEL (``PAINEL_DOTACOES``, ``PAINEL_RESERVAS``,
``PAINEL_EMPENHOS`` e ``PAINEL_LIQUIDACOES``) não são planejados: o pedido de extração deles
carrega o arquivo (``PedidoCarga.arquivo``) e não tem parâmetros de consulta. Os três fora de
escopo da fase 1 também não são planejados.

De onde vêm os parâmetros
-------------------------
Cada parâmetro de um pedido tem uma destas fontes:

- **Catálogo** (``ESPECIFICACOES[endpoint]``): os nomes de ``parametros_obrigatorios`` e de
  ``parametros_ao_menos_um`` que o DDL exige. O planejador nunca omite um obrigatório.
- **Competência**: o ano e o mês vêm de ``Competencia.ano`` e ``Competencia.mes``, e o nome do
  parâmetro é ``chave_ano`` e ``chave_mes`` do catálogo (por exemplo ``anoDotacao`` e
  ``mesDotacao`` em ``despesas``; ``anoExercicio`` e ``mesEmpenho`` em ``despesasCredor``).
  Nos endpoints com ``chave_mes`` ausente no catálogo não se envia mês. A exceção é
  ``movimentosReceita``, cujo ``chave_mes`` é ``mesAteMovimento`` (receita acumulada até o mês).
- **Escopo** (``Configuracao``): ``codEmpresa`` vem de ``escopo_empresa`` (``"01"`` por padrão) e
  ``codOrgao`` de ``escopo_orgaos`` (``("08", "34", "78", "90")`` por padrão), uma requisição por
  órgão.
- **Banco** (dados já carregados): combinações que só existem depois de outra carga. Ver
  "Dependências de dados" abaixo.

Os valores são sempre texto. Os códigos são enviados como inteiro sem zeros à esquerda
(``"1"``, não ``"01"``), porque o manual os tipa como ``Inteiro``. Pendência: confirmar o formato
com a API real; ele entra em ``hash_parametros`` e, portanto, na identidade da requisição.
Os valores são sempre texto. Os códigos são enviados preservando os zeros à esquerda da forma
canônica (``"01"``, ``"08"``), exigidos na prática pelos endpoints da API-SOF v4 em produção;
esse formato entra em ``hash_parametros`` e, portanto, na identidade da requisição.

Tabela endpoint → fonte dos parâmetros (os 24 endpoints SOF_API)
----------------------------------------------------------------
Notação: ``[C]`` catálogo (obrigatórios do DDL), ``[T]`` competência, ``[E]`` escopo, ``[B]``
banco. ``ano`` e ``mes`` são os da competência. Linhas continuadas começam com recuo.

Fatos e movimentos::

    despesas        [C] anoDotacao, mesDotacao ← [T] ano, mes
                    [E] codEmpresa; codOrgao (uma requisição por órgão)
                    [B] refino opcional por combinação distinta de dotações da competência
                        (codUnidade, codFuncao, codSubFuncao, codProjetoAtividade, codPrograma,
                        codCategoria → codGrupo → codModalidade → codElemento, codFonteRecurso)
    despesasCredor  [C] anoExercicio ← [T] ano; mesEmpenho ← [T] mes
                    [E] codEmpresa; codOrgao (uma por órgão); [B] o mesmo refino de despesas
    empenhos        [C] anoEmpenho ← [T] ano; mesEmpenho ← [T] mes
                    [E] codEmpresa; codOrgao (uma por órgão)
    contratos       [C] anoContrato ← [T] ano (sem mês); [E] codEmpresa; codOrgao (uma por órgão)
    liquidacoes     [C] codEmpenho, anoEmpenho, codEmpresa: [B] uma requisição por empenho
                        carregado (sem [T]: o ano é o do empenho, que pode ser anterior);
                        codEmpresa ← [E]
    compromissosPagar
                    [C] anoEmpenho: [B] ano do empenho; eletivos cdEmpresa ← [E] e
                        numeroEmpenho ← [B]: uma requisição por empenho carregado
    movimentosReceita
                    [C] anoExercicio ← [T] ano; [T] mesAteMovimento ← mes (acumulado até o
                        mês); [E] codEmpresa; sem codReceita (todas as receitas)
    credoresDeContrato
                    [C] anoExercicio, codEmpresa, codContrato: [B] uma requisição por contrato
                        carregado (anoExercicio = anoContrato do contrato; codEmpresa do contrato)
    credores        [C] nenhum obrigatório; sem [T]. [B] numCpfCnpj: um por CNPJ (14 dígitos)
                        de ``d_credor`` ainda só inferido. Nunca CPF

Catálogos (a competência só dá o exercício, ``anoExercicio`` ← ``ano``)::

    empresas, orgaos, unidades
                    empresas: [C] anoExercicio; [E] codEmpresa
                    orgaos: [C] anoExercicio; [E] codEmpresa; codOrgao (uma por órgão)
                    unidades: [C] anoExercicio, codOrgao ← [E] (uma por órgão); [E] codEmpresa
    funcoes, subFuncoes, programas, projetosAtividades, fonteRecursos, contasReceita, categorias
                    [C] anoExercicio; sem eletivos (catálogo inteiro do exercício)
    grupos          [C] anoExercicio; [B] codCategoria, um por categoria do exercício
    modalidades     [C] anoExercicio; [B] codCategoria e codGrupo, um por grupo do exercício
    elementos       [C] anoExercicio; [B] codCategoria, codGrupo, codModalidade, um por modalidade
    subElementos    [C] anoExercicio, codCategoria, codGrupo, codModalidade, codElemento;
                        [B] um por elemento do exercício (caminho completo)
    itensDespesa    [C] anoExercicio, codCategoria, codGrupo, codModalidade, codElemento,
                        codSubElemento; [B] um por subelemento do exercício (caminho completo)

Hierarquia da natureza da despesa
---------------------------------
Os itens de ``grupos``, ``modalidades``, ``elementos``, ``subElementos`` e ``itensDespesa`` não
trazem o código do pai; o transformador o lê de ``contexto.parametros``. Por isso o planejador
envia o **caminho completo** (``codCategoria`` → ``codGrupo`` → ``codModalidade`` →
``codElemento`` → ``codSubElemento``) em cada requisição, e a ordem de carga dos catálogos segue a
hierarquia (ver ``orquestrador``). Um filho sem o caminho do pai é rejeitado pelo transformador.

Dependências de dados
---------------------
Os endpoints marcados com ``[B]`` não podem ser planejados só com o catálogo e a configuração:
precisam ler dados que outra carga já gravou. A origem de cada um e o endpoint que a produz:

- ``despesas`` e ``despesasCredor``: combinações de dotações da competência
  (``PAINEL_DOTACOES``). Sem elas, o planejador cai para uma requisição por órgão.
- ``liquidacoes`` e ``compromissosPagar``: os empenhos do snapshot da competência
  (``PAINEL_EMPENHOS`` ou ``empenhos``). É uma requisição por empenho. Para a ordem, ver o
  Ajuste 2 do plano: ``liquidacoes`` e ``compromissosPagar`` dependem de ``empenhos``.
- ``credoresDeContrato``: os contratos carregados (``contratos``).
- ``credores``: os credores inferidos (todos os endpoints que gravam ``d_credor``).
- ``grupos``, ``modalidades``, ``elementos``, ``subElementos`` e ``itensDespesa``: o nível
  anterior da hierarquia.

A assinatura de ``planejar`` não traz o acesso a esses dados: a fonte de leitura
(``FonteDadosPlanejamento``, implementada por ``db.repositorios.consultas``) é injetada no
construtor, e o contrato público (``planejar(endpoint, competencia)``) não muda.

Volume de chamadas
------------------
``liquidacoes`` e ``compromissosPagar`` fazem uma chamada por empenho, não paginada nem agregável:
o volume é proporcional ao número de empenhos da competência, e o manual da API-SOF não documenta
limite de requisições. Pendência da fase de implementação: medir o volume real e decidir se o
extrator precisa de espaçamento entre chamadas. Os demais endpoints fazem uma chamada por órgão
(quatro por padrão), mais as páginas de cada uma.

Competência ausente
-------------------
``planejar`` exige uma ``Competencia``. Os endpoints cujos parâmetros obrigatórios incluem ano ou
mês (todos, menos ``credores``, que não tem ``chave_ano``) não admitem
competência ausente. A implementação levanta ``ErroIntegridadeInterna`` se receber ``None`` apesar
da anotação: a competência obrigatória é validada antes, na borda (a CLI e o pipeline), então
``None`` aqui é erro de programação, e não de configuração nem de dado
(``ErroConfiguracao`` fica para variáveis de ambiente). Em ``credores`` o
valor é ignorado; um pipeline que só tenha ``PedidoCarga.competencia is None`` passa a competência
do mês corrente para satisfazer a assinatura.

Endpoints de fonte de arquivo (``PAINEL_*`` e ``CADASTRO_CONTRATOS``) também levantam
``ErroIntegridadeInterna``: o pedido deles é montado pelo pipeline a partir do arquivo.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Final, Protocol

from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.dimensoes import Dimensao
from smdhc_etl.domain.enums import OrigemDado
from smdhc_etl.domain.modelos import PedidoExtracao
from smdhc_etl.domain.tipos import Competencia
from smdhc_etl.errors import ErroConfiguracao, ErroIntegridadeInterna

__all__ = ["FonteDadosPlanejamento", "PlanejadorRequisicoes", "PlanejadorRequisicoesSof"]


class PlanejadorRequisicoes(Protocol):
    """Gera os pedidos de extração de um endpoint da API-SOF para uma competência.

    A origem de cada parâmetro de cada um dos 24 endpoints SOF_API está na tabela da docstring do
    módulo: obrigatórios e "ao menos um" de ``ESPECIFICACOES``, ano e mês da competência
    (``chave_ano`` e ``chave_mes``), ``codEmpresa`` e ``codOrgao`` do escopo, a hierarquia da
    natureza da despesa e as chamadas dependentes de dados já carregados.
    """

    def planejar(self, endpoint: Endpoint, competencia: Competencia) -> Sequence[PedidoExtracao]:
        """Devolve os pedidos que cobrem o ``endpoint`` na ``competencia``.

        Args:
            endpoint: endpoint da API-SOF (``origem`` ``SOF_API`` em ``ESPECIFICACOES``).
            competencia: mês da carga; fornece ``chave_ano`` e ``chave_mes`` quando o endpoint
                tem esses parâmetros e é ignorada em ``credores``.

        Returns:
            Um ``PedidoExtracao`` por combinação de parâmetros, todos com todos os obrigatórios
            do catálogo, sem ``numPagina`` e sem valores vazios. A ordem é determinística
            (órgãos na ordem de ``escopo_orgaos``, depois pelas chaves). Só é vazio nos
            endpoints que dependem de dados já carregados quando esses dados não existem.

        Raises:
            ErroIntegridadeInterna: se ``endpoint`` não é da API-SOF (fontes de arquivo) ou se
                ``competencia`` é ``None`` apesar da anotação.
        """
        ...

    def subdividir(
        self, pedido: PedidoExtracao, competencia: Competencia
    ) -> Sequence[PedidoExtracao]:
        """Divide um pedido com falha persistente em fatias com filtros mais estreitos.

        Usado na recuperação de falhas determinísticas (por exemplo, uma página quebrada em
        ``empenhos``): devolve os pedidos filhos do próximo nível de filtro, ou sequência vazia
        quando o endpoint não admite subdivisão ou já chegou ao nível mais fino.
        """
        ...


class FonteDadosPlanejamento(Protocol):
    """Dados já carregados de que o planejador precisa (os parâmetros ``[B]`` da tabela).

    ``db.repositorios.consultas.RepositorioConsultasPsycopg`` é a implementação sobre o banco.
    Os códigos voltam como gravados nas dimensões (``"01"``, ``"08"``); o planejador preserva os
    zeros à esquerda.
    """

    def caminhos_natureza(self, ano: int, nivel: Dimensao) -> list[tuple[str, ...]]:
        """Caminhos de códigos (categoria até ``nivel``) gravados no exercício ``ano``."""
        ...

    def dotacoes_do_exercicio(self, ano: int, orgaos: Sequence[str]) -> list[tuple[str, ...]]:
        """Combinações distintas dos 11 filtros de dotação do exercício (PAINEL ou API-SOF)."""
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


_PAIS_DO_NIVEL: Final[Mapping[Endpoint, tuple[Dimensao, tuple[str, ...]]]] = MappingProxyType(
    {
        Endpoint.GRUPOS: (Dimensao.CATEGORIA_DESPESA, ("codCategoria",)),
        Endpoint.MODALIDADES: (Dimensao.GRUPO_DESPESA, ("codCategoria", "codGrupo")),
        Endpoint.ELEMENTOS: (
            Dimensao.MODALIDADE,
            ("codCategoria", "codGrupo", "codModalidade"),
        ),
        Endpoint.SUB_ELEMENTOS: (
            Dimensao.ELEMENTO,
            ("codCategoria", "codGrupo", "codModalidade", "codElemento"),
        ),
        Endpoint.ITENS_DESPESA: (
            Dimensao.SUBELEMENTO,
            ("codCategoria", "codGrupo", "codModalidade", "codElemento", "codSubElemento"),
        ),
    }
)
"""Nível pai lido do banco e nomes dos parâmetros do caminho, por endpoint da hierarquia."""

_CADEIA_SUBDIVISAO_EMPENHOS: Final[tuple[tuple[str, Dimensao], ...]] = (
    ("codCategoria", Dimensao.CATEGORIA_DESPESA),
    ("codGrupo", Dimensao.GRUPO_DESPESA),
    ("codModalidade", Dimensao.MODALIDADE),
    ("codElemento", Dimensao.ELEMENTO),
    ("codSubElemento", Dimensao.SUBELEMENTO),
    ("codItemDespesa", Dimensao.ITEM_DESPESA),
)
"""Hierarquia de filtros usada por ``subdividir`` para isolar páginas quebradas em ``empenhos``."""

_CAMPOS_DOTACAO_DESPESAS: Final[tuple[str, ...]] = (
    "codOrgao",
    "codUnidade",
    "codFuncao",
    "codSubFuncao",
    "codPrograma",
    "codProjetoAtividade",
    "codCategoria",
    "codGrupo",
    "codModalidade",
    "codElemento",
    "codFonteRecurso",
)
"""Os 11 filtros eletivos de dotação aceitos por ``despesas``, na ordem devolvida pela fonte."""

_POR_ORGAO: Final = frozenset(
    {
        Endpoint.ORGAOS,
        Endpoint.UNIDADES,
        Endpoint.DESPESAS,
        Endpoint.DESPESAS_CREDOR,
        Endpoint.EMPENHOS,
        Endpoint.CONTRATOS,
    }
)
"""Endpoints com uma requisição por órgão do escopo (``codOrgao``)."""

_COM_EMPRESA: Final = frozenset(
    {
        Endpoint.EMPRESAS,
        Endpoint.ORGAOS,
        Endpoint.UNIDADES,
        Endpoint.DESPESAS,
        Endpoint.DESPESAS_CREDOR,
        Endpoint.EMPENHOS,
        Endpoint.CONTRATOS,
        Endpoint.MOVIMENTOS_RECEITA,
    }
)
"""Endpoints que recebem a empresa do escopo em ``codEmpresa``."""


def _sem_zeros(codigo: str) -> str:
    """Preserva o código canônico com zeros à esquerda exigido na prática pela API-SOF v4."""
    return codigo.strip()


class PlanejadorRequisicoesSof:
    """Planejador da API-SOF v4: monta as combinações de parâmetros de cada endpoint.

    O escopo que a classe recebe define as combinações de ``codEmpresa`` e ``codOrgao``; o
    restante vem do catálogo, da competência e, nos endpoints marcados ``[B]`` na tabela da
    docstring do módulo, de ``fonte`` (os dados já carregados). A composição passa
    ``Configuracao.escopo_empresa``, ``Configuracao.escopo_orgaos`` e o repositório de consultas.
    O construtor não lê o banco, a rede nem o ambiente.

    Decisões da implementação:

    - ``despesas`` planeja uma requisição por combinação distinta de dotação do exercício (os 11
      filtros: ``PAINEL_DOTACOES`` quando disponível, como em 2026, ou os empenhos da API-SOF nos
      exercícios anteriores). Sem ``fonte`` ou sem dotações carregadas no exercício, cai para uma
      requisição por órgão. ``despesasCredor`` segue com uma requisição por órgão.
    - ``empenhos`` continua com uma requisição por órgão; quando uma página falha de forma
      persistente, ``subdividir`` desce pela hierarquia da natureza da despesa
      (``codCategoria`` → ``codGrupo`` → ``codModalidade`` → ``codElemento`` → ``codSubElemento`` →
      ``codItemDespesa``) usando os catálogos do exercício em ``fonte`` para isolar só a combinação
      quebrada.
    - Sem ``fonte``, os endpoints ``[B]`` (hierarquia da natureza a partir de ``grupos``,
      ``liquidacoes``, ``compromissosPagar``, ``credoresDeContrato`` e ``credores``) levantam
      ``ErroConfiguracao``: só podem ser planejados com acesso ao banco.
    - Com ``fonte`` e sem dados (nenhum empenho, contrato, credor inferido ou nível pai na
      competência), o resultado é a lista vazia: não há o que pedir.
    """

    def __init__(
        self,
        *,
        cod_empresa: str,
        orgaos: Sequence[str],
        fonte: FonteDadosPlanejamento | None = None,
    ) -> None:
        """Guarda o escopo e a fonte de dados, sem I/O.

        Args:
            cod_empresa: empresa do escopo (``escopo_empresa``), enviada em ``codEmpresa`` e usada
                em ``cdEmpresa`` de ``compromissosPagar``.
            orgaos: órgãos do escopo (``escopo_orgaos``), um pedido por órgão em ``codOrgao``; a
                ordem é mantida.
            fonte: leitura dos dados já carregados; ``None`` limita o planejador aos endpoints
                que não dependem do banco.
        """
        self._cod_empresa = cod_empresa
        self._orgaos = tuple(orgaos)
        self._fonte = fonte

    def __repr__(self) -> str:
        return f"{type(self).__name__}(cod_empresa={self._cod_empresa!r}, orgaos={self._orgaos!r})"

    def planejar(self, endpoint: Endpoint, competencia: Competencia) -> Sequence[PedidoExtracao]:
        """Planeja os pedidos de ``endpoint`` em ``competencia``.

        Ver a docstring do módulo para a fonte dos parâmetros de cada endpoint. Os valores são
        texto, com os códigos sem zeros à esquerda (``"8"``); a ordem é a dos órgãos do escopo e,
        nos endpoints ``[B]``, a dos dados lidos (ordenados pelas chaves).
        texto, com os códigos preservando os zeros à esquerda (``"08"``); a ordem é a dos órgãos
        do escopo e, nos endpoints ``[B]``, a dos dados lidos (ordenados pelas chaves).

        Args:
            endpoint: endpoint da API-SOF.
            competencia: mês da carga; ignorada em ``credores``.

        Returns:
            Os pedidos de extração, um por combinação de parâmetros.

        Raises:
            ErroIntegridadeInterna: se ``endpoint`` não é da API-SOF ou se ``competencia`` é
                ``None``.
            ErroConfiguracao: se o endpoint depende de dados já carregados e não há ``fonte``.
        """
        espec = ESPECIFICACOES[endpoint]
        if espec.origem is not OrigemDado.SOF_API:
            raise ErroIntegridadeInterna(
                f"{endpoint.value} é fonte de arquivo: o pedido é montado pelo pipeline."
            )
        if not isinstance(competencia, Competencia):
            raise ErroIntegridadeInterna(f"planejar({endpoint.value}) exige uma Competencia.")
        return [
            PedidoExtracao(endpoint=endpoint, parametros=parametros)
            for parametros in self._combinacoes(endpoint, competencia)
        ]

    def subdividir(
        self, pedido: PedidoExtracao, competencia: Competencia
    ) -> Sequence[PedidoExtracao]:
        """Divide um pedido de ``empenhos`` com falha persistente no próximo nível da natureza."""
        if pedido.endpoint is not Endpoint.EMPENHOS or self._fonte is None:
            return []
        prefixo: list[str] = []
        for nome, _ in _CADEIA_SUBDIVISAO_EMPENHOS:
            valor = pedido.parametros.get(nome)
            if valor is None:
                break
            prefixo.append(_sem_zeros(valor))
        if len(prefixo) >= len(_CADEIA_SUBDIVISAO_EMPENHOS):
            return []

        nome_proximo, nivel_proximo = _CADEIA_SUBDIVISAO_EMPENHOS[len(prefixo)]
        caminhos = self._fonte.caminhos_natureza(competencia.ano, nivel_proximo)
        prefixo_tupla = tuple(prefixo)
        vistos: set[str] = set()
        filhos: list[PedidoExtracao] = []
        for caminho in caminhos:
            if len(caminho) <= len(prefixo):
                continue
            if tuple(_sem_zeros(v) for v in caminho[: len(prefixo)]) != prefixo_tupla:
                continue
            codigo_filho = _sem_zeros(caminho[len(prefixo)])
            if not codigo_filho or codigo_filho in vistos:
                continue
            vistos.add(codigo_filho)
            filhos.append(
                PedidoExtracao(
                    endpoint=pedido.endpoint,
                    parametros={**pedido.parametros, nome_proximo: codigo_filho},
                    finalidade=pedido.finalidade,
                    pagina_inicial=1,
                )
            )
        return filhos

    def _base(self, endpoint: Endpoint, competencia: Competencia) -> dict[str, str]:
        """Ano e mês da competência (``chave_ano``/``chave_mes``) e a empresa do escopo."""
        espec = ESPECIFICACOES[endpoint]
        parametros: dict[str, str] = {}
        if espec.chave_ano is not None:
            parametros[espec.chave_ano] = str(competencia.ano)
        if espec.chave_mes is not None:
            parametros[espec.chave_mes] = str(competencia.mes)
        if endpoint in _COM_EMPRESA:
            parametros["codEmpresa"] = _sem_zeros(self._cod_empresa)
        return parametros

    def _exigir_fonte(self, endpoint: Endpoint) -> FonteDadosPlanejamento:
        if self._fonte is None:
            raise ErroConfiguracao(
                f"O planejamento de {endpoint.value} lê dados já carregados e exige acesso ao "
                "banco (defina SMDHC_DB_ESCRITA_SENHA)."
            )
        return self._fonte

    def _combinacoes(self, endpoint: Endpoint, competencia: Competencia) -> list[dict[str, str]]:
        base = self._base(endpoint, competencia)
        if endpoint is Endpoint.DESPESAS:
            if self._fonte is not None:
                dotacoes = self._fonte.dotacoes_do_exercicio(competencia.ano, self._orgaos)
                if dotacoes:
                    return [
                        {
                            **base,
                            **{
                                nome: _sem_zeros(valor)
                                for nome, valor in zip(
                                    _CAMPOS_DOTACAO_DESPESAS, dotacao, strict=True
                                )
                            },
                        }
                        for dotacao in dotacoes
                    ]
            return [{**base, "codOrgao": _sem_zeros(orgao)} for orgao in self._orgaos]
        if endpoint in _POR_ORGAO:
            return [{**base, "codOrgao": _sem_zeros(orgao)} for orgao in self._orgaos]
        if endpoint in _PAIS_DO_NIVEL:
            nivel, nomes = _PAIS_DO_NIVEL[endpoint]
            caminhos = self._exigir_fonte(endpoint).caminhos_natureza(competencia.ano, nivel)
            return [
                {
                    **base,
                    **{nome: _sem_zeros(cod) for nome, cod in zip(nomes, caminho, strict=True)},
                }
                for caminho in caminhos
            ]
        if endpoint in (Endpoint.LIQUIDACOES, Endpoint.COMPROMISSOS_PAGAR):
            empenhos = self._exigir_fonte(endpoint).empenhos_da_competencia(
                competencia.ano, competencia.mes
            )
            if endpoint is Endpoint.LIQUIDACOES:
                return [
                    {
                        "codEmpenho": str(codigo),
                        "anoEmpenho": str(ano),
                        "codEmpresa": _sem_zeros(empresa),
                    }
                    for ano, empresa, codigo in empenhos
                ]
            return [
                {
                    "anoEmpenho": str(ano),
                    "cdEmpresa": _sem_zeros(empresa),
                    "numeroEmpenho": str(codigo),
                }
                for ano, empresa, codigo in empenhos
            ]
        if endpoint is Endpoint.CREDORES_DE_CONTRATO:
            contratos = self._exigir_fonte(endpoint).contratos_do_exercicio(competencia.ano)
            return [
                {
                    "anoExercicio": str(ano),
                    "codEmpresa": _sem_zeros(empresa),
                    "codContrato": str(codigo),
                }
                for ano, empresa, codigo in contratos
            ]
        if endpoint is Endpoint.CREDORES:
            documentos = self._exigir_fonte(endpoint).credores_inferidos()
            return [{"numCpfCnpj": documento} for documento in documentos if len(documento) == 14]
        return [base]

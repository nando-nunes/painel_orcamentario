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

Tabela endpoint → fonte dos parâmetros (os 26 endpoints SOF_API)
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
    movimentoCartoesDeDespesa
                    [C] dataInicio ← [T] primeiro dia do mês; dataFinal ← [T] último dia do mês
                        (texto ``dd/mm/aaaa``, formato de datas da API-SOF)
    cartoesDeDespesas
                    [C] ao menos um de cpfPortador, nmPortador, numCartao: [B] nmPortador, um
                        por portador distinto dos movimentos de cartão carregados
    credores        [C] nenhum obrigatório; sem [T]. [B] numCpfCnpj: um por CNPJ (14 dígitos)
                        de ``d_credor`` ainda só inferido. Nunca CPF

Catálogos (a competência só dá o exercício, ``anoExercicio`` ← ``ano``)::

    empresas, orgaos, unidades
                    empresas: [C] anoExercicio; [E] codEmpresa
                    orgaos: [C] anoExercicio; [E] codOrgao (uma por órgão); sem codEmpresa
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
- ``cartoesDeDespesas``: os portadores dos movimentos (``movimentoCartoesDeDespesa``).
- ``credores``: os credores inferidos (todos os endpoints que gravam ``d_credor``).
- ``grupos``, ``modalidades``, ``elementos``, ``subElementos`` e ``itensDespesa``: o nível
  anterior da hierarquia.

A assinatura de ``planejar`` não traz o acesso a esses dados, e o construtor do stub também não.
A implementação definirá uma fonte de leitura (um ``Protocol`` próprio sobre o banco) e a injetará
no construtor; o contrato público (``planejar(endpoint, competencia)``) não muda.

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
mês (todos, menos ``credores`` e ``cartoesDeDespesas``, que não têm ``chave_ano``) não admitem
competência ausente. A implementação levanta ``ErroIntegridadeInterna`` se receber ``None`` apesar
da anotação: a competência obrigatória é validada antes, na borda (a CLI e o pipeline), então
``None`` aqui é erro de programação, e não de configuração nem de dado
(``ErroConfiguracao`` fica para variáveis de ambiente). Em ``credores`` e ``cartoesDeDespesas`` o
valor é ignorado; um pipeline que só tenha ``PedidoCarga.competencia is None`` passa a competência
do mês corrente para satisfazer a assinatura.

Endpoints de fonte de arquivo (``PAINEL_*`` e ``CADASTRO_CONTRATOS``) também levantam
``ErroIntegridadeInterna``: o pedido deles é montado pelo pipeline a partir do arquivo.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import PedidoExtracao
from smdhc_etl.domain.tipos import Competencia

__all__ = ["PlanejadorRequisicoes", "PlanejadorRequisicoesSof"]


class PlanejadorRequisicoes(Protocol):
    """Gera os pedidos de extração de um endpoint da API-SOF para uma competência.

    A origem de cada parâmetro de cada um dos 26 endpoints SOF_API está na tabela da docstring do
    módulo: obrigatórios e "ao menos um" de ``ESPECIFICACOES``, ano e mês da competência
    (``chave_ano`` e ``chave_mes``), ``codEmpresa`` e ``codOrgao`` do escopo, a hierarquia da
    natureza da despesa e as chamadas dependentes de dados já carregados.
    """

    def planejar(self, endpoint: Endpoint, competencia: Competencia) -> Sequence[PedidoExtracao]:
        """Devolve os pedidos que cobrem o ``endpoint`` na ``competencia``.

        Args:
            endpoint: endpoint da API-SOF (``origem`` ``SOF_API`` em ``ESPECIFICACOES``).
            competencia: mês da carga; fornece ``chave_ano`` e ``chave_mes`` quando o endpoint
                tem esses parâmetros e é ignorada em ``credores`` e ``cartoesDeDespesas``.

        Returns:
            Um ``PedidoExtracao`` por combinação de parâmetros, todos com todos os obrigatórios
            do catálogo, sem ``numPagina`` e sem valores vazios. Pelo menos um pedido; a ordem é
            determinística (órgãos na ordem de ``escopo_orgaos``, depois pelas chaves).

        Raises:
            ErroIntegridadeInterna: se ``endpoint`` não é da API-SOF (fontes de arquivo) ou se
                ``competencia`` é ``None`` apesar da anotação.
        """
        ...


class PlanejadorRequisicoesSof:
    """Stub do planejador da API-SOF v4: guarda o escopo e deixa ``planejar`` para depois.

    O escopo que a classe recebe define as combinações de ``codEmpresa`` e ``codOrgao``; o
    restante vem do catálogo, da competência e dos dados já carregados, como descrito na tabela
    da docstring do módulo. A composição passa ``Configuracao.escopo_empresa`` e
    ``Configuracao.escopo_orgaos``. O construtor não lê o banco, a rede nem o ambiente.

    Pendência para a implementação: injetar também uma fonte de leitura dos dados já carregados
    (dotações, empenhos, contratos, portadores, credores e níveis da natureza da despesa).
    """

    def __init__(self, *, cod_empresa: str, orgaos: Sequence[str]) -> None:
        """Guarda o escopo, sem I/O.

        Args:
            cod_empresa: empresa do escopo (``escopo_empresa``), enviada em ``codEmpresa`` e usada
                em ``cdEmpresa`` de ``compromissosPagar``.
            orgaos: órgãos do escopo (``escopo_orgaos``), um pedido por órgão em ``codOrgao``; a
                ordem é mantida.
        """
        self._cod_empresa = cod_empresa
        self._orgaos = tuple(orgaos)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(cod_empresa={self._cod_empresa!r}, orgaos={self._orgaos!r})"

    def planejar(self, endpoint: Endpoint, competencia: Competencia) -> Sequence[PedidoExtracao]:
        """Planeja os pedidos de ``endpoint`` em ``competencia`` (ainda não implementado).

        Ver a docstring do módulo para a fonte dos parâmetros de cada endpoint.

        Args:
            endpoint: endpoint da API-SOF.
            competencia: mês da carga.

        Returns:
            Os pedidos de extração, um por combinação de parâmetros.

        Raises:
            NotImplementedError: sempre, nesta fase.
        """
        raise NotImplementedError

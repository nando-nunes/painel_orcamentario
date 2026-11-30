# Documento de Design: Emendas com dados reais

## Overview

A tela **Emendas** (`front-end-next/features/Emendas.tsx`, rota `/emendas`) hoje mostra `buildEmendas([])` — uma lista sempre vazia — e textos fixos (`temaPorCodigo`, "Atualizado há 30 minutos", "Taxa de pagamento de 69%", "Dez/2024", a aba "Emendas Recebidas" inteira com `SegmentedBar`, treemap e agrupamento por parlamentar/partido). Esta feature (etapa 8 do plano `plano-revisado.md`) liga a tela a três fontes já existentes ou quase prontas, todas somente leitura:

1. **KPIs:** grupo `emendas` de `quebra` de cada cartão de `GET /v1/dashboard/kpis` (etapa 5). Já existe; nenhuma mudança no back-end.
2. **Lista:** `GET /v1/dotacao_atual?is_emenda_parlamentar=true&limite=1000` (rota genérica da etapa 1). Já existe; nenhuma mudança no back-end.
3. **Notas de empenho:** rota nova, `GET /v1/dashboard/emendas/empenhos`, que filtra o `CatalogoProcessos` da etapa 6 (o mesmo cache em memória de `vw_empenho_atual` que `/processos` e `/fornecedores` já aquecem) por `is_emenda_parlamentar` verdadeiro. **Não há carga nova nem consulta SQL nova.**

Hoje (dados de 11/2026) `vw_empenho_atual` não tem nenhuma linha com `is_emenda_parlamentar` verdadeiro, então a rota nova devolve lista vazia e a tela mostra "Nenhum empenho de emenda carregado" — um resultado correto, não um defeito desta feature.

A regra de identificação de emenda (`identificar_emenda`, em `utils/emendas.py`) é um stub que lança `NotImplementedError`; por isso `cod_emenda`, `nome_parlamentar`, `entidade_beneficiada` e partido são nulos nos dados, e a tela exibe "Não identificado" com um aviso de que a regra está pendente — não tenta inferir esses campos.

### Decisões de estrutura (resumo)

1. **Módulo novo `services/dashboard_emendas.py`**, no mesmo padrão de `dashboard_fornecedores.py`: funções puras e DTOs Pydantic, sem I/O, importando de `dashboard_processos.py` (a camada-base que já tem `LinhaEmpenho`, `CatalogoProcessos`, `CatalogoInfo` e as Regras_Dinheiro). **Não importa de `dashboard_fornecedores.py`**: os dois módulos de feature (fornecedores e emendas) ficam irmãos, dependendo só da base `dashboard_processos`, nunca um do outro. Isso significa duplicar, aqui, duas funções triviais de poucas linhas (a chave de ordenação por `data_emissao`/`ano_empenho`/`cod_empenho` decrescentes, e a validação de 14 dígitos de `cnpj_credor`) em vez de importar de `dashboard_fornecedores`, que já tem versões equivalentes. A duplicação é deliberada: 10 linhas repetidas pesam menos do que uma dependência entre dois módulos de domínios não relacionados (fornecedor × emenda).
2. **Método novo no `ServicoDashboardPadrao`** (`obter_empenhos_emendas`), reaproveitando `_obter_catalogo()` — o mesmo `CacheTtl` de `buscar_processos` e `listar_fornecedores`. Nenhum repositório novo, nenhum `CacheTtl` novo: a garantia de "uma única carga" vem de não existir um segundo caminho de carga, exatamente como o design de Fornecedores já argumentou para `_obter_catalogo`.
3. **Sem SQL novo.** A rota não lê `db/repositorios/dashboard.py` além do que `/processos` e `/fornecedores` já leem (`RepositorioProcessos.empenhos_para_catalogo`, por trás do cache). Não há função `consulta_*` nova, então a trava de inventário `test_dashboard_processos_rotas.py::test_todas_as_consultas_do_repositorio_estao_cobertas_pela_verificacao` **não precisa mudar**. O requisito 5.3 (SQL só em `db/repositorios/`) vale pelo ramo "sem SQL novo": `src/smdhc_etl/db/` fica sem diff, e a verificação é esse teste de inventário passar sem edição.
4. **Validação só por Pydantic/FastAPI.** Ao contrário de `/processos` e `/fornecedores` (que classificam `q` com uma regra de negócio e podem responder 422 antes de tocar o cache), a rota de emendas não tem parâmetro de texto livre: `ano_empenho`, `cod_projeto_atividade`, `limite` e `deslocamento` são todos validados por `Field`/`Query` (intervalo numérico e padrão de regex), sem exceção de negócio nova. A rota não precisa de um bloco `try/except ErroConsultaDashboard`.
5. **Front:** três hooks novos em `hooks/useEmendas.ts` (KPIs, lista, notas de empenho), reaproveitando `getKpisDashboard`, `getFiltrosDashboard` e `listarView('dotacao_atual', …)` já existentes em `lib/api.ts`, mais uma função nova (`getEmpenhosEmendas`). `Emendas.tsx` é reescrita para consumir essas três fontes; a aba "Emendas Recebidas" vira um aviso único. A coluna Temática reaproveita a heurística da Visão Executiva por uma função nova exportada de `lib/mappers.ts` (`temaDaLinhaDotacao`), sem copiar a heurística.

## Architecture

```mermaid
graph TD
    subgraph Navegador
        T[Emendas.tsx]
        H[hooks/useEmendas.ts<br/>useKpisEmendas, useListaEmendas,<br/>useEmpenhosEmendas]
    end
    subgraph Next16[Next 16]
        RW[rewrites /api/smdhc/v1/*]
    end
    subgraph FastAPI
        R1[api/rotas/dashboard.py<br/>GET /kpis, GET /filtros<br/>já existem - etapa 5]
        RV[api/rotas/views.py<br/>GET /dotacao_atual<br/>já existe - etapa 1]
        R2[api/rotas/dashboard.py<br/>GET /emendas/empenhos<br/>novo]
        S[services/dashboard.py<br/>ServicoDashboardPadrao]
        DE[services/dashboard_emendas.py<br/>novo: DTOs e funções puras]
        DP[services/dashboard_processos.py<br/>LinhaEmpenho, CatalogoProcessos<br/>Regras_Dinheiro, situacao_empenho]
        C1[CacheTtl catálogo<br/>reaproveitado das etapas 6 e 7]
    end
    subgraph Banco
        RP[db/repositorios/dashboard.py<br/>RepositorioProcessosPsycopg<br/>reaproveitado, sem mudança]
        RL[db/repositorios/leitura.py<br/>RepositorioLeituraPsycopg<br/>reaproveitado, sem mudança]
        V1[(vw_empenho_atual)]
        V2[(vw_dotacao_atual)]
    end
    T --> H --> RW
    RW --> R1 --> S
    RW --> RV --> RL --> V2
    RW --> R2 --> S
    S --> DE
    DE --> DP
    S --> C1
    C1 -->|carga única, compartilhada<br/>com /processos e /fornecedores| RP --> V1
```

### Premissas adotadas pelo design (sem reabrir pergunta)

Todas vêm da Introduction do `requirements.md`; aqui só a consequência no desenho.

| Premissa | Consequência no design |
|---|---|
| Ano da tela = maior `ano_execucao` com `fonte = dotacao` em `/v1/dashboard/filtros` | Lógica fica em `Emendas.tsx` (seleção simples sobre `RespostaFiltrosDashboard`), não em um hook ou função exportada: é específica desta tela, como já é o padrão de `anoAtual` em `VisaoExecutiva.tsx` |
| Parâmetros da rota nova: `ano_empenho`, `cod_projeto_atividade` (valor único), `limite` (1–500, padrão 200), `deslocamento` | `ConsultaEmpenhosEmendas` (Pydantic) com os quatro campos, sem parâmetro de busca textual |
| Base do percentual de execução: `vl_orcado_atualizado` | Ver "Nota: base do percentual" abaixo |
| Aviso de redução é qualitativo no total; quantitativo por linha (`vl_reduzido`) | Sem soma nem diferença de dinheiro no navegador: a comparação usa só `paraNumero` para decidir se mostra o aviso |
| Truncamento: lista com exatamente 1000 itens mostra aviso | Comparação `itens.length === LIMITE_LISTA_EMENDAS` (constante `1000` exportada por `hooks/useEmendas.ts`). Não usa `total`: com `incluir_total=true` o `total` conta as linhas do banco e pode passar de 1000 quando a lista é cortada, então `total === 1000` deixaria de avisar justamente nesse caso (requisito 10.7) |
| Identidade das linhas: `nk_dotacao`, não a posição | Chave React (`key={item.nk_dotacao}`) e qualquer estado de seleção usam `nk_dotacao` |
| Parlamentar e partido sempre "Não identificado" | Nenhuma leitura de `nome_parlamentar`/`cod_emenda` no front; textos fixos |
| Cartões de KPI: um por elemento de `cartoes` + "Total de Emendas" | `Emendas.tsx` mapeia `resposta.cartoes` na ordem da API e acrescenta um cartão calculado (`Lista_Emendas.length`), sem reordenar |

### Nota: base do percentual de execução (única divergência registrada)

O percentual de execução de cada linha usa `vl_orcado_atualizado` como base (a mesma base de `percentual_execucao` na árvore da Visão Executiva). Com os dados de 11/2026, isso tem uma consequência visível: das 18 linhas de emenda, 17 têm `vl_orcado_atualizado` igual a `R$ 0,00` e mostram "—" (Traço); o PA 9234 tem `vl_orcado_atualizado` de `R$ 0,65` (inteiramente congelado) e `vl_empenhado_liquido` de `R$ 0,00`, e por isso mostra "0,0%" — um percentual matematicamente correto (0 dividido por 0,65), mas que pode ler-se como "nada executado" quando, na prática, não havia orçamento líquido disponível para executar.

**A confirmar com o usuário.** Se ele preferir que o PA 9234 também mostre "—", a troca é de uma linha: na função única `percentualDeExecucao(linha)` de `Emendas.tsx` (usada pela coluna "% execução" da lista e pela barra de execução do Detalhe; ver `Components and Interfaces → Front-end`), troca-se o segundo argumento de `percentual(vl_empenhado_liquido, vl_orcado_atualizado)` para `vl_disponivel` — campo que também está em `LinhaDotacaoAtual` e que, para o PA 9234, é `R$ 0,00` (todo o orçamento atualizado está congelado), fazendo a base virar zero e o percentual virar nulo (Traço) nas 18 linhas. O design não faz essa troca por padrão porque o `requirements.md` já registra `vl_orcado_atualizado` como a premissa adotada, e trocar a base divergiria de `percentual_execucao` da Visão Executiva sem necessidade.

## Sequence Diagrams

### Abertura da tela e do Detalhe de uma emenda

```mermaid
sequenceDiagram
    participant UI as Emendas.tsx
    participant HF as useFiltrosDashboard (getFiltrosDashboard)
    participant HK as useKpisEmendas
    participant HL as useListaEmendas
    participant HE as useEmpenhosEmendas
    participant API as FastAPI

    UI->>HF: ao montar
    HF->>API: GET /v1/dashboard/filtros
    API-->>HF: anos, fonte=dotacao, competência
    UI->>UI: anoDaTela = max(ano_execucao onde fonte=dotacao)
    par KPIs e lista, em paralelo
        UI->>HK: useKpisEmendas(anoDaTela)
        HK->>API: GET /v1/dashboard/kpis?ano_execucao=...
        API-->>HK: cartoes (inclui quebra.emendas)
    and
        UI->>HL: useListaEmendas(anoDaTela)
        HL->>API: GET /v1/dotacao_atual?is_emenda_parlamentar=true&ano_execucao=...&limite=1000&ordenar_por=cod_projeto_atividade&incluir_total=true
        API-->>HL: itens (até 1000), total
    end
    Note over UI: HE fica inativo (data=null, sem requisição) até o usuário abrir o Detalhe de um PA
    UI->>HE: usuário abre o Detalhe do PA 9234
    HE->>API: GET /v1/dashboard/emendas/empenhos?ano_empenho=...&cod_projeto_atividade=9234
    API->>API: filtra is_emenda_parlamentar no catálogo em memória (sem SQL novo)
    API-->>HE: itens, total, totais, catalogo
```

## Components and Interfaces

### 1. `services/dashboard_emendas.py` (novo)

```python
"""DTOs e funções puras da Rota_Empenhos_Emendas. Sem I/O.

Filtra o mesmo snapshot das etapas 6 e 7 (``CatalogoProcessos``, com ``LinhaEmpenho``) por
``is_emenda_parlamentar`` verdadeiro, sem segunda carga de ``vw_empenho_atual`` e sem função
``consulta_*`` nova. Dinheiro sai como texto com 2 casas (``Dinheiro``, de ``services/dashboard.py``).
Os textos (credor, órgão, PA, elemento, objeto) já vêm mascarados da construção do catálogo
(``construir_catalogo``, etapa 6); este módulo não aplica máscara própria.

Não importa de ``dashboard_fornecedores`` (módulo irmão, não camada-base): duas funções pequenas
e já existentes lá (chave de ordenação por data/ano/empenho decrescentes; validação de CNPJ de 14
dígitos) são repetidas aqui, deliberadamente, para os dois módulos de feature não dependerem um do
outro — os dois dependem só de ``dashboard_processos``.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from smdhc_etl.services.dashboard import Dinheiro, _dinheiro
from smdhc_etl.services.dashboard_processos import (
    SEM_PROCESSO,
    CatalogoInfo,
    CatalogoProcessos,
    LinhaEmpenho,
    SituacaoEmpenho,
    empenhado_liquido_da_linha,
    liquidado_da_linha,
    pago_da_linha,
    situacao_empenho,
)

__all__ = [
    "ItemEmpenhoEmenda",
    "RespostaEmpenhosEmendas",
    "TotaisEmpenhosEmendas",
    "montar_resposta_empenhos_emendas",
    "recorte_emendas",
]

_DTO: Final = ConfigDict(strict=True, frozen=True, extra="forbid")
_ZERO: Final = Decimal(0)
_CNPJ_VALIDO: Final = re.compile(r"[0-9]{14}")
"""Repetida de ``dashboard_fornecedores._CNPJ_VALIDO`` (ver docstring do módulo)."""


def _cnpj_ou_nulo(cnpj: str | None) -> str | None:
    """``cnpj_credor`` só quando tem exatamente 14 dígitos numéricos; nulo nos demais casos
    (requisito 5.7). Mesma regra de ``dashboard_fornecedores.chave_credor``, sem a importar."""
    return cnpj if cnpj is not None and _CNPJ_VALIDO.fullmatch(cnpj) else None


def _chave_ordem(linha: LinhaEmpenho) -> tuple[bool, int, int, int]:
    """``data_emissao`` decrescente (nula por último), depois ``ano_empenho`` e ``cod_empenho``
    decrescentes. Repetida de ``dashboard_fornecedores._chave_ordem_empenho`` (ver docstring)."""
    data = linha.data_emissao
    return (
        data is None,
        0 if data is None else -data.toordinal(),
        -linha.ano_empenho,
        -linha.cod_empenho,
    )


def recorte_emendas(
    catalogo: CatalogoProcessos, *, ano_empenho: int | None, cod_projeto_atividade: str | None
) -> list[LinhaEmpenho]:
    """``Linha_Empenho`` com ``is_emenda_parlamentar`` verdadeiro, de ``linhas_por_processo`` e de
    ``linhas_sem_processo``, filtradas pela conjunção de ``ano_empenho``/``cod_projeto_atividade``
    (ausente = sem filtro) e ordenadas por ``_chave_ordem``.

    Cada ``LinhaEmpenho`` do catálogo pertence a exatamente um dos dois conjuntos (por construção
    de ``construir_catalogo``), então nenhuma linha é contada duas vezes.
    """
    todas = [linha for linhas in catalogo.linhas_por_processo.values() for linha in linhas]
    todas.extend(catalogo.linhas_sem_processo)
    selecionadas = [
        linha
        for linha in todas
        if linha.is_emenda_parlamentar
        and (ano_empenho is None or linha.ano_empenho == ano_empenho)
        and (cod_projeto_atividade is None or linha.cod_projeto_atividade == cod_projeto_atividade)
    ]
    return sorted(selecionadas, key=_chave_ordem)


def _montar_item(linha: LinhaEmpenho) -> ItemEmpenhoEmenda:
    return ItemEmpenhoEmenda(
        ano_empenho=linha.ano_empenho,
        cod_empenho=linha.cod_empenho,
        data_emissao=linha.data_emissao,
        cod_processo=None if linha.cod_processo == SEM_PROCESSO else linha.cod_processo,
        cod_orgao=linha.cod_orgao,
        desc_orgao=linha.desc_orgao,
        cod_projeto_atividade=linha.cod_projeto_atividade,
        desc_projeto_atividade=linha.desc_projeto_atividade,
        cod_elemento=linha.cod_elemento,
        desc_elemento=linha.desc_elemento,
        credor_exibicao=linha.credor_exibicao,
        cnpj_credor=_cnpj_ou_nulo(linha.cnpj_credor),
        objeto=linha.objeto,
        origem=linha.origem,
        empenhado=_dinheiro(empenhado_liquido_da_linha(linha)),
        liquidado=_dinheiro(liquidado_da_linha(linha)),
        pago=_dinheiro(pago_da_linha(linha)),
        situacao=situacao_empenho(linha),
    )


def _montar_totais(linhas: Sequence[LinhaEmpenho]) -> TotaisEmpenhosEmendas:
    empenhado = liquidado = pago = _ZERO
    for linha in linhas:
        empenhado += empenhado_liquido_da_linha(linha)
        liquidado += liquidado_da_linha(linha)
        pago += pago_da_linha(linha)
    return TotaisEmpenhosEmendas(
        empenhado=_dinheiro(empenhado),
        liquidado=_dinheiro(liquidado),
        pago=_dinheiro(pago),
        quantidade_empenhos=len(linhas),
    )


def montar_resposta_empenhos_emendas(
    catalogo: CatalogoProcessos,
    *,
    ano_empenho: int | None,
    cod_projeto_atividade: str | None,
    limite: int,
    deslocamento: int,
    ttl_s: float,
) -> RespostaEmpenhosEmendas:
    """Resposta de ``GET /v1/dashboard/emendas/empenhos`` a partir do snapshot, sem I/O.

    ``total`` e ``totais`` cobrem o Recorte inteiro; ``itens`` é a fatia
    ``[deslocamento : deslocamento + limite]`` do Recorte ordenado. ``deslocamento`` maior ou
    igual a ``total`` (inclusive Recorte vazio) devolve ``itens`` vazio com ``total`` correto e
    ``totais`` com ``"0.00"``/``quantidade_empenhos = 0``.
    """
    recorte = recorte_emendas(
        catalogo, ano_empenho=ano_empenho, cod_projeto_atividade=cod_projeto_atividade
    )
    pagina = recorte[deslocamento : deslocamento + limite]
    return RespostaEmpenhosEmendas(
        ano_empenho=ano_empenho,
        cod_projeto_atividade=cod_projeto_atividade,
        itens=[_montar_item(linha) for linha in pagina],
        total=len(recorte),
        limite=limite,
        deslocamento=deslocamento,
        totais=_montar_totais(recorte),
        catalogo=CatalogoInfo(
            total_processos=catalogo.total_processos,
            total_empenhos=catalogo.total_empenhos,
            empenhos_sem_processo=catalogo.empenhos_sem_processo,
            carregado_em=catalogo.carregado_em,
            ttl_s=ttl_s,
        ),
    )
```

### 2. `services/dashboard.py` (acréscimos)

```python
class ConsultaEmpenhosEmendas(BaseModel):
    """Parâmetros já validados de ``GET /v1/dashboard/emendas/empenhos``. Sem busca textual: toda
    validação é por ``Field`` (intervalo ou padrão), sem exceção de negócio."""

    model_config = _DTO

    ano_empenho: int | None = Field(default=None, ge=2000, le=2100)
    cod_projeto_atividade: str | None = Field(default=None, pattern=r"^[0-9A-Za-z]{1,20}$")
    limite: int = Field(default=200, ge=1, le=500)
    deslocamento: int = Field(default=0, ge=0)


class ServicoDashboard(Protocol):  # um método novo, além dos já existentes
    def obter_empenhos_emendas(self, consulta: ConsultaEmpenhosEmendas) -> RespostaEmpenhosEmendas:
        """Notas de empenho de emenda parlamentar, filtradas do catálogo em memória."""
        ...


class ServicoDashboardPadrao:
    # --- /emendas/empenhos -------------------------------------------------------------------

    def obter_empenhos_emendas(self, consulta: ConsultaEmpenhosEmendas) -> RespostaEmpenhosEmendas:
        """Filtra o catálogo em memória por ``is_emenda_parlamentar``, sem SQL próprio.

        Usa o mesmo ``CacheTtl`` de ``buscar_processos`` e ``listar_fornecedores``
        (``_obter_catalogo``), então a carga de ``vw_empenho_atual`` acontece uma vez só,
        qualquer que seja a primeira das três rotas a chegar.

        Raises:
            ErroConfiguracao: serviço sem repositório de processos (503).
            ErroCatalogoProcessosIndisponivel: carga inicial falhou (503).
        """
        # Import local: ``dashboard_emendas`` importa este módulo no nível do módulo (mesmo
        # motivo do ciclo já documentado para ``dashboard_fornecedores``/``dashboard_processos``).
        from smdhc_etl.services.dashboard_emendas import montar_resposta_empenhos_emendas

        self._exigir_repositorio_processos()
        catalogo = self._obter_catalogo()
        return montar_resposta_empenhos_emendas(
            catalogo,
            ano_empenho=consulta.ano_empenho,
            cod_projeto_atividade=consulta.cod_projeto_atividade,
            limite=consulta.limite,
            deslocamento=consulta.deslocamento,
            ttl_s=self._ttl_cache_s,
        )
```

`RespostaEmpenhosEmendas` entra no bloco `if TYPE_CHECKING:` já existente (junto com os tipos de `dashboard_fornecedores`), e `ConsultaEmpenhosEmendas` entra em `__all__`. Nenhum construtor, repositório ou parâmetro de configuração novo: `obter_empenhos_emendas` não recebe nada que `listar_fornecedores` já não recebesse.

### 3. `db/repositorios/dashboard.py`

**Sem alteração.** A rota lê só o `CatalogoProcessos` que `RepositorioProcessos.empenhos_para_catalogo` já carrega para `/processos` e `/fornecedores`. Nenhum Protocol novo, nenhuma função `consulta_*` nova — por isso a trava `test_dashboard_processos_rotas.py::test_todas_as_consultas_do_repositorio_estao_cobertas_pela_verificacao` não precisa mudar (requisito 5.10 não se aplica: a premissa dele, "se nascer consulta SQL nova", é falsa aqui).

### 4. `api/rotas/dashboard.py` (acréscimos)

```python
_PARAMETROS_EMPENHOS_EMENDAS: Final = frozenset(
    {"ano_empenho", "cod_projeto_atividade", "limite", "deslocamento"}
)
# Nenhum parâmetro repetível: cod_projeto_atividade é valor único (premissa do requirements.md).


@router.get(
    "/emendas/empenhos",
    response_model=RespostaEmpenhosEmendas,
    responses=_RESPOSTAS_EMPENHOS_EMENDAS,
    summary="Notas de empenho de emenda parlamentar, filtradas do catálogo em memória",
)
def obter_empenhos_emendas(
    request: Request,
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoDashboard, Depends(obter_servico_dashboard)],
    ano_empenho: Annotated[
        int | None,
        Query(
            ge=2000,
            le=2100,
            description="Ano dos empenhos. Sem o parâmetro, todos os anos do cache.",
        ),
    ] = None,
    cod_projeto_atividade: Annotated[
        str | None,
        Query(
            pattern=r"^[0-9A-Za-z]{1,20}$",
            description="PA único; o Detalhe da emenda pede só as notas desse PA.",
        ),
    ] = None,
    limite: Annotated[int, Query(ge=1, le=500, description="Notas por página.")] = 200,
    deslocamento: Annotated[int, Query(ge=0, description="Notas a pular (paginação).")] = 0,
) -> RespostaEmpenhosEmendas:
    """Filtra ``is_emenda_parlamentar`` no catálogo em memória das etapas 6 e 7 (sem nova carga
    de ``vw_empenho_atual`` e sem consulta SQL própria). ``total`` e ``totais`` cobrem o Recorte
    inteiro, não só a página."""
    _conferir_parametros(request, _PARAMETROS_EMPENHOS_EMENDAS, frozenset())
    return servico.obter_empenhos_emendas(
        ConsultaEmpenhosEmendas(
            ano_empenho=ano_empenho,
            cod_projeto_atividade=cod_projeto_atividade,
            limite=limite,
            deslocamento=deslocamento,
        )
    )
```

Sem `try/except ErroConsultaDashboard`: todo erro 422 desta rota vem da validação do próprio FastAPI/Pydantic (parâmetro desconhecido ou repetido por `_conferir_parametros`; valor fora do domínio pelo `Query`/`Field`), que já cai no handler existente de `RequestValidationError`. `_RESPOSTAS_EMPENHOS_EMENDAS` segue o padrão de `_RESPOSTAS_BUSCA_PROCESSOS` (422 e 503, `application/problem+json`).

Import novo no topo do arquivo: `ConsultaEmpenhosEmendas` de `services.dashboard`; `RespostaEmpenhosEmendas` de `services.dashboard_emendas`.

### 5. Travas que esta feature precisa atualizar

| Trava | Mudança |
|---|---|
| `pyproject.toml`, contrato "caminho de leitura sem schema_dw" (`source_modules`) | Acrescenta `"smdhc_etl.services.dashboard_emendas"` à lista (junto de `dashboard`, `dashboard_processos`, `dashboard_fornecedores`) |
| `tests/arquitetura/test_camadas.py`, `PROIBICOES` | Acrescenta `"smdhc_etl.services.dashboard_emendas"` ao mesmo `frozenset` de chave, na mesma alteração (o teste `test_proibicoes_seguem_o_plano` falha se só um dos dois mudar) |
| `tests/contrato/test_dashboard.py`, `_ROTAS` | Acrescenta `"/v1/dashboard/emendas/empenhos"` ao conjunto (o teste `test_rotas_do_dashboard_sao_so_get_e_dependem_de_obter_operador` já falha sem isso) |
| `tests/contrato/test_dashboard_processos_rotas.py`, trava `consulta_*` | **Sem mudança** (nenhuma função `consulta_*` nova — ver item 3) |
| `src/smdhc_etl/services/dashboard_processos.py`, docstring de `LinhaEmpenho` | Ver abaixo |

**Docstring de `LinhaEmpenho` (requisito 5.12).** O texto atual diz:

> `is_emenda_parlamentar` só é carregada, para a tela de Emendas reaproveitar o snapshot; nenhum DTO desta feature a expõe.

Passa a dizer:

> `is_emenda_parlamentar` filtra o Recorte_Emendas da Rota_Empenhos_Emendas (`services/dashboard_emendas.recorte_emendas`); nenhum DTO de Processo SEI ou de Fornecedores a expõe.

(mantendo a frase seguinte, sobre `cod_processo` nas linhas de `linhas_sem_processo`, sem alteração).

### 6. Front-end

```typescript
// lib/api.ts (acréscimo; getEmendas e o import de buildEmendas saem)
export type RespostaEmpenhosEmendas = Schemas['RespostaEmpenhosEmendas']
export type ItemEmpenhoEmenda = Schemas['ItemEmpenhoEmenda']

export type FiltrosEmpenhosEmendas = {
  /** Ano dos empenhos; `null` ou ausente consulta todos os anos do cache. */
  ano_empenho?: number | null
  /** PA único; sem ele, a rota devolve notas de todos os PAs com emenda. */
  cod_projeto_atividade?: string | null
  limite?: number
  deslocamento?: number
}

/** Notas de empenho de emenda parlamentar (`GET /v1/dashboard/emendas/empenhos`). */
export async function getEmpenhosEmendas(filtros: FiltrosEmpenhosEmendas = {}): Promise<RespostaEmpenhosEmendas> {
  const query = new URLSearchParams()
  if (filtros.ano_empenho != null) query.set('ano_empenho', String(filtros.ano_empenho))
  if (filtros.cod_projeto_atividade != null) query.set('cod_projeto_atividade', filtros.cod_projeto_atividade)
  if (filtros.limite !== undefined) query.set('limite', String(filtros.limite))
  if (filtros.deslocamento !== undefined) query.set('deslocamento', String(filtros.deslocamento))
  const qs = query.toString()
  return request<RespostaEmpenhosEmendas>(`/v1/dashboard/emendas/empenhos${qs ? `?${qs}` : ''}`)
}

// hooks/useEmendas.ts (novo, no modelo de useEmpenhos.ts/useCredores.ts)
export function useKpisEmendas(anoExecucao: number | null): UseApiResult<RespostaKpisDashboard | null>
export function useListaEmendas(anoExecucao: number | null): UseApiResult<PaginaView<LinhaDotacaoAtual> | null>
export function useEmpenhosEmendas(
  anoEmpenho: number | null,
  codProjetoAtividade: string | null,
): UseApiResult<RespostaEmpenhosEmendas | null>

// lib/mappers.ts (acréscimo; buildEmendas sai)
/** Temática provisória de uma linha de dotacao_atual, pela heurística de pautaDe/pautaPorNome
 * (a mesma da Visão Executiva). Não copia a heurística: chama as duas funções já existentes. */
export function temaDaLinhaDotacao(
  linha: Pick<Schemas['LinhaDotacaoAtual'], 'cod_projeto_atividade' | 'desc_projeto_atividade' | 'cod_orgao'>,
): string
```

- `useKpisEmendas(ano)` é `useApi(() => (ano == null ? Promise.resolve(null) : getKpisDashboard({ ano_execucao: ano })), [ano])` — sem lógica nova: reaproveita `getKpisDashboard` por inteiro (a tela extrai `quebra.emendas` de cada cartão na hora de renderizar, como `mapearCartoes` já faz para os outros grupos).
- `useListaEmendas(ano)` é `useApi(() => (ano == null ? Promise.resolve(null) : listarView('dotacao_atual', { is_emenda_parlamentar: true, ano_execucao: ano }, { limite: 1000, ordenar_por: ['cod_projeto_atividade'], incluir_total: true })), [ano])`. `is_emenda_parlamentar` e `ano_execucao` são filtros por igualdade já suportados por `listarView` (campos existentes de `LinhaDotacaoAtual`); `ordenar_por: ['cod_projeto_atividade']` entrega a lista já ordenada (requisito "ordenada por `cod_projeto_atividade` crescente" da Introduction).
- `useEmpenhosEmendas(ano, pa)` só chama `getEmpenhosEmendas` quando `pa` não é nulo (requisito 7.7): `pa == null ? Promise.resolve(null) : getEmpenhosEmendas({ ano_empenho: ano, cod_projeto_atividade: pa })`. Isso cobre o requisito 13.7 diretamente: o Detalhe passa o `cod_projeto_atividade` da emenda aberta.
- `temaDaLinhaDotacao` trata `cod_projeto_atividade` nulo (tipo de `LinhaDotacaoAtual` é `string | null`, mas `pautaDe` espera um PA com código) caindo em `pautaPorNome(desc_projeto_atividade) || 'Outras'`; com código presente, delega a `pautaDe({ cod_projeto_atividade, desc_projeto_atividade }, cod_orgao)`. `pautaDe` e `pautaPorNome` ganham `export` (hoje são privadas a `lib/mappers.ts`); `temasDoProjeto` e a Visão Executiva continuam chamando as mesmas funções, sem mudança de comportamento (requisito 16.4).
- `getEmendas` sai de `lib/api.ts` (e o `import { buildEmendas } from '@/lib/mappers'` que só ela usava); `buildEmendas` sai de `lib/mappers.ts`; `EmendaComDimensoes` e `FatoEmenda` saem de `data/schema.ts` (nenhum outro arquivo os importa, conforme checado nesta investigação).
- `Emendas.tsx` é reescrita: perde `temaPorCodigo`, o `SegmentedBar` e seu import, `parseBRL`, os seletores fictícios de ano/mês dentro de `SearchBox`/`ExposedFilter`, a aba `Recebidas` inteira (mosaico, parlamentares, partidos) e os textos fixos do Detalhe ("Atualizado há 30 minutos", "Taxa de pagamento de 69%", "Dez/2024", a linha falsa de nota de empenho, o bloco "Auditoria Compass"). A aba "Emendas Recebidas" vira um único `Card` com o `Aviso_Recebidas`, sem requisição própria (requisito 14.4). A busca local usa `filtrarPorBusca`/função equivalente de `lib/buscaLocal.ts` sobre `cod_projeto_atividade` e `desc_projeto_atividade` das linhas já carregadas (requisito 8.6), com o texto de aviso "a busca filtra somente as emendas já carregadas" ao lado da caixa.
- `percentualDeExecucao(linha)` é uma função local de `Emendas.tsx` (não exportada): `percentual(linha.vl_empenhado_liquido, linha.vl_orcado_atualizado)`. A coluna "% execução" da lista e a barra de execução do Detalhe chamam só ela, de modo que a base do percentual (ver "Nota: base do percentual") fica em um único ponto.
- Duas decisões de planejamento sem critério próprio nos requisitos (registradas na Introdução do `requirements.md` e nas Notes do `tasks.md`): o selo "Emenda Identificada" sai do Detalhe, porque contradiz "Não identificado" e o aviso de regra pendente (requisitos 12.1 a 12.3); e a caixa de busca sai do Detalhe, porque a busca só filtra a lista (requisitos 8.6 a 8.8) e lá seria um controle sem efeito. Nenhuma das duas muda o comportamento pedido.

## Data Models

Dinheiro sai como texto com 2 casas (reaproveita `Dinheiro`/`_dinheiro` de `services/dashboard.py`). Os DTOs usam `ConfigDict(strict=True, frozen=True, extra="forbid")`.

```python
class ItemEmpenhoEmenda(BaseModel):
    """Uma nota de empenho de emenda parlamentar."""

    model_config = _DTO

    ano_empenho: int
    cod_empenho: int
    data_emissao: date | None
    cod_processo: str | None = Field(description="Nulo quando a linha é a Sentinela_Sem_Processo.")
    cod_orgao: str | None
    desc_orgao: str | None
    cod_projeto_atividade: str | None
    desc_projeto_atividade: str | None
    cod_elemento: str | None
    desc_elemento: str | None
    credor_exibicao: str | None = Field(description="Já mascarado na construção do catálogo.")
    cnpj_credor: str | None = Field(description="Nulo quando não tem exatamente 14 dígitos.")
    objeto: str | None
    origem: str | None
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    situacao: SituacaoEmpenho


class TotaisEmpenhosEmendas(BaseModel):
    """Totais do Recorte_Emendas inteiro, independentes de ``limite``/``deslocamento``."""

    model_config = _DTO

    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    quantidade_empenhos: int


class RespostaEmpenhosEmendas(BaseModel):
    """Resposta de ``GET /v1/dashboard/emendas/empenhos``."""

    model_config = _DTO

    ano_empenho: int | None = Field(description="Eco do filtro recebido; nulo quando ausente.")
    cod_projeto_atividade: str | None = Field(
        description="Eco do filtro recebido; nulo quando ausente."
    )
    itens: list[ItemEmpenhoEmenda]
    total: int = Field(description="Tamanho do Recorte_Emendas inteiro, não só da página.")
    limite: int
    deslocamento: int
    totais: TotaisEmpenhosEmendas
    catalogo: CatalogoInfo
```

## Correctness Properties

*Uma propriedade vale para todas as execuções válidas do sistema; é a ponte entre os requisitos e os testes automatizados.*

### Property 1: Catálogo consistente e campos obrigatórios da resposta

Para qualquer `CatalogoProcessos` e quaisquer `ano_empenho`, `cod_projeto_atividade`, `limite` e `deslocamento` válidos, a resposta de `montar_resposta_empenhos_emendas` contém `ano_empenho`, `cod_projeto_atividade`, `itens`, `total`, `limite`, `deslocamento`, `totais` e `catalogo`; e `catalogo` tem `total_processos`, `total_empenhos` e `empenhos_sem_processo` iguais aos mesmos campos do `CatalogoProcessos` recebido, e `ttl_s` igual ao valor passado pelo serviço.

**Validates: Requirements 1.1, 1.12**

### Property 2: Pertencimento ao Recorte_Emendas

Para qualquer conjunto gerado de `LinhaEmpenho` distribuídas entre `linhas_por_processo` e `linhas_sem_processo` (com `is_emenda_parlamentar` verdadeiro e falso nos dois conjuntos), o conjunto de linhas que aparece em `recorte_emendas` (sem filtro de ano/PA) é exatamente o conjunto das linhas com `is_emenda_parlamentar` verdadeiro, cada uma contada uma única vez; nenhuma linha com o campo falso aparece no resultado, e nenhuma linha é contada duas vezes.

**Validates: Requirements 1.2, 2.1, 2.2, 2.3, 2.7**

### Property 3: Combinação de filtros por interseção

Para quaisquer valores de `ano_empenho` e `cod_projeto_atividade` (presentes ou ausentes) e qualquer catálogo gerado, o conjunto de linhas de `recorte_emendas` com os dois filtros aplicados juntos é igual à interseção dos conjuntos obtidos aplicando cada filtro separadamente sobre o Recorte_Emendas (sem filtro); quando a interseção é vazia, `recorte_emendas` devolve lista vazia.

**Validates: Requirements 3.2, 3.3, 3.4, 3.5, 3.6**

### Property 4: Ordenação determinística

Para qualquer conjunto gerado de `LinhaEmpenho`, a sequência devolvida por `recorte_emendas` é não-crescente em `data_emissao` (com `None` tratado como o menor valor, ou seja, sempre por último) e, em empate (inclusive entre duas linhas sem data), é não-crescente em `ano_empenho` e, em novo empate, não-crescente em `cod_empenho`.

**Validates: Requirements 1.6**

### Property 5: Mapeamento campo a campo do item

Para qualquer `LinhaEmpenho` gerada: `item.empenhado`, `item.liquidado` e `item.pago` são iguais a `_dinheiro` aplicado a `empenhado_liquido_da_linha`, `liquidado_da_linha` e `pago_da_linha` da mesma linha; `item.situacao` é igual a `situacao_empenho(linha)`; `item.cod_processo` é `None` se e somente se `linha.cod_processo == SEM_PROCESSO` (Sentinela_Sem_Processo), e igual a `linha.cod_processo` nos demais casos; `item.cnpj_credor` é igual a `linha.cnpj_credor` se e somente se esse valor tem exatamente 14 dígitos numéricos, e `None` nos demais casos (nulo, vazio, ou com outro número de dígitos).

**Validates: Requirements 1.3, 1.4, 1.5, 5.7**

### Property 6: Paginação exata e total invariante

Para qualquer Recorte_Emendas (de qualquer tamanho, inclusive vazio) e quaisquer `limite` entre 1 e 500 e `deslocamento` maior ou igual a 0, `itens` é exatamente a fatia `[deslocamento : deslocamento + limite]` do Recorte ordenado, com `len(itens) ≤ limite`; `total` é o tamanho do Recorte inteiro, o mesmo valor para qualquer `limite`/`deslocamento`; quando `deslocamento` é maior ou igual a `total`, `itens` é vazio e `total` permanece correto.

**Validates: Requirements 1.8, 1.9, 1.10**

### Property 7: Conservação dos totais, inclusive por página e no recorte vazio

Para qualquer Recorte_Emendas e qualquer sequência de páginas (pares `limite`/`deslocamento`) que o percorra do início ao fim sem lacuna nem sobreposição, a soma de `empenhado`, `liquidado` e `pago` de todos os itens de todas as páginas é igual aos mesmos campos de `totais`, que por sua vez são iguais à soma, em `Decimal`, das Regras_Dinheiro sobre o Recorte inteiro; `totais.quantidade_empenhos` é igual a `total`. Quando o Recorte é vazio, `totais` tem `empenhado`, `liquidado` e `pago` iguais a `"0.00"` e `quantidade_empenhos` igual a 0.

**Validates: Requirements 1.11, 4.1, 4.2, 4.3, 4.5**

### Property 8: Dinheiro sempre como texto de duas casas

Para qualquer soma de valores monetários gerados (incluindo zero e combinações que poderiam dar zero negativo), todo campo monetário da resposta (em `itens` e em `totais`) casa com `^-?\d+\.\d{2}$` e nunca é serializado como `"-0.00"`.

**Validates: Requirements 4.4**

### Property 9: Ausência de CPF nas respostas

Para qualquer texto gerado com um CPF válido inserido em `credor_exibicao`, `objeto`, `desc_projeto_atividade`, `desc_orgao` ou `desc_elemento` de uma `LinhaEmpenho` (antes da máscara de `construir_catalogo`, a mesma técnica de geração de `tests/apoio/dashboard_fornecedores.py`), o corpo inteiro serializado da resposta de `GET /v1/dashboard/emendas/empenhos` não contém esse CPF em nenhuma forma (com ou sem pontuação).

**Validates: Requirements 5.6**

### Property 10: Erro de carga nunca vaza a causa

Para qualquer exceção levantada pelo repositório de processos na carga do catálogo (mensagens geradas livremente, inclusive com texto de SQL ou segredo fictício), a resposta da rota é 503 como Problema_HTTP, e o corpo (`title`, `detail`, `instance`) não contém a mensagem original da exceção.

**Validates: Requirements 2.8**

### Property 11: Uma única carga do catálogo para as três rotas

Para `N ≥ 1` chamadas, em qualquer ordem (sequencial ou concorrente, com `threading.Barrier`), a `/v1/dashboard/processos`, à `/v1/dashboard/fornecedores` e à `/v1/dashboard/emendas/empenhos`, com o catálogo frio, `empenhos_para_catalogo` é chamado exatamente uma vez; com o snapshot vigente (dentro do TTL), nenhuma chamada adicional ocorre, independente de qual das três rotas dispara a primeira requisição.

**Validates: Requirements 2.4, 2.5**

## Error Handling

| Situação | Condição | Resposta | Recuperação |
|---|---|---|---|
| Parâmetro desconhecido ou repetido | Fora de `ano_empenho`/`cod_projeto_atividade`/`limite`/`deslocamento`, ou qualquer um repetido (nenhum é repetível) | 422 (`_conferir_parametros`) | Corrigir a chamada |
| `ano_empenho` fora de 2000–2100, `cod_projeto_atividade` fora de `^[0-9A-Za-z]{1,20}$`, `limite` fora de 1–500 ou `deslocamento` negativo | Validação do `Query`/`Field` | 422 (`RequestValidationError`, já tratado globalmente) | Corrigir a chamada |
| Filtros sem correspondência | `ano_empenho`/`cod_projeto_atividade` não casam com nenhuma linha | 200, `itens` vazio, `total = 0`, `totais` zerados | A tela mostra "Nenhum empenho de emenda carregado" |
| Carga inicial do catálogo falha | Banco fora ou `statement_timeout`, sem snapshot anterior | 503 (`ErroCatalogoProcessosIndisponivel`, já existe) | A próxima chamada tenta de novo; nenhuma mensagem de exceção é exposta |
| Sem credencial de leitura | Repositório de processos ausente | 503 (`ErroConfiguracao`, já existe), antes de tocar o cache | Configurar `SMDHC_DB_LEITURA_*` |

Nenhum erro novo de domínio: a rota não tem `ErroConsultaDashboard` (sem busca textual) nem um 404 de entidade única (não há "emenda inexistente" — um `cod_projeto_atividade` sem nota simplesmente devolve `itens` vazio).

## Testing Strategy

### Testes unitários (`tests/contrato/test_dashboard_emendas*.py`, no estilo de `test_dashboard_fornecedores*.py`)

- **Rotas e OpenAPI:** só `GET`, depende de `obter_operador`; `_ROTAS` de `test_dashboard.py` inclui o caminho novo; OpenAPI documenta 422 e 503 como `application/problem+json`; `test_api.py:192` não é tocado.
- **422 estruturais:** parâmetro desconhecido, qualquer parâmetro repetido (nenhum é repetível aqui, ao contrário de `cod_elemento` em Fornecedores), `limite`/`deslocamento`/`ano_empenho` fora do domínio, `cod_projeto_atividade` fora do padrão.
- **Recorte:** linhas de `linhas_sem_processo` com `is_emenda_parlamentar` verdadeiro entram; com falso, saem; `cod_processo` nulo para a Sentinela_Sem_Processo; combinação de `ano_empenho` e `cod_projeto_atividade`; resultado vazio com 200; `deslocamento` além do `total`.
- **LGPD:** nome de MEI com CPF no fim chega sem os 11 dígitos; `cnpj_credor` com 11 ou 15 dígitos chega nulo; CPF válido em `objeto` e em `desc_projeto_atividade` chega mascarado (reaproveita a técnica de geração de CPF válido de `test_processos_catalogo_propriedades.py`).
- **Carga compartilhada:** a rota de processos, a de fornecedores e a de emendas, chamadas concorrentemente (`threading.Barrier`, padrão de `test_dashboard_fornecedores_servico.py`), disparam `empenhos_para_catalogo` exatamente uma vez.
- **Erro de carga:** mensagem de exceção com SQL/segredo fictício não aparece no corpo da resposta 503.
- **Contrato OpenAPI do front:** `front-end-next/schema.openapi.json` contém a rota nova e coincide com `create_app(contexto=...).openapi()` (mesma técnica de `test_dashboard_fornecedores_openapi.py`, serializando os dois lados com `sort_keys=True` antes de comparar).
- **Arquitetura:** `smdhc_etl.services.dashboard_emendas` em `PROIBICOES` (`test_camadas.py`) e em `source_modules` do `pyproject.toml`, na mesma alteração.

### Testes baseados em propriedades (Hypothesis)

- Properties 1 a 8 e 11 com a mesma infraestrutura de geração de `tests/apoio/dashboard_fornecedores.py` (`linha_empenho_st`, `casos_catalogo_st`, `catalogos_st`), com `is_emenda_parlamentar` sorteado livremente (a estratégia já sorteia esse campo) e, quando necessário, forçado para garantir linhas com o campo verdadeiro no catálogo gerado.
- Property 9 com a estratégia `textos_com_cpf_st`/geração de CPF válido já usada em Processo SEI e Fornecedores.
- Property 10 com mensagens de exceção geradas livremente, incluindo um segredo fictício (mesmo padrão de `SEGREDO` em `test_dashboard_fornecedores_servico.py`).
- Mínimo de 100 iterações por propriedade, como já configurado no repositório (`.hypothesis/`).

### Verificação com o banco real (fora da suíte, só leitura, parte do Teste_Manual)

- `GET /v1/dashboard/emendas/empenhos` sem filtro e com `ano_empenho` de 2021 a 2026: hoje (0 linhas de `vw_empenho_atual` com `is_emenda_parlamentar` verdadeiro) responde 200 com `itens` vazio, `total = 0` e `totais` com `"0.00"`.
- `GET /v1/dashboard/emendas/empenhos?limite=501`: 422.
- Com o cache já carregado por uma chamada anterior a `/processos` ou `/fornecedores`, a rota de emendas responde em menos de 1 segundo; a primeira chamada com o cache vazio leva o tempo da carga a frio (cerca de 8 segundos), e nenhuma chamada seguinte recarrega.
- `Script_Varredura` sobre `GET /v1/dashboard/emendas/empenhos` e `GET /v1/dotacao_atual?is_emenda_parlamentar=true`: 0 ocorrências de CPF válido.

## Performance Considerations

A medição local (dados sintéticos, 44.083 `LinhaEmpenho`, variando de 0 a 5.000 com `is_emenda_parlamentar` verdadeiro) mostra 0,002 s a 0,016 s para filtrar, ordenar, paginar e somar o Recorte inteiro em memória — bem dentro do requisito de resposta em menos de 1 segundo com o cache quente (requisito 1.13), mesmo somando o tempo de HTTP/proxy do Next. Como hoje `vw_empenho_atual` não tem nenhuma linha de emenda, o custo real é ainda menor. Não há cache adicional: a filtragem é recomputada a cada chamada, como a agregação de Fornecedores, porque o custo é pequeno e o `CacheTtl` da etapa 6 já evita a consulta de ~8 s a `vw_empenho_atual`.

## Security Considerations

- **LGPD:** `credor_exibicao` e as `desc_*` já vêm mascaradas da construção do `CatalogoProcessos` (etapa 6, reaproveitada sem alteração); este módulo não aplica máscara própria, só repassa. `cnpj_credor` só sai quando tem exatamente 14 dígitos numéricos (Property 5); nos demais casos (nulo, CPF, outro tamanho) sai nulo, nunca o valor cru.
- **Caminho do erro:** os únicos erros desta rota são 422 (validação de parâmetro, sem corpo de requisição a ecoar) e 503 (texto fixo, já tratado por `resposta_problema`/`mascarar_caminho` como as demais rotas do dashboard). Não há segmento de caminho variável (ao contrário de `/fornecedores/{cnpj}`), então o risco de `instance` ecoar um documento não se aplica a esta rota.
- **Somente leitura:** a rota é `GET`, depende de `obter_operador`, e não lê nada além do que `/processos` e `/fornecedores` já leem pelo pool de leitura; nenhuma consulta nova a `api_smdhc` e nenhuma referência a `dw_smdhc`.

## Execução do Teste Manual

- **Subida dos processos:** API com `.venv/bin/smdhc-etl api servir`, em `127.0.0.1:8000`; Next, em `front-end-next/`, com `npm run build && npm run start -- -p 3000` (modo de produção; o script `start` já fixa `-H 127.0.0.1`). **Nunca** `npm run dev`: nesta instância o modo de desenvolvimento do Next trava e corrompe o diretório `.next`.
- **Acesso ao banco real:** só leitura, só por três canais, com a autorização do usuário — chamadas `curl` às rotas da API (nunca ao banco diretamente), o `Script_Varredura` (gravado em `/tmp`, fora do repositório) e medições de tempo (a resposta em menos de 1 s com o cache quente). Nenhum outro acesso ao banco durante o Teste_Manual.
- **Conferência visual:** abrir `/emendas` no navegador (competência, cartões de KPI, 18 linhas, Traço/"0,0%", Detalhe, Aba_Recebidas, ausência de "NaN"/"undefined"/"Infinity"/"null") exige uma pessoa com navegador. Quando o Executor é um agente, ele faz só a parte por `curl`, `Script_Varredura` e medições de tempo, e **deixa a conferência visual registrada como pendente para o usuário** — a tarefa final da spec permanece aberta até essa confirmação.
- **Encerramento:** ao final, o Executor encerra só os processos que ele próprio iniciou e que escutam nas portas 8000 (API) e 3000 (Next) — por exemplo, pelo PID devolvido ao iniciar cada processo, ou localizando o PID com `lsof -i :8000`/`lsof -i :3000` antes de encerrar — de modo que nenhum processo iniciado pelo Executor continue escutando nessas portas depois do teste.
- **Branch:** trabalho direto em `dev`, sem branch nova e sem `git push`.

## Arquivos criados e alterados

| Arquivo | Mudança |
|---|---|
| `src/smdhc_etl/services/dashboard_emendas.py` | Novo: DTOs e funções puras (`recorte_emendas`, `montar_resposta_empenhos_emendas`) |
| `src/smdhc_etl/services/dashboard.py` | `ConsultaEmpenhosEmendas`, método `obter_empenhos_emendas` no Protocol e em `ServicoDashboardPadrao` |
| `src/smdhc_etl/services/dashboard_processos.py` | Docstring de `LinhaEmpenho` atualizada (requisito 5.12); sem mudança de código |
| `src/smdhc_etl/api/rotas/dashboard.py` | Rota nova `GET /emendas/empenhos` |
| `pyproject.toml` | `smdhc_etl.services.dashboard_emendas` em `source_modules` do contrato "caminho de leitura sem schema_dw" |
| `tests/arquitetura/test_camadas.py` | `smdhc_etl.services.dashboard_emendas` na mesma chave de `PROIBICOES` |
| `tests/contrato/test_dashboard.py` | `/v1/dashboard/emendas/empenhos` em `_ROTAS` |
| `tests/contrato/test_dashboard_emendas*.py` | Novos: contrato, LGPD, propriedades (Hypothesis) |
| `front-end-next/schema.openapi.json`, `front-end-next/lib/api-types.ts` | Regenerados (comando de `front-end-next/README.md` + `npm run gerar:tipos`) |
| `front-end-next/lib/api.ts` | `getEmpenhosEmendas`, `FiltrosEmpenhosEmendas`; `getEmendas` e o import de `buildEmendas` saem |
| `front-end-next/lib/mappers.ts` | `pautaDe`/`pautaPorNome` ganham `export`; `temaDaLinhaDotacao` novo; `buildEmendas` sai |
| `front-end-next/hooks/useEmendas.ts` | Novo: `useKpisEmendas`, `useListaEmendas`, `useEmpenhosEmendas` |
| `front-end-next/features/Emendas.tsx` | Reescrita (ver "Front-end" em Components and Interfaces) |
| `front-end-next/data/schema.ts` | `EmendaComDimensoes` e `FatoEmenda` saem |
| `src/smdhc_etl/db/**` | **Sem mudança** (nenhuma consulta `consulta_*` nova; requisitos 5.3 e 5.10) |

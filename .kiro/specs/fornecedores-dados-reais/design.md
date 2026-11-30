# Documento de Design: Fornecedores com dados reais

## Overview

A tela **Fornecedores** (`front-end-next/features/Fornecedores.tsx`, rota `/fornecedores`) hoje mostra credores, tags de elemento de despesa, KPIs e contratos inventados no código (`EXPENSE_TAGS`, `ORGAOS_DONUT`, `ORGAOS_BAR`, `CONTRATOS_DATA`, os quatro cartões fixos e `versionsForSupplier`). Esta feature (etapa 7 do plano `plano-revisado.md`) liga a tela à API Python com dois endpoints novos, somente leitura, no mesmo router `/v1/dashboard` das etapas 5 e 6 (commits `1d08dd8` e `3b699df`):

- `GET /v1/dashboard/fornecedores?q=&cod_elemento=&apenas_pagos=&ano_empenho=&limite=&deslocamento=`: credores agregados (empenhado, liquidado, pago, quantidade de empenhos), tags por elemento de despesa com contagens reais, anos disponíveis e os totais do recorte.
- `GET /v1/dashboard/fornecedores/{cnpj}?ano_empenho=&limite_empenhos=&deslocamento_empenhos=`, só para `cnpj` de 14 dígitos: distribuição por órgão, contratos em que o CNPJ aparece em `cnpjs_credores` e os empenhos do fornecedor.

A etapa 6 já paga o custo de carregar `vw_empenho_atual` (cerca de 7 s) uma única vez, num snapshot em memória (`CatalogoProcessos`, com TTL configurável e trava contra recarga concorrente). Esta feature **não faz segunda carga**: reaproveita exatamente esse cache, agrupando as mesmas `LinhaEmpenho` por `cnpj_credor` em vez de por `cod_processo`. A agregação (44.083 linhas) é recomputada a cada requisição, em memória, sem SQL — uma escolha deliberada de simplicidade que a seção Performance Considerations justifica com medição.

Contratos vêm de `vw_contrato_atual`, filtrados pela coluna `cnpjs_credores` (texto com os CNPJs separados por `"; "`), sem junção com nenhuma outra view ou com os empenhos.

O front troca os dados fixos por dois hooks (`useCredores.ts`, reescrito; `getFornecedores`/`getFornecedor` novos em `lib/api.ts`), no modelo de `useEmpenhos.ts`/`ProcessoSei.tsx` da etapa 6.

### Risco de LGPD tratado por este design (ponto central)

O handler de validação de `api/app.py` (`_tratar_erro_validacao`, para `RequestValidationError`) monta todo erro 422 com `instance=str(request.url.path)`. Como `GET /v1/dashboard/fornecedores/{cnpj}` aceita qualquer segmento de caminho e só depois valida o padrão `^[0-9]{14}$`, um cliente que chama `/v1/dashboard/fornecedores/12345678901` (CPF_Contiguo, 11 dígitos) ou `/v1/dashboard/fornecedores/123.456.789-01` (CPF_Pontuado) faria a API **ecoar esse documento de volta no corpo do erro**, em `instance`. Os critérios 8.3, 8.4, 8.5, 8.12 e 12.5 proíbem isso explicitamente, nas duas formas.

A correção não fica restrita à rota de fornecedores: ela entra em `resposta_problema` (`api/esquemas.py`), o único ponto que monta `ProblemaDetalhe` para toda a API. Uma função nova, `mascarar_caminho` (`utils/lgpd.py`), troca qualquer CPF_Pontuado e qualquer sequência de exatamente 11 dígitos (CPF_Contiguo) do `instance` por um texto fixo, antes de serializar — nessa ordem (pontuado primeiro), pela mesma razão de `mascarar_texto`: ver "Máscara do caminho: regra e ordem" em Components and Interfaces. Nenhuma rota legítima do projeto tem hoje um segmento de caminho com exatamente 11 dígitos nem no formato `\d{3}\.\d{3}\.\d{3}-\d{2}` (CNPJ tem 14, número de processo SEI tem 16, IDs de carga são inteiros pequenos), então a correção é segura para toda a API e não exige saber, em cada handler, se a rota é a de fornecedores. Os campos `title`, `detail` e `erros` já não ecoam o valor do caminho hoje (confirmado lendo `api/app.py` e `api/esquemas.py`: `erros_limpos` descarta a chave `input` do Pydantic, e as mensagens de `string_pattern_mismatch` não citam o valor recebido); o teste da feature confere o corpo inteiro serializado, não só `instance`, para não depender dessa leitura de código continuar valendo.

**Nota (fora do escopo de código desta feature):** o log de acesso do `uvicorn` grava `GET /v1/dashboard/fornecedores/12345678901 422` na linha de acesso, com os 11 dígitos (ou a pontuação do CPF_Pontuado). Mitigar isso exigiria trocar o formato do log de acesso do uvicorn (ou desligá-lo e logar só o necessário em outro lugar), uma mudança de operação/infraestrutura que esta feature não faz; ela fica registrada aqui como risco residual conhecido.

### Nota: CNPJ pontuado com barra (`12.345.678/0001-95`) não entra no padrão de caminho de um segmento

Confirmado com `TestClient` (sem banco) contra a rota candidata `GET /v1/dashboard/fornecedores/{cnpj}`: a barra do CNPJ pontuado (`12.345.678/0001-95`) é um separador de segmento de URL, não um caractere comum dentro de um segmento. A rota casa só **um** segmento depois de `/fornecedores/`; com a barra, a requisição vira dois segmentos (`12.345.678` e `0001-95`), nenhuma rota registrada casa com esse caminho, e a resposta é **404**, pelo handler genérico de `StarletteHTTPException` (`_tratar_http_exception`), não pelo `Path(pattern=...)` da rota — o corpo nunca chega a ser avaliado como `{cnpj}`. Esse 404 passa por `resposta_problema(..., instance=str(request.url.path), ...)` do mesmo jeito que os demais erros, então `mascarar_caminho` também se aplica a ele; no caso deste exemplo específico, nem `CPF_Contiguo` nem `CPF_Pontuado` aparecem nesse caminho (os dígitos ficam em grupos de 8 e de 4+2, nenhum bate com as duas regras de mascaramento), então não há CPF para mascarar — mas a cobertura de `mascarar_caminho` sobre esse 404 vale igual, por construção, para qualquer caminho futuro que viesse a conter um desses documentos.

Por isso o critério 8.4 do requirements.md separa os dois casos: o segmento `cnpj` fora de `^[0-9]{14}$` num caminho de um único segmento (CPF_Contiguo, CPF_Pontuado, pontuação sem barra, letras) chega à validação do `Path` e recebe 422; um `cnpj` **com barra**, como o CNPJ pontuado `12.345.678/0001-95`, nunca chega lá, porque a requisição não casa com nenhuma rota de um único segmento, e cai no 404 do Starlette. O critério 12.6 e as tarefas 7.4 e 7.10 testam exatamente esses dois comportamentos.

### Premissas adotadas (Introduction do requirements.md), sem reabrir pergunta

| Premissa | Consequência no design |
|---|---|
| `cod_elemento` aceita valores repetidos (seleção múltipla de tags) | `ConsultaFornecedores.cod_elemento: tuple[str, ...]`, parâmetro repetível na rota, filtro por pertencimento ao conjunto |
| Contagem de cada tag é de **empenhos**, não de credores | `Tag_Elemento.quantidade_empenhos` conta linhas do Recorte_Ano, não `ItemFornecedor` |
| Detalhe do fornecedor aceita só o filtro `ano_empenho` | `ConsultaDetalheFornecedor` não tem `cod_elemento` nem `apenas_pagos`; `_conferir_parametros` recusa qualquer outro parâmetro |
| Selo da folha por CNPJ `00000000999962` ou nome começando com "folha de pagamento" (após `normalizar_busca`) | `eh_folha_pagamento(cnpj, nome)`, função pura, usada na lista e no cabeçalho do detalhe |
| Nomes só vêm de `credor_exibicao` do Cache_Empenhos (já mascarado); `vw_catalogo_credor` não é consultada | Nenhuma consulta nova a `vw_catalogo_credor`; "nome" é sempre derivado de `LinhaEmpenho.credor_exibicao` |
| Tabela de empenhos no detalhe com paginação própria (`limite_empenhos`, `deslocamento_empenhos`) | `PaginaEmpenhosFornecedor`, independente da paginação da lista |
| `situacao_vigencia` e `dias_restantes` calculados no back-end, com `data_referencia` em `America/Sao_Paulo` | Funções puras `situacao_vigencia_contrato`/`dias_restantes_contrato`; `data_referencia` injetável (testável sem `sleep`) |
| `q` com 11 dígitos devolve lista vazia 200; `q` numérico com menos de 3 dígitos devolve 422 | `classificar_busca_fornecedor` distingue os dois casos (ver Components) |

### Medições que sustentam o design

| Fato | Medida | Consequência |
|---|---|---|
| Recalcular a agregação por credor sobre as 44.083 `LinhaEmpenho` em memória, em Python puro | 0,11 a 0,19 s por chamada (benchmark local, 1.831 CNPJs sintéticos, 5 repetições, mediana) | Bem dentro do requisito de <1 s (1.12); não precisa de um segundo cache |
| Tags por `cod_elemento` sobre o Recorte_Ano | 0,03 s | Recalculado a cada chamada sem custo relevante |
| Filtro por ano e `anos_disponiveis` (conjunto de anos) | <0,003 s | Idem |
| `vw_contrato_atual`: 4.964 linhas, `cnpjs_credores` como `string_agg(..., '; ')` (confirmado em `referencias/ddl/dw_smdhc_v5.1.0.sql:4097`) | Consulta por `cnpj = ANY(string_to_array(cnpjs_credores, '; '))`, sem índice, mas sobre uma tabela pequena | Uma única consulta por detalhe, sem necessidade de cache LRU (diferente da etapa 6, que tem 4 consultas paralelas por processo) |
| `vw_despesa_credor` (80.701 linhas) | Elemento de despesa nulo em todos os anos; totais divergem de `vw_empenho_atual` (R$ 9,98 bi vs R$ 795 mi em 2025); não identifica o empenho | Fica fora do design, confirmado pela Introduction |

## Architecture

```mermaid
graph TD
    subgraph Navegador
        T[Fornecedores.tsx]
        H[hooks/useCredores.ts<br/>useCredores, useCredor]
    end
    subgraph Next16[Next 16]
        RW[rewrites /api/smdhc/v1/*]
    end
    subgraph FastAPI
        R[api/rotas/dashboard.py<br/>GET /fornecedores, GET /fornecedores/cnpj]
        S[services/dashboard.py<br/>ServicoDashboardPadrao]
        FDS[services/dashboard_fornecedores.py<br/>DTOs e funções puras]
        DP[services/dashboard_processos.py<br/>LinhaEmpenho, CatalogoProcessos<br/>empenhado_liquido_da_linha, etc.]
        C1[CacheTtl catálogo<br/>reaproveitado da etapa 6]
        ESQ[api/esquemas.py<br/>resposta_problema]
        L[utils/lgpd.py<br/>mascarar_caminho, mascarar_texto]
    end
    subgraph Banco
        RP1[db/repositorios/dashboard.py<br/>RepositorioProcessosPsycopg<br/>reaproveitado]
        RP2[db/repositorios/dashboard.py<br/>RepositorioFornecedoresPsycopg<br/>novo]
        V1[(vw_empenho_atual)]
        V2[(vw_contrato_atual)]
    end
    T --> H --> RW --> R --> S
    S --> FDS
    FDS --> DP
    S --> C1
    C1 -->|carga única, compartilhada com /processos| RP1 --> V1
    S --> RP2 --> V2
    R --> ESQ --> L
```

### Decisões de estrutura

1. **Módulo novo `services/dashboard_fornecedores.py`**, no mesmo padrão de `dashboard_processos.py`: DTOs Pydantic e funções puras (classificação de busca, agregação por credor, seleção de nome/campos principais, por_orgao, contratos, situação de vigência). Sem I/O. Entra em `source_modules` do contrato "caminho de leitura sem schema_dw" do `pyproject.toml` e em `PROIBICOES` de `tests/arquitetura/test_camadas.py` (requisito 11.5), na mesma alteração (o teste `test_proibicoes_seguem_o_plano` falha se só um dos dois mudar).
2. **Sem segunda carga de `vw_empenho_atual`.** `ServicoDashboardPadrao` já expõe `_obter_catalogo()` (etapa 6, privado). Os métodos novos (`listar_fornecedores`, `obter_fornecedor`) chamam o mesmo método privado, sem criar outro `CacheTtl`. Isso garante o requisito 2.2 por construção: não existe um segundo caminho de carga para divergir.
3. **Sem cache LRU para contratos de fornecedor.** A etapa 6 usa `CacheLruTtl` porque o detalhe de um processo dispara 4 consultas paralelas (reservas, contratos, liquidações, compromissos), de 0,1 a 3,6 s. Aqui há **uma única consulta** adicional (contratos por `cnpjs_credores`), sobre uma view de 4.964 linhas sem o `JOIN` custoso que travava `vw_empenho_atual` × `vw_contrato_atual`; o custo esperado é baixo e não paralelo. Evitar o cache aqui remove uma fonte de inconsistência (não há risco de servir contratos "velhos" de um fornecedor) sem o compromisso de latência que justificou o LRU na etapa 6.
4. **Novo Protocol `RepositorioFornecedores`** em `db/repositorios/dashboard.py` (mesmo arquivo da etapa 5/6), paralelo a `RepositorioProcessos`, com um único método (`contratos_do_cnpj`). Fica separado de `RepositorioProcessos` para não misturar os dois domínios (processo vs. fornecedor) no mesmo Protocol, e para os fakes de `tests/contrato/test_dashboard_processos_rotas.py` continuarem válidos sem precisar implementar um método que não usam.
5. **`ServicoDashboardPadrao` recebe o repositório novo como argumento opcional** (`repositorio_fornecedores: RepositorioFornecedores | None = None`), igual ao padrão de `repositorio_processos`. Sem ele, `obter_fornecedor` levanta `ErroConfiguracao` (503); `listar_fornecedores` não precisa dele (não lê contratos).
6. **Correção de LGPD centralizada em `resposta_problema`.** Em vez de alterar cada handler de `api/app.py`, a máscara de 11 dígitos entra uma única vez no construtor da resposta de erro (`api/esquemas.py`), cobrindo as rotas desta feature e todas as futuras.

## Sequence Diagrams

### Lista de fornecedores (cache já aquecido pela etapa 6)

```mermaid
sequenceDiagram
    participant UI as Fornecedores.tsx
    participant API as GET /fornecedores
    participant SV as ServicoDashboardPadrao
    participant FDS as dashboard_fornecedores (funções puras)
    participant CA as CacheTtl (catálogo, compartilhado)

    UI->>API: ano_empenho=2026&cod_elemento=33903900&limite=20
    API->>SV: listar_fornecedores(consulta)
    SV->>FDS: classificar_busca_fornecedor(q)
    alt q curta (< 3 dígitos/caracteres)
        FDS-->>API: ErroConsultaDashboard (422, sem tocar o cache)
    end
    SV->>CA: obter()
    CA-->>SV: CatalogoProcessos (snapshot em memória, sem SQL)
    SV->>FDS: todas_as_linhas, montar_tags, agregar_fornecedores, aplicar_busca, paginar
    FDS-->>SV: RespostaListaFornecedores
    SV-->>API: RespostaListaFornecedores
    API-->>UI: itens, total, tags, totais, anos_disponiveis, catalogo
```

### Detalhe do fornecedor, com CNPJ inválido (caminho do risco de LGPD)

```mermaid
sequenceDiagram
    participant UI as Fornecedores.tsx
    participant API as GET /fornecedores/{cnpj}
    participant ESQ as resposta_problema
    participant L as mascarar_caminho

    UI->>API: GET /v1/dashboard/fornecedores/12345678901 (11 dígitos)
    API->>API: FastAPI valida Path(pattern="^[0-9]{14}$") → RequestValidationError
    API->>ESQ: resposta_problema(422, instance="/v1/dashboard/fornecedores/12345678901")
    ESQ->>L: mascarar_caminho(instance)
    L-->>ESQ: "/v1/dashboard/fornecedores/[documento-protegido]"
    ESQ-->>UI: 422 problem+json, sem os 11 dígitos em nenhum campo
    Note over API: O Cache_Empenhos nunca é tocado: a validação do Path falha antes do corpo da rota rodar.
```

### Detalhe do fornecedor, caminho feliz

```mermaid
sequenceDiagram
    participant UI as Fornecedores.tsx
    participant SV as ServicoDashboardPadrao
    participant CA as CacheTtl (catálogo)
    participant RF as RepositorioFornecedoresPsycopg
    participant DB as vw_contrato_atual

    UI->>SV: obter_fornecedor(cnpj, ano_empenho)
    SV->>CA: obter()
    CA-->>SV: CatalogoProcessos
    SV->>SV: linhas do cnpj; 404 se nenhuma
    SV->>RF: contratos_do_cnpj(cnpj, limite)
    RF->>DB: SELECT ... WHERE :cnpj = ANY(string_to_array(cnpjs_credores, '; '))
    alt consulta falha
        RF-->>SV: exceção (tipo só vai ao log)
        SV->>SV: SecaoContratosFornecedor(disponivel=false, motivo fixo)
    else sucesso
        DB-->>RF: linhas de contrato
        RF-->>SV: linhas mapeadas
    end
    SV-->>UI: cabecalho, resumo, por_orgao, contratos, empenhos, catalogo (200 mesmo se contratos falhar)
```

## Components and Interfaces

### 1. `services/dashboard_fornecedores.py` (novo)

```python
"""DTOs e funções puras de Fornecedores. Sem I/O. Reaproveita LinhaEmpenho e CatalogoProcessos
de dashboard_processos (mesmo snapshot da etapa 6, sem segunda carga de vw_empenho_atual)."""

from smdhc_etl.services.dashboard_processos import (
    LIMITE_VALOR_CONTRATO_PLAUSIVEL,
    MIN_CARACTERES_BUSCA,
    MOTIVO_SECAO_INDISPONIVEL,
    CatalogoInfo,
    CatalogoProcessos,
    LinhaEmpenho,
    SecaoBase,
    empenhado_liquido_da_linha,
    liquidado_da_linha,
    normalizar_busca,
    pago_da_linha,
    valor_atual_contrato,
)
from smdhc_etl.services.dashboard import Dinheiro, ErroConsultaDashboard, Percentual, _dinheiro

type TipoConsultaFornecedor = Literal["nenhuma", "nome", "cnpj", "cnpj_vazio"]
type SituacaoVigencia = Literal["vigente", "encerrado", "sem_data"]

CNPJ_FOLHA_PAGAMENTO: Final = "00000000999962"
PREFIXO_FOLHA_PAGAMENTO: Final = "folha de pagamento"  # já em forma normalizada
NOME_GRUPO_PESSOA_FISICA: Final = "Pessoa física (CPF protegido)"
COD_ELEMENTO_NAO_INFORMADO: Final = "-1"

LIMITE_LISTA_PADRAO, LIMITE_LISTA_MAXIMO = 20, 100
LIMITE_EMPENHOS_FORNECEDOR_PADRAO, LIMITE_EMPENHOS_FORNECEDOR_MAXIMO = 50, 500
LIMITE_CONTRATOS_FORNECEDOR: Final = 100


# Funções puras
def chave_credor(linha: LinhaEmpenho) -> str | None: ...  # cnpj de 14 dígitos numéricos, senão None
def chave_elemento(linha: LinhaEmpenho) -> str: ...  # cod_elemento ou "-1"
def todas_as_linhas(catalogo: CatalogoProcessos) -> Iterator[LinhaEmpenho]: ...
def eh_folha_pagamento(cnpj: str | None, nome: str) -> bool: ...
def classificar_busca_fornecedor(q: str | None) -> ConsultaClassificadaFornecedor: ...
def montar_tags(recorte_ano: Sequence[LinhaEmpenho]) -> list[TagElemento]: ...
def agregar_fornecedores(
    linhas: Iterable[LinhaEmpenho],
) -> dict[str | None, _AgregadorFornecedor]: ...
def montar_item(cnpj: str | None, agregado: _AgregadorFornecedor) -> ItemFornecedor: ...
def aplicar_busca(
    itens: Sequence[ItemFornecedor], consulta: ConsultaClassificadaFornecedor
) -> list[ItemFornecedor]: ...
def montar_totais(itens: Sequence[ItemFornecedor]) -> TotaisLista: ...
def montar_por_orgao(linhas: Sequence[LinhaEmpenho]) -> list[OrgaoFornecedor]: ...
def montar_empenho_fornecedor(linha: LinhaEmpenho) -> EmpenhoFornecedor: ...
def paginar_empenhos_fornecedor(
    linhas: Sequence[LinhaEmpenho], *, limite: int, deslocamento: int
) -> PaginaEmpenhosFornecedor: ...
def situacao_vigencia_contrato(
    data_fim: date | None, data_referencia: date
) -> SituacaoVigencia: ...
def dias_restantes_contrato(data_fim: date | None, data_referencia: date) -> int | None: ...
def mapear_contratos_fornecedor(
    linhas: Sequence[Mapping[str, Any]], *, data_referencia: date
) -> SecaoContratosFornecedor: ...
def secao_contratos_fornecedor_indisponivel(data_referencia: date) -> SecaoContratosFornecedor: ...
```

### 2. `services/dashboard.py` (acréscimos)

```python
class ConsultaFornecedores(BaseModel):  # validado antes do serviço
    model_config = _DTO
    q: str | None = Field(default=None, max_length=100)
    cod_elemento: tuple[str, ...] = ()
    apenas_pagos: bool = False
    ano_empenho: int | None = Field(default=None, ge=2000, le=2100)
    limite: int = Field(default=20, ge=1, le=100)
    deslocamento: int = Field(default=0, ge=0)


class ConsultaDetalheFornecedor(BaseModel):
    model_config = _DTO
    cnpj: str = Field(pattern=r"^[0-9]{14}$")
    ano_empenho: int | None = Field(default=None, ge=2000, le=2100)
    limite_empenhos: int = Field(default=50, ge=1, le=500)
    deslocamento_empenhos: int = Field(default=0, ge=0)


class ErroFornecedorNaoEncontrado(ErroSmdhc):
    """cnpj de 14 dígitos ausente do catálogo (a API responde 404)."""

    def __init__(self, cnpj: str) -> None:
        super().__init__(f"Fornecedor {cnpj} não encontrado.")
        self.cnpj = cnpj


class ServicoDashboard(Protocol):  # dois métodos novos, além dos já existentes
    def listar_fornecedores(self, consulta: ConsultaFornecedores) -> RespostaListaFornecedores: ...
    def obter_fornecedor(
        self, consulta: ConsultaDetalheFornecedor
    ) -> RespostaDetalheFornecedor: ...


class ServicoDashboardPadrao:
    def __init__(
        self,
        repositorio: RepositorioDashboard,
        repositorio_processos: RepositorioProcessos | None = None,
        repositorio_fornecedores: RepositorioFornecedores | None = None,
        *,
        ttl_cache_s: float = 1800.0,
        fuso: str = "America/Sao_Paulo",
        relogio: Callable[[], float] = time.monotonic,
        relogio_data: Callable[[], date] | None = None,
    ) -> None: ...
```

`relogio_data` tem padrão `lambda: datetime.now(ZoneInfo(fuso)).date()`, construído a partir do `fuso` recebido (não um valor fixo), e é o ponto único de injeção para os testes de `situacao_vigencia`/`dias_restantes` com data fixa (requisito 12.13). `bootstrap.criar_contexto_api` passa `fuso=config.fuso` (campo já existente em `Configuracao`, usado hoje por `pipelines/base.py` e `extractors/painel_csv.py`); nenhuma variável de ambiente nova.

### 3. `db/repositorios/dashboard.py` (acréscimos)

```python
class RepositorioFornecedores(Protocol):
    """Lê vw_contrato_atual por cnpjs_credores. Sem junção com outra view ou tabela."""

    def contratos_do_cnpj(self, cnpj: str, *, limite: int) -> list[dict[str, Any]]: ...


def consulta_contratos_por_cnpj(cnpj: str, *, limite: int) -> Select[Any]:
    """Contratos cujo cnpjs_credores contém cnpj, pelo separador '; ' (string_agg da origem).

    cnpj = ANY(string_to_array(cnpjs_credores, '; ')) compara o CNPJ inteiro contra cada elemento
    do texto separado, e não um LIKE por substring: um CNPJ de 14 dígitos nunca casa por acidente
    com outro que o contenha como substring. cnpj entra como parâmetro (SQLAlchemy bindparam);
    nunca é concatenado no texto do SQL.
    """
    ct = VW_CONTRATO_ATUAL
    valor_atual = _valor_atual_contrato()  # já existe (etapa 6)
    suspeito = valor_atual > LIMITE_VALOR_CONTRATO_PLAUSIVEL
    return (
        select(
            ct.c.nk_contrato,
            ct.c.numero_original_contrato,
            ct.c.ano_contrato,
            ct.c.cod_processo,
            ct.c.desc_orgao,
            ct.c.objeto,
            ct.c.data_assinatura,
            ct.c.data_inicio_vigencia,
            ct.c.data_fim_vigencia,
            ct.c.valor_principal,
            ct.c.valor_aditamentos,
            ct.c.valor_reajustes,
            ct.c.valor_anulacao,
            func.count().over().label("total"),
            func.count().filter(suspeito).over().label("qtd_suspeitos"),
        )
        .where(cnpj == any_(func.string_to_array(ct.c.cnpjs_credores, "; ")))
        .order_by(ct.c.data_fim_vigencia.desc().nulls_last(), ct.c.nk_contrato)
        .limit(limite)
    )


class RepositorioFornecedoresPsycopg:
    """Mesmo padrão de RepositorioProcessosPsycopg: uma conexão por chamada, SELECT compilado por
    db.sql.compilar, rollback e devolução ao pool de leitura."""

    def __init__(self, pool: PoolConexoes) -> None:
        self._pool = pool

    def contratos_do_cnpj(self, cnpj: str, *, limite: int) -> list[dict[str, Any]]:
        return _ler_do_pool(self._pool, consulta_contratos_por_cnpj(cnpj, limite=limite))
```

A coluna `cnpjs_credores` nunca aparece no `SELECT`: ela só é usada dentro do `WHERE`, então ela e `credores_pessoa_juridica` (que a consulta nem lê) nunca chegam a um dicionário de linha, e portanto nunca podem ser serializadas na resposta — a omissão do requisito 10.14 vem da própria lista de colunas do `select`, não de uma etapa extra de filtragem que alguém poderia esquecer de manter.

**Travas de inventário que esta função nova precisa atualizar (requisito 12.17).** Duas verificações existentes, da etapa 5/6, enumeram por inspeção todo o conteúdo do módulo e do router; `consulta_contratos_por_cnpj` e as duas rotas novas as deixariam falhando se nada mudasse nelas:

1. `tests/contrato/test_dashboard_processos_rotas.py::test_todas_as_consultas_do_repositorio_estao_cobertas_pela_verificacao` lista, por `inspect.getmembers(repositorio_dashboard, inspect.isfunction)`, toda função `consulta_*` do módulo e compara com a união de `_consultas_da_etapa_5()` e `_consultas_de_processos(...)`. Precisa de um terceiro conjunto (por exemplo `_consultas_de_fornecedores(cnpj, limite)`, com a chave `"consulta_contratos_por_cnpj"`) somado à união, na mesma alteração que cria a função.
2. `tests/contrato/test_dashboard.py::test_rotas_do_dashboard_sao_so_get_e_dependem_de_obter_operador` compara `{r.path for r in rotas_dashboard.router.routes}` **por igualdade exata** com o conjunto `_ROTAS` (hoje só as rotas de filtros/kpis/dotações-árvore/processos). As duas rotas novas (`/v1/dashboard/fornecedores`, `/v1/dashboard/fornecedores/{cnpj}`) entram no mesmo router (`dashboard.router`), então `_ROTAS` precisa ganhar as duas, na mesma alteração que cria as rotas — sem isso o teste já existente passa a falhar, não um teste novo desta feature.

Nenhuma das duas travas pertence à rota de Processo SEI em si; são verificações de inventário "tudo que existe está coberto", que capturam automaticamente qualquer função ou rota nova esquecida — por isso esta feature precisa alimentá-las, e não só os testes próprios de `test_dashboard_fornecedores*.py`.

### 4. `api/rotas/dashboard.py` (acréscimos)

```python
_PARAMETROS_LISTA_FORNECEDORES: Final = frozenset(
    {"q", "cod_elemento", "apenas_pagos", "ano_empenho", "limite", "deslocamento"}
)
_PARAMETROS_REPETIVEIS_FORNECEDORES: Final = frozenset({"cod_elemento"})
_PARAMETROS_DETALHE_FORNECEDOR: Final = frozenset(
    {"ano_empenho", "limite_empenhos", "deslocamento_empenhos"}
)

@router.get("/fornecedores", response_model=RespostaListaFornecedores, responses=...)
def listar_fornecedores(request, _operador, servico,
                        q: Annotated[str | None, Query(max_length=100)] = None,
                        cod_elemento: Annotated[list[str] | None, Query()] = None,
                        apenas_pagos: Annotated[bool, Query()] = False,
                        ano_empenho: Annotated[int | None, Query(ge=2000, le=2100)] = None,
                        limite: Annotated[int, Query(ge=1, le=100)] = 20,
                        deslocamento: Annotated[int, Query(ge=0)] = 0) -> RespostaListaFornecedores

@router.get("/fornecedores/{cnpj}", response_model=RespostaDetalheFornecedor, responses=...)
def obter_fornecedor(request, _operador, servico,
                     cnpj: Annotated[str, Path(pattern=r"^[0-9]{14}$")],
                     ano_empenho: Annotated[int | None, Query(ge=2000, le=2100)] = None,
                     limite_empenhos: Annotated[int, Query(ge=1, le=500)] = 50,
                     deslocamento_empenhos: Annotated[int, Query(ge=0)] = 0) -> RespostaDetalheFornecedor
```

- `_conferir_parametros` (já existe, reaproveitado) recusa parâmetro desconhecido e repetição indevida (requisitos 4.8, 4.9); só `cod_elemento` é repetível.
- Cada rota chama o serviço dentro de `try`/`except ErroConsultaDashboard as exc` e levanta `ErroParametroConsulta(exc.detalhe, erros=exc.erros) from exc`, como as rotas `/processos` já fazem. Sem essa tradução, a `q` curta (requisito 5.4) cairia no handler genérico de `Exception` e responderia 500 em vez de 422.
- `cnpj` com qualquer formato fora de `^[0-9]{14}$` (inclusive CPF_Contiguo, CPF_Pontuado, pontuação de CNPJ sem barra, ou letras) nunca entra no corpo da rota: o `Path(pattern=...)` falha na validação do FastAPI antes de qualquer chamada ao serviço — por isso o Cache_Empenhos nunca é tocado nesse caso (requisitos 8.3, 8.12), sem precisar de uma checagem manual repetida. **A rota recebe, sim, o caminho nesses dois primeiros casos**: `.` e `-` são caracteres comuns dentro de um segmento de caminho (não são separadores, como `/`), então tanto `12345678901` quanto `123.456.789-01` casam com o parâmetro `{cnpj}` como um único segmento e chegam à validação de `Path(pattern=r"^[0-9]{14}$")`, que então os recusa com 422. Só um valor com barra (como o CNPJ pontuado `12.345.678/0001-95`) nem chega a essa validação: vira dois segmentos de caminho, a rota não casa, e a resposta é 404 (ver a nota sobre CNPJ pontuado com barra, em Overview).
- `ano_empenho` em `/fornecedores/{cnpj}` não é restrito aos anos do fornecedor (ao contrário do Processo SEI): como o requisito 8.11 pede 200 com `resumo` zerado para um ano sem empenho, não há necessidade (nem seria correto) devolver 422 nesse caso.

### 5. `api/esquemas.py` e `utils/lgpd.py` (acréscimo da correção de LGPD)

**Máscara do caminho: regra e ordem.** `mascarar_caminho` reaproveita as duas constantes de regex que já existem no módulo — `_CPF_FORMATADO` (`re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")`, exatamente o padrão de CPF_Pontuado do Glossário) e `_ONZE_DIGITOS` (`re.compile(r"(?<!\d)\d{11}(?!\d)")`, o padrão de CPF_Contiguo) — sem criar uma regex nova. A ordem de aplicação é **pontuado antes do contíguo**, a mesma ordem que `mascarar_texto` já usa hoje (`_ONZE_DIGITOS.sub(..., _CPF_FORMATADO.sub(..., texto))`, onde a chamada mais interna, a do padrão pontuado, roda primeiro). Essa ordem não é estritamente necessária para evitar resíduo nestes dois padrões: os dois usam `(?<!\d)`/`(?!\d)` nas bordas, então um CPF_Pontuado (dígitos quebrados em grupos de 3, 3, 3 e 2 por `.`/`-`) nunca forma, por si, uma sequência de 11 dígitos contíguos, e a sobreposição de um CPF_Contiguo com um CPF_Pontuado vizinho sempre falha a verificação de borda de um dos dois padrões (conferido com um teste de propriedade dedicado, comparando as duas ordens em milhares de caminhos gerados). Mesmo assim, o design fixa **pontuado primeiro** por uma única razão: manter a mesma ordem de `mascarar_texto`, para quem lê os dois mascaramentos lado a lado não precisar se perguntar por que a ordem é diferente.

```python
# utils/lgpd.py  (reaproveita _CPF_FORMATADO e _ONZE_DIGITOS, que já existem no módulo)

DOCUMENTO_PROTEGIDO: Final = "[documento-protegido]"
"""Texto que substitui, no caminho de uma requisição, um CPF_Contiguo ou um CPF_Pontuado.

Nome diferente de CPF_PROTEGIDO porque mascarar_caminho não confere o dígito verificador (ao
contrário de mascarar_texto): o objetivo é nunca ecoar um documento de 11 dígitos que chegou num
caminho inválido, mesmo quando essa sequência não é um CPF de fato (ex.: dígitos repetidos)."""


def mascarar_caminho(caminho: str) -> str:
    """Troca todo CPF_Pontuado e toda sequência de exatamente 11 dígitos (CPF_Contiguo) de um
    caminho HTTP por um texto fixo, nessa ordem (pontuado primeiro, igual a mascarar_texto).

    Nenhuma rota do projeto tem hoje um segmento de caminho de 11 dígitos nem no formato
    ``\\d{3}\\.\\d{3}\\.\\d{3}-\\d{2}`` (CNPJ tem 14; cod_processo tem 16; IDs de carga são inteiros
    pequenos), então a troca é segura para toda a API. Evita ecoar um documento (CPF ou não, com
    ou sem pontuação) que chegou num caminho inválido, como
    GET /v1/dashboard/fornecedores/{11 dígitos} ou .../123.456.789-01.
    """
    sem_pontuado = _CPF_FORMATADO.sub(DOCUMENTO_PROTEGIDO, caminho)
    return _ONZE_DIGITOS.sub(DOCUMENTO_PROTEGIDO, sem_pontuado)


# api/esquemas.py
def resposta_problema(
    *,
    status: int,
    title: str,
    detail: str | None = None,
    instance: str | None = None,
    type_uri: str = "about:blank",
    erros: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    problema = ProblemaDetalhe(
        type=type_uri,
        title=title,
        status=status,
        detail=detail,
        instance=None if instance is None else mascarar_caminho(instance),
        erros=erros,
    )
    ...
```

Nenhum `app.exception_handler` de `api/app.py` muda: todos já chamam `resposta_problema(..., instance=str(request.url.path), ...)`, e a máscara passa a valer para eles automaticamente.

### 6. Front-end

```typescript
// lib/api.ts (tipos de lib/api-types.ts, regenerado do OpenAPI)
export type RespostaListaFornecedores = Schemas['RespostaListaFornecedores']
export type ItemFornecedor = Schemas['ItemFornecedor']
export type RespostaDetalheFornecedor = Schemas['RespostaDetalheFornecedor']

export type FiltrosFornecedores = {
  ano_empenho?: number | null
  cod_elemento?: readonly string[]
  apenas_pagos?: boolean
  q?: string
  limite?: number
  deslocamento?: number
}

export async function getFornecedores(filtros: FiltrosFornecedores): Promise<RespostaListaFornecedores>

/** Remove pontuação do CNPJ; rejeita sem chamar a API se não sobrarem 14 dígitos. */
export async function getFornecedor(cnpj: string, opcoes?: OpcoesFornecedor): Promise<RespostaDetalheFornecedor>

// hooks/useCredores.ts (reescrito; nome do arquivo mantido)
export function useCredores(filtros: FiltrosFornecedores): UseApiResult<RespostaListaFornecedores | null>
export function useCredor(cnpj: string | null, ano: number | null, opcoes?: OpcoesPaginacaoEmpenhos): UseApiResult<RespostaDetalheFornecedor | null>
```

- `useCredores` debounca `q` em 300 ms com `useDebounce` (reaproveitado de `hooks/useDebounce.ts`, já existe) antes de repassar ao `useApi`; abaixo de 3 caracteres (ou de 3 dígitos, quando só dígitos/separadores), **não envia `q`** à API, em vez de arriscar um 422 (requisito 14.7) — a tela nunca filtra por um texto curto, só deixa de filtrar.
- `getCredores` e `getFornecedoresDashboard` (stubs) saem de `lib/api.ts`; `buildFornecedores` sai de `lib/mappers.ts`; `DCredor` deixa de ser usado por este hook (outros usos de `DCredor`, se existirem fora desta feature, não são tocados).
- `Fornecedores.tsx` perde `EXPENSE_TAGS`, `ORGAOS_DONUT`, `ORGAOS_BAR`, `CONTRATOS_DATA`, `versionsForSupplier`, o tipo `CredorVersion`, `parseBRL` (local) e o bloco `ProcessSlideOver`/`diffVersion`. Os quatro cartões de panorama passam a ler `totais` da resposta; os gráficos de "Distribuição por Órgão Executante" passam a usar `por_orgao`.

## Data Models

Dinheiro sai como texto com 2 casas (reaproveita `Dinheiro`/`_dinheiro` de `services/dashboard.py`). Todos os DTOs usam `ConfigDict(strict=True, frozen=True, extra="forbid")`.

```python
class TagElemento(BaseModel):
    model_config = _DTO
    cod_elemento: str  # "-1" quando a Linha_Empenho não tem cod_elemento
    desc_elemento: str
    quantidade_empenhos: int


class TotaisLista(BaseModel):
    model_config = _DTO
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    quantidade_empenhos: int
    quantidade_credores: int  # == total da resposta


class ItemFornecedor(BaseModel):
    model_config = _DTO
    cnpj: str | None  # None só no Grupo_Pessoa_Fisica
    nome: str
    pessoa_fisica: bool
    folha_pagamento: bool
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    quantidade_empenhos: int
    orgao_principal: str | None
    quantidade_orgaos: int
    politica_principal: str | None
    projeto_atividade_principal: str | None
    objeto_principal: str | None


class RespostaListaFornecedores(BaseModel):
    model_config = _DTO
    itens: list[ItemFornecedor]
    total: int
    limite: int
    deslocamento: int
    tags: list[TagElemento]
    totais: TotaisLista
    anos_disponiveis: list[int]  # decrescente, independe dos filtros
    catalogo: CatalogoInfo  # reaproveitado de dashboard_processos, idêntico ao de /processos


class CabecalhoFornecedor(BaseModel):
    model_config = _DTO
    cnpj: str
    nome: str
    folha_pagamento: bool
    ano_empenho: int | None


class ResumoFornecedor(BaseModel):
    model_config = _DTO
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    quantidade_empenhos: int


class OrgaoFornecedor(BaseModel):
    model_config = _DTO
    cod_orgao: str | None
    desc_orgao: str  # "Órgão não informado" quando cod_orgao é nulo
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    quantidade_empenhos: int


class EmpenhoFornecedor(BaseModel):
    model_config = _DTO
    ano_empenho: int
    cod_empenho: int
    data_emissao: date | None
    cod_processo: str
    desc_orgao: str | None
    cod_elemento: str | None
    desc_elemento: str | None
    cod_projeto_atividade: str | None
    desc_projeto_atividade: str | None
    objeto: str | None
    empenhado: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro


class PaginaEmpenhosFornecedor(BaseModel):
    model_config = _DTO
    itens: list[EmpenhoFornecedor]
    total: int  # == resumo.quantidade_empenhos
    limite: int
    deslocamento: int


class ContratoFornecedor(BaseModel):
    model_config = _DTO
    nk_contrato: str
    numero_original_contrato: str | None
    ano_contrato: int | None
    cod_processo: str | None
    desc_orgao: str | None = Field(description="Mascarado por mascarar_texto.")
    objeto: str | None = Field(description="Sem máscara, igual à etapa 6 (ver Security).")
    data_assinatura: date | None
    data_inicio_vigencia: date | None
    data_fim_vigencia: date | None
    valor_atual: Dinheiro | None
    valor_suspeito: bool
    situacao_vigencia: SituacaoVigencia
    dias_restantes: int | None


class SecaoContratosFornecedor(
    SecaoBase
):  # disponivel, motivo_indisponivel, total, truncado (de SecaoBase)
    data_referencia: date
    quantidade_suspeitos: int
    itens: list[ContratoFornecedor]


class RespostaDetalheFornecedor(BaseModel):
    model_config = _DTO
    cabecalho: CabecalhoFornecedor
    resumo: ResumoFornecedor
    por_orgao: list[OrgaoFornecedor]
    contratos: SecaoContratosFornecedor
    empenhos: PaginaEmpenhosFornecedor
    catalogo: CatalogoInfo
```

### Agregador interno (não sai pela API)

```python
@dataclass
class _AgregadorFornecedor:
    quantidade: int = 0
    liquido: Decimal = ZERO
    liquidado: Decimal = ZERO
    pago: Decimal = ZERO
    por_nome: dict[str, Decimal] = field(
        default_factory=dict
    )  # soma de liquido por credor_exibicao
    orgaos: set[str | None] = field(default_factory=set)  # chaves distintas de órgão
    linha_principal: LinhaEmpenho | None = None  # maior liquido individual, tie-break fixo
```

## Correctness Properties

*Uma propriedade vale para todas as execuções válidas do sistema; é a ponte entre os requisitos e os testes automatizados.*

### Property 1: Agrupamento por credor e grupo de pessoa física

Para qualquer conjunto de `Linha_Empenho` do Recorte, o número de `Item_Fornecedor` com `cnpj` não nulo é igual ao número de valores distintos de `cnpj_credor` com exatamente 14 dígitos numéricos; toda linha com `cnpj_credor` nulo, vazio ou com um número de dígitos diferente de 14 entra no único `Item_Fornecedor` com `cnpj = null`, `nome = "Pessoa física (CPF protegido)"` e `pessoa_fisica = true`; esse item só aparece em `itens` quando existe ao menos uma dessas linhas no Recorte.

**Validates: Requirements 1.2, 3.1, 3.2, 3.3, 3.4, 3.6**

### Property 2: Conservação de valores da lista

Para qualquer Recorte e qualquer filtro de `apenas_pagos`/`q` aplicado sobre os `Item_Fornecedor` resultantes (Lista_Filtrada), a soma de `empenhado`, `liquidado` e `pago` de todos os itens da Lista_Filtrada inteira (sem paginação) é igual à soma das Regras_Dinheiro sobre exatamente as `Linha_Empenho` que formaram esses itens; `totais.quantidade_empenhos` é igual à soma de `quantidade_empenhos` dos itens; `totais.quantidade_credores` é sempre igual a `total`. Sem nenhum filtro, essa soma é igual à soma das Regras_Dinheiro sobre o Cache_Empenhos inteiro.

**Validates: Requirements 1.3, 1.4, 2.4, 2.5, 4.7, 6.7, 6.8**

### Property 3: Nome do fornecedor por agregação de texto

Para qualquer `Item_Fornecedor` identificado por CNPJ cujas `Linha_Empenho` tenham dois ou mais valores distintos de `credor_exibicao`, o `nome` devolvido é o texto com a maior soma de empenhado líquido entre eles; em caso de empate, é o texto lexicograficamente menor.

**Validates: Requirements 1.5**

### Property 4: Campos "_principal" de uma única linha

Para qualquer `Item_Fornecedor`, `orgao_principal`, `politica_principal`, `projeto_atividade_principal` e `objeto_principal` vêm todos da mesma `Linha_Empenho`: a de maior empenhado líquido entre as linhas do item, com empate resolvido por uma ordem fixa de campos (`cod_orgao`, `cod_projeto_atividade`, `cod_elemento`, `objeto`, `ano_empenho`, `cod_empenho`, nessa ordem, nulos por último). `quantidade_orgaos` é igual ao número de chaves de órgão distintas (`cod_orgao`, ou `desc_orgao` quando o código é nulo) entre as linhas do item.

**Validates: Requirements 1.6**

### Property 5: Ordenação determinística da lista

Para qualquer Lista_Filtrada, a sequência de `itens` (antes da paginação) é não-crescente em `empenhado`; em empate, é não-decrescente no `nome` normalizado (minúsculas, sem acento); em novo empate, é não-decrescente no `cnpj` (com `null` tratado de forma consistente, já que o Grupo_Pessoa_Fisica participa da mesma ordenação).

**Validates: Requirements 1.7**

### Property 6: Paginação da lista

Para qualquer `limite` entre 1 e 100 e `deslocamento` maior ou igual a 0, `itens` é exatamente a fatia `[deslocamento : deslocamento + limite]` da Lista_Filtrada ordenada, com `len(itens) ≤ limite`; `total` é o tamanho da Lista_Filtrada inteira, independente de `limite` e `deslocamento`; quando `deslocamento ≥ total`, a resposta é 200 com `itens` vazio e `total` correto.

**Validates: Requirements 1.8, 1.9, 1.10, 1.11**

### Property 7: Dinheiro como texto

Para qualquer resposta das duas rotas (lista e detalhe) gerada a partir de valores monetários arbitrários (incluindo nulos e zero), todo campo cujo nome está na lista de campos monetários do DTO casa com `^-?\d+\.\d{2}$` e nunca é serializado como número JSON.

**Validates: Requirements 2.6**

### Property 8: Erro de carga ou de seção nunca vaza a causa

Para qualquer exceção levantada pelo repositório na carga do Cache_Empenhos (lista ou detalhe) ou na consulta de contratos do detalhe, a resposta correspondente (503 no primeiro caso; 200 com `contratos.disponivel = false` no segundo) tem um texto fixo em `detail`/`motivo_indisponivel`, que nunca contém a mensagem da exceção original nem trecho de SQL.

**Validates: Requirements 2.7, 2.8, 10.15**

### Property 9: Combinação de filtros por interseção

Para quaisquer valores de `ano_empenho`, `cod_elemento`, `apenas_pagos` e `q`, o conjunto de `Item_Fornecedor` da Lista_Filtrada com todos os filtros aplicados juntos é igual à interseção dos conjuntos obtidos aplicando cada filtro separadamente sobre o mesmo Recorte_Ano base.

**Validates: Requirements 4.2, 4.3, 4.4, 4.5, 4.6, 5.7**

### Property 10: Parâmetro desconhecido, repetido ou fora do domínio

Para qualquer nome de parâmetro de consulta fora da lista permitida de cada rota, ou repetição de um parâmetro de valor único (qualquer um, exceto `cod_elemento`), a resposta é 422 Problema_HTTP. Para `limite` fora de 1–100, `deslocamento` negativo, `ano_empenho` fora de 2000–2100 ou `apenas_pagos` não booleano, a resposta também é 422.

**Validates: Requirements 4.8, 4.9, 4.10, 8.7**

### Property 11: Classificação da busca

Para qualquer `q` cujos caracteres sejam só dígitos, pontos, hifens, barras e espaços, a busca é tratada como CNPJ (compara dígitos); para qualquer outro `q`, é tratada como nome (compara por `normalizar_busca` dos dois lados), aplicada também ao `nome` fixo do Grupo_Pessoa_Fisica.

**Validates: Requirements 5.1, 5.2, 5.6**

### Property 12: Busca por documento de 11 ou mais de 14 dígitos nunca casa

Para qualquer `q` cuja sequência de dígitos (ignorando pontuação) tenha exatamente 11 dígitos, ou mais de 14, a resposta da lista é 200 com `itens` vazio e `total = 0`, para qualquer catálogo e quaisquer outros filtros.

**Validates: Requirements 5.3**

### Property 13: Busca curta não aciona o Cache_Empenhos

Para qualquer `q` que resulte em menos de 3 dígitos (busca por documento) ou menos de 3 caracteres depois de `normalizar_busca` (busca por nome), a resposta da lista é 422 Problema_HTTP e o repositório de linhas (`empenhos_para_catalogo`) não é chamado nenhuma vez.

**Validates: Requirements 5.4**

### Property 14: Tags cobrem o Recorte_Ano e independem dos demais filtros

Para qualquer Recorte_Ano, a soma de `quantidade_empenhos` de todas as `Tag_Elemento` é igual ao número de `Linha_Empenho` do Recorte_Ano; toda linha com `cod_elemento` nulo é contada na tag `"-1"`; as tags estão ordenadas por `quantidade_empenhos` decrescente e, em empate, por `cod_elemento` crescente; `desc_elemento` de cada tag é o texto mais frequente daquele `cod_elemento`, com empate pelo menor texto; e `tags` é idêntico para quaisquer valores de `cod_elemento`, `apenas_pagos` e `q` (variando só com `ano_empenho`).

**Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5**

### Property 15: `anos_disponiveis` independe dos filtros

Para quaisquer valores de `ano_empenho`, `cod_elemento`, `apenas_pagos` e `q`, `anos_disponiveis` é igual ao conjunto de `ano_empenho` distintos de todo o Cache_Empenhos, em ordem decrescente.

**Validates: Requirements 6.6**

### Property 16: Selo da folha de pagamento

Para qualquer `Item_Fornecedor` ou `CabecalhoFornecedor`, `folha_pagamento` é verdadeiro se e somente se `cnpj = "00000000999962"` ou o `nome`, depois de `normalizar_busca`, começa com `"folha de pagamento"`; para os demais, é falso; em nenhum caso o selo altera `empenhado`, `liquidado`, `pago`, a ordem ou as contagens.

**Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5**

### Property 17: Ausência de CPF nas respostas, com a exceção documentada do objeto de contrato

Para qualquer `Linha_Empenho` cujo `credor_exibicao` (já mascarado na construção do Cache_Empenhos) contenha um CPF válido, nenhuma string das duas respostas de Fornecedores contém esse CPF; o mesmo vale para `desc_orgao` de contrato (mascarado por `mascarar_texto`). Para qualquer `objeto` de contrato contendo os mesmos dígitos, o campo sai idêntico ao valor de `vw_contrato_atual`, sem máscara — a mesma exceção documentada para Processo SEI, porque o campo também traz Renavam e números de processo que passam na conta do CPF.

**Validates: Requirements 11.7, 11.8**

### Property 18: Instância do erro nunca ecoa um documento de 11 dígitos, contíguo ou pontuado

Para qualquer caminho HTTP que contenha um CPF_Contiguo (sequência de exatamente 11 dígitos, seja ou não um CPF com dígito verificador válido) ou um CPF_Pontuado (`\d{3}\.\d{3}\.\d{3}-\d{2}`, com ou sem dígito verificador válido), o campo `instance` de qualquer resposta `Problema_HTTP` da API não contém esse documento, em nenhuma das duas formas; em particular, para qualquer CPF_Contiguo ou CPF_Pontuado usado como `{cnpj}` em `GET /v1/dashboard/fornecedores/{cnpj}`, o corpo inteiro da resposta 422 (serializado) não contém esse documento em `title`, `detail`, `instance` nem `erros`, e o Cache_Empenhos não é carregado.

**Validates: Requirements 8.3, 8.4, 8.5, 8.12, 12.5**

### Property 19: Validação e existência do CNPJ no caminho do detalhe

Para qualquer string de um único segmento de caminho (sem `/`) que não corresponda a `^[0-9]{14}$` (incluindo CPF_Contiguo, CPF_Pontuado, documento com pontuação sem barra ou com letras), `GET /v1/dashboard/fornecedores/{cnpj}` responde 422; para qualquer CNPJ de 14 dígitos numéricos que não aparece em nenhuma `Linha_Empenho` do Cache_Empenhos, a mesma rota responde 404. Para qualquer string que contenha `/` no lugar de `{cnpj}` (como o CNPJ pontuado com barra, `12.345.678/0001-95`), a requisição não casa com a rota de um único segmento e a API responde 404 como Problema_HTTP, e não 422, sem CPF_Contiguo nem CPF_Pontuado no corpo serializado (ver a nota correspondente em Overview).

**Validates: Requirements 8.2, 8.4, 8.6, 12.6**

### Property 20: Consistência entre a lista e o detalhe

Para qualquer catálogo, `cnpj` e `ano_empenho` (presente ou ausente), `resumo.empenhado`, `resumo.liquidado`, `resumo.pago` e `resumo.quantidade_empenhos` do detalhe são iguais aos mesmos campos do `Item_Fornecedor` desse `cnpj` na lista chamada com o mesmo `ano_empenho` e sem `cod_elemento` nem `apenas_pagos`.

**Validates: Requirements 8.9, 8.10, 8.11**

### Property 21: Conservação por órgão no detalhe

Para qualquer conjunto de `Linha_Empenho` de um CNPJ no Recorte_Ano, a soma de `empenhado`, `liquidado`, `pago` e `quantidade_empenhos` dos elementos de `por_orgao` é igual aos mesmos campos de `resumo`; os elementos estão ordenados por `empenhado` decrescente e, em empate, por `cod_orgao` crescente; linhas sem `cod_orgao` caem num único elemento com `desc_orgao = "Órgão não informado"`.

**Validates: Requirements 9.1, 9.2, 9.3, 9.4**

### Property 22: Empenhos do fornecedor: total, ordenação e paginação

Para qualquer CNPJ e ano, `empenhos.total` é igual a `resumo.quantidade_empenhos`; os itens (antes da paginação) estão ordenados por `data_emissao` decrescente (nulas por último) e, em empate, por `ano_empenho` e `cod_empenho` decrescentes; para qualquer `limite_empenhos` (1–500) e `deslocamento_empenhos` (≥0) válidos, `len(itens) ≤ limite_empenhos` e os itens são exatamente a fatia correspondente da sequência ordenada.

**Validates: Requirements 9.5, 9.6, 9.7, 9.8, 9.9**

### Property 23: Valor e suspeição de contrato

Para quaisquer `valor_principal`, `valor_aditamentos`, `valor_reajustes` e `valor_anulacao` (incluindo nulos), `valor_atual` é igual à soma com nulos tratados como zero (`principal + aditamentos + reajustes - anulacao`); `valor_suspeito` é verdadeiro se e somente se `valor_atual` é maior que `LIMITE_VALOR_CONTRATO_PLAUSIVEL`; `quantidade_suspeitos` é igual ao número de contratos com `valor_suspeito = true`; o campo `status` de `vw_contrato_atual` nunca influencia o resultado.

**Validates: Requirements 10.4, 10.5, 10.13**

### Property 24: Situação de vigência e dias restantes

Para quaisquer `data_fim_vigencia` e `data_referencia`: se `data_fim_vigencia` é nula, `situacao_vigencia = "sem_data"` e `dias_restantes` é nulo; se `data_fim_vigencia ≥ data_referencia`, `situacao_vigencia = "vigente"`; senão, `situacao_vigencia = "encerrado"`; em ambos os casos com data, `dias_restantes` é igual ao número de dias entre `data_referencia` e `data_fim_vigencia` (negativo quando encerrado). `data_referencia` devolvida na seção é sempre a data corrente no fuso configurado (`America/Sao_Paulo` por padrão).

**Validates: Requirements 10.6, 10.7, 10.8, 10.9, 10.10**

### Property 25: Ordenação, teto e campos sensíveis dos contratos

Para qualquer conjunto de contratos de um CNPJ, a `Secao_Contratos` está ordenada por `data_fim_vigencia` decrescente (nulas por último) e, em empate, por `nk_contrato` crescente; contém no máximo `LIMITE_CONTRATOS_FORNECEDOR` itens, com `truncado = true` se e somente se `total` excede esse número; e, para qualquer contrato de origem (mesmo contendo `cnpjs_credores` ou `credores_pessoa_juridica` preenchidos), a resposta serializada nunca contém essas duas chaves.

**Validates: Requirements 10.1, 10.3, 10.11, 10.12, 10.14**

### Property 26: SQL só sobre `api_smdhc`, parametrizado e sem junção indevida

Para quaisquer argumentos válidos, o SQL compilado de `consulta_contratos_por_cnpj` referencia só `vw_contrato_atual`, recebe `cnpj` e `limite` como parâmetros (nunca concatenados no texto) e não contém `JOIN` com `vw_empenho_atual` nem referência a `dw_smdhc`.

**Validates: Requirements 10.1, 11.4, 12.15**

### Property 27: Conservação por página

Para qualquer catálogo gerado e quaisquer sequências de `limite`/`deslocamento` que percorram a Lista_Filtrada inteira (lista) ou os `empenhos` de um fornecedor (detalhe) do começo ao fim sem lacuna nem sobreposição, a soma de `empenhado`, `liquidado` e `pago` de todos os itens de todas as páginas é igual a `Totais_Lista` (ou a `resumo`, no detalhe) e à soma das Regras_Dinheiro sobre o Recorte correspondente.

**Validates: Requirements 12.16**

### Property 28: Uma única carga do Cache_Empenhos para as duas telas

Com `N ≥ 1` chamadas concorrentes às rotas de fornecedores e de processos e o Cache_Empenhos frio, `empenhos_para_catalogo` é chamado exatamente uma vez; com o snapshot vigente, nenhuma chamada adicional ocorre, independente de qual das duas telas dispara a primeira requisição.

**Validates: Requirements 2.1, 2.2, 2.3**

## Error Handling

| Situação | Condição | Resposta | Recuperação |
|---|---|---|---|
| `q` curta | <3 dígitos ou <3 caracteres normalizados | 422, sem tocar o Cache_Empenhos | O front não envia `q`; usuário digita mais |
| `q` de 11 ou >14 dígitos | Documento fora do intervalo de CNPJ | 200, `itens` vazio, `total=0` | Nenhuma: resultado deliberadamente vazio |
| `q` >100 caracteres | `Query(max_length=100)` | 422 | Front limita o campo de busca |
| Parâmetro desconhecido/repetido | Fora da lista, ou repetição indevida | 422 (`_conferir_parametros`) | Corrigir a chamada |
| `limite`/`deslocamento`/`ano_empenho`/`apenas_pagos` inválidos | Fora do domínio | 422 | Corrigir a chamada |
| `cnpj` do caminho fora de `^[0-9]{14}$`, em um único segmento | Inclusive CPF_Contiguo (11 dígitos), CPF_Pontuado, pontuação sem barra e letras | 422, **sem o documento em nenhum campo**, sem tocar o cache | Enviar só os 14 dígitos |
| `cnpj` do caminho contém `/` (ex.: CNPJ pontuado com barra, `12.345.678/0001-95`) | A requisição vira dois segmentos; nenhuma rota casa | 404 do Starlette, via `resposta_problema` (mesma máscara de `instance`) | Enviar o CNPJ sem pontuação, num único segmento |
| `cnpj` de 14 dígitos ausente do catálogo | Não existe em nenhuma `Linha_Empenho` | 404 `Fornecedor não encontrado` | A tela mostra "Fornecedor não encontrado" |
| Outro parâmetro no detalhe | Fora de `ano_empenho`/`limite_empenhos`/`deslocamento_empenhos` | 422 | Corrigir a chamada |
| CNPJ existe mas sem linha no ano | `ano_empenho` sem empenho desse CNPJ | 200, `resumo` zerado, `por_orgao`/`empenhos` vazios | A tela mostra os totais zerados |
| Carga inicial do catálogo falha | Banco fora ou `statement_timeout` sem snapshot | 503 (já existe, reaproveitado) | Nada é guardado; a próxima chamada tenta de novo |
| Consulta de contratos falha | Timeout ou erro em `vw_contrato_atual` | 200, `contratos.disponivel=false`, texto fixo | O front mostra "Seção indisponível"; resto da tela normal |
| Sem credencial de leitura | Repositórios ausentes | 503 (já existe) | Configurar `SMDHC_DB_LEITURA_*` |

## Testing Strategy

### Testes unitários (`tests/contrato/test_dashboard_fornecedores*.py`, no estilo de `test_dashboard_processos*.py`)

- **Rotas:** só `GET`, dependem de `obter_operador`; OpenAPI documenta 404 (detalhe), 422 e 503 como `application/problem+json`; `tests/contrato/test_api.py:192` não é tocado.
- **422 estruturais:** parâmetro desconhecido, parâmetro repetido fora de `cod_elemento`, `limite`/`deslocamento`/`ano_empenho`/`apenas_pagos` inválidos, `q` curta e `q` longa.
- **O risco de LGPD (foco principal da feature):** para um CPF_Contiguo usado como `{cnpj}` — inclusive dígitos repetidos sem dígito verificador de CPF válido, para não depender de `cpf_valido` — e para um CPF_Pontuado usado como `{cnpj}` (por exemplo `/v1/dashboard/fornecedores/123.456.789-01`), a resposta 422 inteira (serializada) não contém esse documento em nenhum campo (`title`, `detail`, `instance`, `erros`), e o fake de `RepositorioProcessos.empenhos_para_catalogo` não é chamado. Reaproveita a técnica de `test_dashboard_processos_rotas.py` (fake com contador de chamadas); cobre as duas formas no mesmo teste parametrizado, não só a contígua.
- **Travas de inventário (requisito 12.17):** `test_dashboard_processos_rotas.py::test_todas_as_consultas_do_repositorio_estao_cobertas_pela_verificacao` ganha `consulta_contratos_por_cnpj` na união de consultas cobertas; `test_dashboard.py::test_rotas_do_dashboard_sao_so_get_e_dependem_de_obter_operador` ganha as duas rotas novas em `_ROTAS`. As duas alterações acompanham, no mesmo commit, a criação da função e das rotas (ver "Travas de inventário" em Components and Interfaces).
- **Contrato OpenAPI do front (requisito 11.10):** `front-end-next/schema.openapi.json` é regenerado com o comando documentado em `front-end-next/README.md` — `.venv/bin/python -c "import json; from smdhc_etl.api.app import create_app; print(json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True))" > front-end-next/schema.openapi.json` — ou, com a API no ar, `curl -s http://127.0.0.1:8000/openapi.json -o schema.openapi.json` seguido da mesma reserialização com `sort_keys=True` (conferido: o comando 1 reproduz byte a byte o arquivo já versionado antes desta feature). `test_dashboard_fornecedores_openapi.py` compara `front-end-next/schema.openapi.json` com `create_app(contexto=...).openapi()` serializando os dois lados com `json.dumps(..., sort_keys=True)` antes de comparar as strings, para a comparação não depender da ordem de iteração do dicionário Python.
- **CNPJ no caminho do detalhe (requisito 12.6):** CNPJ de 14 dígitos ausente do cache: 404; documento com pontuação sem barra (por exemplo `12.345.678-0001-95`) ou com letras: 422; CNPJ pontuado com barra (`12.345.678/0001-95`): 404 como Problema_HTTP (`application/problem+json`), com o `instance` passando por `mascarar_caminho` e sem eco de CPF_Contiguo nem de CPF_Pontuado; falha de carga: 503 sem vazar a causa.
- **Grupo_Pessoa_Fisica:** `cnpj_credor` nulo, vazio, com 11 e com 15 dígitos; inclusão das linhas de `linhas_sem_processo` do catálogo (o processo sentinela `000000000000`).
- **Selo da folha:** por CNPJ e por nome (com variação de maiúsculas/acento); confirmação de que valores, ordem e totais não mudam com o selo.
- **MEI sem CPF no nome:** nome com CPF embutido chega sem os 11 dígitos nas duas rotas (reaproveita a mesma técnica de geração de CPF válido de `test_processos_catalogo_propriedades.py`).
- **Busca:** por nome (com acento/maiúsculas), por CNPJ (com e sem pontuação), `q` de 11 dígitos devolvendo lista vazia, `q` de 10 ou 15 dígitos não devolvendo vazio automaticamente (só exatamente 11 ou mais de 14).
- **Tags e anos:** soma de `quantidade_empenhos` das tags igual ao tamanho do Recorte_Ano; `anos_disponiveis` igual para qualquer combinação de filtros.
- **Combinação de filtros:** `ano_empenho`, `cod_elemento` repetido, `apenas_pagos` e `q` juntos.
- **Contratos:** `situacao_vigencia`, `dias_restantes`, `valor_atual`, `valor_suspeito`, teto de contratos e seção indisponível, com `relogio_data` fixo e repositório falso (reaproveita o padrão de `_RepositorioProcessosFalso`).
- **Carga compartilhada:** a rota de processos e as rotas de fornecedores, chamadas concorrentemente (com `threading.Barrier`, no padrão dos testes de `CacheTtl` da etapa 6), disparam `empenhos_para_catalogo` exatamente uma vez.
- **SQL:** `consulta_contratos_por_cnpj` compilado só referencia `api_smdhc.vw_contrato_atual`, usa parâmetro para `cnpj` e `limite`, e não tem `JOIN`.
- **Arquitetura (`tests/arquitetura/test_camadas.py`):** `smdhc_etl.services.dashboard_fornecedores` entra em `PROIBICOES`, na mesma alteração do `pyproject.toml`.

### Testes baseados em propriedades (Hypothesis)

- Properties 1, 2, 5, 6, 9, 14, 27 e 28 com estratégias de `LinhaEmpenho` geradas (cnpjs de 14 dígitos, nulos, tamanhos variados; `Decimal` de 2 casas com nulos nas colunas opcionais; `cod_elemento` nulo e `"-1"`).
- Properties 3 e 4 com múltiplas `LinhaEmpenho` por CNPJ, variando `credor_exibicao`, `cod_orgao`, `objeto` e o empenhado líquido de cada uma, para conferir o critério de escolha e o tie-break.
- Property 11 e 12 com estratégias de texto puramente numérico (com pontuação) versus texto com letras, e de comprimentos de dígitos ao redor de 11 e 14.
- Property 17 com nomes de credor contendo CPF válido (reaproveita a estratégia `cpfs_st`/`textos_com_cpf_st` de `test_processos_catalogo_propriedades.py`) e com "Renavam" em `objeto` de contrato.
- Property 18 com qualquer sequência de 11 dígitos, contígua ou no formato pontuado `\d{3}\.\d{3}\.\d{3}-\d{2}` (sem exigir dígito verificador válido em nenhuma das duas formas) usada no caminho.
- Property 23 e 24 com `Decimal`/datas geradas livremente (incluindo `data_fim_vigencia` igual à `data_referencia`, no limite entre vigente e encerrado).
- Mínimo de 100 iterações por propriedade, como já configurado no repositório (`.hypothesis/`).

### Verificação com o banco real (fora da suíte, só leitura, parte do Teste_Manual)

- `ano_empenho=2026`: `limite=20`, 20 tags, Grupo_Pessoa_Fisica com 364 empenhos e cerca de R$ 2,5 mi.
- Sem `ano_empenho`: `totais.quantidade_empenhos = 44083`, `totais.quantidade_credores = 1832`, GRANTERRA primeiro (~R$ 491 mi), Folha_Executivo segunda (~R$ 175,4 mi, `folha_pagamento=true`).
- `Script_Varredura` sobre as respostas das duas rotas, para cada ano de `anos_disponiveis` e para "Todos os anos": 0 ocorrências de CPF válido nos nomes e textos do Cache_Empenhos (o `objeto` de contrato fica fora da varredura, mesma exceção documentada do Processo SEI).
- Busca por nome com cache aquecido: abaixo de 1 s, 20 repetições.
- Um CPF_Contiguo e um CPF_Pontuado fictícios no caminho da Rota_Detalhe_Fornecedor (`/api/smdhc/v1/dashboard/fornecedores/{CPF_Contiguo}` e `.../{CPF_Pontuado}`), respondendo 422 `application/problem+json` sem eco do documento em nenhuma forma (requisito 20.6).

### Execução do Teste_Manual (requisitos 20.12, 20.13, 20.14)

- **Subida dos processos (20.13):** API com `.venv/bin/smdhc-etl api servir`, em `127.0.0.1:8000`; Next, em `front-end-next/`, com `npm run build && npm run start -- -p 3000` (modo de produção; o script `start` do `package.json` já fixa `-H 127.0.0.1`, então o Next escuta em `127.0.0.1:3000`). **Não** usar `npm run dev`: nesta instância EC2 o modo de desenvolvimento do Next trava e corrompe o diretório `.next`, como já registrado na definição de Teste_Manual do Glossário.
- **Acesso ao banco real (20.14):** só leitura, e só por três canais, com a autorização do usuário — chamadas `curl` às rotas da API (não ao banco diretamente), a execução do `Script_Varredura` (gravado em `/tmp`, fora do Projeto) e medições de tempo (a busca por nome em menos de 1 s do requisito 20.11). Nenhum outro acesso ao banco é feito durante o Teste_Manual.
- **Conferência visual (20.8, 20.9):** a verificação na tela `/fornecedores` exige uma pessoa com navegador. Quando o Executor é um agente, ele executa só a parte por `curl`, Script_Varredura e medições de tempo, e deixa a conferência visual registrada como pendente para o usuário, sem marcá-la como feita.
- **Encerramento (20.12):** ao final da conferência, o Executor encerra só os processos por ele iniciados que escutam nas portas 8000 e 3000 (por exemplo, pelo PID devolvido ao iniciar cada processo, ou localizando o PID com `lsof -i :8000`/`lsof -i :3000` antes de encerrar), de modo que nenhum processo continue escutando nessas portas depois do Teste_Manual — para o usuário abrir o navegador na conferência visual sem conflito de porta.

### Front-end

Sem executor de testes no front (`package.json` sem `"test"`). Verificação: `npx tsc --noEmit`, `npm run build`, `npm run lint` sem erro novo nos arquivos alterados, e o Teste_Manual (requisitos 15 a 19): troca de ano, tags, "apenas pagos", busca por nome/CNPJ/11 dígitos, paginação, seleção/isolamento, detalhe com gráficos/contratos/empenhos, cartão de histórico indisponível e cartão de pessoa física sem botões — tudo com a rede inspecionada para confirmar que os valores da tela batem com a resposta da API.

## Performance Considerations

- **Agregação por credor:** recomputada a cada chamada, em memória, sobre as `LinhaEmpenho` já carregadas pelo cache da etapa 6. Medição local (dados sintéticos, 44.083 linhas, 1.831 CNPJs): 0,11–0,19 s para a agregação completa (somas + nome principal + linha principal + conjunto de órgãos), 0,03 s só para as tags. Bem dentro do requisito de <1 s (1.12), mesmo somando o tempo de HTTP/proxy do Next.
- **Sem cache adicional:** como o custo de recomputar é pequeno e o cache da etapa 6 já evita a consulta de 7 s a `vw_empenho_atual`, não há TTL nem invalidação específicos desta feature para gerenciar — menos estado, menos uma fonte de inconsistência entre lista e detalhe.
- **Contratos do detalhe:** uma única consulta a `vw_contrato_atual` (4.964 linhas), filtrada por `cnpjs_credores`, sem o `JOIN` que estourava o `statement_timeout` na etapa 6. Sem medição formal nesta etapa; se o tempo observado no Teste_Manual for alto, a mitigação natural é um `CacheLruTtl` por CNPJ, no mesmo padrão da etapa 6 (não implementado agora, por simplicidade, dado o tamanho pequeno da view).
- **Memória:** nenhuma estrutura nova de grande porte; a agregação por requisição é descartada ao final (não é guardada entre chamadas).

## Security Considerations

- **LGPD, foco desta feature:** a máscara de `credor_exibicao` e dos textos de `desc_*` já roda uma vez na construção do `CatalogoProcessos` (etapa 6, reaproveitada sem alteração). O `objeto` de contrato continua sem máscara, pela mesma exceção documentada no design de Processo SEI (Renavam e número de processo de 11 dígitos dariam falso positivo). `desc_orgao` de contrato passa por `mascarar_texto`, igual às demais colunas de texto desta feature.
- **Risco corrigido (central ao design):** `instance` de qualquer `Problema_HTTP` nunca ecoa um CPF_Contiguo (sequência de exatamente 11 dígitos) nem um CPF_Pontuado (`\d{3}\.\d{3}\.\d{3}-\d{2}`) do caminho da requisição, pela função `mascarar_caminho` aplicada dentro de `resposta_problema`. A correção é válida para toda a API, não só para a rota de fornecedores, e independe de o valor ser ou não um CPF com dígito verificador correto.
- **Nota operacional (fora do escopo de código):** o log de acesso do `uvicorn` continua gravando o caminho completo da requisição, inclusive os 11 dígitos de um `{cnpj}` inválido. Mudar isso é uma decisão de operação de logs (formato do log de acesso, ou desligá-lo), não uma mudança nas rotas ou nos DTOs desta feature; fica registrado aqui para quem administra o ambiente decidir separadamente.
- **CNPJ na consulta de contratos:** `cnpj` entra como parâmetro do SQLAlchemy (`compilar`), nunca concatenado no texto do SQL; a comparação usa `= ANY(string_to_array(...))`, que compara o CNPJ inteiro contra cada elemento da lista separada por `"; "` (não um `LIKE` por substring, que poderia casar por acidente com outro CNPJ que contivesse o primeiro como substring).
- **Campos nunca lidos:** `cnpjs_credores` e `credores_pessoa_juridica` não entram no `SELECT` de `consulta_contratos_por_cnpj` (só no `WHERE`), então nunca chegam a existir num dicionário de linha e não podem ser serializados por engano.
- **Somente leitura:** as duas rotas são `GET`, dependem de `obter_operador`, e usam o mesmo pool de leitura das etapas 5 e 6; nenhuma rota escreve em `dw_smdhc` nem em `api_smdhc`.

## Arquivos criados e alterados

| Arquivo | Mudança |
|---|---|
| `src/smdhc_etl/services/dashboard_fornecedores.py` | Novo: DTOs e funções puras |
| `src/smdhc_etl/services/dashboard.py` | `ConsultaFornecedores`, `ConsultaDetalheFornecedor`, `ErroFornecedorNaoEncontrado`, métodos `listar_fornecedores`/`obter_fornecedor`, novos parâmetros do construtor (`repositorio_fornecedores`, `fuso`, `relogio_data`) |
| `src/smdhc_etl/db/repositorios/dashboard.py` | Protocol `RepositorioFornecedores`, `RepositorioFornecedoresPsycopg`, `consulta_contratos_por_cnpj` |
| `src/smdhc_etl/api/rotas/dashboard.py` | Duas rotas novas (`/fornecedores`, `/fornecedores/{cnpj}`) |
| `src/smdhc_etl/api/app.py` | Handler novo para `ErroFornecedorNaoEncontrado` → 404 |
| `src/smdhc_etl/api/esquemas.py` | `resposta_problema` aplica `mascarar_caminho` a `instance` |
| `src/smdhc_etl/utils/lgpd.py` | `mascarar_caminho` (correção de LGPD central) |
| `src/smdhc_etl/bootstrap.py` | Liga `RepositorioFornecedoresPsycopg` e `fuso=config.fuso` ao `ServicoDashboardPadrao` |
| `pyproject.toml` | Acrescenta `smdhc_etl.services.dashboard_fornecedores` a `source_modules` do contrato "caminho de leitura sem schema_dw" |
| `tests/arquitetura/test_camadas.py` | Acrescenta o mesmo módulo ao conjunto de `PROIBICOES` da regra do `schema_dw` |
| `tests/contrato/test_dashboard_fornecedores*.py` | Novos (ver Testing Strategy) |
| `tests/contrato/test_dashboard_processos_rotas.py` | Acrescenta `consulta_contratos_por_cnpj` à união de consultas cobertas por `test_todas_as_consultas_do_repositorio_estao_cobertas_pela_verificacao` (requisito 12.17) |
| `tests/contrato/test_dashboard.py` | Acrescenta `/v1/dashboard/fornecedores` e `/v1/dashboard/fornecedores/{cnpj}` a `_ROTAS` (requisito 12.17) |
| `front-end-next/` (`features/Fornecedores.tsx`, `lib/api.ts`, `lib/api-types.ts`, `lib/mappers.ts`, `hooks/useCredores.ts`, `schema.openapi.json`) | Tela, cliente, tipos e hooks; remoção dos dados fixos e dos stubs |

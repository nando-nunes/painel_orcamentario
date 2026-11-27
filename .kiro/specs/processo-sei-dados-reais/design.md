# Documento de Design: Processo SEI com dados reais

## Overview

A tela **Processo SEI** (`front-end-next/features/ProcessoSei.tsx`, rota `/sei`) hoje mostra dados fixos: três notas de empenho escritas no código, sete cartões financeiros com valores inventados e a frase "896 processos catalogados". Esta feature liga a tela à API Python (`/v1/dashboard/*`) e a deixa com dados reais de `api_smdhc`.

O back-end ganha dois endpoints somente leitura, no mesmo router da Visão Executiva (etapa 5, commit `1d08dd8`):

- `GET /v1/dashboard/processos?q=&limite=8`: busca por número SEI (formatado ou só dígitos), credor ou objeto.
- `GET /v1/dashboard/processos/{cod_processo}?ano_empenho=`: resumo financeiro, empenhos, liquidações, reservas, compromissos a pagar e contratos do processo.

Toda consulta a `vw_empenho_atual` custa de 4 a 8 s, então o serviço carrega a view **uma vez** para um cache em memória (snapshot imutável, com TTL configurável e trava contra recarga concorrente). A busca e o resumo financeiro saem desse snapshot, sem SQL. Liquidações e compromissos a pagar (2,6 s e 1,4 s por processo, medidos) são lidos sob demanda e guardados num cache LRU curto. Reservas e contratos respondem em menos de 0,1 s e também são lidos sob demanda.

O front troca os dados fixos por duas chamadas: busca com debounce de 300 ms e detalhe do processo escolhido, com seletor de ano limitado aos anos que o processo tem. `lib/partitions.ts` é apagado.

### Medições que sustentam o design (banco real, 24 e 25/11/2026, login de leitura)

| Fato | Medida | Consequência no design |
|---|---|---|
| `vw_empenho_atual` | 44.083 linhas, 3.155 valores de `cod_processo`, 4,0 s com 1 coluna e 7,1 s com 30 colunas | Uma carga única para o cache |
| `cod_processo = '000000000000'` | 514 empenhos de 2021 a 2026, um credor ("Pessoa Fisica") | Valor-sentinela "sem processo": fica fora do catálogo de processos (3.154 processos reais), mas as 514 linhas continuam no snapshot, em `linhas_sem_processo`, para a etapa 7 (Fornecedores) |
| Formato de `cod_processo` | Empenho e contrato: 16 dígitos. Reserva: `NNNN.NNNN/NNNNNNN-N`. Liquidação: 145.685 linhas com 16 dígitos (origem SOF_API) e 109.873 formatadas (PAINEL). Compromisso: 16 dígitos | Consultas usam `cod_processo IN (digitos, formatado)`. Só com um formato, um processo perde linhas (44.086 liquidações com os dois, 26.300 só com dígitos) |
| `objeto` | Preenchido só nos 2.513 empenhos de 2026 (origem PAINEL). Nulo nos 41.570 de 2021 a 2025 | A busca por objeto só alcança 2026. A tela precisa avisar |
| `situacao` | Nula nas 44.083 linhas | A situação da nota é calculada pelo serviço |
| `val_empenhado_liquido` | Nulo nos 2.513 empenhos do PAINEL. Nos 1.770 do SOF_API difere de `total - anulado` (soma da diferença: −R$ 74,2 mi) | Regra explícita de empenhado líquido (seção Modelo financeiro) |
| Liquidação | Só `val_transacao` vem preenchido nas duas origens (`vl_liquido` só no PAINEL). Soma de `val_transacao` no SOF_API é R$ 5,0 bi contra R$ 2,5 bi liquidados nos empenhos | A lista de liquidações não é totalizada nem entra no resumo |
| Cardinalidade por processo | 350 processos com mais de um órgão, 252 com mais de um objeto, 78 com mais de um credor. Maior processo: 19.129 empenhos e 44.086 liquidações. Um processo com 335 credores | Cabeçalho com lista limitada e contagem. Listas paginadas e com teto |
| Contratos | 4.964, um por `nk_contrato`, até 1.097 por processo. `valor_total` sempre nulo. Um contrato tem `valor_principal` de R$ 4,3 trilhões (dado inválido da fonte) | Valor do contrato calculado, com teto de plausibilidade |
| Join entre views | `vw_empenho_atual` com `vw_contrato_atual` estoura o `statement_timeout` de 30 s | Nenhum join entre views. O cruzamento é feito em memória |
| Cache em memória | Medido com 27 colunas e as 44.083 linhas (as 514 sem processo incluídas): 80 MB com `tuple`, 50 MB com strings repetidas internadas. O catálogo final lê 25 colunas (tira 3 não usadas, entra 1 de emenda; um `bool` não aloca objeto novo), então o consumo não passa dessa faixa. Índice de busca: 0,7 s para montar, 0,3 MB de texto, 0,3 a 0,8 ms por busca | Cabe no processo da API. Guardar as 514 linhas sem processo não muda a estimativa, porque elas já estavam na medição. Busca percorre os 3.154 processos sem índice invertido |
| Coluna de emenda | `vw_empenho_atual` tem `is_emenda_parlamentar` (`Boolean`, `db/schema_api.py`), definida na migração 002 como `f.sk_emenda <> -1 OR UPPER(COALESCE(d.ind_emnd_orcm, '')) = 'S'`. `f.sk_emenda` é `NOT NULL` no fato, então a expressão nunca é nula. A view também tem `cod_emenda`, `desc_emenda` e `nome_parlamentar` (texto, não usados aqui) | O catálogo lê só `is_emenda_parlamentar`, para a etapa 8 (Emendas) reaproveitar o snapshot sem uma segunda carga de 7 s |
| Colunas sem uso | `num_contrato`, `val_a_liquidar` e `val_a_pagar` existem na view, mas nenhum DTO, regra do resumo, índice ou tela deste design as lê. O vínculo empenho-contrato vem de `vw_contrato_atual` por `cod_processo`; o saldo a pagar é calculado pelo serviço (`empenhado_liquido − pago`), sem usar `val_a_pagar`. No código atual, só aparecem em `schema_api.py`, `schema_dw.py`, `transformers` (carga) e `api-types.ts` (rotas genéricas `/v1/empenho_*`) | Saem de `consulta_empenhos_catalogo` |
| Máscara LGPD | `mascarar_nome_credor` altera 564 linhas de `credor_exibicao`. `objeto` e `desc_projeto_atividade` dos empenhos não mudam hoje. O `objeto` de um contrato traz "Renavam 00593729072", que passa na conta do CPF | A máscara roda uma vez, na construção do snapshot. O texto de busca já nasce sem CPF. O `objeto` de contrato **não** é mascarado (mesma regra do `ServicoLeitura`, ver Security Considerations) |

## Architecture

```mermaid
graph TD
    subgraph Navegador
        T[ProcessoSei.tsx]
        H[hooks/useEmpenhos.ts<br/>useBuscaProcessos, useDetalheProcesso]
    end
    subgraph Next 16
        RW[rewrites /api/smdhc/v1/*]
    end
    subgraph FastAPI
        R[api/rotas/dashboard.py<br/>GET /processos, GET /processos/cod]
        S[services/dashboard.py<br/>ServicoDashboardPadrao]
        P[services/dashboard_processos.py<br/>DTOs e funções puras]
        C1[CacheTtl catálogo<br/>snapshot imutável]
        C2[CacheLruTtl detalhe<br/>liquidações e compromissos]
        EX[ThreadPoolExecutor<br/>4 threads]
        U[utils/cache_ttl.py]
        L[utils/lgpd.py]
    end
    subgraph Banco
        RP[db/repositorios/dashboard.py<br/>RepositorioProcessosPsycopg]
        V1[(vw_empenho_atual)]
        V2[(vw_reserva_atual)]
        V3[(vw_liquidacao)]
        V4[(vw_compromisso_pagar_atual)]
        V5[(vw_contrato_atual)]
    end
    T --> H --> RW --> R --> S
    S --> P
    S --> C1
    S --> C2
    S --> EX --> RP
    C1 -->|carga única| RP
    C1 -.implementa.- U
    C2 -.implementa.- U
    S --> L
    RP --> V1
    RP --> V2
    RP --> V3
    RP --> V4
    RP --> V5
```

### Decisões de estrutura

1. **Mesmos três módulos da etapa 5.** `db/repositorios/dashboard.py`, `services/dashboard.py` e `api/rotas/dashboard.py` recebem os pontos de entrada novos (consultas SQL, métodos do serviço e rotas).
2. **Dois módulos de apoio novos**, porque `services/dashboard.py` já tem 909 linhas:
   - `services/dashboard_processos.py`: DTOs Pydantic e funções puras (normalização, índice, busca, resumo). Entra em `source_modules` do contrato `caminho de leitura sem schema_dw` do `pyproject.toml`. O teste `tests/arquitetura/test_camadas.py` compara esse contrato com o dicionário `PROIBICOES`, então os dois arquivos mudam juntos (ver "Arquivos criados e alterados").
   - `utils/cache_ttl.py`: `CacheTtl` e `CacheLruTtl`, sem I/O e sem dependência do domínio. Fica na camada `utils`, que `services` e `db` podem importar.
3. **O `RepositorioDashboard` da etapa 5 não muda.** As consultas novas ficam num Protocol separado, `RepositorioProcessos`, para os fakes de `tests/contrato/test_dashboard.py` continuarem válidos. `ServicoDashboardPadrao` recebe o segundo repositório como argumento opcional; sem ele, os métodos novos levantam `ErroConfiguracao` (a API responde 503).
4. **Sem join entre views no SQL.** Cada consulta lê uma view, filtrada por `cod_processo`. O cruzamento (empenho com contrato, por exemplo) é feito em Python.
5. **Estado do cache no serviço**, um serviço por contexto (`criar_contexto_api`). O processo `smdhc-etl api servir` usa um só worker; com N workers, o custo é N × 50 a 80 MB e N cargas independentes.

## Sequence Diagrams

### Busca com cache frio e quente

```mermaid
sequenceDiagram
    participant UI as ProcessoSei.tsx
    participant API as GET /processos
    participant SV as ServicoDashboardPadrao
    participant CA as CacheTtl (catálogo)
    participant DB as vw_empenho_atual

    UI->>API: q=instituto (após 300 ms sem digitar)
    API->>SV: buscar_processos(consulta)
    SV->>CA: obter()
    alt primeira chamada, sem snapshot
        CA->>DB: SELECT 25 colunas (cerca de 7 s)
        DB-->>CA: 44.083 linhas
        CA->>CA: construir_catalogo (máscara LGPD, índice, separa linhas_sem_processo)
    else snapshot dentro do TTL
        CA-->>SV: snapshot (sem SQL)
    end
    CA-->>SV: CatalogoProcessos
    SV->>SV: buscar(catalogo, consulta, limite)
    SV-->>API: RespostaBuscaProcessos
    API-->>UI: itens, total, catalogo
```

### Detalhe do processo

```mermaid
sequenceDiagram
    participant UI as ProcessoSei.tsx
    participant SV as ServicoDashboardPadrao
    participant CA as CacheTtl (catálogo)
    participant LR as CacheLruTtl (detalhe)
    participant EX as ThreadPoolExecutor
    participant DB as RepositorioProcessos

    UI->>SV: obter_processo(cod, ano_empenho)
    SV->>CA: obter()
    CA-->>SV: snapshot
    SV->>SV: linhas do processo, ano efetivo
    alt processo ausente
        SV-->>UI: 404 problem+json
    end
    SV->>LR: obter(cod, ano)
    alt miss
        par em paralelo
            SV->>EX: reservas(cod)
            EX->>DB: SELECT vw_reserva_atual
        and
            SV->>EX: contratos(cod)
            EX->>DB: SELECT vw_contrato_atual
        and
            SV->>EX: liquidacoes(cod, ano)
            EX->>DB: SELECT vw_liquidacao (cerca de 2,6 s)
        and
            SV->>EX: compromissos(cod, ano)
            EX->>DB: SELECT vw_compromisso_pagar_atual (cerca de 1,4 s)
        end
        SV->>LR: guardar só as seções que deram certo
    end
    SV->>SV: resumir(linhas, contratos), paginar empenhos
    SV-->>UI: RespostaProcessoSei
```

## Components and Interfaces

### 1. `utils/cache_ttl.py`

**Finalidade:** guardar um valor caro de calcular, com validade, sem recarga duplicada.

```python
from collections import OrderedDict
from collections.abc import Callable, Hashable
import threading, time

class CacheTtl[T]:
    """Um único valor. Carrega na primeira chamada e de novo depois do TTL."""

    def __init__(self, carregar: Callable[[], T], *, ttl_s: float,
                 relogio: Callable[[], float] = time.monotonic) -> None: ...

    def obter(self) -> T:
        """Devolve o valor vigente (ver Especificação formal)."""

    def invalidar(self) -> None:
        """Descarta o valor; a próxima chamada recarrega."""

    @property
    def idade_s(self) -> float | None:
        """Segundos desde a última carga bem-sucedida; None sem valor."""


class CacheLruTtl[K: Hashable, V]:
    """Até `maximo` entradas, expulsa a menos usada, cada uma com validade `ttl_s`."""

    def __init__(self, *, maximo: int, ttl_s: float,
                 relogio: Callable[[], float] = time.monotonic) -> None: ...
    def obter(self, chave: K) -> V | None: ...
    def guardar(self, chave: K, valor: V) -> None: ...
```

**Responsabilidades:**
- Garantir uma única carga por vez em `CacheTtl` (`threading.Lock`).
- Servir o valor vencido, sem bloquear, a quem chega durante a recarga de outra thread.
- Nunca guardar falha: erro na carga não troca nem apaga o valor anterior.
- Aceitar um `relogio` injetável, para os testes de TTL não dependerem de `sleep`.

### 2. `services/dashboard_processos.py`

**Finalidade:** tudo que não faz I/O (DTOs, normalização, índice, busca, resumo financeiro).

```python
type Correspondencia = Literal["numero_exato", "numero_parcial", "credor", "objeto", "recentes"]
type SituacaoEmpenho = Literal["anulado", "pago", "pago_parcial", "liquidado", "empenhado"]

SEM_PROCESSO: Final = "000000000000"
LIMITE_VALOR_CONTRATO_PLAUSIVEL: Final = Decimal("1E10")
MIN_CARACTERES_BUSCA: Final = 3
LIMITE_BUSCA_PADRAO, LIMITE_BUSCA_MAXIMO = 8, 50
LIMITE_EMPENHOS_PADRAO, LIMITE_EMPENHOS_MAXIMO = 200, 500
LIMITE_SECAO: Final = 200          # liquidações, compromissos
LIMITE_CONTRATOS: Final = 50

# Funções puras
def normalizar_processo(texto: str) -> str | None: ...          # 16 dígitos ou None
def formatar_numero_sei(cod16: str) -> str: ...                 # NNNN.NNNN/NNNNNNN-N
def variantes_processo(cod16: str) -> tuple[str, str]: ...      # (dígitos, formatado)
def normalizar_busca(texto: str) -> str: ...                    # minúsculas, sem acento, espaços colapsados
def classificar_consulta(q: str | None) -> ConsultaClassificada: ...
def construir_catalogo(linhas: Iterable[Mapping[str, Any]], *, carregado_em: datetime) -> CatalogoProcessos: ...
def buscar(catalogo: CatalogoProcessos, consulta: ConsultaClassificada, limite: int) -> tuple[list[ItemBusca], int]: ...
def resumir_financeiro(linhas: Sequence[LinhaEmpenho], contratos: SecaoContratos) -> ResumoFinanceiro: ...
def situacao_empenho(linha: LinhaEmpenho) -> SituacaoEmpenho: ...
```

### 3. `db/repositorios/dashboard.py` (acréscimos)

```python
class RepositorioProcessos(Protocol):
    def empenhos_para_catalogo(self) -> list[dict[str, Any]]: ...
    def reservas_do_processo(self, codigos: Sequence[str]) -> list[dict[str, Any]]: ...
    def contratos_do_processo(self, codigos: Sequence[str], *, limite: int) -> list[dict[str, Any]]: ...
    def liquidacoes_do_processo(self, codigos: Sequence[str], *, ano_empenho: int, limite: int) -> list[dict[str, Any]]: ...
    def compromissos_do_processo(self, codigos: Sequence[str], *, ano_empenho: int, limite: int) -> list[dict[str, Any]]: ...
```

As funções `consulta_*` seguem o padrão da etapa 5 (retornam `Select`, compiladas por `db.sql.compilar`, valores sempre como parâmetro). Liquidações, compromissos e contratos devolvem as linhas da página com o total e as somas da consulta inteira em colunas de janela (`count(*) OVER ()`, `sum(...) OVER ()`), para ler a view uma vez só. O `LIMIT` é aplicado depois da janela, então o total é exato.

| Consulta | View | Filtro | Ordem | Colunas de janela |
|---|---|---|---|---|
| `consulta_empenhos_catalogo()` | `vw_empenho_atual` | nenhum | nenhuma | nenhuma |
| `consulta_reservas_processo(codigos)` | `vw_reserva_atual` | `cod_processo IN (...)` | `ano_reserva DESC, cod_reserva_sof DESC` | nenhuma |
| `consulta_contratos_processo(codigos, limite)` | `vw_contrato_atual` | `cod_processo IN (...)` | `ano_contrato DESC, nk_contrato` | `total`, `soma_valor` e `qtd_suspeitos` (soma só dos contratos até `LIMITE_VALOR_CONTRATO_PLAUSIVEL`) |
| `consulta_liquidacoes_processo(codigos, ano, limite)` | `vw_liquidacao` | `cod_processo IN (...) AND ano_empenho = :ano` | `data_movimento DESC, cod_liquidacao DESC` | `total` |
| `consulta_compromissos_processo(codigos, ano, limite)` | `vw_compromisso_pagar_atual` | `processo_empenho IN (...) AND ano_empenho = :ano` | `data_vencimento DESC NULLS LAST, nk_compromisso` | `total`, `soma_val_em_aberto` |

Colunas lidas por `consulta_empenhos_catalogo` (25): `ano_empenho`, `cod_empenho`, `data_emissao`, `num_reserva`, `cod_processo`, `cod_origem_dado`, `cod_orgao`, `desc_orgao`, `desc_unidade`, `cod_projeto_atividade`, `desc_projeto_atividade`, `cod_elemento`, `desc_elemento`, `desc_politica`, `is_emenda_parlamentar`, `cnpj_credor`, `credor_exibicao`, `objeto`, `val_total_empenhado`, `val_anulado_empenho`, `val_empenhado_liquido`, `val_liquidado`, `val_liquidado_restos`, `val_pago_exercicio`, `val_pago_restos`.

- **Coluna de emenda:** `is_emenda_parlamentar` (`Boolean`, `VW_EMPENHO_ATUAL` em `db/schema_api.py`). É a coluna que a etapa 8 (Emendas) usa para separar emenda parlamentar. Esta feature só a carrega e a guarda em `LinhaEmpenho`; nenhum DTO, regra ou tela da Processo SEI a expõe.
- **Colunas removidas em relação à primeira versão:** `num_contrato`, `val_a_liquidar` e `val_a_pagar`. Foram conferidas no código: nenhuma função, DTO ou tela deste design as lê (o contrato do processo vem de `vw_contrato_atual`), e `front-end-next/features/ProcessoSei.tsx` não as usa. Elas continuam na view e nas rotas genéricas `/v1/empenho_*`, sem relação com esta feature.

### 4. `services/dashboard.py` (acréscimos)

```python
class ServicoDashboard(Protocol):          # métodos novos, além dos três da etapa 5
    def buscar_processos(self, consulta: ConsultaProcessos) -> RespostaBuscaProcessos: ...
    def obter_processo(self, consulta: ConsultaDetalheProcesso) -> RespostaProcessoSei: ...

class ServicoDashboardPadrao:
    def __init__(self, repositorio: RepositorioDashboard,
                 repositorio_processos: RepositorioProcessos | None = None, *,
                 ttl_cache_s: float = 1800.0,
                 relogio: Callable[[], float] = time.monotonic) -> None: ...
```

Novas exceções (`ErroSmdhc`): `ErroProcessoNaoEncontrado` (404) e `ErroCatalogoProcessosIndisponivel` (503, a carga inicial falhou e não há snapshot anterior). O 422 reaproveita `ErroConsultaDashboard`.

### 5. `api/rotas/dashboard.py` (acréscimos) e `api/app.py`

```python
@router.get("/processos", response_model=RespostaBuscaProcessos, responses=...)
def buscar_processos(request, _operador, servico,
                     q: Annotated[str | None, Query(max_length=100)] = None,
                     limite: Annotated[int, Query(ge=1, le=50)] = 8) -> RespostaBuscaProcessos

@router.get("/processos/{cod_processo}", response_model=RespostaProcessoSei, responses=...)
def obter_processo(request, _operador, servico,
                   cod_processo: Annotated[str, Path(pattern=r"^[0-9]{16}$")],
                   ano_empenho: Annotated[int | None, Query(ge=2000, le=2100)] = None,
                   limite_empenhos: Annotated[int, Query(ge=1, le=500)] = 200,
                   deslocamento_empenhos: Annotated[int, Query(ge=0)] = 0) -> RespostaProcessoSei
```

- Parâmetro desconhecido ou repetido responde 422, pelo `_conferir_parametros` que já existe.
- O caminho só aceita 16 dígitos. O formato `NNNN.NNNN/NNNNNNN-N` tem `/`, e o proxy do Next e o Starlette decodificam `%2F`, o que quebraria a rota. O front envia só dígitos.
- `app.py` ganha dois handlers: `ErroProcessoNaoEncontrado` → 404 `Processo não encontrado` e `ErroCatalogoProcessosIndisponivel` → 503 `Catálogo de processos indisponível`, ambos `application/problem+json`.
- As rotas continuam só `GET`, com `Depends(obter_operador)`. Nada muda em `tests/contrato/test_api.py:192`.

### 6. Configuração

`Configuracao.dashboard_cache_ttl_s: float = Field(default=1800, ge=1)` (variável `SMDHC_DASHBOARD_CACHE_TTL_S`). `bootstrap.criar_contexto_api` passa o valor ao serviço. Como `tests/contrato/test_configuracao.py:263` e `test_documentacao.py:70` exigem que todo campo esteja no `.env.example` e na documentação, os dois arquivos entram na mesma entrega.

### 7. Front-end

```typescript
// lib/api.ts (tipos vêm de lib/api-types.ts, regenerado do OpenAPI)
export type RespostaBuscaProcessos = Schemas['RespostaBuscaProcessos']
export type ItemBuscaProcesso = Schemas['ItemBuscaProcesso']
export type RespostaProcessoSei = Schemas['RespostaProcessoSei']

export async function getBuscaProcessos(q: string, limite = 8): Promise<RespostaBuscaProcessos>
export async function getProcessoSei(codProcesso: string, anoEmpenho?: number | null): Promise<RespostaProcessoSei>

// hooks/useDebounce.ts (novo)
export function useDebounce<T>(valor: T, atrasoMs: number): T

// hooks/useEmpenhos.ts (reescrito; o arquivo mantém o nome)
export function useBuscaProcessos(termo: string): UseApiResult<RespostaBuscaProcessos | null>
export function useDetalheProcesso(cod: string | null, ano: number | null): UseApiResult<RespostaProcessoSei | null>
```

- `useBuscaProcessos` não faz requisição com menos de 3 dígitos ou 3 caracteres e usa `useApi` (que já descarta resposta de requisição antiga pela flag `active`). Um `termo` vazio, depois da abertura da tela, não consulta.
- Na abertura, a tela chama `/processos?limite=1` uma vez para obter `catalogo.total_processos` (substitui "896 processos catalogados") e aquecer o cache do servidor.
- `useDetalheProcesso` tem `cod` e `ano` na lista de dependências. `ano = null` deixa o servidor escolher o mais recente (`ano_selecionado` na resposta).
- `lib/partitions.ts` é apagado, junto com `getProcessos` e `getEmpenhosPorAno` (stubs) e o tipo `ProcessoSei` de `data/mock.ts`, depois de conferir que nada mais os importa. Não há `useEmpenhos` em outro lugar.

### 8. Arquivos criados e alterados

| Arquivo | Mudança |
|---|---|
| `src/smdhc_etl/utils/cache_ttl.py` | Novo: `CacheTtl` e `CacheLruTtl` |
| `src/smdhc_etl/services/dashboard_processos.py` | Novo: DTOs e funções puras |
| `src/smdhc_etl/services/dashboard.py` | Métodos `buscar_processos` e `obter_processo`, exceções novas |
| `src/smdhc_etl/db/repositorios/dashboard.py` | Protocol `RepositorioProcessos`, `RepositorioProcessosPsycopg` e as cinco funções `consulta_*` |
| `src/smdhc_etl/api/rotas/dashboard.py`, `api/app.py` | Duas rotas e dois handlers (404, 503) |
| `src/smdhc_etl/config.py`, `bootstrap.py`, `.env.example`, documentação | `SMDHC_DASHBOARD_CACHE_TTL_S` e ligação do repositório de processos |
| `pyproject.toml` | Acrescenta `smdhc_etl.services.dashboard_processos` a `source_modules` do contrato `caminho de leitura sem schema_dw` do import-linter |
| `tests/arquitetura/test_camadas.py` | Acrescenta o mesmo módulo ao conjunto de `PROIBICOES` da regra do `schema_dw`. `test_proibicoes_seguem_o_plano` compara o dicionário com o `pyproject.toml` e falha se só um dos dois mudar |
| `tests/contrato/test_dashboard_processos.py` | Novo (ver Testing Strategy) |
| `front-end-next/` (`features/ProcessoSei.tsx`, `lib/api.ts`, `lib/api-types.ts`, `hooks/useEmpenhos.ts`, `hooks/useDebounce.ts`) | Tela, cliente, tipos e hooks; `lib/partitions.ts` apagado |

`utils/cache_ttl.py` não exige mudança nos contratos: `utils` já é uma camada de `test_camadas.py` (`CAMADAS`), e `test_todo_modulo_de_primeiro_nivel_esta_numa_camada` só olha módulos de primeiro nível.

## Data Models

Dinheiro sai como texto com 2 casas (`"1234.50"`) ou `null`, com os tipos `Dinheiro` e `Percentual` da etapa 5. Todos os DTOs usam `ConfigDict(strict=True, frozen=True, extra="forbid")`.

### Linha do cache (interna, não sai pela API)

```python
class LinhaEmpenho(NamedTuple):      # tuple: 50 a 80 MB para 44.083 linhas
    ano_empenho: int
    cod_empenho: int
    data_emissao: date | None
    num_reserva: int | None
    cod_processo: str                # 16 dígitos; em linhas_sem_processo, o valor bruto ("000000000000")
    origem: str                      # "PAINEL" | "SOF_API"
    cod_orgao: str | None
    desc_orgao: str | None           # já mascarado
    desc_unidade: str | None
    cod_projeto_atividade: str | None
    desc_projeto_atividade: str | None   # já mascarado (descrição de PA de emenda traz proponente)
    cod_elemento: str | None
    desc_elemento: str | None
    desc_politica: str | None
    is_emenda_parlamentar: bool      # vw_empenho_atual.is_emenda_parlamentar; nunca nula (ver Medições). Reservada para a etapa 8
    cnpj_credor: str | None
    credor_exibicao: str | None      # já passou por mascarar_nome_credor
    objeto: str | None               # já passou por mascarar_json (objeto do empenho, não o de contrato)
    val_total_empenhado: Decimal
    val_anulado_empenho: Decimal
    val_empenhado_liquido: Decimal | None
    val_liquidado: Decimal
    val_liquidado_restos: Decimal | None
    val_pago_exercicio: Decimal
    val_pago_restos: Decimal | None
```

`CatalogoProcessos` (frozen, criado de uma vez): `linhas_por_processo: dict[str, tuple[LinhaEmpenho, ...]]`, `linhas_sem_processo: tuple[LinhaEmpenho, ...]`, `indice: tuple[ProcessoIndexado, ...]`, `total_empenhos` (só as linhas dos processos, 43.569 hoje), `carregado_em`. O número de empenhos sem processo é `len(linhas_sem_processo)` (514 hoje) e `CatalogoInfo.empenhos_sem_processo` sai dele.

`linhas_sem_processo` guarda as linhas cujo `cod_processo` não tem 16 dígitos (hoje, só `000000000000`). Elas **não** entram em `linhas_por_processo` nem em `indice`, então a busca, o detalhe e `total_processos` (3.154) não mudam (D1). Elas passam pela mesma máscara LGPD das demais e ficam no mesmo snapshot imutável, para que a etapa 7 (Fornecedores) some os 514 empenhos de "Pessoa Fisica" sem uma segunda carga de `vw_empenho_atual`. Nenhuma rota desta feature as expõe.

`ProcessoIndexado` guarda o cabeçalho pré-calculado (anos, órgão principal, credor principal, contagens, empenhado líquido, última emissão) e dois textos já normalizados para busca: `texto_credor` e `texto_objeto`.

### DTOs de resposta

```python
class CatalogoInfo(BaseModel):
    total_processos: int            # 3.154 hoje
    total_empenhos: int
    empenhos_sem_processo: int      # len(linhas_sem_processo): 514 hoje, fora de total_processos e de total_empenhos
    carregado_em: datetime
    ttl_s: float

class ItemBuscaProcesso(BaseModel):
    cod_processo: str               # 16 dígitos
    numero_sei: str                 # NNNN.NNNN/NNNNNNN-N
    correspondencia: Correspondencia
    desc_orgao: str | None          # órgão com maior empenhado
    quantidade_orgaos: int
    credor_exibicao: str | None     # credor com maior empenhado
    cnpj_credor: str | None
    quantidade_credores: int
    objeto: str | None              # objeto do empenho mais recente que tem objeto
    anos_empenho: list[int]         # decrescente
    quantidade_empenhos: int
    empenhado_liquido: Dinheiro

class RespostaBuscaProcessos(BaseModel):
    consulta: str | None
    itens: list[ItemBuscaProcesso]
    total: int                      # processos que casam, não só os devolvidos
    limite: int
    catalogo: CatalogoInfo
```

```python
class CabecalhoProcesso(BaseModel):
    cod_processo: str
    numero_sei: str
    orgaos: list[OrgaoProcesso]          # até 5, por empenhado desc; mais `total_orgaos`
    total_orgaos: int
    unidades: list[str]                  # até 5
    credores: list[CredorProcesso]       # até 20: credor_exibicao, cnpj_credor, empenhado_liquido
    total_credores: int
    objetos: list[str]                   # até 5, vazio antes de 2026
    projetos_atividades: list[RotuloCodigo]   # cod + descrição, até 20
    elementos: list[RotuloCodigo]        # cod_elemento + desc_elemento, até 20
    politicas: list[str]                 # desc_politica, até 20
    anos_empenho: list[ResumoAno]        # um item por ano, decrescente

class ResumoAno(BaseModel):
    ano_empenho: int
    quantidade_empenhos: int
    total_empenhado: Dinheiro
    empenhado_liquido: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro

class ResumoFinanceiro(BaseModel):        # o processo inteiro, todos os anos
    valor_contrato: Dinheiro | None       # None quando não há contrato plausível
    total_empenhado: Dinheiro
    anulado: Dinheiro
    empenhado_liquido: Dinheiro
    liquidado: Dinheiro
    pago: Dinheiro
    pressao: Dinheiro | None              # valor_contrato - empenhado_liquido
    saldo_a_pagar: Dinheiro               # empenhado_liquido - pago (pode ser negativo)
    percentual_pago: Percentual | None            # pago / empenhado_liquido
    percentual_empenhado_contrato: Percentual | None
    percentual_liquidado_empenhado: Percentual | None
    percentual_anulado: Percentual | None         # anulado / total_empenhado
    regras: dict[str, str]                # texto de cada fórmula, para a tela exibir

class EmpenhoProcesso(BaseModel):
    ano_empenho: int; cod_empenho: int; data_emissao: date | None
    cod_projeto_atividade: str | None; desc_projeto_atividade: str | None
    cod_elemento: str | None; desc_elemento: str | None
    num_reserva: int | None
    credor_exibicao: str | None; cnpj_credor: str | None
    origem: str
    total_empenhado: Dinheiro; anulado: Dinheiro; empenhado_liquido: Dinheiro
    liquidado: Dinheiro; pago: Dinheiro
    liquidado_restos: Dinheiro | None; pago_restos: Dinheiro | None
    situacao: SituacaoEmpenho

class PaginaEmpenhos(BaseModel):
    ano_empenho: int; total: int; limite: int; deslocamento: int
    itens: list[EmpenhoProcesso]
```

Seções lidas sob demanda. Cada uma é independente: se a consulta falha, `disponivel=false`, `motivo_indisponivel` traz um texto fixo (sem a mensagem da exceção) e o restante da resposta sai normal.

```python
class SecaoBase(BaseModel):
    disponivel: bool
    motivo_indisponivel: str | None
    total: int
    truncado: bool                        # total > len(itens)

class ReservaProcesso(BaseModel):         # ano_reserva, cod_reserva_sof, data_efetivacao,
    ...                                   # desc_projeto_atividade, vl_reservado, vl_cancelado_reserva,
                                          # vl_empenhado, vl_saldo_reserva, historico_reserva (texto mascarado)
class LiquidacaoProcesso(BaseModel):      # ano_empenho, cod_empenho, cod_liquidacao, data_movimento,
    ...                                   # data_pagamento, valor_movimento (val_transacao), val_estorno_movimento,
                                          # vl_liquido (só PAINEL), credor_exibicao, cnpj_credor, origem
class CompromissoProcesso(BaseModel):     # ano_empenho, cod_empenho, numero_documento, numero_sei (documento SEI
    ...                                   # do compromisso, 5 a 10 dígitos; não é o número do processo),
                                          # tipo_documento, data_emissao, data_vencimento, val_documento,
                                          # val_cancelado, val_pago, val_em_aberto, credor_exibicao, cnpj_credor
class ContratoProcesso(BaseModel):        # nk_contrato, numero_original_contrato, ano_contrato, desc_orgao,
    ...                                   # objeto (SEM máscara, ver Security), data_assinatura, data_inicio_vigencia,
                                          # data_fim_vigencia, valor_principal, valor_aditamentos,
                                          # valor_reajustes, valor_anulacao, valor_atual, valor_suspeito: bool

class SecaoLiquidacoes(SecaoBase): itens: list[LiquidacaoProcesso]
class SecaoCompromissos(SecaoBase): itens: list[CompromissoProcesso]; soma_val_em_aberto: Dinheiro | None
class SecaoReservas(SecaoBase): itens: list[ReservaProcesso]
class SecaoContratos(SecaoBase): itens: list[ContratoProcesso]; quantidade_suspeitos: int

class RespostaProcessoSei(BaseModel):
    processo: CabecalhoProcesso
    ano_selecionado: int
    resumo: ResumoFinanceiro
    empenhos: PaginaEmpenhos
    reservas: SecaoReservas
    liquidacoes: SecaoLiquidacoes
    compromissos_a_pagar: SecaoCompromissos
    contratos: SecaoContratos
    avisos: list[str]
    catalogo: CatalogoInfo
```

### Modelo financeiro (regras do resumo)

Cada fórmula vira texto em `resumo.regras`, para a tela não esconder a conta.

| Campo | Regra | Observação |
|---|---|---|
| `total_empenhado` | Σ `val_total_empenhado` | Valor bruto |
| `anulado` | Σ `val_anulado_empenho` | |
| `empenhado_liquido` | Σ por empenho de `val_empenhado_liquido`, ou `val_total_empenhado − val_anulado_empenho` quando a coluna é nula | Coluna nula nos 2.513 empenhos do PAINEL. No SOF_API a coluna vale mesmo quando difere da conta (1.770 casos) |
| `liquidado` | Σ (`val_liquidado` + `val_liquidado_restos`, nulo como 0) | |
| `pago` | Σ (`val_pago_exercicio` + `val_pago_restos`, nulo como 0) | No SOF_API o pago pode passar do liquidado |
| `valor_contrato` | Σ `valor_atual` dos contratos até `LIMITE_VALOR_CONTRATO_PLAUSIVEL` | `valor_atual = principal + aditamentos + reajustes − anulacao`. `valor_total` da view é sempre nulo |
| `pressao` | `valor_contrato − empenhado_liquido` | `None` sem contrato |
| `saldo_a_pagar` | `empenhado_liquido − pago` | Negativo é possível e é mostrado como está, com aviso |

Os percentuais usam `_percentual` da etapa 5 (`None` quando o denominador é zero). Soma e subtração ficam em `Decimal`. O `resumo` cobre o processo inteiro; `ano_empenho` só filtra a tabela de empenhos, as liquidações e os compromissos.

Situação da nota (`situacao_empenho`, a coluna `situacao` da view é sempre nula): `anulado` se o empenhado líquido é zero ou negativo e o total é positivo; `pago` se pago ≥ empenhado líquido > 0; `pago_parcial` se 0 < pago < empenhado líquido; `liquidado` se pago = 0 e liquidado > 0; senão `empenhado`.

### Regras de validação

- `q`: até 100 caracteres. Só dígitos e separadores (`. - / espaço`) vira busca por número, e exige 3 dígitos ou mais. O restante vira busca por texto, e exige 3 caracteres ou mais depois de normalizado. Menos que isso responde 422.
- `cod_processo`: 16 dígitos. Fora do formato, 422. Formato certo e ausente do catálogo (inclusive `000000000000`), 404.
- `ano_empenho`: precisa estar em `anos_empenho` do processo; senão 422 com a lista de anos válidos.

## Algorithmic Pseudocode

### Cache com TTL e trava (`CacheTtl.obter`)

```python
def obter(self) -> T:
    agora = self._relogio()
    valor = self._valor                          # leitura atômica da referência
    if valor is not None and agora - self._carregado_em < self._ttl_s:
        return valor.conteudo                    # caminho quente: sem trava

    if valor is None:
        # Sem snapshot nenhum: todos esperam a mesma carga.
        with self._trava:
            return self._carregar_se_preciso()
    # Há snapshot vencido: só uma thread recarrega; as outras seguem com o antigo.
    if self._trava.acquire(blocking=False):
        try:
            return self._carregar_se_preciso(manter_antigo_em_erro=True)
        finally:
            self._trava.release()
    return valor.conteudo

def _carregar_se_preciso(self, manter_antigo_em_erro: bool = False) -> T:
    atual = self._valor
    if atual is not None and self._relogio() - self._carregado_em < self._ttl_s:
        return atual.conteudo                    # outra thread acabou de carregar
    try:
        novo = self._carregar()
    except Exception:
        if manter_antigo_em_erro and atual is not None:
            registrar_aviso("recarga falhou; mantendo snapshot anterior")
            return atual.conteudo
        raise                                    # nada é guardado; a próxima chamada tenta de novo
    self._valor = _Guardado(novo)
    self._carregado_em = self._relogio()
    return novo
```

**Pré-condições:** `ttl_s ≥ 1`; `carregar` não depende de `obter` (sem recursão).

**Pós-condições:**
- Com `N` chamadas concorrentes e cache frio, `carregar` roda **uma vez** e as `N` recebem o mesmo objeto.
- Com valor vigente, `carregar` não roda.
- Depois do TTL, só uma thread chama `carregar`; as demais retornam o valor antigo sem esperar.
- Se `carregar` levanta erro, o valor antigo (se houver) continua disponível e nenhum erro é guardado.

**Invariantes de laço:** não há laço. O valor guardado nunca é alterado depois de publicado (snapshot imutável).

### Construção do catálogo

```python
def construir_catalogo(linhas, *, carregado_em) -> CatalogoProcessos:
    memo_credor: dict[str | None, str | None] = {}
    memo_texto: dict[str | None, str | None] = {}
    por_processo: dict[str, list[LinhaEmpenho]] = defaultdict(list)
    sem_processo: list[LinhaEmpenho] = []

    for bruta in linhas:
        cod = normalizar_processo(bruta["cod_processo"] or "")
        linha = LinhaEmpenho(
            ...,
            cod_processo=cod if cod is not None else (bruta["cod_processo"] or ""),
            is_emenda_parlamentar=bruta["is_emenda_parlamentar"] is True,
            credor_exibicao=memoizar(memo_credor, bruta["credor_exibicao"], mascarar_nome_credor),
            objeto=memoizar(memo_texto, bruta["objeto"], _texto_publico),
            desc_projeto_atividade=memoizar(memo_texto, bruta["desc_projeto_atividade"], _texto_publico),
            desc_orgao=..., desc_unidade=..., desc_elemento=..., desc_politica=...,
            val_total_empenhado=_decimal(bruta["val_total_empenhado"]), ...
        )
        linha = internar(linha)                  # strings repetidas compartilham memória
        if cod is None:                          # sem 16 dígitos: hoje só o sentinela SEM_PROCESSO
            sem_processo.append(linha)           # guardada, mas fora do índice e da busca (D1)
        else:
            por_processo[cod].append(linha)

    indice = tuple(sorted((indexar(cod, tuple(ls)) for cod, ls in por_processo.items()),
                          key=lambda p: p.cod_processo))
    return CatalogoProcessos(
        linhas_por_processo={c: tuple(ls) for c, ls in por_processo.items()},
        linhas_sem_processo=tuple(sem_processo),
        indice=indice, total_empenhos=sum(len(ls) for ls in por_processo.values()),
        carregado_em=carregado_em)
```

**Pré-condições:** `linhas` traz as 25 colunas de `consulta_empenhos_catalogo`; valores monetários são `Decimal` ou `None`; `is_emenda_parlamentar` é booleana (a expressão da view não gera nulo).

**Pós-condições:**
- Nenhuma string do catálogo contém CPF (máscara aplicada aqui, uma vez, inclusive no texto de busca e nas linhas sem processo).
- `total_empenhos + len(linhas_sem_processo)` = número de linhas lidas. Nenhuma linha é descartada.
- Cada chave de `linhas_por_processo` tem 16 dígitos. `linhas_sem_processo` contém exatamente as linhas cujo `cod_processo` não tem 16 dígitos (hoje, só `000000000000`, 514 linhas), e nenhuma delas aparece em `indice`.
- `len(indice)` = `len(linhas_por_processo)` = `catalogo.total_processos` (3.154 hoje); guardar as linhas sem processo não altera esse total.
- Para cada processo, `quantidade_empenhos` = `len(linhas_por_processo[cod])`.

**Invariante de laço:** a cada iteração, `len(sem_processo) + Σ len(por_processo[c])` = linhas já consumidas.

### Busca

```python
def buscar(catalogo, consulta, limite):
    if consulta.tipo == "vazia":
        candidatos = [(4, p) for p in catalogo.indice]            # correspondencia = "recentes"
    elif consulta.tipo == "numero":
        d = consulta.digitos
        candidatos = []
        for p in catalogo.indice:
            if p.cod_processo == d:        candidatos.append((0, p))      # numero_exato
            elif d in p.cod_processo:      candidatos.append((1, p))      # numero_parcial
    else:                                                         # texto
        t = consulta.texto_normalizado
        candidatos = []
        for p in catalogo.indice:
            if t in p.texto_credor:        candidatos.append((2, p))      # credor
            elif t in p.texto_objeto:      candidatos.append((3, p))      # objeto
    candidatos.sort(key=lambda c: (c[0], -(c[1].ultima_emissao.toordinal() if c[1].ultima_emissao else 0), c[1].cod_processo))
    total = len(candidatos)
    return [montar_item(c) for c in candidatos[:limite]], total
```

**Pré-condições:** `1 ≤ limite ≤ 50`; `consulta` já classificada (dígitos ≥ 3 ou texto ≥ 3).

**Pós-condições:**
- `len(itens) ≤ limite` e `total ≥ len(itens)`.
- Todo item satisfaz a regra de casamento da sua `correspondencia`.
- A ordem é por camada (número exato, número parcial, credor, objeto), depois emissão mais recente, depois `cod_processo`.
- A busca é determinística e não altera o catálogo.

**Invariantes de laço:** `candidatos` só contém processos que casam; cada processo aparece no máximo uma vez, na primeira camada que casa.

### Detalhe do processo

```python
def obter_processo(self, consulta):
    catalogo = self._cache_catalogo.obter()
    linhas = catalogo.linhas_por_processo.get(consulta.cod_processo)
    if linhas is None:
        raise ErroProcessoNaoEncontrado(consulta.cod_processo)

    anos = sorted({l.ano_empenho for l in linhas}, reverse=True)
    ano = consulta.ano_empenho if consulta.ano_empenho is not None else anos[0]
    if ano not in anos:
        raise ErroConsultaDashboard(..., erros=[{"loc": ["query", "ano_empenho"], ...}])

    externos = self._ler_externos(consulta.cod_processo, ano)       # cache LRU + 4 threads
    resumo = resumir_financeiro(linhas, externos.contratos)
    do_ano = sorted((l for l in linhas if l.ano_empenho == ano),
                    key=lambda l: (l.data_emissao or date.min, l.cod_empenho), reverse=True)
    pagina = paginar(do_ano, consulta)
    return RespostaProcessoSei(..., avisos=montar_avisos(linhas, externos, resumo))

def _ler_externos(self, cod, ano):
    chave = (cod, ano)
    if (em_cache := self._lru.obter(chave)) is not None:
        return em_cache
    codigos = variantes_processo(cod)
    futuros = {
        "reservas":    self._executor.submit(self._repo.reservas_do_processo, codigos),
        "contratos":   self._executor.submit(self._repo.contratos_do_processo, codigos, limite=LIMITE_CONTRATOS),
        "liquidacoes": self._executor.submit(self._repo.liquidacoes_do_processo, codigos, ano_empenho=ano, limite=LIMITE_SECAO),
        "compromissos":self._executor.submit(self._repo.compromissos_do_processo, codigos, ano_empenho=ano, limite=LIMITE_SECAO),
    }
    secoes = {nome: tentar(futuro) for nome, futuro in futuros.items()}   # erro vira SecaoIndisponivel
    externos = montar_externos(secoes)
    if todas_disponiveis(externos):
        self._lru.guardar(chave, externos)       # falha parcial não é guardada
    return externos
```

**Pré-condições:** `consulta.cod_processo` tem 16 dígitos; `limite_empenhos` entre 1 e 500.

**Pós-condições:**
- Sem `ano_empenho`, `ano_selecionado` é o maior ano do processo.
- `resumo` é igual para qualquer `ano_empenho`; `empenhos`, `liquidacoes` e `compromissos_a_pagar` são do ano selecionado.
- Σ `processo.anos_empenho[*].X` = `resumo.X` para total, líquido, liquidado e pago, no centavo.
- `empenhos.itens` vem em ordem de `data_emissao` decrescente, depois `cod_empenho` decrescente.
- Uma seção que falha não derruba a resposta: `disponivel=false` e o motivo é um texto fixo.
- No máximo 4 consultas simultâneas ao banco, de todas as requisições juntas (executor compartilhado).

**Invariantes de laço:** nos `futuros`, cada seção é resolvida exatamente uma vez, e uma exceção de uma não cancela as outras.

## Key Functions with Formal Specifications

### `normalizar_processo(texto: str) -> str | None`

**Pré-condição:** nenhuma (aceita qualquer texto).
**Pós-condições:**
- Retorna os 16 dígitos se `texto` tem exatamente 16 dígitos depois de tirar `. - / ` e espaços; senão `None`.
- Idempotente: `normalizar_processo(formatar_numero_sei(c)) == c` para todo `c` de 16 dígitos.

### `variantes_processo(cod16: str) -> tuple[str, str]`

**Pré-condição:** `cod16` tem 16 dígitos.
**Pós-condição:** retorna `(cod16, "NNNN.NNNN/NNNNNNN-N")`, e as duas formas são as únicas que as quatro views usam para o mesmo processo.

### `resumir_financeiro(linhas, contratos) -> ResumoFinanceiro`

**Pré-condições:** `linhas` não vazia; todas do mesmo `cod_processo`.
**Pós-condições:**
- Aplica as regras da tabela do modelo financeiro, só com `Decimal`.
- `valor_contrato is None` se e somente se não há contrato com `valor_atual` plausível.
- `saldo_a_pagar == empenhado_liquido − pago`, e `pressao == valor_contrato − empenhado_liquido` quando há contrato.
- Nenhum `float` no cálculo; a saída passa por `_dinheiro` (2 casas, sem `-0.00`).

### `buscar(...)`: ver o pseudocódigo da busca.

### `CacheLruTtl.obter / guardar`

**Pré-condições:** `maximo ≥ 1`; chaves hasheáveis.
**Pós-condições:** nunca guarda mais de `maximo` entradas; ao exceder, expulsa a menos recentemente usada; entrada vencida não é devolvida e é removida.

## Example Usage

```python
# Serviço (testes e bootstrap)
servico = ServicoDashboardPadrao(
    RepositorioDashboardPsycopg(pool),
    RepositorioProcessosPsycopg(pool),
    ttl_cache_s=1800,
)

resp = servico.buscar_processos(ConsultaProcessos(q="6074.2026/0004731-7", limite=8))
assert resp.itens[0].correspondencia == "numero_exato"
assert resp.total >= len(resp.itens)

det = servico.obter_processo(ConsultaDetalheProcesso(cod_processo="6074202600047317"))
assert det.ano_selecionado == det.processo.anos_empenho[0].ano_empenho
```

```bash
# API no ar
curl -s 'http://127.0.0.1:8000/v1/dashboard/processos?q=instituto&limite=8'
curl -s 'http://127.0.0.1:8000/v1/dashboard/processos/6074202300004302?ano_empenho=2026'
```

```typescript
// ProcessoSei.tsx
const [query, setQuery] = useState('')
const debounced = useDebounce(query, 300)
const busca = useBuscaProcessos(debounced)              // sem requisição com menos de 3 caracteres
const [codSelecionado, setCodSelecionado] = useState<string | null>(null)
const [ano, setAno] = useState<number | null>(null)     // null: o servidor escolhe o mais recente
const detalhe = useDetalheProcesso(codSelecionado, ano)

// 7 cartões: resumo.valor_contrato, total_empenhado, liquidado, anulado, pago, pressao, saldo_a_pagar
// formatBRL(valor) e formatPercent(paraNumero(percentual)); nenhuma soma de dinheiro no front
```

### Mudanças na tela

| Antes | Depois |
|---|---|
| `NOTAS_EMPENHO` (3 notas fixas) | `detalhe.empenhos.itens` (página do ano selecionado, com paginação) |
| 7 cartões fixos (R$ 350.000,00, 51,8% e outros) e barra de 51,8% | `detalhe.resumo`; barra com `percentual_pago` |
| "896 processos catalogados" | `busca.catalogo.total_processos` (3.154 hoje), com texto de carregamento na primeira chamada |
| Tags fixas (`CPM - Políticas`, `33503900`) | `processo.projetos_atividades`, `processo.elementos`, `processo.politicas` |
| "Sem contrato formal cadastrado" fixo | `contratos` (número original, vigência, valor) ou "Sem contrato vinculado" |
| Selo da partição (`fato_empenho_2026`) e `<select>` de 2021 a 2026 | Selo "Ano {ano}" e `<select>` só com `processo.anos_empenho` |
| Credor `selected.fornecedor` | `credor_exibicao` com `cnpj_credor` (ou "CPF protegido (LGPD)" quando não há CNPJ) |
| Objeto sempre presente | Objeto de 2026, ou "Objeto não informado pela fonte nos empenhos de 2021 a 2025" |

Seções novas, recolhidas por padrão: Reservas, Liquidações, Compromissos a pagar e Contratos, cada uma com contagem, aviso de truncamento (`truncado`) e aviso de seção indisponível. O estado de carregamento do detalhe mostra que as liquidações podem levar alguns segundos na primeira abertura.

## Correctness Properties

*Cada propriedade vale para todas as execuções válidas do sistema e é a ponte entre os requisitos e os testes.*

### Property 1: Equivalência de formatos

Para todo `c` de 16 dígitos, `normalizar_processo(formatar_numero_sei(c)) == c`, e a busca por `c`, por `formatar_numero_sei(c)` ou por qualquer subsequência contígua de pelo menos 3 dígitos inclui o processo `c` no conjunto que casa (contado em `total`), se ele existe.

### Property 2: Número exato primeiro

Para todo processo `c` do catálogo, a busca pelo seu número completo devolve `c` como primeiro item, com `correspondencia = "numero_exato"`.

### Property 3: Todo item casa

Para toda consulta `q` válida, cada item devolvido satisfaz a regra da sua `correspondencia`; `len(itens) ≤ limite` e `total ≥ len(itens)`.

### Property 4: Total real

Para toda consulta, `total` é igual ao número de processos do catálogo que casam, independente de `limite`.

### Property 5: Conservação financeira

Para todo processo, `resumo.total_empenhado`, `empenhado_liquido`, `liquidado` e `pago` são iguais à soma dos mesmos campos de `processo.anos_empenho`, no centavo; e `resumo.empenhado_liquido` é igual à soma, por empenho, de `val_empenhado_liquido` (ou `total − anulado` quando nulo).

### Property 6: Identidades derivadas

`saldo_a_pagar = empenhado_liquido − pago`; com contrato, `pressao = valor_contrato − empenhado_liquido`.

### Property 7: Dinheiro como texto

Todo campo monetário da resposta é `null` ou casa com `^-?\d+\.\d{2}$`; nenhum é número JSON.

### Property 8: Sem CPF

Para toda resposta (busca e detalhe) e toda entrada com CPF válido em `credor_exibicao`, `objeto` de empenho, `desc_*` ou `historico_reserva`, nenhuma string da resposta contém CPF válido; e buscar pelos dígitos desse CPF devolve 0 itens por credor. A propriedade vale também para `linhas_sem_processo`. O `objeto` de contrato fica fora dela (ver Property 17).

### Property 9: Uma carga por vez

Com `N ≥ 1` chamadas concorrentes e cache frio, `empenhos_para_catalogo` é chamado exatamente 1 vez. Com snapshot vigente, 0 vezes. Depois do TTL, exatamente 1 vez, e as chamadas concorrentes a ela retornam o snapshot antigo sem esperar.

### Property 10: Falha não envenena o cache

Se a recarga falha, o snapshot anterior continua sendo servido. Se a carga inicial falha, a chamada seguinte tenta de novo (e não devolve erro guardado).

### Property 11: Sentinela fora do catálogo

`000000000000` não aparece em busca nenhuma; o detalhe dele responde 404; `total_processos` conta só os processos de 16 dígitos (3.154 hoje); e, para toda lista de linhas lidas, `total_empenhos + len(linhas_sem_processo)` é igual ao número de linhas, com `linhas_sem_processo` contendo exatamente as linhas cujo `cod_processo` não tem 16 dígitos (nenhuma é descartada).

### Property 12: Ano válido

`ano_empenho` fora de `anos_empenho` responde 422; sem o parâmetro, `ano_selecionado = max(anos_empenho)`.

### Property 13: Teto de contrato

Contrato com `valor_atual` acima de `LIMITE_VALOR_CONTRATO_PLAUSIVEL` sai com `valor_suspeito = true` e não entra em `valor_contrato`.

### Property 14: Degradação por seção

Se a consulta de uma seção sob demanda falha, as outras seções e o resumo continuam corretos, a seção sai com `disponivel = false`, e a resposta incompleta não vai para o cache LRU.

### Property 15: Somente leitura e só `api_smdhc`

As duas rotas são `GET`, dependem de `obter_operador`, e o SQL compilado de cada `consulta_*` só referencia views do schema `api_smdhc`.

### Property 16: Limite do LRU

`CacheLruTtl` nunca guarda mais que `maximo` entradas, e entrada vencida nunca é devolvida.

### Property 17: Objeto de contrato sem alteração

Para todo contrato, `ContratoProcesso.objeto` é igual ao texto devolvido pela view, byte a byte, inclusive quando contém um número que passa na conta do CPF (como "Renavam 00593729072"). Nenhum outro campo de texto de contrato ou de empenho perde a máscara por causa disso.

### Property 18: Emenda preservada no catálogo

Para toda linha lida, `LinhaEmpenho.is_emenda_parlamentar` é igual ao valor de `is_emenda_parlamentar` da linha de origem, inclusive nas `linhas_sem_processo`.


## Error Handling

| Situação | Condição | Resposta | Recuperação |
|---|---|---|---|
| `q` curta | Menos de 3 dígitos ou 3 caracteres | 422 `application/problem+json`, `loc: ["query","q"]` | O front não envia; o usuário digita mais |
| Parâmetro desconhecido ou repetido | Qualquer um fora da lista da rota | 422 (`_conferir_parametros`) | Corrigir a chamada |
| `cod_processo` inválido | Fora de `^[0-9]{16}$` | 422 | Enviar só os dígitos |
| Processo inexistente | 16 dígitos fora do catálogo, ou `000000000000` | 404 `Processo não encontrado` | A tela mostra "Nenhum processo encontrado" |
| `ano_empenho` inválido | Fora dos anos do processo | 422 com os anos válidos | A tela só oferece anos reais |
| Carga inicial do catálogo falha | Banco fora ou `statement_timeout` sem snapshot | 503 `Catálogo de processos indisponível` | Nada é guardado; a próxima chamada tenta de novo |
| Recarga falha com snapshot | Idem, depois do TTL | 200 com o snapshot antigo (aviso no log) | Nova tentativa na chamada seguinte |
| Seção sob demanda falha | Timeout em `vw_liquidacao`, por exemplo | 200, seção com `disponivel=false` | Resposta parcial fora do LRU; o front mostra "Seção indisponível. Tente novamente" |
| Sem credencial de leitura | `servico_dashboard` ou repositório de processos ausente | 503 (já existe) | Configurar `SMDHC_DB_LEITURA_*` |
| Valor monetário não finito | `NaN` ou `Infinity` na fonte | 500 `Dados inconsistentes na fonte` (já existe) | Corrigir a fonte |

## Testing Strategy

### Testes unitários (`tests/contrato/test_dashboard_processos.py`, no estilo de `test_dashboard.py`)

- Fake em memória de `RepositorioProcessos`, com contador de chamadas por método e `relogio` controlável.
- Rotas: só `GET`, dependem de `obter_operador`, OpenAPI documenta 404, 422 e 503.
- Normalização e formatação (formatado, dígitos, com espaços, 12 dígitos, texto).
- Catálogo: sentinela fora do índice e da busca, mas guardada em `linhas_sem_processo` (nenhuma linha descartada: `total_empenhos + len(linhas_sem_processo)` = linhas lidas; `total_processos` não muda), máscara de CPF em credor, objeto de empenho e PA (inclusive nas linhas sem processo), texto de busca sem CPF, `is_emenda_parlamentar` copiada para `LinhaEmpenho`.
- Contrato: `objeto` com "Renavam 00593729072" sai idêntico ao da view (sem `[CPF protegido]`), enquanto a descrição do PA de emenda, o `credor_exibicao` e o `historico_reserva` da mesma resposta continuam mascarados.
- Busca: cada camada de correspondência, ordem, `limite`, `total`, consulta curta (422), consulta vazia (`recentes`).
- Resumo: empenhado líquido com coluna nula e com coluna diferente da conta, restos nulos, contrato com valor suspeito, ausência de contrato, saldo negativo.
- Detalhe: ano padrão, ano inválido, paginação de empenhos, 404, seção indisponível e resposta parcial fora do LRU.
- Cache: TTL com relógio falso; 20 threads com cache frio chamam `carregar` uma vez (com `threading.Barrier`); uma thread recarrega depois do TTL enquanto as outras recebem o snapshot antigo; falha na recarga mantém o antigo; falha na carga inicial não é guardada; LRU expulsa a menos usada.
- SQL: cada `consulta_*` compila, só referencia `api_smdhc`, usa `IN` com parâmetros e `LIMIT` parametrizado; as consultas de seção têm função de janela.
- Configuração: `SMDHC_DASHBOARD_CACHE_TTL_S` no `.env.example` e na documentação; `bootstrap` liga o repositório de processos ao pool de leitura.
- Arquitetura (`tests/arquitetura/test_camadas.py`): `PROIBICOES` ganha `smdhc_etl.services.dashboard_processos` no conjunto da regra do `schema_dw`, na mesma alteração que o `pyproject.toml`. `test_proibicoes_seguem_o_plano` e `test_lint_imports_mantem_todos_os_contratos` precisam passar.
- SQL do catálogo: `consulta_empenhos_catalogo` seleciona exatamente as 25 colunas da lista (inclui `is_emenda_parlamentar`; não inclui `num_contrato`, `val_a_liquidar` nem `val_a_pagar`).

### Testes baseados em propriedades

**Biblioteca:** Hypothesis (já usada no repositório, ver `.hypothesis/`).

- Propriedades 1 a 6, 8, 11 (parte da conservação de linhas), 16, 17 e 18 com estratégias de `cod_processo` (16 dígitos), listas de `LinhaEmpenho` com `Decimal` de 2 casas (inclusive nulos nas colunas opcionais) e nomes com CPF válido gerado por dígito verificador.
- A conservação financeira (propriedade 5) compara o resumo com uma soma de referência escrita no teste com `Decimal`.

### Verificação com o banco real (fora da suíte, só leitura)

Script descartável (não versionado) que usa o login de leitura e confere, imprimindo só contagens:
- Cache frio em cerca de 7 a 8 s; busca com cache quente abaixo de 1 s em 20 repetições (critério de conclusão da etapa).
- `catalogo.total_processos = 3154`, `empenhos_sem_processo = 514` (igual a `len(linhas_sem_processo)`) e `total_empenhos + empenhos_sem_processo = 44083`.
- O contrato com "Renavam 00593729072" sai com o `objeto` original.
- Detalhe de um processo pequeno (`6074202300004302`, 2 empenhos de 2026): `total_empenhado` R$ 113.260,08 e contrato de mesmo valor.
- Detalhe do maior processo (19.129 empenhos): resposta com `truncado = true` nas liquidações e nos compromissos, sem estourar o `statement_timeout`.
- Nenhum CPF válido em 100 respostas de busca e de detalhe (varredura com `cpf_valido`), exceto o `objeto` de contrato, que a varredura ignora de propósito.

### Front-end

O front não tem executor de testes (`package.json` sem `test`). A verificação é `npx tsc --noEmit`, `npm run build` e `npm run lint` sem erro novo nos arquivos alterados, mais teste manual com a API e o Next no ar: digitar com debounce (uma requisição por pausa), escolher um processo, trocar o ano, ver os estados de carregamento, vazio e erro, e conferir que nenhuma string fixa antiga restou (`grep` por `NOTAS_EMPENHO`, `896`, `partitions`).

## Performance Considerations

- **Cache frio:** uma consulta de cerca de 7 s (30 colunas, medido) mais 1 s para máscara e índice. O `statement_timeout` é de 30 s, então há folga de 4 vezes. Só a primeira requisição paga; a abertura da tela dispara essa chamada.
- **Busca quente:** varredura linear sobre 3.154 processos, de 0,3 a 0,8 ms medidos. A latência da requisição fica dominada pelo HTTP e pelo proxy do Next.
- **Detalhe:** o resumo e a tabela de empenhos vêm da memória. Liquidações (2,6 a 3,6 s) e compromissos (1,2 a 1,6 s) rodam em paralelo, então um detalhe frio leva cerca de 3,6 s. O mesmo processo e ano, aberto de novo dentro do TTL, vem do LRU (64 entradas).
- **Conexões:** o executor compartilhado de 4 threads limita o uso do pool de leitura (máximo de 10 conexões) a 4 consultas de detalhe mais 1 carga do catálogo.
- **Memória:** 50 a 80 MB por processo da API para o catálogo, já com as 514 linhas de `linhas_sem_processo` (a medição cobriu as 44.083 linhas) e com 25 colunas em vez das 27 medidas. As linhas são `NamedTuple` e as strings repetidas são internadas.
- **Recarga:** depois do TTL (padrão 1.800 s), uma requisição por TTL paga a recarga de cerca de 8 s; as outras seguem com o snapshot antigo.

## Security Considerations

- Nenhum valor vindo do cliente chega ao SQL como texto: `q` é usada só em memória; `cod_processo` passa por regex de 16 dígitos e por `variantes_processo`; `ano_empenho`, `limite` e códigos entram como parâmetros do SQLAlchemy.
- **LGPD (decisão P2 = B, etapa 2B):** a máscara roda uma vez, na construção do snapshot, sobre `credor_exibicao` (`mascarar_nome_credor`) e sobre os textos livres (`objeto` de empenho, `desc_*`, `historico_reserva`) com `mascarar_json`. Isso vale também para as `linhas_sem_processo`, que ficam no snapshot já mascaradas. Como o índice de busca é montado depois da máscara, buscar pelos dígitos de um CPF não encontra nada.
- **Exceção: `objeto` de contrato.** `ContratoProcesso.objeto` sai como a view o entrega, sem `mascarar_json`. A regra é a mesma do `ServicoLeitura`: `services/leitura.py` deixa `objeto` de fora do mascaramento de propósito, porque o campo traz Renavam e número de processo de 11 dígitos, e um Renavam já passa na conta do CPF. Há hoje um contrato com "Renavam 00593729072" que viraria "[CPF protegido]", um falso positivo que estragaria o dado. O custo da exceção é que um CPF real escrito no objeto de um contrato sairia sem máscara, o mesmo risco que a API já aceita nas rotas genéricas. Não há índice nem busca sobre o objeto de contrato, então ele não vira caminho para descobrir CPF por consulta. Os demais campos mascarados não mudam.
- `cnpj_credor` já sai das views só com 14 dígitos. `numero_documento` e `numero_sei` do compromisso são número de fatura e de documento, e ficam sem máscara de propósito (regra do plano, 0 coincidências com os CPFs de credores).
- Credor sem CNPJ aparece como "Pessoa Fisica" (regra do banco); a tela mostra "CPF protegido (LGPD)".
- Sem log de `q` nem de payload; os erros de seção viram texto fixo, sem a mensagem da exceção (que pode trazer SQL).
- A API continua só `GET`, sem CORS (o navegador fala com o Next, que repassa por `rewrites`), no `127.0.0.1`.

## Dependencies

- **Etapa 5 concluída** (commit `1d08dd8`): `ServicoDashboardPadrao`, `RepositorioDashboardPsycopg`, router `/v1/dashboard`, `_conferir_parametros`, `Dinheiro`, `Percentual`, `_dinheiro`, `_percentual`, `_texto_publico`, `ErroConsultaDashboard`.
- **Etapa 2B** (`utils/lgpd.py`): `mascarar_nome_credor`, `mascarar_json`, `cpf_valido`.
- **Etapa 2 do front:** `formatBRL`, `formatPercent`, `paraNumero`, `ErroApi`, `request`, `openapi-typescript`.
- Bibliotecas já presentes: FastAPI, Pydantic v2, SQLAlchemy Core, psycopg 3, Hypothesis. Nenhuma dependência nova no Python nem no front.

## Decisões e premissas para confirmar

| # | Decisão | Alternativa | Por que escolhi esta |
|---|---|---|---|
| D1 | `000000000000` é "sem processo" e fica fora do catálogo de processos (busca, detalhe e `total_processos`); as linhas ficam em `linhas_sem_processo` e o número aparece em `empenhos_sem_processo` | Tratar como um processo | 514 empenhos de um único "credor" (Pessoa Fisica) não formam um processo SEI |
| D2 | Liquidações e compromissos sob demanda, com LRU de 64 entradas, e não no cache do catálogo | Cachear as 256.932 liquidações e 92.396 compromissos | Cerca de 350 mil linhas a mais em memória, e cada carga custa 2,6 e 1,4 s por consulta; o detalhe frio de 3,6 s é aceitável |
| D3 | Dois módulos de apoio novos (`services/dashboard_processos.py` e `utils/cache_ttl.py`) | Tudo nos três módulos da etapa 5 | `services/dashboard.py` já tem 909 linhas; os pontos de entrada continuam nos três módulos |
| D4 | TTL padrão de 1.800 s, configurável por `SMDHC_DASHBOARD_CACHE_TTL_S` | 900 ou 3.600 s | Os dados mudam a cada carga do ETL; mais curto repete uma consulta de 7 s sem ganho |
| D5 | `valor_atual` do contrato = principal + aditamentos + reajustes − anulação, com teto de R$ 10 bi | Usar só `valor_principal` | `valor_total` é sempre nulo; `valor_anulacao` é positivo nos 200 contratos que o têm. **Confirmar a fórmula com quem conhece o cadastro de contratos** |
| D6 | `empenhado_liquido` usa a coluna da view quando existe, senão `total − anulado` | Sempre `total − anulado` | A coluna do SOF_API difere da conta em 1.770 empenhos (−R$ 74,2 mi no total). **Confirmar qual significado vale para a prestação de contas** |
| D7 | A lista de liquidações não é somada | Somar `val_transacao` | A soma no SOF_API (R$ 5,0 bi) é o dobro dos liquidados nos empenhos; o significado de `val_transacao` nessa origem não está documentado |
| D8 | Consulta vazia devolve os processos mais recentes (`recentes`) | 422 | A tela precisa de `catalogo.total_processos` ao abrir, sem criar um endpoint a mais |
| D9 | Caminho só com 16 dígitos | Aceitar o formato com barras | `%2F` é decodificado pelo Starlette e quebraria a rota |
| D10 | Busca por objeto cobre só 2026 | Buscar também na descrição do PA | `objeto` é nulo de 2021 a 2025 na fonte; a tela avisa. A descrição do PA fica fora para não duplicar a busca por texto |
| D11 | Aviso na tela quando `saldo_a_pagar` é negativo | Truncar em zero | No SOF_API o pago pode passar do liquidado; esconder o sinal esconderia o problema |

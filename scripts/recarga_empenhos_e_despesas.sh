#!/usr/bin/env bash
# =============================================================================
# recarga_empenhos_e_despesas.sh : recarga pós-ajustes (Opção A + TransformadorEmpenhosSof
#                                  + despesas por dotação 2021–2026)
#
# Passos (nesta ordem):
#   1. API-SOF: empenhos de 2021-09 a 2021-12 (Opção A recupera os ~916 empenhos após a
#      página 64 do órgão 34 e já grava sk_funcao e sk_natureza_despesa)
#   2. API-SOF: liquidacoes e compromissosPagar de 2021-12 (cobre os empenhos recuperados)
#   3. API-SOF: empenhos restantes (2021-01..08 e 2022–2026) para preencher sk_funcao e
#      sk_natureza_despesa em todo o histórico (pode desligar com RECARREGAR_HISTORICO_EMPENHOS=0)
#   4. API-SOF: despesas por dotação de 2021 a 2025 (combinações derivadas dos empenhos da
#      API-SOF) e 2026 (combinações derivadas do CSV PAINEL_DOTACOES)
#   5. API-SOF: credores (só roda se houver CNPJ de 14 dígitos ainda inferido em d_credor)
#
# Uso:
#   DRY_RUN=1 scripts/recarga_empenhos_e_despesas.sh     só mostra os comandos
#   scripts/recarga_empenhos_e_despesas.sh               executa
# =============================================================================
set -uo pipefail

RAIZ="${RAIZ:-/home/ubuntu/painel_orcamentario}"
BASE_LOG="${BASE_LOG:-$HOME/logs_smdhc/recarga_empenhos_e_despesas}"
DRY_RUN="${DRY_RUN:-0}"
RECARREGAR_HISTORICO_EMPENHOS="${RECARREGAR_HISTORICO_EMPENHOS:-1}"
ANOS_DESPESAS="${ANOS_DESPESAS:-2021 2022 2023 2024 2025 2026}"
MES_MAX_2026="${MES_MAX_2026:-11}"

# Velocidade segura medida no gateway da PMSP (sem HTTP 429).
export SMDHC_SOF_API_CONCORRENCIA="${SMDHC_SOF_API_CONCORRENCIA:-8}"
export SMDHC_SOF_API_REQUISICOES_POR_SEGUNDO="${SMDHC_SOF_API_REQUISICOES_POR_SEGUNDO:-8}"
export SMDHC_SOF_API_TIMEOUT_S="${SMDHC_SOF_API_TIMEOUT_S:-60}"

FUSO="America/Sao_Paulo"
CLI="$RAIZ/.venv/bin/smdhc-etl"
PY="$RAIZ/.venv/bin/python"
DIR_PASSOS="$BASE_LOG/passos"
declare -A RESULTADO=()
ORDEM=()

agora() { TZ="$FUSO" date '+%F %T'; }
log() { echo "[$(agora)] $*" | tee -a "$BASE_LOG/execucao.log"; }

passo() { # id comando...
    local id=$1 rc inicio
    shift
    ORDEM+=("$id")
    if [[ "$DRY_RUN" == 1 ]]; then
        printf '%-30s %s\n' "$id" "$*"
        RESULTADO[$id]=DRY_RUN
        return 0
    fi
    log ">> [$id] $*"
    inicio=$SECONDS
    "$@" >> "$DIR_PASSOS/$id.log" 2>&1
    rc=$?
    case $rc in
        0) RESULTADO[$id]=OK ;;
        3) RESULTADO[$id]=PARCIAL ;;
        *) RESULTADO[$id]="FALHA($rc)" ;;
    esac
    log "<< [$id] ${RESULTADO[$id]} em $(( SECONDS - inicio ))s $(grep -E '"(id_carga|qtd_requisicoes|qtd_linhas_inseridas|qtd_linhas_rejeitadas)":' "$DIR_PASSOS/$id.log" | tail -n 4 | tr -d ' \n')"
    return $rc
}

mkdir -p "$DIR_PASSOS"
exec 9> "$BASE_LOG/.lock"
flock -n 9 || { echo "Já existe uma execução em andamento ($BASE_LOG/.lock)." >&2; exit 1; }

log "Início. Concorrência=$SMDHC_SOF_API_CONCORRENCIA, req/s=$SMDHC_SOF_API_REQUISICOES_POR_SEGUNDO, timeout=${SMDHC_SOF_API_TIMEOUT_S}s"
if [[ "$DRY_RUN" != 1 ]]; then
    "$CLI" verificar-banco > "$DIR_PASSOS/preflight.log" 2>&1 \
        || { log "verificar-banco falhou; veja $DIR_PASSOS/preflight.log"; exit 1; }
    "$PY" - << 'PYEOF' >> "$DIR_PASSOS/preflight.log" 2>&1 || { log "API-SOF inacessível no momento (veja $DIR_PASSOS/preflight.log). Abortando antes de abrir cargas."; exit 1; }
import httpx
from smdhc_etl.config import carregar_configuracao

cfg = carregar_configuracao()
headers = {"Authorization": f"Bearer {cfg.token_sof()}", "Accept": "application/json"}
r = httpx.get(
    f"{cfg.sof_api_base_url}/empresas",
    params={"anoExercicio": "2026", "codEmpresa": cfg.escopo_empresa, "numPagina": "1"},
    headers=headers,
    timeout=15.0,
)
r.raise_for_status()
print(f"Preflight API-SOF OK (HTTP {r.status_code})")
PYEOF
fi

# 1. API-SOF: empenhos 2021-09 a 2021-12 (Opção A recupera a página 64 do órgão 34)
for mes in 9 10 11 12; do
    passo "$(printf 'empenhos-2021-%02d' "$mes")" \
        "$CLI" carregar sof --endpoint empenhos --ano 2021 --mes "$mes"
done

# 2. API-SOF: liquidações e compromissosPagar de 2021-12 (para os empenhos recuperados)
passo liquidacoes-2021-12 "$CLI" carregar sof --endpoint liquidacoes --ano 2021 --mes 12
passo compromissos-2021-12 "$CLI" carregar sof --endpoint compromissosPagar --ano 2021 --mes 12

# 3. API-SOF: empenhos restantes (2021-01..08 e 2022–2026) com sk_funcao e sk_natureza_despesa
if [[ "$RECARREGAR_HISTORICO_EMPENHOS" == 1 ]]; then
    for mes in $(seq 1 8); do
        passo "$(printf 'empenhos-2021-%02d' "$mes")" \
            "$CLI" carregar sof --endpoint empenhos --ano 2021 --mes "$mes"
    done
    for ano in 2022 2023 2024 2025 2026; do
        mes_fim=12
        [[ "$ano" == 2026 ]] && mes_fim="$MES_MAX_2026"
        for mes in $(seq 1 "$mes_fim"); do
            passo "$(printf 'empenhos-%d-%02d' "$ano" "$mes")" \
                "$CLI" carregar sof --endpoint empenhos --ano "$ano" --mes "$mes"
        done
    done
fi

# 4. API-SOF: despesas por dotação (2021–2025 via empenhos da API-SOF; 2026 via CSV PAINEL_DOTACOES)
for ano in $ANOS_DESPESAS; do
    mes_fim=12
    [[ "$ano" == 2026 ]] && mes_fim="$MES_MAX_2026"
    for mes in $(seq 1 "$mes_fim"); do
        passo "$(printf 'despesas-%d-%02d' "$ano" "$mes")" \
            "$CLI" carregar sof --endpoint despesas --ano "$ano" --mes "$mes"
    done
done

# 5. API-SOF: credores (só se houver CNPJ de 14 dígitos ainda inferido em d_credor)
if [[ "$DRY_RUN" == 1 ]]; then
    passo credores "$CLI" carregar sof --endpoint credores --ano 2026
else
    pendentes_cnpj=$("$PY" - << 'PYEOF'
from smdhc_etl.config import carregar_configuracao
from smdhc_etl.db.pools import criar_pool_escrita
from smdhc_etl.db.repositorios.consultas import RepositorioConsultasPsycopg

cfg = carregar_configuracao()
with criar_pool_escrita(cfg) as pool:
    print(len(RepositorioConsultasPsycopg(lambda: pool).credores_inferidos()))
PYEOF
    )
    if [[ "${pendentes_cnpj:-0}" -gt 0 ]]; then
        log "Encontrados $pendentes_cnpj CNPJ(s) inferido(s); carregando credores."
        passo credores "$CLI" carregar sof --endpoint credores --ano 2026
    else
        ORDEM+=(credores)
        RESULTADO[credores]="PULADO (0 CNPJs inferidos pendentes)"
        log "-- [credores] pulado: 0 CNPJs inferidos pendentes."
    fi
fi

[[ "$DRY_RUN" == 1 ]] && exit 0
log "===== RESUMO ====="
falhas=0
for id in "${ORDEM[@]}"; do
    log "  $id: ${RESULTADO[$id]}"
    [[ "${RESULTADO[$id]}" == OK || "${RESULTADO[$id]}" == PARCIAL || "${RESULTADO[$id]}" == PULADO* ]] \
        || falhas=$(( falhas + 1 ))
done
log "Logs por passo: $DIR_PASSOS"
exit $(( falhas > 0 ? 1 : 0 ))

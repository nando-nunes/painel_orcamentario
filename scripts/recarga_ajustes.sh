#!/usr/bin/env bash
# =============================================================================
# recarga_ajustes.sh : recarga do que faltou na carga completa de 17-19/11/2026
#
# Passos (nesta ordem):
#   1. Painel: empenhos (CSV inteiro)
#   2. Painel: liquidações, só as linhas com ANO_EPH >= ANO_MINIMO_LIQUIDACOES (2021)
#      (uma cópia filtrada do CSV é gerada em $BASE_LOG; o original não é alterado)
#   3. API-SOF: liquidacoes 2024, 2023 e 2021, com downloads simultâneos
#   4. API-SOF: credores (completa os credores que os passos anteriores só inferiram)
#
# Uso:
#   DRY_RUN=1 ./recarga_ajustes.sh   só mostra os comandos
#   ./recarga_ajustes.sh             executa
# Cada passo grava o próprio log em $BASE_LOG/passos; um passo que falha não interrompe os
# seguintes (a liquidação do Painel só roda se o empenho do Painel tiver entrado).
# =============================================================================
set -uo pipefail

RAIZ="${RAIZ:-/home/ubuntu/painel_orcamentario}"
DIR_CSV="${DIR_CSV:-$RAIZ/referencias/CSVs Ingestão de Dados}"
BASE_LOG="${BASE_LOG:-$HOME/logs_smdhc/recarga_ajustes}"
ANO_MINIMO_LIQUIDACOES="${ANO_MINIMO_LIQUIDACOES:-2021}"
ANOS_LIQUIDACOES="${ANOS_LIQUIDACOES:-2024 2023 2021}"
DRY_RUN="${DRY_RUN:-0}"

# Velocidade da API-SOF. Medido em 19/11/2026: o gateway devolve HTTP 429 a rajadas sem
# espaçamento, mas aceitou 8 requisições por segundo espaçadas sem nenhum 429.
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

achar_csv() {
    find "$DIR_CSV" -maxdepth 1 -type f -iname "gestao_orcamentaria_$1*.csv" \
        -printf '%T@\t%p\n' 2> /dev/null | sort -rn | head -n 1 | cut -f 2-
}

passo() { # id comando...
    local id=$1 rc inicio
    shift
    ORDEM+=("$id")
    if [[ "$DRY_RUN" == 1 ]]; then
        printf '%-26s %s\n' "$id" "$*"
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

csv_emp=$(achar_csv empenhos)
csv_liq=$(achar_csv liquidacoes)
[[ -n "$csv_emp" && -n "$csv_liq" ]] || { echo "CSVs de empenhos/liquidações não encontrados em $DIR_CSV" >&2; exit 1; }
data_emp=$(TZ="$FUSO" date -r "$csv_emp" +%F)
data_liq=$(TZ="$FUSO" date -r "$csv_liq" +%F)
csv_liq_filtrado="$BASE_LOG/gestao_orcamentaria_liquidacoes_desde_${ANO_MINIMO_LIQUIDACOES}.csv"

log "Início. Concorrência=$SMDHC_SOF_API_CONCORRENCIA, req/s=$SMDHC_SOF_API_REQUISICOES_POR_SEGUNDO, timeout=${SMDHC_SOF_API_TIMEOUT_S}s"
if [[ "$DRY_RUN" != 1 ]]; then
    "$CLI" verificar-banco > "$DIR_PASSOS/preflight.log" 2>&1 \
        || { log "verificar-banco falhou; veja $DIR_PASSOS/preflight.log"; exit 1; }
fi

# 1. Painel: empenhos
passo painel-empenhos "$CLI" carregar painel "$csv_emp" \
    --endpoint PAINEL_EMPENHOS --data-extracao "$data_emp"
rc_emp=$?

# 2. Painel: liquidações a partir de ANO_MINIMO_LIQUIDACOES (filtro por ANO_EPH)
if [[ "$DRY_RUN" != 1 ]]; then
    "$PY" - "$csv_liq" "$csv_liq_filtrado" "$ANO_MINIMO_LIQUIDACOES" << 'PYEOF' 2>&1 | tee -a "$BASE_LOG/execucao.log"
import csv, sys
origem, destino, ano_minimo = sys.argv[1], sys.argv[2], int(sys.argv[3])
with open(origem, encoding="utf-8-sig", newline="") as fe, \
     open(destino, "w", encoding="utf-8", newline="") as fs:
    leitor = csv.reader(fe, delimiter=";", quotechar='"')
    escritor = csv.writer(fs, delimiter=";", quotechar='"', lineterminator="\r\n")
    cabecalho = next(leitor)
    escritor.writerow(cabecalho)
    i_ano = cabecalho.index("ANO_EPH")
    total = mantidas = 0
    for linha in leitor:
        total += 1
        if linha[i_ano].strip().isdigit() and int(linha[i_ano]) >= ano_minimo:
            escritor.writerow(linha)
            mantidas += 1
print(f"Filtro ANO_EPH >= {ano_minimo}: {mantidas} de {total} linhas -> {destino}")
PYEOF
fi
if [[ "$DRY_RUN" == 1 || $rc_emp -eq 0 || $rc_emp -eq 3 ]]; then
    passo painel-liquidacoes "$CLI" carregar painel "$csv_liq_filtrado" \
        --endpoint PAINEL_LIQUIDACOES --data-extracao "$data_liq"
else
    ORDEM+=(painel-liquidacoes)
    RESULTADO[painel-liquidacoes]="PULADO (empenhos do Painel não entraram)"
    log "-- [painel-liquidacoes] pulado: o Painel de empenhos não entrou."
fi

# 3. API-SOF: liquidações dos anos com requisições que falharam
for ano in $ANOS_LIQUIDACOES; do
    passo "liquidacoes-$ano" "$CLI" carregar sof --endpoint liquidacoes --ano "$ano" --mes 12
done

# 4. API-SOF: credores
passo credores "$CLI" carregar sof --endpoint credores --ano 2026

[[ "$DRY_RUN" == 1 ]] && exit 0
log "===== RESUMO ====="
falhas=0
for id in "${ORDEM[@]}"; do
    log "  $id: ${RESULTADO[$id]}"
    [[ "${RESULTADO[$id]}" == OK || "${RESULTADO[$id]}" == PARCIAL ]] || falhas=$(( falhas + 1 ))
done
log "Logs por passo: $DIR_PASSOS"
exit $(( falhas > 0 ? 1 : 0 ))

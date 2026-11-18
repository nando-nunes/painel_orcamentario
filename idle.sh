#!/usr/bin/env bash
# =============================================================================
# carga_completa.sh : carga histórica completa do DW SMDHC (2026 até 2021)
#
# Ordem (segue ORDEM_EXECUCAO do projeto):
#   0. pré-voo: verificar-banco e um teste de autenticação na API-SOF
#   1. itensDespesa, de ANO_INICIO até ANO_FIM (os catálogos já estão carregados)
#   2. Painel (CSV): dotações -> reservas -> empenhos -> liquidações
#   3. Para cada ano, do mais recente ao mais antigo:
#        meses (último -> 1): empenhos, despesas, despesasCredor, movimentosReceita
#        fechamento do ano:   contratos -> liquidacoes -> compromissosPagar -> credoresDeContrato
#      (liquidacoes, compromissosPagar e credoresDeContrato são por empenho/contrato e rodam
#       só uma vez por ano, a partir do último mês: o empenho do último mês acumula o ano)
#   4. credores (por último: completa os credores que as etapas anteriores só inferiram)
#
# Uso:
#   DRY_RUN=1 ./carga_completa.sh        só lista o plano e os comandos (não toca no banco)
#   ./carga_completa.sh                  executa
#   REINICIAR=1 ./carga_completa.sh      ignora o estado salvo e refaz tudo
#
# Parar com segurança: touch "$BASE_LOG/PARAR"  (termina o passo atual e encerra)
# Retomar: rode de novo; os passos concluídos (OK ou PARCIAL) são pulados.
# =============================================================================
set -uo pipefail

RAIZ="${RAIZ:-/home/ubuntu/painel_orcamentario}"
DIR_CSV="${DIR_CSV:-$RAIZ/referencias/CSVs Ingestão de Dados}"
BASE_LOG="${BASE_LOG:-$HOME/logs_smdhc/carga_completa}"

ANO_INICIO="${ANO_INICIO:-2026}"
ANO_FIM="${ANO_FIM:-2021}"
DATA_EXTRACAO="${DATA_EXTRACAO:-}"            # AAAA-MM-DD; vazio = data de modificação do CSV

TIMEOUT_PASSO="${TIMEOUT_PASSO:-21600}"       # segundos por passo (6 h)
RODADAS_RETRY="${RODADAS_RETRY:-2}"           # passadas extras sobre os passos que falharam
ESPERA_RETRY="${ESPERA_RETRY:-900}"           # segundos antes de cada passada extra
LIMITE_FALHAS_SEGUIDAS="${LIMITE_FALHAS_SEGUIDAS:-6}"
PAUSA_DISJUNTOR="${PAUSA_DISJUNTOR:-1800}"    # pausa depois de muitas falhas seguidas
DISJUNTORES_MAX="${DISJUNTORES_MAX:-3}"       # pausas seguidas sem nenhum sucesso antes de abortar
REINICIAR="${REINICIAR:-0}"
DRY_RUN="${DRY_RUN:-0}"

FUSO="America/Sao_Paulo"
CLI="$RAIZ/.venv/bin/smdhc-etl"
ESTADO="$BASE_LOG/estado.tsv"
PARAR="$BASE_LOG/PARAR"

LOG_PRINCIPAL=""
DIR_PASSOS=""
INTERROMPIDO=0
ABORTAR=0
FALHAS_SEGUIDAS=0
DISJUNTORES=0
PENDENTES=0
RESULTADO=""
CODIGO=0
CMD=()

declare -A ST=()
declare -a P_ID=() P_DESC=() P_TIPO=() P_END=() P_ANO=() P_MES=() P_ARQ=() P_DATA=() P_REQ=()

# --- utilitários --------------------------------------------------------------------------------

agora() { TZ="$FUSO" date '+%F %T'; }

log() {
    local msg
    msg="[$(agora)] $*"
    echo "$msg"
    if [[ -n "$LOG_PRINCIPAL" ]]; then
        echo "$msg" >> "$LOG_PRINCIPAL"
    fi
}

fatal() {
    log "ERRO FATAL: $*"
    exit 1
}

parou() {
    (( INTERROMPIDO )) || (( ABORTAR )) || [[ -e "$PARAR" ]]
}

dormir_interrompivel() {
    local restante=$1
    while (( restante > 0 )) && ! parou; do
        sleep $(( restante < 10 ? restante : 10 ))
        restante=$(( restante - 10 ))
    done
}

classificar() {
    case "$1" in
        0) echo OK ;;
        3) echo PARCIAL ;;
        2) echo INVALIDO ;;
        124 | 137) echo TIMEOUT ;;
        130 | 143) echo INTERROMPIDO ;;
        *) echo FALHA ;;
    esac
}

concluido() {
    local s="${ST[$1]:-}"
    [[ "$s" == OK || "$s" == PARCIAL ]]
}

achar_csv() {
    find "$DIR_CSV" -maxdepth 1 -type f -iname "gestao_orcamentaria_$1*.csv" \
        -printf '%T@\t%p\n' 2> /dev/null | sort -rn | head -n 1 | cut -f 2-
}

data_do_arquivo() {
    if [[ -n "$DATA_EXTRACAO" ]]; then
        echo "$DATA_EXTRACAO"
    else
        TZ="$FUSO" date -r "$1" +%F
    fi
}

ultimo_mes() {
    local ano=$1 ano_atual mes_atual
    ano_atual=$(TZ="$FUSO" date +%Y)
    mes_atual=$(( 10#$(TZ="$FUSO" date +%m) ))
    if (( ano > ano_atual )); then
        echo 0
    elif (( ano == ano_atual )); then
        echo "$mes_atual"
    else
        echo 12
    fi
}

# --- plano --------------------------------------------------------------------------------------

add_sof() { # id descrição endpoint ano mes requer
    P_ID+=("$1"); P_DESC+=("$2"); P_TIPO+=(sof); P_END+=("$3"); P_ANO+=("$4")
    P_MES+=("$5"); P_ARQ+=(""); P_DATA+=(""); P_REQ+=("$6")
}

add_painel() { # id descrição endpoint arquivo data requer
    P_ID+=("$1"); P_DESC+=("$2"); P_TIPO+=(painel); P_END+=("$3"); P_ANO+=("")
    P_MES+=(""); P_ARQ+=("$4"); P_DATA+=("$5"); P_REQ+=("$6")
}

montar_plano() {
    local csv_dot csv_res csv_emp csv_liq data_dot comp_painel ano ult mes ss req

    csv_dot=$(achar_csv dotacoes)
    csv_res=$(achar_csv reservas)
    csv_emp=$(achar_csv empenhos)
    csv_liq=$(achar_csv liquidacoes)
    for par in "dotacoes:$csv_dot" "reservas:$csv_res" "empenhos:$csv_emp" "liquidacoes:$csv_liq"; do
        if [[ -z "${par#*:}" ]]; then
            fatal "CSV do Painel '${par%%:*}' não encontrado em: $DIR_CSV"
        fi
    done
    data_dot=$(data_do_arquivo "$csv_dot")
    comp_painel="${data_dot:0:7}"

    # 1. catálogo de itens de despesa (depende de subElementos, já carregado)
    for (( ano = ANO_INICIO; ano >= ANO_FIM; ano-- )); do
        add_sof "itens-$ano" "itensDespesa $ano" itensDespesa "$ano" "" ""
    done

    # 2. Painel: dotações -> reservas e empenhos -> liquidações
    add_painel painel-dotacoes "Painel: dotações" PAINEL_DOTACOES "$csv_dot" "$data_dot" ""
    add_painel painel-reservas "Painel: reservas" PAINEL_RESERVAS "$csv_res" \
        "$(data_do_arquivo "$csv_res")" painel-dotacoes
    add_painel painel-empenhos "Painel: empenhos" PAINEL_EMPENHOS "$csv_emp" \
        "$(data_do_arquivo "$csv_emp")" painel-dotacoes
    add_painel painel-liquidacoes "Painel: liquidações" PAINEL_LIQUIDACOES "$csv_liq" \
        "$(data_do_arquivo "$csv_liq")" painel-empenhos

    # 3. API-SOF por ano, do mais recente ao mais antigo
    for (( ano = ANO_INICIO; ano >= ANO_FIM; ano-- )); do
        ult=$(ultimo_mes "$ano")
        if (( ult == 0 )); then
            continue
        fi
        for (( mes = ult; mes >= 1; mes-- )); do
            ss=$(printf '%04d-%02d' "$ano" "$mes")
            req=""
            if [[ "$ss" == "$comp_painel" ]]; then
                req="painel-dotacoes" # despesas é refinada pelas dotações do Painel
            fi
            add_sof "empenhos-$ss" "empenhos $ss" empenhos "$ano" "$mes" ""
            add_sof "despesas-$ss" "despesas $ss" despesas "$ano" "$mes" "$req"
            add_sof "despesasCredor-$ss" "despesasCredor $ss" despesasCredor "$ano" "$mes" "$req"
            add_sof "movimentosReceita-$ss" "movimentosReceita $ss" movimentosReceita \
                "$ano" "$mes" ""
        done
        ss=$(printf '%04d-%02d' "$ano" "$ult")
        add_sof "contratos-$ano" "contratos $ano" contratos "$ano" "" ""
        add_sof "liquidacoes-$ano" "liquidacoes $ano (a partir de $ss)" liquidacoes \
            "$ano" "$ult" "empenhos-$ss"
        add_sof "compromissosPagar-$ano" "compromissosPagar $ano (a partir de $ss)" \
            compromissosPagar "$ano" "$ult" "empenhos-$ss"
        add_sof "credoresDeContrato-$ano" "credoresDeContrato $ano" credoresDeContrato \
            "$ano" "" "contratos-$ano"
    done

    # 4. credores: roda por último, fora das passadas (ver principal)
    add_sof "credores-final" "credores (completa os credores inferidos)" credores \
        "$ANO_INICIO" "" ""
}

montar_cmd() {
    local i=$1
    CMD=("$CLI" carregar)
    if [[ "${P_TIPO[$i]}" == sof ]]; then
        CMD+=(sof --endpoint "${P_END[$i]}" --ano "${P_ANO[$i]}")
        if [[ -n "${P_MES[$i]}" ]]; then
            CMD+=(--mes "${P_MES[$i]}")
        fi
    else
        CMD+=(painel "${P_ARQ[$i]}" --endpoint "${P_END[$i]}" --data-extracao "${P_DATA[$i]}")
    fi
}

# --- execução -----------------------------------------------------------------------------------

registrar() { # id resultado código log
    printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$(agora)" "$4" >> "$ESTADO"
    ST[$1]="$2"
}

resumo_carga() {
    grep -E '"(id_carga|qtd_requisicoes|qtd_linhas_lidas|qtd_linhas_inseridas|qtd_linhas_rejeitadas)":' \
        "$1" 2> /dev/null | tail -n 5 | tr -d ' \n'
}

executar_passo() {
    local i=$1 id arq_log inicio
    id="${P_ID[$i]}"
    montar_cmd "$i"
    arq_log="$DIR_PASSOS/$id.log"
    log ">> [$id] ${P_DESC[$i]}"
    echo "# $(agora) comando: ${CMD[*]}" >> "$arq_log"
    inicio=$SECONDS
    timeout --signal=INT --kill-after=300 "$TIMEOUT_PASSO" "${CMD[@]}" >> "$arq_log" 2>&1
    CODIGO=$?
    RESULTADO=$(classificar "$CODIGO")
    registrar "$id" "$RESULTADO" "$CODIGO" "$arq_log"
    if [[ "$RESULTADO" == OK || "$RESULTADO" == PARCIAL ]]; then
        log "<< [$id] $RESULTADO em $(( SECONDS - inicio ))s $(resumo_carga "$arq_log")"
    else
        log "<< [$id] $RESULTADO (código $CODIGO) em $(( SECONDS - inicio ))s: $(tail -n 2 "$arq_log" | tr '\n' ' ')"
    fi
}

disjuntor() {
    if (( FALHAS_SEGUIDAS < LIMITE_FALHAS_SEGUIDAS )); then
        return 0
    fi
    DISJUNTORES=$(( DISJUNTORES + 1 ))
    if (( DISJUNTORES > DISJUNTORES_MAX )); then
        log "ABORTANDO: $DISJUNTORES_MAX pausas seguidas sem nenhum passo bem-sucedido (API fora do ar, token vencido ou rede?)."
        ABORTAR=1
        return 1
    fi
    log "ATENÇÃO: $FALHAS_SEGUIDAS falhas seguidas. Pausa de ${PAUSA_DISJUNTOR}s ($DISJUNTORES/$DISJUNTORES_MAX)."
    dormir_interrompivel "$PAUSA_DISJUNTOR"
    FALHAS_SEGUIDAS=0
}

passada() { # número da passada; define PENDENTES
    local n=$1 i id req
    PENDENTES=0
    log "===== Passada $n ====="
    for i in "${!P_ID[@]}"; do
        if parou; then
            return 1
        fi
        id="${P_ID[$i]}"
        if [[ "$id" == credores-final ]] || concluido "$id" || [[ "${ST[$id]:-}" == INVALIDO ]]; then
            continue
        fi
        req="${P_REQ[$i]}"
        if [[ -n "$req" ]] && ! concluido "$req"; then
            log "-- [$id] aguarda o passo [$req] (ainda não concluído)"
            ST[$id]=AGUARDA
            PENDENTES=$(( PENDENTES + 1 ))
            continue
        fi
        executar_passo "$i"
        case "$RESULTADO" in
            OK | PARCIAL)
                FALHAS_SEGUIDAS=0
                DISJUNTORES=0
                ;;
            FALHA | TIMEOUT)
                PENDENTES=$(( PENDENTES + 1 ))
                FALHAS_SEGUIDAS=$(( FALHAS_SEGUIDAS + 1 ))
                disjuntor
                ;;
            INTERROMPIDO)
                INTERROMPIDO=1
                return 1
                ;;
        esac
    done
    return 0
}

preflight() {
    local saida="$DIR_PASSOS/preflight.log" rc
    [[ -x "$CLI" ]] || fatal "CLI não encontrada: $CLI (crie o ambiente com 'python -m venv .venv && .venv/bin/pip install -e .')."
    log "Pré-voo 1/2: verificar-banco"
    "$CLI" verificar-banco > "$saida" 2>&1
    rc=$?
    (( rc == 0 )) || fatal "verificar-banco falhou (código $rc). Veja $saida"
    log "Pré-voo 2/2: autenticação na API-SOF (empresas $ANO_INICIO)"
    "$CLI" carregar sof --endpoint empresas --ano "$ANO_INICIO" >> "$saida" 2>&1
    rc=$?
    if (( rc != 0 && rc != 3 )); then
        fatal "a API-SOF não respondeu como esperado (código $rc): token vencido ou rede? Veja $saida"
    fi
    log "Pré-voo concluído."
}

resumo_final() {
    local i id s total=0 ok=0 parcial=0 outros=0
    log "===== RESUMO ====="
    for i in "${!P_ID[@]}"; do
        id="${P_ID[$i]}"
        s="${ST[$id]:-NAO_EXECUTADO}"
        total=$(( total + 1 ))
        case "$s" in
            OK) ok=$(( ok + 1 )) ;;
            PARCIAL)
                parcial=$(( parcial + 1 ))
                log "PARCIAL: [$id] ${P_DESC[$i]} (rejeições ou páginas com erro; veja o painel/status)"
                ;;
            *)
                outros=$(( outros + 1 ))
                log "PENDENTE ($s): [$id] ${P_DESC[$i]}"
                ;;
        esac
    done
    log "Passos: $total | OK: $ok | PARCIAL: $parcial | pendentes: $outros"
    log "Logs por passo: $DIR_PASSOS | estado: $ESTADO"
    if (( outros > 0 )); then
        return 1
    fi
    if (( parcial > 0 )); then
        return 3
    fi
    return 0
}

principal() {
    local plano_n i r idx_credores=-1 id

    montar_plano
    plano_n=${#P_ID[@]}

    if [[ "$DRY_RUN" == 1 ]]; then
        echo "PLANO ($plano_n passos). Nada será executado."
        for i in "${!P_ID[@]}"; do
            montar_cmd "$i"
            printf '%03d  %-30s requer=%-22s %s\n' "$((i + 1))" "${P_ID[$i]}" \
                "${P_REQ[$i]:--}" "${CMD[*]}"
        done
        exit 0
    fi

    mkdir -p "$BASE_LOG" || fatal "não consegui criar $BASE_LOG"
    DIR_PASSOS="$BASE_LOG/passos"
    mkdir -p "$DIR_PASSOS"
    LOG_PRINCIPAL="$BASE_LOG/execucao_$(TZ="$FUSO" date +%Y%m%d_%H%M%S).log"

    exec 9> "$BASE_LOG/.lock"
    flock -n 9 || { echo "Já existe uma execução em andamento (lock em $BASE_LOG/.lock)." >&2; exit 1; }

    rm -f "$PARAR"
    trap 'INTERROMPIDO=1; echo "Sinal recebido: o passo atual termina e a execução encerra."' INT TERM

    if [[ "$REINICIAR" == 1 && -f "$ESTADO" ]]; then
        mv "$ESTADO" "$ESTADO.$(TZ="$FUSO" date +%Y%m%d_%H%M%S).bak"
        log "REINICIAR=1: estado anterior arquivado; todos os passos serão executados."
    fi
    if [[ -f "$ESTADO" ]]; then
        local sid sres
        while IFS=$'\t' read -r sid sres _; do
            ST[$sid]="$sres"
        done < "$ESTADO"
    fi
    unset 'ST[credores-final]'

    log "Carga completa iniciada: $plano_n passos, anos $ANO_INICIO a $ANO_FIM, log em $LOG_PRINCIPAL"
    preflight

    passada 1
    for (( r = 1; r <= RODADAS_RETRY; r++ )); do
        if parou || (( PENDENTES == 0 )); then
            break
        fi
        log "$PENDENTES passo(s) pendente(s). Nova passada em ${ESPERA_RETRY}s."
        dormir_interrompivel "$ESPERA_RETRY"
        passada $(( r + 1 ))
    done

    if ! parou; then
        for i in "${!P_ID[@]}"; do
            if [[ "${P_ID[$i]}" == credores-final ]]; then
                idx_credores=$i
            fi
        done
        if (( idx_credores >= 0 )); then
            log "===== Etapa final: credores ====="
            executar_passo "$idx_credores"
        fi
    else
        log "Execução interrompida antes da etapa final (credores). Rode novamente para retomar."
    fi

    resumo_final
    exit $?
}

principal "$@"

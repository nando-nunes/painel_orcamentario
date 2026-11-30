'use client'

import { useEffect, useId, useRef, useState } from 'react'
import { cardShadow, cn } from '@/lib/ui'
import {
  CATALOGO_BLOCOS,
  LIMITES,
  adicionarBloco,
  duplicarBloco,
  moverBloco,
  removerBloco,
  type Bloco,
  type Metrica,
  type TipoBloco,
} from '@/lib/relatorios'

/**
 * Edição da lista de blocos do Construtor (Requisito 4): adicionar, subir, descer, duplicar,
 * remover e editar os parâmetros de cada tipo. Toda mudança de lista passa pelas operações puras
 * de `lib/relatorios.ts`. Os textos digitados são renderizados só como texto React.
 */

/** Nomes exibidos do Catalogo_Blocos (Requisito 3, critério 1). */
export const NOMES_BLOCOS: Readonly<Record<TipoBloco, string>> = {
  resumo_executivo: 'Resumo Executivo (KPIs)',
  texto_analise: 'Bloco de Texto / Análise',
  execucao_orcamentaria: 'Execução Orçamentária',
  composicao_grupo: 'Composição por Grupo',
  execucao_orgao: 'Execução por Órgão',
  mapa_pas: 'Mapa de PAs 2026',
  ranking_fornecedores: 'Top Fornecedores',
  elementos_despesa: 'Elementos de Despesa',
  evolucao_anual: 'Evolução Anual 2021–2026',
}

const ROTULO_METRICA: Readonly<Record<Metrica, string>> = {
  orcamento_inicial: 'Orçado Inicial',
  atualizado: 'Atualizado',
  congelado: 'Congelado',
  disponivel: 'Disponível',
  empenhado: 'Empenhado',
  liquidado: 'Liquidado',
  pago: 'Pago',
  saldo: 'Saldo',
}

const METRICAS: readonly Metrica[] = [
  'orcamento_inicial',
  'atualizado',
  'congelado',
  'disponivel',
  'empenhado',
  'liquidado',
  'pago',
  'saldo',
]

const METRICAS_RANKING = ['empenhado', 'liquidado', 'pago'] as const

const MENSAGEM_LIMITE_BLOCOS = `Limite de ${LIMITES.MAX_BLOCOS} blocos atingido`

const CLASSE_CAMPO =
  'w-full rounded-lg border bg-white px-3 py-2 text-sm text-ink outline-none transition-all duration-150 ' +
  'hover:border-slate-300 focus-visible:border-brand focus-visible:ring-2 focus-visible:ring-brand/20'

const CLASSE_ROTULO = 'text-[11px] font-bold uppercase tracking-wider text-ink-soft'

const CLASSE_BOTAO =
  'inline-flex items-center justify-center rounded-md border border-line bg-transparent px-3 py-1.5 text-xs font-bold ' +
  'text-ink-soft transition-colors duration-150 hover:border-slate-300 hover:bg-slate-50 hover:text-ink ' +
  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 ' +
  'disabled:cursor-not-allowed disabled:opacity-40'

function formatarInteiro(n: number): string {
  return n.toLocaleString('pt-BR')
}

type ProblemaTexto = 'vazio' | 'excedido' | null

function problemaDoTexto(valor: string, max: number): ProblemaTexto {
  if (valor.length === 0) return 'vazio'
  if (valor.length > max) return 'excedido'
  return null
}

/**
 * Verdadeiro se algum campo de texto de bloco está vazio ou acima do máximo (Requisito 3, critérios 4;
 * Requisito 4, critérios 8 e 9). Útil para bloquear "Gerar link compartilhável".
 */
export function blocosTemCampoInvalido(blocos: readonly Bloco[]): boolean {
  return blocos.some(
    (bloco) =>
      bloco.tipo === 'texto_analise' &&
      (problemaDoTexto(bloco.titulo, LIMITES.MAX_TITULO) !== null ||
        problemaDoTexto(bloco.texto, LIMITES.MAX_TEXTO_BLOCO) !== null),
  )
}

type EditorBlocosProps = {
  blocos: readonly Bloco[]
  onChange: (blocos: readonly Bloco[]) => void
}

export function EditorBlocos({ blocos, onChange }: EditorBlocosProps) {
  const idBase = useId()
  const [tipoEscolhido, setTipoEscolhido] = useState<TipoBloco>('resumo_executivo')
  const [anuncio, setAnuncio] = useState('')

  // Foco: ao subir, descer, duplicar ou remover, o botão clicado pode mudar de lugar ou ficar
  // desabilitado. O foco vai para o primeiro destino habilitado da lista de candidatos.
  const raiz = useRef<HTMLElement | null>(null)
  const focoPendente = useRef<readonly string[] | null>(null)

  useEffect(() => {
    const candidatos = focoPendente.current
    if (candidatos === null) return
    focoPendente.current = null
    for (const chave of candidatos) {
      const el = raiz.current?.querySelector<HTMLElement>(`[data-foco="${chave}"]`)
      if (el && !(el instanceof HTMLButtonElement && el.disabled)) {
        el.focus()
        return
      }
    }
  })

  const cheia = blocos.length >= LIMITES.MAX_BLOCOS
  const idLimite = `${idBase}-limite`
  const idSeletor = `${idBase}-tipo`

  function adicionar() {
    if (cheia) return
    onChange(adicionarBloco(blocos, tipoEscolhido))
    setAnuncio(`Bloco ${NOMES_BLOCOS[tipoEscolhido]} adicionado na posição ${blocos.length + 1}.`)
    focoPendente.current = ['adicionar', 'seletor']
  }

  function mover(indice: number, direcao: -1 | 1) {
    const destino = indice + direcao
    onChange(moverBloco(blocos, indice, direcao))
    setAnuncio(`Bloco movido para a posição ${destino + 1} de ${blocos.length}.`)
    const principal = direcao === -1 ? 'subir' : 'descer'
    const oposto = direcao === -1 ? 'descer' : 'subir'
    focoPendente.current = [`${principal}:${destino}`, `${oposto}:${destino}`]
  }

  function duplicar(indice: number) {
    if (cheia) return
    onChange(duplicarBloco(blocos, indice))
    setAnuncio(`Bloco ${indice + 1} duplicado. A cópia está na posição ${indice + 2}.`)
    focoPendente.current = [`duplicar:${indice}`, `remover:${indice}`]
  }

  function remover(indice: number) {
    onChange(removerBloco(blocos, indice))
    setAnuncio(`Bloco ${indice + 1} removido.`)
    focoPendente.current = [`remover:${indice}`, `remover:${indice - 1}`, 'seletor']
  }

  function alterar(indice: number, novo: Bloco) {
    onChange(blocos.map((bloco, i) => (i === indice ? novo : bloco)))
  }

  return (
    <section ref={raiz} aria-labelledby={`${idBase}-titulo`} className={cn('rounded-xl bg-white p-5', cardShadow)}>
      <h2 id={`${idBase}-titulo`} className="font-archivo text-base font-bold text-ink">
        Blocos do relatório
      </h2>

      <div className="mt-3 flex flex-wrap items-end gap-3">
        <div className="flex min-w-56 flex-1 flex-col gap-1.5">
          <label htmlFor={idSeletor} className={CLASSE_ROTULO}>
            Tipo de bloco
          </label>
          <select
            id={idSeletor}
            data-foco="seletor"
            value={tipoEscolhido}
            onChange={(e) => setTipoEscolhido(e.target.value as TipoBloco)}
            className={cn(CLASSE_CAMPO, 'border-line')}
          >
            {CATALOGO_BLOCOS.map((tipo) => (
              <option key={tipo} value={tipo}>
                {NOMES_BLOCOS[tipo]}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          data-foco="adicionar"
          onClick={adicionar}
          disabled={cheia}
          aria-describedby={cheia ? idLimite : undefined}
          className={cn(CLASSE_BOTAO, 'border-brand bg-brand text-white hover:bg-[#183380] hover:text-white')}
        >
          Adicionar bloco
        </button>
      </div>

      {cheia && (
        <p id={idLimite} role="status" className="mt-2 text-xs font-medium text-danger">
          {MENSAGEM_LIMITE_BLOCOS}
        </p>
      )}

      <p className="mt-2 text-xs text-ink-soft">
        {blocos.length} de {LIMITES.MAX_BLOCOS} blocos
      </p>

      {blocos.length === 0 ? (
        <p className="mt-4 rounded-lg border border-dashed border-line px-4 py-6 text-center text-sm text-ink-soft">
          Nenhum bloco. Escolha um tipo e use &quot;Adicionar bloco&quot;.
        </p>
      ) : (
        <ol className="mt-4 space-y-3">
          {blocos.map((bloco, indice) => {
            const nome = NOMES_BLOCOS[bloco.tipo]
            const posicao = indice + 1
            const referencia = `bloco ${posicao} (${nome})`
            return (
              <li
                key={indice}
                aria-label={`Bloco ${posicao} de ${blocos.length}: ${nome}`}
                className="rounded-lg border border-line p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold text-ink">
                    {posicao}. {nome}
                  </h3>
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      data-foco={`subir:${indice}`}
                      onClick={() => mover(indice, -1)}
                      disabled={indice === 0}
                      aria-label={`Subir ${referencia}`}
                      className={CLASSE_BOTAO}
                    >
                      Subir
                    </button>
                    <button
                      type="button"
                      data-foco={`descer:${indice}`}
                      onClick={() => mover(indice, 1)}
                      disabled={indice === blocos.length - 1}
                      aria-label={`Descer ${referencia}`}
                      className={CLASSE_BOTAO}
                    >
                      Descer
                    </button>
                    <button
                      type="button"
                      data-foco={`duplicar:${indice}`}
                      onClick={() => duplicar(indice)}
                      disabled={cheia}
                      aria-label={`Duplicar ${referencia}`}
                      aria-describedby={cheia ? idLimite : undefined}
                      className={CLASSE_BOTAO}
                    >
                      Duplicar
                    </button>
                    <button
                      type="button"
                      data-foco={`remover:${indice}`}
                      onClick={() => remover(indice)}
                      aria-label={`Remover ${referencia}`}
                      className={cn(CLASSE_BOTAO, 'border-danger text-danger hover:bg-red-50 hover:text-danger')}
                    >
                      Remover
                    </button>
                  </div>
                </div>

                <div className="mt-3">
                  <CamposDoBloco
                    bloco={bloco}
                    posicao={posicao}
                    idBase={`${idBase}-b${indice}`}
                    onChange={(novo) => alterar(indice, novo)}
                  />
                </div>
              </li>
            )
          })}
        </ol>
      )}

      <p role="status" aria-live="polite" className="sr-only">
        {anuncio}
      </p>
    </section>
  )
}

type CamposDoBlocoProps = {
  bloco: Bloco
  posicao: number
  idBase: string
  onChange: (bloco: Bloco) => void
}

function CamposDoBloco({ bloco, posicao, idBase, onChange }: CamposDoBlocoProps) {
  switch (bloco.tipo) {
    case 'texto_analise':
      return (
        <div className="space-y-3">
          <CampoTexto
            id={`${idBase}-titulo`}
            rotulo="Título do bloco"
            nomeCampo={`O título do bloco ${posicao}`}
            valor={bloco.titulo}
            max={LIMITES.MAX_TITULO}
            onChange={(titulo) => onChange({ ...bloco, titulo })}
          />
          <CampoTexto
            id={`${idBase}-texto`}
            rotulo="Texto do bloco"
            nomeCampo={`O texto do bloco ${posicao}`}
            valor={bloco.texto}
            max={LIMITES.MAX_TEXTO_BLOCO}
            multilinha
            onChange={(texto) => onChange({ ...bloco, texto })}
          />
        </div>
      )
    case 'execucao_orcamentaria':
      return (
        <CampoSelecao
          id={`${idBase}-visual`}
          rotulo="Visual"
          valor={bloco.visual}
          opcoes={[
            { valor: 'barras', rotulo: 'Barras' },
            { valor: 'funil', rotulo: 'Funil' },
          ]}
          onChange={(visual) => onChange({ ...bloco, visual: visual === 'funil' ? 'funil' : 'barras' })}
        />
      )
    case 'composicao_grupo':
      return (
        <CampoSelecao
          id={`${idBase}-metrica`}
          rotulo="Métrica"
          valor={bloco.metrica}
          opcoes={METRICAS.map((m) => ({ valor: m, rotulo: ROTULO_METRICA[m] }))}
          onChange={(valor) => {
            const metrica = METRICAS.find((m) => m === valor)
            if (metrica) onChange({ ...bloco, metrica })
          }}
        />
      )
    case 'ranking_fornecedores':
      return (
        <div className="grid gap-3 sm:grid-cols-2">
          <CampoSelecao
            id={`${idBase}-metrica`}
            rotulo="Métrica"
            valor={bloco.metrica}
            opcoes={METRICAS_RANKING.map((m) => ({ valor: m, rotulo: ROTULO_METRICA[m] }))}
            onChange={(valor) => {
              const metrica = METRICAS_RANKING.find((m) => m === valor)
              if (metrica) onChange({ ...bloco, metrica })
            }}
          />
          <CampoSelecao
            id={`${idBase}-limite`}
            rotulo="Quantidade de fornecedores"
            valor={String(bloco.limite)}
            opcoes={[
              { valor: '10', rotulo: '10 fornecedores' },
              { valor: '20', rotulo: '20 fornecedores' },
            ]}
            onChange={(valor) => onChange({ ...bloco, limite: valor === '20' ? 20 : 10 })}
          />
        </div>
      )
    case 'resumo_executivo':
    case 'execucao_orgao':
    case 'mapa_pas':
    case 'elementos_despesa':
    case 'evolucao_anual':
      return <p className="text-xs text-ink-soft">Este bloco não tem parâmetros para editar.</p>
  }
}

type CampoSelecaoProps = {
  id: string
  rotulo: string
  valor: string
  opcoes: readonly { valor: string; rotulo: string }[]
  onChange: (valor: string) => void
}

function CampoSelecao({ id, rotulo, valor, opcoes, onChange }: CampoSelecaoProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className={CLASSE_ROTULO}>
        {rotulo}
      </label>
      <select
        id={id}
        value={valor}
        onChange={(e) => onChange(e.target.value)}
        className={cn(CLASSE_CAMPO, 'border-line')}
      >
        {opcoes.map((opcao) => (
          <option key={opcao.valor} value={opcao.valor}>
            {opcao.rotulo}
          </option>
        ))}
      </select>
    </div>
  )
}

type CampoTextoProps = {
  id: string
  rotulo: string
  /** Início da mensagem de erro, por exemplo "O título do bloco 2". */
  nomeCampo: string
  valor: string
  max: number
  multilinha?: boolean
  onChange: (valor: string) => void
}

/**
 * Campo de texto com contador. Não usa `maxLength`: o usuário pode passar do máximo, o campo fica
 * marcado como inválido e a mensagem informa o máximo (Requisito 4, critérios 7 e 8).
 */
function CampoTexto({ id, rotulo, nomeCampo, valor, max, multilinha = false, onChange }: CampoTextoProps) {
  const problema = problemaDoTexto(valor, max)
  const idContador = `${id}-contador`
  const idErro = `${id}-erro`
  const classe = cn(CLASSE_CAMPO, problema ? 'border-danger focus-visible:border-danger' : 'border-line')
  const descricao = problema ? `${idContador} ${idErro}` : idContador

  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className={cn(CLASSE_ROTULO, problema && 'text-danger')}>
        {rotulo}
      </label>
      {multilinha ? (
        <textarea
          id={id}
          value={valor}
          rows={5}
          aria-invalid={problema !== null}
          aria-describedby={descricao}
          onChange={(e) => onChange(e.target.value)}
          className={cn(classe, 'resize-y')}
        />
      ) : (
        <input
          id={id}
          type="text"
          value={valor}
          aria-invalid={problema !== null}
          aria-describedby={descricao}
          onChange={(e) => onChange(e.target.value)}
          className={classe}
        />
      )}
      <div className="flex flex-wrap items-start justify-between gap-2 text-[11px]">
        {problema ? (
          <span id={idErro} role="alert" className="font-medium text-danger">
            {problema === 'vazio'
              ? `${nomeCampo} é obrigatório.`
              : `${nomeCampo} deve ter no máximo ${formatarInteiro(max)} caracteres.`}
          </span>
        ) : (
          <span />
        )}
        <span id={idContador} className={cn('tabular-nums', problema === 'excedido' ? 'font-bold text-danger' : 'text-muted')}>
          {formatarInteiro(valor.length)}/{formatarInteiro(max)} caracteres
        </span>
      </div>
    </div>
  )
}

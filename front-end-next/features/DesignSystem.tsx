'use client'

import { useState, type ReactNode } from 'react'
import { cn } from '../lib/ui'
import {
  Btn, IconBtn, SearchInput, TextInput,
  MetricCard, ContentCard, ActionCard,
  Tooltip, TooltipCard,
  ExpandableTableRow,
  EmptyState,
  ProcessSlideOver,
  ExecutionStackedBarCell,
  EmendaFilterSidebar,
  ParliamentaryTreemap,
  PlusIcon, TrashIcon, DownloadIcon, EditIcon, FileTextIcon, BarChartIcon,
  ChevronRightIcon,
} from '../lib/atoms'

/* ── Tipos ─────────────────────────────────────────────────────────────────── */
type StateKey = 'default' | 'hover' | 'active' | 'focus' | 'disabled' | 'error' | 'filled' | 'readOnly'

/* ── State chip ─────────────────────────────────────────────────────────── */
const STATE_CFG: Record<StateKey, { label: string; cls: string }> = {
  default:  { label: 'Default',      cls: 'bg-slate-100 text-slate-600' },
  hover:    { label: 'Hover',        cls: 'bg-sky-50 text-sky-700 ring-1 ring-sky-200' },
  active:   { label: 'Active',       cls: 'bg-blue-50 text-blue-700 ring-1 ring-blue-200' },
  focus:    { label: 'Focus',        cls: 'bg-violet-50 text-violet-700 ring-1 ring-violet-200' },
  disabled: { label: 'Desativado',   cls: 'bg-slate-50 text-slate-400 ring-1 ring-slate-200' },
  error:    { label: 'Erro',         cls: 'bg-red-50 text-red-700 ring-1 ring-red-200' },
  filled:   { label: 'Preenchido',   cls: 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200' },
  readOnly: { label: 'Somente leitura', cls: 'bg-amber-50 text-amber-700 ring-1 ring-amber-200' },
}

function StateChip({ state }: { state: StateKey }) {
  const { label, cls } = STATE_CFG[state]
  return (
    <span className={cn('inline-flex rounded-full px-2 py-0.5 text-[9px] font-bold uppercase tracking-widest', cls)}>
      {label}
    </span>
  )
}

/* ── Cell wrapper ──────────────────────────────────────────────────────────── */
function Cell({
  state,
  children,
  bg = 'white',
}: {
  state: StateKey
  children: ReactNode
  bg?: 'white' | 'slate'
}) {
  return (
    <div className={cn(
      'flex flex-col items-start gap-3 rounded-xl border border-slate-100 p-4',
      bg === 'slate' ? 'bg-slate-50' : 'bg-white',
    )}>
      <StateChip state={state} />
      <div className="flex items-start">{children}</div>
    </div>
  )
}

/* ── Section / subsection chrome ───────────────────────────────────────────── */
function PageSection({ level, title, description, children }: {
  level: 1 | 2
  title: string
  description?: string
  children: ReactNode
}) {
  if (level === 1) return (
    <section className="flex flex-col gap-8">
      <div className="flex items-center gap-4">
        <div className="h-px flex-1 bg-line" />
        <div className="text-center">
          <h2 className="font-archivo text-2xl font-black tracking-tight text-ink">{title}</h2>
          {description && <p className="mt-1 text-xs text-muted">{description}</p>}
        </div>
        <div className="h-px flex-1 bg-line" />
      </div>
      {children}
    </section>
  )

  return (
    <div className="flex flex-col gap-5">
      <div className="border-b border-line pb-3">
        <h3 className="font-archivo text-sm font-black uppercase tracking-widest text-brand">{title}</h3>
        {description && <p className="mt-0.5 text-xs text-muted">{description}</p>}
      </div>
      {children}
    </div>
  )
}

/* ── State grid container ────────────────────────────────────────────────── */
function StateGrid({ cols = 5, children }: { cols?: number; children: ReactNode }) {
  return (
    <div className={cn(
      'grid gap-3',
      cols === 5 && 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-5',
      cols === 4 && 'grid-cols-2 sm:grid-cols-4',
      cols === 3 && 'grid-cols-1 sm:grid-cols-3',
    )}>
      {children}
    </div>
  )
}

/* ── Variant row label ───────────────────────────────────────────────────── */
function VariantLabel({ name, description }: { name: string; description?: string }) {
  return (
    <div className="flex items-baseline gap-2">
      <span className="text-[11px] font-bold uppercase tracking-wider text-ink-soft">{name}</span>
      {description && <span className="text-[10px] text-muted">— {description}</span>}
    </div>
  )
}

/* ══════════════════════════════════════════════════════════════════════════
   ATOMS SECTION
   ══════════════════════════════════════════════════════════════════════════ */

/* ── Botões ─────────────────────────────────────────────────────────────── */
const BTN_HOVER: Record<string, React.CSSProperties> = {
  primary:      { background: '#183380' },
  secondary:    { background: '#eff6ff', borderColor: '#1d4ed8' },
  ghost:        { background: '#f8fafc', borderColor: '#cbd5e1', color: '#0f172a' },
  danger:       { background: '#b91c1c' },
  'danger-ghost': { background: '#fef2f2' },
  accent:       { background: '#ea580c' },
}
const BTN_ACTIVE: Record<string, React.CSSProperties> = {
  primary:      { background: '#102560', transform: 'scale(0.97)' },
  secondary:    { background: '#dbeafe', borderColor: '#1e3a8a', transform: 'scale(0.97)' },
  ghost:        { background: '#f1f5f9', borderColor: '#cbd5e1', transform: 'scale(0.97)' },
  danger:       { background: '#991b1b', transform: 'scale(0.97)' },
  'danger-ghost': { background: '#fee2e2', transform: 'scale(0.97)' },
  accent:       { background: '#c2410c', transform: 'scale(0.97)' },
}
const BTN_FOCUS_CLS: Record<string, string> = {
  primary:      'ring-2 ring-brand ring-offset-2',
  secondary:    'ring-2 ring-brand ring-offset-2',
  ghost:        'ring-2 ring-slate-400 ring-offset-2',
  danger:       'ring-2 ring-red-500 ring-offset-2',
  'danger-ghost': 'ring-2 ring-red-400 ring-offset-2',
  accent:       'ring-2 ring-orange-400 ring-offset-2',
}

type ButtonVariantDef = {
  variant: import('../lib/atoms').BtnVariant
  name: string
  description: string
  label: string
}

const BUTTON_VARIANTS: ButtonVariantDef[] = [
  { variant: 'primary',      name: 'Primário',         description: 'Ação principal e destaque máximo',      label: 'Confirmar' },
  { variant: 'secondary',    name: 'Secundário',        description: 'Ação alternativa com contorno',         label: 'Exportar' },
  { variant: 'ghost',        name: 'Ghost / Neutro',    description: 'Ação terciária, baixo destaque visual', label: 'Cancelar' },
  { variant: 'danger',       name: 'Perigo',            description: 'Ações destrutivas ou irreversíveis',    label: 'Excluir' },
  { variant: 'danger-ghost', name: 'Perigo · Ghost',    description: 'Perigo com presença reduzida',          label: 'Remover' },
  { variant: 'accent',       name: 'Destaque',          description: 'Criação ou novo item, CTA auxiliar',    label: '+ Novo' },
]

function ButtonsSection() {
  return (
    <PageSection level={2} title="Botões" description="6 variantes · 3 tamanhos · 5 estados interativos">
      {/* State matrix per variant */}
      <div className="flex flex-col gap-6">
        {BUTTON_VARIANTS.map(({ variant, name, description, label }) => (
          <div key={variant} className="flex flex-col gap-2">
            <VariantLabel name={name} description={description} />
            <StateGrid cols={5}>
              <Cell state="default">
                <Btn variant={variant}>{label}</Btn>
              </Cell>
              <Cell state="hover" bg="slate">
                <Btn variant={variant} style={BTN_HOVER[variant]}>{label}</Btn>
              </Cell>
              <Cell state="active" bg="slate">
                <Btn variant={variant} style={BTN_ACTIVE[variant]}>{label}</Btn>
              </Cell>
              <Cell state="focus">
                <Btn variant={variant} className={BTN_FOCUS_CLS[variant]}>{label}</Btn>
              </Cell>
              <Cell state="disabled">
                <Btn variant={variant} disabled>{label}</Btn>
              </Cell>
            </StateGrid>
          </div>
        ))}
      </div>

      {/* Tamanhos */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Tamanhos · Primário" description="sm · md · lg" />
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-100 bg-white p-4">
          <Btn variant="primary" size="sm">Pequeno</Btn>
          <Btn variant="primary" size="md">Médio</Btn>
          <Btn variant="primary" size="lg">Grande</Btn>
        </div>
      </div>

      {/* Botões com ícone */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Com ícone" description="Ícone à esquerda ou direita" />
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-100 bg-white p-4">
          <Btn variant="primary"><PlusIcon className="size-4" /> Novo contrato</Btn>
          <Btn variant="secondary"><DownloadIcon className="size-4" /> Exportar PDF</Btn>
          <Btn variant="ghost"><EditIcon className="size-4" /> Editar</Btn>
          <Btn variant="danger"><TrashIcon className="size-4" /> Excluir</Btn>
          <Btn variant="ghost">Próximo <ChevronRightIcon className="size-4" /></Btn>
        </div>
      </div>

      {/* IconBtn */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Botão de ícone" description="Quadrado · todas as variantes" />
        <StateGrid cols={5}>
          <Cell state="default">
            <div className="flex items-center gap-2">
              <IconBtn variant="ghost"><EditIcon className="size-4" /></IconBtn>
              <IconBtn variant="primary"><PlusIcon className="size-4" /></IconBtn>
              <IconBtn variant="danger"><TrashIcon className="size-4" /></IconBtn>
            </div>
          </Cell>
          <Cell state="hover" bg="slate">
            <div className="flex items-center gap-2">
              <IconBtn variant="ghost" style={BTN_HOVER['ghost']}><EditIcon className="size-4" /></IconBtn>
              <IconBtn variant="primary" style={BTN_HOVER['primary']}><PlusIcon className="size-4" /></IconBtn>
              <IconBtn variant="danger" style={BTN_HOVER['danger']}><TrashIcon className="size-4" /></IconBtn>
            </div>
          </Cell>
          <Cell state="active" bg="slate">
            <div className="flex items-center gap-2">
              <IconBtn variant="ghost" style={BTN_ACTIVE['ghost']}><EditIcon className="size-4" /></IconBtn>
              <IconBtn variant="primary" style={BTN_ACTIVE['primary']}><PlusIcon className="size-4" /></IconBtn>
              <IconBtn variant="danger" style={BTN_ACTIVE['danger']}><TrashIcon className="size-4" /></IconBtn>
            </div>
          </Cell>
          <Cell state="focus">
            <div className="flex items-center gap-2">
              <IconBtn variant="ghost" className="ring-2 ring-slate-400 ring-offset-2"><EditIcon className="size-4" /></IconBtn>
              <IconBtn variant="primary" className="ring-2 ring-brand ring-offset-2"><PlusIcon className="size-4" /></IconBtn>
              <IconBtn variant="danger" className="ring-2 ring-red-500 ring-offset-2"><TrashIcon className="size-4" /></IconBtn>
            </div>
          </Cell>
          <Cell state="disabled">
            <div className="flex items-center gap-2">
              <IconBtn variant="ghost" disabled><EditIcon className="size-4" /></IconBtn>
              <IconBtn variant="primary" disabled><PlusIcon className="size-4" /></IconBtn>
              <IconBtn variant="danger" disabled><TrashIcon className="size-4" /></IconBtn>
            </div>
          </Cell>
        </StateGrid>
      </div>
    </PageSection>
  )
}

/* ── Inputs de Pesquisa ─────────────────────────────────────────────────── */
function SearchInputSection() {
  const [liveVal, setLiveVal] = useState('')

  return (
    <PageSection level={2} title="Input de Pesquisa" description="5 estados · limpar integrado · ícone reativo">
      {/* Estado padrão e variações */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Estados" />
        <StateGrid cols={5}>
          <Cell state="default">
            <SearchInput placeholder="Pesquisar processo..." />
          </Cell>
          <Cell state="hover" bg="slate">
            {/* força border hover via style */}
            <SearchInput placeholder="Pesquisar processo..." style={{ borderColor: '#94a3b8' }} />
          </Cell>
          <Cell state="focus">
            {/* força ring e border focus */}
            <SearchInput
              placeholder="Pesquisar processo..."
              style={{ borderColor: '#1e3a8a', boxShadow: '0 0 0 3px rgba(30,58,138,0.10)' }}
            />
          </Cell>
          <Cell state="filled">
            <SearchInput value="contratos 2026" />
          </Cell>
          <Cell state="disabled">
            <SearchInput placeholder="Pesquisar..." disabled />
          </Cell>
        </StateGrid>
      </div>

      {/* Demo ao vivo */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Demo ao vivo" description="interaja para ver hover, focus e clear" />
        <div className="rounded-xl border border-slate-100 bg-white p-5">
          <SearchInput
            placeholder="Buscar por fornecedor, CNPJ, processo ou objeto..."
            value={liveVal}
            onChange={setLiveVal}
          />
          {liveVal && (
            <p className="mt-2 text-[11px] text-muted">
              Buscando: <span className="font-semibold text-ink">&quot;{liveVal}&quot;</span>
            </p>
          )}
        </div>
      </div>
    </PageSection>
  )
}

/* ── TextInput ─────────────────────────────────────────────────────────── */
function TextInputSection() {
  return (
    <PageSection level={2} title="Input de Texto" description="Label · hint · erro · read-only · desativado">
      <StateGrid cols={3}>
        <Cell state="default">
          <TextInput label="Nº do Processo" placeholder="6074.2026/0004731-7" hint="Formato SEI obrigatório" />
        </Cell>
        <Cell state="hover" bg="slate">
          <TextInput
            label="Nº do Processo"
            placeholder="6074.2026/0004731-7"
            hint="Formato SEI obrigatório"
            style={{ /* outer wrapper */ }}
            className="[&_input]:border-slate-300"
          />
        </Cell>
        <Cell state="focus">
          <TextInput
            label="Nº do Processo"
            placeholder="6074.2026/0004731-7"
            hint="Formato SEI obrigatório"
            className="[&_input]:border-brand [&_input]:[box-shadow:0_0_0_3px_rgba(30,58,138,0.10)]"
          />
        </Cell>
        <Cell state="filled">
          <TextInput label="Fornecedor" value="Instituto Reciclar" hint="CNPJ validado" />
        </Cell>
        <Cell state="error">
          <TextInput label="CNPJ" value="12.345.6" error="CNPJ inválido — verifique os dígitos" />
        </Cell>
        <Cell state="readOnly">
          <TextInput label="Código PA" value="2431 · Equipamentos Pop Rua" readOnly hint="Campo não editável" />
        </Cell>
        <Cell state="disabled">
          <TextInput label="Dotação" placeholder="Selecione a dotação" hint="Disponível após escolher o órgão" disabled />
        </Cell>
      </StateGrid>
    </PageSection>
  )
}

/* ══════════════════════════════════════════════════════════════════════════
   MOLECULES SECTION
   ══════════════════════════════════════════════════════════════════════════ */

const CARD_HOVER_STYLE: React.CSSProperties = {
  borderColor: '#94a3b8',
  boxShadow: '0 6px 20px -4px rgba(15,23,42,0.11),0 2px 4px -2px rgba(15,23,42,0.06)',
  transform: 'translateY(-2px)',
}
const CARD_ACTIVE_STYLE: React.CSSProperties = {
  borderColor: '#94a3b8',
  background: 'rgba(248,250,252,0.80)',
  transform: 'none',
  boxShadow: '0 1px 3px 0 rgba(15,23,42,0.07)',
}
const CARD_FOCUS_CLS = 'outline outline-2 outline-brand outline-offset-2'

/* ── MetricCard ─────────────────────────────────────────────────────────── */
function MetricCardSection() {
  return (
    <PageSection level={2} title="Card de Métrica" description="KPI · valores numéricos · tendência">
      {/* Estados de interação */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Estados interativos" description="clique no card 'Live' para sentir o active" />
        <StateGrid cols={5}>
          <Cell state="default">
            <MetricCard
              label="Empenhado"
              value="R$ 335,8M"
              sub="69,7% do orçado"
              trend={{ label: '+4,2% vs 2025', dir: 'up' }}
              accent="blue"
            />
          </Cell>
          <Cell state="hover" bg="slate">
            <MetricCard
              label="Empenhado"
              value="R$ 335,8M"
              sub="69,7% do orçado"
              trend={{ label: '+4,2% vs 2025', dir: 'up' }}
              accent="blue"
              onClick={() => {}}
              style={CARD_HOVER_STYLE}
            />
          </Cell>
          <Cell state="active" bg="slate">
            <MetricCard
              label="Empenhado"
              value="R$ 335,8M"
              sub="69,7% do orçado"
              trend={{ label: '+4,2% vs 2025', dir: 'up' }}
              accent="blue"
              onClick={() => {}}
              style={CARD_ACTIVE_STYLE}
            />
          </Cell>
          <Cell state="focus">
            <MetricCard
              label="Empenhado"
              value="R$ 335,8M"
              sub="69,7% do orçado"
              trend={{ label: '+4,2% vs 2025', dir: 'up' }}
              accent="blue"
              onClick={() => {}}
              className={CARD_FOCUS_CLS}
            />
          </Cell>
          <Cell state="disabled">
            <MetricCard
              label="Empenhado"
              value="R$ 335,8M"
              sub="69,7% do orçado"
              trend={{ label: '+4,2% vs 2025', dir: 'up' }}
              accent="blue"
              disabled
              onClick={() => {}}
            />
          </Cell>
        </StateGrid>
      </div>

      {/* Variantes de acento */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Acento cromático" description="azul · verde · âmbar · vermelho · sem acento" />
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {(
            [
              { label: 'Empenhado',   value: 'R$ 335,8M', trend: { label: '+4,2%', dir: 'up' as const },   accent: 'blue'  as const },
              { label: 'Liquidado',   value: 'R$ 248,6M', trend: { label: '+1,8%', dir: 'up' as const },   accent: 'green' as const },
              { label: 'Congelado',   value: 'R$ 28,5M',  trend: { label: '-12%',  dir: 'down' as const }, accent: 'amber' as const },
              { label: 'Saldo Risco', value: 'R$ 14,2M',  trend: { label: 'Alerta', dir: 'down' as const }, accent: 'red'   as const },
              { label: 'Contratos',   value: '46',         trend: { label: 'ativos', dir: 'flat' as const }, accent: undefined },
            ] as const
          ).map((m) => (
            <MetricCard key={m.label} {...m} sub={m.accent ? undefined : 'totais no exercício'} />
          ))}
        </div>
      </div>

      {/* Demo ao vivo */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Demo ao vivo" description="passe o mouse e clique" />
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {(
            [
              { label: 'Orçamento Inicial',     value: 'R$ 467,3M', sub: 'Base 2026', accent: 'blue'  as const },
              { label: 'Orçamento Atualizado',  value: 'R$ 482,1M', sub: '+3,2%',    accent: 'blue'  as const },
              { label: 'Pago',                  value: 'R$ 221,4M', sub: '45,9% do atualizado', accent: 'green' as const },
              { label: 'Saldo de Dotação',      value: 'R$ 146,3M', sub: '30,3% restante',      accent: 'amber' as const },
            ]
          ).map((m) => (
            <MetricCard
              key={m.label}
              {...m}
              onClick={() => {}}
            />
          ))}
        </div>
      </div>
    </PageSection>
  )
}

/* ── ContentCard ─────────────────────────────────────────────────────────── */
function ContentCardSection() {
  return (
    <PageSection level={2} title="Card de Conteúdo" description="Eyebrow · título · descrição · badge · rodapé">
      <div className="flex flex-col gap-2">
        <VariantLabel name="Estados interativos" />
        <StateGrid cols={5}>
          <Cell state="default">
            <ContentCard
              eyebrow="FAASP · 2026"
              title="Termo de Colaboração com SESANA"
              description="Programa de Segurança Alimentar e Nutricional"
              badge="Vigente"
              badgeTone="green"
            />
          </Cell>
          <Cell state="hover" bg="slate">
            <ContentCard
              eyebrow="FAASP · 2026"
              title="Termo de Colaboração com SESANA"
              description="Programa de Segurança Alimentar e Nutricional"
              badge="Vigente"
              badgeTone="green"
              onClick={() => {}}
              style={CARD_HOVER_STYLE}
            />
          </Cell>
          <Cell state="active" bg="slate">
            <ContentCard
              eyebrow="FAASP · 2026"
              title="Termo de Colaboração com SESANA"
              description="Programa de Segurança Alimentar e Nutricional"
              badge="Vigente"
              badgeTone="green"
              onClick={() => {}}
              style={CARD_ACTIVE_STYLE}
            />
          </Cell>
          <Cell state="focus">
            <ContentCard
              eyebrow="FAASP · 2026"
              title="Termo de Colaboração com SESANA"
              description="Programa de Segurança Alimentar e Nutricional"
              badge="Vigente"
              badgeTone="green"
              onClick={() => {}}
              className={CARD_FOCUS_CLS}
            />
          </Cell>
          <Cell state="disabled">
            <ContentCard
              eyebrow="FAASP · 2026"
              title="Termo de Colaboração com SESANA"
              description="Programa de Segurança Alimentar e Nutricional"
              badge="Vigente"
              badgeTone="green"
              disabled
              onClick={() => {}}
            />
          </Cell>
        </StateGrid>
      </div>

      {/* Variantes de badge + rodapé */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Variantes · badges e rodapé" />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <ContentCard
            eyebrow="SMDHC · CPM"
            title="Casa da Mulher Brasileira"
            description="Gestão de serviços e acolhimento especializado para mulheres em situação de violência."
            badge="Vigente"
            badgeTone="green"
            footer={
              <div className="flex items-center justify-between text-xs text-muted">
                <span>Vigência: 15/11/2026</span>
                <span className="font-semibold text-ink">R$ 7,4M</span>
              </div>
            }
            onClick={() => {}}
          />
          <ContentCard
            eyebrow="FUMCAD · 2024"
            title="Assistência e Acolhimento Pediátrico"
            description="Programa especializado de acolhimento para crianças e adolescentes em vulnerabilidade social."
            badge="Em andamento"
            badgeTone="amber"
            footer={
              <div className="flex items-center justify-between text-xs text-muted">
                <span>Vigência: 10/09/2026</span>
                <span className="font-semibold text-danger">Vencido</span>
              </div>
            }
            onClick={() => {}}
          />
          <ContentCard
            eyebrow="FMID · 2022"
            title="Apoio e Convivência para Pessoa Idosa"
            description="Ações de convivência e fortalecimento de vínculos sociais para população idosa do município."
            badge="Concluído"
            badgeTone="slate"
            footer={
              <div className="flex items-center justify-between text-xs text-muted">
                <span>Encerrado em: 31/12/2024</span>
                <span className="font-semibold text-ink">R$ 1,8M</span>
              </div>
            }
            onClick={() => {}}
          />
        </div>
      </div>
    </PageSection>
  )
}

/* ── ActionCard ─────────────────────────────────────────────────────────── */
function ActionCardSection() {
  return (
    <PageSection level={2} title="Card de Ação" description="Ícone · título · descrição · chevron — navegação e atalhos">
      <div className="flex flex-col gap-2">
        <VariantLabel name="Estados interativos" />
        <StateGrid cols={5}>
          <Cell state="default">
            <ActionCard
              icon={<FileTextIcon className="size-5" />}
              title="Processos SEI"
              description="896 processos catalogados"
            />
          </Cell>
          <Cell state="hover" bg="slate">
            <ActionCard
              icon={<FileTextIcon className="size-5" />}
              title="Processos SEI"
              description="896 processos catalogados"
              onClick={() => {}}
              style={CARD_HOVER_STYLE}
            />
          </Cell>
          <Cell state="active" bg="slate">
            <ActionCard
              icon={<FileTextIcon className="size-5" />}
              title="Processos SEI"
              description="896 processos catalogados"
              onClick={() => {}}
              style={CARD_ACTIVE_STYLE}
            />
          </Cell>
          <Cell state="focus">
            <ActionCard
              icon={<FileTextIcon className="size-5" />}
              title="Processos SEI"
              description="896 processos catalogados"
              onClick={() => {}}
              className={CARD_FOCUS_CLS}
            />
          </Cell>
          <Cell state="disabled">
            <ActionCard
              icon={<FileTextIcon className="size-5" />}
              title="Processos SEI"
              description="896 processos catalogados"
              disabled
              onClick={() => {}}
            />
          </Cell>
        </StateGrid>
      </div>

      {/* Demo ao vivo */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Demo ao vivo" description="passe o cursor — ícone, chevron e lift respondem" />
        <div className="flex flex-col gap-2">
          {[
            { icon: <FileTextIcon className="size-5" />, title: 'Processos SEI', description: '896 processos catalogados neste exercício' },
            { icon: <BarChartIcon className="size-5" />, title: 'Visão Executiva', description: 'KPIs consolidados de execução orçamentária' },
            { icon: <DownloadIcon className="size-5" />, title: 'Exportar Relatório', description: 'PDF · XLSX · CSV disponíveis' },
            { icon: <EditIcon className="size-5" />,    title: 'Editar Contratos', description: '23 contratos ativos para revisão' },
          ].map((item) => (
            <ActionCard key={item.title} {...item} onClick={() => {}} />
          ))}
        </div>
      </div>
    </PageSection>
  )
}

/* ── Tooltip ─────────────────────────────────────────────────────────────── */
function TooltipSection() {
  return (
    <PageSection level={2} title="Tooltip Financeiro" description="Card escuro · valor R$ · percentual · tendência · 4 posicionamentos">

      {/* Cards standalone — como aparecem em charts */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Card standalone" description="uso direto em gráficos e mapas — sem trigger" />
        <div className="flex flex-wrap gap-4 rounded-xl border border-slate-100 bg-slate-50 p-6">
          <TooltipCard
            title="Empenhado"
            value="R$ 335,8M"
            pct={69.7}
            pctLabel="do orçamento total"
            trend={{ label: '+4,2% vs 2025', dir: 'up' }}
          />
          <TooltipCard
            title="Liquidado"
            value="R$ 187,4M"
            pct={55.8}
            pctLabel="do valor empenhado"
            trend={{ label: '-2,1% vs meta', dir: 'down' }}
          />
          <TooltipCard
            title="Saldo Restante"
            value="R$ 44,3M"
            pct={28.6}
            pctLabel="do dotado ainda livre"
          />
        </div>
      </div>

      {/* Semáforo de percentual */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Semáforo percentual" description="≥ 80% verde · 55–79% âmbar · &lt; 55% vermelho" />
        <div className="flex flex-wrap gap-4 rounded-xl border border-slate-100 bg-slate-800 p-6">
          <TooltipCard title="Alta execução"  value="R$ 482,1M" pct={92}   pctLabel="meta superada" />
          <TooltipCard title="Em andamento"   value="R$ 228,7M" pct={63}   pctLabel="execução parcial" />
          <TooltipCard title="Baixa execução" value="R$ 38,4M"  pct={31}   pctLabel="abaixo da meta" />
        </div>
      </div>

      {/* Live hover — 4 posicionamentos */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Demo ao vivo — passe o cursor" description="top · bottom · left · right" />
        <div className="rounded-xl border border-slate-100 bg-white p-8">
          <div className="flex flex-wrap items-center justify-center gap-10">

            {/* Top */}
            <div className="flex flex-col items-center gap-12 pt-8">
              <Tooltip title="Empenhado" value="R$ 335,8M" pct={69.7} pctLabel="do orçamento total" trend={{ label: '+4,2% vs 2025', dir: 'up' }} placement="top">
                <button className="inline-flex flex-col items-center gap-1 rounded-xl border border-brand/20 bg-brand/5 px-4 py-2.5 text-center transition-colors hover:bg-brand/10">
                  <span className="text-[10px] font-bold uppercase tracking-widest text-brand">Assistência Social</span>
                  <span className="font-archivo text-lg font-black tabular-nums text-ink">R$ 335,8M</span>
                  <span className="text-[10px] text-muted">hover → tooltip acima</span>
                </button>
              </Tooltip>
            </div>

            {/* Bottom */}
            <div className="flex flex-col items-center gap-12 pb-8">
              <Tooltip title="Habitação" value="R$ 187,4M" pct={55.8} pctLabel="do valor empenhado" trend={{ label: '-2,1% vs meta', dir: 'down' }} placement="bottom">
                <button className="inline-flex flex-col items-center gap-1 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-center transition-colors hover:bg-amber-100">
                  <span className="text-[10px] font-bold uppercase tracking-widest text-amber-700">Habitação</span>
                  <span className="font-archivo text-lg font-black tabular-nums text-ink">R$ 187,4M</span>
                  <span className="text-[10px] text-muted">hover → tooltip abaixo</span>
                </button>
              </Tooltip>
            </div>

            {/* Left */}
            <div className="flex flex-row items-center gap-16">
              <Tooltip title="Saldo Restante" value="R$ 44,3M" pct={28.6} pctLabel="do dotado livre" placement="left">
                <button className="inline-flex flex-col items-center gap-1 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-center transition-colors hover:bg-red-100">
                  <span className="text-[10px] font-bold uppercase tracking-widest text-red-700">Adolescente</span>
                  <span className="font-archivo text-lg font-black tabular-nums text-ink">R$ 44,3M</span>
                  <span className="text-[10px] text-muted">hover → tooltip esq.</span>
                </button>
              </Tooltip>

              {/* Right */}
              <Tooltip title="Pago" value="R$ 221,4M" pct={85.4} pctLabel="da meta de pagamento" trend={{ label: '+6% vs plano', dir: 'up' }} placement="right">
                <button className="inline-flex flex-col items-center gap-1 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-center transition-colors hover:bg-emerald-100">
                  <span className="text-[10px] font-bold uppercase tracking-widest text-emerald-700">Pago SMDHC</span>
                  <span className="font-archivo text-lg font-black tabular-nums text-ink">R$ 221,4M</span>
                  <span className="text-[10px] text-muted">hover → tooltip dir.</span>
                </button>
              </Tooltip>
            </div>

          </div>
        </div>
      </div>

      {/* Sem tendência */}
      <div className="flex flex-col gap-2">
        <VariantLabel name="Sem tendência" description="card mínimo — apenas título, valor e percentual" />
        <div className="flex flex-wrap gap-4 rounded-xl border border-slate-100 bg-slate-50 p-6">
          <TooltipCard title="Orçamento Dotado"   value="R$ 482,1M" pct={100} pctLabel="base do exercício" />
          <TooltipCard title="Congelado / Bloq."  value="R$ 28,5M"  pct={5.9} pctLabel="do orçamento total" />
        </div>
      </div>

    </PageSection>
  )
}

/* ── Linha expansível ───────────────────────────────────────────────────── */
function ExpandableRowSection() {
  const saudeProjects = [
    { code: '10.301.3003.1234', title: 'Construção de Unidades Básicas de Saúde', budget: 'R$ 52.000.000,00', committed: 'R$ 51.480.000,00', pct: 99, balance: 'R$ 520.000,00' },
    { code: '10.301.3003.1241', title: 'Equipamentos e material permanente', budget: 'R$ 18.500.000,00', committed: 'R$ 17.760.000,00', pct: 96, balance: 'R$ 740.000,00' },
    { code: '10.301.3003.1258', title: 'Serviços de consultoria para implantação', budget: 'R$ 8.200.000,00', committed: 'R$ 7.790.000,00', pct: 95, balance: 'R$ 410.000,00' },
    { code: '10.301.3003.1262', title: 'Material de consumo para novas unidades', budget: 'R$ 5.800.000,00', committed: 'R$ 5.170.000,00', pct: 89, balance: 'R$ 630.000,00' },
  ]

  return (
    <PageSection level={2} title="Linha Expansível" description="Temática consolidada · sub-tabela de projetos / atividades · métricas financeiras">
      <div className="flex flex-col gap-2">
        <VariantLabel name="Tabela hierárquica" description="acionamento por botão, com estado aberto/fechado e sem perder o contexto da linha principal" />
        <div className="overflow-hidden rounded-xl border border-line bg-white shadow-[0_8px_24px_rgba(15,23,42,0.04)]">
          <div className="border-b border-line px-5 py-4">
            <p className="font-archivo text-base font-black text-ink">Execução por temática</p>
            <p className="mt-0.5 text-xs text-muted">Clique na temática para consultar os respectivos projetos e atividades.</p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px]">
              <thead>
                <tr className="bg-slate-50 text-left text-[10px] font-bold uppercase tracking-wider text-muted">
                  <th className="px-4 py-3">Temática</th>
                  <th className="px-3 py-3 text-right">Dotação atual</th>
                  <th className="px-3 py-3 text-right">Empenhado</th>
                  <th className="px-4 py-3 text-right">Execução</th>
                </tr>
              </thead>
              <tbody>
                <ExpandableTableRow thematic="Saúde" budget="R$ 84.500.000,00" committed="R$ 82.200.000,00" pct={97} projects={saudeProjects} defaultOpen />
                <ExpandableTableRow thematic="Educação" budget="R$ 115.000.000,00" committed="R$ 92.000.000,00" pct={80} projects={[
                  { code: '12.361.3004.2010', title: 'Aquisição de material didático e pedagógico', budget: 'R$ 65.000.000,00', committed: 'R$ 52.000.000,00', pct: 80, balance: 'R$ 13.000.000,00' },
                  { code: '12.361.3004.2012', title: 'Alimentação escolar e suplementos', budget: 'R$ 50.000.000,00', committed: 'R$ 40.000.000,00', pct: 80, balance: 'R$ 10.000.000,00' },
                ]} />
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </PageSection>
  )
}

/* ── Empty State ────────────────────────────────────────────────────────── */
function EmptyStateSection() {
  const [filtersCleared, setFiltersCleared] = useState(false)

  return (
    <PageSection level={2} title="Empty State" description="Ausência de resultados · orientação objetiva · ação de recuperação">
      <div className="flex flex-col gap-2">
        <VariantLabel name="Consulta sem resultados" description="ilustração amigável, com linguagem institucional e próximo passo explícito" />
        <div className="overflow-hidden rounded-xl border border-line bg-white shadow-[0_8px_24px_rgba(15,23,42,0.04)]">
          {filtersCleared ? (
            <div className="flex flex-col items-center px-5 py-16 text-center">
              <span className="flex size-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-700">✓</span>
              <p className="mt-4 font-archivo text-lg font-black text-ink">Filtros limpos</p>
              <p className="mt-1 text-sm text-ink-soft">A consulta pode exibir todos os processos disponíveis.</p>
              <button onClick={() => setFiltersCleared(false)} className="mt-5 text-sm font-bold text-brand underline underline-offset-4 hover:text-brand-bright">Ver estado vazio novamente</button>
            </div>
          ) : (
            <EmptyState onAction={() => setFiltersCleared(true)} />
          )}
        </div>
      </div>
    </PageSection>
  )
}

/* ── Slide-over ─────────────────────────────────────────────────────────── */
function SlideOverSection() {
  const [open, setOpen] = useState(false)

  return (
    <PageSection level={2} title="Slide-over de Processo" description="Painel lateral à direita · 30% da tela · detalhes contextuais sem sair da consulta">
      <div className="flex flex-col gap-2">
        <VariantLabel name="Drawer de consulta" description="fecha por X, clique no fundo ou tecla Escape; abas mantêm a navegação no contexto" />
        <div className="flex min-h-72 items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50 p-6">
          <div className="text-center">
            <span className="mx-auto flex size-11 items-center justify-center rounded-xl bg-brand text-white shadow-sm">
              <FileTextIcon className="size-5" />
            </span>
            <p className="mt-3 font-archivo text-base font-black text-ink">Processo selecionado</p>
            <p className="mt-1 text-sm text-muted">6074.2026/0004731-7</p>
            <Btn variant="primary" size="md" onClick={() => setOpen(true)} className="mt-5">Abrir detalhes</Btn>
          </div>
        </div>
      </div>

      <ProcessSlideOver
        open={open}
        onClose={() => setOpen(false)}
        processNumber="6074.2026/0004731-7"
        details={
          <div className="flex flex-col gap-5">
            <div className="rounded-xl border border-brand/15 bg-brand/[0.035] p-4">
              <p className="text-[10px] font-black uppercase tracking-[0.16em] text-brand">Situação atual</p>
              <p className="mt-1 font-archivo text-base font-black text-ink">Em análise técnica</p>
              <p className="mt-1 text-xs leading-5 text-ink-soft">Aguardando manifestação da unidade responsável.</p>
            </div>
            <dl className="divide-y divide-line rounded-xl border border-line">
              {[
                ['Órgão', 'SMDHC'],
                ['Unidade', 'CPM — Coordenação de Políticas para Mulheres'],
                ['Interessado', 'Associação de Ajuda Mútua Jardim Paquetá'],
                ['Assunto', 'Projeto Humanização Familiar'],
              ].map(([label, value]) => (
                <div key={label} className="px-4 py-3">
                  <dt className="text-[10px] font-bold uppercase tracking-wider text-muted">{label}</dt>
                  <dd className="mt-1 text-sm leading-5 text-ink">{value}</dd>
                </div>
              ))}
            </dl>
          </div>
        }
        history={
          <ol className="relative ml-2 border-l border-slate-200 pl-5">
            {[
              ['01 out. 2026 · 14:30', 'Encaminhado para análise técnica', 'CPM'],
              ['29 set. 2026 · 10:18', 'Documentação complementar anexada', 'Interessado'],
              ['24 set. 2026 · 16:42', 'Processo recebido pela unidade', 'Protocolo SMDHC'],
            ].map(([date, event, author]) => (
              <li key={date} className="relative pb-6 last:pb-0">
                <span className="absolute -left-[1.65rem] top-1 size-2.5 rounded-full border-2 border-white bg-brand ring-1 ring-brand/30" />
                <p className="text-[11px] font-bold tabular-nums text-muted">{date}</p>
                <p className="mt-1 text-sm font-semibold text-ink">{event}</p>
                <p className="mt-1 text-xs text-ink-soft">por {author}</p>
              </li>
            ))}
          </ol>
        }
      />
    </PageSection>
  )
}

/* ── Barra tripla de execução ───────────────────────────────────────────── */
function StackedBarSection() {
  const rows = [
    { thematic: 'Saúde', empenhado: 82.2, liquidado: 68.4, pago: 61.7 },
    { thematic: 'Educação', empenhado: 92, liquidado: 74.8, pago: 66.2 },
    { thematic: 'Tecnologia', empenhado: 31.58, liquidado: 23.4, pago: 18.9 },
  ]

  return (
    <PageSection level={2} title="Barra Tripla de Execução" description="Célula compacta para comparar Empenhado, Liquidado e Pago em uma única leitura">
      <div className="flex flex-col gap-2">
        <VariantLabel name="Célula de tabela" description="segmentos proporcionais · altura de 8px · leitura complementar aos valores financeiros" />
        <div className="overflow-hidden rounded-xl border border-line bg-white shadow-[0_8px_24px_rgba(15,23,42,0.04)]">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line bg-slate-50 px-5 py-3 text-[11px] font-semibold text-ink-soft">
            {[
              ['bg-brand', 'Empenhado'],
              ['bg-sky-500', 'Liquidado'],
              ['bg-emerald-500', 'Pago'],
            ].map(([color, label]) => (
              <span key={label} className="inline-flex items-center gap-1.5"><span className={cn('size-2 rounded-sm', color)} />{label}</span>
            ))}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px]">
              <thead>
                <tr className="border-b border-line text-left text-[10px] font-bold uppercase tracking-wider text-muted">
                  <th className="px-5 py-3">Temática</th>
                  <th className="px-5 py-3 text-right">Empenhado</th>
                  <th className="px-5 py-3 text-right">Liquidado</th>
                  <th className="px-5 py-3 text-right">Pago</th>
                  <th className="px-5 py-3">Composição</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.thematic} className="border-b border-slate-100 last:border-0 hover:bg-slate-50/70">
                    <td className="px-5 py-4 text-sm font-semibold text-ink">{row.thematic}</td>
                    <td className="px-5 py-4 text-right text-sm tabular-nums text-ink-soft">R$ {row.empenhado.toLocaleString('pt-BR', { minimumFractionDigits: 2 })} mi</td>
                    <td className="px-5 py-4 text-right text-sm tabular-nums text-ink-soft">R$ {row.liquidado.toLocaleString('pt-BR', { minimumFractionDigits: 2 })} mi</td>
                    <td className="px-5 py-4 text-right text-sm tabular-nums text-ink-soft">R$ {row.pago.toLocaleString('pt-BR', { minimumFractionDigits: 2 })} mi</td>
                    <td className="px-5 py-4"><ExecutionStackedBarCell empenhado={row.empenhado} liquidado={row.liquidado} pago={row.pago} className="w-40" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </PageSection>
  )
}

/* ── Sidebar de filtros ─────────────────────────────────────────────────── */
function FilterSidebarSection() {
  return (
    <PageSection level={2} title="Sidebar de Filtros" description="Seções colapsáveis · seleção múltipla por parlamentar · status por toggle">
      <div className="flex flex-col gap-2">
        <VariantLabel name="Filtros de emendas" description="contadores de seleção, limpeza rápida e controles nativos acessíveis" />
        <div className="min-h-[580px] rounded-xl border border-slate-100 bg-slate-50 p-5">
          <EmendaFilterSidebar />
        </div>
      </div>
    </PageSection>
  )
}

/* ── Treemap parlamentar ────────────────────────────────────────────────── */
function TreemapSection() {
  const parliamentarians = [
    { name: 'Ana Pimentel', party: 'PT · MG', value: 28.4 },
    { name: 'João Campos', party: 'PSB · PE', value: 22.6 },
    { name: 'Tabata Amaral', party: 'PSB · SP', value: 17.8 },
    { name: 'Sâmia Bomfim', party: 'PSOL · SP', value: 14.1 },
    { name: 'Erika Hilton', party: 'PSOL · SP', value: 10.7 },
    { name: 'Benedita da Silva', party: 'PT · RJ', value: 8.9 },
  ]

  return (
    <PageSection level={2} title="Treemap por Parlamentar" description="Distribuição do volume orçamentário de emendas por autor">
      <div className="flex flex-col gap-2">
        <VariantLabel name="Volume orçamentário" description="área proporcional ao valor recebido · hover revela o detalhamento financeiro" />
        <div className="rounded-xl border border-line bg-white p-5 shadow-[0_8px_24px_rgba(15,23,42,0.04)]">
          <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-archivo text-base font-black text-ink">Emendas parlamentares por autor</p>
              <p className="mt-1 text-xs text-muted">Exercício 2026 · valores atualizados em milhões de reais</p>
            </div>
            <span className="rounded-full bg-emerald-50 px-3 py-1.5 text-[11px] font-bold text-emerald-700">6 parlamentares</span>
          </div>
          <ParliamentaryTreemap data={parliamentarians} />
          <div className="mt-4 flex flex-wrap gap-x-4 gap-y-2 text-[11px] text-muted">
            <span className="font-semibold text-ink-soft">Escala:</span>
            <span>cada bloco representa o volume relativo de recursos destinados</span>
            <span className="text-brand">Passe o cursor para detalhar</span>
          </div>
        </div>
      </div>
    </PageSection>
  )
}

/* ══════════════════════════════════════════════════════════════════════════
   PAGE ROOT
   ══════════════════════════════════════════════════════════════════════════ */

type Tab = 'atoms' | 'molecules' | 'expandable' | 'stackedBar' | 'filters' | 'treemap' | 'empty' | 'slideOver' | 'tooltip'

export function DesignSystem() {
  const [tab, setTab] = useState<Tab>('atoms')

  return (
    <div className="flex w-full flex-col bg-canvas pb-20">

      {/* ── Page hero ─────────────────────────────────────────────────────── */}
      <div className="border-b border-line bg-white px-4 pt-8 pb-0 sm:px-6 lg:px-8">
        <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-brand">
              Atomic Design · v1.0
            </p>
            <h2 className="mt-1 font-archivo text-3xl font-black tracking-tight text-ink">
              Sistema de Design
            </h2>
            <p className="mt-2 max-w-lg text-sm text-ink-soft">
              Biblioteca de componentes reutilizáveis — Painel de Execução Orçamentária
              da Prefeitura de São Paulo. Todos os estados interativos documentados e
              demonstráveis ao vivo.
            </p>
          </div>

          {/* Quick legend */}
          <div className="mt-4 flex flex-wrap items-center gap-2 sm:mt-0 sm:flex-col sm:items-end">
            {(['default', 'hover', 'active', 'focus', 'disabled'] as StateKey[]).map((s) => (
              <StateChip key={s} state={s} />
            ))}
          </div>
        </div>

        {/* Sub-tabs */}
        <div className="mt-6 flex gap-0.5">
          {([
            { key: 'atoms' as Tab,     label: 'Átomos',    count: 'Btn · Input · Search' },
            { key: 'molecules' as Tab, label: 'Moléculas', count: 'MetricCard · ContentCard · ActionCard' },
            { key: 'expandable' as Tab, label: 'Linha expansível', count: 'Temática · Projetos / Atividades' },
            { key: 'stackedBar' as Tab, label: 'Barra tripla', count: 'Empenhado · Liquidado · Pago' },
            { key: 'filters' as Tab, label: 'Filtros laterais', count: 'Checkbox · Toggle · Accordion' },
            { key: 'treemap' as Tab, label: 'Treemap', count: 'Volume por parlamentar' },
            { key: 'empty' as Tab, label: 'Empty State', count: 'Consulta sem resultados' },
            { key: 'slideOver' as Tab, label: 'Slide-over', count: 'Processo · Detalhes · Histórico' },
            { key: 'tooltip' as Tab,   label: 'Tooltip',   count: 'TooltipCard · Tooltip wrapper' },
          ]).map((item) => (
            <button
              key={item.key}
              onClick={() => setTab(item.key)}
              className={cn(
                'relative flex flex-col items-start px-5 py-3 transition-colors',
                'rounded-t-lg border-t border-x',
                tab === item.key
                  ? 'border-line bg-canvas text-ink -mb-px pb-4'
                  : 'border-transparent bg-transparent text-muted hover:text-ink',
              )}
            >
              <span className="font-archivo text-sm font-bold">{item.label}</span>
              <span className="text-[10px] text-muted">{item.count}</span>
            </button>
          ))}
        </div>
      </div>

      {/* ── Content ───────────────────────────────────────────────────────── */}
      <div className="flex flex-col gap-12 px-4 py-10 sm:px-6 lg:px-8">
        {tab === 'atoms' && (
          <>
            <ButtonsSection />
            <SearchInputSection />
            <TextInputSection />
          </>
        )}
        {tab === 'molecules' && (
          <>
            <MetricCardSection />
            <ContentCardSection />
            <ActionCardSection />
          </>
        )}
        {tab === 'expandable' && <ExpandableRowSection />}
        {tab === 'stackedBar' && <StackedBarSection />}
        {tab === 'filters' && <FilterSidebarSection />}
        {tab === 'treemap' && <TreemapSection />}
        {tab === 'empty' && <EmptyStateSection />}
        {tab === 'slideOver' && <SlideOverSection />}
        {tab === 'tooltip' && <TooltipSection />}
      </div>
    </div>
  )
}

'use client'

/**
 * Atomic Design — Biblioteca de Componentes
 * Nível 1: Átomos  (Btn, IconBtn, SearchInput, TextInput)
 * Nível 2: Moléculas (BaseCard, MetricCard, ContentCard, ActionCard)
 */
import { type ButtonHTMLAttributes, type ReactNode, useEffect, useId, useState } from 'react'
import { ResponsiveContainer, Treemap, type TreemapNode } from 'recharts'
import { cn } from './ui'

/* ── Inline icons ─────────────────────────────────────────────────────────── */
export function SearchIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="11" cy="11" r="8" /><path d="m21 21-4.3-4.3" />
    </svg>
  )
}
export function XCircleIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="10" /><path d="m15 9-6 6M9 9l6 6" />
    </svg>
  )
}
export function ChevronRightIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m9 18 6-6-6-6" />
    </svg>
  )
}
export function ChevronDownIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m6 9 6 6 6-6" />
    </svg>
  )
}
export function PlusIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 5v14M5 12h14" />
    </svg>
  )
}
export function TrashIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3 6h18M19 6l-1 14H6L5 6M10 11v6M14 11v6M9 6V4h6v2" />
    </svg>
  )
}
export function FileTextIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z" />
      <polyline points="14 2 14 8 20 8" /><line x1="16" y1="13" x2="8" y2="13" /><line x1="16" y1="17" x2="8" y2="17" />
    </svg>
  )
}
export function BarChartIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <line x1="18" y1="20" x2="18" y2="10" /><line x1="12" y1="20" x2="12" y2="4" /><line x1="6" y1="20" x2="6" y2="14" /><line x1="2" y1="20" x2="22" y2="20" />
    </svg>
  )
}
export function DownloadIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="7 10 12 15 17 10" /><line x1="12" y1="15" x2="12" y2="3" />
    </svg>
  )
}
export function EditIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" /><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
    </svg>
  )
}

/* ════════════════════════════════════════════════════════════════════════════
   NÍVEL 1 · ÁTOMOS
   ════════════════════════════════════════════════════════════════════════════ */

/* ── Btn ─────────────────────────────────────────────────────────────────── */
export type BtnVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'danger-ghost' | 'accent'
export type BtnSize    = 'sm' | 'md' | 'lg'

const BTN_VARIANT: Record<BtnVariant, string> = {
  primary:
    'bg-brand text-white border-transparent ' +
    'hover:bg-[#183380] active:bg-[#102560] active:scale-[0.97]',
  secondary:
    'bg-white text-brand border-brand ' +
    'hover:bg-blue-50 hover:border-blue-700 active:bg-blue-100 active:border-blue-800 active:scale-[0.97]',
  ghost:
    'bg-transparent text-ink-soft border-line ' +
    'hover:bg-slate-50 hover:text-ink hover:border-slate-300 active:bg-slate-100 active:scale-[0.97]',
  danger:
    'bg-danger text-white border-transparent ' +
    'hover:bg-red-700 active:bg-red-800 active:scale-[0.97]',
  'danger-ghost':
    'bg-transparent text-danger border-danger ' +
    'hover:bg-red-50 active:bg-red-100 active:scale-[0.97]',
  accent:
    'bg-orange-500 text-white border-transparent ' +
    'hover:bg-orange-600 active:bg-orange-700 active:scale-[0.97]',
}

const BTN_SIZE: Record<BtnSize, string> = {
  sm: 'px-3 py-1.5 text-xs gap-1.5 rounded-md',
  md: 'px-4 py-2.5 text-[13px] gap-2 rounded-lg',
  lg: 'px-5 py-3 text-sm gap-2.5 rounded-xl',
}

export function Btn({
  variant = 'primary',
  size = 'md',
  className,
  style,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: BtnVariant
  size?: BtnSize
}) {
  return (
    <button
      style={style}
      className={cn(
        'inline-flex items-center justify-center font-bold border',
        'transition-all duration-150 select-none',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2',
        'disabled:cursor-not-allowed disabled:opacity-40 disabled:pointer-events-none',
        BTN_VARIANT[variant],
        BTN_SIZE[size],
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  )
}

/* ── IconBtn ─────────────────────────────────────────────────────────────── */
const ICON_SIZE: Record<BtnSize, string> = {
  sm: 'size-7 rounded-md',
  md: 'size-9 rounded-lg',
  lg: 'size-11 rounded-xl',
}

export function IconBtn({
  variant = 'ghost',
  size = 'md',
  className,
  style,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: BtnVariant
  size?: BtnSize
}) {
  return (
    <button
      style={style}
      className={cn(
        'inline-flex items-center justify-center border',
        'transition-all duration-150 select-none',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2',
        'disabled:cursor-not-allowed disabled:opacity-40 disabled:pointer-events-none',
        BTN_VARIANT[variant],
        ICON_SIZE[size],
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  )
}

/* ── SearchInput ─────────────────────────────────────────────────────────── */
export function SearchInput({
  placeholder = 'Pesquisar…',
  value: ext,
  onChange,
  disabled = false,
  className,
  style,
}: {
  placeholder?: string
  value?: string
  onChange?: (v: string) => void
  disabled?: boolean
  className?: string
  style?: React.CSSProperties
}) {
  const [val, setVal] = useState('')
  const value = ext ?? val

  const set = (v: string) => { setVal(v); onChange?.(v) }

  return (
    <div
      style={style}
      className={cn(
        'group relative flex h-10 w-full items-center gap-2.5 rounded-lg border bg-white px-3.5',
        'border-line transition-all duration-150',
        'hover:border-slate-300',
        'focus-within:border-brand focus-within:shadow-[0_0_0_3px_rgba(30,58,138,0.10)]',
        disabled && 'pointer-events-none cursor-not-allowed bg-slate-50 opacity-50',
        className,
      )}
    >
      <SearchIcon className={cn(
        'size-4 shrink-0 text-slate-400 transition-colors duration-150',
        'group-focus-within:text-brand',
      )} />
      <input
        type="search"
        value={value}
        placeholder={placeholder}
        disabled={disabled}
        onChange={(e) => set(e.target.value)}
        className="min-w-0 flex-1 bg-transparent text-sm text-ink outline-none placeholder:text-slate-400 [&::-webkit-search-cancel-button]:hidden"
      />
      {value && !disabled && (
        <button
          type="button"
          tabIndex={-1}
          onClick={() => set('')}
          aria-label="Limpar busca"
          className="shrink-0 text-slate-400 transition-colors hover:text-ink"
        >
          <XCircleIcon className="size-4" />
        </button>
      )}
    </div>
  )
}

/* ── TextInput ───────────────────────────────────────────────────────────── */
export function TextInput({
  label,
  hint,
  error,
  placeholder,
  value,
  onChange,
  disabled,
  readOnly,
  type = 'text',
  className,
  style,
}: {
  label?: string
  hint?: string
  error?: string
  placeholder?: string
  value?: string
  onChange?: (v: string) => void
  disabled?: boolean
  readOnly?: boolean
  type?: string
  className?: string
  style?: React.CSSProperties
}) {
  const id = useId()

  return (
    <div className={cn('flex flex-col gap-1.5', className)} style={style}>
      {label && (
        <label htmlFor={id} className={cn(
          'text-[11px] font-bold uppercase tracking-wider select-none',
          error ? 'text-danger' : 'text-ink-soft',
        )}>
          {label}
        </label>
      )}
      <input
        id={id}
        type={type}
        value={value}
        placeholder={placeholder}
        disabled={disabled}
        readOnly={readOnly}
        onChange={(e) => onChange?.(e.target.value)}
        className={cn(
          'w-full rounded-lg border px-3.5 py-2.5 text-sm text-ink outline-none transition-all duration-150',
          'placeholder:text-slate-400',
          'hover:border-slate-300',
          'focus:border-brand focus:shadow-[0_0_0_3px_rgba(30,58,138,0.10)]',
          'disabled:cursor-not-allowed disabled:opacity-50 disabled:bg-slate-50',
          'read-only:cursor-default read-only:bg-slate-50/60 read-only:text-ink-soft',
          error ? 'border-danger focus:border-danger focus:shadow-[0_0_0_3px_rgba(220,38,38,0.10)]' : 'border-line',
        )}
      />
      {(hint || error) && (
        <span className={cn('text-[11px] font-medium', error ? 'text-danger' : 'text-muted')}>
          {error ?? hint}
        </span>
      )}
    </div>
  )
}

/* ════════════════════════════════════════════════════════════════════════════
   NÍVEL 2 · MOLÉCULAS
   ════════════════════════════════════════════════════════════════════════════ */

const CARD_SHADOW = '0 1px 3px 0 rgba(15,23,42,0.07),0 1px 2px -1px rgba(15,23,42,0.05)'
const CARD_HOVER_SHADOW = '0 6px 20px -4px rgba(15,23,42,0.11),0 2px 4px -2px rgba(15,23,42,0.06)'

/* ── BaseCard ────────────────────────────────────────────────────────────── */
export function BaseCard({
  children,
  className,
  style,
  disabled,
  onClick,
}: {
  children: ReactNode
  className?: string
  style?: React.CSSProperties
  disabled?: boolean
  onClick?: () => void
}) {
  const interactive = !!onClick && !disabled
  return (
    <div
      role={interactive ? 'button' : undefined}
      tabIndex={interactive ? 0 : undefined}
      onClick={disabled ? undefined : onClick}
      onKeyDown={interactive ? (e) => { if (e.key === 'Enter' || e.key === ' ') onClick() } : undefined}
      style={{ boxShadow: CARD_SHADOW, ...style }}
      className={cn(
        'rounded-xl border border-line bg-white transition-all duration-150',
        interactive && 'cursor-pointer hover:border-slate-300 hover:-translate-y-0.5 active:translate-y-0 active:bg-slate-50/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2',
        disabled && 'cursor-not-allowed opacity-40 pointer-events-none select-none',
        className,
      )}
    >
      {children}
    </div>
  )
}

/* ── MetricCard ──────────────────────────────────────────────────────────── */
export type MetricTrend = { label: string; dir: 'up' | 'down' | 'flat' }

export function MetricCard({
  label,
  value,
  sub,
  trend,
  accent,
  disabled,
  onClick,
  className,
  style,
}: {
  label: string
  value: string
  sub?: string
  trend?: MetricTrend
  accent?: 'blue' | 'green' | 'amber' | 'red'
  disabled?: boolean
  onClick?: () => void
  className?: string
  style?: React.CSSProperties
}) {
  const accentColor: Record<string, string> = {
    blue: 'bg-brand', green: 'bg-emerald-500', amber: 'bg-amber-500', red: 'bg-danger',
  }
  const trendClass = trend?.dir === 'up' ? 'text-emerald-700' : trend?.dir === 'down' ? 'text-danger' : 'text-muted'
  const trendIcon  = trend?.dir === 'up' ? '▲' : trend?.dir === 'down' ? '▼' : '→'

  return (
    <BaseCard className={cn('relative overflow-hidden p-4', className)} disabled={disabled} onClick={onClick} style={style}>
      {accent && <span className={cn('absolute inset-y-0 left-0 w-1', accentColor[accent])} aria-hidden="true" />}
      <div className={accent ? 'pl-3' : ''}>
        <p className="text-[11px] font-bold uppercase tracking-wider text-muted">{label}</p>
        <p className="mt-1.5 font-archivo text-2xl font-black tabular-nums text-ink leading-none">{value}</p>
        {sub   && <p className="mt-1 text-xs text-muted">{sub}</p>}
        {trend && <p className={cn('mt-2 text-xs font-semibold tabular-nums', trendClass)}>{trendIcon} {trend.label}</p>}
      </div>
    </BaseCard>
  )
}

/* ── ContentCard ─────────────────────────────────────────────────────────── */
export function ContentCard({
  title,
  description,
  eyebrow,
  badge,
  badgeTone = 'slate',
  footer,
  disabled,
  onClick,
  className,
  style,
}: {
  title: string
  description?: string
  eyebrow?: string
  badge?: string
  badgeTone?: 'blue' | 'green' | 'amber' | 'red' | 'slate'
  footer?: ReactNode
  disabled?: boolean
  onClick?: () => void
  className?: string
  style?: React.CSSProperties
}) {
  const badgeClx: Record<string, string> = {
    blue:  'bg-blue-50 text-blue-700 border-blue-200',
    green: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    amber: 'bg-amber-50 text-amber-700 border-amber-200',
    red:   'bg-red-50 text-red-700 border-red-200',
    slate: 'bg-slate-100 text-slate-600 border-slate-200',
  }
  return (
    <BaseCard className={cn('flex flex-col p-5', className)} disabled={disabled} onClick={onClick} style={style}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          {eyebrow && <p className="mb-1 text-[10px] font-bold uppercase tracking-wider text-muted">{eyebrow}</p>}
          <h3 className="font-archivo font-bold leading-snug text-ink">{title}</h3>
          {description && <p className="mt-1.5 text-sm leading-relaxed text-ink-soft">{description}</p>}
        </div>
        {badge && (
          <span className={cn('shrink-0 rounded-full border px-2.5 py-0.5 text-[11px] font-bold whitespace-nowrap', badgeClx[badgeTone])}>
            {badge}
          </span>
        )}
      </div>
      {footer && <div className="mt-4 border-t border-line pt-4">{footer}</div>}
    </BaseCard>
  )
}

/* ── ActionCard ──────────────────────────────────────────────────────────── */
export function ActionCard({
  icon,
  title,
  description,
  disabled,
  onClick,
  className,
  style,
}: {
  icon?: ReactNode
  title: string
  description?: string
  disabled?: boolean
  onClick?: () => void
  className?: string
  style?: React.CSSProperties
}) {
  const interactive = !!onClick && !disabled
  return (
    <BaseCard className={cn('group flex items-center gap-4 p-4', className)} disabled={disabled} onClick={onClick} style={style}>
      {icon && (
        <div className={cn(
          'flex size-10 shrink-0 items-center justify-center rounded-lg',
          'bg-brand/10 text-brand transition-all duration-150',
          interactive && 'group-hover:bg-brand group-hover:text-white',
        )}>
          {icon}
        </div>
      )}
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-ink">{title}</p>
        {description && <p className="mt-0.5 truncate text-xs text-muted">{description}</p>}
      </div>
      <ChevronRightIcon className={cn(
        'size-4 shrink-0 text-slate-300 transition-colors duration-150',
        interactive && 'group-hover:text-brand',
      )} />
    </BaseCard>
  )
}

/* ── ExpandableTableRow ────────────────────────────────────────────────── */
export type ExpandableProject = {
  code: string
  title: string
  budget: string
  committed: string
  pct: number
  balance: string
}

type BudgetExpandableRowProps = {
  thematic: string
  projectCount?: number
  budget: string
  committed: string
  pct: number
  projects: ExpandableProject[]
  defaultOpen?: boolean
}

export type ExpandableCustomRow = {
  label: string
  cells: ReactNode[]
  details: ReactNode
  colSpan: number
}

type CustomExpandableRowProps = {
  custom: ExpandableCustomRow
  defaultOpen?: boolean
}

export function ExpandableTableRow(props: BudgetExpandableRowProps | CustomExpandableRowProps) {
  const { defaultOpen = false } = props
  const [open, setOpen] = useState(defaultOpen)
  const contentId = useId()

  if ('custom' in props) {
    const { custom } = props
    return (
      <>
        <tr className={cn('group border-b border-line transition-colors', open ? 'bg-brand/[0.035]' : 'hover:bg-slate-50')}>
          <td className="py-3.5 pl-4 pr-3">
            <button type="button" onClick={() => setOpen((value) => !value)} aria-expanded={open} aria-controls={contentId} className="flex min-w-0 items-center gap-3 text-left focus-visible:outline-none">
              <span className={cn('flex size-7 shrink-0 items-center justify-center rounded-md border transition-all duration-200', open ? 'border-brand bg-brand text-white shadow-sm' : 'border-slate-200 bg-white text-slate-500 group-hover:border-brand/35 group-hover:text-brand')}>
                <ChevronDownIcon className={cn('size-4 transition-transform duration-200', !open && '-rotate-90')} />
              </span>
              <span className="min-w-0 truncate text-sm font-bold text-ink">{custom.label}</span>
            </button>
          </td>
          {custom.cells.map((cell, index) => <td key={index} className="px-3 py-3.5 text-sm text-ink-soft">{cell}</td>)}
        </tr>
        {open && <tr id={contentId} className="border-b border-line bg-slate-50/80"><td colSpan={custom.colSpan} className="p-0"><div className="border-l-2 border-brand/35 px-5 py-4 sm:ml-7">{custom.details}</div></td></tr>}
      </>
    )
  }

  const { thematic, projectCount, budget, committed, pct, projects } = props
  const clampedPct = Math.min(Math.max(pct, 0), 100)
  const tone = pct >= 80 ? 'bg-emerald-500' : pct >= 55 ? 'bg-amber-500' : 'bg-red-500'

  return (
    <>
      <tr className={cn('group border-b border-line transition-colors', open ? 'bg-brand/[0.035]' : 'hover:bg-slate-50')}>
        <td className="py-3.5 pl-4 pr-3">
          <button
            type="button"
            onClick={() => setOpen((value) => !value)}
            aria-expanded={open}
            aria-controls={contentId}
            className="flex min-w-0 items-center gap-3 text-left focus-visible:outline-none"
          >
            <span className={cn(
              'flex size-7 shrink-0 items-center justify-center rounded-md border transition-all duration-200',
              open ? 'border-brand bg-brand text-white shadow-sm' : 'border-slate-200 bg-white text-slate-500 group-hover:border-brand/35 group-hover:text-brand',
            )}>
              <ChevronDownIcon className={cn('size-4 transition-transform duration-200', !open && '-rotate-90')} />
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-bold text-ink">{thematic}</span>
              <span className="mt-0.5 block text-[11px] text-muted">
                {projectCount ?? projects.length} {projectCount === 1 ? 'projeto / atividade' : 'projetos / atividades'}
              </span>
            </span>
          </button>
        </td>
        <td className="px-3 py-3.5 text-right text-sm font-semibold tabular-nums text-ink">{budget}</td>
        <td className="px-3 py-3.5 text-right text-sm tabular-nums text-ink-soft">{committed}</td>
        <td className="px-4 py-3.5">
          <div className="ml-auto flex w-28 items-center justify-end gap-2">
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-200">
              <span className={cn('block h-full rounded-full', tone)} style={{ width: `${clampedPct}%` }} />
            </div>
            <span className="w-8 text-right text-xs font-bold tabular-nums text-ink">{pct}%</span>
          </div>
        </td>
      </tr>
      {open && (
        <tr id={contentId} className="border-b border-line bg-slate-50/80">
          <td colSpan={4} className="p-0">
            <div className="border-l-2 border-brand/35 px-5 py-4 sm:ml-7">
              <div className="mb-3 flex items-center justify-between gap-3">
                <p className="text-[10px] font-black uppercase tracking-[0.16em] text-brand">Projetos / atividades vinculados</p>
                <span className="rounded-full bg-brand/10 px-2.5 py-1 text-[10px] font-bold tabular-nums text-brand">{projects.length} itens</span>
              </div>
              <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
                <table className="w-full min-w-[680px] text-left">
                  <thead className="bg-slate-100/80 text-[10px] font-bold uppercase tracking-wider text-muted">
                    <tr>
                      <th className="px-4 py-2.5">Código</th>
                      <th className="px-4 py-2.5">Projeto / atividade</th>
                      <th className="px-4 py-2.5 text-right">Dotação atual</th>
                      <th className="px-4 py-2.5 text-right">Empenhado</th>
                      <th className="px-4 py-2.5 text-right">Execução</th>
                      <th className="px-4 py-2.5 text-right">Saldo</th>
                    </tr>
                  </thead>
                  <tbody>
                    {projects.map((project) => (
                      <tr key={project.code} className="border-t border-slate-100 text-xs text-ink-soft">
                        <td className="px-4 py-3 font-medium tabular-nums text-slate-500">{project.code}</td>
                        <td className="px-4 py-3 font-semibold text-ink">{project.title}</td>
                        <td className="px-4 py-3 text-right tabular-nums">{project.budget}</td>
                        <td className="px-4 py-3 text-right tabular-nums">{project.committed}</td>
                        <td className="px-4 py-3 text-right font-semibold tabular-nums text-ink">{project.pct}%</td>
                        <td className="px-4 py-3 text-right tabular-nums">{project.balance}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  )
}

/* ── EmptyState ────────────────────────────────────────────────────────── */
export function EmptyState({
  title = 'Nenhum processo encontrado',
  description = 'Não localizamos processos com os filtros selecionados. Revise os critérios da busca ou limpe os filtros para consultar todos os registros.',
  actionLabel = 'Limpar filtros',
  onAction,
  className,
}: {
  title?: string
  description?: string
  actionLabel?: string
  onAction?: () => void
  className?: string
}) {
  return (
    <section className={cn('flex flex-col items-center px-5 py-12 text-center sm:px-10 sm:py-16', className)} aria-labelledby="empty-state-title">
      <div className="relative mb-6 flex size-28 items-center justify-center" aria-hidden="true">
        <span className="absolute inset-0 rounded-[2rem] bg-brand/5 ring-1 ring-brand/10" />
        <span className="absolute -right-1 top-2 size-5 rounded-full bg-amber-300/70" />
        <svg viewBox="0 0 120 120" className="relative size-24 drop-shadow-[0_8px_10px_rgba(30,58,138,0.12)]" fill="none">
          <path d="M31 25.5A7.5 7.5 0 0 1 38.5 18h30.8L89 37.7v39.8A7.5 7.5 0 0 1 81.5 85h-43A7.5 7.5 0 0 1 31 77.5v-52Z" fill="white" stroke="#1E3A8A" strokeWidth="3" />
          <path d="M69 18v13a7 7 0 0 0 7 7h13" fill="#DBEAFE" stroke="#1E3A8A" strokeWidth="3" strokeLinejoin="round" />
          <path d="M44 49h31M44 60h20" stroke="#94A3B8" strokeWidth="3" strokeLinecap="round" />
          <circle cx="70" cy="76" r="13" fill="#FEF3C7" stroke="#D97706" strokeWidth="3" />
          <path d="m79.5 85.5 8 8" stroke="#D97706" strokeWidth="4" strokeLinecap="round" />
          <path d="M65.5 76h9" stroke="#D97706" strokeWidth="3" strokeLinecap="round" />
        </svg>
      </div>
      <p className="mb-2 text-[10px] font-black uppercase tracking-[0.2em] text-brand">Consulta de processos</p>
      <h3 id="empty-state-title" className="font-archivo text-xl font-black tracking-tight text-ink">{title}</h3>
      <p className="mt-2 max-w-md text-sm leading-6 text-ink-soft">{description}</p>
      {onAction && (
        <Btn variant="secondary" size="md" onClick={onAction} className="mt-6">
          <svg className="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M20 11a8.1 8.1 0 0 0-15.5-2M4 5v4h4" />
            <path d="M4 13a8.1 8.1 0 0 0 15.5 2M20 19v-4h-4" />
          </svg>
          {actionLabel}
        </Btn>
      )}
    </section>
  )
}

/* ── ProcessSlideOver ──────────────────────────────────────────────────── */
export function ProcessSlideOver({
  open,
  onClose,
  eyebrow = 'Processo SEI',
  processNumber,
  details,
  history,
}: {
  open: boolean
  onClose: () => void
  /** Rótulo pequeno acima do número. Padrão: "Processo SEI". */
  eyebrow?: string
  processNumber: string
  details: ReactNode
  history: ReactNode
}) {
  const [tab, setTab] = useState<'details' | 'history'>('details')
  const titleId = useId()

  useEffect(() => {
    if (!open) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, onClose])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-[100] flex justify-end" role="presentation">
      <button type="button" aria-label="Fechar painel" onClick={onClose} className="absolute inset-0 cursor-default bg-slate-950/30 backdrop-blur-[1px]" />
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="relative flex h-full w-full flex-col bg-white shadow-[-24px_0_60px_rgba(15,23,42,0.20)] sm:w-[30vw] sm:min-w-[420px]"
      >
        <header className="border-b border-line px-5 pb-0 pt-5">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <p className="text-[10px] font-black uppercase tracking-[0.18em] text-brand">{eyebrow}</p>
              <h2 id={titleId} className="mt-1 truncate font-archivo text-xl font-black tracking-tight text-ink">{processNumber}</h2>
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Fechar"
              className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-line text-slate-500 transition-colors hover:border-slate-300 hover:bg-slate-50 hover:text-ink"
            >
              <svg className="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" aria-hidden="true">
                <path d="m6 6 12 12M18 6 6 18" />
              </svg>
            </button>
          </div>
          <div className="mt-5 flex gap-5" role="tablist" aria-label="Informações do processo">
            {([
              { key: 'details' as const, label: 'Detalhes' },
              { key: 'history' as const, label: 'Histórico' },
            ]).map((item) => (
              <button
                key={item.key}
                type="button"
                role="tab"
                aria-selected={tab === item.key}
                onClick={() => setTab(item.key)}
                className={cn(
                  'relative pb-3 text-sm font-bold transition-colors',
                  tab === item.key ? 'text-brand' : 'text-muted hover:text-ink',
                )}
              >
                {item.label}
                {tab === item.key && <span className="absolute inset-x-0 -bottom-px h-0.5 bg-brand" />}
              </button>
            ))}
          </div>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto p-5">
          <div role="tabpanel">{tab === 'details' ? details : history}</div>
        </div>
        <footer className="border-t border-line bg-slate-50/70 px-5 py-4 text-[11px] text-muted">
          Dados atualizados em 01 out. 2026 · 14:30
        </footer>
      </aside>
    </div>
  )
}

/* ── ExecutionStackedBarCell ───────────────────────────────────────────── */
export function ExecutionStackedBarCell({
  empenhado,
  liquidado,
  pago,
  className,
}: {
  empenhado: number
  liquidado: number
  pago: number
  className?: string
}) {
  const values = [Math.max(empenhado, 0), Math.max(liquidado, 0), Math.max(pago, 0)]
  const total = values.reduce((sum, value) => sum + value, 0)
  const segments = [
    { label: 'Empenhado', value: values[0], color: 'bg-brand' },
    { label: 'Liquidado', value: values[1], color: 'bg-sky-500' },
    { label: 'Pago', value: values[2], color: 'bg-emerald-500' },
  ]

  return (
    <div
      className={cn('flex h-2 min-w-28 overflow-hidden rounded-full bg-slate-100 ring-1 ring-inset ring-slate-200/80', className)}
      role="img"
      aria-label={`Composição da execução: Empenhado ${empenhado}, Liquidado ${liquidado}, Pago ${pago}`}
    >
      {total === 0 ? (
        <span className="w-full bg-slate-200" />
      ) : (
        segments.map((segment) => segment.value > 0 && (
          <span
            key={segment.label}
            className={cn('h-full first:rounded-l-full last:rounded-r-full', segment.color)}
            style={{ width: `${(segment.value / total) * 100}%` }}
          />
        ))
      )}
    </div>
  )
}

/* ── Checkbox & ToggleSwitch ───────────────────────────────────────────── */
export function Checkbox({
  checked,
  onCheckedChange,
  label,
  description,
  disabled = false,
}: {
  checked: boolean
  onCheckedChange: (checked: boolean) => void
  label: string
  description?: string
  disabled?: boolean
}) {
  const id = useId()
  return (
    <label htmlFor={id} className={cn('group flex cursor-pointer items-start gap-3 rounded-lg px-2 py-2 transition-colors hover:bg-slate-50', disabled && 'cursor-not-allowed opacity-50')}>
      <input id={id} type="checkbox" checked={checked} disabled={disabled} onChange={(event) => onCheckedChange(event.target.checked)} className="peer sr-only" />
      <span className="mt-0.5 flex size-4 shrink-0 items-center justify-center rounded border border-slate-300 bg-white text-white transition-colors peer-checked:border-brand peer-checked:bg-brand peer-checked:[&>svg]:opacity-100 peer-focus-visible:ring-2 peer-focus-visible:ring-brand peer-focus-visible:ring-offset-2">
        <svg className="size-3 opacity-0 transition-opacity" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m3 8 3 3 7-7" /></svg>
      </span>
      <span className="min-w-0">
        <span className="block text-sm font-medium text-ink">{label}</span>
        {description && <span className="mt-0.5 block text-xs leading-4 text-muted">{description}</span>}
      </span>
    </label>
  )
}

export function ToggleSwitch({
  checked,
  onCheckedChange,
  label,
  description,
  disabled = false,
}: {
  checked: boolean
  onCheckedChange: (checked: boolean) => void
  label: string
  description?: string
  disabled?: boolean
}) {
  const id = useId()
  return (
    <label htmlFor={id} className={cn('group flex cursor-pointer items-center justify-between gap-3 rounded-lg px-2 py-2 transition-colors hover:bg-slate-50', disabled && 'cursor-not-allowed opacity-50')}>
      <span className="min-w-0">
        <span className="block text-sm font-medium text-ink">{label}</span>
        {description && <span className="mt-0.5 block text-xs leading-4 text-muted">{description}</span>}
      </span>
      <input id={id} type="checkbox" role="switch" checked={checked} disabled={disabled} onChange={(event) => onCheckedChange(event.target.checked)} className="peer sr-only" />
      <span className="relative h-5 w-9 shrink-0 rounded-full bg-slate-300 transition-colors peer-checked:bg-brand peer-focus-visible:ring-2 peer-focus-visible:ring-brand peer-focus-visible:ring-offset-2 after:absolute after:left-0.5 after:top-0.5 after:size-4 after:rounded-full after:bg-white after:shadow-sm after:transition-transform peer-checked:after:translate-x-4" aria-hidden="true" />
    </label>
  )
}

function FilterSection({
  title,
  count,
  open,
  onToggle,
  children,
}: {
  title: string
  count?: number
  open: boolean
  onToggle: () => void
  children: ReactNode
}) {
  return (
    <section className="border-b border-line last:border-b-0">
      <button type="button" onClick={onToggle} aria-expanded={open} className="flex w-full items-center justify-between gap-3 px-5 py-4 text-left hover:bg-slate-50">
        <span className="flex items-center gap-2">
          <span className="text-[11px] font-black uppercase tracking-[0.13em] text-ink">{title}</span>
          {!!count && <span className="rounded-full bg-brand/10 px-2 py-0.5 text-[10px] font-bold tabular-nums text-brand">{count}</span>}
        </span>
        <ChevronDownIcon className={cn('size-4 text-slate-500 transition-transform duration-200', !open && '-rotate-90')} />
      </button>
      {open && <div className="px-3 pb-4">{children}</div>}
    </section>
  )
}

export function EmendaFilterSidebar({ className }: { className?: string }) {
  const [openSections, setOpenSections] = useState({ parliamentarians: true, status: true })
  const [parliamentarians, setParliamentarians] = useState(['Ana Pimentel', 'João Campos'])
  const [statuses, setStatuses] = useState(['Em execução', 'Aprovada'])
  const parliamentarianOptions = [
    ['Ana Pimentel', 'PT · MG'],
    ['João Campos', 'PSB · PE'],
    ['Sâmia Bomfim', 'PSOL · SP'],
    ['Tabata Amaral', 'PSB · SP'],
  ]
  const statusOptions = [
    ['Aprovada', 'Recursos autorizados'],
    ['Em execução', 'Com empenho registrado'],
    ['Concluída', 'Objeto entregue'],
  ]
  const toggle = (value: string, values: string[], setValues: (values: string[]) => void) => {
    setValues(values.includes(value) ? values.filter((item) => item !== value) : [...values, value])
  }
  const clear = () => { setParliamentarians([]); setStatuses([]) }
  const activeFilters = parliamentarians.length + statuses.length

  return (
    <aside className={cn('w-full max-w-[340px] overflow-hidden rounded-xl border border-line bg-white shadow-[0_10px_28px_rgba(15,23,42,0.06)]', className)} aria-label="Filtros de emendas">
      <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-5">
        <div>
          <p className="text-[10px] font-black uppercase tracking-[0.18em] text-brand">Consulta</p>
          <h3 className="mt-1 font-archivo text-lg font-black text-ink">Filtros de emendas</h3>
        </div>
        <button type="button" onClick={clear} disabled={!activeFilters} className="mt-1 text-xs font-bold text-brand underline underline-offset-4 transition-colors hover:text-brand-bright disabled:cursor-not-allowed disabled:text-slate-400 disabled:no-underline">Limpar</button>
      </div>
      <FilterSection title="Parlamentares" count={parliamentarians.length} open={openSections.parliamentarians} onToggle={() => setOpenSections((value) => ({ ...value, parliamentarians: !value.parliamentarians }))}>
        <div className="flex flex-col gap-0.5">
          {parliamentarianOptions.map(([name, party]) => <Checkbox key={name} label={name} description={party} checked={parliamentarians.includes(name)} onCheckedChange={() => toggle(name, parliamentarians, setParliamentarians)} />)}
        </div>
      </FilterSection>
      <FilterSection title="Status da emenda" count={statuses.length} open={openSections.status} onToggle={() => setOpenSections((value) => ({ ...value, status: !value.status }))}>
        <div className="flex flex-col gap-0.5">
          {statusOptions.map(([name, description]) => <ToggleSwitch key={name} label={name} description={description} checked={statuses.includes(name)} onCheckedChange={() => toggle(name, statuses, setStatuses)} />)}
        </div>
      </FilterSection>
      <div className="bg-slate-50 px-5 py-3 text-xs text-muted"><span className="font-bold tabular-nums text-ink">{activeFilters}</span> filtros ativos</div>
    </aside>
  )
}

/* ── ParliamentaryTreemap ──────────────────────────────────────────────── */
export type ParliamentarianBudget = {
  name: string
  party: string
  value: number
}

const TREEMAP_COLORS = ['#123A75', '#176B87', '#0F766E', '#0E9F6E', '#2563EB', '#059669']

function TreemapBlock({ x, y, width, height, name, index, depth }: TreemapNode) {
  if (depth === 0) return <g />
  const fill = TREEMAP_COLORS[index % TREEMAP_COLORS.length]
  const canShowName = width > 96 && height > 42
  const canShowValue = width > 122 && height > 68
  return (
    <g>
      <rect x={x + 2} y={y + 2} width={Math.max(width - 4, 0)} height={Math.max(height - 4, 0)} rx={8} fill={fill} stroke="rgba(255,255,255,0.75)" strokeWidth={2} />
      {canShowName && <text x={x + 12} y={y + 23} fill="white" fontSize={12} fontWeight={700}>{name}</text>}
      {canShowValue && <text x={x + 12} y={y + 42} fill="rgba(255,255,255,0.76)" fontSize={10}>volume orçamentário</text>}
    </g>
  )
}

export function ParliamentaryTreemap({
  data,
  className,
}: {
  data: ParliamentarianBudget[]
  className?: string
}) {
  const [activeName, setActiveName] = useState<string | null>(null)
  const active = data.find((item) => item.name === activeName)
  const total = data.reduce((sum, item) => sum + item.value, 0)
  const brlMillions = (value: number) => `R$ ${value.toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} mi`

  return (
    <div className={cn('relative h-80 w-full overflow-hidden rounded-xl bg-slate-100', className)}>
      <ResponsiveContainer width="100%" height="100%">
        <Treemap
          data={data}
          dataKey="value"
          nameKey="name"
          content={TreemapBlock}
          isAnimationActive
          animationDuration={650}
          animationEasing="ease-out"
          onMouseEnter={(node) => { if (node.depth > 0) setActiveName(node.name) }}
          onMouseLeave={() => setActiveName(null)}
        />
      </ResponsiveContainer>
      <div className="pointer-events-none absolute left-4 top-4 rounded-lg border border-white/80 bg-white/90 px-3 py-2 shadow-sm backdrop-blur-sm">
        <p className="text-[9px] font-black uppercase tracking-[0.15em] text-muted">Volume mapeado</p>
        <p className="mt-0.5 font-archivo text-sm font-black tabular-nums text-ink">{brlMillions(total)}</p>
      </div>
      {active && (
        <div className="pointer-events-none absolute bottom-4 left-4 rounded-xl border border-slate-200/90 bg-white/95 px-3.5 py-3 shadow-lg backdrop-blur-sm">
          <p className="text-[10px] font-black uppercase tracking-[0.12em] text-brand">{active.party}</p>
          <p className="mt-0.5 text-sm font-bold text-ink">{active.name}</p>
          <p className="mt-1 text-xs tabular-nums text-ink-soft">{brlMillions(active.value)} · {((active.value / total) * 100).toFixed(1).replace('.', ',')}% do total</p>
        </div>
      )}
    </div>
  )
}

/* ════════════════════════════════════════════════════════════════════════════
   TOOLTIP FINANCEIRO
   ════════════════════════════════════════════════════════════════════════════ */

export type TooltipPlacement = 'top' | 'bottom' | 'left' | 'right'

function pctTone(pct: number) {
  if (pct >= 80) return { dot: 'bg-emerald-400', bar: 'bg-emerald-500', badge: 'bg-emerald-500/15 text-emerald-300', trend: 'text-emerald-400' }
  if (pct >= 55) return { dot: 'bg-amber-400',   bar: 'bg-amber-500',   badge: 'bg-amber-500/15 text-amber-300',     trend: 'text-amber-400' }
  return           { dot: 'bg-red-400',           bar: 'bg-red-500',     badge: 'bg-red-500/15 text-red-300',         trend: 'text-red-400' }
}

export function TooltipCard({
  title,
  value,
  pct,
  pctLabel = 'do orçamento total',
  trend,
}: {
  title: string
  value: string
  pct: number
  pctLabel?: string
  trend?: MetricTrend
}) {
  const tone = pctTone(pct)
  const trendCls  = !trend ? '' : trend.dir === 'up' ? 'text-emerald-400' : trend.dir === 'down' ? 'text-red-400' : 'text-slate-400'
  const trendIcon = !trend ? '' : trend.dir === 'up' ? '▲' : trend.dir === 'down' ? '▼' : '→'

  return (
    <div
      className="w-56 rounded-2xl border border-white/10 bg-slate-950 p-4"
      style={{ boxShadow: '0 24px 64px -12px rgba(0,0,0,0.65),0 4px 16px -4px rgba(0,0,0,0.4),inset 0 1px 0 rgba(255,255,255,0.05)' }}
    >
      {/* Cabeçalho: rótulo + tendência */}
      <div className="flex items-start justify-between gap-2">
        <p className="text-[9px] font-black uppercase tracking-[0.22em] text-slate-500">{title}</p>
        {trend && (
          <span className={cn('shrink-0 text-[10px] font-bold tabular-nums', trendCls)}>
            {trendIcon} {trend.label}
          </span>
        )}
      </div>

      {/* Valor principal */}
      <p className="mt-2 font-archivo text-[26px] font-black leading-none tabular-nums text-white">
        {value}
      </p>

      {/* Barra de execução */}
      <div className="mt-3.5 h-1 w-full overflow-hidden rounded-full bg-white/8">
        <span className={cn('block h-full rounded-full', tone.bar)} style={{ width: `${Math.min(pct, 100)}%` }} />
      </div>

      {/* Separador */}
      <div className="mt-3 h-px bg-white/8" />

      {/* Percentual */}
      <div className="mt-3 flex items-center gap-2.5">
        <span className={cn('inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-bold tabular-nums', tone.badge)}>
          <span className={cn('size-1.5 rounded-full', tone.dot)} />
          {pct}%
        </span>
        <span className="text-[11px] leading-tight text-slate-500">{pctLabel}</span>
      </div>
    </div>
  )
}

export function Tooltip({
  children,
  placement = 'top',
  ...card
}: {
  children: ReactNode
  placement?: TooltipPlacement
  title: string
  value: string
  pct: number
  pctLabel?: string
  trend?: MetricTrend
}) {
  const posTop    = 'bottom-full left-1/2 mb-3 -translate-x-1/2 translate-y-1.5 group-hover:translate-y-0'
  const posBottom = 'top-full left-1/2 mt-3 -translate-x-1/2 -translate-y-1.5 group-hover:translate-y-0'
  const posLeft   = 'right-full top-1/2 mr-3 -translate-y-1/2 translate-x-1.5 group-hover:translate-x-0'
  const posRight  = 'left-full top-1/2 ml-3 -translate-y-1/2 -translate-x-1.5 group-hover:translate-x-0'

  const pos = { top: posTop, bottom: posBottom, left: posLeft, right: posRight }[placement]

  return (
    <div className="group relative inline-flex">
      {children}

      <div className={cn(
        'pointer-events-none absolute z-50',
        'opacity-0 group-hover:opacity-100',
        'transition-all duration-200 ease-out',
        pos,
      )}>
        <TooltipCard {...card} />

        {placement === 'top' && (
          <div className="absolute left-1/2 top-full -translate-x-1/2">
            <div className="border-x-[7px] border-t-[8px] border-x-transparent border-t-slate-950" />
          </div>
        )}
        {placement === 'bottom' && (
          <div className="absolute bottom-full left-1/2 -translate-x-1/2">
            <div className="border-x-[7px] border-b-[8px] border-x-transparent border-b-slate-950" />
          </div>
        )}
        {placement === 'left' && (
          <div className="absolute left-full top-1/2 -translate-y-1/2">
            <div className="border-y-[7px] border-l-[8px] border-y-transparent border-l-slate-950" />
          </div>
        )}
        {placement === 'right' && (
          <div className="absolute right-full top-1/2 -translate-y-1/2">
            <div className="border-y-[7px] border-r-[8px] border-y-transparent border-r-slate-950" />
          </div>
        )}
      </div>
    </div>
  )
}

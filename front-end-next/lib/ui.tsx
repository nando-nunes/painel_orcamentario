import type { ReactNode, ButtonHTMLAttributes } from 'react'

export function cn(...parts: Array<string | false | null | undefined>) {
  return parts.filter(Boolean).join(' ')
}

/* Brazilian currency + number helpers ------------------------------------- */
export function brl(n: number) {
  return n.toLocaleString('pt-BR', {
    style: 'currency',
    currency: 'BRL',
    minimumFractionDigits: 2,
  })
}

/** Formata valores monetários abreviados, mantendo a convenção visual do produto. */
export function formatBRLCompacto(n: number): string {
  const magnitude = Math.abs(n)
  const [divisor, suffix]: [number, string] =
    magnitude >= 1_000_000_000 ? [1_000_000_000, 'B'] :
    magnitude >= 1_000_000 ? [1_000_000, 'M'] :
    magnitude >= 1_000 ? [1_000, ' mil'] :
    [1, '']

  const value = n / divisor
  return `R$ ${value.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}${suffix}`
}

/** Formata um valor percentual já expresso na escala de 0 a 100. */
export function formatPct(n: number): string {
  return `${n.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`
}

/** Formata uma data ISO sem deslocar dias em valores no formato YYYY-MM-DD. */
export function formatDateBR(iso: string): string {
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  if (dateOnly) return `${dateOnly[3]}/${dateOnly[2]}/${dateOnly[1]}`

  const date = new Date(iso)
  return Number.isNaN(date.getTime())
    ? ''
    : date.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

/** Lista os campos com valores diferentes entre duas versões de um registro SCD2. */
export function diffSCD2<T extends object>(a: T, b: T): Array<keyof T> {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)])
  return [...keys].filter((key) => !Object.is(a[key as keyof T], b[key as keyof T])) as Array<keyof T>
}

/* Elevation shadow used in place of borders for depth --------------------- */
export const cardShadow =
  '[box-shadow:0px_0px_0px_1px_rgba(15,23,42,0.06),0px_1px_2px_-1px_rgba(15,23,42,0.06),0px_2px_4px_0px_rgba(15,23,42,0.04)]'

export function Card({
  children,
  className,
  onClick,
}: {
  children: ReactNode
  className?: string
  onClick?: () => void
}) {
  return (
    <div className={cn('rounded-xl bg-white', cardShadow, className)} onClick={onClick}>{children}</div>
  )
}

/* Themed badges ----------------------------------------------------------- */
const badgeTones: Record<string, string> = {
  saude: 'bg-red-50 text-red-700',
  tecnologia: 'bg-sky-50 text-sky-700',
  educacao: 'bg-violet-50 text-violet-700',
  seguranca: 'bg-amber-50 text-amber-700',
  infraestrutura: 'bg-slate-100 text-slate-700',
  fomento: 'bg-emerald-50 text-emerald-700',
  neutral: 'bg-slate-100 text-slate-600',
}

export function Tag({ tone = 'neutral', children }: { tone?: string; children: ReactNode }) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide',
        badgeTones[tone] ?? badgeTones.neutral,
      )}
    >
      {children}
    </span>
  )
}

/* Status badges (situação) ------------------------------------------------ */
const statusTones: Record<string, string> = {
  green: 'bg-emerald-50 text-emerald-700',
  amber: 'bg-amber-50 text-amber-700',
  blue: 'bg-blue-50 text-blue-700',
  red: 'bg-red-50 text-red-700',
  slate: 'bg-slate-100 text-slate-600',
}

export function StatusPill({ tone, children }: { tone: keyof typeof statusTones; children: ReactNode }) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap',
        statusTones[tone],
      )}
    >
      {children}
    </span>
  )
}

/* Execution progress bar -------------------------------------------------- */
export function toneForPct(pct: number) {
  if (pct >= 90) return { bar: 'bg-red-500', text: 'text-red-700' }
  if (pct >= 80) return { bar: 'bg-amber-500', text: 'text-amber-700' }
  return { bar: 'bg-emerald-500', text: 'text-emerald-700' }
}

export function ProgressBar({ pct, className }: { pct: number; className?: string }) {
  const tone = toneForPct(pct)
  return (
    <div className={cn('flex items-center gap-2', className)}>
      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-200">
        <div
          className={cn('h-full rounded-full', tone.bar)}
          style={{ width: `${Math.min(pct, 100)}%` }}
        />
      </div>
      <span className={cn('w-9 text-right text-xs font-semibold tabular-nums', tone.text)}>
        {pct}%
      </span>
    </div>
  )
}

/* Primary / ghost buttons ------------------------------------------------- */
export function Button({
  variant = 'primary',
  className,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'ghost' | 'accent' }) {
  const styles = {
    primary: 'bg-brand text-white hover:bg-blue-900',
    accent: 'bg-orange-500 text-white hover:bg-orange-600',
    ghost: cn('bg-white text-ink-soft hover:bg-slate-50', 'border border-line'),
  }[variant]
  return (
    <button
      className={cn(
        'inline-flex items-center justify-center gap-2 rounded-md px-4 py-2.5 text-[13px] font-bold transition-[scale,background-color] duration-150 ease-out active:scale-[0.96]',
        styles,
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  )
}

/* ---- Inline icons (currentColor) --------------------------------------- */
type IconProps = { className?: string; strokeWidth?: number }

export function ChevronDown({ className, strokeWidth = 2 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m6 9 6 6 6-6" />
    </svg>
  )
}
export function ChevronRight({ className, strokeWidth = 2 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m9 18 6-6-6-6" />
    </svg>
  )
}
export function Search({ className, strokeWidth = 2 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="11" cy="11" r="8" />
      <path d="m21 21-4.3-4.3" />
    </svg>
  )
}
export function AlertTriangle({ className, strokeWidth = 2 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
      <path d="M12 9v4" />
      <path d="M12 17h.01" />
    </svg>
  )
}
export function CheckCircle({ className, strokeWidth = 2 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="m9 12 2 2 4-4" />
    </svg>
  )
}
export function Calendar({ className, strokeWidth = 2 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="3" y="4" width="18" height="18" rx="2" />
      <path d="M16 2v4M8 2v4M3 10h18" />
    </svg>
  )
}
export function Handshake({ className, strokeWidth = 2 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m11 17 2 2a1 1 0 1 0 3-3" />
      <path d="m14 14 2.5 2.5a1 1 0 1 0 3-3l-3.9-3.9a2 2 0 0 0-2.8 0l-1.6 1.6a1 1 0 1 1-3-3l2.6-2.6a4 4 0 0 1 5 0l.6.4a2 2 0 0 0 1.6.4" />
      <path d="m21 3-2 2-3 3" />
      <path d="M3 12v-1" />
    </svg>
  )
}

/* São Paulo institutional crest (stylised inline mark) -------------------- */
export function Crest({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 60 66" className={className} aria-hidden="true">
      <path d="M30 2 6 10v22c0 15 10 26 24 32 14-6 24-17 24-32V10L30 2Z" fill="#7f1d1d" stroke="#450a0a" strokeWidth="1.5" />
      <path d="M30 8 12 14v18c0 12 8 21 18 26 10-5 18-14 18-26V14L30 8Z" fill="#fff" />
      <path d="M30 8 12 14v18c0 12 8 21 18 26V8Z" fill="#fecaca" opacity="0.5" />
      <circle cx="30" cy="26" r="8" fill="#1e3a8a" />
      <path d="M30 20v12M24 26h12" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
      <path d="M18 40h24" stroke="#7f1d1d" strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}

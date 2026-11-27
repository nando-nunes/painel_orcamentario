import { cn } from '../lib/ui'
import { cardShadow } from '../lib/ui'

/* ── Bone: a single shimmer block ─────────────────────────────────────────── */
function Bone({
  className,
  style,
}: {
  className?: string
  style?: React.CSSProperties
}) {
  return <span className={cn('skeleton block', className)} style={style} />
}

/* ── Skeleton KPI card — matches KpiCard exactly ──────────────────────────── */
export function SkeletonKpiCard({ delay }: { delay: number }) {
  return (
    <div
      className="flex min-w-[220px] flex-col rounded-2xl border border-[#e0e5ed] bg-white p-3.5 shadow-[0px_2px_6px_0px_rgba(0,0,0,0.04)]"
      aria-hidden="true"
    >
      {/* title row — min-h-[36px] like the real card */}
      <div className="flex min-h-[36px] items-center">
        <Bone className="h-3 w-3/5" style={{ animationDelay: `${delay}ms` }} />
      </div>

      {/* total value — large text area */}
      <Bone
        className="mt-1 h-5 w-4/5"
        style={{ animationDelay: `${delay + 50}ms` }}
      />

      {/* horizontal rule */}
      <div className="my-2 h-px bg-[#e0e3e8]" />

      {/* three breakdown rows: label + value */}
      <div className="flex flex-col gap-[7px]">
        {([
          ['w-14', 'w-[88px]'],
          ['w-9', 'w-20'],
          ['w-12', 'w-[84px]'],
        ] as const).map(([lw, vw], i) => (
          <div key={i} className="flex items-center justify-between">
            <Bone className={cn('h-2.5', lw)} style={{ animationDelay: `${delay + 80 + i * 30}ms` }} />
            <Bone className={cn('h-2.5', vw)} style={{ animationDelay: `${delay + 100 + i * 30}ms` }} />
          </div>
        ))}

        {/* inner divider */}
        <div className="h-px w-full bg-[#e0e3e8]" />

        {/* extra metric row */}
        <div className="flex items-center justify-between pt-0.5">
          <Bone className="h-2.5 w-28" style={{ animationDelay: `${delay + 170}ms` }} />
          <Bone className="h-2.5 w-8" style={{ animationDelay: `${delay + 190}ms` }} />
        </div>
      </div>
    </div>
  )
}

/* ── Skeleton table row — mirrors <Row> column widths exactly ─────────────── */
function SkeletonTableRow({ delay }: { delay: number }) {
  return (
    <tr className="border-b border-[#e2e8f0] align-top" aria-hidden="true">
      {/* Descrição: chevron + title + tag */}
      <td className="py-4 pl-4 pr-3">
        <div className="flex items-start gap-2">
          {/* expand chevron placeholder */}
          <Bone
            className="mt-0.5 h-4 w-4 rounded"
            style={{ animationDelay: `${delay}ms` }}
          />
          <div className="flex flex-col gap-2">
            <Bone
              className="h-4 w-48 sm:w-64"
              style={{ animationDelay: `${delay + 40}ms` }}
            />
            {/* tag pill */}
            <Bone
              className="h-4 w-20 rounded-sm"
              style={{ animationDelay: `${delay + 70}ms` }}
            />
          </div>
        </div>
      </td>

      {/* Código */}
      <td className="px-3 py-4">
        <Bone className="h-3.5 w-14" style={{ animationDelay: `${delay + 50}ms` }} />
      </td>

      {/* Orçado Atualizado — right-aligned money */}
      <td className="px-3 py-4">
        <div className="flex justify-end">
          <Bone className="h-4 w-28" style={{ animationDelay: `${delay + 60}ms` }} />
        </div>
      </td>

      {/* Empenhado */}
      <td className="px-3 py-4">
        <div className="flex justify-end">
          <Bone className="h-4 w-24" style={{ animationDelay: `${delay + 70}ms` }} />
        </div>
      </td>

      {/* % Execução — progress bar + percentage */}
      <td className="px-3 py-4">
        <div className="flex w-40 items-center gap-2">
          <Bone className="h-1.5 flex-1 rounded-full" style={{ animationDelay: `${delay + 80}ms` }} />
          <Bone className="h-3.5 w-9" style={{ animationDelay: `${delay + 90}ms` }} />
        </div>
      </td>

      {/* Saldo Restante */}
      <td className="px-3 py-4">
        <div className="flex justify-end">
          <Bone className="h-4 w-28" style={{ animationDelay: `${delay + 100}ms` }} />
        </div>
      </td>

      {/* Status icon */}
      <td className="px-3 py-4">
        <div className="flex justify-center">
          <Bone className="h-4 w-4 rounded-full" style={{ animationDelay: `${delay + 110}ms` }} />
        </div>
      </td>
    </tr>
  )
}

/* ── Full skeleton screen ─────────────────────────────────────────────────── */
export function SkeletonScreen() {
  return (
    <div
      className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:px-8"
      role="status"
      aria-label="Carregando dados do painel"
      aria-busy="true"
    >
      {/* ── FilterPanel (collapsed state) ─────────────────────────────────── */}
      <div className={cn('rounded-xl bg-white', cardShadow, 'p-4')}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Bone className="h-8 w-8 rounded-lg" />
            <div className="flex flex-col gap-2">
              <Bone className="h-3.5 w-36" />
              <Bone className="h-3 w-72" />
            </div>
          </div>
          <Bone className="h-3.5 w-28" style={{ animationDelay: '80ms' }} />
        </div>
      </div>

      {/* ── KpiPanel ──────────────────────────────────────────────────────── */}
      <div className={cn('rounded-xl bg-white', cardShadow, 'p-5')}>
        {/* panel heading */}
        <div className="mb-4 border-b border-[#e2e8f0] pb-3">
          <Bone className="h-4 w-72" />
        </div>

        {/* 8 KPI cards — same grid as the real panel */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 min-[2160px]:grid-cols-8">
          {Array.from({ length: 8 }, (_, i) => (
            <SkeletonKpiCard key={i} delay={i * 55} />
          ))}
        </div>
      </div>

      {/* ── ThematicFilterPanel (collapsed) ───────────────────────────────── */}
      <div className={cn('rounded-xl bg-white', cardShadow, 'p-4')}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Bone className="h-8 w-8 rounded-lg" style={{ animationDelay: '40ms' }} />
            <div className="flex flex-col gap-2">
              <Bone className="h-3.5 w-52" style={{ animationDelay: '60ms' }} />
              <Bone className="h-3 w-44" style={{ animationDelay: '80ms' }} />
            </div>
          </div>
          <Bone className="h-3.5 w-24" style={{ animationDelay: '100ms' }} />
        </div>
      </div>

      {/* ── Dotações table ─────────────────────────────────────────────────── */}
      <div className={cn('rounded-xl bg-white', cardShadow, 'overflow-hidden')}>
        {/* table card header */}
        <div className="flex flex-wrap items-center justify-between gap-3 p-5">
          <div className="flex flex-col gap-2">
            <Bone className="h-5 w-52" />
            <Bone className="h-3.5 w-80" style={{ animationDelay: '40ms' }} />
          </div>
          {/* "Exportar Dados" button ghost */}
          <Bone className="h-9 w-28 rounded-md" style={{ animationDelay: '80ms' }} />
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] border-t border-[#e2e8f0]">
            <thead>
              <tr className="bg-slate-50 text-left text-[11px] font-semibold uppercase text-slate-500">
                <th className="py-2.5 pl-4 pr-3">Descrição</th>
                <th className="px-3 py-2.5">Código</th>
                <th className="px-3 py-2.5 text-right">Orçado Atualizado</th>
                <th className="px-3 py-2.5 text-right">Empenhado</th>
                <th className="px-3 py-2.5">% Execução</th>
                <th className="px-3 py-2.5 text-right">Saldo Restante</th>
                <th className="px-3 py-2.5 text-center">Status</th>
              </tr>
            </thead>
            <tbody>
              {Array.from({ length: 9 }, (_, i) => (
                <SkeletonTableRow key={i} delay={i * 65} />
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

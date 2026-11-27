export function Footer() {
  return (
    <footer className="mt-8 sm:mt-10 w-full overflow-hidden">
      <div className="border-t border-line bg-blue-50/40">
        <div className="flex flex-col sm:flex-row w-full items-start sm:items-center justify-between gap-2 px-4 py-3 text-xs text-ink-soft sm:px-6 lg:px-8">
          <span>Última atualização: 19/09/2026 às 08:30</span>
          <span className="flex items-center gap-2 text-slate-600">
            <span className="size-2 rounded-full bg-emerald-600 shrink-0" aria-hidden="true" />
            Operacional — Todos os sistemas funcionando normalmente
          </span>
        </div>
      </div>
      <div className="flex flex-col sm:flex-row w-full items-start sm:items-center justify-between gap-2 px-4 py-3 text-[11px] text-slate-500 sm:px-6 lg:px-8">
        <span>Dados atualizados conforme API-SOF</span>
        <span className="font-semibold text-brand">Versão Executiva 2.4.0</span>
      </div>
    </footer>
  )
}

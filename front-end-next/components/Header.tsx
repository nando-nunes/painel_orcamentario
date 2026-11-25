'use client'

import { cn } from '../lib/ui'
import { OrgSwitcher } from './OrgSwitcher'
import { Can } from './Can'
import Link from 'next/link'
import { usePathname } from 'next/navigation'

export type TabKey = 'executiva' | 'sei' | 'fornecedores' | 'emendas' | 'contratos' | 'etl' | 'cadastros' | 'organizacao' | 'perfil' | 'componentes'

const TABS: { key: TabKey; label: string; href: string }[] = [
  { key: 'executiva', label: 'Visão Executiva', href: '/' },
  { key: 'sei', label: 'Processo SEI', href: '/sei' },
  { key: 'fornecedores', label: 'Fornecedores', href: '/fornecedores' },
  { key: 'emendas', label: 'Emendas', href: '/emendas' },
  { key: 'contratos', label: 'Contratos', href: '/contratos' },
]

const ADMIN_TABS: { key: TabKey; label: string; href: string }[] = [
  { key: 'etl', label: 'Monitoramento ETL', href: '/admin/etl' },
  { key: 'cadastros', label: 'Cadastros', href: '/admin/cadastros' },
  { key: 'organizacao', label: 'Organização', href: '/admin/organizacao' },
]

const TRAILING_TABS: { key: TabKey; label: string; href: string }[] = [
  { key: 'componentes', label: 'Componentes', href: '/design-system' },
]

const ALL_TABS = [...TABS, ...ADMIN_TABS, ...TRAILING_TABS]

export function Header() {
  const pathname = usePathname()

  const renderTab = (t: { key: TabKey; label: string; href: string }, index: number) => {
    const active = pathname === t.href || (t.href !== '/' && pathname.startsWith(t.href))
    const prevActive = index > 0 && (pathname === ALL_TABS[index - 1].href || (ALL_TABS[index - 1].href !== '/' && pathname.startsWith(ALL_TABS[index - 1].href)))

    return (
      <div key={t.key} className="relative flex items-center">
        {index > 0 && !active && !prevActive && (
          <span className="absolute -left-0.5 top-1/2 z-0 h-3.5 w-px -translate-y-1/2 bg-slate-300/80" />
        )}
        <Link
          href={t.href}
          aria-current={active ? 'page' : undefined}
          className={cn(
            'relative z-10 flex cursor-pointer select-none items-center whitespace-nowrap rounded-t-xl px-4 py-2 font-archivo text-xs font-semibold transition-all sm:px-5 sm:text-sm',
            active ? 'bg-canvas -mb-px border-x border-t border-slate-200/80 pb-2.5 pt-2' : 'text-slate-600 hover:bg-slate-200/80 hover:text-slate-900',
          )}
        >
          {active && <svg className="pointer-events-none absolute -bottom-0 -left-2.5 h-2.5 w-2.5 fill-current text-canvas" viewBox="0 0 10 10" aria-hidden="true"><path d="M10 0 A 10 10 0 0 0 0 10 L 10 10 Z" /></svg>}
          {t.key === 'etl' && <svg viewBox="0 0 24 24" className="mr-1.5 size-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 5h16M4 12h16M4 19h16" /><circle cx="8" cy="5" r="1.5" /><circle cx="16" cy="12" r="1.5" /><circle cx="11" cy="19" r="1.5" /></svg>}
          <span style={active ? { color: 'rgb(45, 80, 186)' } : undefined}>{t.label}</span>
          {active && <svg className="pointer-events-none absolute -bottom-0 -right-2.5 h-2.5 w-2.5 fill-current text-canvas" viewBox="0 0 10 10" aria-hidden="true"><path d="M0 0 A 10 10 0 0 1 10 10 L 0 10 Z" /></svg>}
        </Link>
      </div>
    )
  }

  return (
    <header className="sticky top-0 z-30 bg-white shadow-xs">
      <div className="flex w-full items-center justify-between gap-3 px-4 pb-0 sm:px-6 lg:px-8">
        <div className="relative flex h-fit w-full min-w-0 flex-row items-center justify-start gap-y-3 gap-x-[178px]">
          <img
            src="/images/logo_smdhc.png"
            alt="Brasão Prefeitura de São Paulo"
            className="h-[116px] w-[150px] shrink-0 object-contain"
          />
          <div className="absolute left-1/2 flex min-w-0 -translate-x-1/2 flex-col gap-0.5 text-center">
            <h1
              className="font-archivo font-black tracking-tight"
              style={{ color: 'var(--color-blue-700)', fontSize: '44px', width: '700px', height: 'fit-content' }}
            >
              Painel Execução Orçamentária
            </h1>
            <p className="text-center text-[20px] font-bold leading-relaxed tracking-wide text-slate-500">
              <span className="text-slate-700">SMDHC</span> · <span className="text-slate-700">FUMCAF</span> · <span className="text-slate-700">FAASP</span> ·{' '}
              <span className="text-slate-700">FUMCAD</span> · <span className="text-slate-700">FMID</span>
            </p>
          </div>
          <div className="absolute right-0 top-1/2 flex -translate-y-1/2 items-center gap-2">
            <OrgSwitcher />
            <Link href="/perfil" aria-label="Abrir perfil" title="Perfil" className={`flex size-9 items-center justify-center rounded-full border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand ${pathname === '/perfil' ? 'border-brand bg-brand text-white' : 'border-line bg-white text-ink-soft hover:border-slate-300 hover:text-brand'}`}>
              <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="3.5" /><path d="M4.5 21a7.5 7.5 0 0 1 15 0" /></svg>
            </Link>
          </div>
        </div>
      </div>

      {/* Chrome Tab Navigation Bar */}
      <nav
        className="w-full bg-slate-150 bg-slate-200/60 pt-1.5 px-2 sm:px-6 lg:px-8 overflow-x-auto no-scrollbar scroll-smooth border-b border-slate-200"
        aria-label="Seções do painel"
      >
        <div className="flex min-w-max items-end gap-1" style={{ background: 'none' }}>
          {TABS.map(renderTab)}
          <Can roles={['admin']}>
            {ADMIN_TABS.map((tabItem, index) => renderTab(tabItem, TABS.length + index))}
          </Can>
          {TRAILING_TABS.map((tabItem, index) => renderTab(tabItem, TABS.length + ADMIN_TABS.length + index))}
        </div>
      </nav>
    </header>
  )
}

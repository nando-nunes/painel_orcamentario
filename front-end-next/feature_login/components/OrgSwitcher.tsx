'use client'

import { useState } from 'react'
import { useAuth } from '@/feature_login/lib/AuthContext'

export function OrgSwitcher() {
  const [open, setOpen] = useState(false)
  const { organization, organizations, session, switchOrganization, logout } = useAuth()

  if (!organization) return null

  const handleLogout = () => {
    logout()
    window.location.assign('/login')
  }

  return (
    <div className="relative">
      <button
        type="button"
        aria-expanded={open}
        aria-haspopup="menu"
        onClick={() => setOpen((current) => !current)}
        className="inline-flex max-w-56 items-center gap-2 rounded-lg border border-line bg-white px-3 py-2 text-left text-xs font-semibold text-ink shadow-sm transition-colors hover:border-slate-300 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
      >
        <span className="min-w-0 flex-1 truncate">{organization.name}</span>
        <svg className="size-3.5 shrink-0 text-muted" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="m5 7 5 5 5-5" /></svg>
      </button>

      {open && (
        <div className="fixed inset-x-4 top-1/2 z-[9999] max-h-[calc(100dvh-2rem)] w-auto -translate-y-1/2 overflow-y-auto rounded-xl border border-line bg-white py-1 shadow-xl ring-1 ring-slate-950/5 sm:inset-x-auto sm:right-6 sm:top-[4.5rem] sm:w-72 sm:translate-y-0" role="menu" aria-label="Trocar organização">
          <p className="px-3 py-2 text-[10px] font-bold uppercase tracking-wider text-muted">Organização ativa</p>
          {organizations.map((item) => {
            const active = item.id === session?.activeOrganizationId
            return (
              <button
                key={item.id}
                type="button"
                role="menuitemradio"
                aria-checked={active}
                onClick={() => {
                  switchOrganization(item.id)
                  setOpen(false)
                }}
                className="flex w-full items-center gap-2 px-3 py-2.5 text-left text-sm text-ink transition-colors hover:bg-blue-50"
              >
                <span className={`flex size-4 items-center justify-center rounded-full border ${active ? 'border-brand bg-brand text-white' : 'border-slate-300'}`} aria-hidden="true">{active ? '✓' : ''}</span>
                <span className="min-w-0 truncate">{item.name}</span>
              </button>
            )
          })}
          <div className="mt-1 border-t border-line pt-1">
            <button type="button" role="menuitem" onClick={handleLogout} className="w-full px-3 py-2.5 text-left text-sm font-semibold text-danger transition-colors hover:bg-red-50">
              Sair
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

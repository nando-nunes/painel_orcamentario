'use client'

import { useState, type FormEvent } from 'react'
import { useAuth } from '@/feature_login/lib/AuthContext'
import { request } from '@/lib/api'
import { getActiveSessions } from '@/feature_login/lib/api.auth'
import { BaseCard as Card, Btn, TextInput } from '@/lib/atoms'
import { useApi } from '@/hooks/useApi'
import { Can } from '@/feature_login/components/Can'

const formatDateTime = (value: Date | string) => new Date(value).toLocaleString('pt-BR', { dateStyle: 'medium', timeStyle: 'short' })

function PasswordForm() {
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [message, setMessage] = useState<string | undefined>()
  const [saving, setSaving] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (newPassword !== confirmation) {
      setMessage('A confirmação não corresponde à nova senha.')
      return
    }
    setSaving(true)
    setMessage(undefined)
    try {
      await request('/auth/password', { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ currentPassword, newPassword }) })
      setCurrentPassword('')
      setNewPassword('')
      setConfirmation('')
      setMessage('Senha atualizada com sucesso.')
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : 'Não foi possível alterar a senha.')
    } finally { setSaving(false) }
  }

  return <form onSubmit={submit} className="mt-5 grid gap-4 sm:grid-cols-2"><TextInput label="Senha atual" type="password" value={currentPassword} onChange={setCurrentPassword} disabled={saving} /><TextInput label="Nova senha" type="password" value={newPassword} onChange={setNewPassword} disabled={saving} /><TextInput label="Confirmar nova senha" type="password" value={confirmation} onChange={setConfirmation} disabled={saving} className="sm:col-span-2" /><div className="flex items-center justify-between gap-4 sm:col-span-2"><p role="status" className={`text-sm ${message?.includes('sucesso') ? 'text-ok' : 'text-danger'}`}>{message}</p><Btn type="submit" disabled={saving}>{saving ? 'Salvando…' : 'Alterar senha'}</Btn></div></form>
}

export function Perfil() {
  const { user, session: currentSession } = useAuth()
  const sessions = useApi(getActiveSessions, [])
  const initials = user?.name.split(' ').map((part) => part[0]).slice(0, 2).join('').toUpperCase() ?? 'US'

  const endSession = async (sessionId: string) => {
    await request(`/auth/sessions/${sessionId}`, { method: 'DELETE' })
    await sessions.refetch()
  }

  return <div className="mx-auto w-full max-w-[1180px] px-4 pb-10 pt-6 sm:px-6 lg:px-8">
    <div className="border-l-2 border-brand pl-4"><p className="text-[11px] font-bold uppercase tracking-[0.16em] text-brand">Minha conta</p><h1 className="mt-1 font-archivo text-2xl font-black tracking-tight text-ink">Perfil e segurança</h1><p className="mt-1 text-sm text-ink-soft">Administre seus dados de acesso e as sessões conectadas.</p></div>

    <div className="mt-6 grid gap-5 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
      <Card className="p-5 sm:p-6"><div className="flex items-center gap-4"><div className="flex size-16 shrink-0 items-center justify-center overflow-hidden rounded-full bg-brand text-lg font-archivo font-black text-white">{user?.image ? <img src={user.image} alt="" className="size-full object-cover" /> : initials}</div><div className="min-w-0"><h2 className="truncate font-archivo text-xl font-black text-ink">{user?.name ?? 'Usuário'}</h2><p className="mt-0.5 truncate text-sm text-ink-soft">{user?.email ?? 'E-mail não disponível'}</p><span className={`mt-2 inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-bold ${user?.emailVerified ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-900'}`}><span className={`size-1.5 rounded-full ${user?.emailVerified ? 'bg-emerald-600' : 'bg-amber-500'}`} />{user?.emailVerified ? 'E-mail verificado' : 'E-mail não verificado'}</span></div></div><dl className="mt-6 space-y-3 border-t border-line pt-5 text-sm"><div className="flex justify-between gap-4"><dt className="text-muted">Identificador</dt><dd className="max-w-48 truncate font-mono text-xs text-ink">{user?.id ?? '—'}</dd></div><div className="flex justify-between gap-4"><dt className="text-muted">Perfil</dt><dd className="font-semibold capitalize text-ink">{user?.role ?? '—'}</dd></div></dl></Card>
      <Card className="p-5 sm:p-6"><p className="text-[11px] font-bold uppercase tracking-wider text-brand">Segurança</p><h2 className="mt-1 font-archivo text-xl font-black text-ink">Alterar senha</h2><p className="mt-1 text-sm text-ink-soft">Use uma senha única, com pelo menos 12 caracteres.</p><PasswordForm /></Card>
    </div>

    <Card className="mt-5 overflow-hidden"><div className="border-b border-line px-5 py-4 sm:px-6"><p className="text-[11px] font-bold uppercase tracking-wider text-brand">Segurança</p><h2 className="mt-1 font-archivo text-xl font-black text-ink">Sessões ativas</h2><p className="mt-1 text-sm text-ink-soft">Encerre acessos que você não reconhece.</p></div><div className="divide-y divide-line">{sessions.loading && <p className="px-6 py-10 text-center text-sm text-muted">Carregando sessões…</p>}{sessions.error && <p className="px-6 py-10 text-center text-sm text-danger">{sessions.error.message}</p>}{sessions.data?.map((item) => { const isCurrent = item.id === currentSession?.id; return <div key={item.id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6"><div className="min-w-0"><div className="flex items-center gap-2"><p className="font-semibold text-ink">{item.ipAddress ?? 'IP não informado'}</p>{isCurrent && <span className="rounded-full bg-brand/10 px-2 py-0.5 text-[10px] font-bold text-brand">Sessão atual</span>}</div><p className="mt-1 truncate text-sm text-ink-soft" title={item.userAgent ?? undefined}>{item.userAgent ?? 'Navegador não informado'}</p><p className="mt-1 text-xs tabular-nums text-muted">Iniciada em {formatDateTime(item.createdAt)}</p></div><Can roles={['admin']}><Btn size="sm" variant="danger-ghost" disabled={isCurrent} onClick={() => void endSession(item.id)}>{isCurrent ? 'Sessão atual' : 'Encerrar sessão'}</Btn></Can></div>})}{sessions.data?.length === 0 && <p className="px-6 py-10 text-center text-sm text-muted">Nenhuma sessão ativa encontrada.</p>}</div></Card>
  </div>
}

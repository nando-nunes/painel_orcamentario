'use client'

import { useState } from 'react'
import type { NeonInvitation, NeonOrganization } from '@/data/schema'
import { request } from '@/lib/api'
import { getOrganization, getOrganizationInvitations, getOrganizationMembers, type OrganizationMember } from '@/feature_login/lib/api.auth'
import { BaseCard as Card, Btn, ChevronDownIcon, TextInput } from '@/lib/atoms'
import { useApi } from '@/hooks/useApi'

type OrgTab = 'membros' | 'convites' | 'configuracoes'
type Role = 'admin' | 'member' | 'viewer'

const roles: Role[] = ['admin', 'member', 'viewer']

const formatDate = (value: Date | string) => new Date(value).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' })

function getUrgencyBadge(expiresAt: Date | string, status: string) {
  const dias = Math.ceil((new Date(expiresAt).getTime() - Date.now()) / 86_400_000)
  if (status === 'aceito' || status === 'revogado' || status === 'expirado') return { label: status, className: 'border border-slate-300 bg-slate-100 text-slate-600' }
  if (dias <= 0) return { label: dias === 0 ? 'Vence hoje (0d)' : `Vencido há ${Math.abs(dias)}d`, className: 'bg-black text-white' }
  if (dias <= 30) return { label: `Faltam ${dias} dias`, className: 'border border-red-300 bg-red-100 text-red-800' }
  if (dias <= 60) return { label: `Faltam ${dias} dias`, className: 'border border-amber-300 bg-amber-100 text-amber-900' }
  return { label: `Faltam ${dias} dias`, className: 'border border-emerald-300 bg-emerald-100 text-emerald-800' }
}

function ExpandableTableRow({ member, onRoleChange, onRemove }: { member: OrganizationMember; onRoleChange: (role: Role) => void; onRemove: () => void }) {
  const [open, setOpen] = useState(false)
  const detailsId = `member-${member.id}`

  return <>
    <tr className={`border-b border-line transition-colors ${open ? 'bg-brand/[0.035]' : 'hover:bg-slate-50'}`}>
      <td className="px-4 py-3">
        <button type="button" className="flex items-center gap-3 text-left" onClick={() => setOpen((value) => !value)} aria-expanded={open} aria-controls={detailsId}>
          <span className={`flex size-7 items-center justify-center rounded-md border ${open ? 'border-brand bg-brand text-white' : 'border-slate-200 bg-white text-slate-500'}`}><ChevronDownIcon className={`size-4 transition-transform ${open ? '' : '-rotate-90'}`} /></span>
          <span className="font-semibold text-ink">{member.user.name}</span>
        </button>
      </td>
      <td className="px-3 py-3 text-sm text-ink-soft">{member.user.email}</td>
      <td className="px-3 py-3">
        <select value={member.role} onChange={(event) => onRoleChange(event.target.value as Role)} className="rounded-md border border-line bg-white px-2 py-1.5 text-xs font-semibold text-ink outline-none focus:border-brand focus:ring-2 focus:ring-brand/10" aria-label={`Alterar perfil de ${member.user.name}`}>
          {roles.map((role) => <option key={role} value={role}>{role}</option>)}
        </select>
      </td>
      <td className="px-3 py-3 text-sm tabular-nums text-ink-soft">{formatDate(member.createdAt)}</td>
      <td className="px-4 py-3 text-right"><button type="button" onClick={onRemove} className="text-xs font-bold text-danger underline-offset-4 hover:underline">Remover</button></td>
    </tr>
    {open && <tr id={detailsId} className="border-b border-line bg-slate-50/70"><td colSpan={5} className="px-14 py-4 text-sm text-ink-soft"><span className="font-semibold text-ink">ID do membro:</span> <span className="font-mono text-xs">{member.id}</span> · Usuário vinculado desde {formatDate(member.createdAt)}.</td></tr>}
  </>
}

function InviteModal({ onClose, onSent }: { onClose: () => void; onSent: () => void }) {
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<Role>('viewer')
  const [error, setError] = useState<string | undefined>()
  const [saving, setSaving] = useState(false)

  const invite = async (event: React.FormEvent) => {
    event.preventDefault()
    setSaving(true)
    setError(undefined)
    try {
      await request('/organization/invitations', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, role }) })
      onSent()
      onClose()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Não foi possível enviar o convite.')
    } finally { setSaving(false) }
  }

  return <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/35 p-4" role="dialog" aria-modal="true" aria-labelledby="invite-title">
    <Card className="w-full max-w-md p-6">
      <div className="flex items-start justify-between gap-4"><div><p className="text-[11px] font-bold uppercase tracking-wider text-brand">Organização</p><h2 id="invite-title" className="mt-1 font-archivo text-xl font-black text-ink">Convidar membro</h2></div><button type="button" onClick={onClose} className="text-xl leading-none text-muted hover:text-ink" aria-label="Fechar">×</button></div>
      <form className="mt-6 space-y-4" onSubmit={invite}>
        <TextInput label="E-mail" type="email" value={email} onChange={setEmail} placeholder="nome@prefeitura.sp.gov.br" error={error} disabled={saving} />
        <label className="flex flex-col gap-1.5 text-[11px] font-bold uppercase tracking-wider text-ink-soft">Perfil
          <select value={role} onChange={(event) => setRole(event.target.value as Role)} className="rounded-lg border border-line bg-white px-3.5 py-2.5 text-sm font-normal normal-case tracking-normal text-ink outline-none focus:border-brand focus:ring-2 focus:ring-brand/10">
            {roles.map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </label>
        <div className="flex justify-end gap-2 pt-2"><Btn type="button" variant="ghost" onClick={onClose}>Cancelar</Btn><Btn type="submit" disabled={saving}>{saving ? 'Enviando…' : 'Enviar convite'}</Btn></div>
      </form>
    </Card>
  </div>
}

function ConfigurationForm({ organization, onSaved }: { organization: NeonOrganization; onSaved: () => void }) {
  const [name, setName] = useState(organization.name)
  const [slug, setSlug] = useState(organization.slug)
  const [logo, setLogo] = useState(organization.logo ?? '')
  const [metadata, setMetadata] = useState(JSON.stringify(organization.metadata ?? {}, null, 2))
  const [notice, setNotice] = useState<string | undefined>()

  // Quando a organização recarrega, os campos voltam aos valores do servidor. O ajuste é feito durante o render, sem useEffect.
  const [organizacaoAnterior, setOrganizacaoAnterior] = useState(organization)
  if (organizacaoAnterior !== organization) {
    setOrganizacaoAnterior(organization)
    setName(organization.name)
    setSlug(organization.slug)
    setLogo(organization.logo ?? '')
    setMetadata(JSON.stringify(organization.metadata ?? {}, null, 2))
  }

  const save = async (event: React.FormEvent) => {
    event.preventDefault()
    try {
      const parsedMetadata = JSON.parse(metadata) as unknown
      await request('/organization', { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name, slug, logo: logo || null, metadata: parsedMetadata }) })
      setNotice('Configurações salvas.')
      onSaved()
    } catch (caught) { setNotice(caught instanceof Error ? caught.message : 'Não foi possível salvar as configurações.') }
  }

  return <form onSubmit={save} className="grid gap-4 lg:grid-cols-2"><TextInput label="Nome" value={name} onChange={setName} /><TextInput label="Slug" value={slug} onChange={setSlug} /><TextInput label="Logo (URL)" value={logo} onChange={setLogo} className="lg:col-span-2" /><label className="flex flex-col gap-1.5 text-[11px] font-bold uppercase tracking-wider text-ink-soft lg:col-span-2">Metadata (JSON)<textarea value={metadata} onChange={(event) => setMetadata(event.target.value)} className="min-h-36 rounded-lg border border-line bg-white px-3.5 py-2.5 font-mono text-xs font-normal normal-case tracking-normal text-ink outline-none focus:border-brand focus:ring-2 focus:ring-brand/10" /></label><div className="flex items-center justify-between gap-4 lg:col-span-2"><p className="text-sm text-ink-soft" role="status">{notice}</p><Btn type="submit">Salvar alterações</Btn></div></form>
}

export function Organizacao() {
  const [tab, setTab] = useState<OrgTab>('membros')
  const [inviteOpen, setInviteOpen] = useState(false)
  const members = useApi(getOrganizationMembers, [])
  const invitations = useApi(getOrganizationInvitations, [])
  const organization = useApi(getOrganization, [])

  const updateRole = async (memberId: string, role: Role) => { await request(`/organization/members/${memberId}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ role }) }); await members.refetch() }
  const removeMember = async (member: OrganizationMember) => { if (window.confirm(`Remover ${member.user.name} da organização?`)) { await request(`/organization/members/${member.id}`, { method: 'DELETE' }); await members.refetch() } }
  const revokeInvite = async (invitation: NeonInvitation) => { await request(`/organization/invitations/${invitation.id}`, { method: 'DELETE' }); await invitations.refetch() }

  const tabs: { id: OrgTab; label: string }[] = [{ id: 'membros', label: 'Membros' }, { id: 'convites', label: 'Convites' }, { id: 'configuracoes', label: 'Configurações' }]
  return <div className="mx-auto w-full max-w-[1440px] px-4 pb-10 pt-6 sm:px-6 lg:px-8">
    <div className="border-l-2 border-brand pl-4"><p className="text-[11px] font-bold uppercase tracking-[0.16em] text-brand">Administração</p><h1 className="mt-1 font-archivo text-2xl font-black tracking-tight text-ink">Organização</h1><p className="mt-1 text-sm text-ink-soft">Gerencie membros, convites e dados institucionais.</p></div>
    <div className="mt-6 flex border-b border-line" role="tablist" aria-label="Seções da organização">{tabs.map((item) => <button key={item.id} type="button" role="tab" aria-selected={tab === item.id} onClick={() => setTab(item.id)} className={`border-b-2 px-4 py-3 text-sm font-bold transition-colors ${tab === item.id ? 'border-brand text-brand' : 'border-transparent text-muted hover:text-ink'}`}>{item.label}</button>)}</div>
    <Card className="mt-5 overflow-hidden">
      {tab === 'membros' && <div><div className="flex items-center justify-between border-b border-line px-5 py-4"><div><h2 className="font-archivo font-black text-ink">Membros da organização</h2><p className="mt-0.5 text-xs text-muted">Perfis e permissões de acesso.</p></div><span className="rounded-full bg-brand/10 px-2.5 py-1 text-xs font-bold text-brand tabular-nums">{members.data?.length ?? 0}</span></div><div className="overflow-x-auto"><table className="w-full min-w-[820px] text-left"><thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted"><tr><th className="px-4 py-3">Membro</th><th className="px-3 py-3">E-mail</th><th className="px-3 py-3">Perfil</th><th className="px-3 py-3">Desde</th><th className="px-4 py-3 text-right">Ação</th></tr></thead><tbody>{members.loading && <tr><td colSpan={5} className="px-4 py-10 text-center text-sm text-muted">Carregando membros…</td></tr>}{members.error && <tr><td colSpan={5} className="px-4 py-10 text-center text-sm text-danger">{members.error.message}</td></tr>}{members.data?.map((member) => <ExpandableTableRow key={member.id} member={member} onRoleChange={(role) => void updateRole(member.id, role)} onRemove={() => void removeMember(member)} />)}</tbody></table></div></div>}
      {tab === 'convites' && <div><div className="flex items-center justify-between border-b border-line px-5 py-4"><div><h2 className="font-archivo font-black text-ink">Convites enviados</h2><p className="mt-0.5 text-xs text-muted">Acompanhe a vigência dos acessos pendentes.</p></div><Btn size="sm" onClick={() => setInviteOpen(true)}>+ Convidar</Btn></div><div className="divide-y divide-line">{invitations.loading && <p className="px-5 py-10 text-center text-sm text-muted">Carregando convites…</p>}{invitations.data?.map((invite) => { const urgency = getUrgencyBadge(invite.expiresAt, invite.status); return <div key={invite.id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"><div><p className="font-semibold text-ink">{invite.email}</p><p className="mt-1 text-xs text-muted">Perfil: <span className="font-semibold text-ink-soft">{invite.role}</span> · Expira em {formatDate(invite.expiresAt)}</p></div><div className="flex items-center gap-3"><span className={`rounded-full px-2.5 py-1 text-[11px] font-bold ${urgency.className}`}>{urgency.label}</span><Btn size="sm" variant="danger-ghost" onClick={() => void revokeInvite(invite)}>Revogar</Btn></div></div>})}</div></div>}
      {tab === 'configuracoes' && <div className="p-5"><h2 className="font-archivo font-black text-ink">Dados institucionais</h2><p className="mt-0.5 text-xs text-muted">Informações públicas e metadados da organização.</p><div className="mt-6">{organization.loading && <p className="text-sm text-muted">Carregando configurações…</p>}{organization.error && <p className="text-sm text-danger">{organization.error.message}</p>}{organization.data && <ConfigurationForm organization={organization.data} onSaved={() => void organization.refetch()} />}</div></div>}
    </Card>
    {inviteOpen && <InviteModal onClose={() => setInviteOpen(false)} onSent={() => void invitations.refetch()} />}
  </div>
}

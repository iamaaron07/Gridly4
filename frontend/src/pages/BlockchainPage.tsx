import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, RefreshCw, Server } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'
import { api } from '@/api/client'
import type { ChainTx } from '@/api/types'
import { ChainModeBadge, InfoNote, SimulatedNote, StatusBadge } from '@/components/ui/domain'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, LoadingBlock, Modal, PageHeader } from '@/components/ui/primitives'
import { fmtDateTime, fmtNum, titleCase } from '@/lib/format'

interface ChainStatus { mode: string; network: string; is_simulated: boolean; connected: boolean; chain_id: number | null; latest_block: number | null; contract_address: string | null; registrar_address: string | null; explorer_url: string | null; error: string | null; trade_count?: number }
interface EventsRes { mode: string; events: { event: string; block_number: number; tx_hash: string; args: Record<string, unknown>; matched_in_database: boolean }[]; note?: string }

export function BlockchainPage() {
  const qc = useQueryClient()
  const [status, setStatus] = useState('')
  const [detail, setDetail] = useState<ChainTx | null>(null)
  const st = useQuery({ queryKey: ['chain-status'], queryFn: () => api<ChainStatus>('/blockchain/status') })
  const txs = useQuery({ queryKey: ['chain-txs', status], queryFn: () => api<ChainTx[]>('/blockchain/transactions', { query: { status } }) })
  const ev = useQuery({ queryKey: ['chain-events'], queryFn: () => api<EventsRes>('/blockchain/events'), enabled: !!st.data && !st.data.is_simulated, retry: false })
  const refresh = useMutation({ mutationFn: (id: number) => api<ChainTx>(`/blockchain/transactions/${id}/refresh`, { method: 'POST' }), onSuccess: (t) => { toast.success(`Receipt status: ${t.status}`); qc.invalidateQueries({ queryKey: ['chain-txs'] }) }, onError: (e: Error) => toast.error(e.message) })
  const s = st.data
  return (
    <div className="space-y-5">
      <PageHeader title="Blockchain Ledger" subtitle="Tamper-evident anchoring of trade events (registration, status changes, settlement) in the EnergyTradeRegistry contract. Only hashes and community references go on-chain; details stay in PostgreSQL." />
      <Card>
        <CardHeader title="Network" icon={<Server className="h-4 w-4" />} action={s && <ChainModeBadge mode={s.mode} />} />
        {st.isLoading ? <LoadingBlock rows={2} /> : st.error ? <ErrorState error={st.error} /> : (
          <div className="space-y-3 p-5">
            {s!.is_simulated ? (
              <SimulatedNote>Simulated mode: events are recorded in the database only. No transaction hashes, block numbers or contract addresses exist and none are shown. Set <code>BLOCKCHAIN_MODE=local</code> or <code>sepolia</code> to anchor on a real chain (see Integrations).</SimulatedNote>
            ) : (
              <div className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
                <div><div className="label">Connection</div>{s!.connected ? <Badge tone="green">Connected</Badge> : <Badge tone="red">Not connected</Badge>}</div>
                <div><div className="label">Chain ID / block</div><div className="num">{s!.chain_id ?? '—'} / {s!.latest_block ?? '—'}</div></div>
                <div><div className="label">Contract</div><div className="break-all font-mono text-xs">{s!.contract_address ?? '—'}</div></div>
                <div><div className="label">On-chain trades</div><div className="num">{s!.trade_count ?? '—'}</div></div>
                {s!.error && <div className="sm:col-span-4"><ErrorState error={new Error(s!.error)} /></div>}
              </div>
            )}
          </div>
        )}
      </Card>
      <Card>
        <CardHeader title="Ledger records" subtitle="Every trade event Gridly4 attempted to anchor, with its real status"
          action={<select aria-label="Status filter" className="input w-40" value={status} onChange={(e) => setStatus(e.target.value)}>{['', 'simulated', 'pending', 'confirmed', 'failed'].map((x) => <option key={x} value={x}>{x ? titleCase(x) : 'All statuses'}</option>)}</select>} />
        {txs.isLoading ? <LoadingBlock /> : txs.error ? <ErrorState error={txs.error} /> : !txs.data?.length ? <EmptyState title="No ledger records" body="Records appear when trades are agreed and progress through their lifecycle." /> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[900px] text-sm">
            <thead><tr className="border-b border-paper-100 text-left text-xs text-charcoal-500"><th className="px-4 py-2">Trade</th><th className="px-4 py-2">Event</th><th className="px-4 py-2">Mode</th><th className="px-4 py-2">Status</th><th className="px-4 py-2">Transaction</th><th className="px-4 py-2">Recorded</th><th className="px-4 py-2" /></tr></thead>
            <tbody>{txs.data.map((t) => (
              <tr key={t.id} className="border-b border-paper-100 last:border-0">
                <td className="px-4 py-2.5">{t.trade_id ? <Link to={`/marketplace/trades/${t.trade_id}`} className="font-mono text-xs text-emerald-700 hover:underline">{t.trade_reference}</Link> : '—'}</td>
                <td className="px-4 py-2.5">{titleCase(t.event_type)}{t.payload?.status ? <span className="text-xs text-charcoal-400"> → {String(t.payload.status)}</span> : null}</td>
                <td className="px-4 py-2.5"><ChainModeBadge mode={t.mode} /></td>
                <td className="px-4 py-2.5"><StatusBadge status={t.status} />{t.error && <div className="mt-1 max-w-[240px] truncate text-[11px] text-red-600" title={t.error}>{t.error}</div>}</td>
                <td className="px-4 py-2.5 font-mono text-xs">{t.tx_hash ? <>{t.tx_hash.slice(0, 10)}…{t.tx_hash.slice(-6)}<div className="text-charcoal-400">block {t.block_number ?? 'pending'}</div></> : <span className="font-sans text-charcoal-400">{t.mode === 'simulated' ? 'not on-chain (simulated)' : 'not broadcast'}</span>}</td>
                <td className="px-4 py-2.5 text-xs">{fmtDateTime(t.created_at)}</td>
                <td className="px-4 py-2.5 text-right"><div className="flex justify-end gap-1">
                  <Button size="sm" variant="ghost" onClick={() => setDetail(t)}>Details</Button>
                  {t.status === 'pending' && t.tx_hash && <Button size="sm" variant="secondary" loading={refresh.isPending} onClick={() => refresh.mutate(t.id)}><RefreshCw className="h-3.5 w-3.5" />Check</Button>}
                  {t.explorer_url && <a href={t.explorer_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-emerald-700 hover:bg-paper-100">Explorer<ExternalLink className="h-3 w-3" /></a>}
                </div></td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
      {s && !s.is_simulated && (
        <Card>
          <CardHeader title="Contract events (read from chain)" subtitle="Event monitoring: logs emitted by the registry, cross-checked against database records" action={<Button size="sm" variant="secondary" onClick={() => ev.refetch()}><RefreshCw className="h-3.5 w-3.5" />Refresh</Button>} />
          {ev.isLoading ? <LoadingBlock /> : ev.error ? <ErrorState error={ev.error} /> : !ev.data?.events.length ? <EmptyState title="No events on chain yet" /> : (
            <ul className="divide-y divide-paper-100">{ev.data.events.slice(-50).reverse().map((e) => (
              <li key={`${e.tx_hash}-${e.event}`} className="flex flex-wrap items-center gap-3 px-4 py-2 text-xs"><Badge tone="blue">{e.event}</Badge><span className="num">block {fmtNum(e.block_number)}</span><span className="font-mono">{e.tx_hash.slice(0, 14)}…</span>
                {e.matched_in_database ? <Badge tone="green">matches DB record</Badge> : <Badge tone="amber">not in this database</Badge>}</li>
            ))}</ul>
          )}
        </Card>
      )}
      <Modal open={!!detail} onClose={() => setDetail(null)} title="Ledger record" wide>
        {detail && (
          <div className="space-y-3 text-sm">
            <div className="flex flex-wrap gap-2"><ChainModeBadge mode={detail.mode} /><StatusBadge status={detail.status} /><Badge>{detail.network}</Badge></div>
            <dl className="grid gap-2 sm:grid-cols-2">
              <div><dt className="label">Payload hash (SHA-256)</dt><dd className="break-all font-mono text-xs">{detail.payload_hash}</dd></div>
              <div><dt className="label">Transaction hash</dt><dd className="break-all font-mono text-xs">{detail.tx_hash ?? 'none'}</dd></div>
              <div><dt className="label">Block / gas</dt><dd className="num">{detail.block_number ?? '—'} / {detail.gas_used ?? '—'}</dd></div>
              <div><dt className="label">Contract</dt><dd className="break-all font-mono text-xs">{detail.contract_address ?? '—'}</dd></div>
            </dl>
            {detail.error && <ErrorState error={new Error(detail.error)} />}
            <div><div className="label mb-1">Payload</div><pre className="max-h-64 overflow-auto rounded-lg bg-forest-950 p-3 text-[11px] text-emerald-100">{JSON.stringify(detail.payload, null, 2)}</pre></div>
            <InfoNote>The payload hash lets anyone with the database record re-compute and compare it against the on-chain terms hash / evidence hash.</InfoNote>
          </div>
        )}
      </Modal>
    </div>
  )
}

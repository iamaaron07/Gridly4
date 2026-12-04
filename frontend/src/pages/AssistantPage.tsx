import { useMutation } from '@tanstack/react-query'
import { Bot, Send, User } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'
import { api } from '@/api/client'
import { NeedCommunity } from '@/components/NeedCommunity'
import { Badge, Button, Card, PageHeader } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { cn, titleCase } from '@/lib/format'

interface Answer { text: string; intent: string; engine: string; sources: string[]; suggestions: string[]; link?: string; data: Record<string, unknown>; llm_error?: string }
interface Msg { role: 'user' | 'assistant'; text: string; meta?: Answer }

const STARTERS = [
  'Which communities have energy surplus?', 'Which community could benefit from a trade with us?', 'When is our expected peak demand?',
  'How much could our community save?', 'Should we store excess solar energy?', 'What is our predicted energy deficit tomorrow?',
]

export function AssistantPage() {
  const { communityId, community } = useSession()
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [input, setInput] = useState('')
  const [showData, setShowData] = useState<number | null>(null)
  const end = useRef<HTMLDivElement>(null)
  const ask = useMutation({
    mutationFn: (question: string) => api<Answer>('/assistant/ask', { body: { question, community_id: communityId } }),
    onSuccess: (a) => setMsgs((m) => [...m, { role: 'assistant', text: a.text, meta: a }]),
    onError: (e: Error) => { toast.error(e.message); setMsgs((m) => [...m, { role: 'assistant', text: `Sorry — ${e.message}` }]) },
  })
  useEffect(() => { end.current?.scrollIntoView?.({ behavior: 'smooth' }) }, [msgs, ask.isPending])
  const send = (q: string) => { if (!q.trim() || ask.isPending) return; setMsgs((m) => [...m, { role: 'user', text: q.trim() }]); setInput(''); ask.mutate(q.trim()) }
  const submit = (e: FormEvent) => { e.preventDefault(); send(input) }
  if (!communityId) return <NeedCommunity />
  return (
    <div className="flex h-[calc(100vh-9rem)] flex-col">
      <PageHeader title="AI Energy Assistant" subtitle={<>Answers questions about <b>{community?.community_name}</b> using Gridly4's live data: marketplace, matching, forecasts, finance, battery and carbon. Intent routing is rule-based; an optional LLM only rephrases computed facts.</>} />
      <Card className="flex min-h-0 flex-1 flex-col">
        <div className="flex-1 space-y-4 overflow-y-auto p-5" aria-live="polite">
          {msgs.length === 0 && (
            <div className="mx-auto max-w-xl py-8 text-center">
              <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-forest-900 text-lime-400"><Bot className="h-6 w-6" /></div>
              <p className="font-medium">Ask about your community's energy</p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">{STARTERS.map((s) => <button key={s} onClick={() => send(s)} className="rounded-full border border-paper-200 bg-white px-3 py-1.5 text-xs hover:border-emerald-400 hover:bg-emerald-50">{s}</button>)}</div>
            </div>
          )}
          {msgs.map((m, i) => (
            <div key={i} className={cn('flex gap-3', m.role === 'user' && 'flex-row-reverse')}>
              <div className={cn('flex h-8 w-8 shrink-0 items-center justify-center rounded-xl', m.role === 'user' ? 'bg-paper-100 text-charcoal-500' : 'bg-forest-900 text-lime-400')}>{m.role === 'user' ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}</div>
              <div className={cn('max-w-[80%] rounded-2xl px-4 py-3 text-sm', m.role === 'user' ? 'bg-forest-900 text-white' : 'border border-paper-200 bg-paper-50')}>
                <p className="whitespace-pre-wrap">{m.text}</p>
                {m.meta && (
                  <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-paper-200 pt-2 text-[11px] text-charcoal-500">
                    <Badge tone="neutral">intent: {titleCase(m.meta.intent)}</Badge><Badge tone="neutral">{m.meta.engine}</Badge>
                    {m.meta.sources.map((s) => <Badge key={s} tone="blue">{s}</Badge>)}
                    {m.meta.link && <Link to={m.meta.link} className="font-medium text-emerald-700 hover:underline">Open page →</Link>}
                    {Object.keys(m.meta.data).length > 0 && <button className="font-medium text-emerald-700 hover:underline" onClick={() => setShowData(showData === i ? null : i)}>{showData === i ? 'Hide data' : 'Show data'}</button>}
                    {m.meta.llm_error && <span className="text-amber-700">LLM unavailable; deterministic answer shown.</span>}
                  </div>
                )}
                {showData === i && m.meta && <pre className="mt-2 max-h-64 overflow-auto rounded-lg bg-forest-950 p-3 text-[10px] text-emerald-100">{JSON.stringify(m.meta.data, null, 2)}</pre>}
              </div>
            </div>
          ))}
          {ask.isPending && <div className="flex gap-3"><div className="flex h-8 w-8 items-center justify-center rounded-xl bg-forest-900 text-lime-400"><Bot className="h-4 w-4" /></div><div className="rounded-2xl border border-paper-200 bg-paper-50 px-4 py-3 text-sm text-charcoal-500">Querying Gridly4 data…</div></div>}
          <div ref={end} />
        </div>
        <form onSubmit={submit} className="flex gap-2 border-t border-paper-100 p-4">
          <label htmlFor="ask" className="sr-only">Question</label>
          <input id="ask" className="input" placeholder="Ask a question…" value={input} onChange={(e) => setInput(e.target.value)} maxLength={1000} />
          <Button type="submit" disabled={!input.trim()} loading={ask.isPending}><Send className="h-4 w-4" />Ask</Button>
        </form>
      </Card>
    </div>
  )
}

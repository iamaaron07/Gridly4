import { useMutation } from '@tanstack/react-query'
import { ArrowRight, FlaskConical } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { toast } from 'sonner'
import { api } from '@/api/client'
import type { Me } from '@/api/types'
import { Button, Field } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'

const DEMO = [
  { email: 'manager.lakeside@demo.example.com', label: 'Lakeside Business Park – buyer' },
  { email: 'manager.greenfield@demo.example.com', label: 'Greenfield Campus – seller' },
  { email: 'manager.riverbend@demo.example.com', label: 'Riverbend Apartments – pending proposal' },
  { email: 'admin@demo.example.com', label: 'Platform administrator' },
]

function Shell({ children, title, subtitle }: { children: React.ReactNode; title: string; subtitle: string }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden overflow-hidden bg-forest-900 p-12 text-white lg:flex lg:flex-col">
        <div className="flex items-center gap-2.5">
          <svg viewBox="0 0 32 32" className="h-9 w-9" aria-hidden><rect width="32" height="32" rx="9" fill="#c2ea4f" /><path d="M9 21.5 15 9l2.6 6.4H23L16.6 23l-1.8-5.2z" fill="#0f2a1f" /></svg>
          <span className="font-display text-2xl font-semibold">Gridly<span className="text-lime-400">4</span></span>
        </div>
        <div className="mt-auto max-w-lg">
          <p className="mb-4 inline-block rounded-full border border-lime-400/40 px-3 py-1 text-xs text-lime-300">Community-to-community energy</p>
          <h1 className="font-display text-4xl font-semibold leading-tight">Forecast, match and trade energy between communities.</h1>
          <p className="mt-4 text-emerald-100/80">Residential societies, campuses and commercial parks publish surplus and needs. An explainable engine finds compatible partners, and every agreed term is recorded transparently.</p>
          <div className="mt-10 grid grid-cols-3 gap-4 text-sm">
            {[['Explainable', 'matching scores'], ['Evaluated', 'forecast models'], ['Honest', 'integration status']].map(([a, b]) => (
              <div key={a} className="rounded-xl border border-white/10 bg-white/5 p-3"><div className="font-semibold text-lime-300">{a}</div><div className="text-emerald-100/70">{b}</div></div>
            ))}
          </div>
        </div>
        <svg className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 opacity-[0.07]" viewBox="0 0 200 200" aria-hidden>
          {Array.from({ length: 8 }).map((_, i) => <circle key={i} cx="100" cy="100" r={20 + i * 11} fill="none" stroke="#c2ea4f" strokeWidth="1.5" />)}
        </svg>
      </div>
      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <h2 className="text-2xl font-semibold text-forest-950">{title}</h2>
          <p className="mb-6 mt-1 text-sm text-charcoal-500">{subtitle}</p>
          {children}
        </div>
      </div>
    </div>
  )
}

export function LoginPage() {
  const { login } = useSession()
  const nav = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const m = useMutation({
    mutationFn: () => api<{ access_token: string; user: Me }>('/auth/login', { body: { email, password } }),
    onSuccess: (r) => { login(r.access_token, r.user); nav('/') },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => { e.preventDefault(); m.mutate() }
  return (
    <Shell title="Sign in" subtitle="Welcome back to Gridly4.">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Field label="Email" htmlFor="email"><input id="email" className="input" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label="Password" htmlFor="password"><input id="password" className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <Button type="submit" className="w-full" loading={m.isPending} disabled={!email || !password}>Sign in <ArrowRight className="h-4 w-4" /></Button>
      </form>
      <p className="mt-4 text-center text-sm text-charcoal-500">No account? <Link to="/register" className="font-medium text-emerald-700 hover:underline">Register</Link></p>
      <div className="mt-8 rounded-xl border border-amber-200 bg-amber-50/60 p-3">
        <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-amber-900"><FlaskConical className="h-3.5 w-3.5" />Demo accounts (fictional, simulated data) · password Demo@1234</div>
        <div className="space-y-1">
          {DEMO.map((d) => (
            <button key={d.email} type="button" onClick={() => { setEmail(d.email); setPassword('Demo@1234') }}
              className="block w-full rounded-lg px-2 py-1 text-left text-xs text-amber-900 hover:bg-amber-100">
              <span className="font-medium">{d.label}</span><span className="block text-[11px] opacity-70">{d.email}</span>
            </button>
          ))}
        </div>
      </div>
    </Shell>
  )
}

export function RegisterPage() {
  const { login } = useSession()
  const nav = useNavigate()
  const [form, setForm] = useState({ full_name: '', email: '', password: '' })
  const [errors, setErrors] = useState<Record<string, string>>({})
  const m = useMutation({
    mutationFn: () => api<{ access_token: string; user: Me }>('/auth/register', { body: form }),
    onSuccess: (r) => { login(r.access_token, r.user); toast.success('Account created'); nav('/communities?create=1') },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const errs: Record<string, string> = {}
    if (form.full_name.trim().length < 2) errs.full_name = 'Enter your name'
    if (!/^\S+@\S+\.\S+$/.test(form.email)) errs.email = 'Enter a valid email'
    if (form.password.length < 8 || !/\d/.test(form.password) || !/[a-z]/i.test(form.password)) errs.password = 'At least 8 characters with letters and numbers'
    setErrors(errs)
    if (!Object.keys(errs).length) m.mutate()
  }
  return (
    <Shell title="Create your account" subtitle="Then create or join an energy community.">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Field label="Full name" htmlFor="name" error={errors.full_name}><input id="name" className="input" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></Field>
        <Field label="Email" htmlFor="remail" error={errors.email}><input id="remail" type="email" className="input" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
        <Field label="Password" htmlFor="rpass" error={errors.password} hint="At least 8 characters with letters and numbers"><input id="rpass" type="password" className="input" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
        <Button type="submit" className="w-full" loading={m.isPending}>Create account</Button>
      </form>
      <p className="mt-4 text-center text-sm text-charcoal-500">Already registered? <Link to="/login" className="font-medium text-emerald-700 hover:underline">Sign in</Link></p>
    </Shell>
  )
}

import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Layout } from '@/components/Layout'
import { Button, Card, EmptyState, LoadingBlock } from '@/components/ui/primitives'
import { useSession } from '@/hooks/session'
import { LoginPage, RegisterPage } from '@/pages/Auth'
import { Link } from 'react-router-dom'
import { lazy, Suspense } from 'react'

const AdminPage = lazy(() => import('@/pages/AdminPage').then((m) => ({ default: m.AdminPage })))
const AssistantPage = lazy(() => import('@/pages/AssistantPage').then((m) => ({ default: m.AssistantPage })))
const BatteryPage = lazy(() => import('@/pages/BatteryPage').then((m) => ({ default: m.BatteryPage })))
const BlockchainPage = lazy(() => import('@/pages/BlockchainPage').then((m) => ({ default: m.BlockchainPage })))
const CarbonPage = lazy(() => import('@/pages/CarbonPage').then((m) => ({ default: m.CarbonPage })))
const CommunitiesPage = lazy(() => import('@/pages/communities/CommunitiesPage').then((m) => ({ default: m.CommunitiesPage })))
const CommunityDetailPage = lazy(() => import('@/pages/communities/CommunityDetail').then((m) => ({ default: m.CommunityDetailPage })))
const FinancePage = lazy(() => import('@/pages/FinancePage').then((m) => ({ default: m.FinancePage })))
const ForecastingPage = lazy(() => import('@/pages/ForecastingPage').then((m) => ({ default: m.ForecastingPage })))
const IntegrationsPage = lazy(() => import('@/pages/IntegrationsPage').then((m) => ({ default: m.IntegrationsPage })))
const MarketplacePage = lazy(() => import('@/pages/marketplace/MarketplacePage').then((m) => ({ default: m.MarketplacePage })))
const ProposalDetailPage = lazy(() => import('@/pages/marketplace/TradeDetail').then((m) => ({ default: m.ProposalDetailPage })))
const TradeDetailPage = lazy(() => import('@/pages/marketplace/TradeDetail').then((m) => ({ default: m.TradeDetailPage })))
const OverviewPage = lazy(() => import('@/pages/Overview').then((m) => ({ default: m.OverviewPage })))
const SettingsPage = lazy(() => import('@/pages/SettingsPage').then((m) => ({ default: m.SettingsPage })))

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { me, loading } = useSession()
  const loc = useLocation()
  if (loading) return <div className="p-8"><LoadingBlock rows={4} /></div>
  if (!me) return <Navigate to="/login" replace state={{ from: loc.pathname }} />
  return <>{children}</>
}

function NotFound() {
  return <Card><EmptyState title="Page not found" action={<Link to="/"><Button>Back to overview</Button></Link>} /></Card>
}

export default function App() {
  const { me } = useSession()
  return (
    <Routes>
      <Route path="/login" element={me ? <Navigate to="/" replace /> : <LoginPage />} />
      <Route path="/register" element={me ? <Navigate to="/" replace /> : <RegisterPage />} />
      <Route element={<RequireAuth><Suspense fallback={<div className="p-8"><LoadingBlock rows={4} /></div>}><Layout /></Suspense></RequireAuth>}>
        <Route index element={<OverviewPage />} />
        <Route path="communities" element={<CommunitiesPage />} />
        <Route path="communities/:id" element={<CommunityDetailPage />} />
        <Route path="marketplace" element={<MarketplacePage />} />
        <Route path="marketplace/trades/:id" element={<TradeDetailPage />} />
        <Route path="marketplace/proposals/:id" element={<ProposalDetailPage />} />
        <Route path="forecasting" element={<ForecastingPage />} />
        <Route path="finance" element={<FinancePage />} />
        <Route path="battery" element={<BatteryPage />} />
        <Route path="carbon" element={<CarbonPage />} />
        <Route path="blockchain" element={<BlockchainPage />} />
        <Route path="assistant" element={<AssistantPage />} />
        <Route path="integrations" element={<IntegrationsPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="admin" element={<AdminPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}

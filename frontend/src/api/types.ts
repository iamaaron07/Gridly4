export type Role = 'platform_admin' | 'community_admin' | 'energy_manager' | 'member' | 'viewer'

export interface Membership { community_id: number; community_name: string; community_code: string; role: Role; is_demo: boolean }
export interface Me {
  id: number; email: string; full_name: string; is_active: boolean; is_platform_admin: boolean; is_demo: boolean
  created_at: string; memberships: Membership[]
}

export interface Community {
  id: number; code: string; name: string; community_type: string; description: string; city: string; region: string
  country: string; latitude: number | null; longitude: number | null; grid_zone: string; num_units: number
  solar_capacity_kw: number; retail_tariff_per_kwh: number; export_tariff_per_kwh: number; currency: string
  emission_factor_kg_per_kwh: number | null; preferences: Record<string, unknown>; is_demo: boolean; created_at: string
}

export interface CommunityListItem {
  id: number; code: string; name: string; community_type: string; city: string; region: string; num_units: number
  solar_capacity_kw: number; grid_zone: string; is_demo: boolean; is_member: boolean; my_role: Role | null
  battery_capacity_kwh: number; open_offers_kwh: number; open_requirements_kwh: number; members: number
}

export interface Offer {
  id: number; community_id: number; community_name: string; community_type: string; city: string; grid_zone: string
  energy_kwh: number; remaining_kwh: number; price_per_kwh: number; min_price_per_kwh: number | null
  window_start: string; window_end: string; renewable: boolean; status: string; notes: string; is_demo: boolean
  is_mine: boolean; created_at: string
}

export interface Requirement {
  id: number; community_id: number; community_name: string; community_type: string; city: string; grid_zone: string
  energy_kwh: number; remaining_kwh: number; max_price_per_kwh: number; window_start: string; window_end: string
  renewable_only: boolean; status: string; notes: string; is_demo: boolean; is_mine: boolean; created_at: string
}

export interface Factor { factor: string; weight: number; score: number; contribution: number; explanation: string }
export interface Match {
  offer_id: number; requirement_id: number; seller_id: number; seller_name: string; buyer_id: number; buyer_name: string
  eligible: boolean; score: number; matched_kwh: number; proposed_price_per_kwh: number; overlap_start: string | null
  overlap_end: string | null; overlap_hours: number; distance_km: number | null; buyer_benefit: number
  seller_benefit: number; factors: Factor[]; summary: string; limitations: string[]; engine: string
}

export interface Proposal {
  id: number; offer_id: number; requirement_id: number | null; seller_community_id: number; seller_name: string
  buyer_community_id: number; buyer_name: string; energy_kwh: number; price_per_kwh: number; total_value: number
  delivery_start: string; delivery_end: string; match_score: number | null; match_explanation: Partial<Match>
  seller_decision: string | null; buyer_decision: string | null; status: string; message: string; created_at: string
  pending_my_decision: boolean; trade_id: number | null; trade_reference: string | null
}

export interface ChainTx {
  id: number; trade_id: number | null; trade_reference?: string; event_type: string; mode: string; network?: string
  chain_id?: number | null; contract_address?: string | null; tx_hash: string | null; block_number: number | null
  gas_used?: number | null; payload_hash?: string; payload?: Record<string, unknown>; status: string; error: string | null
  created_at?: string; at?: string; confirmed_at?: string | null; explorer_url?: string | null
}

export interface Trade {
  id: number; reference: string; proposal_id: number; seller_community_id: number; seller_name: string
  buyer_community_id: number; buyer_name: string; energy_kwh: number; price_per_kwh: number; total_value: number
  currency: string; delivery_start: string; delivery_end: string; status: string; is_simulated: boolean; terms_hash: string
  created_at: string; updated_at: string | null
  events?: { from: string | null; to: string; note: string; is_simulated: boolean; at: string }[]
  verifications?: { id: number; method: string; delivered_kwh: number; passed: boolean; is_simulated: boolean; evidence: Record<string, unknown>; evidence_hash: string; at: string }[]
  settlements?: { id: number; amount: number; method: string; status: string; is_simulated: boolean; provider_reference: string | null; settled_at: string | null }[]
  chain?: ChainTx[]
}

export interface Kpi { key: string; label: string; value: number; formula: string; inputs: Record<string, number>; nature: 'actual' | 'estimated' | 'simulated'; unit: string }

export interface ForecastPoint { ts: string; value: number; lower: number; upper: number }
export interface Candidate { model: string; mae: number; rmse: number; mape: number | null; kind: string }
export interface Forecast {
  id: number; community_id: number; target: 'demand' | 'solar'; model_name: string; model_version: string
  horizon_hours: number; generated_at: string; start_ts: string; data_basis: string; points: ForecastPoint[]
  evaluation: { mae: number; rmse: number; mape: number | null; n_train: number; n_test: number; test_start: string; test_end: string; candidates: Candidate[] } | null
  holdout?: { ts: string; actual: number; predicted: number }[]; notes?: string[]; model_kind?: string; interval?: string
}

export interface Integration {
  id: number; key: string; name: string; provider: string; category: string; adapter: string; status: string
  is_demo: boolean; mode: string; configured: boolean; missing_credentials: string[]; last_tested_at: string | null
  last_success_at: string | null; last_sync_at: string | null; last_error: string | null; docs: string; enabled: boolean
}

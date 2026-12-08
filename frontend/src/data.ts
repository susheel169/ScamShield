import {
  Globe2,
  Mail,
  MessageSquareText,
  BriefcaseBusiness,
  ScanQrCode,
  Image as ImageIcon,
  WalletCards,
} from 'lucide-react'
import catalogue from '../../shared/capabilities.json'

export const symbols = {
  url: Globe2,
  message: MessageSquareText,
  email: Mail,
  job: BriefcaseBusiness,
  upi: WalletCards,
  screenshot: ImageIcon,
  qr: ScanQrCode,
}
export type ModuleId = keyof typeof symbols
export type Cap = {
  id: ModuleId
  name: string
  short: string
  kind: 'url' | 'text' | 'file'
  phase: number
  description: string
  label: string
  placeholder: string
}
export const capabilities = catalogue as Cap[]
export const moduleName = (id: ModuleId) => capabilities.find((c) => c.id === id)?.name ?? id
export type Theme = 'dark' | 'light' | 'system'
export type Prefs = { theme: Theme; retention_days: 0 | 7 | 30 | 90 }
export type User = {
  id: string
  email: string
  display_name: string
  role: 'user' | 'admin'
  created_at: string
  preferences: Prefs
}
export type Scan = {
  id: string
  module: ModuleId
  quality?: string | null
  verdict?: string | null
  status: 'pending' | 'completed' | 'failed'
  risk: 'low' | 'medium' | 'high' | null
  created_at: string
}
export type Summary = {
  completed: number
  distribution: Record<'low' | 'medium' | 'high', number>
  recent: Scan[]
}
export type Page<T> = { items: T[]; total: number }
export const day = (v: string) =>
  new Date(v).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
export const moment = (v: string) =>
  new Date(v).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export type Finding = {
  code: string
  detector: string
  version: string
  category: string
  severity: string
  source_kind: 'rule' | 'model' | 'reputation' | 'verified_indicator' | 'extraction'
  source: string
  title: string
  explanation: string
  evidence: string
  action: string
  confidence: number | null
  limitations: string[]
}
export type Report = {
  module: ModuleId
  verdict: string
  quality: string
  summary: string
  next_step: string
  version: string
  scan_id: string | null
  finished_at: string | null
  preview: string | null
  display: string[]
  findings: Finding[]
  checks: { name: string; status: 'off' | 'checked' | 'unavailable' | 'limited'; detail: string }[]
  limitations: string[]
}

export interface User { name: string; role: "ADMIN" | "OFFICER"; bank: string | null }

export const BANKS = [["BCB", "Byte City Bank"], ["DOEL", "Doel Wallet"], ["NEON", "Neon Bank"], ["OHB", "Old Harbour Bank"], ["SKY", "Skyline Bank"]];

export interface Run { id: number; run_id: string; status: string; cases: number }

export interface CaseOverview {
  id: number; run: number; run_id: string; city_case_id: string | null; kind: "THEFT" | "RELEASE"; status: string; outcome: string | null;
  urgent: boolean; banks: string[]; opened_at: string; closed_at: string | null; cost_usd: number; summary: string; unsure: string[];
  stolen: number; secured: number; temporary: number; cashed_out: number;
}

export interface Step { id: number; at: string; kind: string; title: string; detail: string; documents: string[]; evidence: string[]; failed: boolean }

export interface Suspect { account: string; bank: string; amount: number; verdict: "FREEZE" | "LEAVE" | "UNSURE"; score: number; reason: string; judged: boolean; mine: boolean }

export interface Freeze { freeze_id: string; account: string; bank: string; amount: number; kind: string; basis: string; status: string }

export interface Hop { ref: string; at: string; amount: number; from: string; from_bank: string; from_key: string; to: string; to_bank: string; to_key: string; frozen: number }

export interface CaseDetails extends CaseOverview {
  messages: { id: string; bank: string; at: string; customer: string; text: string; files: number }[];
  steps: Step[]; suspects: Suspect[]; freezes: Freeze[]; map: Hop[];
  documents: { id: string; title: string }[];
  llm_calls: { purpose: string; model: string; calls: number; tokens: number; cost_usd: number | null }[];
  linked: { case_id: number | null; shared_accounts: string[]; stolen: number | null }[];
  corrections: { account_id: string; was: string; should_be: string; reason: string }[];
  message_to_caller: string; report_to_bank: string;
}

export interface Officer { id: number; name: string; email: string; status: string }
export interface Bank { id: string; name: string; status: "NOT_JOINED" | "PENDING" | "APPROVED" | "SUSPENDED"; officers: Officer[] }
export interface Activity { id: number; case_id: number | null; at: string; kind: string; title: string; detail: string; failed: boolean; banks: string[] | null }
export interface Message { message_id: string; bank: string; customer_name: string; text: string; at: string; intent: string; reply: string | null; case_id: number | null }
export interface Costs { all_runs: number; this_run: number; all_tokens: number; tokens: number; unpriced: number; calls: number; failed: number; average_ms: number; by_purpose: { purpose: string; model: string; calls: number; tokens: number; cost_usd: number | null }[] }
export interface BankDocument { id: string; issuer: string; title: string; effective: string; body: string; replaced: boolean }
export interface Notice { id: number; title: string; body: string; updated_at: string }

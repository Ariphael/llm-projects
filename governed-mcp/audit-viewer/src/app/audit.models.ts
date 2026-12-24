export type Tool = 'search_records' | 'get_record';
export type Outcome = 'allowed' | 'denied' | 'error';

export interface AuditEntry {
  id: number;
  log_timestamp: string;
  agent_id: string;
  tool: Tool;
  query: string | null;
  doc_id: string | null;
  returned_ids: string[];
  withheld_ids: string[];
  outcome: Outcome;
  error: string | null;
}

export interface AuditPage {
  items: AuditEntry[];
  total: number;
  limit: number;
  offset: number;
}

export interface AuditMeta {
  agents: string[];
  tools: Tool[];
  outcomes: Outcome[];
}

/** Filters as the API accepts them. Empty strings mean "no filter". */
export interface AuditFilters {
  agent_id: string;
  tool: string;
  outcome: string;
  doc_id: string;
  search: string;
  /** ISO 8601 timestamps (UTC). */
  from: string;
  to: string;
}

export const EMPTY_FILTERS: AuditFilters = {
  agent_id: '',
  tool: '',
  outcome: '',
  doc_id: '',
  search: '',
  from: '',
  to: '',
};

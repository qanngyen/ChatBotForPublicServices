export interface Source {
  chunk_id: string; document_id: string; content: string; title: string;
  citation: number; source_url: string | null; page_number: number | null;
  section: string | null; jurisdiction: string | null;
  effective_from: string | null; effective_until: string | null;
  google_file_url?: string | null; evidence_type?: string;
}
export interface Message {
  id: number; role: 'user' | 'assistant'; content: string;
  sources: Source[]; status: string;
  procedure_id?: string | null;
  answer_data?: { procedure?: ProcedureSummary; candidates?: ProcedureSummary[] };
}
export interface Conversation { id: number; title: string; created_at: string }
export interface User { id: string; username: string; full_name: string; role: 'citizen' | 'staff' }
export interface AuthResponse { user: User; csrf_token: string }
export interface DocumentRecord {
  id: string; title: string; filename: string; source_url: string | null;
  procedure_code: string | null; jurisdiction: string | null; issuer: string | null;
  category: string | null; version: string | null; status: 'active' | 'archived';
  effective_from: string | null; effective_until: string | null; chunk_count: number;
  file_url?: string | null; google_file_url: string | null; google_file_id: string | null;
}
export interface ProcedureSummary { id: string; code: string; name: string; aliases: string[]; jurisdiction: string | null; status: string }
export interface Health { answer_mode: string; embedding_provider: string; llm_configured: boolean }
export interface ChatEvent {
  conversation_id?: number; message_id?: number; delta?: string; sources?: Source[];
  error?: string; saved?: boolean; mode?: string;
  procedure?: ProcedureSummary | null; procedure_candidates?: ProcedureSummary[];
  answer_data?: { procedure?: ProcedureSummary; candidates?: ProcedureSummary[] };
}

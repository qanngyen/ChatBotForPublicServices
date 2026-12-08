export interface Source {
  chunk_id: string; document_id: string; content: string; title: string;
  citation: number; source_url: string | null; page_number: number | null;
  section: string | null; jurisdiction: string | null;
  effective_from: string | null; effective_until: string | null;
  google_file_url?: string | null; evidence_type?: string;
}
export interface ProcedureCandidate { id: string; name: string; case: string }
export interface ChatIntent {
  procedure_id: string | null;
  procedure_name: string | null;
  fields: string[];
  details: string;
  as_of: string | null;
  jurisdiction: string | null;
  candidates?: ProcedureCandidate[];
}
export interface AnswerData {
  procedure?: ProcedureSummary;
  pending_intent?: ChatIntent;
  confirmed_intent?: ChatIntent;
}
export interface ChatProgress {
  stage: 'searching' | 'thinking' | 'answering';
  field: string;
  index: number;
  total: number;
}
export interface Message {
  id: number; role: 'user' | 'assistant'; content: string;
  client_id?: number;
  sources: Source[]; status: string;
  procedure_id?: string | null;
  answer_data?: AnswerData;
  progress?: ChatProgress;
}
export interface Conversation { id: number; title: string; created_at: string }
export interface User { id: string; username: string; full_name: string; role: 'citizen' | 'staff' }
export interface AuthResponse { user: User; csrf_token: string }

export interface ProcedureSummary { id: string; code: string; name: string; aliases: string[]; jurisdiction: string | null; status: string; description?: string; applicable_subjects?: string }
export interface ChatEvent {
  conversation_id?: number; message_id?: number; delta?: string; sources?: Source[];
  error?: string; saved?: boolean;
  answer_data?: AnswerData;
  progress?: ChatProgress;
}

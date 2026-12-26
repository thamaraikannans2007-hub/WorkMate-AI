export type ApiStatus = "success" | "rejected" | "error";
export type SupportCategory = "HR" | "IT";
export type TicketPriority = "Low" | "Medium" | "High";

export interface ChatSource {
  filename: string;
  category: SupportCategory;
  page_number: number | null;
  similarity_score: number | null;
  metadata: Record<string, unknown>;
  excerpt: string;
}

export interface TicketPreview {
  category: SupportCategory;
  description: string;
  priority: TicketPriority;
}

export interface TicketCreationResult {
  created: boolean;
  ticket_id: number | null;
  display_id: string | null;
  category: SupportCategory | null;
  description: string | null;
  priority: TicketPriority | null;
  status: string | null;
  created_at: string | null;
  error: string | null;
  message: string;
}

export interface ChatResponse {
  answer: string;
  sources: ChatSource[];
  tools_used: string[];
  status: ApiStatus;
  conversation_id: string | null;
  ticket_preview: TicketPreview | null;
  ticket: TicketCreationResult | null;
}

export interface ConversationMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ConversationHistory {
  conversation_id: string;
  messages: ConversationMessage[];
}

export interface ConversationCreated {
  conversation_id: string;
}

export interface VoiceChatResponse extends ChatResponse {
  transcript: string;
  language: string | null;
  audio_url: string | null;
}

export interface PolicySearchResult {
  filename: string;
  category: SupportCategory;
  page_number: number | null;
  chunk_text: string;
  similarity_score: number;
}

export interface PolicySearchResponse {
  question: string;
  results: PolicySearchResult[];
  message: string;
}

export interface HealthResponse {
  status: string;
  application: string;
}

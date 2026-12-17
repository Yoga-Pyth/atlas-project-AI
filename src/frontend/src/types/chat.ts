export type ChatRole = "user" | "assistant";

export interface SourceCitation {
  number: number;
  id: string;
  title: string;
  source: string;
  record_type: "document" | "ticket" | "api_record";
  chunk_index: number;
  url?: string | null;
}

export interface ChatMessage {
  id: string;
  role: ChatRole;
  content: string;
  timestamp: string;
  sources?: SourceCitation[];
}


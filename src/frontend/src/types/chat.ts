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

export interface AgentDecision {
  step: number;
  thought: string;
  action:
    | "knowledge_search"
    | "ticket_lookup"
    | "calculator"
    | "final"
    | "error";
  action_input: string;
  observation: string;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  estimated_cost_usd: number;
  termination_reason?: string | null;
  answer?: string | null;
  retry_count?: number;
}

export interface AgentGraphEvent {
  node: "decide" | "execute_tool" | "retry_tool" | "finalize";
  status:
    | "started"
    | "completed"
    | "failed"
    | "interrupted"
    | "resumed"
    | "retrying";
  step: number;
  detail: string;
}

export interface AgentApprovalRequest {
  thread_id: string;
  action: string;
  target: string;
  summary: string;
  reason: string;
  payload: Record<string, unknown>;
}

export interface ChatMessage {
  id: string;
  role: ChatRole;
  content: string;
  timestamp: string;
  sources?: SourceCitation[];
  trace?: AgentDecision[];
  graphEvents?: AgentGraphEvent[];
  approvalRequest?: AgentApprovalRequest;
}


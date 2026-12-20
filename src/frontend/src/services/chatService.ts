import { API_BASE_URL, ApiError, createHttpError } from "./api";
import type {
  AgentApprovalRequest,
  AgentDecision,
  AgentGraphEvent,
  SourceCitation,
} from "../types/chat";

interface AskResponse {
  answer: string;
  found: boolean;
  sources: SourceCitation[];
  decision_log?: AgentDecision[];
}

interface StreamCallbacks {
  signal: AbortSignal;
  token: string;
  conversationId?: string;
  onToken: (token: string) => void;
  onSources: (sources: SourceCitation[]) => void;
  onTrace?: (decision: AgentDecision) => void;
  onGraph?: (event: AgentGraphEvent) => void;
  onApproval?: (request: AgentApprovalRequest) => void;
  approval?: boolean;
}

export async function sendChatMessage(
  text: string,
  {
    signal,
    token,
    conversationId,
    onToken,
    onSources,
    onTrace,
    onGraph,
    onApproval,
    approval,
  }: StreamCallbacks,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/agent/stream`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        question: text,
        ...(conversationId ? { conversation_id: conversationId } : {}),
        ...(approval !== undefined
          ? { approval, resume_interrupt: true }
          : {}),
      }),
      signal,
    });
  } catch (error) {
    if (signal.aborted) {
      throw error;
    }
    throw new ApiError(
      "Could not connect to the Atlas service. Check your network and retry.",
      "network",
    );
  }

  if (!response.ok) {
    let detail: unknown;
    try {
      detail = (await response.json())?.detail;
    } catch {
      detail = undefined;
    }
    throw createHttpError(response.status, detail);
  }
  if (!response.body) {
    throw new ApiError(
      "The Atlas service returned an invalid stream.",
      "network",
    );
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let answer = "";
  let completed = false;

  try {
    while (!completed) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() ?? "";

      for (const block of blocks) {
        const event = parseSseBlock(block);
        if (!event) {
          continue;
        }
        if (event.type === "token") {
          answer += JSON.parse(event.data) as string;
          onToken(answer);
        } else if (event.type === "trace") {
          const decision = JSON.parse(event.data) as AgentDecision;
          if (
            typeof decision.step !== "number" ||
            typeof decision.thought !== "string" ||
            typeof decision.action !== "string" ||
            typeof decision.observation !== "string"
          ) {
            throw new Error("Invalid agent trace");
          }
          onTrace?.(decision);
        } else if (event.type === "graph") {
          const graphEvent = JSON.parse(event.data) as AgentGraphEvent;
          if (
            typeof graphEvent.node !== "string" ||
            typeof graphEvent.status !== "string" ||
            typeof graphEvent.step !== "number" ||
            typeof graphEvent.detail !== "string"
          ) {
            throw new Error("Invalid agent graph event");
          }
          onGraph?.(graphEvent);
        } else if (event.type === "approval") {
          const request = JSON.parse(event.data) as AgentApprovalRequest;
          if (
            typeof request.thread_id !== "string" ||
            typeof request.action !== "string" ||
            typeof request.target !== "string" ||
            typeof request.summary !== "string" ||
            typeof request.reason !== "string"
          ) {
            throw new Error("Invalid agent approval request");
          }
          onApproval?.(request);
        } else if (event.type === "done") {
          const payload = JSON.parse(event.data) as AskResponse;
          if (
            typeof payload.answer !== "string" ||
            !Array.isArray(payload.sources)
          ) {
            throw new Error("Invalid ask response");
          }
          if (!answer) {
            onToken(payload.answer);
          }
          onSources(payload.sources);
          completed = true;
        } else if (event.type === "error") {
          const errorPayload = JSON.parse(event.data) as { detail?: unknown };
          throw new ApiError(
            typeof errorPayload.detail === "string"
              ? errorPayload.detail
              : "The Atlas response stream failed.",
            "server",
          );
        }
      }
    }
    if (!completed) {
      throw new Error("The Atlas response stream ended before completion.");
    }
  } catch (error) {
    if (signal.aborted) {
      throw error;
    }
    throw new ApiError(
      "The Atlas service returned an invalid response.",
      "network",
    );
  }
}

interface SseEvent {
  type: string;
  data: string;
}

function parseSseBlock(block: string): SseEvent | null {
  let type = "";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) {
      type = line.slice(7);
    } else if (line.startsWith("data: ")) {
      data += line.slice(6);
    }
  }
  return type && data ? { type, data } : null;
}

export async function clearChatMemory(
  conversationId: string,
  token: string,
): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/ask/memory/clear`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ conversation_id: conversationId }),
  });
  if (!response.ok) {
    throw new ApiError(
      "Could not clear the Atlas conversation memory.",
      "server",
      response.status,
    );
  }
}

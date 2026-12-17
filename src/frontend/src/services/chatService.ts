import { API_BASE_URL, ApiError, createHttpError } from "./api";
import type { SourceCitation } from "../types/chat";

interface AskResponse {
  answer: string;
  found: boolean;
  sources: SourceCitation[];
}

interface StreamCallbacks {
  signal: AbortSignal;
  token: string;
  onToken: (token: string) => void;
  onSources: (sources: SourceCitation[]) => void;
}

export async function sendChatMessage(
  text: string,
  { signal, token, onToken, onSources }: StreamCallbacks,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/ask`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ question: text }),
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
  try {
    const payload = (await response.json()) as AskResponse;
    if (
      typeof payload.answer !== "string" ||
      !Array.isArray(payload.sources)
    ) {
      throw new Error("Invalid ask response");
    }
    onToken(payload.answer);
    onSources(payload.sources);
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

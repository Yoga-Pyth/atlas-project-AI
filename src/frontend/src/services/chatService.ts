import type { paths } from "../types/api";
import { API_BASE_URL, ApiError, createHttpError } from "./api";

type ChatRequest =
  paths["/chat/stream"]["post"]["requestBody"]["content"]["application/json"];

interface StreamCallbacks {
  signal: AbortSignal;
  token: string;
  onToken: (token: string) => void;
}

export async function sendChatMessage(
  text: string,
  { signal, token, onToken }: StreamCallbacks,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/chat/stream`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify({ text } satisfies ChatRequest),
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
    throw new ApiError("The Atlas service returned an empty stream.", "server");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completed = false;

  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";

      for (const event of events) {
        const lines = event.split("\n");
        const eventType = lines.find((line) => line.startsWith("event:"))
          ?.slice(6)
          .trim();
        const data = lines
          .filter((line) => line.startsWith("data:"))
          .map((line) => line.slice(5).trim())
          .join("\n");

        if (eventType === "token") {
          onToken(JSON.parse(data) as string);
        } else if (eventType === "error") {
          const payload = JSON.parse(data) as { detail?: string };
          throw new ApiError(payload.detail ?? "The response stream failed.", "server");
        } else if (eventType === "done") {
          completed = true;
          break;
        }
      }

      if (completed) {
        await reader.cancel();
        return;
      }
      if (done) {
        break;
      }
    }
  } catch (error) {
    if (signal.aborted || error instanceof ApiError) {
      throw error;
    }
    throw new ApiError(
      "The connection dropped while receiving the response. Any text already received is kept.",
      "network",
    );
  }

  if (!completed && !signal.aborted) {
    throw new ApiError("The response stream ended unexpectedly.", "network");
  }
}

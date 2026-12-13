import axios from "axios";

import { summarizeText } from "./api";

export interface ChatReply {
  content: string;
  severity?: string;
  category?: string;
  entities?: string[];
}

export async function sendChatMessage(text: string): Promise<ChatReply> {
  try {
    const response = await summarizeText(text);
    return {
      content: response.summary,
      severity: response.severity,
      category: response.category,
      entities: response.entities,
    };
  } catch (error) {
    if (axios.isAxiosError<{ detail?: unknown }>(error)) {
      const detail = error.response?.data?.detail;
      if (typeof detail === "string") {
        throw new Error(detail, { cause: error });
      }
    }
    throw error;
  }
}

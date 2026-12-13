
import axios from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  "http://localhost:8000";

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 30000,
});

export interface SummarizeRequest {
  text: string;
}

export interface SummarizeResponse {
  summary: string;
  severity?: string;
  category?: string;
  entities?: string[];
}

export async function summarizeText(
  text: string
): Promise<SummarizeResponse> {
  const response = await api.post<SummarizeResponse>(
    "/summarize",
    { text } satisfies SummarizeRequest
  );
  return response.data;
}

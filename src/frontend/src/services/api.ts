
import createClient from "openapi-fetch";
import type { paths } from "../types/api";

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api";

export const api = createClient<paths>({ baseUrl: API_BASE_URL });

export type HealthResponse =
  paths["/health"]["get"]["responses"][200]["content"]["application/json"];

export class ApiError extends Error {
  constructor(
    message: string,
    readonly kind: "client" | "server" | "network",
    readonly status?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function getHealth(): Promise<HealthResponse> {
  try {
    const { data, response } = await api.GET("/health");
    if (!response.ok || !data) {
      throw createHttpError(response.status, undefined);
    }
    return data;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    throw new ApiError("Unable to reach the Atlas API. Check your connection.", "network");
  }
}

export function createHttpError(status: number, detail: unknown): ApiError {
  const kind = status < 500 ? "client" : "server";
  const message =
    typeof detail === "string"
      ? detail
      : kind === "client"
        ? `The request was rejected (${status}). Check it and try again.`
        : `The Atlas service returned an error (${status}). Try again shortly.`;
  return new ApiError(message, kind, status);
}

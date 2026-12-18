import { API_BASE_URL, ApiError, createHttpError } from "./api";
import.meta.env.VITE_API_BASE_URL

export const AUTH_TOKEN_STORAGE_KEY = "atlas-bearer-token";

export function getStoredBearerToken(): string | null {
  return typeof window === "undefined"
    ? null
    : window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
}

export function storeBearerToken(token: string): void {
  window.sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token);
}

export function clearStoredBearerToken(): void {
  window.sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
}

export async function validateBearerToken(token: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/auth/validate`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch {
    throw new ApiError(
      "Could not connect to Atlas to verify the bearer token.",
      "network",
    );
  }

  if (!response.ok) {
    if (response.status === 401) {
      throw new ApiError("The bearer token is invalid.", "client", 401);
    }

    let detail: unknown;
    try {
      detail = (await response.json())?.detail;
    } catch {
      detail = undefined;
    }
    throw createHttpError(response.status, detail);
  }

  let result: unknown;
  try {
    result = await response.json();
  } catch {
    throw new ApiError("Atlas returned an invalid token validation response.", "server");
  }
  if (
    typeof result !== "object" ||
    result === null ||
    !("authenticated" in result) ||
    result.authenticated !== true
  ) {
    throw new ApiError("Atlas did not confirm the bearer token.", "server");
  }
}

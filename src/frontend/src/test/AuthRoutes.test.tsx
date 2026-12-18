import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

import { AuthProvider } from "../auth/AuthProvider";
import { AppRoutes } from "../App";
import { API_BASE_URL } from "../services/api";

vi.mock("../services/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("../services/api")>(),
  getHealth: vi.fn().mockResolvedValue({
    status: "ok",
    service: "atlas-copilot",
    version: "0.4.0",
  }),
}));

function renderRoutes(initialEntry: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("protected application routes", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ authenticated: true })),
    ));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
  });

  it("redirects unauthenticated users from nested routes to sign in", async () => {
    renderRoutes("/assistant");

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeVisible();
    expect(screen.queryByRole("heading", { name: "AI Assistant" })).toBeNull();
  });

  it("revalidates a saved token before rendering the protected route", async () => {
    sessionStorage.setItem("atlas-bearer-token", "saved-token");
    renderRoutes("/tickets");

    expect(await screen.findByRole("heading", { name: "Tickets" })).toBeVisible();
    expect(fetch).toHaveBeenCalledWith(
      `${API_BASE_URL}/auth/validate`,
      expect.objectContaining({
        method: "POST",
        headers: { Authorization: "Bearer saved-token" },
      }),
    );
  });

  it("validates a bearer token before signing in and returns to the requested route", async () => {
    renderRoutes("/assistant");
    await screen.findByRole("heading", { name: "Sign in" });
    fireEvent.change(screen.getByLabelText("Bearer token"), {
      target: { value: "  valid-token  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));

    await waitFor(() => {
      expect(sessionStorage.getItem("atlas-bearer-token")).toBe("valid-token");
    });
    expect(await screen.findByRole("heading", { name: "AI Assistant" }))
      .toBeVisible();
  });

  it("keeps the user on sign in when the backend rejects the token", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "A valid bearer token is required." }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      }),
    ));
    renderRoutes("/login");
    fireEvent.change(screen.getByLabelText("Bearer token"), {
      target: { value: "wrong-token" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The bearer token is invalid.",
    );
    expect(sessionStorage.getItem("atlas-bearer-token")).toBeNull();
  });

  it("signs out and sends the user back to the public login route", async () => {
    sessionStorage.setItem("atlas-bearer-token", "saved-token");
    renderRoutes("/");
    await screen.findByRole("heading", { name: "Welcome to Atlas Copilot" });
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeVisible();
    expect(sessionStorage.getItem("atlas-bearer-token")).toBeNull();
  });
});

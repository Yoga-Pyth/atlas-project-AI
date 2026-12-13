import axe from "axe-core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

import { ChatPanel } from "../components/chat/ChatPanel";
import LoginPage from "../pages/LoginPage";

vi.mock("../auth/AuthProvider", () => ({
  useAuth: () => ({
    token: "test-token",
    sessionNotice: null,
    signIn: vi.fn(),
    signOut: vi.fn(),
  }),
}));
vi.mock("../services/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("../services/api")>(),
  getHealth: vi.fn().mockResolvedValue({
    status: "ok",
    service: "atlas-copilot",
    version: "0.4.0",
  }),
}));

const textColorPairs = [
  { name: "primary button and user response", foreground: "#ffffff", background: "#2563eb" },
  { name: "body text", foreground: "#374151", background: "#ffffff" },
  { name: "chat status", foreground: "#6b7280", background: "#ffffff" },
  { name: "sidebar status", foreground: "#94a3b8", background: "#0f172a" },
  { name: "sign-in accent", foreground: "#1d4ed8", background: "#ffffff" },
  { name: "header status", foreground: "#475569", background: "#f1f5f9" },
];

function relativeLuminance(hex: string): number {
  const channels = hex.match(/[0-9a-f]{2}/gi)?.map((channel) =>
    Number.parseInt(channel, 16) / 255,
  );
  if (!channels || channels.length !== 3) {
    throw new Error(`Invalid RGB color: ${hex}`);
  }
  const linear = channels.map((channel) =>
    channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4,
  );
  return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
}

function contrastRatio(foreground: string, background: string): number {
  const values = [
    relativeLuminance(foreground),
    relativeLuminance(background),
  ].sort((a, b) => b - a);
  return (values[0] + 0.05) / (values[1] + 0.05);
}

describe("WCAG 2.1 AA accessibility checks", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
  });

  it("audits the sign-in form", async () => {
    const { container } = render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );
    const results = await axe.run(container, {
      runOnly: {
        type: "tag",
        values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
      },
      rules: { "color-contrast": { enabled: false } },
    });

    expect(results.violations).toEqual([]);
  });

  it("audits the live streaming chat region", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const { container } = render(
      <QueryClientProvider client={queryClient}>
        <ChatPanel />
      </QueryClientProvider>,
    );
    const liveRegion = screen.getByRole("log");
    expect(liveRegion).toHaveAttribute("aria-live", "polite");
    expect(liveRegion).toHaveAttribute("aria-relevant", "additions text");

    const results = await axe.run(container, {
      runOnly: {
        type: "tag",
        values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
      },
      rules: { "color-contrast": { enabled: false } },
    });

    expect(results.violations).toEqual([]);
  });

  it.each(textColorPairs)(
    "$name text has at least 4.5:1 contrast",
    ({ foreground, background }) => {
      expect(contrastRatio(foreground, background)).toBeGreaterThanOrEqual(4.5);
    },
  );
});

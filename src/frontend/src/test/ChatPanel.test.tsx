import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ChatPanel } from "../components/chat/ChatPanel";
import { sendChatMessage } from "../services/chatService";
import { getHealth } from "../services/api";

vi.mock("../services/chatService", () => ({
  sendChatMessage: vi.fn(),
}));
vi.mock("../auth/AuthProvider", () => ({
  useAuth: () => ({ token: "test-token" }),
}));
vi.mock("../services/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("../services/api")>(),
  getHealth: vi.fn().mockResolvedValue({ status: "ok", service: "atlas-copilot", version: "0.4.0" }),
}));

const mockedSendChatMessage = vi.mocked(sendChatMessage);
const mockedGetHealth = vi.mocked(getHealth);

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

function renderChatPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ChatPanel />
    </QueryClientProvider>,
  );
}

describe("ChatPanel", () => {
  it("explains invalid input and enables submission when valid", () => {
    renderChatPanel();
    const input = screen.getByRole("textbox", { name: "Chat message" });
    const sendButton = screen.getByRole("button", { name: "Send" });

    expect(sendButton).toBeDisabled();
    fireEvent.change(input, { target: { value: "short" } });
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Enter at least 10 non-whitespace characters.",
    );
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(sendButton).toBeDisabled();

    fireEvent.change(input, { target: { value: "A valid message" } });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(input).toHaveAttribute("aria-invalid", "false");
    expect(sendButton).toBeEnabled();
  });

  it("sends a message and renders the assistant reply", async () => {
    mockedSendChatMessage.mockImplementation(async (_text, { onToken, onSources }) => {
      onToken("Ticket summarized [1].");
      onSources([{
        number: 1,
        id: "doc-1",
        title: "Support Guide",
        source: "data/markdown/support.md",
        record_type: "document",
        chunk_index: 0,
        url: "https://example.test/support",
      }]);
    });
    renderChatPanel();

    const input = screen.getByRole("textbox", { name: "Chat message" });
    fireEvent.change(input, { target: { value: "Analyze this ticket carefully" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByText("Analyze this ticket carefully")).toBeInTheDocument();
    await waitFor(() => expect(mockedSendChatMessage).toHaveBeenCalledWith(
      "Analyze this ticket carefully",
      expect.objectContaining({ signal: expect.any(AbortSignal), onToken: expect.any(Function) }),
    ));
    expect(await screen.findByText(/Ticket summarized/)).toBeInTheDocument();
    expect(screen.getByRole("link", {
      name: "Source 1: Support Guide",
    })).toHaveAttribute("href", "https://example.test/support");
    expect(await screen.findByRole("status")).toHaveTextContent(
      /Response complete · first token \d+ ms/,
    );
    expect(mockedGetHealth).toHaveBeenCalled();
  });

  it("stops an active response and keeps its partial text", async () => {
    mockedSendChatMessage.mockImplementation((_text, { onToken, signal }) =>
      new Promise((_, reject) => {
        onToken("Partial response");
        signal.addEventListener("abort", () => {
          reject(new DOMException("Aborted", "AbortError"));
        });
      }),
    );
    renderChatPanel();
    fireEvent.change(screen.getByRole("textbox", { name: "Chat message" }), {
      target: { value: "Analyze this ticket carefully" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Partial response")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      /Generation stopped · first token \d+ ms/,
    );
    expect(screen.getByText("Partial response")).toBeInTheDocument();
  });
});

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ChatPanel } from "../components/chat/ChatPanel";
import { sendChatMessage } from "../services/chatService";

vi.mock("../services/chatService", () => ({
  sendChatMessage: vi.fn(),
}));

const mockedSendChatMessage = vi.mocked(sendChatMessage);

describe("ChatPanel", () => {
  it("explains invalid input and enables submission when valid", () => {
    render(<ChatPanel />);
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
    mockedSendChatMessage.mockResolvedValue({ content: "Ticket summarized." });
    render(<ChatPanel />);

    const input = screen.getByRole("textbox", { name: "Chat message" });
    fireEvent.change(input, { target: { value: "Analyze this ticket carefully" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByText("Analyze this ticket carefully")).toBeInTheDocument();
    await waitFor(() => expect(mockedSendChatMessage).toHaveBeenCalledWith(
      "Analyze this ticket carefully",
    ));
    expect(await screen.findByText("Ticket summarized.")).toBeInTheDocument();
  });
});

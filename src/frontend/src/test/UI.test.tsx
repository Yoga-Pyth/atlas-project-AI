import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ReactElement } from "react";

import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { ErrorBoundary } from "../components/ui/ErrorBoundary";
import { EmptyState } from "../components/ui/EmptyState";
import { MessageBubble } from "../components/ui/MessageBubble";
import { Modal } from "../components/ui/Modal";
import { Skeleton } from "../components/ui/Skeleton";
import { Toast } from "../components/ui/Toast";

describe("Shared UI Components", () => {
  it("renders Button and handles clicks", () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Continue</Button>);

    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("renders Badge text", () => {
    render(<Badge variant="success">Completed</Badge>);
    expect(screen.getByText("Completed")).toBeInTheDocument();
  });

  it("renders Card title and content", () => {
    render(<Card title="Dashboard">Card Content</Card>);
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
    expect(screen.getByText("Card Content")).toBeInTheDocument();
  });

  it("renders Modal when open", () => {
    render(
      <Modal isOpen={true} title="Test Modal" onClose={vi.fn()}>
        Modal Content
      </Modal>,
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("closes Modal when close button is clicked", () => {
    const onClose = vi.fn();
    render(
      <Modal isOpen={true} title="Test Modal" onClose={onClose}>
        Content
      </Modal>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Close modal" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("renders Toast message", () => {
    render(<Toast message="Saved successfully" onClose={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent("Saved successfully");
  });

  it("renders Skeleton placeholder", () => {
    const { container } = render(<Skeleton />);
    expect(container.firstChild).toHaveClass("animate-pulse");
  });

  it("renders EmptyState", () => {
    render(<EmptyState title="No Data" description="Nothing available" />);
    expect(screen.getByText("No Data")).toBeInTheDocument();
  });

  it("renders assistant MessageBubble", () => {
    render(<MessageBubble sender="assistant" message="Hello from Atlas" />);
    expect(screen.getByText("Hello from Atlas")).toBeInTheDocument();
  });

  it("renders the live agent decision trace", () => {
    render(
      <MessageBubble
        sender="assistant"
        message="The policy allows remote work."
        trace={[{
          step: 1,
          thought: "Search the knowledge base.",
          action: "knowledge_search",
          action_input: "remote work",
          observation: "A relevant policy was found.",
          prompt_tokens: 10,
          completion_tokens: 5,
          total_tokens: 15,
          estimated_cost_usd: 0.001,
        }]}
      />,
    );

    expect(screen.getByText("Agent decision trace (1)")).toBeInTheDocument();
    expect(screen.getByText(/Search the knowledge base/)).toBeInTheDocument();
    expect(screen.getByText(/A relevant policy was found/)).toBeInTheDocument();
  });

  it("renders live graph progress", () => {
    render(
      <MessageBubble
        sender="assistant"
        message="The tool is retrying."
        graphEvents={[{
          node: "execute_tool",
          status: "retrying",
          step: 1,
          detail: "Retrying the failed tool.",
        }]}
      />,
    );

    expect(screen.getByText("Agent progress (1)")).toBeInTheDocument();
    expect(screen.getByText(/Retrying the failed tool/)).toBeInTheDocument();
  });

  it("renders an approval gate with approve and deny actions", () => {
    const approve = vi.fn();
    const deny = vi.fn();
    render(
      <MessageBubble
        sender="assistant"
        message="Approval required."
        approvalRequest={{
          thread_id: "approval-test",
          action: "external_write",
          target: "ticket:1001",
          summary: "Update ticket 1001 status.",
          reason: "The Resolver proposed a consequential write.",
          payload: { target: "ticket:1001" },
        }}
        onApprove={approve}
        onDeny={deny}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    fireEvent.click(screen.getByRole("button", { name: "Deny" }));
    expect(approve).toHaveBeenCalledOnce();
    expect(deny).toHaveBeenCalledOnce();
  });

  it("shows a recoverable fallback when a child throws", () => {
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});

    function BrokenView(): ReactElement {
      throw new Error("render failure");
    }

    try {
      render(
        <ErrorBoundary>
          <BrokenView />
        </ErrorBoundary>,
      );
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Atlas Copilot couldn't load",
      );
      expect(screen.getByRole("button", { name: "Try again" })).toBeEnabled();
    } finally {
      consoleError.mockRestore();
    }
  });
});

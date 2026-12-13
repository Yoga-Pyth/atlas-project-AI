
import { describe, it, expect, vi } from "vitest";

import {
  render,
  screen,
  fireEvent,
} from "@testing-library/react";

import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";
import { Modal } from "../components/ui/Modal";
import { Toast } from "../components/ui/Toast";
import { Skeleton } from "../components/ui/Skeleton";
import { EmptyState } from "../components/ui/EmptyState";
import { MessageBubble } from "../components/ui/MessageBubble";

describe("Shared UI Components", () => {

  it("renders Badge text", () => {
    render(
      <Badge variant="success">Completed</Badge>
    );

    expect(
      screen.getByText("Completed")
    ).toBeInTheDocument();
  });

  it("renders Card title and content", () => {
    render(
      <Card title="Dashboard">
        Card Content
      </Card>
    );

    expect(
      screen.getByText("Dashboard")
    ).toBeInTheDocument();

    expect(
      screen.getByText("Card Content")
    ).toBeInTheDocument();
  });

  it("renders Modal when open", () => {
    render(
      <Modal
        isOpen={true}
        title="Test Modal"
        onClose={vi.fn()}
      >
        Modal Content
      </Modal>
    );

    expect(
      screen.getByRole("dialog")
    ).toBeInTheDocument();
  });

  it("closes Modal when close button is clicked", () => {
    const onClose = vi.fn();

    render(
      <Modal
        isOpen={true}
        title="Test Modal"
        onClose={onClose}
      >
        Content
      </Modal>
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Close modal",
      })
    );

    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("renders Toast message", () => {
    render(
      <Toast
        message="Saved successfully"
        onClose={vi.fn()}
      />
    );

    expect(
      screen.getByRole("status")
    ).toHaveTextContent("Saved successfully");
  });

  it("renders Skeleton placeholder", () => {
    const { container } = render(
      <Skeleton />
    );

    expect(
      container.firstChild
    ).toHaveClass("animate-pulse");
  });

  it("renders EmptyState", () => {
    render(
      <EmptyState
        title="No Data"
        description="Nothing available"
      />
    );

    expect(
      screen.getByText("No Data")
    ).toBeInTheDocument();
  });

  it("renders assistant MessageBubble", () => {
    render(
      <MessageBubble
        sender="assistant"
        message="Hello from Atlas"
      />
    );

    expect(
      screen.getByText("Hello from Atlas")
    ).toBeInTheDocument();
  });

});

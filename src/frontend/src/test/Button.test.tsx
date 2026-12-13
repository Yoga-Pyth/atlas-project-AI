
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Button } from "../components/ui/Button";

describe("Button Component", () => {

  it("renders button text correctly", () => {
    render(
      <Button>Click Me</Button>
    );

    expect(
      screen.getByRole("button", {
        name: "Click Me",
      })
    ).toBeInTheDocument();
  });

  it("calls onClick when clicked", () => {
    const handleClick = vi.fn();

    render(
      <Button onClick={handleClick}>
        Submit
      </Button>
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Submit",
      })
    );

    expect(handleClick).toHaveBeenCalledTimes(1);
  });

  it("disables button when disabled", () => {
    render(
      <Button disabled>
        Disabled Button
      </Button>
    );

    expect(
      screen.getByRole("button")
    ).toBeDisabled();
  });

  it("shows loading text", () => {
    render(
      <Button loading>
        Submit
      </Button>
    );

    expect(
      screen.getByText("Loading...")
    ).toBeInTheDocument();
  });

});

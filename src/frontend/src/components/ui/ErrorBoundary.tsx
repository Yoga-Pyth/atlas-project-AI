import { Component, type ReactNode } from "react";

import { Button } from "./Button";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  error: Error | null;
}

export class ErrorBoundary extends Component<
  ErrorBoundaryProps,
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <section
          className="mx-auto max-w-xl p-8 text-center"
          role="alert"
        >
          <h1 className="text-xl font-semibold text-gray-900">
            Atlas Copilot couldn&apos;t load
          </h1>
          <p className="mt-2 text-sm text-gray-600">
            An unexpected error interrupted this view.
          </p>
          <Button
            className="mt-5"
            onClick={() => this.setState({ error: null })}
          >
            Try again
          </Button>
        </section>
      );
    }

    return this.props.children;
  }
}
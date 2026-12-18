"use client";

import { Component, type ErrorInfo, type ReactNode } from "react";

import { Button } from "@/shared/components/Button";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
    message: "",
  };

  public static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      message: error.message || "An unexpected rendering error occurred.",
    };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("RE:Flow ErrorBoundary caught error:", error, errorInfo);
  }

  public render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="m-6 rounded-md border border-status-danger-border bg-status-danger-bg p-6 text-status-danger"
        >
          <h2 className="text-sm font-semibold tracking-tight">
            Application Rendering Error
          </h2>
          <p className="mt-2 text-xs leading-relaxed">{this.state.message}</p>
          <Button
            variant="primary"
            size="sm"
            onClick={() => this.setState({ hasError: false, message: "" })}
            className="mt-4"
          >
            Recover View
          </Button>
        </div>
      );
    }

    return this.props.children;
  }
}

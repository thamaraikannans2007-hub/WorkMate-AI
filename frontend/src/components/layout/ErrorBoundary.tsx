import { CircleAlert, RotateCcw } from "lucide-react";
import { Component, type ErrorInfo, type ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  failed: boolean;
}

/**
 * Stops a rendering error in one page from leaving the whole workspace blank.
 * The fallback offers a reload instead of an endless loading state.
 */
export class ErrorBoundary extends Component<
  ErrorBoundaryProps,
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { failed: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // Component stack only; never log user-entered text here.
    console.error("WorkMate UI error", error.name, info.componentStack);
  }

  private reload = (): void => {
    this.setState({ failed: false });
    window.location.reload();
  };

  render(): ReactNode {
    if (!this.state.failed) return this.props.children;

    return (
      <div className="grid min-h-screen place-items-center bg-canvas px-4">
        <div
          className="w-full max-w-md rounded-2xl border border-line bg-white p-6 text-center shadow-soft"
          role="alert"
        >
          <span className="mx-auto grid size-12 place-items-center rounded-2xl bg-rose-50 text-rose-700">
            <CircleAlert size={22} />
          </span>
          <h1 className="mt-4 text-lg font-semibold text-ink">
            This page could not be displayed
          </h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            The interface hit an unexpected error. Your conversation is stored by
            the backend, so reloading should restore it.
          </p>
          <button
            className="mt-5 inline-flex min-h-11 items-center gap-2 rounded-lg bg-brand-700 px-4 text-sm font-semibold text-white hover:bg-brand-800"
            onClick={this.reload}
            type="button"
          >
            <RotateCcw size={16} /> Reload the app
          </button>
        </div>
      </div>
    );
  }
}

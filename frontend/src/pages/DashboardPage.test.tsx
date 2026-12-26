import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderPage } from "../test/renderPage";
import { DashboardPage } from "./DashboardPage";
import { getHealth } from "../services/systemService";

vi.mock("../services/systemService", () => ({ getHealth: vi.fn() }));

describe("DashboardPage", () => {
  beforeEach(() => vi.resetAllMocks());

  it("renders the real health result and leaves unsupported employee statistics unavailable", async () => {
    vi.mocked(getHealth).mockResolvedValue({ status: "healthy", application: "WorkMate AI" });

    renderPage(<DashboardPage />);

    expect(screen.getByText("Employee summary is not available")).toBeInTheDocument();
    expect(await screen.findByText("API responding")).toBeInTheDocument();
    expect(screen.getByText("Available leave")).toBeInTheDocument();
    expect(screen.getAllByText("Not available")).toHaveLength(4);
  });

  it("shows an API error state", async () => {
    vi.mocked(getHealth).mockRejectedValue(new Error("offline"));

    renderPage(<DashboardPage />);

    expect(await screen.findByText("API unavailable")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("The request could not be completed");
  });

  it("shows a loading state while the health request is pending", () => {
    vi.mocked(getHealth).mockReturnValue(new Promise(() => undefined));

    renderPage(<DashboardPage />);

    expect(screen.getByText("Checking API")).toBeInTheDocument();
  });
});

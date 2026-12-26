import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderPage } from "../test/renderPage";
import { searchPolicies } from "../services/policyService";
import { PolicyPage } from "./PolicyPage";

vi.mock("../services/policyService", () => ({ searchPolicies: vi.fn() }));

describe("PolicyPage", () => {
  beforeEach(() => vi.resetAllMocks());

  it("submits a policy search and renders returned source names and page numbers", async () => {
    const user = userEvent.setup();
    vi.mocked(searchPolicies).mockResolvedValue({
      question: "annual leave",
      message: "Relevant policy information retrieved.",
      results: [
        {
          filename: "hr_leave_policy.txt",
          category: "HR",
          page_number: 2,
          chunk_text: "Submit annual leave requests through the HR portal.",
          similarity_score: 0.76,
        },
      ],
    });
    renderPage(<PolicyPage />);

    await user.type(screen.getByRole("textbox", { name: /what policy information/i }), "annual leave");
    await user.click(screen.getByRole("button", { name: "Search policies" }));

    expect(await screen.findByText("hr_leave_policy.txt")).toBeInTheDocument();
    expect(screen.getByText("Page 2")).toBeInTheDocument();
    expect(searchPolicies).toHaveBeenCalledWith("annual leave");
  });

  it("shows the backend no-results response", async () => {
    const user = userEvent.setup();
    vi.mocked(searchPolicies).mockResolvedValue({
      question: "relocation",
      message: "No relevant policy information was found.",
      results: [],
    });
    renderPage(<PolicyPage />);

    await user.type(screen.getByRole("textbox", { name: /what policy information/i }), "relocation");
    await user.click(screen.getByRole("button", { name: "Search policies" }));

    expect(await screen.findByText("No policy passages were returned")).toBeInTheDocument();
  });
});

import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderPage } from "../test/renderPage";
import { createConversation } from "../services/chatService";
import { cancelTicket, confirmTicket, requestTicketPreview } from "../services/ticketService";
import { TicketsPage } from "./TicketsPage";

vi.mock("../services/chatService", () => ({
  clearConversation: vi.fn(),
  createConversation: vi.fn(),
  getConversationHistory: vi.fn(),
  sendChatMessage: vi.fn(),
}));
vi.mock("../services/ticketService", () => ({
  cancelTicket: vi.fn(),
  confirmTicket: vi.fn(),
  requestTicketPreview: vi.fn(),
}));

const previewResponse = {
  answer: "Please review this support ticket.",
  sources: [],
  tools_used: [],
  status: "success" as const,
  conversation_id: "ticket-thread123",
  ticket_preview: {
    category: "IT" as const,
    description: "Laptop cannot start.",
    priority: "High" as const,
  },
  ticket: null,
};

describe("TicketsPage", () => {
  beforeEach(() => vi.resetAllMocks());

  async function openPreview(user: ReturnType<typeof userEvent.setup>): Promise<void> {
    vi.mocked(createConversation).mockResolvedValue("ticket-thread123");
    vi.mocked(requestTicketPreview).mockResolvedValue(previewResponse);
    await user.selectOptions(screen.getByLabelText("Category"), "IT");
    await user.type(screen.getByLabelText(/Description/), "Laptop cannot start.");
    await user.selectOptions(screen.getByLabelText("Priority"), "High");
    await user.click(screen.getByRole("button", { name: "Review ticket" }));
    expect(await screen.findByText("Review before submitting")).toBeInTheDocument();
  }

  it("shows a backend preview and creates only after explicit confirmation", async () => {
    const user = userEvent.setup();
    vi.mocked(confirmTicket).mockResolvedValue({
      ...previewResponse,
      answer: "Ticket created.",
      ticket_preview: null,
      ticket: {
        created: true,
        ticket_id: 108,
        display_id: "TKT-0108",
        category: "IT",
        description: "Laptop cannot start.",
        priority: "High",
        status: "Open",
        created_at: "2026-12-25T11:00:00Z",
        error: null,
        message: "Ticket created.",
      },
    });
    renderPage(<TicketsPage />);
    await openPreview(user);

    expect(confirmTicket).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Confirm and create ticket" }));

    expect(await screen.findByText("TKT-0108")).toBeInTheDocument();
    expect(confirmTicket).toHaveBeenCalledWith("ticket-thread123");
  });

  it("cancels the preview without submitting a ticket", async () => {
    const user = userEvent.setup();
    vi.mocked(cancelTicket).mockResolvedValue({
      ...previewResponse,
      answer: "Ticket creation was cancelled.",
      ticket_preview: null,
    });
    renderPage(<TicketsPage />);
    await openPreview(user);

    await user.click(screen.getByRole("button", { name: "Cancel request" }));

    expect(cancelTicket).toHaveBeenCalledWith("ticket-thread123");
    expect(confirmTicket).not.toHaveBeenCalled();
    expect(await screen.findByRole("button", { name: "Review ticket" })).toBeInTheDocument();
  });
});

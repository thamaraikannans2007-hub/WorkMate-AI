import type {
  ChatResponse,
  SupportCategory,
  TicketPriority,
} from "../types/api";
import { sendChatMessage } from "./chatService";

export interface TicketDraftRequest {
  category: SupportCategory;
  description: string;
  priority: TicketPriority;
  conversationId: string;
}

export function requestTicketPreview(
  draft: TicketDraftRequest,
): Promise<ChatResponse> {
  const priorityNote =
    draft.priority === "High"
      ? " This is urgent."
      : draft.priority === "Low"
        ? " Low priority."
        : "";
  const message = `Create an ${draft.category} support ticket: ${draft.description.trim()}${priorityNote}`;
  return sendChatMessage(message, draft.conversationId);
}

export function confirmTicket(conversationId: string): Promise<ChatResponse> {
  return sendChatMessage("yes, create it", conversationId);
}

export function cancelTicket(conversationId: string): Promise<ChatResponse> {
  return sendChatMessage("cancel", conversationId);
}

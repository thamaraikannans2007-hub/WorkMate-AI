import axios from "axios";
import type {
  ChatResponse,
  ConversationCreated,
  ConversationHistory,
} from "../types/api";
import { api } from "./api";

function isChatResponse(value: unknown): value is ChatResponse {
  if (!value || typeof value !== "object") return false;
  const response = value as Partial<ChatResponse>;
  return (
    typeof response.answer === "string" &&
    Array.isArray(response.sources) &&
    Array.isArray(response.tools_used) &&
    ["success", "rejected", "error"].includes(response.status ?? "")
  );
}

export async function sendChatMessage(
  message: string,
  conversationId?: string | null,
): Promise<ChatResponse> {
  try {
    const response = await api.post<ChatResponse>("/api/chat", {
      message,
      ...(conversationId ? { conversation_id: conversationId } : {}),
    });
    return response.data;
  } catch (error) {
    if (
      axios.isAxiosError(error) &&
      error.response?.status === 422 &&
      isChatResponse(error.response.data)
    ) {
      return error.response.data;
    }
    throw error;
  }
}

export async function createConversation(): Promise<string> {
  const response = await api.post<ConversationCreated>("/api/conversations");
  return response.data.conversation_id;
}

export async function getConversationHistory(
  conversationId: string,
): Promise<ConversationHistory> {
  const response = await api.get<ConversationHistory>(
    `/api/conversations/${encodeURIComponent(conversationId)}`,
  );
  return response.data;
}

export async function clearConversation(conversationId: string): Promise<void> {
  await api.delete(`/api/conversations/${encodeURIComponent(conversationId)}`);
}

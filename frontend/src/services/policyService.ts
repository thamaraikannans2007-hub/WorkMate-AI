import type { PolicySearchResponse } from "../types/api";
import { api } from "./api";

export async function searchPolicies(
  question: string,
): Promise<PolicySearchResponse> {
  const response = await api.post<PolicySearchResponse>("/api/rag/search", {
    question,
  });
  return response.data;
}

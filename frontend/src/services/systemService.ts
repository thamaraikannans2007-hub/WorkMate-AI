import type { HealthResponse } from "../types/api";
import { getWithRetry } from "./api";

/**
 * The health check is a read-only request, so it is safe to retry with bounded
 * backoff when the API is starting up or briefly unavailable.
 */
export async function getHealth(): Promise<HealthResponse> {
  return getWithRetry<HealthResponse>("/health");
}

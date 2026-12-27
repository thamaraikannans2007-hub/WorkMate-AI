import axios from "axios";

const configuredBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim();

const DEFAULT_REQUEST_TIMEOUT_MS = 120_000;
const DEFAULT_VOICE_TIMEOUT_MS = 180_000;
const RETRY_ATTEMPTS = 2;
const RETRY_BASE_DELAY_MS = 400;

function readTimeoutMs(value: string | undefined, fallback: number): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

// Voice requests run local speech models on the backend and take longer than a
// text turn, so they use their own timeout. Both values are optional public
// build settings; no backend secret belongs in a VITE_ variable.
export const apiTimeouts = {
  request: readTimeoutMs(
    import.meta.env.VITE_API_TIMEOUT_MS,
    DEFAULT_REQUEST_TIMEOUT_MS,
  ),
  voice: readTimeoutMs(
    import.meta.env.VITE_VOICE_TIMEOUT_MS,
    DEFAULT_VOICE_TIMEOUT_MS,
  ),
};

export const api = axios.create({
  baseURL: configuredBaseUrl || "http://localhost:8002",
  timeout: apiTimeouts.request,
  withCredentials: false,
  headers: { Accept: "application/json" },
});

function isTransientFailure(error: unknown): boolean {
  if (!axios.isAxiosError(error)) return false;
  // No response means a network error, a timeout, or the API being down.
  if (!error.response) return true;
  return error.response.status >= 500;
}

/**
 * Retry a read-only GET with limited exponential backoff.
 *
 * Only idempotent reads use this helper. POST calls such as chat and ticket
 * creation are never retried here, because replaying them could create
 * duplicate tickets or duplicate LLM work.
 */
export async function getWithRetry<T>(url: string): Promise<T> {
  let lastError: unknown;
  for (let attempt = 0; attempt < RETRY_ATTEMPTS; attempt += 1) {
    try {
      const response = await api.get<T>(url);
      return response.data;
    } catch (error) {
      lastError = error;
      if (!isTransientFailure(error) || attempt === RETRY_ATTEMPTS - 1) break;
      await new Promise((resolve) => {
        setTimeout(resolve, RETRY_BASE_DELAY_MS * 2 ** attempt);
      });
    }
  }
  throw lastError;
}

export function getApiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail: unknown = error.response?.data?.detail;
    if (typeof detail === "string" && detail.trim()) return detail;
    if (error.code === "ECONNABORTED") {
      return "The request took too long. Please try again.";
    }
    if (!error.response) {
      return "The WorkMate API is unavailable. Check that the backend is running.";
    }
  }
  return "The request could not be completed. Please try again.";
}

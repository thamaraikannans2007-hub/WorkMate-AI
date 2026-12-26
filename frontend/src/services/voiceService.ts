import type { VoiceChatResponse } from "../types/api";
import { api, apiTimeouts } from "./api";

function recordingFilename(type: string): string {
  if (type.includes("ogg")) return "recording.ogg";
  if (type.includes("mp4")) return "recording.mp4";
  if (type.includes("mpeg")) return "recording.mp3";
  if (type.includes("wav")) return "recording.wav";
  return "recording.webm";
}

export async function sendVoiceRecording(
  recording: Blob,
  conversationId?: string | null,
): Promise<VoiceChatResponse> {
  const form = new FormData();
  form.append("audio", recording, recordingFilename(recording.type));
  if (conversationId) form.append("conversation_id", conversationId);

  const response = await api.post<VoiceChatResponse>(
    "/api/voice/chat",
    form,
    { timeout: apiTimeouts.voice },
  );
  const data = response.data;
  return {
    ...data,
    audio_url: data.audio_url
      ? new URL(data.audio_url, api.defaults.baseURL || window.location.origin).toString()
      : null,
  };
}

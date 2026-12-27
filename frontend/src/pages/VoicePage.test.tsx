import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderPage } from "../test/renderPage";
import { sendVoiceRecording } from "../services/voiceService";
import { VoicePage } from "./VoicePage";

vi.mock("../services/voiceService", () => ({ sendVoiceRecording: vi.fn() }));

class MockMediaRecorder {
  static isTypeSupported(): boolean { return true; }
  state: RecordingState = "inactive";
  mimeType: string;
  ondataavailable: ((event: BlobEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  onstop: (() => void) | null = null;

  constructor(_stream: MediaStream, options?: MediaRecorderOptions) {
    this.mimeType = options?.mimeType ?? "audio/webm";
  }

  start(): void {
    this.state = "recording";
  }

  stop(): void {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["audio"], { type: this.mimeType }) } as BlobEvent);
    this.onstop?.();
  }
}

const originalMediaDevices = Object.getOwnPropertyDescriptor(navigator, "mediaDevices");

describe("VoicePage", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.stubGlobal("MediaRecorder", MockMediaRecorder);
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop: vi.fn() }] }) },
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    if (originalMediaDevices) {
      Object.defineProperty(navigator, "mediaDevices", originalMediaDevices);
    } else {
      Reflect.deleteProperty(navigator, "mediaDevices");
    }
  });

  it("records, uploads through the voice service, and displays transcript and audio playback", async () => {
    const user = userEvent.setup();
    vi.mocked(sendVoiceRecording).mockResolvedValue({
      status: "success",
      transcript: "How do I request leave?",
      answer: "Check the leave policy.",
      language: "en",
      audio_url: "http://localhost:8002/api/voice/audio/abc",
      sources: [],
      tools_used: [],
      conversation_id: "voice-thread123",
      ticket_preview: null,
      ticket: null,
    });
    renderPage(<VoicePage />);

    await user.click(screen.getByRole("button", { name: "Start recording" }));
    expect(screen.getByText("Recording is active")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Stop and send" }));

    expect(await screen.findByText("How do I request leave?")).toBeInTheDocument();
    expect(screen.getByText("Check the leave policy.")).toBeInTheDocument();
    expect(screen.getByLabelText("Assistant audio response")).toHaveAttribute(
      "src",
      "http://localhost:8002/api/voice/audio/abc",
    );
    await waitFor(() => expect(sendVoiceRecording).toHaveBeenCalledTimes(1));
    expect(vi.mocked(sendVoiceRecording).mock.calls[0][0]).toBeInstanceOf(Blob);
  });

  it("reports a denied microphone permission", async () => {
    const user = userEvent.setup();
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia: vi.fn().mockRejectedValue(new DOMException("Denied", "NotAllowedError")) },
    });
    renderPage(<VoicePage />);

    await user.click(screen.getByRole("button", { name: "Start recording" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Microphone permission was denied");
  });
});

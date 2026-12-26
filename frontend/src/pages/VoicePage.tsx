import { CircleAlert, Mic, MicOff, Radio, ShieldCheck, Volume2 } from "lucide-react";
import { useRef, useState, type ReactElement } from "react";
import { CapabilityNotice } from "../components/ui/CapabilityNotice";
import { PageHeader } from "../components/ui/PageHeader";
import { SourceList } from "../components/ui/SourceList";
import { useConversation } from "../context/ConversationContext";
import { getApiErrorMessage } from "../services/api";
import { sendVoiceRecording } from "../services/voiceService";
import type { VoiceChatResponse } from "../types/api";

const SUPPORTED_AUDIO_MIME_TYPES = new Set([
  "audio/wav",
  "audio/x-wav",
  "audio/webm",
  "video/webm",
  "audio/ogg",
  "audio/mp4",
  "audio/mpeg",
]);

export function VoicePage(): ReactElement {
  const { conversationId, setConversationId } = useConversation();
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const [recording, setRecording] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [response, setResponse] = useState<VoiceChatResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function startRecording(): Promise<void> {
    setError(null);
    setResponse(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("This browser does not support microphone recording.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const supportedMime = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/ogg;codecs=opus",
        "audio/mp4",
      ].find((mime) => MediaRecorder.isTypeSupported(mime));
      const recorder = supportedMime
        ? new MediaRecorder(stream, { mimeType: supportedMime })
        : new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (event: BlobEvent) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onerror = () => {
        setError("The recording could not be completed. Please try again.");
        setRecording(false);
        stopTracks();
      };
      recorder.onstop = () => {
        stopTracks();
        const blob = new Blob(chunksRef.current, {
          type: recorder.mimeType || supportedMime || "audio/webm",
        });
        if (blob.size === 0) {
          setError("The recording was empty. Please record a question and try again.");
          return;
        }
        const contentType = blob.type.split(";", 1)[0].trim().toLowerCase();
        if (!SUPPORTED_AUDIO_MIME_TYPES.has(contentType)) {
          setError("This browser returned an unsupported recording format. Try another browser or device.");
          return;
        }
        void uploadRecording(blob);
      };
      recorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch (reason) {
      setError(
        reason instanceof DOMException && reason.name === "NotAllowedError"
          ? "Microphone permission was denied. Allow microphone access in your browser settings and try again."
          : "The microphone could not be opened. Check your device and browser permissions.",
      );
      stopTracks();
    }
  }

  function stopTracks(): void {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }

  function stopRecording(): void {
    if (recorderRef.current?.state === "recording") {
      setRecording(false);
      recorderRef.current.stop();
    }
  }

  async function uploadRecording(blob: Blob): Promise<void> {
    setProcessing(true);
    setError(null);
    try {
      const result = await sendVoiceRecording(blob, conversationId);
      if (result.conversation_id) setConversationId(result.conversation_id);
      setResponse(result);
    } catch (reason) {
      setError(getApiErrorMessage(reason));
    } finally {
      setProcessing(false);
    }
  }

  return (
    <>
      <PageHeader
        description="Record a question and send it to the existing local voice endpoint. Transcription and speech generation stay in the backend."
        title="Voice assistant"
      />
      <CapabilityNotice title="Voice processing uses the backend guardrails">
        Audio is uploaded only to the configured WorkMate API. The backend handles speech recognition, question checks, the agent, redaction, and speech generation. The agent may still use the configured remote Groq service; this experience is not fully offline.
      </CapabilityNotice>

      <section className="mx-auto mt-5 max-w-3xl rounded-2xl border border-line bg-white p-5 shadow-soft sm:p-8">
        <div className="flex flex-col items-center text-center">
          <span className={`grid size-20 place-items-center rounded-full border ${recording ? "border-rose-200 bg-rose-50 text-rose-700" : "border-brand-100 bg-brand-50 text-brand-700"}`}>
            {recording ? <Radio size={30} /> : <Mic size={29} />}
          </span>
          <h3 className="mt-4 text-lg font-semibold text-ink">
            {recording ? "Recording your question" : processing ? "WorkMate is processing audio" : "Ask WorkMate by voice"}
          </h3>
          <p className="mt-1 max-w-md text-sm leading-6 text-muted">
            {recording
              ? "Speak clearly, then stop the recording to send it to the backend."
              : "Use a supported microphone recording. Your browser will ask for microphone permission."}
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-2">
            {!recording ? (
              <button
                className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-brand-700 px-5 text-sm font-semibold text-white hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-60"
                disabled={processing}
                onClick={() => void startRecording()}
                type="button"
              >
                <Mic size={17} /> Start recording
              </button>
            ) : (
              <button className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-rose-700 px-5 text-sm font-semibold text-white hover:bg-rose-800" onClick={stopRecording} type="button">
                <MicOff size={17} /> Stop and send
              </button>
            )}
            {processing && <span className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-slate-100 px-4 text-sm text-slate-600"><span className="loading-dots" aria-hidden="true" /> Processing audio</span>}
          </div>
          {recording && <p aria-live="polite" className="mt-3 text-xs font-medium text-rose-700">Recording is active</p>}
        </div>

        {error && <p className="mt-5 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800" role="alert"><CircleAlert className="mt-0.5 shrink-0" size={16} />{error}</p>}

        {response && (
          <div aria-live="polite" className="mt-7 space-y-4 border-t border-line pt-6">
            <section>
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Transcript{response.language ? ` · ${response.language}` : ""}</p>
              <p className="mt-2 rounded-xl bg-slate-50 p-4 text-sm leading-6 text-slate-700">{response.transcript || "No transcript was returned."}</p>
            </section>
            <section>
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-brand-700"><Volume2 size={14} /> WorkMate response</div>
              <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-800">{response.answer}</p>
              {response.tools_used.length > 0 && <p className="mt-2 text-xs text-muted">Tools: {response.tools_used.join(", ")}</p>}
              <SourceList sources={response.sources} />
            </section>
            {response.audio_url && (
              <section className="rounded-xl border border-line bg-slate-50 p-4">
                <p className="mb-2 text-xs font-semibold text-slate-600">Spoken response</p>
                <audio aria-label="Assistant audio response" className="w-full" controls preload="none" src={response.audio_url} />
              </section>
            )}
            {response.status === "rejected" && <p className="text-xs font-medium text-amber-800"><ShieldCheck className="mr-1 inline" size={13} />The backend guardrails rejected this request.</p>}
          </div>
        )}
      </section>
    </>
  );
}

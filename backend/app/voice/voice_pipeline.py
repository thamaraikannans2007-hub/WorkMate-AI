from dataclasses import dataclass

from starlette.concurrency import run_in_threadpool

from app.agent.graph import run_conversation
from app.agent.schemas import ChatRequest
from app.agent.ticket_responses import ticket_response_fields
from app.config import settings
from app.guardrails.input_guardrail import process_question
from app.guardrails.output_guardrail import process_response
from app.memory.service import is_contextual_followup
from app.voice import stt, tts
from app.voice.audio_validation import validate_audio_upload
from app.voice.schemas import VoiceChatResponse


@dataclass(frozen=True)
class VoicePipelineResult:
    response: VoiceChatResponse
    audio_bytes: bytes


async def process_voice_audio(
    audio_bytes: bytes,
    content_type: str | None,
    conversation_id: str | None,
) -> VoicePipelineResult:
    validated = validate_audio_upload(
        audio_bytes,
        content_type,
        max_size_bytes=settings.voice_max_audio_size_mb * 1024 * 1024,
    )
    transcription = await run_in_threadpool(stt.transcribe_audio, validated.data)
    safe_transcript = process_response(transcription.text)

    decision = process_question(transcription.text)
    contextual_followup = bool(
        not decision.allowed
        and decision.reason == "out_of_scope"
        and conversation_id
        and is_contextual_followup(transcription.text)
    )
    if decision.allowed:
        decision = process_question(safe_transcript)

    accepted_question = (
        decision.question
        if decision.allowed and decision.question is not None
        else safe_transcript if contextual_followup else None
    )
    sources = []
    tools_used: list[str] = []
    response_conversation_id = conversation_id
    ticket_preview = None
    ticket = None
    if accepted_question is not None:
        request = ChatRequest(message=accepted_question, conversation_id=conversation_id)
        state = await run_conversation(request)
        response_conversation_id = state.get("conversation_id", conversation_id)
        answer = process_response(
            state.get("final_answer", "I couldn't safely complete that request.")
        )
        sources = process_response(state.get("sources", []))
        tools_used = state.get("tools_used", [])
        ticket_fields = ticket_response_fields(state)
        ticket_preview = ticket_fields["ticket_preview"]
        ticket = ticket_fields["ticket"]
        status = "error" if state.get("error") or state.get("tool_errors") else "success"
        if not state.get("input_allowed", False):
            status = "rejected"
    else:
        answer = process_response(
            decision.message or "Please enter a valid HR or IT support question."
        )
        status = "rejected"

    audio = await run_in_threadpool(tts.synthesize_wav, answer)
    response = VoiceChatResponse(
        status=status,
        transcript=safe_transcript,
        answer=answer,
        language=transcription.language,
        tools_used=tools_used,
        sources=sources,
        conversation_id=response_conversation_id,
        ticket_preview=ticket_preview,
        ticket=ticket,
    )
    return VoicePipelineResult(response=response, audio_bytes=audio)

import { Bot, CircleAlert, MessageCircle, Plus, Send, ShieldCheck, UserRound } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactElement } from "react";
import { useConversation } from "../context/ConversationContext";
import { clearConversation, getConversationHistory, sendChatMessage } from "../services/chatService";
import { getApiErrorMessage } from "../services/api";
import type { ChatResponse, ConversationMessage } from "../types/api";
import { PageHeader } from "../components/ui/PageHeader";
import { SourceList } from "../components/ui/SourceList";
import { TicketPreviewPanel } from "../components/chat/TicketPreviewPanel";

interface ChatTurn extends ConversationMessage {
  id: string;
  response?: ChatResponse;
  ticketActionDone?: boolean;
}

const suggestions = [
  "How do I request annual leave?",
  "What should I do if I cannot access my company account?",
  "Show the policy sources for sick leave.",
];

function makeId(): string {
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function toolLabel(name: string): string {
  const labels: Record<string, string> = {
    search_policy_documents: "Policy search",
    get_employee_details: "Employee lookup",
    get_leave_balance: "Leave lookup",
    get_employee_tickets: "Ticket lookup",
    get_ticket_details: "Ticket details",
    create_ticket: "Ticket creation",
  };
  return labels[name] ?? name;
}

export function ChatPage(): ReactElement {
  const { conversationId, setConversationId } = useConversation();
  const bootConversationId = useRef(conversationId);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [historyLoading, setHistoryLoading] = useState(Boolean(bootConversationId.current));
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const savedId = bootConversationId.current;
    if (!savedId) return;
    let active = true;
    getConversationHistory(savedId)
      .then((history) => {
        if (active) {
          setTurns(history.messages.map((message) => ({ ...message, id: makeId() })));
        }
      })
      .catch((reason: unknown) => {
        if (active) setError(getApiErrorMessage(reason));
      })
      .finally(() => {
        if (active) setHistoryLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function sendMessage(
    message: string,
    conversationOverride?: string | null,
  ): Promise<void> {
    const cleanMessage = message.trim();
    if (!cleanMessage || busy) return;
    const activeConversationId = conversationOverride ?? conversationId;
    setBusy(true);
    setError(null);
    setTurns((current) => [
      ...current.map((turn) =>
        conversationOverride && turn.response?.ticket_preview
          ? { ...turn, ticketActionDone: true }
          : turn,
      ),
      { id: makeId(), role: "user", content: cleanMessage },
    ]);
    setDraft("");
    try {
      const response = await sendChatMessage(cleanMessage, activeConversationId);
      if (response.conversation_id) setConversationId(response.conversation_id);
      setTurns((current) => [
        ...current,
        {
          id: makeId(),
          role: "assistant",
          content: response.answer,
          response,
        },
      ]);
    } catch (reason) {
      setError(getApiErrorMessage(reason));
    } finally {
      setBusy(false);
      inputRef.current?.focus();
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    void sendMessage(draft);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>): void {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void sendMessage(draft);
    }
  }

  async function handleNewConversation(): Promise<void> {
    if (busy) return;
    if (conversationId) {
      try {
        await clearConversation(conversationId);
      } catch (reason) {
        setError(getApiErrorMessage(reason));
        return;
      }
    }
    setConversationId(null);
    setTurns([]);
    setDraft("");
    setError(null);
    bootConversationId.current = null;
    inputRef.current?.focus();
  }

  return (
    <>
      <PageHeader
        action={
          <button
            className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-line bg-white px-3.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            disabled={busy}
            onClick={() => void handleNewConversation()}
            type="button"
          >
            <Plus size={16} /> New conversation
          </button>
        }
        description="Ask HR and IT questions. Answers and sources come from the configured backend."
        title="AI assistant"
      />

      <section className="flex min-h-[min(70vh,760px)] flex-col overflow-hidden rounded-2xl border border-line bg-white shadow-soft">
        <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3.5 sm:px-5">
          <div className="flex items-center gap-2.5">
            <span className="grid size-9 place-items-center rounded-xl bg-brand-50 text-brand-700"><Bot size={19} /></span>
            <div>
              <p className="text-sm font-semibold text-ink">WorkMate assistant</p>
              <p className="text-[11px] text-muted">HR and IT support · demo workspace</p>
            </div>
          </div>
          <span className="hidden items-center gap-1.5 rounded-full bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-500 sm:inline-flex">
            <ShieldCheck size={13} /> Guardrails enabled
          </span>
        </div>

        <div aria-live="polite" className="flex-1 space-y-5 overflow-y-auto bg-slate-50/55 p-4 sm:p-6">
          {historyLoading && <p className="text-center text-sm text-muted">Loading conversation…</p>}
          {!historyLoading && turns.length === 0 && (
            <div className="mx-auto flex max-w-xl flex-col items-center py-10 text-center sm:py-16">
              <span className="grid size-14 place-items-center rounded-2xl border border-brand-100 bg-brand-50 text-brand-700"><MessageCircle size={25} /></span>
              <h3 className="mt-4 text-lg font-semibold text-ink">How can I help?</h3>
              <p className="mt-1 max-w-sm text-sm leading-6 text-muted">Ask about a company policy or an HR and IT support topic. The backend returns any sources it used.</p>
              <div className="mt-5 flex flex-wrap justify-center gap-2">
                {suggestions.map((suggestion) => (
                  <button className="rounded-full border border-line bg-white px-3 py-2 text-xs text-slate-600 hover:border-brand-200 hover:text-brand-800" key={suggestion} onClick={() => void sendMessage(suggestion)} type="button">
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          )}
          {turns.map((turn) => (
            <article className={`flex gap-3 ${turn.role === "user" ? "justify-end" : "justify-start"}`} key={turn.id}>
              {turn.role === "assistant" && <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-brand-100 text-brand-800"><Bot size={16} /></span>}
              <div className={`max-w-[min(100%,44rem)] rounded-2xl px-4 py-3 ${turn.role === "user" ? "rounded-br-md bg-brand-700 text-white" : "rounded-bl-md border border-line bg-white text-slate-700 shadow-sm"}`}>
                {turn.role === "assistant" && turn.response?.status === "rejected" && (
                  <span className="mb-2 inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-1 text-[10px] font-semibold text-amber-800"><CircleAlert size={12} /> Request rejected by guardrails</span>
                )}
                <p className="whitespace-pre-wrap text-sm leading-6">{turn.content}</p>
                {turn.response?.tools_used && turn.response.tools_used.length > 0 && (
                  <div aria-label="Tools used" className="mt-3 flex flex-wrap gap-1.5">
                    {turn.response.tools_used.map((tool) => (
                      <span className="rounded-full bg-brand-50 px-2 py-1 text-[10px] font-semibold text-brand-800" key={tool}>{toolLabel(tool)}</span>
                    ))}
                  </div>
                )}
                {turn.response && <SourceList sources={turn.response.sources} />}
                {turn.response?.ticket_preview && !turn.ticketActionDone && (
                  <TicketPreviewPanel
                    busy={busy}
                    onCancel={() => void sendMessage("cancel", turn.response?.conversation_id)}
                    onConfirm={() => void sendMessage("yes, create it", turn.response?.conversation_id)}
                    preview={turn.response.ticket_preview}
                  />
                )}
                {turn.response?.ticket?.created && (
                  <p className="mt-3 rounded-lg bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800">
                    Created {turn.response.ticket.display_id ?? `ticket ${turn.response.ticket.ticket_id}`}
                  </p>
                )}
              </div>
              {turn.role === "user" && <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-slate-200 text-slate-600"><UserRound size={16} /></span>}
            </article>
          ))}
          {busy && <div className="ml-11 flex items-center gap-2 text-xs text-muted"><span className="loading-dots" aria-hidden="true" /> WorkMate is responding</div>}
        </div>

        {error && <p className="mx-4 mt-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 sm:mx-5" role="alert">{error}</p>}
        <form className="border-t border-line bg-white p-3 sm:p-4" onSubmit={handleSubmit}>
          <div className="flex items-end gap-2 rounded-xl border border-line bg-white p-2 focus-within:border-brand-500 focus-within:ring-2 focus-within:ring-brand-100">
            <textarea
              aria-label="Message WorkMate AI"
              className="max-h-32 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-sm leading-5 text-ink outline-none placeholder:text-slate-400"
              maxLength={2000}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask an HR or IT question…"
              ref={inputRef}
              rows={1}
              value={draft}
            />
            <button aria-label="Send message" className="grid size-10 shrink-0 place-items-center rounded-lg bg-brand-700 text-white hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-50" disabled={busy || !draft.trim()} type="submit"><Send size={17} /></button>
          </div>
          <p className="mt-2 flex items-center gap-1.5 px-1 text-[11px] text-muted"><ShieldCheck size={12} /> Do not enter passwords, API keys, or another employee’s private details.</p>
        </form>
      </section>
    </>
  );
}

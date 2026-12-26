import { CheckCircle2, ClipboardList, Plus, RotateCcw } from "lucide-react";
import { useState, type FormEvent, type ReactElement } from "react";
import { CapabilityNotice } from "../components/ui/CapabilityNotice";
import { PageHeader } from "../components/ui/PageHeader";
import { getApiErrorMessage } from "../services/api";
import { createConversation } from "../services/chatService";
import {
  cancelTicket,
  confirmTicket,
  requestTicketPreview,
} from "../services/ticketService";
import type {
  ChatResponse,
  SupportCategory,
  TicketCreationResult,
  TicketPriority,
  TicketPreview,
} from "../types/api";

type TicketStep = "form" | "preview" | "created";

export function TicketsPage(): ReactElement {
  const [category, setCategory] = useState<SupportCategory>("IT");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState<TicketPriority>("Medium");
  const [step, setStep] = useState<TicketStep>("form");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [preview, setPreview] = useState<TicketPreview | null>(null);
  const [createdTicket, setCreatedTicket] = useState<TicketCreationResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleCreatePreview(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    if (!description.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const id = await createConversation();
      const response = await requestTicketPreview({
        category,
        description: description.trim(),
        priority,
        conversationId: id,
      });
      setConversationId(response.conversation_id ?? id);
      if (!response.ticket_preview) {
        setError(response.answer || "The backend did not return a ticket preview.");
        return;
      }
      setPreview(response.ticket_preview);
      setStep("preview");
    } catch (reason) {
      setError(getApiErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirm(): Promise<void> {
    if (!conversationId || !preview) return;
    setBusy(true);
    setError(null);
    try {
      const response: ChatResponse = await confirmTicket(conversationId);
      if (response.ticket?.created) {
        setCreatedTicket(response.ticket);
        setStep("created");
      } else {
        setError(response.ticket?.message || response.answer);
        if (response.ticket_preview) setPreview(response.ticket_preview);
      }
    } catch (reason) {
      setError(getApiErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function handleCancel(): Promise<void> {
    if (!conversationId) return;
    setBusy(true);
    setError(null);
    try {
      await cancelTicket(conversationId);
      resetForm();
    } catch (reason) {
      setError(getApiErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  function resetForm(): void {
    setDescription("");
    setPreview(null);
    setCreatedTicket(null);
    setConversationId(null);
    setStep("form");
    setError(null);
  }

  return (
    <>
      <PageHeader
        description="Create a support request through the backend’s preview and explicit-confirmation flow."
        title="Support tickets"
        action={step !== "form" ? (
          <button className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-line bg-white px-3.5 text-sm font-medium text-slate-700 hover:bg-slate-50" onClick={resetForm} type="button">
            <Plus size={16} /> New request
          </button>
        ) : undefined}
      />
      <CapabilityNotice title="Ticket history is not exposed by the backend">
        The current app has MCP ticket tools for the assistant but no authenticated REST endpoint to list or open your ticket history. This page shows a ticket only after the create flow returns its actual result.
      </CapabilityNotice>
      <div className="mt-5 grid gap-5 xl:grid-cols-[1.15fr_0.85fr]">
        <section className="rounded-2xl border border-line bg-white p-5 shadow-soft sm:p-6">
          {step === "form" && (
            <>
              <div className="mb-5 flex items-center gap-3">
                <span className="grid size-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><ClipboardList size={19} /></span>
                <div>
                  <h3 className="text-base font-semibold text-ink">New support request</h3>
                  <p className="text-xs text-muted">A preview is shown before anything is submitted.</p>
                </div>
              </div>
              <form className="space-y-4" onSubmit={handleCreatePreview}>
                <label className="block text-sm font-medium text-slate-700">
                  Category
                  <select
                    className="mt-1.5 min-h-11 w-full rounded-lg border border-line bg-white px-3 text-sm text-ink outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
                    onChange={(event) => setCategory(event.target.value as SupportCategory)}
                    value={category}
                  >
                    <option value="IT">IT support</option>
                    <option value="HR">HR support</option>
                  </select>
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  Description
                  <textarea
                    className="mt-1.5 min-h-32 w-full resize-y rounded-lg border border-line bg-white px-3 py-2.5 text-sm leading-6 text-ink outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
                    maxLength={1000}
                    onChange={(event) => setDescription(event.target.value)}
                    placeholder="Describe the HR or IT issue you need help with."
                    required
                    value={description}
                  />
                  <span className="mt-1 block text-right text-xs text-muted">{description.length}/1000</span>
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  Priority
                  <select
                    className="mt-1.5 min-h-11 w-full rounded-lg border border-line bg-white px-3 text-sm text-ink outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
                    onChange={(event) => setPriority(event.target.value as TicketPriority)}
                    value={priority}
                  >
                    <option>Low</option>
                    <option>Medium</option>
                    <option>High</option>
                  </select>
                </label>
                <button className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-brand-700 px-4 text-sm font-semibold text-white hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-60" disabled={busy || !description.trim()} type="submit">
                  {busy ? "Preparing preview…" : "Review ticket"}
                </button>
              </form>
            </>
          )}

          {step === "preview" && preview && (
            <>
              <p className="text-xs font-semibold uppercase tracking-wide text-amber-700">Step 2 of 2 · confirmation required</p>
              <h3 className="mt-2 text-lg font-semibold text-ink">Review before submitting</h3>
              <dl className="mt-5 space-y-4 rounded-xl border border-line bg-slate-50 p-4">
                <div><dt className="text-xs font-medium text-muted">Category</dt><dd className="mt-1 text-sm font-semibold text-ink">{preview.category}</dd></div>
                <div><dt className="text-xs font-medium text-muted">Description</dt><dd className="mt-1 whitespace-pre-wrap text-sm leading-6 text-slate-700">{preview.description}</dd></div>
                <div><dt className="text-xs font-medium text-muted">Priority</dt><dd className="mt-1 text-sm font-semibold text-ink">{preview.priority}</dd></div>
              </dl>
              <p className="mt-4 text-sm text-slate-600">The backend will create the ticket only after you confirm below.</p>
              <div className="mt-5 flex flex-wrap gap-2">
                <button className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-brand-700 px-4 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-60" disabled={busy} onClick={handleConfirm} type="button">
                  <CheckCircle2 size={17} /> {busy ? "Submitting…" : "Confirm and create ticket"}
                </button>
                <button className="min-h-11 rounded-lg border border-line bg-white px-4 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60" disabled={busy} onClick={handleCancel} type="button">
                  Cancel request
                </button>
              </div>
            </>
          )}

          {step === "created" && createdTicket && (
            <div aria-live="polite" className="py-4 text-center">
              <div className="mx-auto grid size-12 place-items-center rounded-full bg-emerald-50 text-emerald-700"><CheckCircle2 size={25} /></div>
              <p className="mt-4 text-xs font-semibold uppercase tracking-wide text-emerald-700">Ticket created</p>
              <h3 className="mt-1 text-xl font-semibold text-ink">{createdTicket.display_id ?? `Ticket ${createdTicket.ticket_id}`}</h3>
              <p className="mt-2 text-sm text-muted">Status: {createdTicket.status ?? "Returned by backend"}</p>
              {createdTicket.created_at && <p className="mt-1 text-xs text-muted">Created {new Date(createdTicket.created_at).toLocaleString()}</p>}
              <button className="mt-5 inline-flex min-h-10 items-center gap-2 rounded-lg border border-line bg-white px-3.5 text-sm font-medium text-slate-700 hover:bg-slate-50" onClick={resetForm} type="button"><RotateCcw size={15} /> Create another</button>
            </div>
          )}
          {error && <p className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800" role="alert">{error}</p>}
        </section>

        <aside className="space-y-4">
          <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
            <h3 className="text-sm font-semibold text-ink">How ticket creation works</h3>
            <ol className="mt-4 space-y-3 text-sm text-slate-600">
              <li className="flex gap-3"><span className="grid size-6 shrink-0 place-items-center rounded-full bg-brand-50 text-xs font-semibold text-brand-800">1</span>Enter the request details.</li>
              <li className="flex gap-3"><span className="grid size-6 shrink-0 place-items-center rounded-full bg-brand-50 text-xs font-semibold text-brand-800">2</span>Review the preview returned by the backend.</li>
              <li className="flex gap-3"><span className="grid size-6 shrink-0 place-items-center rounded-full bg-brand-50 text-xs font-semibold text-brand-800">3</span>Confirm explicitly or cancel.</li>
            </ol>
          </section>
          <CapabilityNotice title="Demo identity limitation">
            There is no employee sign-in. Ticket ownership uses the backend’s configured demo identity, if present. This page does not accept an employee ID and does not provide production authorization.
          </CapabilityNotice>
        </aside>
      </div>
    </>
  );
}

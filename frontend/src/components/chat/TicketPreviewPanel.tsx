import { Check, X } from "lucide-react";
import type { ReactElement } from "react";
import type { TicketPreview } from "../../types/api";

interface TicketPreviewPanelProps {
  preview: TicketPreview;
  busy: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function TicketPreviewPanel({
  preview,
  busy,
  onConfirm,
  onCancel,
}: TicketPreviewPanelProps): ReactElement {
  return (
    <section aria-label="Ticket preview" className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
      <div className="flex items-center justify-between gap-3">
        <h4 className="text-sm font-semibold text-amber-950">Review ticket before submitting</h4>
        <span className="rounded-full bg-white px-2.5 py-1 text-xs font-semibold text-amber-900">
          {preview.category} · {preview.priority}
        </span>
      </div>
      <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-700">{preview.description}</p>
      <div className="mt-4 flex flex-wrap gap-2">
        <button
          className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-brand-700 px-3.5 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-60"
          disabled={busy}
          onClick={onConfirm}
          type="button"
        >
          <Check size={16} /> Confirm ticket
        </button>
        <button
          className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-line bg-white px-3.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          disabled={busy}
          onClick={onCancel}
          type="button"
        >
          <X size={16} /> Cancel
        </button>
      </div>
    </section>
  );
}

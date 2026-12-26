import { FileText } from "lucide-react";
import type { ReactElement } from "react";
import type { ChatSource } from "../../types/api";

interface SourceListProps {
  sources: ChatSource[];
}

export function SourceList({ sources }: SourceListProps): ReactElement | null {
  if (sources.length === 0) return null;

  return (
    <section aria-label="Source documents" className="mt-4 border-t border-line pt-3">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Sources
      </p>
      <ul className="space-y-2">
        {sources.map((source, index) => (
          <li className="flex gap-2 text-xs text-slate-600" key={`${source.filename}-${index}`}>
            <FileText aria-hidden="true" className="mt-0.5 shrink-0 text-brand-700" size={14} />
            <span className="min-w-0">
              <span className="font-medium text-slate-700">{source.filename}</span>
              <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600">
                {source.category}
              </span>
              {source.page_number !== null && (
                <span className="ml-2 text-slate-500">Page {source.page_number}</span>
              )}
              {source.excerpt && (
                <span className="mt-1 block leading-5 text-slate-500">{source.excerpt}</span>
              )}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

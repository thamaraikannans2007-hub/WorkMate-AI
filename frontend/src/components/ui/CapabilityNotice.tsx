import { CircleHelp } from "lucide-react";
import type { ReactElement, ReactNode } from "react";

interface CapabilityNoticeProps {
  title: string;
  children: ReactNode;
}

export function CapabilityNotice({
  title,
  children,
}: CapabilityNoticeProps): ReactElement {
  return (
    <section className="rounded-2xl border border-blue-200 bg-blue-50/70 p-5 sm:p-6">
      <div className="flex gap-3">
        <div className="mt-0.5 grid size-9 shrink-0 place-items-center rounded-xl bg-white text-blue-700 shadow-sm">
          <CircleHelp size={18} />
        </div>
        <div>
          <h3 className="text-sm font-semibold text-blue-950">{title}</h3>
          <div className="mt-1.5 text-sm leading-6 text-blue-900/80">{children}</div>
        </div>
      </div>
    </section>
  );
}

import { CircleCheck, CircleX, Info } from "lucide-react";
import { useEffect, useState, type ReactElement } from "react";
import { CapabilityNotice } from "../components/ui/CapabilityNotice";
import { PageHeader } from "../components/ui/PageHeader";
import { getApiErrorMessage } from "../services/api";
import { getHealth } from "../services/systemService";
import type { HealthResponse } from "../types/api";

export function SettingsPage(): ReactElement {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getHealth()
      .then((result) => {
        if (active) setHealth(result);
      })
      .catch((reason: unknown) => {
        if (active) setError(getApiErrorMessage(reason));
      });
    return () => {
      active = false;
    };
  }, []);

  const rows = [
    { label: "Chat and conversation history", status: "Available" },
    { label: "Voice assistant", status: "Available when local voice models are installed" },
    { label: "Policy search", status: "Available when Neon and policy data are reachable" },
    { label: "Employee and leave summary REST endpoints", status: "Not implemented" },
    { label: "Ticket list and detail REST endpoints", status: "Not implemented" },
    { label: "Employee authentication", status: "Not implemented" },
  ];

  return (
    <>
      <PageHeader
        description="Connection and capability information for this WorkMate workspace."
        title="Settings"
      />
      <section className="mb-5 rounded-2xl border border-line bg-white p-5 shadow-soft sm:p-6">
        <div className="flex items-start gap-3">
          <span className={`grid size-10 shrink-0 place-items-center rounded-xl ${health ? "bg-emerald-50 text-emerald-700" : error ? "bg-rose-50 text-rose-700" : "bg-slate-100 text-slate-500"}`}>
            {health ? <CircleCheck size={19} /> : error ? <CircleX size={19} /> : <Info size={19} />}
          </span>
          <div>
            <h3 className="text-sm font-semibold text-ink">Backend connection</h3>
            <p className="mt-1 text-sm text-muted">
              {health ? `${health.application} is healthy.` : error ?? "Checking the health endpoint…"}
            </p>
          </div>
        </div>
        <dl className="mt-5 divide-y divide-line border-t border-line">
          {rows.map((row) => (
            <div className="flex flex-col gap-1 py-3 sm:flex-row sm:items-center sm:justify-between" key={row.label}>
              <dt className="text-sm text-slate-700">{row.label}</dt>
              <dd className="text-xs font-medium text-muted">{row.status}</dd>
            </div>
          ))}
        </dl>
      </section>
      <CapabilityNotice title="Demo and privacy note">
        This frontend does not authenticate employees. Conversation IDs are session references, not proof of identity. Keep this app private and do not use it to access another employee’s records.
      </CapabilityNotice>
    </>
  );
}

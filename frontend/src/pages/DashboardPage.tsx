import {
  ArrowUpRight,
  BookOpenCheck,
  CalendarDays,
  CircleCheck,
  LifeBuoy,
  MessageCircle,
} from "lucide-react";
import { useEffect, useState, type ReactElement } from "react";
import { Link } from "react-router";
import { CapabilityNotice } from "../components/ui/CapabilityNotice";
import { PageHeader } from "../components/ui/PageHeader";
import { getApiErrorMessage } from "../services/api";
import { getHealth } from "../services/systemService";
import type { HealthResponse } from "../types/api";

const unavailableCards = [
  { label: "Available leave", note: "Employee endpoint unavailable", icon: CalendarDays },
  { label: "Used leave", note: "Employee endpoint unavailable", icon: CalendarDays },
  { label: "Support tickets", note: "Ticket list endpoint unavailable", icon: LifeBuoy },
  { label: "Open tickets", note: "Ticket list endpoint unavailable", icon: LifeBuoy },
];

const quickActions = [
  {
    label: "Ask the AI assistant",
    detail: "Get help with HR and IT topics",
    to: "/assistant",
    icon: MessageCircle,
  },
  {
    label: "Search company policies",
    detail: "Find policy passages and sources",
    to: "/policies",
    icon: BookOpenCheck,
  },
  {
    label: "Create a support ticket",
    detail: "Review a ticket before confirming",
    to: "/tickets",
    icon: LifeBuoy,
  },
];

export function DashboardPage(): ReactElement {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getHealth()
      .then((result) => {
        if (active) setHealth(result);
      })
      .catch((error: unknown) => {
        if (active) setHealthError(getApiErrorMessage(error));
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <>
      <PageHeader
        description="Your HR and IT support workspace. Employee details are shown only when the backend provides an authorized identity."
        title="Welcome to WorkMate AI"
      />

      <section className="mb-6 flex flex-col gap-4 rounded-2xl border border-line bg-white p-5 shadow-soft sm:flex-row sm:items-center sm:justify-between sm:p-6">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-brand-700">Workspace status</p>
          <h3 className="mt-1 text-lg font-semibold text-ink">Employee summary is not available</h3>
          <p className="mt-1 max-w-2xl text-sm leading-6 text-muted">
            The current backend has no authenticated employee profile endpoint. This demo does not ask you to select an employee ID.
          </p>
        </div>
        <div
          aria-live="polite"
          className={`inline-flex shrink-0 items-center gap-2 self-start rounded-full px-3 py-2 text-xs font-semibold sm:self-center ${
            health?.status === "healthy"
              ? "bg-emerald-50 text-emerald-800"
              : healthError
                ? "bg-rose-50 text-rose-800"
                : "bg-slate-100 text-slate-600"
          }`}
        >
          <CircleCheck size={15} />
          {health?.status === "healthy" ? "API responding" : healthError ? "API unavailable" : "Checking API"}
        </div>
      </section>
      {healthError && (
        <p className="mb-6 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800" role="alert">
          {healthError}
        </p>
      )}

      <section aria-label="Employee and support summary" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {unavailableCards.map(({ label, note, icon: Icon }) => (
          <article className="rounded-2xl border border-line bg-white p-5 shadow-soft" key={label}>
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-slate-600">{label}</span>
              <span className="grid size-9 place-items-center rounded-xl bg-slate-50 text-slate-500">
                <Icon size={18} />
              </span>
            </div>
            <p className="mt-5 text-xl font-semibold text-slate-400">Not available</p>
            <p className="mt-1 text-xs text-muted">{note}</p>
          </article>
        ))}
      </section>

      <div className="mt-7 grid gap-5 xl:grid-cols-[1.35fr_0.85fr]">
        <section className="rounded-2xl border border-line bg-white p-5 shadow-soft sm:p-6">
          <div className="flex items-center justify-between gap-4">
            <div>
              <h3 className="text-base font-semibold text-ink">Quick actions</h3>
              <p className="mt-1 text-sm text-muted">Start with an available support feature.</p>
            </div>
          </div>
          <div className="mt-4 divide-y divide-line">
            {quickActions.map(({ label, detail, to, icon: Icon }) => (
              <Link className="group flex items-center gap-3 py-4 first:pt-2 last:pb-0" key={to} to={to}>
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand-700">
                  <Icon size={18} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-semibold text-slate-800">{label}</span>
                  <span className="mt-0.5 block text-xs text-muted">{detail}</span>
                </span>
                <ArrowUpRight className="text-slate-400 group-hover:text-brand-700" size={17} />
              </Link>
            ))}
          </div>
        </section>

        <CapabilityNotice title="Recent activity is not available">
          The backend does not expose a support-ticket list or activity feed. Your dashboard will not show sample tickets or invented counts.
          {health?.application && (
            <span className="mt-3 block text-xs text-blue-800/70">Connected application: {health.application}</span>
          )}
        </CapabilityNotice>
      </div>
    </>
  );
}

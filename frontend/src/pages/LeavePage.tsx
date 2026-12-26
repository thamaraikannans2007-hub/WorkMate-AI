import { ArrowRight, CalendarDays } from "lucide-react";
import type { ReactElement } from "react";
import { Link } from "react-router";
import { CapabilityNotice } from "../components/ui/CapabilityNotice";
import { PageHeader } from "../components/ui/PageHeader";

export function LeavePage(): ReactElement {
  return (
    <>
      <PageHeader
        description="View leave information returned for an authenticated employee."
        title="Leave management"
      />
      <section className="mb-5 rounded-2xl border border-line bg-white p-6 shadow-soft sm:p-8">
        <div className="grid size-12 place-items-center rounded-2xl bg-brand-50 text-brand-700">
          <CalendarDays size={22} />
        </div>
        <h3 className="mt-5 text-lg font-semibold text-ink">Your leave information is not connected</h3>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
          The backend has an MCP leave lookup used by the agent, but it does not expose a leave-summary REST endpoint or a trusted employee session for this page. WorkMate will not request or display balances based on an employee ID typed into the browser.
        </p>
      </section>
      <CapabilityNotice title="Employee access is a backend requirement">
        A trusted authentication flow must be connected to the leave tool before balances or categories can be shown here. No leave totals are estimated or stored in the frontend.
      </CapabilityNotice>
      <Link className="mt-5 inline-flex min-h-11 items-center gap-2 rounded-lg bg-brand-700 px-4 text-sm font-semibold text-white hover:bg-brand-800" to="/assistant">
        Ask about HR policies <ArrowRight size={16} />
      </Link>
    </>
  );
}

import { BookOpenCheck, FileText, Search } from "lucide-react";
import { useState, type FormEvent, type ReactElement } from "react";
import { CapabilityNotice } from "../components/ui/CapabilityNotice";
import { PageHeader } from "../components/ui/PageHeader";
import { getApiErrorMessage } from "../services/api";
import { searchPolicies } from "../services/policyService";
import type { PolicySearchResponse, SupportCategory } from "../types/api";

type CategoryFilter = "All" | SupportCategory;

export function PolicyPage(): ReactElement {
  const [question, setQuestion] = useState("");
  const [category, setCategory] = useState<CategoryFilter>("All");
  const [result, setResult] = useState<PolicySearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSearch(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const query = question.trim();
    if (!query) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      setResult(await searchPolicies(query));
    } catch (reason) {
      setError(getApiErrorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  const visibleResults =
    result?.results.filter((item) => category === "All" || item.category === category) ?? [];

  return (
    <>
      <PageHeader
        description="Search the company policy knowledge base and review the returned source passages."
        title="Policy centre"
      />
      <CapabilityNotice title="Search uses the existing backend RAG service">
        Policy search is processed by FastAPI and the configured Neon pgvector database. This page does not generate embeddings or store policy documents in the browser.
      </CapabilityNotice>

      <form className="mt-5 rounded-2xl border border-line bg-white p-4 shadow-soft sm:p-5" onSubmit={handleSearch}>
        <label className="mb-2 block text-sm font-semibold text-ink" htmlFor="policy-question">
          What policy information do you need?
        </label>
        <div className="flex flex-col gap-3 sm:flex-row">
          <div className="relative min-w-0 flex-1">
            <Search aria-hidden="true" className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" size={18} />
            <input
              className="min-h-11 w-full rounded-lg border border-line bg-white pl-10 pr-3 text-sm text-ink outline-none placeholder:text-slate-400 focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
              id="policy-question"
              maxLength={2000}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="For example: What is the annual leave policy?"
              value={question}
            />
          </div>
          <button
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-brand-700 px-5 text-sm font-semibold text-white hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-60"
            disabled={loading || !question.trim()}
            type="submit"
          >
            <Search size={16} /> {loading ? "Searching…" : "Search policies"}
          </button>
        </div>
      </form>

      {error && <p className="mt-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800" role="alert">{error}</p>}

      {result && (
        <section aria-live="polite" className="mt-6">
          <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-brand-700">Search results</p>
              <h3 className="mt-1 text-base font-semibold text-ink">{result.message}</h3>
            </div>
            {result.results.length > 0 && (
              <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
                Show
                <select
                  aria-label="Filter policy category"
                  className="min-h-9 rounded-lg border border-line bg-white px-2 text-sm text-ink"
                  onChange={(event) => setCategory(event.target.value as CategoryFilter)}
                  value={category}
                >
                  <option value="All">All categories</option>
                  <option value="HR">HR</option>
                  <option value="IT">IT</option>
                </select>
              </label>
            )}
          </div>
          {visibleResults.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center">
              <BookOpenCheck className="mx-auto text-slate-400" size={23} />
              <p className="mt-3 text-sm font-semibold text-slate-700">
                {result.results.length === 0 ? "No policy passages were returned" : "No results match this category"}
              </p>
              <p className="mt-1 text-xs text-muted">Try a different wording or category.</p>
            </div>
          ) : (
            <div className="space-y-3">
              {visibleResults.map((item, index) => (
                <article className="rounded-2xl border border-line bg-white p-5 shadow-soft" key={`${item.filename}-${item.page_number}-${index}`}>
                  <div className="flex flex-wrap items-center gap-2">
                    <FileText className="text-brand-700" size={17} />
                    <h4 className="min-w-0 flex-1 break-all text-sm font-semibold text-ink">{item.filename}</h4>
                    <span className="rounded-full bg-brand-50 px-2.5 py-1 text-[11px] font-semibold text-brand-800">{item.category}</span>
                    {item.page_number !== null && <span className="text-xs text-muted">Page {item.page_number}</span>}
                  </div>
                  <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-slate-700">{item.chunk_text}</p>
                </article>
              ))}
            </div>
          )}
        </section>
      )}
    </>
  );
}

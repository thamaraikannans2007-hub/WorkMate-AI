import { lazy, Suspense, type ReactElement } from "react";
import { Navigate, Route, Routes } from "react-router";
import { AppShell } from "./components/layout/AppShell";

// Route-level code splitting keeps the first load small: each page is fetched
// only when its route is opened. Named exports are mapped to the default export
// React.lazy expects.
const DashboardPage = lazy(async () => ({
  default: (await import("./pages/DashboardPage")).DashboardPage,
}));
const ChatPage = lazy(async () => ({
  default: (await import("./pages/ChatPage")).ChatPage,
}));
const VoicePage = lazy(async () => ({
  default: (await import("./pages/VoicePage")).VoicePage,
}));
const LeavePage = lazy(async () => ({
  default: (await import("./pages/LeavePage")).LeavePage,
}));
const TicketsPage = lazy(async () => ({
  default: (await import("./pages/TicketsPage")).TicketsPage,
}));
const PolicyPage = lazy(async () => ({
  default: (await import("./pages/PolicyPage")).PolicyPage,
}));
const SettingsPage = lazy(async () => ({
  default: (await import("./pages/SettingsPage")).SettingsPage,
}));

function RouteFallback(): ReactElement {
  return (
    <div aria-live="polite" className="grid min-h-[40vh] place-items-center">
      <p className="flex items-center gap-2 text-sm text-muted">
        <span aria-hidden="true" className="loading-dots" /> Loading page
      </p>
    </div>
  );
}

export function App(): ReactElement {
  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route element={<AppShell />}>
          <Route element={<DashboardPage />} path="/" />
          <Route element={<ChatPage />} path="/assistant" />
          <Route element={<VoicePage />} path="/voice" />
          <Route element={<LeavePage />} path="/leave" />
          <Route element={<TicketsPage />} path="/tickets" />
          <Route element={<PolicyPage />} path="/policies" />
          <Route element={<SettingsPage />} path="/settings" />
          <Route element={<Navigate replace to="/" />} path="*" />
        </Route>
      </Routes>
    </Suspense>
  );
}

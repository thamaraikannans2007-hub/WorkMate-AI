import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router";
import { App } from "./App";
import { ErrorBoundary } from "./components/layout/ErrorBoundary";
import { ConversationProvider } from "./context/ConversationContext";
import "./styles/index.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <ConversationProvider>
          <App />
        </ConversationProvider>
      </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>,
);

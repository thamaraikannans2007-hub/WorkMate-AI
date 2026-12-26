import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { ConversationProvider } from "../context/ConversationContext";

export function renderPage(element: ReactElement) {
  return render(
    <MemoryRouter>
      <ConversationProvider>{element}</ConversationProvider>
    </MemoryRouter>,
  );
}

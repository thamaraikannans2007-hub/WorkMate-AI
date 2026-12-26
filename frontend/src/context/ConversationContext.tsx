import {
  createContext,
  useCallback,
  useContext,
  useState,
  type PropsWithChildren,
  type ReactElement,
} from "react";

const STORAGE_KEY = "workmate.conversation_id";

function readConversationId(): string | null {
  try {
    return window.sessionStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

interface ConversationContextValue {
  conversationId: string | null;
  setConversationId: (value: string | null) => void;
}

const ConversationContext = createContext<ConversationContextValue | null>(null);

export function ConversationProvider({
  children,
}: PropsWithChildren): ReactElement {
  const [conversationId, setConversationIdState] = useState(readConversationId);

  const setConversationId = useCallback((value: string | null) => {
    setConversationIdState(value);
    try {
      if (value) window.sessionStorage.setItem(STORAGE_KEY, value);
      else window.sessionStorage.removeItem(STORAGE_KEY);
    } catch {
      // Conversation state remains available for this mounted page.
    }
  }, []);

  return (
    <ConversationContext.Provider value={{ conversationId, setConversationId }}>
      {children}
    </ConversationContext.Provider>
  );
}

export function useConversation(): ConversationContextValue {
  const value = useContext(ConversationContext);
  if (!value) {
    throw new Error("useConversation must be used inside ConversationProvider.");
  }
  return value;
}

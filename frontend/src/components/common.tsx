import { createContext, useContext, type ReactNode } from "react";
import { type StringKey, useText } from "../lib/i18n";
import type { SectionSpec, User } from "../lib/types";

export interface AppData {
  user: User;
  catalogue: SectionSpec[];
  notify: (text: string) => void;
}
const AppContext = createContext<AppData | null>(null);
export const AppProvider = AppContext.Provider;
export function useApp(): AppData {
  const app = useContext(AppContext);
  if (!app) throw new Error("useApp outside of AppProvider");
  return app;
}

export function ErrorNote({ error, retry }: { error: StringKey; retry?: () => void }) {
  const { t } = useText();
  return (
    <div className="error-note" role="alert">
      <p>{t(error)}</p>
      {retry && (
        <button type="button" className="button quiet" onClick={retry}>
          {t("tryAgain")}
        </button>
      )}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <p className="empty-title">{title}</p>
      {children && <p>{children}</p>}
    </div>
  );
}

/** Text that is always German, whatever language and direction the app is in. */
export function German({ children, as: Tag = "p", className }: { children: ReactNode; as?: "p" | "span" | "h3"; className?: string }) {
  return (
    <Tag lang="de" dir="ltr" className={`german ${className ?? ""}`}>
      {children}
    </Tag>
  );
}

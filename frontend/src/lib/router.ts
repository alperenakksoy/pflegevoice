import { useSyncExternalStore } from "react";

/** Addresses live in the hash, so the phone's back button works without server routes. */
function current(): string {
  return location.hash.replace(/^#/, "") || "/";
}

let shown = current();
let leaveQuestion: (() => string | null) | null = null;
const listeners = new Set<() => void>();

window.addEventListener("hashchange", () => {
  const next = current();
  if (next === shown) return;
  const question = leaveQuestion?.();
  if (question && !window.confirm(question)) {
    history.pushState(null, "", `#${shown}`);
    return;
  }
  shown = next;
  for (const listener of listeners) listener();
});

window.addEventListener("beforeunload", (event) => {
  if (leaveQuestion?.()) event.preventDefault();
});

export function navigate(path: string) {
  location.hash = path;
}

/** Ask before leaving while `question` returns a text. Returns a function that stops asking. */
export function guardLeaving(question: () => string | null): () => void {
  leaveQuestion = question;
  return () => {
    if (leaveQuestion === question) leaveQuestion = null;
  };
}

export function useRoute(): string[] {
  const path = useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => shown,
  );
  return path.split("/").filter(Boolean);
}

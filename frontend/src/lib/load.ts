import { useCallback, useEffect, useState } from "react";
import { ApiError } from "./api";
import { isStringKey, type StringKey } from "./i18n";

export function errorKey(error: unknown): StringKey {
  if (error instanceof ApiError && isStringKey(error.code)) return error.code;
  return "unknown";
}

interface State<T> {
  key: string;
  data?: T;
  error?: StringKey;
}

/** Load data for a view. While `key` changes, the previous data stays visible. */
export function useLoad<T>(key: string, load: () => Promise<T>) {
  const [state, setState] = useState<State<T>>({ key: "" });
  const [attempt, setAttempt] = useState(0);
  const wanted = `${key}#${attempt}`;

  useEffect(() => {
    let current = true;
    load().then(
      (data) => current && setState({ key: wanted, data }),
      (error: unknown) => current && setState((old) => ({ key: wanted, data: old.data, error: errorKey(error) })),
    );
    return () => {
      current = false;
    };
    // `load` is a new function on every render; `wanted` says when to call it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wanted]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  return { data: state.data, error: state.error, loading: state.key !== wanted, reload };
}

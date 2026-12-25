import { useState } from "react";
import { Empty, ErrorNote } from "../components/common";
import { Icon } from "../components/Icon";
import { RecordCard } from "../components/RecordCard";
import { api } from "../lib/api";
import { personName } from "../lib/format";
import { type StringKey, useText } from "../lib/i18n";
import { errorKey } from "../lib/load";

export function Search() {
  const { t } = useText();
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<Awaited<ReturnType<typeof api.search>> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<StringKey | null>(null);

  const search = async () => {
    setBusy(true);
    setError(null);
    try {
      setHits(await api.search(query));
    } catch (e) {
      setError(errorKey(e));
    }
    setBusy(false);
  };
  return (
    <main>
      <h1>{t("search")}</h1>
      <form className="search" role="search" onSubmit={(e) => {
        e.preventDefault();
        void search();
      }}>
        <input type="search" dir="auto" autoFocus required minLength={2} maxLength={300} value={query} aria-label={t("searchFor")} placeholder={t("searchFor")} onChange={(e) => setQuery(e.target.value)} />
        <button type="submit" className="button primary square" aria-label={t("search")} disabled={busy}><Icon name="search" /></button>
      </form>
      {error && <ErrorNote error={error} />}
      {!hits && <p className="muted hint">{t("searchHint")}</p>}
      {hits?.length === 0 && <Empty title={t("nothingFound")} />}
      <div className={`records ${busy ? "stale" : ""}`}>
        {hits?.map((hit) => (
          <div key={hit.id}>
            <RecordCard record={hit} who={personName(hit.resident)} showDate />
          </div>
        ))}
      </div>
    </main>
  );
}

import { useState } from "react";
import { Empty, ErrorNote } from "../components/common";
import { api } from "../lib/api";
import { type StringKey, useText } from "../lib/i18n";
import { errorKey, useLoad } from "../lib/load";

type Standard = Awaited<ReturnType<typeof api.standards>>[number];

function Editor({ standard, onDone }: { standard: Standard; onDone: (saved: boolean) => void }) {
  const { t } = useText();
  const [title, setTitle] = useState(standard.title);
  const [text, setText] = useState(standard.text);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<StringKey | null>(null);
  const save = async () => {
    setBusy(true);
    try {
      await api.saveStandard(title, text);
      if (standard.title && standard.title !== title.trim()) await api.deleteStandard(standard.title);
      onDone(true);
    } catch (e) {
      setError(errorKey(e));
      setBusy(false);
    }
  };
  return (
    <form className="standard-editor" onSubmit={(e) => {
      e.preventDefault();
      void save();
    }}>
      <label className="stacked">{t("title")}<input type="text" required minLength={3} maxLength={120} autoFocus={!standard.title} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      <label className="stacked">{t("text")}<textarea required minLength={20} maxLength={50_000} rows={10} value={text} onChange={(e) => setText(e.target.value)} /></label>
      {error && <ErrorNote error={error} />}
      <div className="button-row">
        <button type="submit" className="button primary" disabled={busy}>{t("save")}</button>
        <button type="button" className="button quiet" onClick={() => onDone(false)}>{t("cancel")}</button>
      </div>
    </form>
  );
}

export function Standards() {
  const { t } = useText();
  const { data, error, reload } = useLoad("standards", api.standards);
  const [editing, setEditing] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<StringKey | null>(null);
  const done = (saved: boolean) => {
    setEditing(null);
    if (saved) reload();
  };
  const remove = (title: string) => {
    if (window.confirm(t("deleteStandard", { name: title }))) {
      api.deleteStandard(title).then(reload, (e: unknown) => setDeleteError(errorKey(e)));
    }
  };
  return (
    <main>
      <h1>{t("standards")}</h1>
      <p className="muted hint">{t("standardsWhy")}</p>
      {(error ?? deleteError) && <ErrorNote error={error ?? deleteError ?? "unknown"} retry={reload} />}
      {editing === "" ? <Editor standard={{ title: "", text: "" }} onDone={done} /> : <button type="button" className="button" onClick={() => setEditing("")}>{t("newStandard")}</button>}
      {data?.length === 0 && editing === null && <Empty title={t("noStandards")} />}
      <div className="standards">
        {data?.map((s) => editing === s.title ? <Editor key={s.title} standard={s} onDone={done} /> : (
          <details key={s.title}>
            <summary>{s.title}</summary>
            <div lang="de" className="standard-text">{s.text}</div>
            <button type="button" className="link" onClick={() => setEditing(s.title)}>{t("edit")}</button>
            <button type="button" className="link" onClick={() => remove(s.title)}>{t("delete")}</button>
          </details>
        ))}
      </div>
    </main>
  );
}

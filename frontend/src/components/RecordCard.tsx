import { useState } from "react";
import { api } from "../lib/api";
import { dayOffset, formatDate, formatTime, shiftOf, toLocalInput } from "../lib/format";
import { languageName, type StringKey, useText } from "../lib/i18n";
import { errorKey, useLoad } from "../lib/load";
import type { CareRecord, Hint } from "../lib/types";
import { ErrorNote, German } from "./common";
import { FieldsEditor, FieldsList } from "./FieldsEditor";
import { ReportEditor, useReport } from "./Report";

export function DayHeading({ iso }: { iso: string }) {
  const { t, language } = useText();
  const offset = dayOffset(iso);
  const date = formatDate(iso, language, { weekday: "long", day: "numeric", month: "long" });
  return <h2 className="day">{offset === 0 ? `${t("today")}, ${date}` : offset === 1 ? `${t("yesterday")}, ${date}` : date}</h2>;
}

function Versions({ id }: { id: string }) {
  const { t, language } = useText();
  const { data, error, reload } = useLoad(id, () => api.versions(id));
  if (error) return <ErrorNote error={error} retry={reload} />;
  return (
    <ol className="versions">
      {data?.slice(1).map((v) => (
        <li key={v.id}>
          <p className="muted">{t("version", { n: v.version })} · {v.author} · {formatDate(v.confirmed_at, language, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false })}</p>
          <German>{v.narrative}</German>
        </li>
      ))}
    </ol>
  );
}

function Amend({ record, onSaved, onCancel }: { record: CareRecord; onSaved: () => void; onCancel: () => void }) {
  const { t } = useText();
  const report = useReport(record.narrative, record.fields);
  const { narrative, fields } = report;
  const [time, setTime] = useState(toLocalInput(new Date(record.occurred_at)));
  const [reason, setReason] = useState("");
  const [hints, setHints] = useState<Hint[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<StringKey | null>(null);

  const save = async () => {
    setError(null);
    if (report.open.length > 0) {
      setError(await report.adapt());
      return;
    }
    setSaving(true);
    try {
      // Nobody hears a typed value, so at least ask once if it cannot be right.
      const found = await api.check(fields);
      const news = found.filter((h) => !hints.some((old) => old.field === h.field && old.value === h.value));
      if (news.length > 0) {
        setHints(found);
        setSaving(false);
        return;
      }
      const unchangedTime = time === toLocalInput(new Date(record.occurred_at));
      await api.amend(record.id, { narrative, fields, reason, occurred_at: unchangedTime ? record.occurred_at : new Date(time).toISOString() });
      onSaved();
    } catch (e) {
      setError(errorKey(e));
      setSaving(false);
    }
  };

  return (
    <form className="amend" onSubmit={(e) => {
      e.preventDefault();
      void save();
    }}>
      <h3>{t("correctEntry")}</h3>
      <p className="muted">{t("oldStays")}</p>
      <ReportEditor id={`r-${record.id}`} report={report} noteLanguage={record.language} />
      <FieldsEditor fields={fields} hints={hints} onChange={report.setFields} />
      <label className="stacked">{t("time")}
        <input type="datetime-local" required value={time} max={toLocalInput(new Date())} onChange={(e) => setTime(e.target.value)} />
      </label>
      <label className="stacked">{t("reason")}
        <input type="text" required minLength={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
      </label>
      {error && <ErrorNote error={error} />}
      <div className="button-row">
        <button type="submit" className="button primary" disabled={saving || report.adapting}>{t(report.adapting ? "adapting" : report.open.length > 0 ? "adaptReport" : "saveCorrection")}</button>
        <button type="button" className="button quiet" onClick={onCancel}>{t("cancel")}</button>
      </div>
    </form>
  );
}

export function RecordCard({ record, who, showDate, onAmended }: { record: CareRecord; who?: string; showDate?: boolean; onAmended?: () => void }) {
  const { t, language } = useText();
  const [open, setOpen] = useState<"original" | "versions" | "amend" | null>(null);
  const shift = shiftOf(record.occurred_at);
  const toggle = (what: "original" | "versions") => setOpen(open === what ? null : what);

  return (
    <article className={`record shift-${shift}`}>
      <header>
        {who && <p className="person-name"><bdi>{who}</bdi></p>}
        <p className="record-meta">
          <span className="record-time">
            {showDate && `${formatDate(record.occurred_at, language, { day: "numeric", month: "short" })}, `}
            {formatTime(record.occurred_at, language)}
          </span>
          <span className="shift">{t(shift)}</span>
          <span className="muted"><bdi>{record.author}</bdi></span>
        </p>
      </header>
      <German className="narrative">{record.narrative}</German>
      <FieldsList fields={record.fields} />
      {open !== "amend" && (
        <footer>
          <button type="button" className="link" aria-expanded={open === "original"} onClick={() => toggle("original")}>{t("original")}</button>
          {record.version > 1 && (
            <button type="button" className="link" aria-expanded={open === "versions"} onClick={() => toggle("versions")}>{t("corrected", { n: record.version })}</button>
          )}
          {onAmended && <button type="button" className="link" onClick={() => setOpen("amend")}>{t("correct")}</button>}
        </footer>
      )}
      {open === "original" && (
        <div className="said">
          <p dir="auto" lang={record.language || undefined}>{record.note}</p>
          {record.language && <p className="muted">{languageName(record.language)}</p>}
        </div>
      )}
      {open === "versions" && (
        <>
          {record.amendment_reason && <p className="muted">{t("reason")}: <bdi>{record.amendment_reason}</bdi></p>}
          <Versions id={record.id} />
        </>
      )}
      {open === "amend" && (
        <Amend record={record} onCancel={() => setOpen(null)} onSaved={() => {
          setOpen(null);
          onAmended?.();
        }} />
      )}
    </article>
  );
}

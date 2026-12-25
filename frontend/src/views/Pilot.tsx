import { useState, type ReactNode } from "react";
import { Empty, ErrorNote, useApp } from "../components/common";
import { api } from "../lib/api";
import { findField, formatNumber, toLocalInput } from "../lib/format";
import { languageName, type StringKey, useText } from "../lib/i18n";
import { errorKey, useLoad } from "../lib/load";
import type { PilotReport } from "../lib/types";

const PERIODS = [7, 30, 90];
const SHOWN = 10;

function Tile({ label, value, children }: { label: string; value: string; children: ReactNode }) {
  return (
    <div className="tile">
      <p className="tile-label">{label}</p>
      <p className="tile-value">{value}</p>
      <p className="muted">{children}</p>
    </div>
  );
}

function Corrections({ rows }: { rows: PilotReport["corrections"] }) {
  const { catalogue } = useApp();
  const { t, label } = useText();
  const [table, setTable] = useState(false);
  const [active, setActive] = useState<string | null>(null);
  const name = (path: string) => {
    const found = findField(catalogue, path);
    if (!found) return t("freeText");
    return `${label(found.section.labels)}: ${label(found.field.labels)}`;
  };
  const percent = (rate: number) => `${formatNumber(rate * 100, 0)} %`;
  const corrected = rows.filter((r) => r.rate > 0).slice(0, SHOWN);
  const longest = Math.max(...corrected.map((r) => r.rate), 0.01);
  return (
    <section>
      <div className="section-head">
        <div>
          <h2>{t("correctionRates")}</h2>
          <p className="muted">{t("correctionNote")}</p>
        </div>
        <button type="button" className="link" onClick={() => setTable(!table)}>{t(table ? "showChart" : "showTable")}</button>
      </div>
      {table ? (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>{(["field", "rate", "changed", "added", "removed", "entriesCount"] as StringKey[]).map((key) => <th key={key} scope="col">{t(key)}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.field}>
                  <th scope="row">{name(r.field)}</th>
                  {[percent(r.rate), r.changed, r.added, r.removed, r.total].map((cell, i) => <td key={i} className="number">{cell}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <ul className="bars">
          {corrected.map((r) => (
            <li key={r.field} tabIndex={0} onPointerEnter={() => setActive(r.field)} onPointerLeave={() => setActive(null)} onFocus={() => setActive(r.field)} onBlur={() => setActive(null)}>
              <span className="bar-name">{name(r.field)}</span>
              <span className="bar-track">
                <span className="bar" style={{ inlineSize: `${(r.rate / longest) * 100}%` }} />
                <span className="bar-value">{percent(r.rate)}</span>
              </span>
              {active === r.field && (
                <span className="tooltip" role="status">
                  <strong>{r.changed + r.added + r.removed}</strong> {t("ofTotal")} {r.total}
                  <span className="muted"> {r.changed} {t("changed")}, {r.added} {t("added")}, {r.removed} {t("removed")}</span>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function BaselineForm({ observed, onAdded }: { observed: number; onAdded: () => void }) {
  const { t } = useText();
  const today = toLocalInput(new Date()).slice(0, 10);
  const [error, setError] = useState<StringKey | null>(null);
  return (
    <section>
      <h2>{t("baseline")}</h2>
      <p className="muted">{t("baselineWhy")} {t("baselineSoFar", { n: observed })}</p>
      <form className="inline-form" onSubmit={(e) => {
        e.preventDefault();
        const form = e.currentTarget;
        const values = new FormData(form);
        api.addBaseline({ observed_on: String(values.get("date")), entries: Number(values.get("entries")), minutes: Number(values.get("minutes")) }).then(
          () => {
            form.reset();
            setError(null);
            onAdded();
          },
          (reason: unknown) => setError(errorKey(reason)),
        );
      }}>
        <label className="stacked">{t("date")}<input name="date" type="date" required max={today} defaultValue={today} /></label>
        <label className="stacked">{t("entriesCount")}<input name="entries" type="number" required min={1} max={1000} /></label>
        <label className="stacked">{t("minutes")}<input name="minutes" type="number" required min={0.5} max={1440} step={0.5} /></label>
        <button type="submit" className="button">{t("add")}</button>
      </form>
      {error && <ErrorNote error={error} />}
    </section>
  );
}

export function Pilot() {
  const { t } = useText();
  const [days, setDays] = useState(30);
  const { data: r, error, loading, reload } = useLoad(String(days), () => api.pilot(days));
  return (
    <main className="wide">
      <h1>{t("pilot")}</h1>
      <div className="segments" role="group">
        {PERIODS.map((n) => <button key={n} type="button" aria-pressed={days === n} onClick={() => setDays(n)}>{t("lastDays", { n })}</button>)}
      </div>
      {error && <ErrorNote error={error} retry={reload} />}
      {r && r.entries === 0 && !loading && <Empty title={t("noPilotData")} />}
      {r && r.entries > 0 && (
        <div className={`pilot ${loading ? "stale" : ""}`}>
          <div className="tiles">
            <Tile label={t("entriesCount")} value={formatNumber(r.entries)}>{t("byNurses", { n: r.nurses, m: r.shifts })}</Tile>
            <Tile label={t("timePerEntry")} value={r.median_seconds === null ? "–" : `${formatNumber(r.median_seconds, 0)} s`}>
              {r.median_waiting_seconds !== null && t("timePerEntryNote", { n: formatNumber(r.median_waiting_seconds, 0) })}
            </Tile>
            <Tile label={t("savedPerShift")} value={r.saved_minutes_per_shift === null ? "–" : `${formatNumber(r.saved_minutes_per_shift, 0)} min`}>
              {r.saved_minutes_per_shift === null || r.baseline_seconds === null ? t("savedUnknown") : t("savedNote", { n: formatNumber(r.baseline_seconds, 0) })}
            </Tile>
            <Tile label={t("costPerNurse")} value={r.cost_per_nurse_month === null ? "–" : `${formatNumber(r.cost_per_nurse_month)} €`}>
              {r.cost_per_nurse_month === null ? t("costUnknown", { a: formatNumber(r.audio_minutes, 1), t: formatNumber(r.tokens, 0) }) : t("costNote")}
            </Tile>
          </div>
          <Corrections rows={r.corrections} />
          <section>
            <h2>{t("languagesUsed")}</h2>
            <ul className="plain-list">
              {r.languages.map((l) => <li key={l.language}><span>{l.language ? languageName(l.language) : "?"}</span><span className="number">{l.entries}</span></li>)}
            </ul>
          </section>
        </div>
      )}
      {r && <BaselineForm observed={r.baseline_entries} onAdded={reload} />}
    </main>
  );
}

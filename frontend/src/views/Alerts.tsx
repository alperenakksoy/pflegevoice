import { useState } from "react";
import { Empty, ErrorNote, German, useApp } from "../components/common";
import { RecordCard } from "../components/RecordCard";
import { Severity } from "../components/Severity";
import { api } from "../lib/api";
import { formatDate, personName } from "../lib/format";
import { type StringKey, useText } from "../lib/i18n";
import { errorKey, useLoad } from "../lib/load";
import type { Alert } from "../lib/types";

function Evidence({ id }: { id: string }) {
  const { t } = useText();
  const { data, error, reload } = useLoad(id, () => api.alertRecords(id));
  if (error) return <ErrorNote error={error} retry={reload} />;
  if (!data) return <p className="muted">{t("loading")}</p>;
  return <div className="records">{data.map((r) => <RecordCard key={r.id} record={r} showDate />)}</div>;
}

function Respond({ alert, onHandled }: { alert: Alert; onHandled: () => void }) {
  const { t } = useText();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<StringKey | null>(null);
  return (
    <form className="respond" onSubmit={(e) => {
      e.preventDefault();
      setBusy(true);
      api.respond(alert.id, text).then(onHandled, (reason: unknown) => {
        setError(errorKey(reason));
        setBusy(false);
      });
    }}>
      <label className="stacked">{t("yourResponse")}
        <input type="text" required minLength={3} maxLength={1000} value={text} placeholder={t("responsePlaceholder")} onChange={(e) => setText(e.target.value)} />
      </label>
      {error && <ErrorNote error={error} />}
      <button type="submit" className="button primary" disabled={busy}>{t("markHandled")}</button>
    </form>
  );
}

function AlertCard({ alert, onHandled }: { alert: Alert; onHandled: () => void }) {
  const { t, language } = useText();
  const [open, setOpen] = useState(false);
  return (
    <article className="alert">
      <header>
        <div>
          <p className="person-name">{personName(alert.resident)} <span className="muted">{t("room")} {alert.resident.room}</span></p>
          <German as="h3">{alert.title}</German>
        </div>
        <Severity level={alert.severity} />
      </header>
      <ul lang="de">{alert.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
      {!alert.still_present && !alert.acknowledged_at && <p className="muted">{t("noLongerPresent")}</p>}
      {alert.acknowledged_at ? (
        <p className="handled">
          <strong>{alert.response}</strong>
          <span className="muted">{t("handledBy", { name: alert.acknowledged_by ?? "" })}, {formatDate(alert.acknowledged_at, language, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span>
        </p>
      ) : (
        <Respond alert={alert} onHandled={onHandled} />
      )}
      <footer>
        <button type="button" className="link" aria-expanded={open} onClick={() => setOpen(!open)}>{t("basedOn")}</button>
        <a className="link" href={`#/residents/${alert.resident.id}`}>{t("toResident")}</a>
      </footer>
      {open && <Evidence id={alert.id} />}
    </article>
  );
}

export function Alerts({ onChange }: { onChange: () => void }) {
  const { user } = useApp();
  const { t } = useText();
  const [handled, setHandled] = useState(false);
  const { data, error, loading, reload } = useLoad(String(handled), () => api.alerts(handled));
  if (!user.risk_module_enabled) {
    return <main><h1>{t("alerts")}</h1><Empty title={t("riskOff")}>{t("riskOffWhy")}</Empty></main>;
  }
  return (
    <main>
      <h1>{t("alerts")}</h1>
      <p className="muted hint">{t("advisory")}</p>
      <div className="segments" role="group">
        <button type="button" aria-pressed={!handled} onClick={() => setHandled(false)}>{t("openAlerts")}</button>
        <button type="button" aria-pressed={handled} onClick={() => setHandled(true)}>{t("handledAlerts")}</button>
      </div>
      {error && <ErrorNote error={error} retry={reload} />}
      {data?.length === 0 && !loading && (handled ? <Empty title={t("noHandled")} /> : <Empty title={t("noAlerts")}>{t("noAlertsWhy")}</Empty>)}
      <div className={`alerts ${loading ? "stale" : ""}`}>
        {data?.map((alert) => (
          <AlertCard key={alert.id} alert={alert} onHandled={() => {
            reload();
            onChange();
          }} />
        ))}
      </div>
    </main>
  );
}

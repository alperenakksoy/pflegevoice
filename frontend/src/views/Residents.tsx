import { useState } from "react";
import { Empty, ErrorNote, useApp } from "../components/common";
import { DayHeading, RecordCard } from "../components/RecordCard";
import { Icon } from "../components/Icon";
import { LineChart, type Series } from "../components/LineChart";
import { SpokenLanguagePicker } from "../components/SpokenLanguage";
import { api } from "../lib/api";
import { dayOffset, findField, formatDate, formatTime, formatValue } from "../lib/format";
import { useText } from "../lib/i18n";
import { errorKey, useLoad } from "../lib/load";
import { navigate } from "../lib/router";
import type { CareRecord, Resident, TrendPoint } from "../lib/types";
import { Severity } from "../components/Severity";

export function DictateBar({ residentId }: { residentId?: string }) {
  const { t } = useText();
  const target = residentId ? `/${residentId}` : "";
  return (
    <div className="dictate-bar">
      <SpokenLanguagePicker />
      <div className="dictate-actions">
        <button type="button" className="button voice big" onClick={() => navigate(`/dictate${target}`)}>
          <Icon name="mic" size={28} />
          {t("dictate")}
        </button>
        <button type="button" className="button square" aria-label={t("type")} title={t("type")} onClick={() => navigate(`/type${target}`)}>
          <Icon name="keyboard" size={26} />
        </button>
      </div>
    </div>
  );
}

export function ResidentList({ residents }: { residents: Resident[] }) {
  const { user } = useApp();
  const { t, language } = useText();
  const when = (iso: string) => {
    const offset = dayOffset(iso);
    if (offset > 1) return formatDate(iso, language, { day: "numeric", month: "short" });
    return `${t(offset === 0 ? "today" : "yesterday")}, ${formatTime(iso, language)}`;
  };
  return (
    <main>
      <h1>{t("residents")}</h1>
      <ul className="resident-list">
        {residents.map((r) => (
          <li key={r.id}>
            <a href={`#/residents/${r.id}`}>
              <span className="room"><span className="sr-only">{t("room")} </span>{r.room}</span>
              <span className="person">
                <span className="person-name"><bdi>{r.last_name}, {r.first_name}</bdi></span>
                <span className="muted">{r.last_entry_at ? when(r.last_entry_at) : t("noEntryYet")}</span>
              </span>
              {user.role === "manager" && r.alert_severity > 0 && <Severity level={r.alert_severity as 1 | 2 | 3} />}
            </a>
          </li>
        ))}
      </ul>
      <DictateBar />
    </main>
  );
}

function Records({ residentId }: { residentId: string }) {
  const { t } = useText();
  const { data, error, reload } = useLoad(residentId, () => api.records(residentId));
  const [older, setOlder] = useState<{ after: CareRecord[]; records: CareRecord[]; end: boolean } | null>(null);
  const [olderError, setOlderError] = useState<ReturnType<typeof errorKey> | null>(null);
  if (error && !data) return <ErrorNote error={error} retry={reload} />;
  if (!data) return <p className="muted">{t("loading")}</p>;
  if (data.length === 0) return <Empty title={t("noEntryYet")} />;
  // Older pages belong to the first page they were loaded after.
  const extra = older?.after === data ? older : null;
  const records = [...data, ...(extra?.records ?? [])];
  const hasMore = extra ? !extra.end : data.length === 50;

  const more = async () => {
    setOlderError(null);
    try {
      const next = await api.records(residentId, records.at(-1)?.occurred_at);
      setOlder({ after: data, records: [...(extra?.records ?? []), ...next], end: next.length < 50 });
    } catch (e) {
      setOlderError(errorKey(e));
    }
  };
  return (
    <div className="records">
      {records.map((record, i) => {
        const previous = records[i - 1];
        const newDay = !previous || dayOffset(previous.occurred_at) !== dayOffset(record.occurred_at);
        return (
          <div key={record.id}>
            {newDay && <DayHeading iso={record.occurred_at} />}
            <RecordCard record={record} onAmended={reload} />
          </div>
        );
      })}
      {olderError && <ErrorNote error={olderError} />}
      {hasMore && <button type="button" className="button quiet" onClick={() => void more()}>{t("loadMore")}</button>}
    </div>
  );
}

const CHARTS = ["vital.puls", "vital.temperatur", "vital.gewicht", "schmerz.nrs", "vital.spo2", "vital.blutzucker", "vital.atemfrequenz"];

function Trends({ residentId }: { residentId: string }) {
  const { t, label, language } = useText();
  const { catalogue } = useApp();
  const [table, setTable] = useState(false);
  const { data, error, reload } = useLoad(residentId, () => api.trends(residentId));
  if (error && !data) return <ErrorNote error={error} retry={reload} />;
  if (!data) return <p className="muted">{t("loading")}</p>;

  const enough = (points: TrendPoint[] | undefined): points is TrendPoint[] => (points?.length ?? 0) > 1;
  const charts: { key: string; title: string; unit: string | null; series: Series[] }[] = [];
  const [systolic, diastolic] = [data["vital.rr_sys"], data["vital.rr_dia"]];
  if (enough(systolic) && enough(diastolic)) {
    charts.push({ key: "rr", title: t("bloodPressure"), unit: "mmHg", series: [{ name: t("systolic"), points: systolic }, { name: t("diastolic"), points: diastolic }] });
  }
  for (const path of CHARTS) {
    const points = data[path];
    const found = findField(catalogue, path);
    if (enough(points) && found) {
      const title = label(found.field.labels);
      charts.push({ key: path, title, unit: found.field.unit, series: [{ name: title, points }] });
    }
  }
  if (charts.length === 0) return <Empty title={t("noTrends")} />;

  const rows = ["vital.rr_sys", "vital.rr_dia", ...CHARTS]
    .flatMap((path) => (data[path] ?? []).map((p) => ({ ...p, path })))
    .sort((a, b) => b.at.localeCompare(a.at));
  return (
    <>
      <button type="button" className="link" onClick={() => setTable(!table)}>{t(table ? "showChart" : "showTable")}</button>
      {table ? (
        <div className="table-scroll">
          <table>
            <tbody>
              {rows.map((r) => {
                const found = findField(catalogue, r.path);
                return found && (
                  <tr key={r.record_id + r.path}>
                    <td className="nowrap">{formatDate(r.at, language, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false })}</td>
                    <th scope="row">{label(found.field.labels)}</th>
                    <td className="number"><bdi>{formatValue(found.field, r.value)}</bdi></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="charts">{charts.map((c) => <LineChart key={c.key} title={c.title} unit={c.unit} series={c.series} />)}</div>
      )}
    </>
  );
}

export function ResidentPage({ resident }: { resident: Resident }) {
  const { t, language } = useText();
  const [tab, setTab] = useState<"entries" | "trends">("entries");
  return (
    <main>
      <header className="page-bar">
        <a className="icon-button" href="#/" aria-label={t("back")}><Icon name="back" /></a>
        <div>
          <h1 className="person-name"><bdi>{resident.salutation} {resident.first_name} {resident.last_name}</bdi></h1>
          <p className="muted">
            {t("room")} {resident.room}, {t("born")} {formatDate(resident.birth_date, language, { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" })}
          </p>
        </div>
      </header>
      <div className="segments" role="group">
        {(["entries", "trends"] as const).map((name) => (
          <button key={name} type="button" aria-pressed={tab === name} onClick={() => setTab(name)}>{t(name)}</button>
        ))}
      </div>
      {tab === "entries" ? <Records residentId={resident.id} /> : <Trends residentId={resident.id} />}
      <DictateBar residentId={resident.id} />
    </main>
  );
}

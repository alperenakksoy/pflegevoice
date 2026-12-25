import { useEffect, useRef, useState } from "react";
import { ErrorNote, useApp } from "../components/common";
import { FieldsEditor } from "../components/FieldsEditor";
import { Icon } from "../components/Icon";
import { ReportEditor, useReport } from "../components/Report";
import { personName, toLocalInput } from "../lib/format";
import { type StringKey, useText } from "../lib/i18n";
import { errorKey } from "../lib/load";
import type { CareRecord, Draft, RecordFields, Resident } from "../lib/types";

interface Props {
  draft: Draft;
  note: string;
  noteLanguage: string;
  resident: Resident;
  residents: Resident[];
  startedAt: Date;
  onChangeResident: (id: string | null) => void;
  onCorrectNote: () => void;
  onSave: (content: { narrative: string; fields: RecordFields; occurred_at: string }) => Promise<CareRecord>;
}

export function Review({ draft, note, noteLanguage, resident, residents, startedAt, onChangeResident, onCorrectNote, onSave }: Props) {
  const { user } = useApp();
  const { t } = useText();
  const report = useReport(draft.narrative, draft.fields);
  const { narrative, fields } = report;
  const [time, setTime] = useState(toLocalInput(startedAt));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<StringKey | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);

  const other = residents.find((r) => r.id === draft.other_resident);
  // Warnings that belong to no single field. A missing number is settled once it was added.
  const general = draft.hints.filter((h) => h.code !== "not_mentioned" && h.field === null && !(h.code === "number_missing" && h.value && narrative.includes(h.value)));
  const latest = toLocalInput(new Date());

  const save = async () => {
    setError(null);
    if (report.open.length > 0) {
      setError(await report.adapt());
      return;
    }
    setSaving(true);
    try {
      await onSave({ narrative, fields, occurred_at: new Date(time).toISOString() });
    } catch (e) {
      setError(errorKey(e));
      setSaving(false);
    }
  };

  return (
    <form className="review" onSubmit={(e) => {
      e.preventDefault();
      void save();
    }}>
      <h1 ref={heading} tabIndex={-1}>{t("review")}</h1>

      <div className="review-person">
        <div>
          <p className="person-name"><bdi>{personName(resident)}</bdi></p>
          <p className="muted">{t("room")} {resident.room}</p>
        </div>
        <button type="button" className="button quiet" onClick={() => onChangeResident(null)}>{t("change")}</button>
      </div>
      {other && (
        <div className="attention" role="alert">
          <p><Icon name="warning" />{t("otherPerson", { name: personName(other) })}</p>
          <button type="button" className="button" onClick={() => onChangeResident(other.id)}>{t("switchTo", { name: personName(other) })}</button>
        </div>
      )}
      {general.length > 0 && (
        <div className="attention">
          {general.map((h) => (
            <p key={h.code + h.value}><Icon name="warning" />{h.code !== "not_mentioned" && t(h.code, { value: h.value ?? "", name: personName(resident) })}</p>
          ))}
        </div>
      )}

      <ReportEditor id="report" report={report} noteLanguage={noteLanguage} />

      <FieldsEditor fields={fields} hints={draft.hints} onChange={report.setFields} />

      <section className="when">
        <label htmlFor="time"><h2>{t("time")}</h2></label>
        <input id="time" type="datetime-local" value={time} max={latest} required onChange={(e) => setTime(e.target.value)} />
      </section>

      <section className="said">
        <h2>{t("youSaid")}</h2>
        <p lang={noteLanguage || undefined} dir="auto">{note}</p>
        <button type="button" className="link" onClick={onCorrectNote}>{t("correctNote")}</button>
      </section>

      <div className="confirm-bar">
        {error && <ErrorNote error={error} />}
        <button type="submit" className="button primary big" disabled={saving || report.adapting || !narrative.trim()}>
          {report.open.length === 0 && <Icon name="check" size={26} />}
          {t(report.adapting ? "adapting" : report.open.length > 0 ? "adaptReport" : "confirm")}
        </button>
        <p className="muted">{t("notSavedYet", { name: user.name })}</p>
      </div>
    </form>
  );
}

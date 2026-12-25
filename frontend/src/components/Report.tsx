import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import { direction, languageName, type StringKey, useText } from "../lib/i18n";
import { errorKey } from "../lib/load";
import { alignSides, followReport } from "../lib/report";
import type { RecordFields } from "../lib/types";
import { useFieldName } from "./FieldsEditor";
import { Icon } from "./Icon";

/** The German text translated back, so the nurse can check what they sign. */
function BackTranslation({ narrative, language }: { narrative: string; language: string }) {
  const { t } = useText();
  const [asked, setAsked] = useState(narrative);
  const [result, setResult] = useState<{ of: string; text?: string; error?: StringKey }>({ of: "" });

  useEffect(() => {
    const controller = new AbortController();
    api.backTranslate(asked, language, controller.signal).then(
      ({ text }) => setResult({ of: asked, text }),
      (error: unknown) => controller.signal.aborted || setResult({ of: asked, error: errorKey(error) }),
    );
    return () => controller.abort();
  }, [asked, language]);

  const loading = result.of !== asked;
  const outdated = !loading && asked !== narrative;
  return (
    <section className="back-translation" aria-live="polite">
      <h2>{t("meansInYours")} <span className="muted">{languageName(language)}</span></h2>
      {loading && <p className="muted">{t("translating")}</p>}
      {!loading && result.text && <p lang={language} dir={direction(language)} className={outdated ? "outdated" : ""}>{result.text}</p>}
      {!loading && result.error && <p>{t(result.error)}</p>}
      {(outdated || result.error) && !loading && narrative.trim() && (
        <button type="button" className="button quiet" onClick={() => {
          setResult({ of: "" });
          setAsked(narrative);
        }}>
          {t("translateAgain")}
        </button>
      )}
    </section>
  );
}

/** Report text and single values that are edited side by side but must say the same. */
export function useReport(narrativeAtStart: string, fieldsAtStart: RecordFields) {
  // The last state in which text and values agreed. The shown text is derived from it.
  const [base, setBase] = useState({ narrative: narrativeAtStart, fields: fieldsAtStart });
  const [fields, setFields] = useState(fieldsAtStart);
  const [revision, setRevision] = useState(0);
  const [adapting, setAdapting] = useState(false);
  const { report: narrative, open } = useMemo(() => followReport(base.narrative, base.fields, fields), [base, fields]);

  return {
    narrative,
    fields,
    /** Changed values the text still contradicts. */
    open,
    adapting,
    revision,
    setFields: (next: RecordFields) => setFields(alignSides(fields, next)),
    /** Whoever edits the text has decided what it says. */
    setNarrative: (text: string) => setBase({ narrative: text, fields }),
    /** Has the sentence rewritten. If that fails, the text stays and the person decides. */
    adapt: async (): Promise<StringKey | null> => {
      setAdapting(true);
      try {
        const revised = await api.reviseReport({ narrative, before: base.fields, after: fields, changed: open });
        setBase({ narrative: revised.narrative, fields });
        setRevision((n) => n + 1);
        return null;
      } catch {
        setBase({ narrative, fields });
        return "report_not_adapted";
      } finally {
        setAdapting(false);
      }
    },
  };
}

export function ReportEditor({ id, report, noteLanguage }: { id: string; report: ReturnType<typeof useReport>; noteLanguage: string }) {
  const { t, language } = useText();
  const fieldName = useFieldName();
  const ownLanguage = language !== "de" ? language : noteLanguage && noteLanguage !== "de" ? noteLanguage : null;
  return (
    <>
      <section className="report">
        <label htmlFor={id}><h2>{t("germanReport")}</h2></label>
        <textarea id={id} lang="de" dir="ltr" value={report.narrative} maxLength={4000} required disabled={report.adapting} onChange={(e) => report.setNarrative(e.target.value)} />
        {report.open.length > 0 && (
          <div className="attention" role="status">
            <p><Icon name="warning" />{t("reportBehind", { fields: report.open.map(fieldName).join(", ") })}</p>
          </div>
        )}
      </section>
      {ownLanguage && <BackTranslation key={report.revision} narrative={report.narrative} language={ownLanguage} />}
    </>
  );
}

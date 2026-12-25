import { useState } from "react";
import { findField, formatNumber, formatValue, parseNumber, withField } from "../lib/format";
import { useText } from "../lib/i18n";
import type { FieldSpec, FieldValue, Hint, RecordFields } from "../lib/types";
import { useApp } from "./common";
import { Icon } from "./Icon";

export function useFieldName() {
  const { catalogue } = useApp();
  const { label } = useText();
  return (path: string) => {
    const found = findField(catalogue, path);
    return found ? label(found.field.labels) : path;
  };
}

function ValueInput({ spec, value, id, focus, onChange }: { spec: FieldSpec; value: FieldValue | undefined; id: string; focus: boolean; onChange: (value: FieldValue | null) => void }) {
  const { language, label } = useText();
  const written = value === undefined ? "" : typeof value === "number" ? formatNumber(value) : value;
  const [typed, setTyped] = useState(written);
  // What was typed stays as typed ("36," on the way to "36,8"), unless the value was changed from elsewhere.
  const agrees = spec.kind === "number" ? parseNumber(typed) === (value ?? null) : typed.trim() === written;
  const text = agrees ? typed : written;

  if (spec.kind === "choice") {
    return (
      <select id={id} autoFocus={focus} value={value ?? ""} onChange={(e) => onChange(e.target.value || null)}>
        {value === undefined && <option value="" />}
        {spec.choices.map((choice) => (
          <option key={choice.value} value={choice.value}>
            {language === "de" ? choice.value : `${choice.value} (${label(choice.labels)})`}
          </option>
        ))}
      </select>
    );
  }
  if (spec.kind === "text") {
    return (
      <input id={id} type="text" lang="de" dir="ltr" autoFocus={focus} maxLength={500} value={text}
        onChange={(e) => {
          setTyped(e.target.value);
          onChange(e.target.value.trim() || null);
        }}
      />
    );
  }
  const invalid = text !== "" && parseNumber(text) === null;
  return (
    <span className="number-input" dir="ltr">
      <input id={id} type="text" inputMode="decimal" autoFocus={focus} value={text} aria-invalid={invalid}
        onChange={(e) => {
          setTyped(e.target.value);
          onChange(parseNumber(e.target.value));
        }}
      />
      {spec.unit && <span>{spec.unit}</span>}
    </span>
  );
}

/** Every documented value as an input, warnings next to the value they concern. */
export function FieldsEditor({ fields, hints, onChange }: { fields: RecordFields; hints: Hint[]; onChange: (fields: RecordFields) => void }) {
  const { catalogue } = useApp();
  const { t, label } = useText();
  const fieldName = useFieldName();
  // Rows stay in place while their value is empty; otherwise a field would
  // vanish under the nurse's finger when they clear it to type a new value.
  const [rows, setRows] = useState<string[]>(() => Object.entries(fields).flatMap(([s, values]) => Object.keys(values).map((k) => `${s}.${k}`)));
  const [added, setAdded] = useState<string | null>(null);
  const [atStart] = useState(fields);

  const add = (path: string) => {
    setRows((old) => [...old, path]);
    setAdded(path);
  };
  const remove = (path: string) => {
    setRows((old) => old.filter((row) => row !== path));
    onChange(withField(fields, path, null));
  };
  const sections = catalogue.filter((s) => rows.some((row) => row.startsWith(`${s.key}.`)));

  return (
    <section className="fields" aria-label={t("details")}>
      <h2>{t("details")}</h2>
      {sections.length === 0 && <p className="muted">{t("noDetails")}</p>}
      {sections.map((section) => {
        const missing = hints.filter((h) => h.code === "not_mentioned" && h.field?.startsWith(`${section.key}.`) && !rows.includes(h.field));
        return (
          <fieldset key={section.key}>
            <legend>{label(section.labels)}</legend>
            {section.fields.map((spec) => {
              const path = `${section.key}.${spec.key}`;
              if (!rows.includes(path)) return null;
              const value = fields[section.key]?.[spec.key];
              // A warning is about the value the model wrote. Once it is changed, it is settled.
              const warnings = hints.filter((h) => h.field === path && h.code !== "not_mentioned" && (h.value === null ? value === atStart[section.key]?.[spec.key] : h.value === String(value)));
              return (
                <div key={path} className={`field-row ${warnings.length ? "doubtful" : ""}`}>
                  <label htmlFor={path}>{label(spec.labels)}</label>
                  <ValueInput id={path} spec={spec} value={value} focus={added === path} onChange={(v) => onChange(withField(fields, path, v))} />
                  <button type="button" className="icon-button" aria-label={`${t("remove")}: ${label(spec.labels)}`} onClick={() => remove(path)}>
                    <Icon name="close" size={18} />
                  </button>
                  {warnings.map((h) => (
                    <p key={h.code} className="field-warning">
                      <Icon name="warning" size={18} />
                      {h.code !== "not_mentioned" && t(h.code, { field: fieldName(path), value: value === undefined ? "" : formatValue(spec, value) })}
                    </p>
                  ))}
                </div>
              );
            })}
            {missing.length > 0 && (
              <div className="missing">
                <p>{t("notMentioned")}</p>
                {missing.map((h) => h.field && (
                  <button key={h.field} type="button" className="chip" onClick={() => add(h.field ?? "")}>
                    <Icon name="plus" size={16} />
                    {fieldName(h.field)}
                  </button>
                ))}
              </div>
            )}
          </fieldset>
        );
      })}
      <label className="add-field">
        <span className="sr-only">{t("addDetail")}</span>
        <select value="" onChange={(e) => add(e.target.value)}>
          <option value="">{t("addDetail")}</option>
          {catalogue.map((section) => (
            <optgroup key={section.key} label={label(section.labels)}>
              {section.fields.filter((f) => !rows.includes(`${section.key}.${f.key}`)).map((f) => (
                <option key={f.key} value={`${section.key}.${f.key}`}>{label(f.labels)}</option>
              ))}
            </optgroup>
          ))}
        </select>
      </label>
    </section>
  );
}

/** Read-only values of a stored record. */
export function FieldsList({ fields }: { fields: RecordFields }) {
  const { catalogue } = useApp();
  const { label, language } = useText();
  const entries = catalogue.flatMap((section) =>
    section.fields.flatMap((spec) => {
      const value = fields[section.key]?.[spec.key];
      return value === undefined ? [] : [{ section, spec, value }];
    }),
  );
  if (entries.length === 0) return null;
  return (
    <dl className="values">
      {entries.map(({ section, spec, value }) => {
        const meaning = language === "de" ? undefined : spec.choices.find((c) => c.value === value)?.labels[language];
        return (
          <div key={`${section.key}.${spec.key}`}>
            <dt>{label(spec.labels)}</dt>
            <dd>
              <bdi lang="de">{formatValue(spec, value)}</bdi>
              {meaning && <span className="meaning"> {meaning}</span>}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

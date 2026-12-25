import { useCallback, useEffect, useRef, useState } from "react";
import { ErrorNote, useApp } from "../components/common";
import { Icon } from "../components/Icon";
import { api } from "../lib/api";
import { personName } from "../lib/format";
import { type StringKey, useText } from "../lib/i18n";
import { errorKey } from "../lib/load";
import type { Recording as RecordingResult } from "../lib/recorder";
import { guardLeaving, navigate } from "../lib/router";
import type { Draft, Resident } from "../lib/types";
import { spokenLanguage } from "../components/SpokenLanguage";
import { Recording } from "./Recording";
import { Review } from "./Review";

type Step =
  | { name: "recording" }
  | { name: "typing"; error?: StringKey }
  | { name: "transcribing" }
  | { name: "choosing"; mentioned: string[] }
  | { name: "writing" }
  | { name: "review"; draft: Draft };

/** From speaking to a confirmed record. Until confirmation everything lives only in this component. */
export function Dictation({ residentId, residents, typed }: { residentId: string | null; residents: Resident[]; typed: boolean }) {
  const { user, notify } = useApp();
  const { t } = useText();
  const [step, setStep] = useState<Step>(typed ? { name: "typing" } : { name: "recording" });
  const [note, setNote] = useState("");
  const [noteLanguage, setNoteLanguage] = useState(() => spokenLanguage(user));
  const [spoken, setSpoken] = useState(false);
  const [chosen, setChosen] = useState(residentId);
  const [startedAt] = useState(() => new Date());

  const request = useRef<AbortController | null>(null);
  const seconds = useRef({ dictation: 0, waiting: 0, review: 0 });
  // Null while the recorder measures for itself.
  const phase = useRef<{ kind: "dictation" | "waiting" | "review"; since: number } | null>(null);
  const measure = useCallback((next: "dictation" | "waiting" | "review" | null) => {
    const now = performance.now();
    if (phase.current) seconds.current[phase.current.kind] += (now - phase.current.since) / 1000;
    phase.current = next && { kind: next, since: now };
  }, []);

  useEffect(() => {
    if (typed) measure("dictation");
    return () => request.current?.abort();
  }, [typed, measure]);

  const unsaved = note.trim() !== "";
  const saved = useRef(false);
  useEffect(() => guardLeaving(() => (unsaved && !saved.current ? t("discardQuestion") : null)), [unsaved, t]);

  const newRequest = () => {
    request.current?.abort();
    request.current = new AbortController();
    return request.current.signal;
  };

  const write = async (id: string, text: string, language: string, fromSpeech: boolean) => {
    const signal = newRequest();
    setStep({ name: "writing" });
    measure("waiting");
    try {
      const draft = await api.draft({ resident_id: id, note: text, language, spoken: fromSpeech }, signal);
      setStep({ name: "review", draft });
      measure("review");
    } catch (error) {
      if (signal.aborted) return;
      setStep({ name: "typing", error: errorKey(error) });
      measure("dictation");
    }
  };

  const transcribe = async ({ audio, seconds: length }: RecordingResult) => {
    const signal = newRequest();
    seconds.current.dictation += length;
    setSpoken(true);
    setStep({ name: "transcribing" });
    measure("waiting");
    try {
      const heard = await api.transcribe(audio, noteLanguage, signal);
      setNote(heard.note);
      setNoteLanguage(heard.language);
      const about = chosen ?? (heard.mentioned.length === 1 ? (heard.mentioned[0] ?? null) : null);
      // Unclear, or the note names someone other than the selected resident:
      // ask now, before anything is written about the wrong person.
      if (!about || (heard.mentioned.length > 0 && !heard.mentioned.includes(about))) {
        setStep({ name: "choosing", mentioned: chosen ? [...heard.mentioned, chosen] : heard.mentioned });
        measure("review");
        return;
      }
      setChosen(about);
      await write(about, heard.note, heard.language, true);
    } catch (error) {
      if (signal.aborted) return;
      setStep({ name: "typing", error: errorKey(error) });
      measure("dictation");
    }
  };

  const choose = (id: string) => {
    setChosen(id);
    void write(id, note, noteLanguage, spoken);
  };
  const leave = () => {
    if (residentId) navigate(`/residents/${residentId}`);
    else navigate("/");
  };
  const resident = residents.find((r) => r.id === chosen);

  if (step.name === "recording") {
    return (
      <Recording withName={!residentId} onCancel={leave} onDone={(result) => void transcribe(result)}
        onBlocked={() => {
          setStep({ name: "typing", error: "microphone_blocked" });
          measure("dictation");
        }}
      />
    );
  }

  return (
    <main className="dictation">
      <header className="page-bar">
        <button type="button" className="icon-button" onClick={leave} aria-label={t("cancel")}><Icon name="close" /></button>
        {resident && step.name !== "review" && step.name !== "choosing" && <p className="person-name"><bdi>{personName(resident)}</bdi></p>}
      </header>

      {step.name === "typing" && (
        <form className="typing" onSubmit={(e) => {
          e.preventDefault();
          if (chosen) void write(chosen, note, noteLanguage, spoken);
          else setStep({ name: "choosing", mentioned: [] });
        }}>
          {step.error && <ErrorNote error={step.error} />}
          <label htmlFor="note">{t("yourNote")}</label>
          <textarea id="note" dir="auto" autoFocus maxLength={4000} value={note} placeholder={t("example")}
            onChange={(e) => {
              setNote(e.target.value);
              // Typed text may be in another language than the one set for speaking.
              if (!spoken) setNoteLanguage("");
            }}
          />
          <button type="submit" className="button primary big" disabled={note.trim().length < 2}>{t("createRecord")}</button>
        </form>
      )}

      {(step.name === "transcribing" || step.name === "writing") && (
        <div className="working">
          <div className="working-mark" aria-hidden="true"><i /><i /><i /><b /><b /><b /></div>
          <p role="status" className="working-text">{t(step.name)}</p>
          {step.name === "writing" && (
            <section className="said">
              <h2>{t("youSaid")}</h2>
              <p lang={noteLanguage || undefined} dir="auto">{note}</p>
              <button type="button" className="link" onClick={() => {
                request.current?.abort();
                setStep({ name: "typing" });
                measure("dictation");
              }}>{t("correctNote")}</button>
            </section>
          )}
        </div>
      )}

      {step.name === "choosing" && (
        <div className="choosing">
          <h1>{t("whoIsIt")}</h1>
          <section className="said"><p lang={noteLanguage || undefined} dir="auto">{note}</p></section>
          <ul className="choice-list">
            {[...residents].sort((a, b) => Number(step.mentioned.includes(b.id)) - Number(step.mentioned.includes(a.id))).map((r) => (
              <li key={r.id}>
                <button type="button" className={step.mentioned.includes(r.id) ? "likely" : ""} onClick={() => choose(r.id)}>
                  <span className="person-name"><bdi>{r.last_name}, {r.first_name}</bdi></span>
                  <span className="muted">{t("room")} {r.room}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {step.name === "review" && resident && (
        <Review key={step.draft.token} draft={step.draft} note={note} noteLanguage={noteLanguage} resident={resident} residents={residents} startedAt={startedAt}
          onChangeResident={(id) => (id ? choose(id) : setStep({ name: "choosing", mentioned: [] }))}
          onCorrectNote={() => {
            setStep({ name: "typing" });
            measure("dictation");
          }}
          onSave={async (content) => {
            measure("review");
            const { dictation, waiting, review } = seconds.current;
            const record = await api.confirm({ token: step.draft.token, ...content, dictation_seconds: dictation, waiting_seconds: waiting, review_seconds: review });
            saved.current = true;
            notify(t("saved", { name: personName(resident) }));
            navigate(`/residents/${resident.id}`);
            return record;
          }}
        />
      )}
    </main>
  );
}

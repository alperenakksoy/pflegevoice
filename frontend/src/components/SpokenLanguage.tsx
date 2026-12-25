import { useState } from "react";
import { SPOKEN_LANGUAGES, useText } from "../lib/i18n";
import type { User } from "../lib/types";
import { useApp } from "./common";

const storageKey = (user: User) => `pv.spoken.${user.id}`;

/** The language this nurse dictates in. "" means: detect it. Ward phones are shared, so it is kept per person. */
export function spokenLanguage(user: User): string {
  return localStorage.getItem(storageKey(user)) ?? user.language;
}

export function SpokenLanguagePicker() {
  const { user } = useApp();
  const { t } = useText();
  const [value, setValue] = useState(() => spokenLanguage(user));
  return (
    <label className="spoken-language">
      <span>{t("iSpeak")}</span>
      <select value={value} onChange={(e) => {
        localStorage.setItem(storageKey(user), e.target.value);
        setValue(e.target.value);
      }}>
        {SPOKEN_LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
        <option value="">{t("anyLanguage")}</option>
      </select>
    </label>
  );
}

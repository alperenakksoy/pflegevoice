import { useCallback, useEffect, useState } from "react";
import { AppProvider, ErrorNote } from "./components/common";
import { Icon } from "./components/Icon";
import { Dictation } from "./dictation/Dictation";
import { ApiError, api, setSignedOutHandler } from "./lib/api";
import { direction, LanguageContext, type StringKey, UI_LANGUAGES, useText } from "./lib/i18n";
import { errorKey, useLoad } from "./lib/load";
import { navigate, useRoute } from "./lib/router";
import type { UiLanguage, User } from "./lib/types";
import { Alerts } from "./views/Alerts";
import { LanguagePicker, Login, Wordmark } from "./views/Login";
import { Pilot } from "./views/Pilot";
import { ResidentList, ResidentPage } from "./views/Residents";
import { Search } from "./views/Search";
import { Standards } from "./views/Standards";

function browserLanguage(): UiLanguage {
  const wanted = navigator.languages.map((l) => (l.startsWith("fil") ? "tl" : l.slice(0, 2)));
  return UI_LANGUAGES.find((l) => wanted.includes(l.code))?.code ?? "de";
}

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [visitorLanguage, setVisitorLanguage] = useState(browserLanguage);
  const [start, setStart] = useState<"loading" | "ready" | StringKey>("loading");
  const language = user?.language ?? visitorLanguage;

  const begin = useCallback(() => {
    api.me().then(
      (me) => {
        setUser(me);
        setStart("ready");
      },
      (error: unknown) => setStart(error instanceof ApiError && error.status === 401 ? "ready" : errorKey(error)),
    );
  }, []);
  useEffect(begin, [begin]);
  useEffect(() => setSignedOutHandler(() => setUser(null)), []);
  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = direction(language);
  }, [language]);

  const signOut = () => {
    api.logout().finally(() => {
      navigate("/");
      setUser(null);
    });
  };
  const changeLanguage = (next: UiLanguage) => {
    if (!user) return;
    setUser({ ...user, language: next });
    void api.setLanguage(next).catch(() => undefined); // works for this session even if not saved
  };

  return (
    <LanguageContext value={language}>
      {start === "loading" ? null : start !== "ready" ? (
        <main><ErrorNote error={start} retry={begin} /></main>
      ) : user ? (
        // A new key for every person: nothing of the previous one stays in memory.
        <SignedIn key={user.id} user={user} onSignOut={signOut} onLanguage={changeLanguage} />
      ) : (
        <Login onSignedIn={setUser} onLanguage={setVisitorLanguage} />
      )}
    </LanguageContext>
  );
}

function SignedIn({ user, onSignOut, onLanguage }: { user: User; onSignOut: () => void; onLanguage: (language: UiLanguage) => void }) {
  const { t, language } = useText();
  const [view = "", id] = useRoute();
  const [message, setMessage] = useState<string | null>(null);
  // Dictating changes "last entry", so the list is fetched again when it is left.
  const dictating = view === "dictate" || view === "type";
  const catalogue = useLoad("catalogue", api.catalogue);
  const residents = useLoad(`residents-${dictating}`, api.residents);

  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => setMessage(null), 4000);
    return () => clearTimeout(timer);
  }, [message]);
  useEffect(() => {
    window.scrollTo(0, 0); // braces matter: newer browsers return a promise here
  }, [view, id]);

  const failed = (!catalogue.data && catalogue.error) || (!residents.data && residents.error);
  if (failed) {
    return <main><ErrorNote error={failed} retry={() => {
      catalogue.reload();
      residents.reload();
    }} /></main>;
  }
  if (!catalogue.data || !residents.data) return <main><p className="muted">{t("loading")}</p></main>;

  const resident = residents.data.find((r) => r.id === id);
  const links: [string, StringKey][] = user.role === "manager"
    ? [["", "residents"], ["alerts", "alerts"], ["search", "search"], ["pilot", "pilot"], ["standards", "standards"]]
    : [["", "residents"], ["search", "search"]];

  let page;
  if (dictating) page = <Dictation key={`${view}-${id}`} residentId={resident?.id ?? null} residents={residents.data} typed={view === "type"} />;
  else if (view === "residents" && resident) page = <ResidentPage key={resident.id} resident={resident} />;
  else if (view === "search") page = <Search />;
  else if (view === "alerts" && user.role === "manager") page = <Alerts onChange={residents.reload} />;
  else if (view === "pilot" && user.role === "manager") page = <Pilot />;
  else if (view === "standards" && user.role === "manager") page = <Standards />;
  else page = <ResidentList residents={residents.data} />;

  return (
    <AppProvider value={{ user, catalogue: catalogue.data, notify: setMessage }}>
      {!dictating && (
        <header className="app-bar">
          {user.is_demo && <p className="demo-note">{t("demo")}</p>}
          <div className="app-bar-row">
            <Wordmark />
            <span className="where muted"><bdi>{user.ward}</bdi></span>
            <LanguagePicker value={language} onChange={onLanguage} />
            <button type="button" className="link" onClick={onSignOut}>{t("signOut")}</button>
          </div>
          <nav>
            {links.map(([path, name]) => (
              <a key={path} href={`#/${path}`} aria-current={view === path || (path === "" && view === "residents") ? "page" : undefined}>{t(name)}</a>
            ))}
          </nav>
        </header>
      )}
      {page}
      <div className="toast-area" role="status">
        {message && <p className="toast"><Icon name="check" size={20} />{message}</p>}
      </div>
    </AppProvider>
  );
}

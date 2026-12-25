import { useCallback, useEffect, useRef, useState } from "react";
import { Icon } from "../components/Icon";
import { useText } from "../lib/i18n";
import { type Recording as Result, useRecorder } from "../lib/recorder";

export function Recording({ withName, onDone, onBlocked, onCancel }: { withName: boolean; onDone: (result: Result) => void; onBlocked: () => void; onCancel: () => void }) {
  const { t } = useText();
  const [stopping, setStopping] = useState(false);
  const finish = useRef<() => void>(() => undefined);
  const { start, stop, levels, seconds, bars } = useRecorder(useCallback(() => finish.current(), []));

  const done = async () => {
    if (stopping) return;
    setStopping(true);
    const result = await stop();
    if (result) onDone(result);
  };
  useEffect(() => {
    finish.current = () => void done();
  });

  const blocked = useRef(onBlocked);
  useEffect(() => {
    start().catch(() => blocked.current());
  }, [start]);

  const clock = `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
  return (
    <div className="recording">
      <div className="recording-top">
        <p className="recording-state" role="status">{t("listening")}</p>
        <p className="recording-clock" dir="ltr">{clock}</p>
      </div>
      <div className="wave" aria-hidden="true">
        {Array.from({ length: bars }, (_, i) => {
          const level = levels[levels.length - bars + i] ?? 0;
          return <span key={i} style={{ blockSize: `${4 + level * 96}%` }} />;
        })}
      </div>
      <div className="recording-hint">
        {withName && <p className="strong">{t("sayName")}</p>}
        <p>{t("example")}</p>
      </div>
      <div className="recording-actions">
        <button type="button" className="button on-dark" onClick={onCancel}>{t("cancel")}</button>
        <button type="button" className="button voice big" onClick={() => void done()} disabled={stopping}>
          <Icon name="check" size={26} />
          {t("done")}
        </button>
      </div>
    </div>
  );
}

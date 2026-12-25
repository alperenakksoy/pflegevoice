import { useText } from "../lib/i18n";
import { Icon } from "./Icon";

const ICONS = { 1: "eye", 2: "warning", 3: "urgent" } as const;

export function Severity({ level }: { level: 1 | 2 | 3 }) {
  const { t } = useText();
  return (
    <span className={`severity level-${level}`}>
      <Icon name={ICONS[level]} size={18} />
      {t(`severity${level}`)}
    </span>
  );
}

import { withField } from "./format";
import type { FieldValue, RecordFields } from "./types";

/** Every way a German report may write this number: 1500, 1.500 or 36,8. */
function spellings(value: number): string[] {
  const plain = String(value).replace(".", ",");
  return [...new Set([plain, value.toLocaleString("de-DE"), String(value)])];
}

function occurrences(text: string, value: number): RegExpMatchArray[] {
  const options = spellings(value).map((s) => s.replaceAll(".", "\\."));
  return [...text.matchAll(new RegExp(`(?<![\\d.,])(?:${options.join("|")})(?!\\d|[.,]\\d)`, "g"))];
}

function replaceOnce(text: string, matches: RegExpMatchArray[], replacement: (found: string) => string): string | null {
  const [match, another] = matches;
  if (match?.index === undefined || another) return null;
  return text.slice(0, match.index) + replacement(match[0]) + text.slice(match.index + match[0].length);
}

const SIDE = /(?<!\p{L})[Ll]ink(?=(?:s|e[rnms]?)(?!\p{L}))|(?<!\p{L})[Rr]echt(?=(?:s|e[rnms]?)(?!\p{L}))/gu;
const OTHER_SIDE: Record<string, string> = { link: "recht", Link: "Recht", recht: "link", Recht: "Link" };

/** `text` with its only side word swapped, or null if it names the other side, both, or none. */
function swapSide(text: string, from: string): string | null {
  const sides = [...text.matchAll(SIDE)];
  return sides[0]?.[0].toLowerCase() === from.slice(0, -1) ? replaceOnce(text, sides, (found) => OTHER_SIDE[found] ?? found) : null;
}

const isSide = (value: FieldValue | undefined) => value === "links" || value === "rechts";

/** If the side of a wound is corrected, "pain: left leg" about the same leg is corrected with it. */
export function alignSides(before: RecordFields, after: RecordFields): RecordFields {
  const from = before.wunde?.seite;
  const to = after.wunde?.seite;
  const site = after.wunde?.lokalisation;
  if (!isSide(from) || !isSide(to) || from === to || !site) return after;
  const align = (value: FieldValue) =>
    typeof value === "string" && value.toLowerCase().includes(String(site).toLowerCase()) ? (swapSide(value, String(from)) ?? value) : value;
  return Object.fromEntries(
    Object.entries(after).map(([section, values]) => [section, Object.fromEntries(Object.entries(values).map(([key, value]) => [key, align(value)]))]),
  );
}

/** The report with one value changed, or null if a rule cannot tell where. */
function follow(report: string, path: string, before: FieldValue, after: FieldValue): string | null {
  if (typeof before === "number" && typeof after === "number") {
    return replaceOnce(report, occurrences(report, before), () => String(after).replace(".", ","));
  }
  if (path === "wunde.seite" && isSide(before) && isSide(after)) return swapSide(report, String(before));
  return null;
}

/**
 * Carries corrected values over into the German report.
 *
 * Someone who does not read German corrects a value and would not notice that
 * the sentence next to it still says the old one. What follows a clear rule is
 * changed at once; `open` lists the changes for which the text must be rewritten.
 * Added values are not in `open`: the report is then shorter, but not wrong.
 */
export function followReport(report: string, before: RecordFields, after: RecordFields): { report: string; open: string[] } {
  const open: string[] = [];
  // Texts that only followed the corrected side are covered by the rule for the side.
  const side = after.wunde?.seite;
  const aligned = side === undefined ? before : alignSides(before, withField(before, "wunde.seite", side));
  for (const [section, values] of Object.entries(before)) {
    for (const [key, old] of Object.entries(values)) {
      const path = `${section}.${key}`;
      const now = after[section]?.[key];
      if (now === old || (path !== "wunde.seite" && now === aligned[section]?.[key])) continue;
      const followed = now === undefined ? null : follow(report, path, old, now);
      if (followed === null) open.push(path);
      else report = followed;
    }
  }
  return { report, open };
}

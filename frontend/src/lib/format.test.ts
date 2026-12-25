import { describe, expect, it } from "vitest";
import { dayOffset, parseNumber, shiftOf, withField } from "./format";
import { translate } from "./i18n";

const at = (hour: number, minute = 0) => new Date(2026, 2, 20, hour, minute).toISOString();

describe("shiftOf", () => {
  it("changes at 6, 14 and 22 o'clock", () => {
    expect([5, 6, 13, 14, 21, 22, 0].map((h) => shiftOf(at(h)))).toEqual(["night", "early", "early", "late", "late", "night", "night"]);
  });
});

describe("parseNumber", () => {
  it("accepts comma and point", () => {
    expect(parseNumber("38,2")).toBe(38.2);
    expect(parseNumber(" 38.2 ")).toBe(38.2);
  });
  it("rejects everything else instead of guessing", () => {
    for (const text of ["", "38,", "1.200,5", "-3", "38 C", "1e3"]) expect(parseNumber(text)).toBeNull();
  });
});

describe("withField", () => {
  const fields = { wunde: { seite: "links" }, vital: { puls: 80 } };
  it("sets without touching the original", () => {
    expect(withField(fields, "wunde.geruch", "nein").wunde).toEqual({ seite: "links", geruch: "nein" });
    expect(fields.wunde).toEqual({ seite: "links" });
  });
  it("drops a section with its last field", () => {
    expect(withField(fields, "vital.puls", null)).toEqual({ wunde: { seite: "links" } });
  });
});

it("counts calendar days, not 24-hour periods", () => {
  expect(dayOffset(new Date(2026, 2, 19, 23, 50).toISOString(), new Date(2026, 2, 20, 0, 10))).toBe(1);
});

it("fills placeholders and falls back to German", () => {
  expect(translate("en", "switchTo", { name: "Herr Schmidt" })).toBe("Switch to Herr Schmidt");
  expect(translate("tr", "openAlerts")).toBe("Offen");
});

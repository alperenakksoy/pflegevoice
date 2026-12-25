import { expect, test } from "vitest";
import { alignSides, followReport } from "./report";

const text = "Wunde am linken Bein, 3 x 2,5 cm, leichte Rötung. Schmerz NRS 4/10. RR 152/88 mmHg.";
const before = { wunde: { seite: "links", laenge_cm: 3, breite_cm: 2.5, roetung: "leicht" }, schmerz: { nrs: 4 }, vital: { rr_sys: 152, rr_dia: 88 } };

test("a corrected number reaches the report", () => {
  expect(followReport(text, before, { ...before, schmerz: { nrs: 5 } })).toEqual({ report: text.replace("NRS 4", "NRS 5"), open: [] });
  expect(followReport(text, before, { ...before, vital: { rr_sys: 152, rr_dia: 78 } }).report).toContain("RR 152/78 mmHg");
  expect(followReport(text, before, { ...before, wunde: { ...before.wunde, breite_cm: 2 } }).report).toContain("3 x 2 cm");
});

test("a corrected side reaches the report in the right form", () => {
  expect(followReport(text, before, { ...before, wunde: { ...before.wunde, seite: "rechts" } })).toEqual({ report: text.replace("linken", "rechten"), open: [] });
});

test("unclear places are left for rewriting instead of guessed", () => {
  const twice = "Schmerz NRS 3/10. Wunde 3 cm lang.";
  expect(followReport(twice, { schmerz: { nrs: 3 } }, { schmerz: { nrs: 6 } })).toEqual({ report: twice, open: ["schmerz.nrs"] });
  const both = "Linkes Bein versorgt, rechtes Bein unauffällig.";
  expect(followReport(both, { wunde: { seite: "links" } }, { wunde: { seite: "rechts" } })).toEqual({ report: both, open: ["wunde.seite"] });
  expect(followReport(text, before, { ...before, wunde: { ...before.wunde, roetung: "stark" } }).open).toEqual(["wunde.roetung"]);
});

test("the place of the pain follows the wound on the same leg, and only there", () => {
  const old = { wunde: { seite: "links", lokalisation: "Bein" }, schmerz: { ort: "linkes Bein" }, befinden: { stimmung: "linke Schulter schmerzt" } };
  const now = alignSides(old, { ...old, wunde: { seite: "rechts", lokalisation: "Bein" } });
  expect(now.schmerz?.ort).toBe("rechtes Bein");
  expect(now.befinden?.stimmung).toBe("linke Schulter schmerzt");
  expect(followReport("Wunde am linken Bein, Schmerz NRS 3/10.", old, now)).toEqual({ report: "Wunde am rechten Bein, Schmerz NRS 3/10.", open: [] });
});

test("a removed value must also leave the text", () => {
  expect(followReport(text, before, { wunde: before.wunde, vital: before.vital }).open).toEqual(["schmerz.nrs"]);
});

test("numbers inside other numbers are not touched", () => {
  expect(followReport("Puls 96, 196 ml, 9,6 kg", { vital: { puls: 96 } }, { vital: { puls: 69 } }).report).toBe("Puls 69, 196 ml, 9,6 kg");
  expect(followReport("ca. 1.500 ml getrunken", { ernaehrung: { trinkmenge_ml: 1500 } }, { ernaehrung: { trinkmenge_ml: 1050 } }).report).toBe("ca. 1050 ml getrunken");
});

test("added values and unchanged ones need nothing", () => {
  expect(followReport(text, before, { ...before, befinden: { unruhe: "ja" } })).toEqual({ report: text, open: [] });
});

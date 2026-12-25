"""The structured German care record: its sections, fields and allowed values.

This is the single definition of what a record can contain. The JSON schema that
constrains the LLM, the plausibility checks, the review form in the app and the
risk features are all derived from it, so a new field is added here and nowhere
else.

Values are always stored in German. Labels exist in every language of the nurse
app, so a nurse can check what a German value means before confirming it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

UI_LANGUAGES = ("de", "en", "tr", "ar", "tl")

Labels = dict[str, str]


def _l(de: str, en: str, tr: str, ar: str, tl: str) -> Labels:
    return {"de": de, "en": en, "tr": tr, "ar": ar, "tl": tl}


@dataclass(frozen=True)
class Field:
    key: str
    kind: Literal["number", "text", "choice"]
    labels: Labels
    unit: str | None = None
    # Values outside these limits are physically implausible: likely a mishearing.
    minimum: float | None = None
    maximum: float | None = None
    decimals: int = 0
    choices: dict[str, Labels] = field(default_factory=dict)
    # Instruction for the LLM, in German like the rest of the prompt.
    hint: str | None = None


@dataclass(frozen=True)
class Section:
    key: str
    labels: Labels
    fields: tuple[Field, ...]
    # Fields a complete entry of this kind should have. Missing ones are shown
    # to the nurse as a reminder; they never block confirmation.
    expected: tuple[str, ...] = ()

    def field(self, key: str) -> Field:
        return next(f for f in self.fields if f.key == key)


YES_NO = {
    "ja": _l("ja", "yes", "evet", "نعم", "oo"),
    "nein": _l("nein", "no", "hayır", "لا", "hindi"),
}
SIDES = {
    "links": _l("links", "left", "sol", "يسار", "kaliwa"),
    "rechts": _l("rechts", "right", "sağ", "يمين", "kanan"),
    "beidseits": _l("beidseits", "both sides", "her iki taraf", "كلا الجانبين", "magkabila"),
    "mittig": _l("mittig", "midline", "orta", "الوسط", "gitna"),
}
BODY_SITES = {
    "Kopf": _l("Kopf", "head", "baş", "الرأس", "ulo"),
    "Gesicht": _l("Gesicht", "face", "yüz", "الوجه", "mukha"),
    "Schulter": _l("Schulter", "shoulder", "omuz", "الكتف", "balikat"),
    "Arm": _l("Arm", "arm", "kol", "الذراع", "braso"),
    "Ellenbogen": _l("Ellenbogen", "elbow", "dirsek", "المرفق", "siko"),
    "Hand": _l("Hand", "hand", "el", "اليد", "kamay"),
    "Brust": _l("Brust", "chest", "göğüs", "الصدر", "dibdib"),
    "Bauch": _l("Bauch", "abdomen", "karın", "البطن", "tiyan"),
    "Rücken": _l("Rücken", "back", "sırt", "الظهر", "likod"),
    "Steiß": _l("Steiß", "sacrum", "kuyruk sokumu", "العجز", "puwit (sacrum)"),
    "Gesäß": _l("Gesäß", "buttock", "kalça (kaba et)", "الأرداف", "pigi"),
    "Hüfte": _l("Hüfte", "hip", "kalça", "الورك", "balakang"),
    "Bein": _l("Bein", "leg", "bacak", "الساق", "binti"),
    "Oberschenkel": _l("Oberschenkel", "thigh", "uyluk", "الفخذ", "hita"),
    "Knie": _l("Knie", "knee", "diz", "الركبة", "tuhod"),
    "Unterschenkel": _l("Unterschenkel", "lower leg", "baldır", "أسفل الساق", "ibabang binti"),
    "Knöchel": _l("Knöchel", "ankle", "ayak bileği", "الكاحل", "bukung-bukong"),
    "Ferse": _l("Ferse", "heel", "topuk", "الكعب", "sakong"),
    "Fuß": _l("Fuß", "foot", "ayak", "القدم", "paa"),
    "Zehe": _l("Zehe", "toe", "ayak parmağı", "إصبع القدم", "daliri sa paa"),
    "Sonstige": _l("Sonstige", "other", "diğer", "أخرى", "iba pa"),
}
REDNESS = {
    "keine": _l("keine", "none", "yok", "لا يوجد", "wala"),
    "leicht": _l("leicht", "slight", "hafif", "خفيف", "bahagya"),
    "mäßig": _l("mäßig", "moderate", "orta", "متوسط", "katamtaman"),
    "stark": _l("stark", "severe", "şiddetli", "شديد", "malala"),
}
EXUDATE = {
    "kein": _l("kein", "none", "yok", "لا يوجد", "wala"),
    "wenig": _l("wenig", "little", "az", "قليل", "kaunti"),
    "mäßig": _l("mäßig", "moderate", "orta", "متوسط", "katamtaman"),
    "viel": _l("viel", "heavy", "çok", "كثير", "marami"),
}
MEALS = {
    "Frühstück": _l("Frühstück", "breakfast", "kahvaltı", "الفطور", "almusal"),
    "Mittagessen": _l("Mittagessen", "lunch", "öğle yemeği", "الغداء", "tanghalian"),
    "Abendessen": _l("Abendessen", "dinner", "akşam yemeği", "العشاء", "hapunan"),
    "Zwischenmahlzeit": _l("Zwischenmahlzeit", "snack", "ara öğün", "وجبة خفيفة", "meryenda"),
}
PORTIONS = {
    "nichts": _l("nichts", "nothing", "hiç", "لا شيء", "wala"),
    "ein Viertel": _l("ein Viertel", "a quarter", "dörtte biri", "الربع", "sangkapat"),
    "die Hälfte": _l("die Hälfte", "half", "yarısı", "النصف", "kalahati"),
    "drei Viertel": _l("drei Viertel", "three quarters", "dörtte üçü", "ثلاثة أرباع", "tatlong-kapat"),
    "alles": _l("alles", "all", "hepsi", "الكل", "lahat"),
}
ASSISTANCE = {
    "selbstständig": _l("selbstständig", "independent", "bağımsız", "مستقل", "nakapag-iisa"),
    "Teilhilfe": _l("Teilhilfe", "partial help", "kısmi yardım", "مساعدة جزئية", "bahagyang tulong"),
    "vollständige Übernahme": _l(
        "vollständige Übernahme", "full assistance", "tam yardım", "مساعدة كاملة", "buong tulong"
    ),
}
GAIT = {
    "sicher": _l("sicher", "steady", "dengeli", "ثابت", "matatag"),
    "unsicher": _l("unsicher", "unsteady", "dengesiz", "غير ثابت", "hindi matatag"),
}
ORIENTATION = {
    "orientiert": _l("orientiert", "oriented", "oryante", "مدرك", "oryentado"),
    "zeitweise desorientiert": _l(
        "zeitweise desorientiert",
        "at times disoriented",
        "zaman zaman oryantasyonu bozuk",
        "مشوش أحيانًا",
        "minsan nalilito",
    ),
    "desorientiert": _l("desorientiert", "disoriented", "oryantasyonu bozuk", "مشوش", "nalilito"),
}
MEDICATION_STATUS = {
    "verabreicht": _l("verabreicht", "given", "verildi", "أُعطي", "naibigay"),
    "abgelehnt": _l("abgelehnt", "refused", "reddedildi", "رُفض", "tinanggihan"),
    "nicht verabreicht": _l("nicht verabreicht", "not given", "verilmedi", "لم يُعطَ", "hindi naibigay"),
}

_ASSISTANCE_LABEL = _l(
    "Hilfebedarf", "Help needed", "Yardım ihtiyacı", "الحاجة إلى المساعدة", "Kailangang tulong"
)
_MEASURE_LABEL = _l("Maßnahme", "Care given", "Yapılan işlem", "الإجراء", "Ginawang pangangalaga")

SECTIONS: tuple[Section, ...] = (
    Section(
        "wunde",
        _l("Wundversorgung", "Wound care", "Yara bakımı", "العناية بالجروح", "Pangangalaga ng sugat"),
        (
            Field(
                "lokalisation",
                "choice",
                _l("Körperstelle", "Body site", "Vücut bölgesi", "موضع الجسم", "Bahagi ng katawan"),
                choices=BODY_SITES,
            ),
            Field("seite", "choice", _l("Seite", "Side", "Taraf", "الجهة", "Panig"), choices=SIDES),
            Field("massnahme", "text", _MEASURE_LABEL),
            Field("laenge_cm", "number", _l("Länge", "Length", "Uzunluk", "الطول", "Haba"), "cm", 0.1, 60, 1),
            Field(
                "breite_cm", "number", _l("Breite", "Width", "Genişlik", "العرض", "Lapad"), "cm", 0.1, 60, 1
            ),
            Field(
                "roetung",
                "choice",
                _l("Rötung", "Redness", "Kızarıklık", "الاحمرار", "Pamumula"),
                choices=REDNESS,
            ),
            Field(
                "exsudat",
                "choice",
                _l("Exsudat", "Exudate", "Akıntı", "الإفرازات", "Likido mula sa sugat"),
                choices=EXUDATE,
            ),
            Field("geruch", "choice", _l("Geruch", "Odour", "Koku", "الرائحة", "Amoy"), choices=YES_NO),
        ),
        ("lokalisation", "massnahme", "laenge_cm", "breite_cm", "roetung", "exsudat"),
    ),
    Section(
        "schmerz",
        _l("Schmerz", "Pain", "Ağrı", "الألم", "Pananakit"),
        (
            Field(
                "nrs",
                "number",
                _l(
                    "Schmerzstärke (NRS 0–10)",
                    "Pain score (NRS 0–10)",
                    "Ağrı şiddeti (NRS 0–10)",
                    "شدة الألم (0–10)",
                    "Antas ng sakit (NRS 0–10)",
                ),
                None,
                0,
                10,
            ),
            Field(
                "ort", "text", _l("Schmerzort", "Where it hurts", "Ağrı yeri", "مكان الألم", "Saan masakit")
            ),
        ),
        ("nrs",),
    ),
    Section(
        "vital",
        _l("Vitalzeichen", "Vital signs", "Yaşam bulguları", "العلامات الحيوية", "Vital signs"),
        (
            Field(
                "rr_sys",
                "number",
                _l(
                    "Blutdruck systolisch",
                    "Blood pressure, systolic",
                    "Tansiyon, büyük",
                    "ضغط الدم الانقباضي",
                    "Presyon ng dugo, systolic",
                ),
                "mmHg",
                50,
                260,
            ),
            Field(
                "rr_dia",
                "number",
                _l(
                    "Blutdruck diastolisch",
                    "Blood pressure, diastolic",
                    "Tansiyon, küçük",
                    "ضغط الدم الانبساطي",
                    "Presyon ng dugo, diastolic",
                ),
                "mmHg",
                25,
                160,
            ),
            Field("puls", "number", _l("Puls", "Pulse", "Nabız", "النبض", "Pulso"), "/min", 25, 220),
            Field(
                "temperatur",
                "number",
                _l("Temperatur", "Temperature", "Ateş", "درجة الحرارة", "Temperatura"),
                "°C",
                32,
                43,
                1,
            ),
            Field(
                "spo2",
                "number",
                _l(
                    "Sauerstoffsättigung",
                    "Oxygen saturation",
                    "Oksijen satürasyonu",
                    "تشبع الأكسجين",
                    "Oxygen saturation",
                ),
                "%",
                50,
                100,
            ),
            Field(
                "atemfrequenz",
                "number",
                _l("Atemfrequenz", "Respiratory rate", "Solunum sayısı", "معدل التنفس", "Bilis ng paghinga"),
                "/min",
                4,
                60,
            ),
            Field(
                "blutzucker",
                "number",
                _l("Blutzucker", "Blood glucose", "Kan şekeri", "سكر الدم", "Asukal sa dugo"),
                "mg/dl",
                20,
                700,
            ),
            Field("gewicht", "number", _l("Gewicht", "Weight", "Kilo", "الوزن", "Timbang"), "kg", 25, 250, 1),
        ),
    ),
    Section(
        "sturz",
        _l("Sturzereignis", "Fall", "Düşme", "السقوط", "Pagkahulog"),
        (
            Field("ort", "text", _l("Ort", "Place", "Yer", "المكان", "Lugar")),
            Field(
                "hergang", "text", _l("Hergang", "What happened", "Nasıl oldu", "كيف حدث", "Ano ang nangyari")
            ),
            Field(
                "verletzung",
                "text",
                _l("Verletzung", "Injury", "Yaralanma", "الإصابة", "Pinsala"),
                hint="„keine“, wenn ausdrücklich keine Verletzung genannt wird",
            ),
            Field(
                "beobachtet",
                "choice",
                _l("Sturz beobachtet", "Fall witnessed", "Düşme görüldü mü", "شوهد السقوط", "May nakakita"),
                choices=YES_NO,
            ),
            Field(
                "arzt_informiert",
                "choice",
                _l(
                    "Arzt informiert",
                    "Doctor informed",
                    "Doktora bildirildi",
                    "تم إبلاغ الطبيب",
                    "Naabisuhan ang doktor",
                ),
                choices=YES_NO,
            ),
            Field(
                "angehoerige_informiert",
                "choice",
                _l(
                    "Angehörige informiert",
                    "Family informed",
                    "Aileye bildirildi",
                    "تم إبلاغ العائلة",
                    "Naabisuhan ang pamilya",
                ),
                choices=YES_NO,
            ),
        ),
        ("ort", "hergang", "verletzung", "arzt_informiert", "angehoerige_informiert"),
    ),
    Section(
        "ernaehrung",
        _l(
            "Ernährung und Flüssigkeit",
            "Food and fluids",
            "Beslenme ve sıvı",
            "التغذية والسوائل",
            "Pagkain at inumin",
        ),
        (
            Field("mahlzeit", "choice", _l("Mahlzeit", "Meal", "Öğün", "الوجبة", "Kainan"), choices=MEALS),
            Field(
                "anteil",
                "choice",
                _l("Davon gegessen", "Amount eaten", "Yenen miktar", "الكمية المتناولة", "Dami ng nakain"),
                choices=PORTIONS,
            ),
            Field(
                "trinkmenge_ml",
                "number",
                _l("Trinkmenge", "Fluid intake", "İçilen sıvı", "كمية السوائل", "Dami ng nainom"),
                "ml",
                0,
                4000,
                hint="in Milliliter, 1 Liter = 1000",
            ),
            Field(
                "besonderheit",
                "text",
                _l("Besonderheit", "Remark", "Not", "ملاحظة", "Puna"),
                hint="z. B. Schluckstörung, Übelkeit",
            ),
        ),
    ),
    Section(
        "mobilitaet",
        _l("Mobilität", "Mobility", "Hareket", "الحركة", "Paggalaw"),
        (
            Field("hilfebedarf", "choice", _ASSISTANCE_LABEL, choices=ASSISTANCE),
            Field("gang", "choice", _l("Gangbild", "Gait", "Yürüyüş", "المشية", "Paglakad"), choices=GAIT),
            Field(
                "hilfsmittel",
                "text",
                _l("Hilfsmittel", "Aid", "Yardımcı araç", "وسيلة مساعدة", "Gamit na pantulong"),
                hint="z. B. Rollator, Rollstuhl, Gehstock",
            ),
            Field(
                "schwindel",
                "choice",
                _l("Schwindel", "Dizziness", "Baş dönmesi", "الدوار", "Pagkahilo"),
                choices=YES_NO,
            ),
        ),
    ),
    Section(
        "koerperpflege",
        _l("Körperpflege", "Personal care", "Kişisel bakım", "العناية الشخصية", "Personal na pangangalaga"),
        (
            Field("massnahme", "text", _MEASURE_LABEL),
            Field("hilfebedarf", "choice", _ASSISTANCE_LABEL, choices=ASSISTANCE),
            Field(
                "haut",
                "text",
                _l("Hautzustand", "Skin condition", "Cilt durumu", "حالة الجلد", "Kondisyon ng balat"),
            ),
        ),
        ("massnahme",),
    ),
    Section(
        "medikation",
        _l("Medikation", "Medication", "İlaç", "الأدوية", "Gamot"),
        (
            Field(
                "praeparat", "text", _l("Präparat", "Medicine", "İlaç adı", "اسم الدواء", "Pangalan ng gamot")
            ),
            Field("dosis", "text", _l("Dosis", "Dose", "Doz", "الجرعة", "Dosis")),
            Field(
                "status",
                "choice",
                _l("Status", "Status", "Durum", "الحالة", "Katayuan"),
                choices=MEDICATION_STATUS,
            ),
        ),
        ("praeparat", "dosis", "status"),
    ),
    Section(
        "befinden",
        _l(
            "Befinden und Verhalten",
            "Condition and behaviour",
            "Genel durum ve davranış",
            "الحالة والسلوك",
            "Kalagayan at kilos",
        ),
        (
            Field(
                "orientierung",
                "choice",
                _l("Orientierung", "Orientation", "Oryantasyon", "الإدراك", "Oryentasyon"),
                choices=ORIENTATION,
            ),
            Field(
                "unruhe",
                "choice",
                _l("Unruhe", "Restlessness", "Huzursuzluk", "التململ", "Pagkabalisa"),
                choices=YES_NO,
            ),
            Field("stimmung", "text", _l("Stimmung", "Mood", "Ruh hali", "المزاج", "Damdamin")),
            Field("schlaf", "text", _l("Schlaf", "Sleep", "Uyku", "النوم", "Tulog")),
        ),
    ),
)

SECTION_BY_KEY = {section.key: section for section in SECTIONS}

# {"wunde": {"lokalisation": "Bein", ...}, ...}: only documented fields appear.
RecordFields = dict[str, dict[str, Any]]


class InvalidFields(ValueError):
    pass


def clean_fields(raw: Any) -> RecordFields:
    """Validate against the catalogue and drop empty values.

    Unknown sections, fields or choice values raise: whatever is stored must be
    readable by the risk module and by later exports. Implausible numbers are
    allowed, because reality can be implausible; `checks` warns about them.
    """
    if not isinstance(raw, dict):
        raise InvalidFields("Felder müssen ein Objekt sein")
    result: RecordFields = {}
    for section_key, values in raw.items():
        section = SECTION_BY_KEY.get(section_key)
        if section is None:
            raise InvalidFields(f"Unbekannter Abschnitt: {section_key}")
        if values is None:
            continue
        if not isinstance(values, dict):
            raise InvalidFields(f"{section_key} muss ein Objekt sein")
        cleaned: dict[str, Any] = {}
        known = {f.key: f for f in section.fields}
        for key, value in values.items():
            if key not in known:
                raise InvalidFields(f"Unbekanntes Feld: {section_key}.{key}")
            if value is None or (isinstance(value, str) and not value.strip()):
                continue
            cleaned[key] = _clean_value(section_key, known[key], value)
        if cleaned:
            result[section_key] = cleaned
    return result


def _clean_value(section_key: str, spec: Field, value: Any) -> Any:
    name = f"{section_key}.{spec.key}"
    if spec.kind == "number":
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise InvalidFields(f"{name} muss eine Zahl sein")
        if not -1e6 < value < 1e6:  # also rejects NaN and infinity
            raise InvalidFields(f"{name} ist keine gültige Zahl")
        rounded = round(float(value), 2)
        return int(rounded) if rounded.is_integer() else rounded
    if not isinstance(value, str):
        raise InvalidFields(f"{name} muss Text sein")
    text = value.strip()
    if spec.kind == "choice" and text not in spec.choices:
        raise InvalidFields(f"{name}: „{text}“ ist kein erlaubter Wert")
    if len(text) > 500:
        raise InvalidFields(f"{name} ist zu lang")
    return text


def llm_schema() -> dict[str, Any]:
    """JSON schema for the LLM's answer.

    Only the report is required. Sections and fields that were not dictated are
    left out, which keeps answers short: output length decides how long the
    nurse waits, above all on a server without a GPU.
    """

    def field_schema(spec: Field) -> dict[str, Any]:
        if spec.kind == "number":
            return {"type": "number"}
        if spec.kind == "text":
            return {"type": "string"}
        return {"type": "string", "enum": list(spec.choices)}

    def object_schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        }

    sections = {s.key: object_schema({f.key: field_schema(f) for f in s.fields}, []) for s in SECTIONS}
    return object_schema({"bericht": {"type": "string"}, **sections}, ["bericht"])


def as_json() -> list[dict[str, Any]]:
    """The catalogue as the app needs it to draw the review form."""
    return [
        {
            "key": s.key,
            "labels": s.labels,
            "fields": [
                {
                    "key": f.key,
                    "kind": f.kind,
                    "labels": f.labels,
                    "unit": f.unit,
                    "decimals": f.decimals,
                    "choices": [{"value": v, "labels": labels} for v, labels in f.choices.items()],
                }
                for f in s.fields
            ],
        }
        for s in SECTIONS
    ]


def format_value(spec: Field, value: Any) -> str:
    """German display form: decimal comma and unit."""
    if spec.kind != "number":
        return str(value)
    text = f"{value:g}".replace(".", ",")
    return f"{text} {spec.unit}" if spec.unit else text

import { createContext, useContext } from "react";
import type { Labels, UiLanguage } from "./types";

/**
 * Everything a nurse sees exists in all five languages. The ward manager's
 * pages exist in German and English only; other languages see German there.
 *
 * Turkish, Arabic and Tagalog still need a review by native-speaking nurses.
 */
const nurse = {
  tagline: { de: "Sprich in deiner Sprache. Der Eintrag wird Deutsch.", en: "Speak your language. The record is in German.", tr: "Kendi dilinde konuş. Kayıt Almanca yazılır.", ar: "تكلّم بلغتك. يُكتب السجل بالألمانية.", tl: "Magsalita sa iyong wika. Isusulat sa German." },
  username: { de: "Benutzername", en: "User name", tr: "Kullanıcı adı", ar: "اسم المستخدم", tl: "Username" },
  password: { de: "Passwort", en: "Password", tr: "Şifre", ar: "كلمة المرور", tl: "Password" },
  signIn: { de: "Anmelden", en: "Sign in", tr: "Giriş yap", ar: "تسجيل الدخول", tl: "Mag-sign in" },
  signOut: { de: "Abmelden", en: "Sign out", tr: "Çıkış yap", ar: "تسجيل الخروج", tl: "Mag-sign out" },
  language: { de: "Sprache", en: "Language", tr: "Dil", ar: "اللغة", tl: "Wika" },
  demo: { de: "Demo mit erfundenen Personen", en: "Demo with invented people", tr: "Kurgusal kişilerle demo", ar: "عرض تجريبي بأشخاص وهميين", tl: "Demo na may mga kathang-isip na tao" },

  residents: { de: "Bewohner", en: "Residents", tr: "Sakinler", ar: "النزلاء", tl: "Mga residente" },
  room: { de: "Zimmer", en: "Room", tr: "Oda", ar: "غرفة", tl: "Kuwarto" },
  noEntryYet: { de: "Noch kein Eintrag", en: "No entry yet", tr: "Henüz kayıt yok", ar: "لا يوجد سجل بعد", tl: "Wala pang tala" },
  today: { de: "Heute", en: "Today", tr: "Bugün", ar: "اليوم", tl: "Ngayon" },
  yesterday: { de: "Gestern", en: "Yesterday", tr: "Dün", ar: "أمس", tl: "Kahapon" },
  early: { de: "Früh", en: "Early", tr: "Sabah", ar: "صباحي", tl: "Umaga" },
  late: { de: "Spät", en: "Late", tr: "Akşam", ar: "مسائي", tl: "Hapon" },
  night: { de: "Nacht", en: "Night", tr: "Gece", ar: "ليلي", tl: "Gabi" },
  born: { de: "geb.", en: "born", tr: "doğum", ar: "مواليد", tl: "ipinanganak" },
  entries: { de: "Einträge", en: "Entries", tr: "Kayıtlar", ar: "السجلات", tl: "Mga tala" },
  trends: { de: "Verlauf", en: "Trends", tr: "Seyir", ar: "المنحنى", tl: "Takbo" },
  noTrends: { de: "Noch keine Messwerte.", en: "No measurements yet.", tr: "Henüz ölçüm yok.", ar: "لا توجد قياسات بعد.", tl: "Wala pang sukat." },
  showTable: { de: "Als Tabelle", en: "As a table", tr: "Tablo olarak", ar: "كجدول", tl: "Bilang talahanayan" },
  showChart: { de: "Als Diagramm", en: "As a chart", tr: "Grafik olarak", ar: "كرسم بياني", tl: "Bilang tsart" },
  bloodPressure: { de: "Blutdruck", en: "Blood pressure", tr: "Tansiyon", ar: "ضغط الدم", tl: "Presyon ng dugo" },
  systolic: { de: "systolisch", en: "systolic", tr: "büyük", ar: "انقباضي", tl: "systolic" },
  diastolic: { de: "diastolisch", en: "diastolic", tr: "küçük", ar: "انبساطي", tl: "diastolic" },
  loadMore: { de: "Ältere Einträge", en: "Older entries", tr: "Daha eski kayıtlar", ar: "سجلات أقدم", tl: "Mas lumang tala" },
  back: { de: "Zurück", en: "Back", tr: "Geri", ar: "رجوع", tl: "Bumalik" },
  close: { de: "Schließen", en: "Close", tr: "Kapat", ar: "إغلاق", tl: "Isara" },

  dictate: { de: "Diktieren", en: "Dictate", tr: "Dikte et", ar: "إملاء", tl: "Magdikta" },
  type: { de: "Tippen", en: "Type", tr: "Yaz", ar: "كتابة", tl: "Mag-type" },
  iSpeak: { de: "Ich spreche", en: "I speak", tr: "Konuştuğum dil", ar: "أتحدث", tl: "Nagsasalita ako ng" },
  anyLanguage: { de: "Automatisch erkennen", en: "Detect automatically", tr: "Otomatik algıla", ar: "تعرّف تلقائي", tl: "Awtomatikong alamin" },
  listening: { de: "Ich höre zu", en: "Listening", tr: "Dinliyorum", ar: "أستمع إليك", tl: "Nakikinig" },
  example: { de: "Zum Beispiel: „Wunde am linken Bein gereinigt, leichte Rötung, Schmerz 3 von 10.“", en: "For example: “Wound on left leg cleaned, slight redness, pain 3 out of 10.”", tr: "Örneğin: “Sol bacaktaki yara temizlendi, hafif kızarıklık var, ağrı 10 üzerinden 3.”", ar: "مثلاً: «نُظّف الجرح في الساق اليسرى، احمرار خفيف، الألم 3 من 10.»", tl: "Halimbawa: “Nilinis ang sugat sa kaliwang binti, bahagyang pamumula, sakit 3 sa 10.”" },
  sayName: { de: "Nenne am Anfang den Namen.", en: "Start with the resident's name.", tr: "Önce sakinin adını söyle.", ar: "ابدأ باسم النزيل.", tl: "Simulan sa pangalan ng residente." },
  done: { de: "Fertig", en: "Done", tr: "Bitti", ar: "تم", tl: "Tapos na" },
  cancel: { de: "Abbrechen", en: "Cancel", tr: "İptal", ar: "إلغاء", tl: "Kanselahin" },
  transcribing: { de: "Aufnahme wird verstanden …", en: "Understanding the recording …", tr: "Kayıt çözümleniyor …", ar: "جارٍ فهم التسجيل …", tl: "Inuunawa ang recording …" },
  writing: { de: "Deutscher Eintrag wird geschrieben …", en: "Writing the German record …", tr: "Almanca kayıt yazılıyor …", ar: "جارٍ كتابة السجل بالألمانية …", tl: "Isinusulat ang tala sa German …" },
  youSaid: { de: "Du hast gesagt", en: "You said", tr: "Söylediğin", ar: "ما قلته", tl: "Ang sinabi mo" },
  correctNote: { de: "Falsch verstanden? Korrigieren", en: "Misheard? Correct it", tr: "Yanlış mı anlaşıldı? Düzelt", ar: "فُهم خطأ؟ صحّحه", tl: "Mali ang dinig? Itama" },
  yourNote: { de: "Deine Notiz, in jeder Sprache", en: "Your note, in any language", tr: "Notun, istediğin dilde", ar: "ملاحظتك بأي لغة", tl: "Ang iyong tala, sa anumang wika" },
  createRecord: { de: "Eintrag erstellen", en: "Create record", tr: "Kayıt oluştur", ar: "إنشاء السجل", tl: "Gumawa ng tala" },
  whoIsIt: { de: "Um wen geht es?", en: "Who is it about?", tr: "Kim hakkında?", ar: "عمّن تتحدث؟", tl: "Tungkol kanino ito?" },
  change: { de: "Ändern", en: "Change", tr: "Değiştir", ar: "تغيير", tl: "Palitan" },
  otherPerson: { de: "Du hast {name} genannt.", en: "You mentioned {name}.", tr: "{name} adını söyledin.", ar: "لقد ذكرت {name}.", tl: "Binanggit mo si {name}." },
  switchTo: { de: "Zu {name} wechseln", en: "Switch to {name}", tr: "{name} seç", ar: "التبديل إلى {name}", tl: "Lumipat kay {name}" },

  review: { de: "Prüfen und bestätigen", en: "Check and confirm", tr: "Kontrol et ve onayla", ar: "راجع وأكّد", tl: "Suriin at kumpirmahin" },
  germanReport: { de: "Pflegebericht", en: "German report", tr: "Almanca rapor", ar: "التقرير بالألمانية", tl: "Ulat sa German" },
  reportBehind: { de: "Geändert: {fields}. Im Bericht steht es noch anders.", en: "Changed: {fields}. The report still says something else.", tr: "Değişen: {fields}. Raporda hâlâ farklı yazıyor.", ar: "تم تغيير: {fields}. التقرير ما زال يذكر شيئًا آخر.", tl: "Binago: {fields}. Iba pa rin ang nasa ulat." },
  adaptReport: { de: "Bericht anpassen", en: "Update the report", tr: "Raporu güncelle", ar: "تحديث التقرير", tl: "I-update ang ulat" },
  adapting: { de: "Bericht wird angepasst …", en: "Updating the report …", tr: "Rapor güncelleniyor …", ar: "جارٍ تحديث التقرير …", tl: "Ina-update ang ulat …" },
  report_not_adapted: { de: "Der Bericht konnte nicht angepasst werden. Bitte ändere den Text selbst.", en: "The report could not be updated. Please change the text yourself.", tr: "Rapor güncellenemedi. Lütfen metni kendin değiştir.", ar: "تعذّر تحديث التقرير. يرجى تعديل النص بنفسك.", tl: "Hindi na-update ang ulat. Pakibago mo mismo ang teksto." },
  meansInYours: { de: "Rückübersetzung", en: "This means", tr: "Geri çeviri", ar: "معناه", tl: "Ibig sabihin nito" },
  translating: { de: "Wird übersetzt …", en: "Translating …", tr: "Çevriliyor …", ar: "جارٍ الترجمة …", tl: "Isinasalin …" },
  translateAgain: { de: "Neu übersetzen", en: "Translate again", tr: "Yeniden çevir", ar: "ترجمة من جديد", tl: "Isalin muli" },
  details: { de: "Einzelne Angaben", en: "Details", tr: "Ayrıntılar", ar: "التفاصيل", tl: "Mga detalye" },
  noDetails: { de: "Keine einzelnen Angaben.", en: "No separate details.", tr: "Ayrı bilgi yok.", ar: "لا توجد تفاصيل منفصلة.", tl: "Walang hiwalay na detalye." },
  notMentioned: { de: "Nicht erwähnt. Falls bekannt, ergänzen:", en: "Not mentioned. Add if known:", tr: "Belirtilmedi. Biliniyorsa ekle:", ar: "لم يُذكر. أضفه إن كان معروفاً:", tl: "Hindi nabanggit. Idagdag kung alam:" },
  addDetail: { de: "Angabe hinzufügen", en: "Add a detail", tr: "Bilgi ekle", ar: "إضافة معلومة", tl: "Magdagdag ng detalye" },
  remove: { de: "Entfernen", en: "Remove", tr: "Kaldır", ar: "إزالة", tl: "Alisin" },
  time: { de: "Zeitpunkt", en: "Time", tr: "Zaman", ar: "الوقت", tl: "Oras" },
  confirm: { de: "Bestätigen und speichern", en: "Confirm and save", tr: "Onayla ve kaydet", ar: "تأكيد وحفظ", tl: "Kumpirmahin at i-save" },
  notSavedYet: { de: "Noch nicht gespeichert. Du bestätigst als {name}", en: "Not saved yet. You confirm as {name}", tr: "Henüz kaydedilmedi. {name} olarak onaylıyorsun", ar: "لم يُحفظ بعد. ستؤكد باسم {name}", tl: "Hindi pa naka-save. Kinukumpirma mo bilang {name}" },
  saved: { de: "Gespeichert für {name}", en: "Saved for {name}", tr: "{name} için kaydedildi", ar: "تم الحفظ لـ {name}", tl: "Na-save para kay {name}" },
  discardQuestion: { de: "Eintrag verwerfen? Er ist noch nicht gespeichert.", en: "Discard this record? It is not saved yet.", tr: "Kayıt silinsin mi? Henüz kaydedilmedi.", ar: "هل تريد تجاهل السجل؟ لم يُحفظ بعد.", tl: "Itapon ang tala? Hindi pa ito naka-save." },
  pleaseCheck: { de: "Bitte prüfen", en: "Please check", tr: "Lütfen kontrol et", ar: "يرجى التحقق", tl: "Pakisuri" },
  number_not_dictated: { de: "{field}: {value} kam im Diktat so nicht vor.", en: "{field}: {value} was not heard in your note.", tr: "{field}: {value} notunda geçmiyor.", ar: "{field}: لم يرد {value} في ملاحظتك.", tl: "{field}: hindi narinig ang {value} sa iyong tala." },
  number_missing: { de: "Du hast {value} gesagt. Die Zahl fehlt im Eintrag.", en: "You said {value}. The number is missing from the record.", tr: "{value} dedin. Bu sayı kayıtta yok.", ar: "قلت {value}. هذا الرقم غير موجود في السجل.", tl: "Sinabi mo ang {value}. Wala ito sa tala." },
  title_mismatch: { de: "Ist es die richtige Person? Du hast „{value}“ gesagt, ausgewählt ist {name}.", en: "Is this the right person? You said “{value}”, but {name} is selected.", tr: "Doğru kişi mi? “{value}” dedin, ama {name} seçili.", ar: "هل هذا هو الشخص الصحيح؟ قلت «{value}» لكن المحدد هو {name}.", tl: "Tamang tao ba ito? Sinabi mo ang “{value}”, pero {name} ang napili." },
  site_mismatch: { de: "Körperstelle prüfen: Die Notiz nennt eine andere.", en: "Check the body site: the note names a different one.", tr: "Vücut bölgesini kontrol et: Notta başka bir yer geçiyor.", ar: "تحقق من موضع الجسم: الملاحظة تذكر موضعًا آخر.", tl: "Suriin ang bahagi ng katawan: iba ang nasa tala." },
  side_mismatch: { de: "Links oder rechts? Notiz und Eintrag stimmen nicht überein.", en: "Left or right? Note and record do not match.", tr: "Sol mu, sağ mı? Not ile kayıt uyuşmuyor.", ar: "يسار أم يمين؟ الملاحظة والسجل غير متطابقين.", tl: "Kaliwa o kanan? Hindi magkatugma ang tala." },
  implausible: { de: "{field}: {value} ist ungewöhnlich. Richtig verstanden?", en: "{field}: {value} is unusual. Heard correctly?", tr: "{field}: {value} olağandışı. Doğru mu anlaşıldı?", ar: "{field}: القيمة {value} غير معتادة. هل فُهمت بشكل صحيح؟", tl: "{field}: hindi karaniwan ang {value}. Tama ba ang dinig?" },

  correct: { de: "Korrigieren", en: "Correct", tr: "Düzelt", ar: "تصحيح", tl: "Itama" },
  correctEntry: { de: "Eintrag korrigieren", en: "Correct entry", tr: "Kaydı düzelt", ar: "تصحيح السجل", tl: "Itama ang tala" },
  oldStays: { de: "Der alte Eintrag bleibt lesbar.", en: "The old entry stays readable.", tr: "Eski kayıt okunabilir kalır.", ar: "يبقى السجل القديم مقروءاً.", tl: "Mababasa pa rin ang lumang tala." },
  reason: { de: "Grund der Korrektur", en: "Reason for the correction", tr: "Düzeltme nedeni", ar: "سبب التصحيح", tl: "Dahilan ng pagtatama" },
  saveCorrection: { de: "Korrektur speichern", en: "Save correction", tr: "Düzeltmeyi kaydet", ar: "حفظ التصحيح", tl: "I-save ang pagtatama" },
  corrected: { de: "Korrigiert, Version {n}", en: "Corrected, version {n}", tr: "Düzeltildi, sürüm {n}", ar: "مصحّح، النسخة {n}", tl: "Naitama, bersyon {n}" },
  version: { de: "Version {n}", en: "Version {n}", tr: "Sürüm {n}", ar: "النسخة {n}", tl: "Bersyon {n}" },
  original: { de: "Originalnotiz", en: "Original note", tr: "Özgün not", ar: "الملاحظة الأصلية", tl: "Orihinal na tala" },

  search: { de: "Suche", en: "Search", tr: "Ara", ar: "بحث", tl: "Maghanap" },
  searchFor: { de: "Wonach suchst du? In jeder Sprache.", en: "What are you looking for? Any language.", tr: "Ne arıyorsun? Her dilde yazabilirsin.", ar: "عمّ تبحث؟ بأي لغة.", tl: "Ano ang hinahanap mo? Kahit anong wika." },
  searchHint: { de: "Die Suche versteht die Bedeutung. „Schläft schlecht“ findet auch „war nachts unruhig“. Ein Name grenzt auf diese Person ein.", en: "Search understands meaning. “Sleeps badly” also finds “was restless at night”. A name limits it to that person.", tr: "Arama anlamı anlar. “Kötü uyuyor”, “gece huzursuzdu” kaydını da bulur. Bir isim aramayı o kişiyle sınırlar.", ar: "البحث يفهم المعنى. «ينام بشكل سيئ» يجد أيضاً «كان متململاً ليلاً». ذكر اسم يحصر البحث في ذلك الشخص.", tl: "Naiintindihan ng paghahanap ang kahulugan. Ang “hindi makatulog” ay makikita rin ang “balisa sa gabi”. Ang pangalan ay naglilimita sa taong iyon." },
  nothingFound: { de: "Nichts gefunden.", en: "Nothing found.", tr: "Sonuç yok.", ar: "لا توجد نتائج.", tl: "Walang nakita." },

  loading: { de: "Lädt …", en: "Loading …", tr: "Yükleniyor …", ar: "جارٍ التحميل …", tl: "Naglo-load …" },
  tryAgain: { de: "Erneut versuchen", en: "Try again", tr: "Tekrar dene", ar: "حاول مجدداً", tl: "Subukan muli" },
  wrong_credentials: { de: "Benutzername oder Passwort ist falsch.", en: "User name or password is wrong.", tr: "Kullanıcı adı veya şifre yanlış.", ar: "اسم المستخدم أو كلمة المرور غير صحيحة.", tl: "Mali ang username o password." },
  locked: { de: "Zu viele Versuche. In 5 Minuten wieder möglich.", en: "Too many attempts. Try again in 5 minutes.", tr: "Çok fazla deneme. 5 dakika sonra tekrar dene.", ar: "محاولات كثيرة. حاول بعد 5 دقائق.", tl: "Sobrang daming subok. Subukan muli pagkalipas ng 5 minuto." },
  offline: { de: "Keine Verbindung zum Server. Prüfe das WLAN und versuche es noch einmal.", en: "No connection to the server. Check the Wi-Fi and try again.", tr: "Sunucuya bağlanılamıyor. Wi-Fi'yi kontrol edip tekrar dene.", ar: "لا يوجد اتصال بالخادم. تحقق من الواي فاي وحاول مجدداً.", tl: "Walang koneksyon sa server. Tingnan ang Wi-Fi at subukan muli." },
  microphone_blocked: { de: "Kein Zugriff auf das Mikrofon. Erlaube es in den Einstellungen des Browsers oder tippe die Notiz.", en: "No access to the microphone. Allow it in the browser settings or type the note.", tr: "Mikrofona erişim yok. Tarayıcı ayarlarından izin ver veya notu yaz.", ar: "لا يمكن الوصول إلى الميكروفون. اسمح به في إعدادات المتصفح أو اكتب الملاحظة.", tl: "Walang access sa mikropono. Payagan ito sa settings ng browser o i-type ang tala." },
  nothing_heard: { de: "Es war nichts zu verstehen. Sprich näher am Telefon oder tippe die Notiz.", en: "Nothing could be understood. Speak closer to the phone or type the note.", tr: "Hiçbir şey anlaşılamadı. Telefona daha yakın konuş veya notu yaz.", ar: "لم يُفهم شيء. تكلّم قريباً من الهاتف أو اكتب الملاحظة.", tl: "Walang naintindihan. Magsalita nang mas malapit sa telepono o i-type ang tala." },
  recording_unusable: { de: "Die Aufnahme ist nicht lesbar oder länger als 3 Minuten. Nimm sie noch einmal auf.", en: "The recording is unreadable or longer than 3 minutes. Record it again.", tr: "Kayıt okunamıyor veya 3 dakikadan uzun. Yeniden kaydet.", ar: "التسجيل غير قابل للقراءة أو أطول من 3 دقائق. سجّل من جديد.", tl: "Hindi mabasa ang recording o lampas 3 minuto. I-record muli." },
  speech_unavailable: { de: "Die Spracherkennung ist nicht erreichbar. Du kannst die Notiz tippen.", en: "Speech recognition is unavailable. You can type the note.", tr: "Konuşma tanıma kullanılamıyor. Notu yazabilirsin.", ar: "التعرف على الكلام غير متاح. يمكنك كتابة الملاحظة.", tl: "Hindi available ang speech recognition. Puwede mong i-type ang tala." },
  language_model_unavailable: { de: "Der Eintrag konnte nicht geschrieben werden. Deine Notiz ist noch da.", en: "The record could not be written. Your note is still here.", tr: "Kayıt yazılamadı. Notun hâlâ burada.", ar: "تعذّرت كتابة السجل. ملاحظتك ما زالت هنا.", tl: "Hindi naisulat ang tala. Nandito pa ang iyong note." },
  search_unavailable: { de: "Die Suche ist gerade nicht erreichbar.", en: "Search is unavailable at the moment.", tr: "Arama şu anda kullanılamıyor.", ar: "البحث غير متاح حالياً.", tl: "Hindi available ang paghahanap ngayon." },
  draft_expired: { de: "Der Entwurf ist nach einer Stunde abgelaufen. Erstelle den Eintrag neu, deine Notiz ist noch da.", en: "The draft expired after one hour. Create the record again; your note is still here.", tr: "Taslağın süresi bir saat sonra doldu. Kaydı yeniden oluştur, notun hâlâ burada.", ar: "انتهت صلاحية المسودة بعد ساعة. أنشئ السجل من جديد، ملاحظتك ما زالت هنا.", tl: "Nag-expire ang draft pagkalipas ng isang oras. Gawin muli ang tala; nandito pa ang note mo." },
  in_the_future: { de: "Der Zeitpunkt liegt in der Zukunft.", en: "The time is in the future.", tr: "Zaman gelecekte.", ar: "الوقت في المستقبل.", tl: "Nasa hinaharap ang oras." },
  newer_version_exists: { de: "Jemand hat diesen Eintrag gerade korrigiert. Lade die Seite neu.", en: "Someone just corrected this entry. Reload the page.", tr: "Biri bu kaydı az önce düzeltti. Sayfayı yenile.", ar: "صحّح شخص ما هذا السجل للتو. أعد تحميل الصفحة.", tl: "May nagtama na ng tala. I-reload ang page." },
  unknown: { de: "Das hat nicht geklappt. Versuche es noch einmal.", en: "That did not work. Please try again.", tr: "Olmadı. Lütfen tekrar dene.", ar: "لم ينجح ذلك. حاول مجدداً.", tl: "Hindi gumana. Subukan muli." },
} satisfies Record<string, Labels>;

const manager = {
  alerts: { de: "Hinweise", en: "Alerts" },
  openAlerts: { de: "Offen", en: "Open" },
  handledAlerts: { de: "Erledigt", en: "Handled" },
  noAlerts: { de: "Keine offenen Hinweise.", en: "No open alerts." },
  noAlertsWhy: { de: "Neue Hinweise entstehen aus bestätigten Einträgen.", en: "New alerts come from confirmed entries." },
  noHandled: { de: "In den letzten 90 Tagen wurde nichts erledigt.", en: "Nothing was handled in the last 90 days." },
  riskOff: { de: "Das Risikomodul ist für diese Einrichtung ausgeschaltet.", en: "The risk module is switched off for this facility." },
  riskOffWhy: { de: "Es wird nach der rechtlichen Prüfung freigeschaltet.", en: "It is switched on after the legal review." },
  advisory: { de: "Hinweise beruhen nur auf dokumentierten Angaben. Sie ersetzen keine fachliche Einschätzung.", en: "Alerts are based on documented entries only. They do not replace professional judgement." },
  severity3: { de: "Dringend", en: "Urgent" },
  severity2: { de: "Warnung", en: "Warning" },
  severity1: { de: "Beobachten", en: "Watch" },
  basedOn: { de: "Zugrunde liegende Einträge", en: "Entries behind this alert" },
  noLongerPresent: { de: "Zuletzt nicht mehr auffällig", en: "No longer present in the latest entries" },
  yourResponse: { de: "Was wurde veranlasst?", en: "What was done?" },
  responsePlaceholder: { de: "z. B. Hausarzt um 14 Uhr informiert", en: "e.g. informed the doctor at 14:00" },
  markHandled: { de: "Als erledigt speichern", en: "Save as handled" },
  handledBy: { de: "Erledigt von {name}", en: "Handled by {name}" },
  since: { de: "seit", en: "since" },
  toResident: { de: "Alle Einträge ansehen", en: "See all entries" },

  pilot: { de: "Pilotmessung", en: "Pilot report" },
  lastDays: { de: "Letzte {n} Tage", en: "Last {n} days" },
  entriesCount: { de: "Einträge", en: "Entries" },
  byNurses: { de: "von {n} Pflegekräften in {m} Schichten", en: "by {n} nurses in {m} shifts" },
  timePerEntry: { de: "Zeit pro Eintrag", en: "Time per entry" },
  timePerEntryNote: { de: "Median: sprechen, warten, prüfen. Davon {n} s warten.", en: "Median: speak, wait, check. Of this, {n} s waiting." },
  savedPerShift: { de: "Gespart pro Schicht", en: "Saved per shift" },
  savedNote: { de: "gegenüber {n} s pro Eintrag ohne PflegeVoice", en: "compared with {n} s per entry without PflegeVoice" },
  savedUnknown: { de: "Noch unbekannt. Dafür fehlt der Vergleich ohne PflegeVoice.", en: "Not known yet. The comparison without PflegeVoice is missing." },
  costPerNurse: { de: "Kosten pro Kraft und Monat", en: "Cost per nurse and month" },
  costNote: { de: "Spracherkennung und Sprachmodell, ohne Hosting", en: "Speech and language models, without hosting" },
  costUnknown: { de: "{a} Audiominuten und {t} Tokens verbraucht. Preise sind nicht hinterlegt.", en: "{a} audio minutes and {t} tokens used. No prices are configured." },
  correctionRates: { de: "So oft wurde korrigiert", en: "How often fields were corrected" },
  correctionNote: { de: "Anteil der Vorschläge, die eine Pflegekraft geändert, ergänzt oder entfernt hat", en: "Share of suggestions a nurse changed, added or removed" },
  freeText: { de: "Berichtstext", en: "Report text" },
  field: { de: "Feld", en: "Field" },
  rate: { de: "Quote", en: "Rate" },
  changed: { de: "geändert", en: "changed" },
  added: { de: "ergänzt", en: "added" },
  removed: { de: "entfernt", en: "removed" },
  ofTotal: { de: "von", en: "of" },
  languagesUsed: { de: "Diktiert in", en: "Dictated in" },
  baseline: { de: "Vergleich ohne PflegeVoice", en: "Comparison without PflegeVoice" },
  baselineWhy: { de: "Beobachte eine Kollegin oder einen Kollegen beim Dokumentieren wie bisher und trage die Zeit ein.", en: "Watch a colleague document the usual way and enter the time." },
  baselineSoFar: { de: "Bisher {n} Einträge beobachtet.", en: "{n} entries observed so far." },
  date: { de: "Datum", en: "Date" },
  minutes: { de: "Minuten", en: "Minutes" },
  add: { de: "Eintragen", en: "Add" },
  noPilotData: { de: "In diesem Zeitraum wurde noch nichts diktiert.", en: "Nothing was dictated in this period." },

  standards: { de: "Hausstandards", en: "Standards" },
  standardsWhy: { de: "Passende Abschnitte gehen bei jedem Diktat an das Sprachmodell. So schreibt es in den Begriffen eures Hauses.", en: "Matching passages go to the language model with every note, so it writes in your facility's terms." },
  noStandards: { de: "Noch keine Hausstandards. Der erste kann eure Vorgabe zur Wunddokumentation sein.", en: "No standards yet. A good first one is your rule for wound documentation." },
  newStandard: { de: "Neuer Standard", en: "New standard" },
  title: { de: "Titel", en: "Title" },
  text: { de: "Text", en: "Text" },
  save: { de: "Speichern", en: "Save" },
  edit: { de: "Bearbeiten", en: "Edit" },
  delete: { de: "Löschen", en: "Delete" },
  deleteStandard: { de: "„{name}“ löschen?", en: "Delete “{name}”?" },
} satisfies Record<string, { de: string; en: string }>;

const strings: Record<string, Partial<Labels> & { de: string }> = { ...nurse, ...manager };
export type StringKey = keyof typeof nurse | keyof typeof manager;

export function translate(language: UiLanguage, key: StringKey, values: Record<string, string | number> = {}): string {
  const entry = strings[key];
  const text = entry?.[language] ?? entry?.de ?? key;
  return text.replace(/\{(\w+)\}/g, (_, name: string) => String(values[name] ?? ""));
}

export function isStringKey(key: string): key is StringKey {
  return key in strings;
}

export const UI_LANGUAGES: { code: UiLanguage; name: string }[] = [
  { code: "de", name: "Deutsch" },
  { code: "en", name: "English" },
  { code: "tr", name: "Türkçe" },
  { code: "ar", name: "العربية" },
  { code: "tl", name: "Tagalog" },
];

/** Languages offered for dictation, in their own names. Others work through automatic detection. */
export const SPOKEN_LANGUAGES: { code: string; name: string }[] = [
  ...UI_LANGUAGES,
  { code: "pl", name: "Polski" },
  { code: "ro", name: "Română" },
  { code: "uk", name: "Українська" },
  { code: "ru", name: "Русский" },
  { code: "hr", name: "Hrvatski" },
  { code: "bs", name: "Bosanski" },
  { code: "sr", name: "Srpski" },
  { code: "sq", name: "Shqip" },
  { code: "vi", name: "Tiếng Việt" },
  { code: "hi", name: "हिन्दी" },
  { code: "es", name: "Español" },
  { code: "pt", name: "Português" },
  { code: "it", name: "Italiano" },
  { code: "fr", name: "Français" },
  { code: "fa", name: "فارسی" },
];

export function languageName(code: string): string {
  return SPOKEN_LANGUAGES.find((l) => l.code === code)?.name ?? code;
}

export function direction(language: string): "rtl" | "ltr" {
  return language === "ar" || language === "fa" ? "rtl" : "ltr";
}

export const LanguageContext = createContext<UiLanguage>("de");

export function useText() {
  const language = useContext(LanguageContext);
  return {
    language,
    t: (key: StringKey, values?: Record<string, string | number>) => translate(language, key, values),
    label: (labels: Labels) => labels[language],
  };
}

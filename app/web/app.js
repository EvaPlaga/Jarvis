const root = document.getElementById("app");
const REFRESH_MS = 30_000;
const LEAD = { "": "Keine", 0: "Zu Beginn", 10: "10 Minuten vorher", 60: "1 Stunde vorher", 1440: "1 Tag vorher" };
const REPEAT = { none: "Einmalig", daily: "Täglich", weekly: "Wöchentlich", monthly: "Monatlich", yearly: "Jährlich" };
const STATE = { on: "An", off: "Aus", open: "Offen", closed: "Zu", opening: "Öffnet", closing: "Schließt", heat: "Heizt", auto: "Automatik", unavailable: "Nicht erreichbar", unknown: "Unbekannt" };
const VACUUM = { docked: "In der Station", cleaning: "Saugt", paused: "Pausiert", returning: "Fährt zur Station", idle: "Bereit", error: "Störung" };
// Zustände, wie Home Assistant sie für Miele-Geräte meldet.
const APPLIANCE = {
  off: "Aus", on: "An", idle: "Bereit", programmed: "Programm gewählt", waiting_to_start: "Startet später",
  in_use: "Läuft", pause: "Pause", rinse_hold: "Spülstopp", program_ended: "Fertig",
  program_interrupted: "Abgebrochen", failure: "Störung",
};
const ACTION = { on: "An", off: "Aus", open: "Auf", stop: "Stopp", close: "Zu", start: "Start", pause: "Pause", dock: "Zur Station" };

let data = null;
let view = "heute";
let users = [];
let pushDevice = null;
let siri = { active: false, key: null };
const bubbles = [];

// --- Hilfen ---------------------------------------------------------------

function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key in el && key !== "list") el[key] = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

async function api(method, path, body, headers = {}) {
  let response;
  try {
    response = await fetch(`/api/${path}`, {
      method,
      headers: { ...(body && !(body instanceof Blob) && { "Content-Type": "application/json" }), ...headers },
      body: body instanceof Blob ? body : body && JSON.stringify(body),
    });
  } catch {
    throw new Error("Jarvis ist gerade nicht erreichbar.");
  }
  const result = response.status === 204 ? null : await response.json().catch(() => null);
  if (response.status === 401) {
    data = null;
    renderLogin(false);
  }
  if (!response.ok) {
    const detail = result?.detail;
    throw new Error(typeof detail === "string" ? detail : "Bitte prüfe deine Eingaben.");
  }
  return result;
}

function toast(text, remind = false) {
  const el = h("div", { className: remind ? "toast remind" : "toast" }, text);
  document.getElementById("toasts").append(el);
  setTimeout(() => el.remove(), remind ? 60_000 : 5_000);
}

async function act(promise, message) {
  try {
    await promise;
    if (message) toast(message);
    await refresh(true);
    return true;
  } catch (error) {
    toast(error.message);
    return false;
  }
}

const day = (iso) => iso.slice(0, 10);
const clock = (iso) => iso.slice(11, 16);
const isDisplay = () => data.me.role === "display";
const pad = (n) => String(n).padStart(2, "0");
const isoDay = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

function shiftDay(iso, days) {
  const d = new Date(`${day(iso)}T12:00`);
  d.setDate(d.getDate() + days);
  return isoDay(d);
}

function dayName(iso) {
  const today = day(data.now);
  if (day(iso) === today) return "Heute";
  if (day(iso) === shiftDay(today, 1)) return "Morgen";
  return longDay(iso);
}

const longDay = (iso) => new Date(`${day(iso)}T12:00`)
  .toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" });

const allTasks = () => data.lists.flatMap((l) => l.tasks.map((t) => ({ ...t, listName: l.name })));

// --- Bausteine --------------------------------------------------------------

function checkbox(task) {
  return h("input", {
    type: "checkbox", checked: task.done, "aria-label": `${task.title} erledigt`,
    onchange: (e) => act(api("PUT", `tasks/${task.id}/done`, { done: e.target.checked })),
  });
}

function thread() {
  const today = day(data.now);
  const now = clock(data.now);
  const allDay = [];
  const items = [];
  for (const e of data.events.filter((e) => day(e.start) <= today && e.end > `${today}T00:00`)) {
    if (e.all_day) { allDay.push(e.title); continue; }
    const early = day(e.start) < today;
    items.push({
      time: early ? "00:00" : clock(e.start), label: early ? "seit gestern" : clock(e.start), past: e.end <= data.now,
      mark: h("span", { className: "dot" }), title: e.title,
      note: [`bis ${clock(e.end)}`, e.location].filter(Boolean).join(", "),
    });
  }
  const late = [];
  for (const t of allTasks().filter((t) => t.due && day(t.due) <= today)) {
    if (day(t.due) < today) { if (!t.done) late.push(t); continue; }
    items.push({ time: clock(t.due), label: clock(t.due), past: t.done, mark: checkbox(t), title: t.title, note: t.listName });
  }
  items.push({ time: now, label: now, now: true, mark: h("span", { className: "dot" }), title: "Jetzt" });
  items.sort((a, b) => a.time.localeCompare(b.time));
  return h("section", { className: "card" },
    h("h2", {}, "Heute"),
    allDay.length > 0 && h("p", {}, `Ganztägig: ${allDay.join(", ")}`),
    h("ul", { className: "thread" }, items.map((i) =>
      h("li", { className: i.now ? "now" : i.past ? "past" : "" },
        h("span", { className: "time" }, i.label), i.mark,
        h("div", { className: "grow" }, h("div", { className: "title" }, i.title),
          i.note && h("div", { className: "small soft" }, i.note))))),
    items.length === 1 && h("p", { className: "soft" }, "Heute steht nichts mehr an."),
    late.length > 0 && h("h2", { className: "late" }, "Überfällig"),
    late.length > 0 && h("ul", { className: "rows" }, late.map(taskRow)));
}

function taskRow(task) {
  const late = task.due && !task.done && task.due < data.now;
  return h("li", { className: task.done ? "done" : "" }, checkbox(task),
    h("div", { className: "grow" }, h("div", { className: "title" }, task.title),
      task.due && h("div", { className: `small ${late ? "late" : "soft"}` }, `${dayName(task.due)}, ${clock(task.due)} Uhr`)),
    !isDisplay() && h("button", {
      className: "quiet", "aria-label": `${task.title} löschen`,
      onclick: () => act(api("DELETE", `tasks/${task.id}`)),
    }, "Löschen"));
}

function agenda(days, withDelete) {
  const today = day(data.now);
  const groups = new Map();
  for (const e of data.events) {
    const key = day(e.start) < today ? today : day(e.start);
    if (key > shiftDay(today, days) || (!withDelete && key === today)) continue;
    groups.set(key, [...(groups.get(key) ?? []), e]);
  }
  if (groups.size === 0) return h("p", { className: "soft" }, "Keine Termine in diesem Zeitraum.");
  return h("div", { className: "agenda" }, [...groups].map(([key, events]) => h("div", {},
    h("p", { className: "small soft" }, dayName(key)),
    h("ul", { className: "rows" }, events.map((e) => h("li", {},
      h("div", { className: "grow" }, h("div", { className: "title" }, e.title),
        h("div", { className: "small soft" }, [
          e.all_day ? "Ganztägig" : `${clock(e.start)} bis ${clock(e.end)}`, e.location,
          e.repeat !== "none" && REPEAT[e.repeat]].filter(Boolean).join(", "))),
      !e.shared && h("span", { className: "tag" }, "Privat"),
      withDelete && h("button", {
        className: "quiet", "aria-label": `${e.title} löschen`,
        onclick: (ev) => confirmFirst(ev.target, e.repeat === "none" ? "Wirklich?" : "Ganze Serie?",
          () => act(api("DELETE", `events/${e.id}`), "Termin gelöscht.")),
      }, "Löschen")))))));
}

// Zweiter Druck auf denselben Knopf bestätigt.
function confirmFirst(button, question, action) {
  if (button.dataset.asked) return action();
  const before = button.textContent;
  button.dataset.asked = "1";
  button.textContent = question;
  setTimeout(() => { delete button.dataset.asked; button.textContent = before; }, 4_000);
}

function listCard(list) {
  return h("section", { className: "card" },
    h("div", { className: "card-head" }, h("h2", { className: "title" }, list.name),
      !list.shared && h("span", { className: "tag" }, "Privat")),
    list.tasks.length ? h("ul", { className: "rows" }, list.tasks.map(taskRow))
      : h("p", { className: "soft" }, "Noch leer."),
    !isDisplay() && h("form", {
      onsubmit: (e) => {
        e.preventDefault();
        const { title, due } = Object.fromEntries(new FormData(e.target));
        act(api("POST", `lists/${list.id}/tasks`, { title, due: due || null }));
      },
      className: "form",
    },
      h("label", { className: "field" }, "Neuer Eintrag", h("input", { name: "title", required: true, maxLength: 200, id: `neu-${list.id}` })),
      h("label", { className: "field" }, "Erinnern am (optional)", h("input", { name: "due", type: "datetime-local" })),
      h("button", { className: "main" }, "Hinzufügen")),
    !isDisplay() && h("button", {
      className: "quiet",
      onclick: (e) => confirmFirst(e.target, "Mit allen Einträgen löschen?", () => act(api("DELETE", `lists/${list.id}`), "Gelöscht.")),
    }, list.kind === "project" ? "Projekt löschen" : "Liste löschen"));
}

const degrees = (value) => `${value.toLocaleString("de-DE")}°`;

function deviceState(d) {
  if (d.kind === "sensor") return APPLIANCE[d.state] ?? STATE[d.state] ?? d.state;
  if (d.kind === "vacuum") return VACUUM[d.state] ?? STATE[d.state] ?? d.state;
  if (d.kind === "script") return { on: "Läuft", off: "" }[d.state] ?? STATE[d.state] ?? d.state;
  const measured = d.current === null ? "" : `, gemessen ${degrees(d.current)}`;
  return (STATE[d.state] ?? d.state) + measured;
}

function deviceControls(d, send) {
  if (d.kind === "climate") {
    return [
      h("button", { "aria-label": `${d.name} kälter`, disabled: d.value === null, onclick: () => send("set_temperature", d.value - 0.5) }, "−"),
      h("span", { className: "temp" }, d.value === null ? "–" : degrees(d.value)),
      h("button", { "aria-label": `${d.name} wärmer`, disabled: d.value === null, onclick: () => send("set_temperature", d.value + 0.5) }, "+")];
  }
  if (d.kind === "script") {
    const button = (label, value) => h("button", {
      "aria-label": `${d.name}: ${label}`, onclick: () => send("start", value, `${d.name}: Befehl gesendet.`),
    }, label);
    return d.minutes.length ? d.minutes.map((m) => button(`${m} Min.`, m)) : [button("Starten", null)];
  }
  return d.actions.map((a) => h("button", {
    className: a === d.state || (a === "close" && d.state === "closed") ? "on" : "",
    "aria-label": `${d.name} ${ACTION[a]}`, onclick: () => send(a),
  }, ACTION[a]));
}

function homeCard() {
  // Melder mit Hinweis erscheinen nur, solange sie anschlagen.
  const hints = data.devices.filter((d) => d.kind === "binary_sensor" && d.hint && d.state === "on");
  const rows = data.devices.filter((d) => !(d.kind === "binary_sensor" && d.hint));
  return h("section", { className: "card" }, h("h2", {}, "Haus"),
    data.home_demo && h("p", { className: "small soft" }, "Ausgedachte Geräte zum Ausprobieren, es wird nichts geschaltet."),
    data.home_error && h("p", { className: "late" }, data.home_error),
    hints.map((d) => h("p", { className: "hint" }, d.hint)),
    h("ul", { className: "rows" }, rows.map((d) => {
      const send = (action, value = null, message = undefined) =>
        act(api("POST", `devices/${encodeURIComponent(d.id)}`, { action, value }), message);
      return h("li", {}, h("div", { className: "device grow" },
        h("div", {}, h("div", {}, d.name), h("div", { className: "small soft" }, deviceState(d))),
        h("div", { className: "inline" }, deviceControls(d, send))));
    })));
}

// --- Ansichten --------------------------------------------------------------

const views = {
  heute: ["Heute", () => [
    h("div", { className: "head" }, h("div", {}, h("p", { className: "soft" }, `Hallo ${data.me.name}`), h("h1", {}, longDay(data.now)))),
    h("div", { className: "columns" }, thread(),
      h("section", { className: "card" }, h("h2", {}, "Nächste Tage"), agenda(7, false))),
  ]],

  termine: ["Termine", () => [
    h("h1", {}, "Termine"),
    h("section", { className: "card" }, h("h2", {}, "Neuer Termin"), eventForm()),
    h("section", { className: "card" }, h("h2", {}, "Nächste 30 Tage"), agenda(30, true)),
  ]],

  listen: ["Listen", () => [
    h("h1", {}, "Listen und Projekte"),
    h("div", { className: "columns" }, data.lists.map(listCard),
      h("section", { className: "card" }, h("h2", {}, "Neu anlegen"), h("form", {
        className: "form",
        onsubmit: (e) => {
          e.preventDefault();
          const f = new FormData(e.target);
          act(api("POST", "lists", { name: f.get("name"), kind: f.get("kind"), shared: f.has("shared") }), "Angelegt.");
        },
      },
        h("label", { className: "field" }, "Name", h("input", { name: "name", required: true, maxLength: 200, id: "liste-name" })),
        h("label", { className: "field" }, "Art", h("select", { name: "kind" },
          h("option", { value: "list" }, "Liste"), h("option", { value: "project" }, "Projekt"))),
        h("label", { className: "check" }, h("input", { name: "shared", type: "checkbox", checked: true }), "Für alle sichtbar"),
        h("button", { className: "main" }, "Anlegen")))),
  ]],

  haus: ["Haus", () => [h("h1", {}, "Haus"), homeCard()]],

  jarvis: ["Jarvis", () => [
    h("div", { className: "head" }, h("h1", {}, data.assistant.name),
      bubbles.length > 0 && h("button", { onclick: async () => { if (await act(api("DELETE", "chat"))) { bubbles.length = 0; render(); } } }, "Neues Gespräch")),
    chat(),
  ]],

  mehr: ["Mehr", () => [
    h("h1", {}, "Einstellungen"),
    pushCard(),
    voiceCard(),
    siriCard(),
    data.me.role === "admin" && userCard(),
    data.me.role === "admin" && h("section", { className: "card" }, h("h2", {}, "Sicherung"),
      h("p", { className: "soft" }, "Enthält alle Personen, Termine und Listen, auch private. Bewahre die Datei sicher auf. Auf einem neuen Gerät spielst du sie beim Einrichten ein."),
      h("a", { className: "button", href: "/api/backup", download: "" }, "Sicherung herunterladen")),
    h("section", { className: "card" }, h("h2", {}, `Angemeldet als ${data.me.name}`),
      h("form", {
        className: "form",
        onsubmit: (e) => {
          e.preventDefault();
          act(api("PUT", "password", Object.fromEntries(new FormData(e.target))), "Passwort geändert. Andere Geräte und Siri sind abgemeldet.");
        },
      },
        h("label", { className: "field" }, "Bisheriges Passwort", h("input", { name: "old", type: "password", required: true, autocomplete: "current-password" })),
        h("label", { className: "field" }, "Neues Passwort (mindestens 8 Zeichen)", h("input", { name: "new", type: "password", minLength: 8, required: true, autocomplete: "new-password" })),
        h("button", {}, "Passwort ändern")),
      h("button", { onclick: logout }, "Abmelden")),
  ]],
};

// --- Mitteilungen -----------------------------------------------------------

async function currentPush() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) return null;
  return (await navigator.serviceWorker.ready).pushManager.getSubscription();
}

async function enablePush() {
  if (await Notification.requestPermission() !== "granted") throw new Error("Mitteilungen sind auf diesem Gerät nicht erlaubt.");
  const { key } = await api("GET", "push");
  const bytes = Uint8Array.from(atob(key.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0));
  const worker = await navigator.serviceWorker.ready;
  // Nach einem Umzug auf ein neues Gerät passt der alte Schlüssel nicht mehr.
  await (await worker.pushManager.getSubscription())?.unsubscribe();
  pushDevice = await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes });
  const { endpoint, keys } = pushDevice.toJSON();
  await api("POST", "push", { endpoint, keys });
  await api("POST", "push/test", { endpoint });
}

async function disablePush() {
  const device = await currentPush();
  if (!device) return;
  await api("POST", "push/remove", { endpoint: device.endpoint });
  await device.unsubscribe();
  pushDevice = null;
}

function pushCard() {
  const iPhone = /iPhone|iPad/.test(navigator.userAgent);
  const installed = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
  let content;
  if (!window.isSecureContext) {
    content = h("p", {}, "Öffne Jarvis über die sichere Adresse, die mit https beginnt. Über diese Adresse erlauben Geräte keine Mitteilungen.");
  } else if (iPhone && !installed) {
    content = h("p", {}, "Füge Jarvis zuerst zum Home-Bildschirm hinzu: In Safari auf „Teilen“ und dann auf „Zum Home-Bildschirm“ tippen. Öffne Jarvis danach von dort.");
  } else if (!("PushManager" in window)) {
    content = h("p", {}, "Dieser Browser unterstützt keine Mitteilungen.");
  } else if (pushDevice) {
    content = h("div", { className: "inline" },
      h("button", { onclick: () => act(api("POST", "push/test", { endpoint: pushDevice.endpoint }), "Testmitteilung gesendet.") }, "Testen"),
      h("button", { onclick: () => act(disablePush(), "Mitteilungen sind aus.") }, "Ausschalten"));
  } else {
    content = h("button", { className: "main", onclick: () => act(enablePush(), "Mitteilungen sind an.") }, "Auf diesem Gerät einschalten");
  }
  return h("section", { className: "card" }, h("h2", {}, "Mitteilungen"),
    h("p", { className: "soft" }, "Jarvis erinnert dich an Termine und Aufgaben, auch wenn die App geschlossen ist."), content);
}

// --- Siri -------------------------------------------------------------------

async function loadSettings() {
  if (data.me.role === "admin") users = await api("GET", "users").catch(() => users);
  siri.active = await api("GET", "siri/key").then((s) => s.active, () => siri.active);
}

async function createSiriKey() {
  siri = { active: true, key: (await api("POST", "siri/key")).key };
}

async function deleteSiriKey() {
  await api("DELETE", "siri/key");
  siri = { active: false, key: null };
}

function copyField(label, value) {
  return h("div", { className: "copy" },
    h("label", { className: "field" }, label, h("input", { value, readOnly: true, onfocus: (e) => e.target.select() })),
    h("button", {
      "aria-label": `${label} kopieren`,
      onclick: () => navigator.clipboard.writeText(value).then(() => toast("Kopiert."), () => toast("Bitte den Text markieren und selbst kopieren.")),
    }, "Kopieren"));
}

function siriCard() {
  const name = data.assistant.name;
  const secure = location.protocol === "https:";
  const create = () => act(createSiriKey(), "Schlüssel erstellt.");
  return h("section", { className: "card" }, h("h2", {}, "Siri und Aktionstaste"),
    h("p", { className: "soft" }, `Sprich mit ${name}, ohne die App zu öffnen. Dafür legst du auf dem iPhone einmal einen Kurzbefehl an.`),
    h("a", { href: "https://github.com/EvaPlaga/Jarvis/blob/main/docs/siri.md", target: "_blank", rel: "noreferrer" }, "Anleitung öffnen"),
    !secure && h("p", {}, "Öffne Jarvis auf dem iPhone über die sichere Adresse, die mit https beginnt. Dort bekommst du die Angaben für den Kurzbefehl."),
    secure && siri.key && [
      copyField("Adresse", `${location.origin}/api/siri`),
      copyField("Schlüssel", `Bearer ${siri.key}`),
      h("p", { className: "small soft" }, "Der Schlüssel wird nur jetzt angezeigt. Wer ihn hat, kann in deinem Namen mit Jarvis sprechen. Teile deshalb auch den fertigen Kurzbefehl nicht.")],
    siri.active && !siri.key && h("p", {}, "Ein Schlüssel ist eingerichtet. Ein neuer ersetzt ihn, dann musst du den Kurzbefehl anpassen."),
    h("div", { className: "inline" },
      secure && !siri.active && h("button", { className: "main", onclick: create }, "Schlüssel erstellen"),
      secure && siri.active && h("button", { onclick: (e) => confirmFirst(e.target, "Alten ersetzen?", create) }, "Neuer Schlüssel"),
      siri.active && h("button", { onclick: (e) => confirmFirst(e.target, "Wirklich?", () => act(deleteSiriKey(), "Siri hat keinen Zugang mehr.")) }, "Zugang entfernen")));
}

async function logout() {
  await disablePush().catch(() => {});
  siri = { active: false, key: null };
  if (await act(api("POST", "logout"))) bubbles.length = 0;
}

function eventForm() {
  const today = day(data.now);
  const endField = h("label", { className: "field" }, "Bis", h("input", { name: "until", type: "time", value: "10:00" }));
  const startField = h("label", { className: "field" }, "Von", h("input", { name: "from", type: "time", value: "09:00", required: true }));
  return h("form", {
    className: "form",
    onsubmit: (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      const allDay = f.has("all_day");
      const date = f.get("date");
      const start = allDay ? `${date}T00:00` : `${date}T${f.get("from")}`;
      // Endet ein Termin vor seinem Beginn, geht er über Mitternacht.
      const end = allDay ? `${shiftDay(date, 1)}T00:00`
        : `${f.get("until") > f.get("from") ? date : shiftDay(date, 1)}T${f.get("until")}`;
      act(api("POST", "events", {
        title: f.get("title"), start, end, all_day: allDay, location: f.get("location"),
        repeat: f.get("repeat"), shared: f.has("shared"),
        remind: f.get("remind") === "" ? null : Number(f.get("remind")),
      }), `Eingetragen: ${longDay(date)}. Erinnerung: ${LEAD[f.get("remind")]}.`);
    },
  },
    h("label", { className: "field" }, "Titel", h("input", { name: "title", required: true, maxLength: 200, id: "termin-titel" })),
    h("label", { className: "field" }, "Tag", h("input", { name: "date", type: "date", value: today, required: true })),
    startField, endField,
    h("label", { className: "field" }, "Ort (optional)", h("input", { name: "location", maxLength: 200 })),
    h("label", { className: "field" }, "Wiederholung", h("select", { name: "repeat" },
      Object.entries(REPEAT).map(([value, label]) => h("option", { value }, label)))),
    h("label", { className: "field" }, "Erinnerung", h("select", { name: "remind" },
      ["", 0, 10, 60, 1440].map((value) => h("option", { value: String(value) }, LEAD[value])))),
    h("label", { className: "check" }, h("input", {
      name: "all_day", type: "checkbox",
      onchange: (e) => { startField.hidden = endField.hidden = e.target.checked; },
    }), "Ganztägig"),
    h("label", { className: "check" }, h("input", { name: "shared", type: "checkbox", checked: true }), "Für alle sichtbar"),
    h("button", { className: "main" }, "Eintragen"));
}

let resetFor = null;

function userCard() {
  const roles = { admin: "Verwaltung", member: "Person", display: "Touchscreen" };
  return h("section", { className: "card" }, h("h2", {}, "Wer Jarvis nutzt"),
    h("ul", { className: "rows" }, users.map((u) => h("li", {}, h("span", { className: "grow" }, u.name), h("span", { className: "tag" }, roles[u.role]),
      u.name !== data.me.name && h("button", { className: "quiet", onclick: () => { resetFor = resetFor === u.id ? null : u.id; render(); } }, "Neues Passwort")))),
    users.filter((u) => u.id === resetFor).map((u) => h("form", {
      className: "form",
      onsubmit: async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target));
        if (await act(api("PUT", `users/${u.id}/password`, body), `Neues Passwort für ${u.name} gespeichert, alle Geräte sind abgemeldet.`)) { resetFor = null; render(); }
      },
    },
      h("label", { className: "field" }, `Neues Passwort für ${u.name}`, h("input", { name: "new", type: "password", minLength: 8, required: true, autocomplete: "new-password" })),
      h("button", {}, "Speichern"))),
    h("form", {
      className: "form",
      onsubmit: (e) => {
        e.preventDefault();
        act(api("POST", "users", Object.fromEntries(new FormData(e.target))), "Hinzugefügt.");
      },
    },
      h("label", { className: "field" }, "Name", h("input", { name: "name", required: true, autocomplete: "off", id: "person-name" })),
      h("label", { className: "field" }, "Passwort (mindestens 8 Zeichen)", h("input", { name: "password", type: "password", minLength: 8, required: true, autocomplete: "new-password" })),
      h("label", { className: "field" }, "Art", h("select", { name: "role" },
        h("option", { value: "member" }, "Person"), h("option", { value: "display" }, "Touchscreen"))),
      h("button", { className: "main" }, "Hinzufügen")));
}

// --- Gespräch ---------------------------------------------------------------

const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition;

const VOICE = "stimme";
const player = new Audio();
let stopSound = null;
let turn = Promise.resolve(); // Antworten werden nacheinander vorgelesen.
const voices = new Set();
let listening = null; // Läuft gerade eine Aufnahme? { text, done, stop }

const chosenVoice = () => {
  const saved = localStorage.getItem(VOICE);
  return data.voice.voices.includes(saved) ? saved : data.voice.default;
};

// iPhones spielen Ton nur ab, wenn der Player beim Tippen schon einmal lief. Dafür reicht ein stiller Ton.
function unlockPlayer() {
  const bytes = new Uint8Array(46);
  const view = new DataView(bytes.buffer);
  const word = (at, value) => [...value].forEach((c, i) => { bytes[at + i] = c.charCodeAt(0); });
  word(0, "RIFF"); view.setUint32(4, 38, true); word(8, "WAVEfmt "); view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); view.setUint16(22, 1, true); view.setUint32(24, 8000, true);
  view.setUint32(28, 16000, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  word(36, "data"); view.setUint32(40, 2, true);
  play(new Blob([bytes], { type: "audio/wav" })).catch(() => {});
}

function play(blob) {
  const url = URL.createObjectURL(blob);
  stopSound?.();
  return new Promise((resolve, reject) => {
    stopSound = resolve;
    player.onended = resolve;
    player.onerror = reject;
    player.src = url;
    player.play().catch(reject);
  }).finally(() => URL.revokeObjectURL(url));
}

// Wer Jarvis ins Wort fällt, bricht ab, was er gerade sagt. Noch nicht begonnene Antworten folgen danach.
function interrupt(all = false) {
  for (const voice of voices) if (all || voice.started) voice.cancel();
  player.pause();
  stopSound?.();
  if ("speechSynthesis" in window) speechSynthesis.cancel();
}

async function fetchSpeech(text) {
  const response = await fetch("/api/speech", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, voice: chosenVoice() }),
  });
  if (!response.ok) throw new Error("Die Stimme ist gerade nicht erreichbar.");
  return response.blob();
}

// Teilt nur an Satzenden, nach denen ein neuer Satz beginnt, nicht nach "5." oder "z. B.".
const SENTENCE_END = /(?<=[^\s\d.]{2}[.!?:]|[!?])\s+(?=[„"A-ZÄÖÜ\d])|\n+/;

// Nimmt eine Antwort Stück für Stück an und liest jeden Satz vor, sobald er fertig ist.
function startSpeaking() {
  let text = "";
  let ended = false;
  let cancelled = false;
  let wake = () => {};

  function takePart(first) {
    const parts = text.split(SENTENCE_END);
    const rest = ended ? "" : parts.pop();
    let part = parts.shift() ?? "";
    // Der erste Satz soll schnell kommen, danach klingen kurze Sätze zusammen flüssiger.
    while (!first && parts.length && part.length + parts[0].length < 200) part += ` ${parts.shift()}`;
    if (part.length > 900) {
      const cut = part.lastIndexOf(" ", 900);
      parts.unshift(part.slice(cut > 0 ? cut : 900));
      part = part.slice(0, cut > 0 ? cut : 900);
    }
    text = [...parts, rest].join("\n");
    return part;
  }

  async function* sounds() {
    let first = true;
    while (!cancelled) {
      const part = takePart(first);
      if (/[\p{L}\d]/u.test(part)) {
        first = false;
        yield { part, sound: data?.voice.state === "ready" ? await fetchSpeech(part).catch(() => null) : null };
      } else if (ended && !text) return;
      else if (!part) await new Promise((resolve) => { wake = resolve; });
    }
  }

  const voice = {
    started: false,
    add(part) { text += part; wake(); },
    end() { ended = true; wake(); },
    cancel() { cancelled = true; wake(); },
  };
  voices.add(voice);
  const before = turn;
  turn = (async () => {
    const source = sounds();
    let next = source.next();
    next.catch(() => {});
    await before;
    while (!cancelled) {
      const { done, value } = await next;
      while (listening) await listening.done;
      if (done || cancelled) return;
      voice.started = true;
      next = source.next(); // Der nächste Satz wird schon berechnet, während dieser erklingt.
      next.catch(() => {});
      await (value.sound ? play(value.sound) : speakInBrowser(value.part));
    }
  })().catch(() => toast("Der Ton ließ sich nicht abspielen.")).finally(() => voices.delete(voice));
  return voice;
}

function speakInBrowser(text) {
  if (!("speechSynthesis" in window)) return null;
  return new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "de-DE";
    utterance.onend = utterance.onerror = resolve;
    speechSynthesis.speak(utterance);
  });
}

function voiceCard() {
  const { state, voices, sent_to: sentTo, problem } = data.voice;
  if (state === "browser" && !problem) return null;
  const label = (v) => (/^[MF]\d$/.test(v) ? `${v[0] === "M" ? "Männlich" : "Weiblich"} ${v[1]}` : v);
  return h("section", { className: "card" }, h("h2", {}, "Stimme"),
    problem && h("p", {}, `${problem} So lange liest eine andere Stimme vor.`),
    state === "loading"
      ? h("p", { className: "soft" }, "Die Stimme wird gerade geladen. Beim ersten Mal kann das einige Minuten dauern.")
      : [h("p", { className: "soft" }, `Gilt für dieses Gerät. ${sentTo ? `Vorgelesene Texte gehen dafür an ${sentTo}.` : "Jarvis berechnet die Stimme selbst, die Texte bleiben zu Hause."}`),
        h("div", { className: "inline" },
          h("select", { "aria-label": "Stimme", onchange: (e) => localStorage.setItem(VOICE, e.target.value) },
            voices.map((v) => h("option", { value: v, selected: v === chosenVoice() }, label(v)))),
          h("button", { onclick: () => { interrupt(true); unlockPlayer(); const voice = startSpeaking(); voice.add(`Hallo ${data.me.name}, ich bin ${data.assistant.name}. Morgen um 15:30 Uhr steht der Zahnarzt an. Soll ich dich vorher erinnern?`); voice.end(); } }, "Anhören"))]);
}

async function askStream(body, onText, onDone) {
  const failed = new Error("Jarvis ist gerade nicht erreichbar.");
  const response = await fetch("/api/chat", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  }).catch(() => { throw failed; });
  if (!response.ok) throw new Error((await response.json().catch(() => null))?.detail ?? "Das hat nicht geklappt.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let rest = "";
  while (true) {
    const { done, value } = await reader.read().catch(() => { throw failed; });
    if (done) throw failed; // Die Antwort endet immer mit "done" oder "error".
    const lines = (rest + decoder.decode(value, { stream: true })).split("\n");
    rest = lines.pop();
    for (const line of lines.map((l) => JSON.parse(l))) {
      if (line.error) throw new Error(line.error);
      if (line.done !== undefined) return onDone(line.done);
      onText(line.text);
    }
  }
}

// Eine Frage nach der anderen, auch wenn die nächste kommt, während Jarvis noch überlegt.
let asking = Promise.resolve();

function ask(text, spoken) {
  const answer = { text: "Einen Moment …" };
  bubbles.push({ text, mine: true }, answer);
  render();
  const voice = spoken ? startSpeaking() : null;
  asking = asking.then(() => answerTo(text, spoken, answer, voice)).catch(() => {});
}

async function answerTo(text, spoken, answer, voice) {
  let written = "";
  try {
    await askStream({ text, spoken }, (part) => {
      voice?.add(part);
      written += part;
      answer.text = written.trim() || answer.text;
      if (answer.element) answer.element.textContent = answer.text;
    }, (full) => {
      if (!written.trim()) voice?.add(full);
      answer.text = full;
    });
  } catch (error) {
    Object.assign(answer, { text: error.message, error: true });
    if (!written.trim()) voice?.add(error.message);
  }
  voice?.end();
  await refresh(true);
}

const PAUSE_MS = 1800; // So lange darf man beim Sprechen Luft holen.
let draft = "";

// Hört zu, bis eine längere Pause kommt oder jemand auf "Fertig" tippt.
function listen() {
  interrupt();
  unlockPlayer();
  if (data.voice.state === "ready") fetch("/api/speech/warm", { method: "POST" }).catch(() => {});
  const recognition = new Recognition();
  recognition.lang = "de-DE";
  recognition.continuous = true;
  recognition.interimResults = true;
  let timer;
  let finish;
  let failed = false;
  const current = { text: "", stop: () => recognition.stop(), done: new Promise((resolve) => { finish = resolve; }) };
  listening = current;
  recognition.onresult = (e) => {
    current.text = [...e.results].map((r) => r[0].transcript.trim()).filter(Boolean).join(" ");
    const input = document.getElementById("chat-text");
    if (input) input.value = current.text;
    clearTimeout(timer);
    timer = setTimeout(current.stop, PAUSE_MS);
  };
  recognition.onerror = () => { failed = true; };
  recognition.onend = () => {
    clearTimeout(timer);
    listening = null;
    if (current.text) ask(current.text, true);
    else {
      if (failed) toast("Ich habe dich nicht verstanden.");
      render();
    }
    finish();
  };
  recognition.start();
  render();
}

function chat() {
  if (!data.assistant.ready) {
    return h("section", { className: "card" }, h("h2", {}, "Gespräche sind noch nicht eingerichtet"),
      h("p", {}, "Dafür fehlt der Schlüssel ANTHROPIC_API_KEY in der Datei .env. Die Anleitung steht in der README. Alles andere funktioniert schon."));
  }
  const input = h("input", { name: "text", required: true, maxLength: 4000, autocomplete: "off", "aria-label": "Nachricht", placeholder: listening ? "Ich höre zu" : "Setz Milch auf die Einkaufsliste", id: "chat-text", value: listening?.text ?? draft, readOnly: !!listening, oninput: (e) => { draft = e.target.value; } });
  return h("div", { className: "chat" },
    h("div", { className: "bubbles", "aria-live": "polite" }, bubbles.map((b) => {
      b.element = h("div", { className: `bubble ${b.mine ? "mine" : ""} ${b.error ? "error" : ""}` }, b.text);
      return b.element;
    })),
    h("form", { className: "inline", onsubmit: (e) => { e.preventDefault(); if (listening) return listening.stop(); const text = input.value; draft = ""; ask(text, false); } },
      input,
      Recognition && window.isSecureContext && h("button", {
        type: "button", onclick: () => (listening ? listening.stop() : listen()),
      }, listening ? "Fertig" : "Sprechen"),
      h("button", { className: "main" }, "Senden")));
}

// --- Rahmen -----------------------------------------------------------------

function render() {
  if (!data) return;
  dirty = false;
  const active = document.activeElement;
  const typing = active?.id === "chat-text" ? [active.selectionStart, active.selectionEnd] : null;
  document.title = data.assistant.name;
  if (isDisplay()) {
    root.className = "wall";
    root.replaceChildren(h("main", {},
      h("div", { className: "head" }, h("div", { className: "clock" }, clock(data.now)), h("h1", {}, longDay(data.now)),
        h("button", { className: "quiet", onclick: (e) => confirmFirst(e.target, "Wirklich abmelden?", logout) }, "Abmelden")),
      h("div", { className: "columns" }, thread(),
        h("div", { className: "stack" },
          h("section", { className: "card" }, h("h2", {}, "Nächste Tage"), agenda(7, false)),
          data.lists.map(listCard)),
        homeCard())));
    return;
  }
  root.className = "";
  root.replaceChildren(h("div", { className: "shell" },
    h("nav", { "aria-label": "Bereiche" }, h("strong", {}, data.household),
      Object.entries(views).map(([key, [label]]) => h("button", {
        "aria-current": key === view ? "page" : null,
        onclick: async () => {
          view = key;
          siri.key = null;
          if (key === "mehr") {
            await loadSettings();
            pushDevice = await Promise.race([currentPush().catch(() => null), new Promise((r) => setTimeout(r, 1000, null))]);
          }
          render();
          scrollTo(0, 0);
        },
      }, key === "jarvis" ? data.assistant.name : label))),
    h("main", {}, views[view][1]())));
  // Wer gerade die nächste Frage tippt, soll weiterschreiben können.
  const input = document.getElementById("chat-text");
  if (typing && input) {
    input.focus();
    input.setSelectionRange(...typing);
  }
}

function renderLogin(setup) {
  // start.bat gibt den Code in der Adresse mit. Er soll danach nicht im Verlauf stehen.
  const code = new URLSearchParams(location.hash.slice(1)).get("code") ?? "";
  if (code) history.replaceState(null, "", "/");
  root.className = "";
  const field = (label, name, type, autocomplete, value = "") => h("label", { className: "field" }, label,
    h("input", { name, type, autocomplete, value, required: true, minLength: setup && name === "password" ? 8 : 0 }));
  root.replaceChildren(h("div", { className: "login" }, h("form", {
    className: "card",
    onsubmit: async (e) => {
      e.preventDefault();
      const body = Object.fromEntries(new FormData(e.target));
      try {
        await api("POST", setup ? "setup" : "login", body);
        await refresh(true);
      } catch (error) {
        toast(error.message);
      }
    },
  },
    h("h1", {}, setup ? "Jarvis einrichten" : "Anmelden"),
    setup && h("p", { className: "soft" }, "Den Einrichtungscode findest du am PC im schwarzen Fenster, das sich mit start.bat geöffnet hat, und am Pi in Home Assistant im Protokoll der App. Suche dort nach „Einrichtungscode“."),
    setup && field("Einrichtungscode", "code", "text", "off", code),
    field("Name", "name", "text", "username"),
    field(setup ? "Passwort (mindestens 8 Zeichen)" : "Passwort", "password", "password", setup ? "new-password" : "current-password"),
    h("button", { className: "main" }, setup ? "Einrichten" : "Anmelden"),
    setup && h("label", { className: "field" }, "Oder eine Sicherung einspielen (Code oben eintragen)",
      h("input", {
        type: "file", accept: ".db",
        onchange: async (e) => {
          const [file] = e.target.files;
          const code = root.querySelector("[name=code]").value.trim();
          e.target.value = "";
          if (!file) return;
          try {
            if (!/^[0-9a-f]+$/.test(code)) throw new Error("Trage zuerst den Einrichtungscode ein.");
            await api("POST", "restore", file, { "X-Einrichtungscode": code });
            renderLogin(false);
            toast("Sicherung eingespielt. Melde dich mit deinem bisherigen Passwort an.");
          } catch (error) { toast(error.message); }
        },
      })))));
}

// Nicht neu zeichnen, solange jemand tippt oder ein Formular angefangen hat.
let dirty = false;
root.addEventListener("input", (e) => { if (e.target.closest("form")) dirty = true; });

async function refresh(force = false) {
  data = await api("GET", "overview");
  if (view === "mehr" && !isDisplay()) await loadSettings();
  remind();
  if (force || !dirty) render();
}

function remind() {
  const seen = JSON.parse(localStorage.getItem("erinnert") ?? "[]");
  for (const { key, title, body } of data.reminders) {
    if (seen.includes(key)) continue;
    seen.push(key);
    toast(`Erinnerung: ${title}${body ? ` (${body})` : ""}`, true);
  }
  localStorage.setItem("erinnert", JSON.stringify(seen.slice(-200)));
}

async function start() {
  try {
    const status = await api("GET", "status");
    if (status.setup) return renderLogin(true);
    await refresh(true);
  } catch (error) {
    if (error.message !== "Bitte melde dich an.") toast(error.message);
  }
}

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");
setInterval(() => { if (data) refresh().catch(() => {}); }, REFRESH_MS);
document.addEventListener("visibilitychange", () => { if (!document.hidden && data) refresh().catch(() => {}); });
start();

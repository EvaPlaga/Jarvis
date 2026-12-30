const root = document.getElementById("app");
const REFRESH_MS = 30_000;
const REMIND_MINUTES = 15;
const REPEAT = { none: "Einmalig", daily: "Täglich", weekly: "Wöchentlich", monthly: "Monatlich", yearly: "Jährlich" };
const STATE = { on: "An", off: "Aus", open: "Offen", closed: "Zu", opening: "Öffnet", closing: "Schließt", heat: "Heizt", auto: "Automatik", unavailable: "Nicht erreichbar", unknown: "Unbekannt" };
// Zustände, wie Home Assistant sie für Miele-Geräte meldet.
const APPLIANCE = {
  off: "Aus", on: "An", idle: "Bereit", programmed: "Programm gewählt", waiting_to_start: "Startet später",
  in_use: "Läuft", pause: "Pause", rinse_hold: "Spülstopp", program_ended: "Fertig",
  program_interrupted: "Abgebrochen", failure: "Störung",
};
const ACTION = { on: "An", off: "Aus", open: "Auf", stop: "Stopp", close: "Zu" };

let data = null;
let view = "heute";
let users = [];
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

async function api(method, path, body) {
  let response;
  try {
    response = await fetch(`/api/${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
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
    h("section", { className: "card" }, h("h2", {}, "Erinnerungen"),
      h("p", { className: "soft" }, "Jarvis erinnert an Aufgaben mit Uhrzeit, solange die App geöffnet ist."),
      "Notification" in window && window.isSecureContext && Notification.permission === "default" &&
        h("button", { onclick: async () => { await Notification.requestPermission(); render(); } }, "Mitteilungen erlauben")),
    data.me.role === "admin" && userCard(),
    h("section", { className: "card" }, h("h2", {}, `Angemeldet als ${data.me.name}`),
      h("button", { onclick: logout }, "Abmelden")),
  ]],
};

async function logout() {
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
      }), `Eingetragen: ${longDay(date)}.`);
    },
  },
    h("label", { className: "field" }, "Titel", h("input", { name: "title", required: true, maxLength: 200, id: "termin-titel" })),
    h("label", { className: "field" }, "Tag", h("input", { name: "date", type: "date", value: today, required: true })),
    startField, endField,
    h("label", { className: "field" }, "Ort (optional)", h("input", { name: "location", maxLength: 200 })),
    h("label", { className: "field" }, "Wiederholung", h("select", { name: "repeat" },
      Object.entries(REPEAT).map(([value, label]) => h("option", { value }, label)))),
    h("label", { className: "check" }, h("input", {
      name: "all_day", type: "checkbox",
      onchange: (e) => { startField.hidden = endField.hidden = e.target.checked; },
    }), "Ganztägig"),
    h("label", { className: "check" }, h("input", { name: "shared", type: "checkbox", checked: true }), "Für alle sichtbar"),
    h("button", { className: "main" }, "Eintragen"));
}

function userCard() {
  const roles = { admin: "Verwaltung", member: "Person", display: "Touchscreen" };
  return h("section", { className: "card" }, h("h2", {}, "Wer Jarvis nutzt"),
    h("ul", { className: "rows" }, users.map((u) => h("li", {}, h("span", { className: "grow" }, u.name), h("span", { className: "tag" }, roles[u.role])))),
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

function speak(text) {
  if (!("speechSynthesis" in window)) return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "de-DE";
  speechSynthesis.speak(utterance);
}

async function ask(text, spoken) {
  const answer = { text: "Einen Moment …" };
  bubbles.push({ text, mine: true }, answer);
  render();
  try {
    answer.text = (await api("POST", "chat", { text })).text;
    if (spoken) speak(answer.text);
  } catch (error) {
    Object.assign(answer, { text: error.message, error: true });
  }
  await refresh(true);
}

function chat() {
  if (!data.assistant.ready) {
    return h("section", { className: "card" }, h("h2", {}, "Gespräche sind noch nicht eingerichtet"),
      h("p", {}, "Dafür fehlt der Schlüssel ANTHROPIC_API_KEY in der Datei .env. Die Anleitung steht in der README. Alles andere funktioniert schon."));
  }
  const input = h("input", { name: "text", required: true, maxLength: 4000, autocomplete: "off", "aria-label": "Nachricht", placeholder: "Setz Milch auf die Einkaufsliste", id: "chat-text" });
  return h("div", { className: "chat" },
    h("div", { className: "bubbles", "aria-live": "polite" }, bubbles.map((b) =>
      h("div", { className: `bubble ${b.mine ? "mine" : ""} ${b.error ? "error" : ""}` }, b.text))),
    h("form", { className: "inline", onsubmit: (e) => { e.preventDefault(); const text = input.value; input.value = ""; ask(text, false); } },
      input,
      Recognition && window.isSecureContext && h("button", {
        type: "button",
        onclick: (e) => {
          const button = e.target;
          const recognition = new Recognition();
          recognition.lang = "de-DE";
          recognition.onresult = (r) => ask(r.results[0][0].transcript, true);
          recognition.onerror = () => toast("Ich habe dich nicht verstanden.");
          recognition.onend = () => { button.textContent = "Sprechen"; button.disabled = false; };
          button.textContent = "Ich höre zu";
          button.disabled = true;
          recognition.start();
        },
      }, "Sprechen"),
      h("button", { className: "main" }, "Senden")));
}

// --- Rahmen -----------------------------------------------------------------

function render() {
  if (!data) return;
  dirty = false;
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
          if (key === "mehr" && data.me.role === "admin") users = await api("GET", "users").catch(() => users);
          render();
          scrollTo(0, 0);
        },
      }, key === "jarvis" ? data.assistant.name : label))),
    h("main", {}, views[view][1]())));
}

function renderLogin(setup) {
  root.className = "";
  const field = (label, name, type, autocomplete) => h("label", { className: "field" }, label,
    h("input", { name, type, autocomplete, required: true, minLength: setup && name === "password" ? 8 : 0 }));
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
    setup && h("p", { className: "soft" }, "Der Einrichtungscode steht im Fenster, in dem du Jarvis gestartet hast."),
    setup && field("Einrichtungscode", "code", "text", "off"),
    field("Name", "name", "text", "username"),
    field(setup ? "Passwort (mindestens 8 Zeichen)" : "Passwort", "password", "password", setup ? "new-password" : "current-password"),
    h("button", { className: "main" }, setup ? "Einrichten" : "Anmelden"))));
}

// Nicht neu zeichnen, solange jemand tippt oder ein Formular angefangen hat.
let dirty = false;
root.addEventListener("input", (e) => { if (e.target.closest("form")) dirty = true; });

async function refresh(force = false) {
  data = await api("GET", "overview");
  if (view === "mehr" && data.me.role === "admin") users = await api("GET", "users");
  remind();
  if (force || !dirty) render();
}

function remind() {
  const seen = new Set(JSON.parse(localStorage.getItem("erinnert") ?? "[]"));
  const now = new Date(data.now);
  for (const task of allTasks()) {
    if (task.done || !task.due) continue;
    const minutes = (now - new Date(task.due)) / 60_000;
    const key = `${task.id}@${task.due}`;
    if (minutes < 0 || minutes > REMIND_MINUTES || seen.has(key)) continue;
    seen.add(key);
    toast(`Erinnerung: ${task.title}`, true);
    if ("Notification" in window && Notification.permission === "granted") {
      navigator.serviceWorker?.ready.then((sw) => sw.showNotification("Erinnerung", { body: task.title, tag: key }));
    }
  }
  localStorage.setItem("erinnert", JSON.stringify([...seen].slice(-200)));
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

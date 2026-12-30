// Hält nur die Oberfläche vor. Termine und Listen kommen immer frisch vom Server.
const CACHE = "jarvis-1";
const FILES = ["/", "/app.js", "/style.css", "/icon.svg", "/manifest.webmanifest"];

self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES))));

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || !FILES.includes(url.pathname)) return;
  e.respondWith(fetch(e.request).then((response) => {
    const copy = response.clone();
    if (response.ok) e.waitUntil(caches.open(CACHE).then((c) => c.put(e.request, copy)));
    return response;
  }).catch(() => caches.match(e.request)));
});

self.addEventListener("push", (e) => {
  const { title, body, tag } = e.data.json();
  e.waitUntil(self.registration.showNotification(title, { body, tag, icon: "/icon-192.png" }));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  e.waitUntil(self.clients.openWindow("/"));
});

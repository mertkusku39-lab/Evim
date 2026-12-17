// Evim telefon bildirimleri (Mert 2026-12-17)
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("push", e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (x) { d = { title: "Evim", body: e.data ? e.data.text() : "" }; }
  e.waitUntil(self.registration.showNotification(d.title || "Evim", {
    body: d.body || "", icon: "/static/icon-192.png", badge: "/static/icon-192.png",
    tag: d.tag || undefined, renotify: !!d.tag, data: { url: d.url || "/telefon" }, vibrate: [200, 100, 200]
  }));
});
self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || "/telefon";
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(list => {
    for (const c of list) if (c.url.indexOf("/telefon") >= 0 && "focus" in c) return c.focus();
    return self.clients.openWindow(url);
  }));
});

// Service worker: shows web-push alerts. The text always carries the disclaimer (added server-side).
self.addEventListener("push", (event) => {
  let d = { title: "LandslideGuard Murree", body: "" };
  try {
    d = event.data.json();
  } catch (e) {
    d.body = event.data ? event.data.text() : "";
  }
  event.waitUntil(self.registration.showNotification(d.title, { body: d.body, tag: "lsg-alert" }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(clients.openWindow("/alerts"));
});

const cacheName = 'krikbuzz-v2';
const shell = ['/', '/app.js', '/style.css', '/icon.svg', '/manifest.webmanifest'];
self.oninstall = event => event.waitUntil(caches.open(cacheName).then(c => c.addAll(shell)));
self.onactivate = event => event.waitUntil(caches.delete('krikbuzz-v1'));
self.onfetch = event => {
  const url = new URL(event.request.url);
  if (url.origin === location.origin && shell.includes(url.pathname)) {
    event.respondWith(fetch(event.request).catch(() => caches.match(url.pathname)));
  }
};

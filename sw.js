// Network first: always try for the newest page and data, and fall back to the
// last copy saved here only when offline.
var CACHE = 'lotto-picker-v2';
var CORE = ['./', 'index.html', 'style.css', 'main.js', 'data.json', 'privacy.html', 'manifest.webmanifest', 'icons/icon.svg'];

self.addEventListener('install', function (event) {
    event.waitUntil(caches.open(CACHE).then(function (cache) { return cache.addAll(CORE); }));
    self.skipWaiting();
});

self.addEventListener('activate', function (event) {
    event.waitUntil(caches.keys().then(function (keys) {
        return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); }));
});

self.addEventListener('fetch', function (event) {
    var request = event.request;
    var url = new URL(request.url);
    if (request.method !== 'GET' || url.origin !== self.location.origin) return;

    event.respondWith(
        fetch(request, { cache: 'no-store' }).then(function (response) {
            if (response.ok) {
                var copy = response.clone();
                caches.open(CACHE).then(function (cache) { cache.put(url.origin + url.pathname, copy); });
            }
            return response;
        }).catch(function () {
            return caches.match(request, { ignoreSearch: true }).then(function (hit) {
                return hit || (request.mode === 'navigate' ? caches.match('./') : Response.error());
            });
        })
    );
});

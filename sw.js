/* Rede primeiro: a versão publicada sempre prevalece; o cache só atende quando não há conexão. */
const CACHE_NAME = 'bem-baiano-v6';
const ARQUIVOS = ['./', './index.html', './contato.html', './404.html', './style.css', './app.js',
  './chrome-ifbaiano.css', './tokens-ifbaiano.css', './base-ifbaiano.css', './acesso-ifbaiano.js',
  './marca-if-baiano-horizontal.png', './favicon-if-baiano.png'];

self.addEventListener('install', event => {
  self.skipWaiting();
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(ARQUIVOS)));
});

self.addEventListener('activate', event => {
  event.waitUntil(caches.keys()
    .then(nomes => Promise.all(nomes.filter(n => n !== CACHE_NAME).map(n => caches.delete(n))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET' || new URL(event.request.url).origin !== self.location.origin) return;
  event.respondWith(fetch(event.request).catch(() => caches.match(event.request)));
});

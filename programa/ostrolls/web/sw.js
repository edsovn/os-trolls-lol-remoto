// Service worker do Os Trolls - LoL Remoto: deixa o app instalável e mostra um aviso quando o PC está desligado.
// Tudo vem sempre da rede (os dados são ao vivo); o cache guarda só a tela de "PC desligado".
const CACHE = "ostrolls-v1";
const OFFLINE = `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="theme-color" content="#0e1320">
<title>Os Trolls - LoL Remoto</title><style>
body{margin:0;min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;
background:#0e1320;color:#e8ecf5;font:15px/1.4 system-ui,sans-serif;text-align:center;padding:16px;box-sizing:border-box}
img{width:96px;height:96px;opacity:.6}button{font:inherit;font-weight:600;border:0;border-radius:10px;padding:12px 22px;
background:#3ec7b3;color:#06231f}</style></head><body>
<img src="/icones/icone-192.png" alt=""><strong>PC desligado ou LoL fechado</strong>
<div style="color:#8f9bb5">Confira se o programa Os Trolls está aberto no PC.<br>Confira também se o celular está no Wi-Fi de casa.</div>
<button onclick="location.reload()">Tentar de novo</button>
<script>setInterval(()=>fetch("/api/estado",{cache:"no-store"}).then(r=>{if(r.ok)location.reload()}).catch(()=>{}),5000)</script>
</body></html>`;

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(["/icones/icone-192.png"])).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.mode === "navigate") {
    e.respondWith(fetch(req).catch(() => new Response(OFFLINE, { headers: { "Content-Type": "text/html; charset=utf-8" } })));
  } else if (new URL(req.url).pathname.startsWith("/icones/")) {
    e.respondWith(caches.match(req).then(r => r || fetch(req)));
  }
});

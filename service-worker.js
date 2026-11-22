/*
 * service-worker.js — PWA للـ P-Zone Cost Control.
 *   - يكاش الشِل والأصول الثابتة (CSS/JS/خطوط/صور) → فتح أسرع + تثبيت على الموبايل.
 *   - الـ API (/api/) شبكة فقط — الداتا لايف من السيرفر (مفيش offline للأرقام).
 *   - التنقّلات: شبكة الأول، وإلا الشِل المكاش.
 * لتحديث الكاش: غيّر رقم النسخة في CACHE.
 */
const CACHE = "pzone-v10";

// الشِل الأساسي — بنحاول نكاشه عند التثبيت (أي فشل بيتجاهل، مش بيكسر التثبيت)
const SHELL = [
  "/",
  "/home/main.css", "/home/index.css", "/home/index.js",
  "/shared/tokens.css", "/shared/session.js", "/shared/theme.js",
  "/vendor/fonts/tajawal.css", "/vendor/fontawesome/all.min.css",
  "/img/icon-192.png", "/img/icon-512.png",
];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE)
      .then((c) => Promise.all(SHELL.map((u) => c.add(u).catch(() => {}))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

const STATIC_RE   = /\.(css|js|png|jpg|jpeg|gif|svg|ico|woff2?|ttf|eot|mp4|webm)$/i;
const APP_CODE_RE = /\.(css|js)$/i;   // كود الموقع (CSS/JS، مش vendor) — network-first عشان أي تعديل يظهر فورًا

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;                 // كتابة → شبكة عادي
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;  // خارجي → متجاهَل
  if (url.pathname.startsWith("/api/")) return;     // API → شبكة فقط (لايف)

  // كود الموقع (CSS/JS، مش vendor): شبكة الأول → الجديد دايمًا، والكاش احتياطي offline بس
  if (APP_CODE_RE.test(url.pathname) && !url.pathname.startsWith("/vendor/")) {
    e.respondWith(
      fetch(req).then((r) => {
        if (r && r.ok) {
          const copy = r.clone();
          caches.open(CACHE).then((c) => c.put(req, copy));
        }
        return r;
      }).catch(() => caches.match(req))
    );
    return;
  }

  // خطوط/صور/vendor (نادرًا تتغيّر): من الكاش الأول + تحديث بالخلفية (stale-while-revalidate)
  if (STATIC_RE.test(url.pathname)) {
    e.respondWith(
      caches.match(req).then((cached) => {
        const net = fetch(req).then((r) => {
          if (r && r.ok) {
            const copy = r.clone();
            caches.open(CACHE).then((c) => c.put(req, copy));
          }
          return r;
        }).catch(() => cached);
        return cached || net;
      })
    );
    return;
  }

  // تنقّلات/صفحات: شبكة الأول بلا كاش HTTP (عشان روابط ?v= تفضل حديثة)، وإلا الشِل المكاش
  e.respondWith(fetch(req, { cache: "no-store" }).catch(() => caches.match("/")));
});

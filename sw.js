// Keeps this page and the lists of images that you opened. If the connection drops, you see the last copy.
const KEEP = "copy-1", CATALOGS = ["data.source.coop", "vantor-opendata.s3.amazonaws.com"];

addEventListener("install", event => event.waitUntil(caches.open(KEEP).then(cache => cache.addAll(["./", "web/app.js", "web/find.js", "web/ui.js", "web/tools.js", "web/catalogs.js", "web/folder.js", "web/raster.js", "web/style.css", "web/leaflet/leaflet.js", "web/leaflet/leaflet.css"])).then(() => skipWaiting())));
addEventListener("activate", event => event.waitUntil(clients.claim()));

addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  const catalog = CATALOGS.includes(url.host) && url.pathname.endsWith(".json");
  if (event.request.method !== "GET" || !(url.origin === location.origin || catalog)) return;
  event.respondWith(newest(event, catalog));
});

/** Always tries the internet first, so an old copy never hides new images. */
async function newest(event, catalog) {
  const cache = await caches.open(KEEP);
  try {
    const answer = await fetch(event.request, {signal: AbortSignal.timeout(15000)});
    if (answer.ok) {
      const headers = new Headers(answer.headers);
      headers.set("x-saved", new Date().toISOString());
      const copy = new Response(await answer.clone().blob(), {status: 200, headers});
      // A full disk must not stop the page.
      event.waitUntil(cache.put(event.request, copy).catch(() => {}));
      return answer;
    }
    return (answer.status >= 500 && await cache.match(event.request, {ignoreSearch: !catalog})) || answer;
  } catch (error) {
    const copy = await cache.match(event.request, {ignoreSearch: !catalog});
    if (copy) return copy;
    throw error;
  }
}

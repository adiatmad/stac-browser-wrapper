// Other catalogs: the public list of catalogs, and searching a catalog that has a search.
// The rules must match app.py. tests/test_web_matches_app.py compares the two.

export const DIRECTORY = "https://raw.githubusercontent.com/opengeos/geospatial-data-catalogs/master/stac_catalogs.json";
const parse = (url, base) => { try { return new URL(url, base); } catch { return null; } };
const isHttps = url => parse(url)?.protocol === "https:";
const text = value => String(value ?? "").trim();

/** The catalogs that everybody may open, by name. */
export function publicCatalogs(records) {
  if (!Array.isArray(records)) throw new Error("The list of catalogs has an unknown format.");
  return records.filter(r => r?.access === "public" && r.isPrivate === false && text(r.title) && isHttps(text(r.url)))
    .map(r => ({title: text(r.title), url: text(r.url), summary: text(r.summary), updated: text(r.updated), searchable: !!r.isApi}))
    .sort((a, b) => a.title.localeCompare(b.title));
}

export function matching(catalogs, words) {
  const term = text(words).toLowerCase();
  return catalogs.filter(c => `${c.title}\n${c.summary}`.toLowerCase().includes(term));
}

/** The address where this catalog can be searched, or null. Only an address that the catalog itself names. */
export function searchAddress(url, doc) {
  for (const link of doc?.links ?? []) {
    if (link?.rel !== "search" || String(link.method || "GET").toUpperCase() !== "GET" || !text(link.href)) continue;
    const address = parse(text(link.href), url);
    if (address?.protocol === "https:") return address.href;
  }
  return null;
}

/** The address of a search. area is "west,south,east,north", dates is one date or "from/to". */
export function searchUrl(address, {area = "", dates = "", collections = "", limit = 100} = {}) {
  const url = parse(address);
  if (url?.protocol !== "https:") throw new Error("The address of the search must start with https://.");
  if (text(area)) {
    const sides = text(area).split(",").map(side => side.trim()), [w, s, e, n] = sides.map(Number);
    if (sides.length !== 4 || sides.some(side => side === "" || !Number.isFinite(Number(side)))) throw new Error("The area needs four numbers: west, south, east, north.");
    if (Math.abs(w) > 180 || Math.abs(e) > 180 || Math.abs(s) > 90 || Math.abs(n) > 90) throw new Error("The area must be in degrees: longitude from -180 to 180, latitude from -90 to 90.");
    if (w === e || s >= n) throw new Error("The area has no size. The order is west, south, east, north, and south must be smaller than north.");
    url.searchParams.set("bbox", sides.join(","));
  }
  if (text(dates)) url.searchParams.set("datetime", text(dates));
  const ids = text(collections).split(",").map(id => id.trim()).filter(Boolean);
  if (ids.length) url.searchParams.set("collections", ids.join(","));
  url.searchParams.set("limit", limit);
  url.hash = "";
  return url.href;
}

/** Two days from the form as one period. Without a first or last day the period is open. */
export function period(from, to) {
  if (!from && !to) return "";
  if (from && to && from > to) throw new Error("The first day is after the last day.");
  return `${from ? from + "T00:00:00Z" : ".."}/${to ? to + "T23:59:59Z" : ".."}`;
}

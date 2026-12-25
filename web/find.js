// The rules of the page: which events exist, what an image needs, and whether OpenAerialMap has it already.
// tests/web/answers.json has the right answers for real catalogs.

export const PLANET_ROOT = "https://data.source.coop/planet/disasterdata/catalog.json";
export const VANTOR_ROOT = "https://vantor-opendata.s3.amazonaws.com/events/catalog.json";
const HOT_STAC = "https://api.imagery.hotosm.org/stac";
export const OAM_SEARCH = `${HOT_STAC}/search`;
/** Everything that OpenAerialMap shows: what people upload, and what it takes from others every few hours. Its fifth list of others has heights, not images. */
const OAM_COLLECTIONS = {"openaerialmap": "", "maxar-opendata": "Maxar Open Data", "noaa-emergency-response": "NOAA Emergency Response", "planet-opendata": "Planet Disaster Data", "vantor-opendata": "Vantor Open Data"};
const OAM_UPLOAD = "https://upload.imagery.hotosm.org/";
export const MAX_IMAGES = 250;
export const LONG_LINK = 7000;
export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MONTH = "(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*";

const parse = (url, base) => { try { return url == null ? null : new URL(url, base); } catch { return null; } };
const listOf = value => Array.isArray(value) ? value : [];
export const isPlanet = url => { const u = parse(url); return u?.protocol === "https:" && u.host === "data.source.coop" && u.pathname.startsWith("/planet/disasterdata/"); };
/** The lists of all disasters. They are not a disaster themselves. */
export const isRoot = url => url === PLANET_ROOT || url === VANTOR_ROOT;
export const isVantor = url => { const u = parse(url); return u?.protocol === "https:" && u.host === "vantor-opendata.s3.amazonaws.com" && u.pathname.startsWith("/events/"); };
/** Python's quote(): also escapes the five characters that encodeURIComponent leaves alone. */
const quote = text => encodeURIComponent(text).replace(/[!'()*]/g, c => "%" + c.charCodeAt(0).toString(16).toUpperCase());
const titleCase = text => String(text).replace(/\p{L}+/gu, w => w[0].toUpperCase() + w.slice(1).toLowerCase());
const filled = value => value != null && value !== "" && !(Array.isArray(value) && !value.length);

// ---------- Events ----------

export function planetEvents(root) {
  return eventLinks(PLANET_ROOT, root, ["child"], isPlanet, parts => parts.length === 4 && parts[3] === "catalog.json", slug => titleCase(slug.replaceAll("-", " ")));
}

export function vantorEvents(root) {
  // Vantor's names already have their own capitals ("DRC-Ebola-May-2026").
  return eventLinks(VANTOR_ROOT, root, ["child", "collection"], isVantor, parts => parts.length >= 3 && parts.at(-1).toLowerCase().endsWith(".json"),
    slug => (slug === slug.toLowerCase() ? titleCase(slug) : slug).replaceAll("-", " "));
}

function eventLinks(rootUrl, root, rels, isOwn, isEvent, nameOf) {
  const events = new Map();
  for (const link of listOf(root?.links)) {
    const url = rels.includes(link?.rel) && link.href ? parse(link.href, rootUrl) : null;
    if (!url) continue;
    const parts = url.pathname.split("/").filter(Boolean);
    if (!isOwn(url.href) || !isEvent(parts) || events.has(url.href)) continue;
    events.set(url.href, {url: url.href, title: String(link.title || nameOf(parts.at(-2)))});
  }
  return [...events.values()];
}

/** [year, month, day] from the address of an event. 0 where the provider gives no month or day. */
export function eventDate(url) {
  const slug = parse(url)?.pathname.split("/").filter(Boolean).at(-2) ?? "";
  let m = slug.match(/(20\d{2})-(0[1-9]|1[0-2])(?:-(\d{2}))?$/);
  if (m) return [+m[1], +m[2], +(m[3] ?? 0)];
  m = slug.match(new RegExp(`-(${MONTH})-(20\\d{2})$`, "i"));
  if (m) return [+m[2], MONTHS.indexOf(titleCase(m[1].slice(0, 3))) + 1, 0];
  m = slug.match(/(20\d{2})$/);
  return m ? [+m[1], 0, 0] : [0, 0, 0];
}

export function eventLabel(title, url, provider) {
  const name = title.trim().replace(/^Planet Crisis Response\s*[—–-]\s*/, "").replace(/\s*\([^()]*20\d{2}\)$/, "")
    .replace(new RegExp(`\\s+(?:${MONTH}\\s+)?20\\d{2}$`), "");
  const [year, month] = eventDate(url);
  const when = month ? `${MONTHS[month - 1]} ${year}` : year || "";
  return when ? `${name} (${when}) · ${provider}` : `${name} · ${provider}`;
}

/** All events in one list, newest first. */
export function eventList(byProvider) {
  const all = Object.entries(byProvider).flatMap(([provider, events]) => events.map(e => ({url: e.url, label: eventLabel(e.title, e.url, provider)})));
  const key = e => { const [y, m, d] = eventDate(e.url); return y * 10000 + m * 100 + d; };
  return all.sort((a, b) => key(b) - key(a));
}

/** The address of the catalog behind a pasted link. */
export function catalogUrl(pasted) {
  let url = pasted.trim();
  if (url.includes("/external/")) {
    // What comes after ? belongs to the STAC Browser page, not to the catalog.
    url = url.split("/external/").pop();
    try { url = decodeURIComponent(url); } catch { /* Not encoded. */ }
    url = url.split("?")[0];
  }
  if (!/^https?:\/\//i.test(url)) url = "https://" + url;
  const page = url.replace(/\/$/, "").match(/^https:\/\/(?:www\.)?source\.coop\/planet\/disasterdata(?:\/([a-z0-9][a-z0-9-]*))?(?:\/catalog\.json)?$/i);
  if (page) return page[1] ? `https://data.source.coop/planet/disasterdata/${page[1]}/catalog.json` : PLANET_ROOT;
  return parse(url)?.protocol === "https:" ? url : null;
}

// ---------- Images ----------

/** What an image gets from the catalogs above it: license, providers, and before or after the disaster. */
export function inherit(doc, parent = {}) {
  const context = {...parent}, props = doc?.properties ?? {};
  for (const key of ["license", "providers", "platform", "instruments", "constellation", "vehicle_name", "phase", "odp:phase"]) {
    const value = filled(doc?.[key]) ? doc[key] : props[key];
    if (filled(value)) context[key] = value;
  }
  const own = doc?.phase || doc?.["odp:phase"] || props.phase || props["odp:phase"];
  if (own) context.phase = own;
  else {
    const text = [doc?.id, doc?.title, doc?.description, props.title].map(v => v || "").join(" ").toLowerCase();
    const before = /\b(pre[- ]event|baseline)\b/.test(text), after = /\bpost[- ]event\b/.test(text);
    if (before !== after) context.phase = before ? "PRE" : "POST";
  }
  const word = String(context.phase ?? "").trim().toUpperCase();
  if (/^PRE([-_]EVENT)?$/.test(word)) context.phase = "PRE";
  if (/^POST([-_]EVENT)?$/.test(word)) context.phase = "POST";
  return context;
}

function assetsOf(item) {
  return Object.entries(item.assets ?? {}).filter(([, a]) => a?.href).map(([key, a]) => {
    const path = parse(a.href, "https://x/")?.pathname.toLowerCase() ?? "";
    const name = key.toLowerCase(), type = String(a.type ?? "").toLowerCase(), roles = (a.roles ?? []).map(r => String(r).toLowerCase());
    return {href: a.href, name, type, roles, path,
      mask: name.includes("mask") || ["udm", "udm2"].includes(name) || roles.some(r => r.includes("mask")),
      visual: roles.includes("visual") || ["visual", "overview"].includes(name) || name.includes("rgb"),
      tiff: /\.tiff?$/.test(path) || type.includes("geotiff")};
  });
}

/** The image file that people can look at. Never a mask, and for Planet never the scientific bands. */
export function imageFile(url, item, context = {}) {
  // OpenAerialMap fetches the file from the web, so an s3:// address is no use.
  const files = assetsOf(item).filter(a => a.tiff && !a.mask && /^https?:$/.test(parse(a.href, url)?.protocol));
  const planet = isPlanet(url) || (context.providers ?? []).some(p => String(p?.name ?? "").toLowerCase().includes("planet"));
  const file = files.find(a => a.visual) ?? (planet ? null : files[0]);
  return file ? new URL(file.href, url).href : null;
}

function preview(url, item) {
  const a = assetsOf(item).find(a => (a.roles.includes("thumbnail") || a.name.includes("thumbnail")) && (a.type.startsWith("image/") || /\.(jpe?g|png|webp)$/.test(a.path)));
  const found = a && parse(a.href, url);
  return found?.protocol === "https:" ? found.href : null;
}

function phaseOf(url, file, context, title) {
  for (const address of [url, file]) {
    const path = parse(address ?? "")?.pathname.toLowerCase() ?? "";
    if (/(?:^|\/)(?:pre[-_]event|baseline)(?:\/|$)/.test(path)) return "PRE";
    if (/(?:^|\/)post[-_]event(?:\/|$)/.test(path)) return "POST";
  }
  const word = String(context.phase ?? "").toUpperCase();
  if (word === "PRE" || word === "POST") return word;
  return String(title).toUpperCase().match(/\[(PRE|POST)\]/)?.[1] ?? "";
}

/** Everything the page and the upload form need to know about one image. */
export function describeImage(url, item, parent = {}) {
  const props = item.properties ?? {}, context = inherit(item, parent), file = imageFile(url, item, parent);
  const instruments = [props.instruments, context.instruments].find(filled), made = props.constellation || context.constellation || "", vehicle = props.vehicle_name || context.vehicle_name || "";
  const sensor = instruments ? [instruments].flat().join(", ") : made && vehicle ? `${titleCase(made)} ${vehicle}` : titleCase(made) || String(vehicle) || "Satellite Sensor";
  const named = [props.providers, item.providers, context.providers].find(filled)?.[0]?.name, host = parse(url)?.host ?? "";
  const provider = isVantor(url) ? "Vantor" : named || (host.includes("vantor") ? "Vantor" : host.includes("maxar") ? "Maxar" : isPlanet(url) ? "Planet Labs PBC" : host || "Unknown");
  const title = String(props.title || item.id || "");
  return {
    url, file, title, sensor, provider, preview: preview(url, item), id: String(item.id ?? ""), datetime: props.datetime ?? "",
    phase: phaseOf(url, file, context, title), cloud: props["eo:cloud_cover"], bbox: box(item.bbox), geometry: item.geometry ?? null,
    license: item.license || props.license || context.license || (isPlanet(url) || isVantor(url) ? "CC-BY-NC-4.0" : ""),
  };
}

/**
 * Loads the images of a catalog or of a search. Parts load side by side, but keep the order of the catalog.
 * most: how many images, and how many catalogs inside the catalog. more: there are more than that. closed: the next part needs a way of asking that a link can't do.
 */
export async function loadImages(url, getJson, progress = () => {}, most = MAX_IMAGES) {
  const failed = [], seen = new Set([url]);
  let more = false, closed = false, catalogs = 0, pages = 0, count = 0;
  const get = async address => { try { return await getJson(address); } catch (error) { failed.push({url: address, error: error.message}); return null; } };
  const describe = (address, item, context) => { try { return describeImage(address, item, context); } catch { failed.push({url: address, error: "This image has an unknown format."}); return null; } };
  const root = await get(url);
  if (!root) return {images: [], failed, more: false};
  if (root.type === "Feature") return {images: [describe(url, root)].filter(Boolean), failed, more: false};

  /** Images as they are ({image}), or as the address where they are ({url, context}). */
  const walk = async (address, doc, parent) => {
    if (!doc) return [];
    const context = inherit(doc, parent), isList = doc.type === "FeatureCollection";
    const inside = (isList ? listOf(doc.features) : []).map(feature => {
      const self = parse(listOf(feature?.links).find(l => l?.rel === "self")?.href, address)?.href;
      if (self && seen.has(self)) return null;
      if (self) seen.add(self);
      count++;
      return feature && {image: describe(self ?? address, feature, context)};
    }).filter(Boolean);
    if (isList) pages++;
    const parts = listOf(doc.links).map(link => {
      const next = ["item", "child", "collection", "next"].includes(link?.rel) && link.href ? parse(link.href, address)?.href : null;
      if (!next || seen.has(next) || isList && link.rel === "item") return [];
      if (link.rel === "next" && String(link.method || "GET").toUpperCase() !== "GET") { closed = true; return []; }
      if (link.rel === "next" ? pages >= most / 25 || count >= most : link.rel !== "item" && catalogs >= most) { more = true; return []; }
      seen.add(next);
      if (link.rel === "item") return [{url: next, context}];
      if (link.rel !== "next") catalogs++;
      return get(next).then(child => walk(next, child, context));
    });
    return [...inside, ...(await Promise.all(parts)).flat()];
  };
  const found = await walk(url, root, {}), wanted = found.slice(0, most);
  let done = 0;
  progress(0, wanted.length);
  const images = await Promise.all(wanted.map(async ({image, url: address, context}) => {
    if (!address) return image;
    const item = await get(address);
    progress(++done, wanted.length);
    return item && describe(address, item, context);
  }));
  return {images: images.filter(Boolean), failed, more: more || found.length > most, closed: closed && found.length <= most};
}

// ---------- Links to other tools ----------

const LICENSES = {"CC-BY-4.0": "CC-BY 4.0", "CC-BY 4.0": "CC-BY 4.0", "CC-BY-SA-4.0": "CC BY-SA 4.0", "CC BY-SA 4.0": "CC BY-SA 4.0", "CC-BY-NC-4.0": "CC BY-NC 4.0", "CC BY-NC 4.0": "CC BY-NC 4.0"};

export function uploadTitle(image) {
  return image.phase ? `[${image.phase}] ${image.title.replace(/^\[(?:PRE|POST)\]\s*/i, "")}` : image.title;
}

/** The upload form of OpenAerialMap with these fields filled in. Empty fields stay out. */
export const uploadAddress = fields => OAM_UPLOAD + "#" + Object.entries({...fields, license: LICENSES[fields.license]}).filter(([, v]) => v).map(([k, v]) => `${k}=${quote(v)}`).join("&");

export function uploadLink(image) {
  return uploadAddress({
    title: uploadTitle(image), source_url: image.file, provider: image.provider, platform: "Satellite", license: image.license, sensor: image.sensor,
    acquisition_start: image.datetime, acquisition_end: image.datetime, external_id: image.id, external_url: image.url,
  });
}

/** Links that show the images behind the map in Tasking Manager, iD and JOSM. null when HOT has no map service for them. ids: the answer of onMapService. */
export function mapLinks(images, ids = new Map()) {
  const planet = images.every(i => isPlanet(i.url)), vantor = images.every(i => isVantor(i.url));
  if (!images.length || !(planet || vantor)) return null;
  const base = planet ? "https://tiles.imagery.hotosm.org/raster/collections/planet-opendata" : "https://api.imagery.hotosm.org/raster/collections/vantor-opendata";
  const query = `ids=${images.map(i => quote(ids.get(i) ?? i.id)).join(",")}&assets=visual${vantor ? "&nodata=0" : ""}`;
  return {web: `${base}/tiles/WebMercatorQuad/{z}/{x}/{y}?${query}`, josm: `tms:${base}/tiles/WebMercatorQuad/{zoom}/{x}/{y}?${query}`};
}

/** The same two links for a map service that the person already has. */
export function ownMapLinks(template) {
  const text = template.trim(), url = parse(text), marks = [...text.matchAll(/\{([^{}]+)\}/g)].map(m => m[1]), times = name => marks.filter(m => m === name).length;
  if (url?.protocol !== "https:" || !url.host || url.username || url.password || /\s/.test(text)) throw new Error("The link must start with https:// and have no spaces.");
  if (times("x") !== 1 || times("y") !== 1 || times("z") + times("zoom") !== 1 || marks.length !== 3) throw new Error("The link needs {z}, {x} and {y}, each one time, and nothing else in braces.");
  return {web: text.replace("{zoom}", "{z}"), josm: "tms:" + text.replace("{z}", "{zoom}")};
}

/** The images that HOT's map service really has, each with its ID there. A new disaster takes some hours, and Planet's background tiles never come. */
export async function onMapService(images, getJson) {
  const ids = new Map();
  for (let i = 0; i < images.length; i += 40) {
    const part = images.slice(i, i + 40), planet = isPlanet(part[0].url);
    // Planet's merged mosaics have the name of the disaster in front of their ID there.
    const asked = part.flatMap(image => planet ? [image.id, `${parse(image.url).pathname.split("/")[3]}-${image.id}`] : [image.id]);
    const page = await getJson(`${OAM_SEARCH}?collections=${planet ? "planet-opendata" : "vantor-opendata"}&ids=${asked.map(quote).join(",")}&limit=${asked.length}`);
    for (const feature of page.features ?? []) {
      const image = part.find(p => p.id === feature.id) ?? part.find(p => listOf(feature.links).some(l => l?.rel === "derived_from" && l.href === p.url));
      if (image && !ids.has(image)) ids.set(image, feature.id);
    }
  }
  return ids;
}

// ---------- Is it on OpenAerialMap already? ----------

export function box(b) {
  if (!Array.isArray(b) || b.length < 4) return null;
  return b.length >= 6 ? [b[0], b[1], b[3], b[4]] : b.slice(0, 4);
}

const ringArea = ring => ring.reduce((sum, [x, y], i) => { const [a, b] = ring[(i + 1) % ring.length]; return sum + x * b - a * y; }, 0) / 2;

/** Cuts a ring at the four sides of a box, one side after the other. */
function clip(ring, [west, south, east, north]) {
  for (const [axis, limit, sign] of [[0, west, 1], [0, east, -1], [1, south, 1], [1, north, -1]]) {
    const inside = p => (p[axis] - limit) * sign >= 0, out = [];
    ring.forEach((p, i) => {
      const q = ring[(i + 1) % ring.length];
      if (inside(p)) out.push(p);
      if (inside(p) !== inside(q)) { const t = (limit - p[axis]) / (q[axis] - p[axis]); out.push([p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])]); }
    });
    ring = out;
  }
  return ring;
}

/** How much a shape and a box have in common: 0 is nothing, 1 is the same area. */
export function overlap(geometry, other) {
  if (!geometry || !other) return 0;
  const polygons = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.type === "MultiPolygon" ? geometry.coordinates : [];
  let area = 0, both = 0;
  for (const rings of polygons) rings.forEach((ring, i) => {
    const sign = i ? -1 : 1;
    area += sign * Math.abs(ringArea(ring));
    both += sign * Math.abs(ringArea(clip(ring, other)));
  });
  const union = area + (other[2] - other[0]) * (other[3] - other[1]) - both;
  return union > 0 ? both / union : 0;
}

/** The day in UTC, as 2026-12-16. */
export function day(value) {
  const text = String(value ?? "").trim();
  const date = new Date(/T\d.*(Z|[+-]\d\d:?\d\d)$/i.test(text) || !text.includes("T") ? text : text + "Z");
  return text && !isNaN(date) ? date.toISOString().slice(0, 10) : null;
}

export const oamLink = item => `https://api.imagery.hotosm.org/map/?href=${HOT_STAC}/collections/${item.collection || "openaerialmap"}/items/${item.id}`;

/**
 * Looks for the image on OpenAerialMap: the same ID or source, or more than 70% of the same area on the same day.
 * state: "found" | "maybe" (the day is unknown) | "otherday" | "none" | "partial" | "failed"
 */
export async function findOnOam(image, getJson) {
  if (!image.bbox) return {state: "failed", text: "This image has no position, so it can't be checked."};
  const [w, s, e, n] = image.bbox;
  const shape = image.geometry ?? {type: "Polygon", coordinates: [[[w, s], [e, s], [e, n], [w, n], [w, s]]]};
  const taken = day(image.datetime);
  let url = `${OAM_SEARCH}?collections=${Object.keys(OAM_COLLECTIONS).join(",")}&bbox=${image.bbox.join(",")}&limit=100`, other = null, more = false;
  try {
    for (let page = 1; url; page++) {
      const data = await getJson(url);
      if (!Array.isArray(data.features)) throw new Error("OpenAerialMap gave an answer that this page doesn't understand.");
      // Planet's merged mosaics get another ID there, but they keep the link to their source.
      const exact = data.features.find(item => image.id && [item.properties?.["oam:external_id"], item.id].includes(image.id) || listOf(item.links).some(l => l?.rel === "derived_from" && l.href === image.url));
      if (exact) {
        const from = OAM_COLLECTIONS[exact.collection];
        return {state: "found", text: from ? `OpenAerialMap takes this image from ${from} by itself. You don’t need to upload it.` : "The same image ID is on OpenAerialMap.", link: oamLink(exact)};
      }
      for (const item of data.features) {
        const props = item.properties ?? {};
        const same = overlap(shape, box(item.bbox));
        if (same <= 0.7) continue;
        const from = day(props.start_datetime ?? props.datetime) ?? day(props.end_datetime), to = day(props.end_datetime ?? props.datetime) ?? from;
        const percent = Math.trunc(same * 100);
        if (!from || !taken) return {state: "maybe", text: `An image with ${percent}% of the same area is there, but its date is unknown.`, link: oamLink(item)};
        if (from <= taken && taken <= to) return {state: "found", text: `An image of the same day with ${percent}% of the same area is there.`, link: oamLink(item)};
        if (!other || same > other.same) other = {same, text: `The same area on another day: ${from === to ? from : `${from} to ${to}`}.`, link: oamLink(item)};
      }
      const next = data.links?.find(l => l?.rel === "next")?.href;
      url = next ? new URL(next, url).href : null;
      if (url && !url.startsWith(OAM_SEARCH + "?")) throw new Error("OpenAerialMap pointed to an unknown address.");
      if (url && page === 10) { more = true; url = null; }
    }
  } catch (error) {
    return {state: "failed", text: error.message};
  }
  if (more) return {state: "partial", text: "There are too many images in this area to check them all."};
  if (other) return {state: "otherday", text: other.text, link: other.link};
  return {state: "none", text: "Uploads that are not published yet can't be found."};
}

// ---------- Small texts ----------

export function countText(total, before, after) {
  const known = [[before, "before"], [after, "after"]].filter(([n]) => n).map(([n, word]) => `${n} ${word}`);
  if (known.length && before + after < total) known.push(`${total - before - after} not labelled`);
  return `${total} image${total === 1 ? "" : "s"}` + (known.length ? `: ${known.join(", ")}` : "");
}

/** A table for Excel. A text that starts like a formula gets a ' in front, so Excel doesn't run it. */
export function csv(rows) {
  const cell = v => { const t = String(v ?? ""); return `"${(/^[=+@\-\t\r]/.test(t) ? "'" + t : t).replaceAll('"', '""')}"`; };
  return "\ufeff" + rows.map(row => row.map(cell).join(",")).join("\r\n");
}

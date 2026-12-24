// The screen. All rules are in find.js.
import * as find from "./find.js";

const $ = id => document.getElementById(id);
const PAGE = 12, STREAMLIT = "https://stac-browser-wrapper.streamlit.app/";
const PHASES = {PRE: "before the disaster", POST: "after the disaster"};
const STATES = {found: "Already on OpenAerialMap", maybe: "Maybe on OpenAerialMap", otherday: "Not found for this day", none: "Not found on OpenAerialMap", partial: "Not fully checked", failed: "Could not check"};
const slow = navigator.connection?.saveData || /2g|3g/.test(navigator.connection?.effectiveType ?? "");

let images = [], results = new Map(), shown = PAGE, phase = "", area = null, pictures = !slow, map = null, saved = null, run = 0, eventName = "";

/** Makes an element. Text from catalogs is always put in as text, never as HTML. */
function h(tag, props = {}, ...children) {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) key.startsWith("aria-") || key === "for" ? element.setAttribute(key, value) : element[key] = value;
  element.append(...children.flat().filter(child => child != null && child !== false));
  return element;
}
const away = (text, href, className = "") => h("a", {href, className, target: "_blank", rel: "noopener"}, text, h("span", {className: "hidden-text"}, " (new tab)"));

// ---------- Loading ----------

let free = 10;
const queue = [];
/** At most 10 requests at a time, so a weak connection isn't flooded. */
async function getJson(url) {
  if (free) free--; else await new Promise(next => queue.push(next));
  try {
    for (let attempt = 1; ; attempt++) {
      try {
        const answer = await fetch(url, {signal: AbortSignal.timeout(20000), credentials: "omit"});
        if (answer.status >= 500 || answer.status === 429) throw new Error(`The server answered with error ${answer.status}.`);
        if (!answer.ok) return Promise.reject(new Error(`The server answered with error ${answer.status}.`));
        const copy = answer.headers.get("x-saved");
        if (copy && (!saved || copy < saved)) saved = copy;
        return await answer.json();
      } catch (error) {
        if (error instanceof SyntaxError) throw new Error("This is not a STAC catalog.");
        if (attempt === 2) throw error.message.startsWith("The server") ? error : new Error("No connection, or this site doesn’t allow access from other pages.");
        await new Promise(next => setTimeout(next, 1500));
      }
    }
  } finally {
    const next = queue.shift();
    next ? next() : free++;
  }
}

/** Shows each provider as soon as it answers. One that hangs must not hold back the other. */
async function loadEvents() {
  const sources = {Planet: [find.PLANET_ROOT, find.planetEvents], Vantor: [find.VANTOR_ROOT, find.vantorEvents]}, lists = {};
  const draw = () => {
    const names = Object.keys(sources), waiting = names.filter(n => !lists[n]), missing = names.filter(n => lists[n] && !lists[n].length);
    const events = find.eventList(lists), select = $("event"), wanted = select.value || wantedEvent();
    select.replaceChildren(h("option", {value: ""}, events.length ? "Choose a disaster" : waiting.length ? "Loading the list" : "No list available"), ...events.map(e => h("option", {value: e.url}, e.label)));
    select.disabled = !events.length;
    if (events.some(e => e.url === wanted)) { select.value = wanted; eventName = select.selectedOptions[0].text; }
    $("event-problem").replaceChildren(...[
      waiting.length && events.length && h("p", {className: "soft"}, `Still loading the list of ${waiting.join(" and ")}.`),
      missing.length && h("p", {className: "problem"}, `The list of ${missing.join(" and ")} did not load.`), missing.length && !waiting.length && h("button", {type: "button", onclick: loadEvents}, "Try again"),
    ].filter(Boolean));
  };
  draw();
  await Promise.all(Object.entries(sources).map(async ([name, [url, read]]) => {
    try { lists[name] = read(await getJson(url)); } catch { lists[name] = []; }
    draw();
  }));
}

const wantedEvent = () => { const url = new URLSearchParams(location.hash.slice(1)).get("event"); return url ? find.catalogUrl(url) : null; };

async function openEvent() {
  const url = wantedEvent(), mine = ++run;
  images = []; results = new Map(); shown = PAGE; phase = ""; area = null; saved = null; linksFor = "";
  $("results").hidden = true;
  $("status").replaceChildren();
  $("event").value = [...$("event").options].some(o => o.value === url) ? url : "";
  if (!url) return;
  eventName = $("event").value ? $("event").selectedOptions[0].text : url;
  const bar = h("progress", {"aria-label": "Loading images"}), text = h("span", {}, "Loading the images");
  $("status").replaceChildren(text, bar);
  const loaded = await find.loadImages(url, getJson, (done, total) => {
    if (mine !== run || !total) return;
    bar.max = total; bar.value = done;
    // Screen readers read each change of the text, so only the bar moves.
    if (!done) text.textContent = `Loading ${total} image${total === 1 ? "" : "s"}`;
  });
  if (mine !== run) return;
  images = loaded.images.filter(i => i.file).sort((a, b) => (a.datetime < b.datetime) - (a.datetime > b.datetime));
  $("status").replaceChildren();
  if (!images.length) {
    const why = loaded.images.length ? "None of these results has an image file that OpenAerialMap can use." : loaded.failed.length ? `This did not load. ${loaded.failed[0].error}` : "There are no images at this link.";
    $("status").append(h("p", {className: "problem"}, why), h("div", {className: "row"}, h("button", {type: "button", onclick: openEvent}, "Try again"), away("Open it in the Streamlit version", STREAMLIT, "button")));
    return;
  }
  const notes = [], without = loaded.images.length - images.length;
  if (saved) notes.push(h("p", {className: "problem"}, `The connection failed. You see the copy that this device saved on ${new Date(saved).toLocaleString("en-GB", {dateStyle: "medium", timeStyle: "short"})}.`));
  if (loaded.failed.length) notes.push(h("p", {className: "problem"}, `${loaded.failed.length} part${loaded.failed.length === 1 ? "" : "s"} of the catalog did not load, so images may be missing. `, h("button", {type: "button", onclick: openEvent}, "Try again")));
  if (loaded.more) notes.push(h("p", {}, `This event has more than ${find.MAX_IMAGES} images. Only the first ${find.MAX_IMAGES} are here.`));
  if (without) notes.push(h("p", {}, `${without} more ${without === 1 ? "has" : "have"} no usable image file.`));
  $("notes").replaceChildren(...notes);
  controls();
  $("results").hidden = false;
  $("map").hidden = true;
  show();
  $("count").focus({preventScroll: true});
}

// ---------- Results ----------

const touches = (b, a) => !a || !b || !(b[2] < a[0] || b[0] > a[2] || b[3] < a[1] || b[1] > a[3]);
const chosen = () => images.filter(i => (!phase || i.phase === phase) && touches(i.bbox, area));

function controls() {
  const count = p => images.filter(i => i.phase === p).length, parts = [];
  if (count("PRE") && count("POST")) parts.push(h("fieldset", {}, h("legend", {}, "Taken"), [["", "All", images.length], ["PRE", "Before", count("PRE")], ["POST", "After", count("POST")]].map(([value, text, n]) =>
    h("label", {className: "choice"}, h("input", {type: "radio", name: "phase", value, checked: value === phase, onchange() { phase = value; shown = PAGE; show(); }}), `${text} (${n})`))));
  parts.push(h("label", {className: "choice"}, h("input", {type: "checkbox", checked: pictures, onchange() { pictures = this.checked; show(); }}), "Show pictures"));
  const inView = h("input", {type: "checkbox", onchange() { followMap(this.checked); }}), only = h("label", {className: "choice", hidden: true}, inView, "Only images in this part of the map");
  parts.push(h("button", {type: "button", "aria-expanded": "false", async onclick() {
    const open = $("map").hidden;
    $("map").hidden = !open; only.hidden = !open;
    this.setAttribute("aria-expanded", open); this.textContent = open ? "Hide the map" : "Show on a map";
    if (open) await drawMap(); else if (inView.checked) { inView.checked = false; followMap(false); }
  }}, "Show on a map"), only);
  $("controls").replaceChildren(...parts);
}

function show() {
  const list = chosen(), part = list.slice(0, shown), count = p => list.filter(i => i.phase === p).length;
  $("count").textContent = find.countText(list.length, count("PRE"), count("POST"));
  $("images").replaceChildren(...part.map(card));
  const left = list.length - part.length;
  $("more").replaceChildren(...[
    left > 0 && h("button", {type: "button", onclick() { const first = shown; shown += PAGE; show(); $("images").children[first]?.querySelector("a")?.focus(); }}, `Show ${Math.min(PAGE, left)} more of ${left}`),
    list.length > 0 && h("button", {type: "button", onclick: saveList}, "Download this list (CSV)"),
  ].filter(Boolean));
  drawLinks(list);
  check(part);
  paintMap();
}

const niceDay = value => { const d = find.day(value); return d ? `${+d.slice(8)} ${find.MONTHS[+d.slice(5, 7) - 1]} ${d.slice(0, 4)}` : "Date unknown"; };

function card(image) {
  const taken = niceDay(image.datetime), id = `image-${images.indexOf(image)}`;
  const picture = h("div", {className: "picture"}, image.preview ? pictures ? h("img", {src: image.preview, loading: "lazy", decoding: "async", alt: `Preview of the ${image.provider} image from ${taken}`, onerror() { this.replaceWith("The picture did not load"); }}) : "Picture is off" : "No picture available");
  const facts = [image.provider, image.sensor, typeof image.cloud === "number" && `${Math.round(image.cloud)}% cloud`, image.license || "License not stated"].filter(Boolean).join(", ");
  return h("li", {id}, picture, h("div", {className: "facts"},
    h("h3", {}, taken), PHASES[image.phase] && h("p", {}, `Taken ${PHASES[image.phase]}`), h("p", {className: "soft"}, facts), h("div", {className: "state"}, state(image)),
    away("Open upload form", find.uploadLink(image), "button main"),
    h("details", {}, h("summary", {}, "Details"), h("dl", {}, [["Title", find.uploadTitle(image)], ["Time", image.datetime ? `${image.datetime.slice(0, 16).replace("T", " ")} UTC` : "Unknown"], ["ID", image.id], ["Image file", image.file], ["Source", image.url]]
      .flatMap(([term, value]) => [h("dt", {}, term), h("dd", {}, value.startsWith("https://") ? away(value, value) : value)])))));
}

function state(image) {
  const result = results.get(image.url);
  if (!result) return h("p", {}, "Checking OpenAerialMap");
  return [h("p", {}, h("strong", {}, STATES[result.state])), result.state !== "none" && h("p", {className: "soft"}, result.text), result.link && h("p", {}, away("See it there", result.link)),
    result.state === "failed" && image.bbox && h("button", {type: "button", onclick() { results.delete(image.url); repaint(image); check([image]); }}, "Check again")];
}

const repaint = image => $(`image-${images.indexOf(image)}`)?.querySelector(".state").replaceChildren(...[state(image)].flat().filter(Boolean));

// Holds the images, not their addresses: an event that is opened again has new images, and they need their own answer.
const checking = new Set();
/** Looks for the images on OpenAerialMap without a click. */
function check(list) {
  for (const image of list) {
    if (results.has(image.url) || checking.has(image)) continue;
    checking.add(image);
    find.findOnOam(image, getJson).then(result => { checking.delete(image); if (images.includes(image)) { results.set(image.url, result); repaint(image); } });
  }
}

function saveList() {
  const rows = [["Title", "Time (UTC)", "Taken", "Provider", "Sensor", "Cloud %", "License", "ID", "Image file", "Source", "OpenAerialMap", "OpenAerialMap link"],
    ...chosen().map(i => { const r = results.get(i.url); return [find.uploadTitle(i), i.datetime, {PRE: "Before", POST: "After"}[i.phase], i.provider, i.sensor, i.cloud, i.license, i.id, i.file, i.url, r ? STATES[r.state] : "Not checked", r?.link]; })];
  const link = h("a", {href: URL.createObjectURL(new Blob([find.csv(rows)], {type: "text/csv"})), download: `${eventName.replace(/[^\p{L}\p{N}]+/gu, "_").slice(0, 60)}.csv`});
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}

// ---------- Links for mapping tools ----------

let linksFor = "";
async function drawLinks(list) {
  const key = list.map(i => i.url).join(), place = $("map-links");
  if (key === linksFor) return;
  linksFor = key;
  if (!find.mapLinks(list)) { place.replaceChildren(h("p", {}, list.length ? "HOT’s map service doesn’t have images from this source." : "No images chosen.")); return; }
  let usable = list, note = null;
  if (find.isPlanet(list[0].url)) {
    place.replaceChildren(h("p", {}, "Checking which images HOT’s map service has"));
    try {
      usable = await find.onMapService(list, getJson);
      if (usable.length < list.length) note = usable.length ? `HOT’s map service has ${usable.length} of these ${list.length} images. The links show only those.` : "HOT’s map service doesn’t have these images yet, so there is no link to copy.";
    } catch { note = "Could not check which images HOT’s map service has. The map may have gaps."; }
    if (key !== linksFor) return;
  }
  const links = find.mapLinks(usable);
  place.replaceChildren(...[note && h("p", {}, note), links && links.web.length > find.LONG_LINK && h("p", {}, "These links are very long, and some tools may not accept them. Choose only Before or After, or a part of the map, for shorter links."),
    links && copyField("Tasking Manager and iD", links.web), links && copyField("JOSM (Imagery preferences, + TMS)", links.josm)].filter(Boolean));
}

function copyField(name, value) {
  const id = `copy-${name.length}`, input = h("input", {type: "text", id, readOnly: true, value, onfocus() { this.select(); }});
  return h("div", {className: "copy"}, h("label", {for: id}, name), h("div", {className: "row"}, input, h("button", {type: "button", "aria-label": `Copy the link for ${name}`, async onclick() {
    try { await navigator.clipboard.writeText(value); this.textContent = "Copied"; } catch { input.focus(); this.textContent = "Press Ctrl+C"; }
    setTimeout(() => { this.textContent = "Copy"; }, 2500);
  }}, "Copy")));
}

// ---------- Map ----------

let layer = null, following = false;
async function drawMap() {
  if (!map) {
    try { await load("link", {rel: "stylesheet", href: "web/leaflet/leaflet.css"}); await load("script", {src: "web/leaflet/leaflet.js"}); }
    catch { $("map").textContent = "The map did not load. Hide it and show it again to retry."; return; }
    $("map").textContent = "";
    map = L.map("map");
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'}).addTo(map);
    map.on("moveend", () => { if (following) limitToMap(); });
  }
  map.invalidateSize();
  paintMap();
  const boxes = images.filter(i => i.bbox).map(i => [[i.bbox[1], i.bbox[0]], [i.bbox[3], i.bbox[2]]]);
  if (boxes.length) map.fitBounds(L.latLngBounds(boxes), {animate: false});
}

function paintMap() {
  if (!map || $("map").hidden) return;
  layer?.remove();
  const color = getComputedStyle(document.querySelector(".main") ?? document.body).backgroundColor;
  layer = L.featureGroup(images.filter(i => i.bbox && (!phase || i.phase === phase)).map(i => {
    const [w, s, e, n] = i.bbox, shape = i.geometry ? L.geoJSON(i.geometry, {style: {color, weight: 2, fillOpacity: 0.08}}) : L.rectangle([[s, w], [n, e]], {color, weight: 2, fillOpacity: 0.08});
    return shape.bindTooltip(h("span", {}, `${niceDay(i.datetime)}, ${i.provider}`), {sticky: true}).on("click", () => toCard(i));
  })).addTo(map);
}

function toCard(image) {
  const place = chosen().indexOf(image);
  if (place < 0) return;
  if (place >= shown) { shown = Math.ceil((place + 1) / PAGE) * PAGE; show(); }
  document.querySelector(".chosen")?.classList.remove("chosen");
  const item = $(`image-${images.indexOf(image)}`);
  item.classList.add("chosen");
  item.scrollIntoView({block: "start"});
  item.querySelector("a").focus({preventScroll: true});
}

function limitToMap() { const b = map.getBounds(); area = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()]; shown = PAGE; show(); }
function followMap(on) { following = on && !!map; if (following) limitToMap(); else { area = null; show(); } }

const load = (tag, props) => new Promise((done, fail) => document.head.append(h(tag, {...props, onload: done, onerror() { this.remove(); fail(); }})));

// ---------- Start ----------

$("event").onchange = event => { location.hash = event.target.value ? "event=" + encodeURIComponent(event.target.value) : ""; };
$("paste").onsubmit = event => {
  event.preventDefault();
  const url = find.catalogUrl($("link").value);
  $("link-problem").textContent = url ? "" : "This link doesn’t work here. It must start with https://.";
  if (!url) return;
  const hash = "#event=" + encodeURIComponent(url);
  if (location.hash === hash) openEvent(); else location.hash = hash;
};
addEventListener("hashchange", () => { following = false; openEvent(); });
navigator.serviceWorker?.register("sw.js").catch(() => {});
loadEvents();
openEvent();

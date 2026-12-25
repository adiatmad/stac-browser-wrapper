// The page: which screen is open, the list of disasters, and the images. All rules are in find.js.
import * as find from "./find.js";
import {$, away, copyField, fold, getJson, h, saved} from "./ui.js";

const PAGE = 12, TITLE = document.title;
const PHASES = {PRE: "before the disaster", POST: "after the disaster"};
const STATES = {found: "Already on OpenAerialMap", maybe: "Maybe on OpenAerialMap", otherday: "Not found for this day", none: "Not found on OpenAerialMap", partial: "Not fully checked", failed: "Could not check"};
const slow = navigator.connection?.saveData || /2g|3g/.test(navigator.connection?.effectiveType ?? "");

let images = [], results = new Map(), shown = PAGE, phase = "", area = null, pictures = !slow, map = null, run = 0, eventName = "", most = find.MAX_IMAGES, documents = new Map(), tools = null;
/** Two images of one search can have the same address, so the ID counts too. */
const key = image => `${image.url} ${image.id}`;

// ---------- Which screen ----------

const params = () => new URLSearchParams(location.hash.slice(1));
const wantedEvent = () => { const url = params().get("event"); return url ? find.catalogUrl(url) : null; };

/** Shows the screen that the address asks for. */
async function route(moved = true) {
  const url = wantedEvent(), asked = params().get("tool"), tool = url ? find.isPlanet(url) || find.isVantor(url) ? "" : "catalog" : ["catalog", "s3", "file"].includes(asked) ? asked : "";
  for (const link of document.querySelectorAll("nav a")) {
    const here = link.dataset.tool === tool;
    here ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current");
    // The way back opens the same disaster or folder again.
    if (here) link.href = location.hash || "#";
  }
  $("disasters").hidden = !!tool;
  $("tool").hidden = !tool;
  if (tool) {
    try { tools ??= await import("./tools.js"); }
    catch { $("tool").replaceChildren(h("p", {className: "problem"}, "This part did not load. Check your connection."), h("button", {type: "button", onclick: () => location.reload()}, "Try again")); return; }
    const screen = tools.screen(tool, params());
    if (screen.parentNode !== $("tool")) { $("tool").replaceChildren(screen); if (moved) screen.querySelector("h2").focus(); }
    document.title = `${screen.querySelector("h2").textContent} | ${TITLE}`;
  } else document.title = TITLE;
  openEvent();
}

// ---------- Loading ----------

$("follow-link").append(copyField("Link of the alert", new URL("feed/disasters.xml", document.baseURI).href));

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

/** Parts that did load are kept, so "Try again" and "Load more" only ask for the rest. */
async function getKept(url) {
  if (!documents.has(url)) documents.set(url, await getJson(url));
  return documents.get(url);
}

/** again: the same images, for example with more of them. */
async function openEvent(again = false) {
  const url = wantedEvent(), search = params().get("search"), address = search?.startsWith("https://") ? search : url, mine = ++run;
  images = []; linksFor = "";
  if (!again) { results = new Map(); shown = PAGE; phase = ""; area = null; saved.since = null; most = find.MAX_IMAGES; documents = new Map(); }
  $("results").hidden = true;
  $("status").replaceChildren();
  $("event").value = [...$("event").options].some(o => o.value === url) ? url : "";
  if (!url) return;
  if (find.isRoot(url)) { $("status").replaceChildren(h("p", {}, "This link has all disasters. Choose one from the list.")); return; }
  eventName = $("event").value ? $("event").selectedOptions[0].text : new URL(url).pathname.split("/").filter(p => p && !/^(catalog|collection|item)\.json$/.test(p)).pop() ?? new URL(url).host;
  const bar = h("progress", {"aria-label": "Loading images"}), text = h("span", {}, "Loading the images");
  $("status").replaceChildren(text, bar);
  if (!$("tool").hidden && !again) {
    // A catalog with a search is usually far too big to open completely.
    const doc = await getKept(url).catch(() => null);
    if (mine !== run) return;
    if (tools.showFilters(url, doc, search) && !search && !params().has("all")) { $("status").replaceChildren(); return; }
  }
  const loaded = await find.loadImages(address, getKept, (done, total) => {
    if (mine !== run || !total) return;
    bar.max = total; bar.value = done;
    // Screen readers read each change of the text, so only the bar moves.
    if (!done) text.textContent = `Loading ${total} image${total === 1 ? "" : "s"}`;
  }, most);
  if (mine !== run) return;
  images = loaded.images.filter(i => i.file).sort((a, b) => (a.datetime < b.datetime) - (a.datetime > b.datetime));
  $("status").replaceChildren();
  const retry = () => h("button", {type: "button", onclick: () => openEvent(true)}, "Try again");
  const failures = loaded.failed.length > 0 && fold("Which parts?", h("ul", {}, loaded.failed.map(f => h("li", {}, away(f.url, f.url), h("p", {className: "soft"}, f.error)))));
  if (!images.length) {
    const why = loaded.images.length ? "None of these results has an image file that OpenAerialMap can use." : loaded.failed.length ? `This did not load. ${loaded.failed[0].error}` : search ? "No images found. Try a larger area or more days." : "There are no images at this link.";
    $("status").append(h("p", {className: "problem"}, why), h("div", {className: "row"}, loaded.failed.length > 0 && retry(), loaded.more && moreButton()));
    return;
  }
  const notes = [], without = loaded.images.length - images.length;
  if (saved.since) notes.push(h("p", {className: "problem"}, `The connection failed. You see the copy that this device saved on ${new Date(saved.since).toLocaleString("en-GB", {dateStyle: "medium", timeStyle: "short"})}.`));
  if (loaded.failed.length) notes.push(h("p", {className: "problem"}, `${loaded.failed.length} part${loaded.failed.length === 1 ? "" : "s"} of the catalog did not load, so images may be missing. `, retry()), failures);
  if (loaded.closed) notes.push(h("p", {}, "There are more images, but this catalog doesn’t let a web page open its next part. Search a smaller area or fewer days."));
  else if (loaded.more) notes.push(h("p", {}, `There are more images. These are the first ${loaded.images.length}. `, moreButton()));
  if (without) notes.push(h("p", {}, `${without} more ${without === 1 ? "has" : "have"} no usable image file.`));
  $("notes").replaceChildren(...notes);
  $("sources").replaceChildren(fold(`Source pages (${loaded.images.length})`, h("p", {}, "For developers: the record of each image, also of those without a usable file."), h("ol", {}, loaded.images.map(i => h("li", {}, away(i.url, i.url))))));
  controls();
  $("results").hidden = false;
  $("map").hidden = true;
  show();
  $("count").focus({preventScroll: true});
  // Below a form the images would start out of sight.
  if (!$("tool").hidden) $("results").scrollIntoView();
}
const moreButton = () => h("button", {type: "button", onclick() { most += find.MAX_IMAGES; openEvent(true); }}, "Load more");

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
    away("Open upload form", find.uploadLink(image), uploadStyle(image)),
    h("details", {}, h("summary", {}, "Details"), h("dl", {}, [["Title", find.uploadTitle(image)], ["Time", image.datetime ? `${image.datetime.slice(0, 16).replace("T", " ")} UTC` : "Unknown"], ["ID", image.id], ["Image file", image.file], ["Source", image.url]]
      .flatMap(([term, value]) => [h("dt", {}, term), h("dd", {}, value.startsWith("https://") ? away(value, value) : value)])))));
}

function state(image) {
  const result = results.get(key(image));
  if (!result) return h("p", {}, "Checking OpenAerialMap");
  return [h("p", {}, h("strong", {}, STATES[result.state])), result.state !== "none" && h("p", {className: "soft"}, result.text), result.link && h("p", {}, away("See it there", result.link)),
    result.state === "failed" && image.bbox && h("button", {type: "button", onclick() { results.delete(key(image)); repaint(image); check([image]); }}, "Check again")];
}

// Not the main button when there is nothing left to upload.
const uploadStyle = image => results.get(key(image))?.state === "found" ? "button upload" : "button upload main";
function repaint(image) {
  const item = $(`image-${images.indexOf(image)}`);
  if (!item) return;
  item.querySelector(".state").replaceChildren(...[state(image)].flat().filter(Boolean));
  item.querySelector(".upload").className = uploadStyle(image);
}

// Holds the images, not their addresses: an event that is opened again has new images, and they need their own answer.
const checking = new Set();
/** Looks for the images on OpenAerialMap without a click. */
function check(list) {
  for (const image of list) {
    if (results.has(key(image)) || checking.has(image)) continue;
    checking.add(image);
    find.findOnOam(image, getJson).then(result => { checking.delete(image); if (images.includes(image)) { results.set(key(image), result); repaint(image); } });
  }
}

function saveList() {
  const rows = [["Title", "Time (UTC)", "Taken", "Provider", "Sensor", "Cloud %", "License", "ID", "Image file", "Source", "OpenAerialMap", "OpenAerialMap link"],
    ...chosen().map(i => { const r = results.get(key(i)); return [find.uploadTitle(i), i.datetime, {PRE: "Before", POST: "After"}[i.phase], i.provider, i.sensor, i.cloud, i.license, i.id, i.file, i.url, r ? STATES[r.state] : "Not checked", r?.link]; })];
  const link = h("a", {href: URL.createObjectURL(new Blob([find.csv(rows)], {type: "text/csv"})), download: `${eventName.replace(/[^\p{L}\p{N}]+/gu, "_").slice(0, 60)}.csv`});
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}

// ---------- Links for mapping tools ----------

let linksFor = "";
async function drawLinks(list) {
  const wanted = list.map(key).join() || "none", place = $("map-links");
  if (wanted === linksFor) return;
  linksFor = wanted;
  const hot = !list.length || !!find.mapLinks(list);
  $("own-map").open = !hot;
  if (!list.length || !hot) { place.replaceChildren(h("p", {}, list.length ? "HOT’s map service doesn’t have images from this source. If another map service shows them, use its link." : "No images chosen.")); return; }
  const planet = find.isPlanet(list[0].url), note = h("p", {}, "Checking which images HOT’s map service has");
  const draw = (usable, ids) => {
    const links = find.mapLinks(usable, ids), missing = list.filter(i => !usable.includes(i)), names = some => h("ol", {}, some.map(i => h("li", {}, i.id)));
    place.replaceChildren(...[note, links && links.web.length >= find.LONG_LINK && h("p", {}, "These links are very long, and some tools may not accept them. Choose only Before or After, or a part of the map, for shorter links."),
      links && editorLinks(links), usable.length && fold(`Images in these links (${usable.length})`, h("p", {}, "Where images overlap, the first one is on top."), names(usable)), missing.length && fold(`Images that HOT doesn’t have (${missing.length})`, names(missing))].flat().filter(Boolean));
  };
  // Vantor's link is there at once and only gets a note: it also works while HOT still misses some images.
  if (planet) place.replaceChildren(note); else draw(list);
  let usable = list, ids, text = "";
  try {
    ids = await find.onMapService(list, getJson);
    const there = list.filter(i => ids.has(i)), some = there.length > 0 && there.length < list.length;
    if (planet) {
      usable = there;
      text = some ? `HOT’s map service has ${there.length} of these ${list.length} images. The links show only those.` : there.length ? "" : "HOT’s map service doesn’t have these images yet, so there is no link to copy.";
    } else text = some ? `HOT’s map service has only ${there.length} of these ${list.length} images now. The others stay empty on the map until HOT adds them, which can take some hours.` : there.length ? "" : "HOT’s map service doesn’t have these images yet. The map stays empty until HOT adds them, which can take some hours.";
  } catch { text = "Could not check which images HOT’s map service has. The map may have gaps."; }
  if (wanted !== linksFor) return;
  note.textContent = text;
  note.hidden = !text;
  if (planet) draw(usable, ids);
}

const editorLinks = links => [copyField("Tasking Manager and iD", links.web), copyField("JOSM (Imagery preferences, + TMS)", links.josm)];

$("own-map-form").onsubmit = event => {
  event.preventDefault();
  $("own-map-problem").textContent = "";
  $("own-map-links").replaceChildren();
  try { $("own-map-links").append(...editorLinks(find.ownMapLinks($("own-map-link").value))); } catch (error) { $("own-map-problem").textContent = error.message; }
};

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
addEventListener("hashchange", () => { following = false; route(); });
navigator.serviceWorker?.register("sw.js").catch(() => {});
loadEvents();
route(false);

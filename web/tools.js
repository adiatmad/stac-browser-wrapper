// The screens for other catalogs, public S3 folders and files on the person's computer. Loads only when someone opens one.
import * as catalogs from "./catalogs.js";
import * as folder from "./folder.js";
import * as raster from "./raster.js";
import {away, copyField, field, fill, fold, getJson, getText, h, sizeText} from "./ui.js";

const PAGE = 20;
const input = (props = {}) => h("input", {type: "text", autocomplete: "off", spellcheck: false, ...props});
const title = text => h("h2", {tabIndex: -1, className: "first"}, text);
const problem = () => h("p", {className: "problem", role: "alert"});
const go = parts => { const hash = "#" + new URLSearchParams(parts); if (location.hash === hash) dispatchEvent(new HashChangeEvent("hashchange")); else location.hash = hash; };
const makers = {catalog: catalogScreen, s3: folderScreen, file: fileScreen}, made = {};

/** The screen of a tool. It is made one time, so what the person typed stays there. */
export function screen(name, params) {
  made[name] ??= makers[name]();
  made[name].open?.(params);
  return made[name].element;
}

// ---------- Other catalogs ----------

let filterPlace = null, linkField = null, publicList = null;

function catalogScreen() {
  const wrong = problem();
  linkField = input({inputMode: "url", placeholder: "https://example.org/catalog.json", required: true});
  filterPlace = h("div");
  const form = h("form", {onsubmit(event) {
    event.preventDefault();
    const ok = /^https:\/\/|^[^:/\s]+\.[^:/\s]+\//.test(linkField.value.trim());
    wrong.textContent = ok ? "" : "This link doesn’t work here. It must start with https://.";
    if (ok) go({event: linkField.value.trim()});
  }}, field("Link to a STAC catalog, collection or image", linkField, "A link from STAC Browser works too."), wrong, h("button", {className: "main"}, "Open"));
  return {element: h("div", {}, title("Open another catalog"), h("p", {}, "For satellite images that are not from Planet or Vantor."), publicList = directory(), form, filterPlace),
    open(params) {
      const url = params.get("event");
      if (url) { linkField.value = url; publicList.open = false; } else filterPlace.replaceChildren();
    }};
}

function directory() {
  const place = h("div", {role: "status"}), words = input({type: "search"});
  let list = null, shown = PAGE;
  const draw = () => {
    const found = catalogs.matching(list, words.value);
    results.replaceChildren(h("p", {className: "soft"}, `${found.length} catalog${found.length === 1 ? "" : "s"}`), h("ul", {className: "rows"}, found.slice(0, shown).map(c => h("li", {},
      h("div", {}, h("strong", {}, c.title), h("p", {}, c.summary || "No description."), h("p", {className: "soft"}, [c.searchable ? "Has a search" : "Fixed list", c.updated && `entry updated ${c.updated.slice(0, 10)}`].filter(Boolean).join(", "))),
      h("button", {type: "button", "aria-label": `Open ${c.title}`, onclick: () => go({event: c.url})}, "Open")))),
      found.length > shown ? h("button", {type: "button", onclick() { shown += PAGE; draw(); }}, "Show more") : "");
  };
  const results = h("div");
  words.oninput = () => { shown = PAGE; draw(); };
  const load = async () => {
    place.replaceChildren(h("p", {}, "Loading the list"));
    try { list = catalogs.publicCatalogs(await getJson(catalogs.DIRECTORY)); } catch (error) { place.replaceChildren(h("p", {className: "problem"}, `The list did not load. ${error.message} You can still paste a link.`), h("button", {type: "button", onclick: load}, "Try again")); return; }
    place.replaceChildren(field("Search by name or description", words), results);
    draw();
  };
  const box = fold("Find a public catalog", h("p", {}, "This list is kept by OpenGeo. Each catalog has its own license. A few don’t let web pages read them."), place);
  box.ontoggle = () => { if (box.open && !list) load(); };
  return box;
}

/** Shows the search form when this catalog has a search. Answers whether it has one. */
export function showFilters(url, doc, search) {
  const address = catalogs.searchAddress(url, doc);
  filterPlace.replaceChildren();
  if (!address) return false;
  const old = search ? new URL(search).searchParams : new URLSearchParams(), [from = "", to = ""] = (old.get("datetime") ?? "").split("/").map(d => d.startsWith("20") || d.startsWith("19") ? d.slice(0, 10) : "");
  const names = h("datalist", {id: "collection-names"}), wrong = problem();
  const area = input({placeholder: "106.6,-6.5,107.1,-6.0", value: old.get("bbox") ?? ""}), first = input({type: "date", value: from}), last = input({type: "date", value: to}), ids = input({value: old.get("collections") ?? ""});
  ids.setAttribute("list", names.id);
  filterPlace.replaceChildren(h("form", {className: "panel", onsubmit(event) {
    event.preventDefault();
    wrong.textContent = "";
    try { go({event: url, search: catalogs.searchUrl(address, {area: area.value, dates: catalogs.period(first.value, last.value), collections: ids.value})}); } catch (error) { wrong.textContent = error.message; }
  }}, h("h3", {tabIndex: -1}, "Search this catalog"), h("p", {}, "All fields are optional, but without an area you get images from anywhere."),
    field("Area", area, "West, south, east, north in degrees."), h("div", {className: "pair"}, field("From", first), field("Until", last)),
    field("Collections", ids, "The IDs of the collections, with a comma between them. Example: sentinel-2-l2a"), names, wrong,
    h("div", {className: "row"}, h("button", {className: "main"}, "Search"), h("button", {type: "button", onclick: () => go({event: url, all: 1})}, "Open the whole catalog"))));
  const more = doc.links.find(l => l?.rel === "data" && l.href);
  if (more) getJson(new URL(more.href, url).href).then(answer => names.append(...(answer.collections ?? []).map(c => h("option", {value: c.id}, String(c.title ?? c.id)))), () => {});
  if (!search) filterPlace.querySelector("h3").focus();
  return true;
}

// ---------- Public S3 folders ----------

function folderScreen() {
  const link = input({value: folder.EXAMPLE, required: true, inputMode: "url"}), helpers = h("input", {type: "checkbox"}), wrong = problem(), results = h("div", {role: "status"});
  let place = null, page = "", files = [], more = false, shown = PAGE, run = 0;
  const draw = () => {
    const images = folder.imageFiles(files, helpers.checked), zips = folder.zipFiles(files);
    const limit = more && h("p", {className: "problem"}, `This folder has more than ${files.length.toLocaleString("en")} files. Only those were checked. Open a smaller folder to see the rest.`);
    if (images.length) fill(results, h("h3", {}, `${images.length} image file${images.length === 1 ? "" : "s"}`), limit,
      h("p", {}, "The folder doesn’t say when an image was taken. Look for the date at the source and fill it in on the upload form."), folder.facts(place) ? h("p", {}, folder.facts(place)) : h("p", {}, "The folder doesn’t state the provider or the license. Look them up and fill them in on the upload form."),
      h("ul", {className: "rows"}, images.slice(0, shown).map(f => h("li", {}, h("div", {}, h("strong", {}, f.key.split("/").pop()), h("p", {className: "soft"}, `${sizeText(f.size)}, file changed ${f.changed.slice(0, 10) || "on an unknown day"}`), h("p", {}, away(folder.fileUrl(place, f.key), folder.fileUrl(place, f.key)))), away("Open upload form", folder.uploadLink(place, f.key, page), "button main")))),
      images.length > shown ? h("button", {type: "button", onclick() { shown += PAGE; draw(); }}, "Show more") : "");
    else if (zips.length) fill(results, h("h3", {}, `${zips.length} ZIP file${zips.length === 1 ? "" : "s"}, no image files`), limit,
      h("p", {}, "OpenAerialMap can’t take a ZIP file. The images are probably inside. If you know the name of an image inside, QGIS can open it without downloading the whole ZIP: Layer, Add Layer, Add Raster Layer, then the path with /folder/image.tif added at the end. Save it as a GeoTIFF and upload that file. If you don’t know the name, download the ZIP and open it."),
      h("ul", {className: "rows"}, zips.slice(0, shown).map(f => h("li", {}, h("div", {className: "wide"}, h("strong", {}, f.key.split("/").pop()), h("p", {className: "soft"}, sizeText(f.size)), copyField("Path for QGIS", folder.zipPath(folder.fileUrl(place, f.key), f.key)))))),
      zips.length > shown ? h("button", {type: "button", onclick() { shown += PAGE; draw(); }}, "Show more") : "");
    else fill(results, h("p", {}, "There are no image files in this folder."), limit);
  };
  helpers.onchange = () => { if (place) draw(); };
  const load = async address => {
    const mine = ++run, wanted = folder.readLink(address);
    results.replaceChildren(); place = null;
    wrong.textContent = wanted ? "" : "This link doesn’t work here. It looks like this: http://name.s3-website.us-west-2.amazonaws.com/#prefix=folder/";
    if (!wanted) return;
    results.replaceChildren(h("p", {}, "Loading the folder"));
    try {
      const answer = await folder.listFiles(wanted, getText);
      if (mine !== run) return;
      ({files, more} = answer); place = wanted; page = address; shown = PAGE;
      draw();
    } catch (error) { if (mine === run) results.replaceChildren(h("p", {className: "problem"}, `The folder did not load. ${error.message}`), h("button", {type: "button", onclick: () => load(address)}, "Try again")); }
  };
  return {element: h("div", {}, title("Open a public S3 folder"), h("p", {}, "Some satellite companies put their files in a public folder at Amazon, without a catalog. The link here is an example."),
    h("form", {onsubmit(event) { event.preventDefault(); go({tool: "s3", folder: link.value.trim()}); }}, field("Link to the folder", link), wrong, h("label", {className: "choice"}, helpers, "Also show mask and quality files"), h("div", {}, h("button", {className: "main"}, "Show the files"))), results),
    open(params) { const address = params.get("folder"); if (address && (address !== page || !place)) { link.value = address; load(address); } }};
}

// ---------- A file on this computer ----------

const WORDS = {FAIL: "Problem", WARN: "Look at this", PASS: "OK", INFO: "Good to know"};

function fileScreen() {
  const path = input({placeholder: "D:\\maps\\village.tif"}), report = h("textarea", {rows: 8, spellcheck: false, placeholder: "{ … }"}), size = input({inputMode: "numeric"});
  const command = h("div"), wrong = problem(), results = h("div");
  let info = null, bytes = null, checked = "", type = "", bigger = false, epsg = "", output = "";

  path.oninput = () => {
    const file = raster.cleanPath(path.value);
    if (info && file !== checked) { info = null; results.replaceChildren(h("p", {className: "problem"}, "You changed the path. Run the new command and check the new report.")); }
    if (!file) return command.replaceChildren();
    try { command.replaceChildren(copyField("Command", raster.reportCommands(file).all, 5)); } catch (error) { command.replaceChildren(h("p", {className: "problem"}, error.message)); }
  };

  const check = event => {
    event.preventDefault();
    info = null; wrong.textContent = ""; results.replaceChildren();
    try {
      const file = raster.cleanPath(path.value);
      if (!raster.isFullPath(file)) throw new Error("Fill in the full path in step 1 first.");
      const read = raster.readReport(report.value);
      if (raster.isReportOf(read, file) === false) throw new Error("This report is about another file. Run the command above for the path that you filled in.");
      bytes = raster.readSize(size.value);
      info = read; checked = file; type = ""; bigger = false; epsg = ""; output = raster.newName(file);
      draw();
      results.querySelector("h3").focus();
    } catch (error) { info = null; wrong.textContent = error.message; }
  };

  const draw = () => {
    const guess = raster.guessType(info), {status, checks, opened} = raster.check(info, type || guess, bytes, bigger), sorted = ["FAIL", "WARN", "PASS", "INFO"].flatMap(s => checks.filter(c => c.status === s));
    const crs = info.coordinateSystem ?? {}, code = crs.id?.code ?? (/\bID\["EPSG",\s*(\d+)\]\]\s*$/.exec(crs.wkt ?? "")?.[1]), ready = status !== "FAIL" && bytes !== null;
    const choose = h("select", {onchange() { type = this.value; draw(); results.querySelector("select").focus(); }}, h("option", {value: ""}, `Let OpenAerialMap decide (probably ${guess})`), raster.TYPES.map(t => h("option", {value: t, selected: t === type}, t)));
    const verdict = status === "FAIL" ? "Don’t upload this file yet" : bytes === null ? "Fill in the file size to finish" : status === "WARN" ? "You can upload it, but read the notes first" : "This file is ready";
    fill(results, h("h3", {tabIndex: -1}, verdict),
      raster.isReportOf(info, checked) === null && h("p", {className: "problem"}, "The report doesn’t say which file it is about. Make sure that it is the file above."),
      ready && h("div", {className: "row"}, away("Open OpenAerialMap to upload", "https://upload.imagery.hotosm.org/", "button main")), ready && h("p", {}, "There, choose “Upload a file” and select the same file. This page doesn’t upload it."),
      field("Type of image", choose, "Change this only if you know it."),
      bytes > raster.MAX_UPLOAD && h("label", {className: "choice"}, h("input", {type: "checkbox", checked: bigger, onchange() { bigger = this.checked; draw(); results.querySelector("input[type=checkbox]").focus(); }}), "I asked OpenAerialMap, and their limit is higher than this file"),
      h("ul", {className: "checks"}, sorted.map(c => h("li", {className: c.status.toLowerCase()}, h("strong", {}, `${WORDS[c.status]}: ${c.name}`), h("p", {}, c.text)))),
      repair(), details(code, opened));
  };

  const repair = () => {
    if (!raster.hasPlace(info) || raster.isTiff(info) && raster.hasCrs(info)) return null;
    const line = h("div"), show = () => {
      if (!raster.hasCrs(info) && !epsg.trim()) return line.replaceChildren(h("p", {}, "Fill in the EPSG code to get the command. Don’t guess: with a wrong code the image lands in the wrong place."));
      try { line.replaceChildren(copyField("Command for the new file", raster.copyCommand(checked, output, epsg), 4), h("p", {}, "It never replaces an existing file. Then fill in the path of the new file in step 1 and check it again. The new file can be much larger.")); } catch (error) { line.replaceChildren(h("p", {className: "problem"}, error.message)); }
    };
    show();
    return h("section", {className: "panel"}, h("h3", {}, "Make a file that OpenAerialMap can use"),
      !raster.hasCrs(info) && field("EPSG code of this file", input({value: epsg, inputMode: "numeric", placeholder: "4326", oninput() { epsg = this.value; show(); }}), "It only says which coordinate system the file already has. It doesn’t move the image."),
      field("Name of the new file", input({value: output, oninput() { output = this.value; show(); }})), line);
  };

  const details = (code, opened) => {
    const image = info.metadata?.IMAGE_STRUCTURE ?? {}, crs = info.coordinateSystem ?? {};
    return fold("Everything in the report", h("dl", {}, [
      ["Size", `${info.size.map(n => Number(n).toLocaleString("en")).join(" × ")} pixels`], ["Coordinate system", code ? `EPSG:${code}` : raster.hasCrs(info) ? "Yes, without a code" : "None"], ["File size", bytes === null ? "Not filled in" : `${bytes.toLocaleString("en")} bytes`],
      ["Size when opened", opened === null ? "Unknown" : sizeText(opened)], ["Compression", image.COMPRESSION || "Not stated"],
      ...info.bands.map((b, i) => [`Band ${b.band ?? i + 1}`, [b.type, b.colorInterpretation, b.block && `block ${b.block.join(" × ")}`, `${b.overviews?.length ?? 0} smaller copies`, b.noDataValue != null && `no data: ${b.noDataValue}`, b.description].filter(Boolean).join(", ")]),
    ].flatMap(([term, value]) => [h("dt", {}, term), h("dd", {}, value)])),
      h("pre", {tabIndex: 0, "aria-label": "Position and coordinate system from the report"}, JSON.stringify({geoTransform: info.geoTransform, cornerCoordinates: info.cornerCoordinates, wgs84Extent: info.wgs84Extent, coordinateSystem: crs}, null, 2)));
  };

  return {element: h("div", {}, title("Check a file on your computer"), h("p", {}, "For your own drone or satellite image. You need QGIS on Windows. The file stays on your computer, and what you paste here stays in this browser."),
    h("form", {onsubmit: check},
      h("h3", {}, "1. Where is the file?"), field("Full path", path, "In File Explorer, hold Shift, right-click the file and choose “Copy as path”."),
      h("h3", {}, "2. Run this command"), h("p", {}, "Open “OSGeo4W Shell” from the Start menu, paste the command and press Enter. It writes a report, copies it and shows the size of the file."), command,
      h("h3", {}, "3. Paste the answer"), field("Report", report, "Press Ctrl+V. If nothing was copied, open gdal-report.json in your user folder with Notepad and copy all of it."), field("File size in bytes", size, "The number on the last line."),
      wrong, h("button", {className: "main"}, "Check the file")), results)};
}

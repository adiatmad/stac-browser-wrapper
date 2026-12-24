// A file on the person's own computer: the commands for QGIS and the check of the report.
// The results must match app.py. The words here are simpler.

import {sizeText} from "./ui.js";

export const TYPES = ["visual", "multispectral", "sar", "elevation", "pseudocolor"];
export const MAX_UPLOAD = 100 * 1024 ** 3;
const REPORT = '"%USERPROFILE%\\gdal-report.json"';

export const cleanPath = path => String(path ?? "").trim().replace(/^"+|"+$/g, "");
/** A full Windows path: with a drive letter, or a network folder. */
export const isFullPath = path => /^(?:[a-z]:[\\/]|\\\\)/i.test(path);

function samePath(path) {
  const clean = cleanPath(path).replaceAll("/", "\\").replace(/^\\\\\?\\/, ""), [, start, rest] = clean.match(/^(\\\\|[a-z]:\\)?(.*)$/is), parts = [];
  for (const part of rest.split("\\")) part === ".." ? parts.pop() : part && part !== "." && parts.push(part);
  return ((start ?? "") + parts.join("\\")).toLowerCase();
}

function wholePath(path) {
  const clean = cleanPath(path);
  if (!isFullPath(clean)) throw new Error("Use the full path from File Explorer, for example D:\\maps\\village.tif.");
  return clean;
}

/** One line for the OSGeo4W Shell. It writes the report, copies it and prints the file size. */
export function reportCommands(path) {
  const file = wholePath(path);
  const report = `gdalinfo -json "${file}" > ${REPORT}`, copy = `clip < ${REPORT}`, size = `powershell -NoProfile -Command "(Get-Item -LiteralPath '${file.replaceAll("'", "''")}').Length"`;
  return {report, copy, size, all: `gdalinfo --version & gdalinfo --format COG & ${report} && (${copy} || echo WARNING: clipboard copy failed) && ${size}`};
}

/** A line that writes a new GeoTIFF next to the old file. It never replaces a file. */
export function copyCommand(path, output, epsg = "") {
  const from = wholePath(path), to = wholePath(output), code = String(epsg ?? "").trim();
  if (samePath(from) === samePath(to)) throw new Error("The new file needs another name than the old one.");
  if (code && !/^\d{3,6}$/.test(code)) throw new Error("An EPSG code has only digits, for example 4326.");
  return `if exist "${to}" (echo ERROR: output already exists; choose a different output path) else (gdal_translate -of GTiff -co BIGTIFF=IF_SAFER ${code && `-a_srs EPSG:${code} `}"${from}" "${to}")`;
}

export const newName = path => cleanPath(path).replace(/[^\\/]*$/, name => `${name.replace(/(.)\.[^.]*$/, "$1") || "imagery"}_oam_ready.tif`);

export function readReport(pasted) {
  const raw = String(pasted ?? "").replace(/^\ufeff/, "").trim().replace(/^```[^\n]*\n/, "").replace(/```$/, "").trim();
  let info;
  // GDAL writes NaN for "no data". That is not valid JSON, so it becomes null.
  try { info = JSON.parse(raw.replace(/([:[,]\s*)-?(?:nan|inf(?:inity)?)(?=\s*[,\]}])/gi, "$1null")); }
  catch { throw new Error("This is not the complete report. It starts with { and ends with }. Run the command again and paste everything."); }
  if (!Array.isArray(info?.size) || info.size.length !== 2 || !Array.isArray(info.bands) || !info.bands.length) throw new Error("The report has no image size or no bands, so it isn’t complete.");
  return info;
}

export function readSize(typed) {
  const digits = String(typed ?? "").replace(/[\s.,]/g, "");
  if (!digits) return null;
  if (!/^\d+$/.test(digits) || !Number(digits)) throw new Error("The file size is a number of bytes, for example 48210944.");
  return Number(digits);
}

/** true, false, or null when the report has no path. */
export function isReportOf(info, path) {
  const named = [info.description, ...(Array.isArray(info.files) ? info.files : [])].filter(p => typeof p === "string" && isFullPath(p));
  return named.length ? named.some(p => samePath(p) === samePath(path)) : null;
}

const upper = value => String(value ?? "").toUpperCase();
const colorsOf = info => info.bands.map(b => String(b.colorInterpretation ?? "").toLowerCase());
const isByte = type => type === "BYTE" || type === "UINT8";

/** The type that OpenAerialMap will most likely give this file. */
export function guessType(info) {
  const types = info.bands.map(b => upper(b.type)), colors = colorsOf(info), n = types.length;
  if (n === 1 && colors[0] === "palette") return "pseudocolor";
  if (n === 1 && types[0].startsWith("FLOAT")) return "elevation";
  if ((n === 3 || n === 4 && colors[3] === "alpha") && types.every(isByte)) return "visual";
  return "multispectral";
}

/** Whether each pixel has a place on the earth. */
export function hasPlace(info) {
  const t = info.geoTransform;
  return Array.isArray(t) && t.length === 6 && t.every(v => v !== null && Number.isFinite(Number(v))) && t[1] * t[5] - t[2] * t[4] !== 0;
}

export const hasCrs = info => { const crs = info.coordinateSystem ?? {}; return !!(crs.wkt || crs.projjson || crs.id); };
export const isTiff = info => upper(info.driverShortName || info.driver) === "GTIFF";

const SAMPLE = {BYTE: 1, UINT8: 1, INT8: 1, UINT16: 2, INT16: 2, UINT32: 4, INT32: 4, FLOAT32: 4, FLOAT64: 8, CINT16: 4, CINT32: 8, CFLOAT32: 8, CFLOAT64: 16};
export function openSize(info) {
  const [w, h] = info.size, sample = SAMPLE[upper(info.bands[0].type)];
  return w && h && sample ? w * h * info.bands.length * sample : null;
}

/** All checks: {status: "PASS" | "INFO" | "WARN" | "FAIL", name, text}. bigger: the person knows that the limit is higher. */
export function check(info, type, bytes = null, bigger = false) {
  const list = [], add = (status, name, text) => list.push({status, name, text});
  const [w, h] = info.size, n = info.bands.length, types = info.bands.map(b => upper(b.type)), colors = colorsOf(info), driver = info.driverShortName || info.driver || "unknown";
  isTiff(info) ? add("PASS", "File type", "It is a GeoTIFF.") : add("FAIL", "File type", `OpenAerialMap needs a GeoTIFF. This file is ${driver}.`);
  hasCrs(info) ? add("PASS", "Coordinate system", "The file has one.") : add("FAIL", "Coordinate system", "The file has none. Give it one only if you know which one is right.");
  w && h ? add("PASS", "Image size", `${w.toLocaleString("en")} × ${h.toLocaleString("en")} pixels, ${n} band${n === 1 ? "" : "s"}.`) : add("FAIL", "Image size", "The report has no usable size.");
  TYPES.includes(type) ? add("PASS", "Type of image", `Checked as ${type}. OpenAerialMap may look at the pixels and decide again.`) : add("FAIL", "Type of image", `Choose one of: ${TYPES.join(", ")}.`);
  if (type === "visual") {
    const fits = (n === 3 || n === 4) && types.every(isByte);
    fits ? add("PASS", "Bands of a photo", `${n} bands with 8 bits each.`) : add("FAIL", "Bands of a photo", `A normal photo has 3 or 4 bands with 8 bits each. This file has ${n}: ${types.join(", ")}.`);
    if (fits && colors.slice(0, 3).join() !== "red,green,blue") add("WARN", "Colors", `The bands are marked ${colors.join(", ")}. Check that they really are red, green and blue.`);
    else if (fits && n === 4 && colors[3] !== "alpha") add("WARN", "Fourth band", `Band 4 is marked ${colors[3] || "as nothing"}, not as transparency. OpenAerialMap may treat the file as scientific data and make it larger.`);
    else if (fits) add("PASS", "Colors", "The bands fit a normal photo.");
  } else if (TYPES.includes(type)) add("PASS", "Data", "OpenAerialMap keeps the original values.");

  const opened = openSize(info), photo = type === "visual" && isByte(types[0]) && (n === 3 || n === 4 && colors[3] === "alpha"), most = photo ? 288.9 : 130;
  if (opened === null) add("WARN", "Size when opened", "Unknown, because the type of the bands is unknown.");
  else add(opened > most * 1e9 ? "WARN" : "PASS", "Size when opened", `About ${sizeText(opened)}. The usual limit of OpenAerialMap for this type is ${most} GB.`);
  if (bytes === null) add("WARN", "File size", "Not filled in. The limit is normally 100 GB.");
  else {
    const size = `${sizeText(bytes)}.`;
    if (bytes > MAX_UPLOAD) add(bigger ? "WARN" : "FAIL", "File size", `${size} The normal limit is 100 GB.${bigger ? " You asked OpenAerialMap and know that the limit is higher." : " Ask OpenAerialMap before you upload it."}`);
    else if (bytes >= 0.9 * MAX_UPLOAD) add("WARN", "File size", `${size} That is close to the limit of 100 GB.`);
    else add("PASS", "File size", `${size} The limit is 100 GB.`);
  }
  const cog = upper(info.metadata?.IMAGE_STRUCTURE?.LAYOUT) === "COG", small = info.bands.every(b => b.overviews?.length);
  add(cog ? "PASS" : "INFO", "Cloud Optimized GeoTIFF", cog ? "It already is one." : "It isn’t one, and it doesn’t need to be. OpenAerialMap makes its own.");
  add(small ? "PASS" : "INFO", "Smaller copies (overviews)", small ? "All bands have them." : "Some are missing. You don’t need them for the upload.");
  if (!hasPlace(info)) add("FAIL", "Position on the map", "The pixels have no position. A coordinate system alone can’t fix that. Georeference the image in QGIS, or put its world file back.");
  else if (info.geoTransform.every((v, i) => Math.abs(v - [0, 1, 0, 0, 0, 1][i]) < 1e-12)) add("WARN", "Position on the map", "The position looks like the default one. Check in QGIS that the image is in the right place.");
  else add("PASS", "Position on the map", "Each pixel has a position.");
  const place = !!info.wgs84Extent?.coordinates;
  add(place ? "PASS" : "WARN", "Outline", place ? "GDAL could calculate the outline." : "GDAL could not calculate the outline. Check in QGIS that the image is in the right place.");
  const has = status => list.some(c => c.status === status);
  return {status: has("FAIL") ? "FAIL" : has("WARN") ? "WARN" : "PASS", checks: list, opened};
}

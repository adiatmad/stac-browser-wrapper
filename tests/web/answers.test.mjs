// answers.json has the answers that this page and the old Streamlit app (app.py until December 2026) both gave
// for real catalogs. If a rule changes on purpose, change the answer there too.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import * as find from "../../web/find.js";
import * as catalogs from "../../web/catalogs.js";
import * as folder from "../../web/folder.js";
import * as raster from "../../web/raster.js";
import {sizeText} from "../../web/ui.js";

const read = name => JSON.parse(readFileSync(new URL(name, import.meta.url), "utf8"));
const docs = read("real.json"), {cases, answers} = read("answers.json");
const getJson = async url => { if (!(url in docs)) throw new Error("not found"); return docs[url]; };
const or = make => { try { return make(); } catch { return "refused"; } };
/** As JSON, because that is how the answers are saved. */
const same = (ours, name) => assert.deepEqual(JSON.parse(JSON.stringify(ours)), answers[name], name);
const images = [];
for (const url of Object.keys(docs).filter(url => /-2026(-12-15)?\/(catalog|collection)\.json$/.test(url))) images.push(...(await find.loadImages(url, getJson)).images);

test("the list of disasters", () => same(find.eventList({Planet: find.planetEvents(docs[find.PLANET_ROOT]), Vantor: find.vantorEvents(docs[find.VANTOR_ROOT])}), "events"));
test("images, upload links and map links", () => { assert.ok(images.length); same(images.map(i => ({...i, upload: find.uploadLink(i), map: find.mapLinks([i, i])})), "images"); });
test("how much two areas have in common", () => same(images.map(i => cases.boxes.map(b => find.overlap(i.geometry, b))), "overlaps"));
test("is an image on OpenAerialMap already", async () => same(await Promise.all(cases.oam.map(features => find.findOnOam(images[0], async () => ({features})))), "oam"));
test("pasted links", () => same(cases.links.map(find.catalogUrl), "links"));
test("the search in a catalog", async () => same(await Promise.all(cases.searches.map(async ({url, root, filters, page}) => ({address: catalogs.searchAddress(url, root),
  url: or(() => catalogs.searchUrl(filters.address ?? "https://a.org/search?token=x", filters)), images: (await find.loadImages("https://a.org/search", async () => page)).images}))), "searches"));
test("the list of public catalogs", () => {
  same(catalogs.publicCatalogs(cases.registry), "registry");
  same(catalogs.matching(catalogs.publicCatalogs(cases.registry), "FLOOD").map(c => c.url), "matching");
});
test("public folders", () => {
  same(cases.folders.map(folder.readLink), "folders");
  same(folder.zipPath("https://b/a.zip", cases.zipKey), "zip");
  same({images: folder.imageFiles(cases.files).map(f => f.key), all: folder.imageFiles(cases.files, true).map(f => f.key), urls: cases.files.map(f => folder.fileUrl({bucket: "b", region: "r"}, f.key)), sizes: cases.files.map(f => sizeText(f.size)),
    uploads: ["st-vvhr-opendata", "other"].map(bucket => cases.files.map(f => folder.uploadLink({bucket, region: "r"}, f.key, "http://page/")))}, "files");
});
test("commands for a file on the computer", () => same(cases.paths.map(([path, output, epsg]) => [or(() => raster.reportCommands(path).all), or(() => raster.copyCommand(path, output, epsg)), or(() => raster.newName(path))]), "paths"));
test("the check of a file on the computer", () => same(cases.reports.map(({info, type, bytes, path}) => { const {status, checks} = raster.check(info, type, bytes); return {guess: raster.guessType(info), opened: raster.openSize(info), same: raster.isReportOf(info, path), place: raster.hasPlace(info), status, checks: checks.map(c => c.status)}; }), "reports"));
test("an own map service", () => same(cases.templates.map(t => or(() => { const l = find.ownMapLinks(t); return [l.web, l.josm]; })), "templates"));

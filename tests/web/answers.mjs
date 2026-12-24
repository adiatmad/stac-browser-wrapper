// Prints the answers of web/find.js for tests/test_web_matches_app.py, which compares them with app.py.
import {readFileSync} from "node:fs";
import * as find from "../../web/find.js";
import * as catalogs from "../../web/catalogs.js";
import * as folder from "../../web/folder.js";
import {sizeText} from "../../web/ui.js";
import * as raster from "../../web/raster.js";

const {docs, boxes, oam, links, searches, registry, folders, files, paths, reports, templates, zipKey} = JSON.parse(readFileSync(0, "utf8"));
const getJson = async url => { if (!(url in docs)) throw new Error("not found"); return docs[url]; };
const events = find.eventList({Planet: find.planetEvents(docs[find.PLANET_ROOT]), Vantor: find.vantorEvents(docs[find.VANTOR_ROOT])});
const images = [];
for (const url of Object.keys(docs).filter(url => /-2026(-12-15)?\/(catalog|collection)\.json$/.test(url))) images.push(...(await find.loadImages(url, getJson)).images);
const or = make => { try { return make(); } catch { return "refused"; } };
const answers = {
  searches: await Promise.all(searches.map(async ({url, root, filters, page}) => ({address: catalogs.searchAddress(url, root), url: or(() => catalogs.searchUrl(filters.address ?? "https://a.org/search?token=x", filters)),
    images: (await find.loadImages("https://a.org/search", async () => page)).images}))),
  registry: catalogs.publicCatalogs(registry), matching: catalogs.matching(catalogs.publicCatalogs(registry), "FLOOD").map(c => c.url),
  folders: folders.map(folder.readLink),
  zip: folder.zipPath("https://b/a.zip", zipKey), files: {images: folder.imageFiles(files).map(f => f.key), all: folder.imageFiles(files, true).map(f => f.key), urls: files.map(f => folder.fileUrl({bucket: "b", region: "r"}, f.key)), sizes: files.map(f => sizeText(f.size)),
    uploads: ["st-vvhr-opendata", "other"].map(bucket => files.map(f => folder.uploadLink({bucket, region: "r"}, f.key, "http://page/")))},
  paths: paths.map(([path, output, epsg]) => [or(() => raster.reportCommands(path).all), or(() => raster.copyCommand(path, output, epsg)), or(() => raster.newName(path))]),
  reports: reports.map(({info, type, bytes, path}) => ({guess: raster.guessType(info), opened: raster.openSize(info), same: raster.isReportOf(info, path), place: raster.hasPlace(info), status: raster.check(info, type, bytes).status, checks: raster.check(info, type, bytes).checks.map(c => c.status)})),
  templates: templates.map(t => or(() => { const l = find.ownMapLinks(t); return [l.web, l.josm]; })),
  events, images: images.map(i => ({...i, upload: find.uploadLink(i), map: find.mapLinks([i, i])})),
  overlaps: images.map(i => boxes.map(b => find.overlap(i.geometry, b))),
  oam: await Promise.all(oam.map(features => find.findOnOam(images[0], async () => ({features})))),
  links: links.map(find.catalogUrl),
};
console.log(JSON.stringify(answers));

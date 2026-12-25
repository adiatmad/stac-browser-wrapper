import assert from "node:assert/strict";
import {test} from "node:test";
import * as find from "../../web/find.js";
import * as catalogs from "../../web/catalogs.js";
import * as folder from "../../web/folder.js";
import * as raster from "../../web/raster.js";

const ROOT = "https://example.org/event/catalog.json", at = path => new URL(path, ROOT).href;
const item = (id, more = {}) => ({type: "Feature", id, bbox: [0, 0, 1, 1], properties: {datetime: "2026-01-02T00:00:00Z"}, assets: {visual: {href: `${id}.tif`, roles: ["visual"]}}, ...more});
const link = (rel, href) => ({rel, href});
const from = docs => async url => { if (!(url in docs)) throw new Error("gone"); await new Promise(r => setTimeout(r, Math.random() * 5)); return docs[url]; };

test("images keep the order of the catalog, whatever loads first", async () => {
  const docs = {[ROOT]: {links: [link("child", "pre-event/c.json"), link("item", "z.json"), link("child", "post-event/c.json"), link("child", "catalog.json")]},
    [at("pre-event/c.json")]: {title: "Pre-event", license: "CC-BY-4.0", links: [link("item", "a.json"), link("item", "b.json")]}, [at("post-event/c.json")]: {links: [link("item", "c.json"), link("item", "../z.json")]},
    [at("pre-event/a.json")]: item("a"), [at("pre-event/b.json")]: item("b"), [at("z.json")]: item("z"), [at("post-event/c.json")]: {links: [link("item", "d.json")]}, [at("post-event/d.json")]: item("d")};
  const {images, failed, more} = await find.loadImages(ROOT, from(docs));
  assert.deepEqual(images.map(i => [i.id, i.phase, i.license]), [["a", "PRE", "CC-BY-4.0"], ["b", "PRE", "CC-BY-4.0"], ["z", "", ""], ["d", "POST", ""]]);
  assert.deepEqual([failed.length, more], [0, false]);
});

test("a broken part is reported and the rest is shown", async () => {
  const {images, failed} = await find.loadImages(ROOT, from({[ROOT]: {links: [link("item", "a.json"), link("item", "gone.json")]}, [at("a.json")]: item("a")}));
  assert.deepEqual([images.length, failed.map(f => f.url)], [1, [at("gone.json")]]);
  assert.equal((await find.loadImages(at("nothing.json"), from({}))).failed.length, 1);
});

test("a large event stops at the limit and says so", async () => {
  const docs = {[ROOT]: {links: Array.from({length: 300}, (_, i) => link("item", `${i}.json`))}};
  for (let i = 0; i < 300; i++) docs[at(`${i}.json`)] = item(String(i));
  const {images, more} = await find.loadImages(ROOT, from(docs));
  assert.deepEqual([images.length, images.at(-1).id, more], [250, "249", true]);
});

test("a mask or Planet's scientific bands are never the image", () => {
  const assets = {udm2: {href: "m.tif"}, analytic: {href: "a.tif"}};
  assert.equal(find.imageFile(ROOT, {assets}), at("a.tif"));
  assert.equal(find.imageFile(ROOT, {assets}, {providers: [{name: "Planet Labs PBC"}]}), null);
});

test("the search on OpenAerialMap follows its pages, but no other address", async () => {
  const image = find.describeImage(ROOT, item("me")), page = (features, next) => ({features, links: next ? [link("next", next)] : []});
  const seen = [];
  const answer = pages => async url => { seen.push(url); return pages.shift(); };
  assert.equal((await find.findOnOam(image, answer([page([], find.OAM_SEARCH + "?token=2"), page([{id: "x", properties: {"oam:external_id": "me"}}])]))).state, "found");
  assert.equal(seen[1], find.OAM_SEARCH + "?token=2");
  assert.equal((await find.findOnOam(image, answer([page([], "https://evil.example/?a")]))).state, "failed");
  assert.equal((await find.findOnOam(image, async () => page([], find.OAM_SEARCH + "?again"))).state, "partial");
  assert.equal((await find.findOnOam({...image, bbox: null}, answer([]))).state, "failed");
});

test("the search covers the images that OpenAerialMap takes from Planet, Vantor and others", async () => {
  const image = find.describeImage(ROOT, item("me")), seen = [];
  const check = features => find.findOnOam(image, async url => { seen.push(url); return {features, links: []}; });
  const theirs = {id: "me", collection: "planet-opendata", properties: {}, links: []};
  const found = await check([theirs]);
  assert.deepEqual(new URL(seen[0]).searchParams.get("collections").split(","), ["openaerialmap", "maxar-opendata", "noaa-emergency-response", "planet-opendata", "vantor-opendata"]);
  assert.equal(found.state, "found");
  assert.match(found.text, /^OpenAerialMap takes this image from Planet Disaster Data/);
  assert.ok(found.link.endsWith("/collections/planet-opendata/items/me"));
  // Planet's merged mosaics get another ID there, but they keep the link to the original.
  assert.equal((await check([{...theirs, id: "event-me", links: [link("derived_from", image.url)]}])).state, "found");
  assert.equal((await check([{...theirs, id: "event-me", links: [link("derived_from", at("other.json"))]}])).state, "none");
  // The same ID wins, also when an image without a date comes first.
  assert.equal((await check([{id: "x", bbox: image.bbox, properties: {}}, theirs])).state, "found");
});

test("the map link has the images that HOT has, under the name that HOT gives them", async () => {
  const image = (id, url) => ({id, url}), planet = "https://data.source.coop/planet/disasterdata/flood-2026/", vantor = "https://vantor-opendata.s3.amazonaws.com/events/Flood/";
  const [scene, mosaic, gone] = ["a", "mosaic", "gone"].map(id => image(id, `${planet}pre-event/${id}.json`)), asked = [];
  const there = [{id: "a"}, {id: "flood-2026-mosaic", links: [link("derived_from", mosaic.url)]}, {id: "flood-2026-gone", links: [link("derived_from", planet + "other.json")]}];
  const search = async url => { const q = new URL(url).searchParams; asked.push(q.get("collections")); return {features: there.filter(f => q.get("ids").split(",").includes(f.id))}; };
  const ids = await find.onMapService([scene, mosaic, gone], search);
  assert.deepEqual([...ids], [[scene, "a"], [mosaic, "flood-2026-mosaic"]]);
  assert.match(find.mapLinks([scene, mosaic], ids).web, /\?ids=a,flood-2026-mosaic&/);
  const [old, fresh] = ["a", "new"].map(id => image(id, `${vantor}${id}.json`));
  assert.deepEqual([...(await find.onMapService([old, fresh], search)).keys()], [old]);
  assert.deepEqual(asked, ["planet-opendata", "vantor-opendata"]);
});

test("areas with a hole count without the hole", () => {
  const ring = s => [[-s, -s], [s, -s], [s, s], [-s, s], [-s, -s]];
  assert.equal(find.overlap({type: "Polygon", coordinates: [ring(2), ring(1)]}, [-2, -2, 2, 2]), 0.75);
});

test("a day without a time zone is a day in UTC", () => {
  assert.deepEqual(["2026-12-16", "2026-12-16T23:30:00", "2026-12-16T23:30:00-05:00", "", "soon"].map(find.day), ["2026-12-16", "2026-12-16", "2026-12-17", null, null]);
});

test("Excel doesn't run a text from a catalog as a formula", () => {
  assert.equal(find.csv([["=1+1", 'a "b"', null]]), '\ufeff"\'=1+1","a ""b""",""');
});

test("a search follows its next pages, until there are enough images", async () => {
  const page = (n, next) => ({type: "FeatureCollection", features: Array.from({length: 100}, (_, i) => item(`${n}-${i}`, {links: []})), links: next ? [next] : []});
  const docs = {[ROOT]: page(1, link("next", "?p=2")), [at("?p=2")]: page(2, link("next", "?p=3")), [at("?p=3")]: page(3, link("next", "?p=4")), [at("?p=4")]: page(4)};
  const first = await find.loadImages(ROOT, from(docs));
  assert.deepEqual([first.images.length, first.images[0].id, first.images.at(-1).id, first.more, first.closed], [250, "1-0", "3-49", true, false]);
  const all = await find.loadImages(ROOT, from(docs), undefined, 500);
  assert.deepEqual([all.images.length, all.more, all.failed.length], [400, false, 0]);
  docs[ROOT].links[0].method = "POST";
  const closed = await find.loadImages(ROOT, from(docs));
  assert.deepEqual([closed.images.length, closed.more, closed.closed], [100, false, true]);
});

test("a catalog that never ends stops", async () => {
  let asked = 0;
  const endless = async url => { asked++; return url.includes("?p=") || url === ROOT ? {type: "FeatureCollection", features: [], links: [link("next", `?p=${asked}`)]} : null; };
  assert.equal((await find.loadImages(ROOT, endless)).more, true);
  assert.ok(asked < 15, String(asked));
  asked = 0;
  await find.loadImages(ROOT, async () => { asked++; return {links: [link("child", `c${asked}.json`), link("child", `d${asked}.json`)]}; });
  assert.ok(asked < 260, String(asked));
});

test("one strange image doesn't stop the others", async () => {
  const page = {type: "FeatureCollection", features: [null, item("a", {assets: {visual: {href: "http://", type: "image/tiff; application=geotiff"}}}), item("b", {assets: {visual: {href: "s3://x/b.tif"}, web: {href: "https://x.org/b.tif"}}}), item(7, {links: "?"}), item("c", {assets: {visual: {href: "c.tif", roles: 5}}})]};
  const {images} = await find.loadImages(ROOT, from({[ROOT]: page}));
  assert.deepEqual(images.map(i => [i.id, i.file]).slice(0, 3), [["a", null], ["b", "https://x.org/b.tif"], ["7", at("7.tif")]]);
});

test("a public folder is read page by page, with special signs in the names", async () => {
  const asked = [], entry = (key, size) => `<Contents><Key>${key}</Key><LastModified>2026-01-01T00:00:00Z</LastModified><Size>${size}</Size></Contents>`;
  const xml = (entries, next) => `<ListBucketResult><IsTruncated>${!!next}</IsTruncated>${entries.join("")}${next ? `<NextContinuationToken>${next}</NextContinuationToken>` : ""}</ListBucketResult>`;
  const folderOf = {bucket: "b", region: "r", prefix: "a b/"};
  const {files, more} = await folder.listFiles(folderOf, async url => { asked.push(url); return asked.length === 1 ? xml([entry("a b/x&amp;y &#233;.tif", 5)], "t+/=") : xml([entry("a b/z.tif", 6)]); });
  assert.deepEqual([files, more], [[{key: "a b/x&y é.tif", size: 5, changed: "2026-01-01T00:00:00Z"}, {key: "a b/z.tif", size: 6, changed: "2026-01-01T00:00:00Z"}], false]);
  assert.deepEqual(asked, ["https://b.s3.r.amazonaws.com/?list-type=2&prefix=a%20b%2F", "https://b.s3.r.amazonaws.com/?list-type=2&prefix=a%20b%2F&continuation-token=t%2B%2F%3D"]);
  assert.equal((await folder.listFiles(folderOf, async () => xml([entry("k", 1)], "again"))).more, true);
  await assert.rejects(folder.listFiles(folderOf, async () => "<html>"));
});

test("a report that was pasted with extra signs still works", () => {
  const report = '{"size": [10, 20], "bands": [{"type": "Byte", "noDataValue": NaN}]}';
  for (const pasted of [report, "\ufeff" + report + "\r\n", "```json\n" + report + "\n```"]) assert.deepEqual(raster.readReport(pasted).size, [10, 20]);
  for (const pasted of ["", report.slice(0, -5), "[]", '{"size": [1, 2], "bands": []}', "null"]) assert.throws(() => raster.readReport(pasted));
  assert.deepEqual(["", "48,210,944", "48.210.944 "].map(raster.readSize), [null, 48210944, 48210944]);
  for (const typed of ["0", "-5", "12 MB"]) assert.throws(() => raster.readSize(typed));
});

test("a period of days", () => {
  assert.deepEqual([catalogs.period("", ""), catalogs.period("2026-01-01", ""), catalogs.period("2026-01-01", "2026-01-02")], ["", "2026-01-01T00:00:00Z/..", "2026-01-01T00:00:00Z/2026-01-02T23:59:59Z"]);
  assert.throws(() => catalogs.period("2026-01-02", "2026-01-01"));
});

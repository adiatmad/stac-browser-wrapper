import assert from "node:assert/strict";
import {test} from "node:test";
import * as find from "../../web/find.js";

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
  assert.equal((await find.findOnOam(image, answer([page([], find.OAM_ITEMS + "?token=2"), page([{id: "x", properties: {"oam:external_id": "me"}}])]))).state, "found");
  assert.equal(seen[1], find.OAM_ITEMS + "?token=2");
  assert.equal((await find.findOnOam(image, answer([page([], "https://evil.example/?a")]))).state, "failed");
  assert.equal((await find.findOnOam(image, async () => page([], find.OAM_ITEMS + "?again"))).state, "partial");
  assert.equal((await find.findOnOam({...image, bbox: null}, answer([]))).state, "failed");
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

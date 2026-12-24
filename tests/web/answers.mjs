// Prints the answers of web/find.js for tests/test_web_matches_app.py, which compares them with app.py.
import {readFileSync} from "node:fs";
import * as find from "../../web/find.js";

const {docs, boxes, oam, links} = JSON.parse(readFileSync(0, "utf8"));
const getJson = async url => { if (!(url in docs)) throw new Error("not found"); return docs[url]; };
const events = find.eventList({Planet: find.planetEvents(docs[find.PLANET_ROOT]), Vantor: find.vantorEvents(docs[find.VANTOR_ROOT])});
const images = [];
for (const url of Object.keys(docs).filter(url => /-2026(-12-15)?\/(catalog|collection)\.json$/.test(url))) images.push(...(await find.loadImages(url, getJson)).images);
const answers = {
  events, images: images.map(i => ({...i, upload: find.uploadLink(i), map: find.mapLinks([i, i])})),
  overlaps: images.map(i => boxes.map(b => find.overlap(i.geometry, b))),
  oam: await Promise.all(oam.map(features => find.findOnOam(images[0], async () => ({features})))),
  links: links.map(find.catalogUrl),
};
console.log(JSON.stringify(answers));

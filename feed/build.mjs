// Writes the feed that tells people about new disasters. GitHub runs it, see .github/workflows/feed.yml.
// seen.json has the disasters that were announced already. disasters.xml is made from it.
import {readFileSync, writeFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import * as find from "../web/find.js";

const PAGE = "https://adiatmad.github.io/stac-browser-wrapper/";
const SOURCES = {Planet: [find.PLANET_ROOT, find.planetEvents], Vantor: [find.VANTOR_ROOT, find.vantorEvents]};
const file = name => fileURLToPath(new URL(name, import.meta.url));

/** The names come from other people's catalogs, so everything is escaped. */
const xml = text => String(text).replace(/[^\t\n\r\x20-\uD7FF\uE000-\uFFFD\u{10000}-\u{10FFFF}]/gu, "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);

/** Adds the disasters that are new. One without images is asked again next time: there is nothing to map yet. */
export async function update(seen, getJson, now) {
  const failed = [], first = !seen.length, known = new Set(seen.map(e => e.url)), lists = {};
  await Promise.all(Object.entries(SOURCES).map(async ([name, [url, read]]) => {
    try { lists[name] = read(await getJson(url)); if (!lists[name].length) throw new Error("The list is empty."); } catch (error) { failed.push(`${name}: ${error.message}`); }
  }));
  const added = [];
  for (const event of find.eventList(lists).filter(e => !known.has(e.url))) {
    const loaded = await find.loadImages(event.url, getJson), images = loaded.images.filter(i => i.file);
    if (!images.length) continue;
    const count = phase => images.filter(i => i.phase === phase).length;
    added.push({...event, since: now, text: find.countText(images.length, count("PRE"), count("POST")) + (loaded.more || loaded.failed.length ? ", and maybe more" : ""), ...(first && {first})});
  }
  return {seen: [...added, ...seen], added, failed};
}

export function feed(seen) {
  const items = seen.slice(0, 50).map(e => `<item><title>${xml(`Images of ${e.label}`)}</title><link>${xml(`${PAGE}#event=${encodeURIComponent(e.url)}`)}</link><guid isPermaLink="false">${xml(e.url)}</guid><pubDate>${new Date(e.since).toUTCString()}</pubDate><description>${xml(`${e.text}. Open the page to copy one link for Tasking Manager, iD or JOSM.${e.first ? " This disaster was already there when the feed started." : ""}`)}</description></item>`);
  return `<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>New disaster images from Planet and Vantor</title><link>${PAGE}</link><description>Tells you when Planet or Vantor share images of a new disaster.</description><ttl>60</ttl>\n${items.join("\n")}\n</channel></rss>\n`;
}

async function fromInternet(url) {
  for (let attempt = 1; ; attempt++) {
    try {
      const answer = await fetch(url, {signal: AbortSignal.timeout(30000)});
      if (!answer.ok) throw new Error(`error ${answer.status}`);
      return await answer.json();
    } catch (error) {
      if (attempt === 4) throw error;
      await new Promise(next => setTimeout(next, attempt * 5000));
    }
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const result = await update(JSON.parse(readFileSync(file("seen.json"), "utf8")), fromInternet, new Date().toISOString());
  if (result.added.length) {
    writeFileSync(file("seen.json"), JSON.stringify(result.seen, null, 1) + "\n");
    writeFileSync(file("disasters.xml"), feed(result.seen));
  }
  for (const e of result.added) console.log(`New: ${e.label}. ${e.text}`);
  if (!result.added.length) console.log("No new disasters.");
  // A red run sends the owner a mail. Scheduled runs only do that in a few hours of the day, so one outage doesn't fill the mailbox.
  if (result.failed.length) {
    console.error(`Did not load. ${result.failed.join("; ")}`);
    if (process.env.GITHUB_EVENT_NAME !== "schedule" || new Date().getUTCHours() < 6) process.exitCode = 1;
  }
}

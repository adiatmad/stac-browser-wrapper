import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import {feed, update} from "../../feed/build.mjs";
import * as find from "../../web/find.js";

const docs = JSON.parse(readFileSync(new URL("real.json", import.meta.url), "utf8"));
const getJson = without => async url => { if (!(url in docs) || url === without) throw new Error("gone"); return docs[url]; };
const quiet = {url: "https://x.org/a", label: "Old", since: "2026-01-01T00:00:00.000Z", text: "1 image"};

test("a new disaster is announced one time, with its images", async () => {
  const one = await update([quiet], getJson(), "2026-12-26T00:00:00.000Z");
  assert.deepEqual(one.failed, []);
  const tanzania = one.added.find(e => e.label.includes("Tanzania"));
  assert.match(tanzania.text, /^1 image: 1 after/);
  assert.equal(tanzania.first, undefined);
  assert.equal(one.seen.at(-1), quiet);
  // The other disasters of the saved list have no images here, so they wait.
  assert.ok(one.added.length < find.eventList({Planet: find.planetEvents(docs[find.PLANET_ROOT]), Vantor: find.vantorEvents(docs[find.VANTOR_ROOT])}).length);
  assert.deepEqual((await update(one.seen, getJson(), "2026-12-27T00:00:00.000Z")).added, []);
});

test("when one provider is down, the other is still announced", async () => {
  const {added, failed} = await update([quiet], getJson(find.PLANET_ROOT), "2026-12-26T00:00:00.000Z");
  assert.ok(added.length && added.every(e => e.label.endsWith("Vantor")));
  assert.deepEqual(failed, ["Planet: gone"]);
});

test("the feed opens the right disaster and escapes names", async () => {
  const text = feed([{...quiet, url: "https://x.org/a?b=1&c=2", label: "A <b> & \"C\""}, {...quiet, first: true}]);
  assert.ok(text.includes("<title>Images of A &lt;b&gt; &amp; &quot;C&quot;</title>"));
  const link = text.match(/<item>.*?<link>(.*?)<\/link>/)[1].replaceAll("&amp;", "&");
  assert.equal(new URLSearchParams(new URL(link).hash.slice(1)).get("event"), "https://x.org/a?b=1&c=2");
  assert.equal(text.match(/already there when the feed started/g).length, 1);
  assert.match(text, /<pubDate>Thu, 01 Jan 2026 00:00:00 GMT<\/pubDate>/);
});

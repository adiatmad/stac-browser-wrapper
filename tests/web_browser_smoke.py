"""Uses the emergency page in a real browser. Every answer is saved in real.json, so no internet is needed."""
from __future__ import annotations

import functools
import http.server
import json
import re
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DOCS = json.loads((ROOT / "tests/web/real.json").read_text(encoding="utf-8"))
HEADERS = {"Access-Control-Allow-Origin": "*"}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def main() -> None:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    home = f"http://127.0.0.1:{server.server_port}/"
    waiting: list = []  # questions to OpenAerialMap that have no answer yet
    state = {"hold": True, "map service": False}

    def answer(route):
        url = route.request.url
        if url.startswith(home):
            route.continue_()
        elif url in DOCS:
            route.fulfill(json=DOCS[url], headers=HEADERS)
        elif "openaerialmap/items" in url and state["hold"]:
            waiting.append(route)
        elif "openaerialmap/items" in url:
            route.fulfill(json={"features": [], "links": []}, headers=HEADERS)
        elif "/stac/search" in url and state["map service"]:
            ids = parse_qs(urlsplit(url).query)["ids"][0].split(",")
            route.fulfill(json={"features": [{"id": i} for i in ids]}, headers=HEADERS)
        else:
            route.abort()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_context(service_workers="block").new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", answer)
        page.goto(home)
        event = page.locator("#event")
        tanzania = page.locator("#event option", has_text="Tanzania").first.get_attribute("value", timeout=15_000)

        def open_event():
            event.select_option(tanzania)
            expect(page.locator("#images li")).to_have_count(1, timeout=15_000)

        open_event()
        expect(page.locator(".state")).to_contain_text("Checking OpenAerialMap")
        expect(page.locator("#map-links")).to_contain_text("Could not check", timeout=15_000)

        # The person opens the same disaster again while the first check is still running.
        event.select_option("")
        expect(page.locator("#results")).to_be_hidden()
        state["map service"] = True
        open_event()
        state["hold"] = False
        page.wait_for_timeout(300)
        for route in waiting:
            route.fulfill(json={"features": [], "links": []}, headers=HEADERS)
        expect(page.locator(".state")).to_contain_text("Not found on OpenAerialMap", timeout=10_000)
        expect(page.locator("#map-links")).not_to_contain_text("Could not check", timeout=10_000)
        expect(page.locator("#map-links input").first).to_have_value(re.compile("^https://"))
        assert not errors, errors
        browser.close()
    server.shutdown()
    print("The emergency page works after a disaster is opened twice.")


if __name__ == "__main__":
    main()

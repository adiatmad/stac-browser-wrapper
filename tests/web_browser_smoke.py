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


API = "https://api.example.org/v1/"
SEARCH = API + "search?bbox=1%2C2%2C3%2C4&limit=100"
IMAGE = {"type": "Feature", "id": "one", "bbox": [1, 2, 3, 4], "properties": {"datetime": "2026-01-02T00:00:00Z"}, "assets": {"visual": {"href": "https://api.example.org/one.tif"}}}
MORE = {
    API: {"links": [{"rel": "search", "href": "search"}]},
    SEARCH: {"type": "FeatureCollection", "features": [IMAGE], "links": [{"rel": "next", "href": SEARCH + "&page=2"}]},
    SEARCH + "&page=2": {"type": "FeatureCollection", "features": [IMAGE | {"id": "two"}]},
    "https://raw.githubusercontent.com/opengeos/geospatial-data-catalogs/master/stac_catalogs.json": [{"title": "Example <b>API</b>", "url": API, "access": "public", "isPrivate": False, "isApi": True}],
}
FOLDER = "<ListBucketResult><IsTruncated>false</IsTruncated><Contents><Key>x/a &amp; b.tif</Key><LastModified>2026-01-01T00:00:00Z</LastModified><Size>2048</Size></Contents></ListBucketResult>"
PATH = r"D:\maps\a.tif"
REPORT = {"description": PATH, "driverShortName": "GTiff", "size": [100, 100], "geoTransform": [1, 0.1, 0, 5, 0, -0.1], "wgs84Extent": {"coordinates": [[1]]},
          "bands": [{"band": i + 1, "type": "Byte", "colorInterpretation": c} for i, c in enumerate(("Red", "Green", "Blue"))]}


def other_screens(page) -> None:
    """The other tools: search a catalog, a public folder, a file on the computer, an own map service."""
    page.click("nav >> text=Other catalogs")
    page.click("text=Find a public catalog")
    page.get_by_role("button", name="Open Example <b>API</b>").click()
    page.get_by_label("Area").fill("1,2,3")
    page.get_by_role("button", name="Search", exact=True).click()
    expect(page.locator(".panel .problem")).to_contain_text("four numbers")
    page.get_by_label("Area").fill("1,2,3,4")
    page.get_by_role("button", name="Search", exact=True).click()
    expect(page.locator("#images li")).to_have_count(2, timeout=10_000)
    page.get_by_label("Link of the map service").fill("https://t.org/{z}/{x}/{y}.png")
    page.click("text=Make the links")
    expect(page.locator("#own-map-links input").last).to_have_value("tms:https://t.org/{zoom}/{x}/{y}.png")

    page.click("nav >> text=Public S3 folder")
    page.click("text=Show the files")
    expect(page.locator(".rows li")).to_contain_text("a & b.tif")
    expect(page.locator("#results")).to_be_hidden()

    page.click("nav >> text=File on your computer")
    page.get_by_label("Full path").fill(PATH)
    for crs, verdict in ((None, "Don’t upload this file yet"), ({"wkt": "x"}, "This file is ready")):
        page.get_by_label("Report", exact=True).fill(json.dumps(REPORT | {"coordinateSystem": crs}))
        page.get_by_label("File size in bytes").fill("48,210")
        page.click("text=Check the file")
        expect(page.locator("#tool h3", has_text=verdict)).to_be_visible()
    expect(page.locator("body")).not_to_contain_text(re.compile("undefined|NaN|false"))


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
        elif url in DOCS or url in MORE:
            route.fulfill(json=(DOCS | MORE)[url], headers=HEADERS)
        elif "list-type=2" in url:
            route.fulfill(body=FOLDER, headers=HEADERS)
        elif "/stac/search" in url and "bbox=" in url and state["hold"]:
            waiting.append(route)
        elif "/stac/search" in url and "bbox=" in url:
            route.fulfill(json={"features": [], "links": []}, headers=HEADERS)
        elif "collections=vantor-opendata" in url:
            route.fulfill(json={"features": []}, headers=HEADERS)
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
        # The link is the main job of the page, so it comes before the images.
        assert page.locator("#map-links").bounding_box()["y"] < page.locator("#images").bounding_box()["y"]
        # Vantor's link is there at once, and a note says that HOT has none of these images yet.
        event.select_option(page.locator("#event option", has_text="Vantor").filter(has_text="Indonesia").get_attribute("value"))
        expect(page.locator("#map-links")).to_contain_text("The map stays empty until HOT adds them", timeout=15_000)
        expect(page.locator("#map-links input").first).to_have_value(re.compile("/vantor-opendata/.*ids=103001011748BA00&"))
        open_event()
        page.click("text=Get an alert for new disasters")
        expect(page.locator("#follow-link input")).to_have_value(home + "feed/disasters.xml")
        other_screens(page)
        page.click("nav >> text=Disasters")
        expect(page.locator("#images li")).to_have_count(1, timeout=15_000)
        assert not errors, errors
        browser.close()
    server.shutdown()
    print("The page works: a disaster opened twice, a catalog search, a public folder, a local file and an own map service.")


if __name__ == "__main__":
    main()

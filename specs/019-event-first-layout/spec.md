# Feature Specification: Event-First Layout

**Status:** In review
**Supersedes:** the page structure in specs 007, 011, 013 and 014. Their safety rules still apply.

## Problem

The page was organised by technology (STAC, S3), not by the mapper's job. In a walk-through of the live app on 2026-12-22:
- the first screen had four headings and no visible action;
- selecting "Browse Vantor Open Data events" changed nothing on the visible screen;
- previews were hidden inside closed rows named with image codes;
- the OpenAerialMap upload link was about 2,000 px down, in the second tab.

## User outcome

A mapper chooses a disaster, sees its images, checks for duplicates and opens the upload form.

## Acceptance criteria

1. The first screen has one title and one main control: a searchable list of Planet and Vantor events, newest first.
2. Choosing an event loads its images. No separate "open" step.
3. Each usable image is a card with preview, capture date, before/after label, duplicate status, cloud cover and license.
4. "Open upload form" is on the card. Nothing is uploaded or published automatically.
5. A failed or incomplete duplicate check is never shown as "Not found". Failed checks can be retried.
6. At most 12 cards appear at first; "Show more" adds the rest.
7. Every earlier tool remains, under "More tools" or the "Use in mapping tools" and "Raw links" tabs.
8. The chosen event survives a visit to another tab.
9. No horizontal overflow at 375 px, and cards stack in reading order.

## Decisions

- Dark theme and libraries are unchanged. No global CSS. Previews use one inline style because `st.image` cannot give images of different shapes the same height.
- Previews are fitted, not cropped, so the whole scene and its clouds stay visible.
- The extra "OAM Preflight" page only points to the main app, so the sidebar menu is hidden. Its URL still works.

## Not included

- Faster loading of large events: 164 images took 27 seconds in the live app.
- Testing with real mappers.

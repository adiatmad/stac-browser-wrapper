# Feature Specification: Workbench UI Polish

**Status:** Revised implementation; verification pending  
**Branch:** `fix/workflow-navigation-no-cards`  
**Baseline:** `main` at request time

## Outcome
Make the two workflow destinations and the local-preparation sequence easier to scan, without forcing a theme or changing technical behavior.

## Design
- Preserve native Streamlit styling and existing shadcn Components V2.
- Keep the existing two workflow tabs and conditional rendering.
- Add a concise product description and clarify local-first scope.
- Use the existing workflow tabs as the only workflow navigation; avoid duplicate bordered summary cards.
- Show a concise description for the active workflow only, keeping navigation compact and contextual.
- In Local preparation, present a numbered three-stage preflight in separate bordered cards.
- Group the command-generation area and report-submission form as distinct task panels.
- Group source-mode selection and add one short instruction to clarify its purpose.
- Use border containers and native headings/captions; no injected CSS, fonts, palette, dependencies, or custom frontend.
- Keep copy practical, avoid decorative hero/graphics, and preserve mobile reflow.

## Acceptance criteria
1. Title/description tell users the app supports imagery discovery, inspection, and mapping/OAM handoffs.
2. Workflow navigation appears once, without redundant summary cards; the active discovery workflow has a concise contextual description.
3. Local preparation shows a numbered three-stage preflight before its path input, with distinct command and report panels.
4. The privacy boundary clearly says raster bytes stay on the user's computer and that pasted reports may contain sensitive paths/metadata.
5. Source choices are visually grouped and explained without changing their widget key or options.
6. No global CSS, new dependency, external request, widget-key change, or workflow behavior change.
7. Browser smoke checks verify the active workflow description and ensure the redundant summary-card headings are absent.
8. Browser smoke checks verify the three stages at desktop and mobile widths and retain no-overflow checks; unit tests and desktop/mobile browser smoke checks pass. Screenshots are reviewed where artifacts are available.

## Non-goals
- Rework the discovery flow or OAM validation logic.
- Change source-selection options, network behavior, STAC discovery, map filtering, duplicate checks, export, or publication.
- Add new theme colors, custom CSS, animation, fonts, or framework.

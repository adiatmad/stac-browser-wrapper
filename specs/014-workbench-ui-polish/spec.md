# Feature Specification: Workbench UI Polish

**Status:** Revised for calmer visual design  
**Branch:** `feat/planet-disaster-catalog-navigation`

## Outcome
Make the workbench easier to scan and more comfortable for extended desktop use while retaining a responsive, usable mobile layout. The product is a practical geospatial tool, not a marketing landing page.

## Design direction
- Use a restrained dark theme: near-black page background, charcoal content surfaces, high-contrast readable text, and one muted teal action color.
- Keep visual hierarchy content-led: clear page and section headings, consistent 4/8px spacing rhythm, and readable line lengths.
- Make the active workflow unmistakable with a prominent section heading directly below the workflow tabs: “Discover imagery & map” or “Prepare local imagery”.
- Prefer native Streamlit controls and metrics over decorative cards and custom component styling.
- Remove unnecessary borders around source selection, the three-stage preflight, and report/command panels; use headings and whitespace to group tasks.
- Keep one primary action per task area; secondary actions remain visually quiet.
- Avoid gradients, saturated panels, repeated outlined cards, heavy shadows, decorative animation, and dense blocks of helper text.
- Use neutral inline guidance for privacy information; reserve warning treatment for actual risk or failure.
- Preserve existing workflow names, widget keys, source choices, map behavior, and OAM safety boundaries.
- Errors must explain what failed, whether results are partial, and how to recover. Failed network requests must offer an explicit retry.

## Accessibility and responsive behavior
- Maintain readable text contrast (WCAG AA target of 4.5:1 for normal text).
- Keep labels visible; do not rely on placeholders as labels.
- Allow long URLs and identifiers to wrap without clipping.
- Preserve native keyboard focus and control semantics.
- Keep the layout usable at desktop and narrow mobile widths without horizontal overflow.
- Use concise headings that wrap naturally without creating unnecessarily tall mobile sections.

## Acceptance criteria
1. The page uses a calm, low-saturation dark theme with a near-black background, clear high-contrast text, and a single muted teal accent.
2. Discovery metrics use a consistent native visual treatment rather than visually dominant dashboard cards.
3. Source-mode and STAC source selection are grouped without redundant bordered panels.
4. Each workflow has a prominent, descriptive section heading below the tabs; local preparation retains an unboxed three-stage overview and quieter privacy guidance.
5. Existing workflow tabs, source choices, widget keys, map interactions, and OAM handoff behavior remain unchanged.
6. Failed STAC requests are explained with a visible retry path and an expandable list of affected URLs.
7. Desktop and mobile browser smoke checks pass, including no horizontal overflow.
8. Existing unit tests and the UI smoke suite pass.

## Non-goals
- Rebuild the application in another frontend framework.
- Add a component library, fonts, icon package, animation system, or runtime dependency.
- Change discovery limits, source licensing, map filtering, duplicate checking, export, or publication behavior.

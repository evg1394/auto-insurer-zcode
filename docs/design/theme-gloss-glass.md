# Theme system: Standard and Gloss / Glass

## Product decision

AutoInsurer uses one shared application and one set of workflows. Visual themes must not fork business logic, forms, routes, or authorization.

- **Theme 1 — Standard:** current light interface and the default for new browser profiles.
- **Theme 2 — Gloss / Glass:** premium dark graphite/navy interface, restrained blue light, translucent surfaces, soft gradients, and rounded controls.

## User controls

The appearance panel is available from the sidebar on the dashboard and clients page. Preferences are stored in browser local storage and apply across pages in that browser:

- Theme: Standard or Gloss / Glass.
- Accent: electric blue, mint, amethyst, or soft gold.
- Animated background: on/off.

The system's `prefers-reduced-motion` setting overrides background animation for accessibility. Motion must remain decorative and must never carry essential information.

## Design tokens and usability

Gloss / Glass starts from graphite `#111522`, navy surfaces, blue `#668CFF`, mint `#75E0C0`, burgundy `#A84D70`, and pastel gold `#E9D58B`. Accent selection exposes blue, mint, amethyst, and gold. Status chips use a separate semantic palette: blue for new/in-progress, mint for successful/offered, gold for pending/expiring, burgundy for refused/cancelled, and violet for calculation. Status labels remain visible so meaning never depends on color alone.

- Preserve contrast and readable table/form surfaces; glass effects are secondary to legibility.
- Keep status meaning clear in text as well as color.
- Keep all controls functional when animation is disabled or unsupported.
- Prefer short, subtle transitions; honor reduced-motion preferences.
- Do not show logos for integrations until those integrations actually exist and are configured.
- The first visual polish increment also refines dashboard metrics, task panels, client table rows, forms, focus states, and semantic status chips, and introduces responsive layouts for tablet/mobile widths. The client directory additionally offers a persistent table/card view switch so agents can choose a dense list or spacious client tiles. Messaging, true draggable pipeline cards, and deeper client-card redesign remain follow-up milestones.

## Implementation scope

The initial increment adds a CSS-token-based opt-in theme, appearance controls on the existing dashboard and clients page, and local persistence. The visual polish increment extends the shared tokens across existing screens, makes the appearance control available on narrow layouts, and applies semantic colors to dynamically rendered status chips. Standard remains the default. Future pages should include the shared theme script and appearance entry/panel (or move them to a shared base template when the templates are consolidated).

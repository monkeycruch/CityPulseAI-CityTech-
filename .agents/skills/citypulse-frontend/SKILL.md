---
name: citypulse-frontend
description: Maintain the local CityPulse dashboard and its read-only API contracts.
---

Start with the relevant section of [the local demo guide](../../../docs/local-demo.md). The catalog pins two November summaries, the combined evaluation and local TIGER geography. The API exposes archived values through allowlisted cohort IDs, bounded pages and selection-bound cursors. Preserve nulls for unscored reports, the original borough for DIR, explicit unavailable-ratio reasons and independent hazard/emergency flags.

Choose files by surface:

- [Catalog](../../../demo_api/catalog.py) and [routes](../../../demo_api/main.py) for provenance, serialization and list/detail behavior. Keep the default binding on loopback. Clients select IDs, never filesystem paths.
- [Page shell](../../../demo_ui/index.html), [styles](../../../demo_ui/dashboard.css) and [controller](../../../demo_ui/dashboard.js) for layout and interaction. Reuse the existing navigation, responsive panels, palette, tier labels and keyboard-accessible incident list. Render source text with DOM text nodes; retain the same-origin CSP and historical-development labeling.
- [Map renderer](../../../demo_ui/map.js) for local canvas geometry, selection and tier filtering. Excluded rows remain available through the backlog. Keep tiles, scripts, styles and fonts local.

Prefer a focused extension of existing components. Consult [API tests](../../../tests/test_demo_api.py) or [browser acceptance](../../../tests/demo_browser.mjs) for the behavior being changed. Use the citypulse-testing skill to verify it.

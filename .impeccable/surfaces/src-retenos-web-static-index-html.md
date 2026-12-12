---
version: 1
slug: "src-retenos-web-static-index-html"
primary_target: "src/retenos/web/static/index.html"
related_targets: ["src/retenos/web/static/app.js","src/retenos/web/static/styles.css"]
---

# Retenos web UI

Scope: the whole local web app (library, document overview, card study, review, summary reader, card editor, export). Mode: Operate (the summary reader is a Read sub-surface).

Audience: self-learners and students reviewing material their agent prepared, at a desk by day and at night. Task: review due cards, step through a deck, reread summaries. Constraints: offline (self-hosted fonts), no build step, keyboard-first. Must keep: the document-grouped navbar, Next/Previous flow, card flip, and all keyboard shortcuts. Must avoid: gamification, generic SaaS, decorative noise, sterility.

## Direction contract

THESIS: Study as departures. Every card is a pass with fixed segments and every queue is a gate board ranked by due time. It refuses the category default of a centered white card on a grey SaaS shell.

OWN-WORLD: Ink rail #0B0D10 and slate board #1C2127 in both themes. Ground is the light panel #E6E8EB with white pass surfaces, or ink by night. Steel #6B7178 for secondary text. Alert yellow #FFD400 is reserved for change: due now, lapsed, rescheduled, the active row. Barlow Condensed for gate-scale numerals and headings, JetBrains Mono uppercase for labels and tabular data, Barlow for reading text. Square-shouldered 6px corners, hairline segment rules, and one small scan block per pass as the only texture.

STORY: The visitor sees what is due and where they are in a deck at a glance, believes every card is traceable to its page, then flips, grades and moves on.

FIRST VIEWPORT: Ink nav rail on the left, grouped by document (Flashcards and Summaries subgroups). The centre holds the card as a segmented boarding pass: a segment strip (SOURCE, DUE, SEQ, STATE), the question, and a stub carrying the page locator at gate scale. Previous, the counter and Next sit below it. On the right is the slate board listing the deck or queue, with the active row lit in yellow.

FORM: Challenger "Departure Board" (catalog vernacular-ephemera-boarding-pass-and-gate-board), chosen by the user over the assigned Leitner Box. seed:66318652d4bd5654. Signature move: grading reranks the card's row on the board in place, and it stays lit with its new due time until the next card.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

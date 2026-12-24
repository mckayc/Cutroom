# Product info playbook

Purpose: one `product.md` per project and consistent folder naming, keyed by ASIN.

## Software

- No pipeline script yet. Written by hand or by Claude (cloud) when McKay asks.
- Sources: McKay's Product Reviews Google Sheet (read only), packaging, and the Amazon listing checked in a browser.

## Folder naming

New projects: `YYYY-MM-DD - Brand Model - ASIN`.
Never rename a folder after editing starts. It breaks Resolve media links.
For existing folders, record the ASIN and any old names as aliases in `_ai/project.md`.

## product.md contents

Use `templates/project/_ai/product.md`. Every fact carries a date and source.
Amazon prices and listings change, and Amazon blocks automated reads at times.
Record what was verified, when, and from where. Mark the rest unverified.

## Sources, in order

1. McKay's Product Reviews sheet: product URL in column B, ASIN formula in column F.
   Never type into column C or F. They are formula columns. Never edit the sheet without approval.
2. The product packaging and manual in hand.
3. The Amazon listing, checked by a human or browser when needed.

## Status

Playbook written 2026-12-14. Automation built after the test project.

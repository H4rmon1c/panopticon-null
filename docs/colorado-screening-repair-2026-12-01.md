# Screening repair — mixed native/image pages — December 1, 2026

Documented failure family: [private page OCR POC](colorado-private-page-ocr-poc.md)
states that the whole-document extractor “returns as soon as it finds any native
text, skipping OCR for other pages”, and its multi-page OCR acceptance “checks
only aggregate nonempty output.” The synthetic fixtures reproduce both:
`fixtures/pdf/mixed-native-image.pdf` (page 1 native text, page 2 image-only
with **FLOCK SAFETY CAMERAS**) and `fixtures/pdf/empty-ocr-page.pdf` (a page with
no OCR words).

This is a **screening** defect, not a fetch defect. It could turn an incomplete
screen into `complete` and eventually into a no-match.

## Repair

`crates/pnull-ingest/src/lib.rs`:

1. `extract_pdf` no longer returns `Complete` when *any* page has native text.
   It requires every expected page to exist in the native map **with nonempty
   words**. Otherwise, if OCR is enabled it OCRs the whole document; if OCR is
   disabled it returns `scanned_pdf_ocr_disabled` (the existing retry-eligible
   code) instead of a false complete.
2. `ocr_pdf_range` now returns `ocr_empty_page` for the first page that produces
   no OCR words. A blank result is treated as an unresolved page, matching the
   POC rule that “a legitimately blank page is unresolved, too.” No aggregate
   nonempty text can mask it.

OCR remains bounded to 20 pages, one page at a time, inside the existing
Bubblewrap sandbox. No sandbox bypass was added.

## Tests added (ignored locally, run by CI)

In `crates/pnull-ingest/tests/real_sandbox_pdf.rs`:

- `mixed_native_and_image_pdf_is_ocrd_on_every_page` — expects
  `CompleteWithOcr`, two page maps, every map nonempty, and the image-only
  phrase `FLOCK SAFETY CAMERAS` recovered.
- `blank_page_ocr_fails_closed_in_the_real_sandbox` — expects `Failed` with
  `ocr_empty_page`, never `CompleteWithOcr`.

Before/after on the documented fixtures:

| Fixture | Before | After |
| --- | --- | --- |
| `mixed-native-image.pdf` | native-only `Complete`; image page never screened (legacy POC run: `state:no_match`) | `CompleteWithOcr`; both pages rendered; phrase recovered |
| `empty-ocr-page.pdf` | aggregate text from other pages could accept the screen | `Failed` / `ocr_empty_page`; no page result |
| `scanned-sixth-page` six-page packet | existing test expected six nonempty pages | unchanged: still `CompleteWithOcr`, six nonempty maps |
| pure native PDF | `Complete` | unchanged: `Complete` only when every page has native words |

## Supported-environment command

```sh
nix develop --command cargo test -p pnull-ingest --test real_sandbox_pdf -- --ignored --nocapture
```

This is the exact command run by `ci.yml` step “Real sandbox extraction
(Bubblewrap + Poppler)”. CI also enables unprivileged user namespaces with
`sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`; the sandbox stays
enabled.

The `Public terminal` workflow previously failed its Python sandbox probe
because it did not install Bubblewrap. It now installs `bubblewrap` and
`poppler-utils` and enables user namespaces before the provenance tests, so that
probe runs instead of failing or skipping.

## Separation from the real backlog

The real checked-in backlog is unchanged: **28,884 document screens failed or
incomplete** across 558 attempts, **1,836 redirected**, **0 reported
screened**, and **0 bodies with complete screening**. No live collection ran.
Fixture results are fixture results; they are not a reclassification of the
private backlog.

## Operator bounded rerun

Prerequisites: the private research store, a `pnull` built with Poppler,
Bubblewrap, and English Tesseract data (`PNUL_TESSDATA_DIR` under `/usr` or
`/nix/store`), and the existing source reviews (which expire
**2026-12-09T22:30:23Z**).

```sh
python3 scripts/colorado-research.py --data-dir /private/panopticon-research \
  screen-documents --pnull-bin /absolute/path/to/pnull --retry-errors --ocr --limit 300
python3 scripts/colorado-research.py --data-dir /private/panopticon-research \
  ocr-saved --pnull-bin /absolute/path/to/pnull --limit 30 --workers 2
python3 scripts/colorado-research.py --data-dir /private/panopticon-research \
  export --output /absolute/staging/public/research-signals.json \
  --assets-dir /absolute/staging/research-portraits
```

Collect before/after: `documents_failed`, `documents_redirected`,
`documents_screened`, `ocr_empty_page` count, `CompleteWithOcr` count, per-document
page-map counts, and the number of documents that become a complete no-match.
A document may be called no-match only when every expected page has a nonempty
map; otherwise it remains `error`/incomplete. Preserve the prior public snapshot
until the rerun is reviewed.

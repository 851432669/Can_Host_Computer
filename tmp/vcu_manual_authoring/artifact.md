# 参考 Word 模板提炼合同

## Reference

- Retained reference: `D:\Work\July\7.22\Can\Local\VCU3.0刷写上位机_使用说明书.docx`
- SHA-256: `27626662E63B7C4ACA234BD66530D32F515361519B3811B30B81D929EEC981A5`
- Extended properties: 29 pages, 1099 words, WPS Office 12.1 generator metadata.
- Structure: 8 sections, 451 paragraph records, 2 revision-history tables, 48 media files.
- Evidence: `reference_paragraphs.json`, `reference_styles.json`, `reference_tables.json`,
  `reference_package.json`, `reference_media.json`, `reference_summary.json`,
  `reference_banner.jpeg`, and the document-skill audits under this task directory.
- Render status: the packaged renderer cannot render the retained reference because LibreOffice is
  not installed. Word COM was also unavailable from the sandboxed logon session. Layout evidence is
  therefore structural plus the source document's own page metadata; this limitation must be
  re-evaluated for the final document.

## Page system

- Page size throughout: A4 portrait, 8.271 × 11.694 in.
- Cover sections 1–2: left 0.972 in, right 0.889 in, top 1.347 in, bottom 0.194 in;
  header/footer distances 0.5 in; `different_first_page=True`; continuous section starts.
- Revision/contents section 3: left 0.972 in, right 0.889 in, top 0.931 in, bottom 0.806 in;
  header 0.791 in, footer 0.675 in; new-page section start.
- Main text sections 4–8: left 0.972 in, right 0.889 in, top approximately 1.014 in,
  bottom 0.806 in; header 0.599 in, footer 0.675 in; new-page section starts.
- Authoring simplification allowed by the approved specification: preserve the dual-cover visual
  separation and use one consistent A4 main-body section after the front matter. Additional chapter
  page breaks are allowed without reproducing all eight source section boundaries.
- First-page header differences are used only for covers. Main pages use recurring header and footer.

## Typography

- Source fonts are almost entirely `宋体`; `黑体` appears for Chinese hierarchy. The reconstructed
  document shall use `宋体`/SimSun for Chinese body, `Arial` for English body and UI labels, and
  `黑体`/SimHei for Chinese headings. This is a controlled readability deviation because the source's
  English text also inherits 宋体.
- Source `Normal`: 11 pt.
- Source `Body Text`: 10.5 pt.
- Source `Heading 1`: 26 pt, centered; used for cover title, not body chapters.
- Source `Heading 2`: 22 pt, bold, centered, 11.35 pt before; used for revision-history title.
- Source `Heading 3`: 10.5 pt, bold; used for lower-level requirements headings.
- Source `List Paragraph` and TOC 1/2/3 use 13.6 pt before and approximately 10.5 pt text.
- Source `Header`: 9 pt, centered.
- New manual roles derived from the source:
  - Cover title: 26 pt SimHei/Arial, centered.
  - Cover English subtitle: 20 pt Arial, centered.
  - Chapter heading: 16 pt SimHei + Arial, bold, left, page break before.
  - Section heading: 13 pt SimHei + Arial, bold, left, keep with next.
  - Subsection heading: 11 pt SimHei + Arial, bold, left, keep with next.
  - Chinese body: 10.5 pt SimSun, 1.25 line spacing, justified.
  - English body: 9.5 pt Arial, 1.15 line spacing, justified, muted dark gray.
  - Caption: 9 pt SimSun/Arial, centered, keep with previous.
  - Code/path: 9 pt Consolas, left.
- Body headings must use real `Heading 1`, `Heading 2`, and `Heading 3` styles. Direct formatting is
  limited to bilingual runs, UI labels, warnings, paths, and captions.

## Lists and tables

- Procedures use real numbered-list paragraph styles; Chinese and matching English text are placed
  in the same numbered step block so each number represents one action.
- Unordered requirements and checklists use real bullet styles; no Unicode bullet characters are
  embedded in body text.
- Source revision tables have five columns: date, version, reviser, revision content, pages.
- Final tables use explicit fixed DXA geometry, allow rows to expand, repeat header rows, vertically
  center cells, and use 100–120 DXA cell margins.
- Table header fill is dark blue-gray with white text; body rows use white and light gray alternating
  fills. This restrained color derives from the blue brand banner rather than introducing a separate
  decorative design.

## Components

- Brand mark: `reference_banner.jpeg`, 408 × 120 px, SHA and package relationship preserved only as
  source evidence. It may be reused as an inline header/cover image; no old product screenshots are reused.
- Cover: large centered bilingual product title, document type, version/date, preparation fields and
  company name. Chinese and English covers remain separate pages.
- Internal marking: `内部文件，禁止外发 / Internal Document — Do Not Distribute` appears on the
  cover and in the recurring main-page header.
- Header: left-aligned scaled Wisdom Motor brand image, right-aligned internal marking, bottom rule.
- Footer: document short title at left, version in the center, live `PAGE` field at right.
- Revision history: one bilingual row set is acceptable instead of duplicating full tables when it
  materially improves readability; front-matter titles remain bilingual.
- TOC: real Word TOC field covering Heading 1–3, with `w:updateFields=true`. A short instruction below
  the TOC tells the reviewer to press `Ctrl+A`, `F9` if cached page numbers have not refreshed.
- Figures: all unavailable screenshots are represented by inline, single-cell placeholder boxes with
  a gray border and pale fill. Each contains `待补截图 / Screenshot pending`, the intended screen and
  key controls. The bilingual caption immediately follows and is kept with the placeholder.
- Callouts: warnings use a red left border/pale red fill; important notes use a blue left border/pale
  blue fill; administrator-only blocks use a dark amber heading and pale amber fill.

## Content flow

1. Chinese cover.
2. English cover.
3. Revision history.
4. Chinese/English TOC and reading guide.
5. Nineteen bilingual chapters approved in the design specification.
6. Appendices with permissions, devices/channels, files, paths, status messages, checklists and glossary.

## Slot map

- Entire old business body is rewriteable because it describes the superseded VCU1.0/VCU2.0 and
  `license.lic` flow.
- Cover design roles, brand image, company name, preparation-field roles, revision-table schema,
  header/footer hierarchy, TOC concept, figure/caption rhythm and A4 geometry are reusable.
- Old screenshots (`word/media/image6.png` through the later screenshot sequence) are remove-only and
  must not appear in the final document.
- Old TOC/PAGEREF/TC/HYPERLINK fields are remove-only; the final manual gets a new TOC field and new PAGE fields.
- Old header/footer floating drawings are replaceable with reliable inline content; the final document
  must contain no `wp:anchor` images.

## Package preservation classification

- Preserve as evidence only: `docProps/*`, source relationships, old screenshot media, old bookmarks,
  old TOC and cross-reference fields.
- Reuse or clone: brand media `word/media/image1.jpeg`, style concepts, theme colors, page geometry,
  revision table schema and paragraph hierarchy.
- Rebuild intentionally: `word/document.xml`, numbering, section breaks, tables, new TOC, new headers,
  new footers, figure placeholders and all product content.
- The final DOCX is produced from a working copy of the retained DOCX so theme, styles and package
  identity are the starting authority; the body and affected relationships are rebuilt through
  python-docx because the new content far exceeds the old slots.

## Fidelity gates

- Reference SHA-256 remains unchanged.
- Final file is recognizably source-derived: A4, dual covers, Wisdom Motor brand, internal marking,
  revision history, bilingual TOC, formal monochrome/blue engineering hierarchy, centered figures and
  page-numbered header/footer system.
- No old product screenshots or obsolete user-flow prose survive.
- No floating images; all figures and brand assets are inline.
- No unexplained font-size reduction below 9 pt.
- Every placeholder has a bilingual caption and intended-capture instruction.
- Every chapter starts on a new page; lower headings stay with following content; tables and callouts do
  not use fixed row heights.
- Fields are marked for update on Word open if automatic field refresh is unavailable.


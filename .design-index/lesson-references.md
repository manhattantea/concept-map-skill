Aliases: lesson references, additional reading, visible URLs, lookup keywords, in-card reference jump

Map:
- SKILL.md :: Mode B -> Step 2 (Generate `lesson`)
- references/schema.json :: card_fields.lesson, lesson_contract
- ../concept-map-gui/app/
  - Markdown link handler -> main.py :: handle_open_link
  - Lesson reader scroll & markdown render -> lesson_reader.py :: render_lesson_reader, preprocess_lesson_markdown

Active:
- Every generated lesson must include a bottom References / Additional Reading section with researched, verified valid URLs and/or canonical textbook citations with exact chapter/section numbers (e.g., *Author (Year). Title, Chapter X, Section Y*), reinterpreting the teaching without copying verbatim [USER].
- Display the full URL visibly (never hide the destination behind opaque anchor text).
- Inline reference links in the lesson body must jump to the bottom References section of the concept card rather than opening external links mid-sentence.
- When a verified link cannot be safely included or risks link rot, provide neutral lookup keywords instead (say "keywords to look up", never name a search engine such as "Google").
- Observed GUI gap: `handle_open_link` in `../concept-map-gui/app/main.py` only intercepts `concept://` and sends all other URLs (including `#anchors`) to `imgui_md.on_open_link_default(url)`; in-card anchor scrolling is not yet implemented in `lesson_reader.py`.

Ruled Out:
- Hiding external URLs behind masked link text — obscures destinations and hurts safety [USER]; re-open only if the GUI adds a verified URL preview or confirmation step.
- Naming a specific search engine (e.g., "Google ...") in fallback lookup suggestions [USER]; re-open only if explicitly requested.

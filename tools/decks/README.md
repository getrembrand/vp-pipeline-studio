# Deck generators

These scripts build the decks in `docs/walkthrough`.

| Output | Script | Content |
| --- | --- | --- |
| `presentation.pptx` | `build.js` | text is inside the script |
| `bekasi-demo.pptx` / `.html` | `build_demo.js`, `build_demo_html.py` | `demo_content.json` |
| `bekasi-stages.pptx` / `.html` | `build_stages.js`, `build_stages_html.py` | `stages_content.json` |

`presentation.html` is edited by hand; the two HTML builders reuse its styles and script.

The PowerPoint scripts need Node with `pptxgenjs` (see `package.json`) and three settings:

```bash
PPTX_SKILL_DIR=<folder holding scripts/apply_theme.js> SHOTS_DIR=../../docs/walkthrough OUT_FILE=out/presentation.pptx node build.js
```

`PPTX_SKILL_DIR` points at the pptx skill of the Claude desktop app, which supplies
`apply_theme.js` and the validator. That file is not part of this repository, so the scripts
do not run on a machine without it. `preview.py` renders a deck to PNGs for checking and
needs LibreOffice and Pillow. The scripts were moved here from a scratch folder and have not
been run from this location.

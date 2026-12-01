# Presentation project

Open `main.tex` in the built-in LaTeX editor. The original style and source remain in `original_supplied.tex`. The updated deck has37slides and preserves the original preamble. All five PNGs sit beside the source for local/Overleaf use. `Presentation_11_11_2026_updated.pdf` is the compiled presentation.

`PROJECT_JOURNEY_STUDY_GUIDE.md` explains each stage, code changes, failures, measurements and likely questions. `slide-map.json` links slides to evidence. Evidence cutoff:1December2026. Current live height override:+1.05m. Quantitative height/accuracy results and the comparison image describe the earlier+1.0m experiment. No new evaluation at1.05m is claimed. A runtime override lasts until restart, so use `PP_INPUT_Z_OFFSET_M=1.05` explicitly to retain it.

The folder name follows the user's requested presentation label, not a verified historical creation date. Run pdfLaTeX twice from this folder, preferably writing temporary files to a separate build directory.

# PDF Searchable Tool

<p align="center"><img src="assets/icon.png" width="140" alt="PDF Searchable Tool icon"></p>

Modern web UI (NiceGUI) that turns scanned PDFs into searchable PDFs. Each
page is rendered to an image, recognized with RapidOCR (PP-OCR models), and an
invisible text layer is written back into a copy of the PDF.

## Why use it

Many PDFs are just pictures of pages: past exam papers downloaded from a
course site, lecture notes exported from slides, scanned book chapters, or
forms filled in on paper. In those files you cannot select text, highlight a
sentence, or jump around with Ctrl+F - the words simply do not exist inside
the file.

This tool adds that missing text as an invisible layer on top of each page.
Nothing visible changes: the layout, fonts and images look exactly the same.
But now:

- A university past paper becomes searchable, so you can press Ctrl+F and jump
  straight to "Bayes theorem" or "normalization" instead of scrolling.
- You can highlight a question and copy it into your notes or a study guide.
- Lecture slides printed to PDF can be quoted in reports without retyping.
- Scanned book chapters and articles can be searched like normal text.

## Features

- Batch processing: add multiple PDFs and start them with one click
- Two files processed in parallel
- Live progress and per-file status cards
- Cancel support for running jobs
- Optional word-spacing fix for better copy & search results
- Fast mode (2x rendering) for roughly double the speed with slightly lower
  accuracy
- Built-in **Self-test** button that checks the environment, packages, fonts,
  output folder, and benchmarks the OCR engine
- Dark / light mode
- The printed pages look identical to the originals; the added text layer
  lets you highlight, copy, and search (Ctrl+F) the words

## Quick start

1. First run: double-click `setup.bat` to create the virtual environment and
   install dependencies (internet required, only once).
2. Double-click `run.bat` - a browser tab opens automatically at
   `http://localhost:8787`.
3. Drag one or more PDFs into the drop zone, or click **Choose PDF files**.
4. Click **Confirm & Start** to begin processing.
5. When a file shows a green **Done** badge, use **Save searchable PDF** to
   download it, or **Open file** to view it directly.

Results are also saved automatically to the `output` folder with
`_searchable` in the name.

Tip: the OCR engine is warmed up in the background after startup, so the first
job starts immediately. For even faster processing, enable **Fast mode** before
adding files.

## Self-test

Click **Self-test** in the top-right corner to run diagnostics. It checks
Python, required packages, the Arial font, the output folder, and runs a tiny
OCR benchmark. The first run can take up to 30 seconds because it loads the
OCR models.

## Stopping the tool

- Click **Quit tool** in the top-right corner and confirm - this stops the
  whole application, not just the browser tab.
- From the command line, double-click `stop.bat`.

## Notes

- Original PDFs are never modified.
- Already-searchable PDFs are copied without a second text layer.
- OCR text can contain small mistakes on low-quality scans.

## More help

- [FAQ.md](FAQ.md) - common questions and troubleshooting
- [DEVELOPMENT.md](DEVELOPMENT.md) - project structure and development guide

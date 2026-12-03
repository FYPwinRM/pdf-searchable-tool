# Development Guide

## Requirements

- Windows 10/11 x64
- Python 3.12

## Setup

```bat
setup.bat   :: create venv + install dependencies (once)
run.bat     :: start the app (opens the browser)
stop.bat    :: stop the background server
```

## Project structure

```
pdf_tool/
├── app.py            # NiceGUI web UI, job queue, per-client state
├── pipeline.py       # OCR pipeline: render -> recognize -> write text layer
├── _launch.py        # entry point; redirects stdout/stderr to tool.log
├── requirements.txt  # Python dependencies
├── setup.bat         # venv creation + dependency install
├── run.bat           # start the app
├── stop.bat          # stop the background process
└── output/           # generated *_searchable.pdf files (git-ignored)
```

## How it works

- `app.py` renders the web UI with NiceGUI and serves it on port 8787.
- Uploads are stored as temporary `.upload_*` files in `output/` until the job
  finishes or is cancelled.
- A worker pool (2 threads) runs `pipeline.make_searchable` per job:
  each page is rendered with pypdfium2, recognized with RapidOCR, and an
  invisible text layer is written with reportlab into a copy of the PDF.

## Useful settings

- `PDF_TOOL_NO_BROWSER=1` - start without opening the browser (handy for
  development or headless testing).
- `tool.log` next to the scripts contains all application output.

## Notes

- The original PDFs are never modified; a new `_searchable` copy is created.
- `venv/`, `output/`, logs, and `_server.pid` are git-ignored.

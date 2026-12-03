# FAQ & Troubleshooting

## The browser does not open after starting

Open `http://localhost:8787/` manually in any browser. The tool runs in the
background; the browser is only a front end.

## `run.bat` says the tool is already running

That means another instance is using the page. Open
`http://localhost:8787/` to use it. To start fresh, run `stop.bat` first.

## Port 8787 is occupied by another program

The app serves on port 8787 by default. If another program holds that port,
close that program or stop the previous instance with `stop.bat`, then run
`run.bat` again. Startup errors are logged in `tool.log`.

## Processing is slow

OCR runs locally on the CPU. Large or image-heavy PDFs take longer. Up to two
files are processed at the same time; queueing more files only starts them as
workers free up. To speed things up:

- Enable **Fast mode** (2x rendering) before adding files - roughly twice as
  fast, with slightly lower accuracy.
- The first job after startup is usually the slowest; the OCR engine is warmed
  up in the background so later jobs start immediately.

## What does the Self-test button do?

It runs diagnostics: Python version, required packages, the Arial font, the
output folder, and a small OCR benchmark with a synthetic image. Run it
whenever something seems broken - failures there point directly at the cause.
The first run takes up to 30 seconds because it loads the OCR models.

## Where are the results saved?

Every finished file is saved to the `output` folder next to the app, named
`<original>_searchable.pdf` (numbered automatically to avoid overwriting).
You can also use **Save searchable PDF** or **Open file** on the result card.

## The recognized text has mistakes

OCR is never perfect, especially on low-quality scans, handwriting, or unusual
fonts. Keep **Fix word spacing** enabled for better copy & search results.

## Nothing happens when I upload a PDF

- Make sure the file is a valid `.pdf` and is not password-protected.
- Check `tool.log` for errors.
- Very large files take time to upload; wait for the progress bar.

## How do I stop the background process?

- Click **Quit tool** in the top-right corner of the page, or
- Double-click `stop.bat`, or
- End `pythonw.exe` (the one located in the `venv` folder) in Task Manager.

## Windows Firewall or security prompts

The app only talks to your own browser on localhost. Allowing the firewall
prompt for private networks is safe and lets the browser connect.

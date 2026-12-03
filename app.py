"""PDF Searchable Tool - modern web UI (NiceGUI)."""
from __future__ import annotations

import os
import json
import queue
import subprocess
import threading
import time
from pathlib import Path

from nicegui import app as nicegui_app, ui

from pipeline import JobCancelled, make_searchable

BASE = Path(__file__).resolve().parent
OUTPUT_DIR = BASE / "output"
FAVICON = BASE / "assets" / "icon.png"
OUTPUT_DIR.mkdir(exist_ok=True)
for _stale_upload in OUTPUT_DIR.glob(".upload_*"):
    try:
        _stale_upload.unlink()
    except OSError:
        pass

_job_queue = queue.Queue()
_waiting_jobs = {}
_all_jobs = {}
_start_buttons = {}
_fix_switches = {}
_fast_switches = {}
_uploads = {}
_trash_disabled = {}
_active_counts = {}
_reserved_outputs = set()


def _safe(fn, *args, **kwargs):
    """Call a UI update without ever raising (client may be gone)."""
    try:
        fn(*args, **kwargs)
    except Exception:
        pass


def _set_status(job, text, color):
    _safe(job["status"].set_text, text)
    _safe(job["status"].props, f"color={color}")


def _job_log(job, message):
    _safe(job["log"].set_visibility, True)
    _safe(job["log"].push, message)


def _phase_text(done, total):
    pages = max(1, (total - 1) // 2)
    if done <= pages:
        return f"Rendering page {done}/{pages}"
    if done <= 2 * pages:
        return f"OCR page {done - pages}/{pages}"
    return "Saving..."


def _open_file(path):
    try:
        os.startfile(path)
    except OSError:
        try:
            subprocess.Popen(["explorer.exe", path])
        except Exception as exc:
            ui.notify(f"Could not open {path}: {exc}", type="negative")


def _client_id():
    client = getattr(ui.context, "client", None)
    return getattr(client, "id", None)


def _on_disconnect(client):
    client_id = getattr(client, "id", None)
    jobs = _waiting_jobs.pop(client_id, [])
    for job in jobs:
        job["cancel"].set()
        try:
            if os.path.exists(job["src"]):
                os.remove(job["src"])
        except OSError:
            pass
    _start_buttons.pop(client_id, None)
    _fix_switches.pop(client_id, None)
    _fast_switches.pop(client_id, None)
    _trash_disabled.pop(client_id, None)
    _uploads.pop(client_id, None)
    _all_jobs.pop(client_id, None)


def _remove_upload_row(client_id, name):
    upload = _uploads.get(client_id)
    if upload is None:
        return
    try:
        if upload.client is None:
            return
        upload.client.run_javascript(
            "(() => { try {"
            "let wrapper = null;"
            "if (typeof mounted_app !== 'undefined') {{"
            "  wrapper = mounted_app.$refs && mounted_app.$refs['r{id}'];"
            "}}"
            "if (!wrapper) {{"
            "  const el = document.getElementById('app');"
            "  const root = el && el.__vue_app__ && el.__vue_app__._instance;"
            "  wrapper = root && root.refs && root.refs['r{id}'];"
            "}}"
            "const q = wrapper && wrapper.$refs && wrapper.$refs.qRef;"
            "if (!q) return;"
            "const f = (q.files || []).find(x => x && x.name === {name});"
            "if (f) q.removeFile(f);"
            "} catch (e) {} })()".format(id=upload.id, name=json.dumps(name))
        )
    except Exception:
        pass


def _set_trash_disabled(client_id, disabled):
    upload = _uploads.get(client_id)
    if upload is None or upload.client is None:
        return
    state = bool(disabled)
    _trash_disabled[client_id] = state
    js = (
        "(() => {{ try {{"
        " let wrapper = null;"
        " if (typeof mounted_app !== 'undefined') {{"
        "   wrapper = mounted_app.$refs && mounted_app.$refs['r{id}'];"
        " }}"
        " if (!wrapper) {{"
        "   const el = document.getElementById('app');"
        "   const root = el && el.__vue_app__ && el.__vue_app__._instance;"
        "   wrapper = root && root.refs && root.refs['r{id}'];"
        " }}"
        " const host = wrapper && wrapper.$el;"
        " if (!host) return;"
        " host.querySelectorAll('[aria-label=\"Remove file\"]').forEach(btn => {{"
        "   btn.disabled = {disabled};"
        "   btn.style.pointerEvents = {disabled} ? 'none' : '';"
        "   btn.style.opacity = {disabled} ? '0.4' : '';"
        "   btn.setAttribute('aria-disabled', {disabled} ? 'true' : 'false');"
        " }});"
        " }} catch (e) {{}} }})()"
    ).format(id=upload.id, disabled="true" if state else "false")
    try:
        upload.client.run_javascript(js)
    except Exception:
        pass


def _remove_job(job, client_id):
    job["cancel"].set()
    for bucket in (_waiting_jobs.get(client_id), _all_jobs.get(client_id)):
        if bucket is not None:
            try:
                bucket.remove(job)
            except ValueError:
                pass
    _update_start_button(client_id)
    _remove_upload_row(client_id, job.get("name"))
    try:
        job.get("card").delete()
    except Exception:
        pass
    for key in ("src", "dst"):
        try:
            if os.path.exists(job[key]):
                os.remove(job[key])
        except OSError:
            pass


def _cancel_job(job):
    job["cancel"].set()
    _set_status(job, "Cancelling...", "warning")
    _safe(job["cancel_btn"].set_visibility, False)
    _job_log(job, "Cancelling...")


def _start_job(job):
    if job.get("started"):
        return
    job["started"] = True
    _safe(job["cancel_btn"].set_visibility, True)
    _set_status(job, "Queued", "warning")
    _job_log(job, "Queued - waiting for a free worker slot")
    _job_queue.put(job)


def _start_all(client_id=None):
    jobs = _waiting_jobs.pop(client_id, [])
    for job in jobs:
        _start_job(job)
    _active_counts[client_id] = _active_counts.get(client_id, 0) + len(jobs)
    _update_start_button(client_id)


def _next_output_path(stem):
    existing = {path.name for path in OUTPUT_DIR.glob(f"{stem}_searchable*.pdf")}
    counter = 1
    while True:
        filename = (
            f"{stem}_searchable.pdf"
            if counter == 1
            else f"{stem}_searchable_{counter}.pdf"
        )
        out_path = OUTPUT_DIR / filename
        if filename not in existing and str(out_path) not in _reserved_outputs:
            _reserved_outputs.add(str(out_path))
            return out_path
        counter += 1


def _on_upload_files_removed(e, client_id):
    payload = e.args or []
    if isinstance(payload, str):
        payload = [payload]
    counts = {}
    for item in payload:
        if isinstance(item, str):
            counts[item] = counts.get(item, 0) + 1
            continue
        items = item if isinstance(item, list) else [item]
        for file_info in items:
            name = None
            if isinstance(file_info, str):
                name = file_info
            elif isinstance(file_info, dict):
                name = file_info.get("name")
            if name:
                counts[name] = counts.get(name, 0) + 1
    for job in list(_all_jobs.get(client_id, [])):
        if counts.get(job.get("name"), 0) > 0:
            counts[job["name"]] -= 1
            _remove_job(job, client_id)


def _uploader_row_names(upload):
    """Return the names currently shown in the uploader, or None on failure."""
    js = (
        "(() => {{ try {{"
        " let wrapper = null;"
        " if (typeof mounted_app !== 'undefined') {{"
        "   wrapper = mounted_app.$refs && mounted_app.$refs['r{id}'];"
        " }}"
        " if (!wrapper) {{"
        "   const el = document.getElementById('app');"
        "   const root = el && el.__vue_app__ && el.__vue_app__._instance;"
        "   wrapper = root && root.refs && root.refs['r{id}'];"
        " }}"
        " const q = wrapper && wrapper.$refs && wrapper.$refs.qRef;"
        " if (!q) return [];"
        " return (q.files || []).map(f => f && f.name).filter(Boolean);"
        " }} catch (e) {{ return []; }} }})()"
    ).format(id=upload.id)
    try:
        return upload.client.run_javascript(js, timeout=2.0)
    except Exception:
        return None


async def _sync_upload_rows(client_id):
    upload = _uploads.get(client_id)
    if upload is None:
        return
    jobs = list(_all_jobs.get(client_id, []))
    if not jobs:
        return
    result = _uploader_row_names(upload)
    if result is None:
        return
    try:
        result = await result
    except Exception:
        return
    names = set(result or [])
    for job in jobs:
        if job.get("name") not in names:
            _remove_job(job, client_id)


def _update_start_button(client_id):
    button = _start_buttons.get(client_id)
    waiting = len(_waiting_jobs.get(client_id, []))
    active = _active_counts.get(client_id, 0)
    _set_trash_disabled(client_id, active > 0)
    if button is None:
        return
    if waiting:
        _safe(button.set_visibility, True)
        _safe(button.set_enabled, True)
        _safe(button.set_text, f"Confirm & Start ({waiting} file(s))")
    elif active:
        _safe(button.set_visibility, True)
        _safe(button.set_enabled, False)
        _safe(button.set_text, f"Processing {active} file(s)...")
    else:
        _safe(button.set_visibility, False)


def _process_job(job):
    cancel = job["cancel"]
    client_id = job.get("client_id")
    try:
        if cancel.is_set():
            _set_status(job, "Cancelled", "grey")
            _safe(job["cancel_btn"].set_visibility, False)
            return

        _set_status(job, f"Processing ({job['name']})", "primary")
        _safe(job["spinner"].set_visibility, True)
        _safe(job["phase"].set_visibility, True)
        _safe(job["progress"].set_visibility, True)
        start = time.time()
        result = make_searchable(
            job["src"],
            job["dst"],
            progress_cb=lambda done, total: (
                _safe(job["progress"].set_value, done / max(total, 1)),
                _safe(job["phase"].set_text, _phase_text(done, total)),
            ),
            log_cb=lambda m: _job_log(job, m),
            fix_spacing=job["fix_spacing"],
            scale=2.0 if job.get("fast") else 3.0,
            cancel_event=cancel,
        )
        seconds = time.time() - start
        _set_status(
            job,
            f"Done in {seconds:.0f}s - {result['lines_added']} text line(s) added",
            "positive",
        )
        _safe(job["cancel_btn"].set_visibility, False)
        _safe(job["download"].set_visibility, True)
        _safe(job["open_btn"].set_visibility, True)
    except JobCancelled:
        _set_status(job, "Cancelled", "grey")
        _job_log(job, "Cancelled by user")
        _safe(job["cancel_btn"].set_visibility, False)
        try:
            if os.path.exists(job["dst"]):
                os.remove(job["dst"])
        except OSError:
            pass
    except Exception as exc:
        _set_status(job, f"Error: {exc}", "negative")
        _job_log(job, f"ERROR: {exc}")
        _safe(job["cancel_btn"].set_visibility, False)
        try:
            if os.path.exists(job["dst"]):
                os.remove(job["dst"])
        except OSError:
            pass
    finally:
        _safe(job["spinner"].set_visibility, False)
        _safe(job["phase"].set_visibility, False)
        _safe(job["progress"].set_visibility, False)
        if client_id is not None:
            _active_counts[client_id] = max(
                0, _active_counts.get(client_id, 0) - 1
            )
            _update_start_button(client_id)
        try:
            if os.path.exists(job["src"]):
                os.remove(job["src"])
        except OSError:
            pass


def _worker():
    warmed = False
    while True:
        try:
            job = _job_queue.get(timeout=1.0)
        except queue.Empty:
            if not warmed:
                try:
                    from pipeline import _get_engine

                    _get_engine()
                    warmed = True
                except Exception:
                    pass
            continue
        try:
            _process_job(job)
        except Exception:
            pass
        finally:
            _job_queue.task_done()


async def _handle_upload(e):
    try:
        data = await e.file.read()
    except Exception as exc:
        ui.notify(f"Could not read uploaded file: {exc}", type="negative")
        return
    if not data:
        ui.notify("Uploaded file is empty", type="negative")
        return

    name = Path(e.file.name).name
    stem = Path(name).stem
    out_path = _next_output_path(stem)

    src_path = OUTPUT_DIR / f".upload_{int(time.time() * 1000)}_{name}"
    try:
        src_path.write_bytes(data)
    except OSError as exc:
        ui.notify(f"Could not save upload: {exc}", type="negative")
        return

    job = {"cancel": threading.Event()}
    try:
        with ui.card().classes("w-full items-start gap-0") as card:
            with ui.row().classes("items-center w-full"):
                ui.icon("picture_as_pdf").props("size=28px color=primary")
                ui.label(name).classes("font-semibold truncate").props("style=max-width:60vw")
                ui.space()
                job["spinner"] = ui.spinner(size="1.5em")
                job["spinner"].set_visibility(False)
            job["status"] = ui.badge("Waiting for confirmation", color="info")
            job["phase"] = ui.label("").classes("text-xs text-grey")
            job["phase"].set_visibility(False)
            job["progress"] = ui.linear_progress(show_value=True, size="8px")
            job["progress"].set_visibility(False)
            with ui.row().classes("items-center gap-1"):
                job["cancel_btn"] = ui.button(
                    "Cancel", icon="cancel", on_click=lambda j=job: _cancel_job(j)
                ).props("flat color=warning")
                job["cancel_btn"].set_visibility(False)
                job["download"] = ui.button(
                    "Save searchable PDF", icon="download", on_click=lambda: ui.download(str(out_path))
                ).props("color=primary")
                job["download"].set_visibility(False)
                job["open_btn"] = ui.button(
                    "Open file", icon="open_in_new", on_click=lambda: _open_file(str(out_path))
                ).props("flat")
                job["open_btn"].set_visibility(False)
            job["log"] = ui.log(max_lines=60).classes("w-full")
            job["log"].set_visibility(False)
            job.update(
                {
                    "name": name,
                    "card": card,
                    "src": str(src_path),
                    "dst": str(out_path),
                    "client_id": _client_id(),
                    "fix_spacing": getattr(
                        _fix_switches.get(_client_id()), "value", True
                    ),
                    "fast": getattr(
                        _fast_switches.get(_client_id()), "value", False
                    ),
                }
            )
            client_id = _client_id()
            _all_jobs.setdefault(client_id, []).append(job)
            _waiting_jobs.setdefault(client_id, []).append(job)
            _update_start_button(client_id)
    except Exception:
        try:
            if src_path.exists():
                src_path.unlink()
        except OSError:
            pass


@ui.page("/")
def index():
    ui.add_head_html(
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
    )
    ui.add_css(
        """
        .q-uploader [aria-label="Remove uploaded files"] {
            display: none !important;
        }
        .q-uploader [aria-label="Remove file"] .q-icon span {
            display: none !important;
        }
        .q-uploader [aria-label="Remove file"] .q-icon::before {
            content: "delete";
            font-size: 20px;
        }
        """
    )
    with ui.header().classes("items-center justify-between"):
        with ui.row().classes("items-center gap-2"):
            ui.icon("document_scanner").props("size=32px color=white")
            ui.label("PDF Searchable Tool").classes("text-xl font-bold")
        with ui.row().classes("items-center gap-1"):
            dark = ui.dark_mode()
            dark_switch = ui.switch("Dark mode").props("color=white")
            dark_switch.bind_value(dark, "value")
            with ui.dialog() as quit_dialog, ui.card():
                ui.label("Quit the PDF Searchable Tool?").classes("font-semibold")
                ui.label(
                    "Running jobs will be cancelled. Close the browser tab afterwards."
                ).classes("text-grey text-sm")
                with ui.row().classes("justify-end"):
                    ui.button("Cancel", on_click=quit_dialog.close).props("flat")
                    ui.button(
                        "Quit",
                        on_click=lambda: os._exit(0),
                    ).props("color=negative")
            ui.button(
                "Quit tool", icon="power_settings_new", on_click=quit_dialog.open
            ).props("flat color=white")
            with ui.dialog() as self_test_dialog, ui.card().classes(
                "w-full max-w-2xl"
            ):
                ui.label("Self-test").classes("text-lg font-semibold")
                self_test_container = ui.column().classes("w-full gap-1")
                with ui.row().classes("justify-end"):
                    ui.button(
                        "Close", on_click=self_test_dialog.close
                    ).props("flat")

            def _start_selftest():
                self_test_dialog.open()
                self_test_container.clear()
                with self_test_container:
                    ui.spinner()
                    ui.label(
                        "Running self-test... first run may take up to 30s."
                    ).classes("text-grey text-sm")

                def run():
                    from selftest import run_selftest

                    results = run_selftest()
                    self_test_container.clear()
                    with self_test_container:
                        ok_count = sum(1 for r in results if r["ok"])
                        summary_color = (
                            "positive" if ok_count == len(results) else "warning"
                        )
                        ui.label(f"Passed {ok_count}/{len(results)} checks").props(
                            f"color={summary_color}"
                        ).classes("font-semibold")
                        for r in results:
                            icon = "check_circle" if r["ok"] else "error"
                            color = "positive" if r["ok"] else "negative"
                            with ui.row().classes("items-center gap-2"):
                                ui.icon(icon).props(f"color={color}")
                                ui.label(
                                    f"{r['name']}: {r['detail']} ({r['ms']:.0f} ms)"
                                ).classes("text-sm")

                threading.Thread(target=run, daemon=True).start()

            ui.button(
                "Self-test", icon="fact_check", on_click=_start_selftest
            ).props("flat color=white")

    with ui.column().classes("w-full max-w-3xl mx-auto gap-4 p-4"):
        ui.markdown(
            """
            ### Make scanned PDFs selectable & searchable
            Drag and drop scanned PDFs below. The tool OCRs every page and adds an
            **invisible text layer**, so you can **highlight, copy and search (Ctrl+F)**
            the words. The pages themselves look exactly the same.
            """
        )

        with ui.card().classes("w-full"):
            ui.label("Drop PDF files here").classes("font-semibold")
            upload_widget = ui.upload(
                on_upload=_handle_upload,
                multiple=True,
                auto_upload=True,
                label="Choose PDF files",
            ).props("accept=.pdf").classes("w-full")
            ui.label(
                "Click or drag PDFs here - the trash bin removes a file everywhere."
            ).classes("text-sm text-grey")
            client_id = _client_id()
            _uploads[client_id] = upload_widget
            upload_widget.on(
                "removed",
                lambda e, cid=client_id: _on_upload_files_removed(e, cid),
                js_handler=(
                    "(files) => emit(...(files || []).map("
                    "f => (f && f.name) ? String(f.name) : ''))"
                ),
            )
            async def _tick(cid):
                await _sync_upload_rows(cid)
                _set_trash_disabled(cid, _trash_disabled.get(cid, False))

            ui.timer(1.0, lambda cid=client_id: _tick(cid))
            start_button = ui.button(
                "Confirm & Start",
                icon="play_arrow",
                on_click=lambda cid=client_id: _start_all(cid),
            ).props("color=primary").classes("w-full")
            start_button.set_visibility(False)
            _start_buttons[client_id] = start_button

        client_id = _client_id()
        fix_switch_local = ui.switch(
            "Fix word spacing in recognized text (recommended)", value=True
        )
        _fix_switches[client_id] = fix_switch_local
        fast_switch_local = ui.switch(
            "Fast mode (2x render, quicker but slightly less accurate)", value=False
        )
        _fast_switches[client_id] = fast_switch_local

        _tips = [
            ("hourglass_top", "blue", "Waiting",
             "Files wait with a blue Waiting badge until you press Confirm & Start."),
            ("bolt", "green", "Live progress",
             "Processing shows live progress; finished files get a green Done badge."),
            ("delete", "grey", "Remove a file",
             "The trash bin next to a file removes it from the list and its card."),
            ("block", "red", "Trash bin locked",
             "The trash bin is disabled while files are processing."),
            ("cancel", "orange", "Cancel anytime",
             "Use Cancel to stop a running file, then clear it with the trash bin."),
            ("double_arrow", "teal", "2 at a time",
             "Up to 2 files are processed at the same time."),
            ("search", "purple", "No double text",
             "Already-searchable PDFs are copied without double text."),
            ("info", "amber", "OCR accuracy",
             "Text comes from OCR, so occasional small mistakes are possible."),
        ]
        with ui.card().classes("w-full"):
            with ui.row().classes("items-center gap-3"):
                ui.icon("tips_and_updates").props("size=24px color=primary")
                ui.label("How it works").classes("text-lg font-semibold")
            with ui.grid(columns=2).classes("w-full gap-x-4 gap-y-3"):
                for icon, color, title, text in _tips:
                    with ui.column().classes("w-full min-w-0 gap-1"):
                        with ui.row().classes("items-center gap-2 w-full"):
                            ui.icon(icon).props(f"size=22px color={color}").classes("shrink-0")
                            ui.label(title).classes("text-sm font-semibold")
                        ui.label(text).classes("text-xs text-grey leading-snug").style("margin-left: 30px")


_worker_count = max(1, min(2, os.cpu_count() or 2))
for _ in range(_worker_count):
    threading.Thread(target=_worker, daemon=True).start()

nicegui_app.on_disconnect(_on_disconnect)

_show_browser = os.environ.get("PDF_TOOL_NO_BROWSER") != "1"
ui.run(
    title="PDF Searchable Tool",
    port=8787,
    show=_show_browser,
    reload=False,
    favicon=FAVICON if FAVICON.exists() else None,
)

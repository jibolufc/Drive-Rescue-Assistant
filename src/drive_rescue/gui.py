from __future__ import annotations

import queue
import os
import platform
import shutil
import subprocess
import sys
import threading
import tkinter as tk
import time
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .core.extractor import (
    DestinationCompatibilityError,
    DestinationDisconnectedError,
    ExtractionCancelled,
    SourceDisconnectedError,
    extract_files,
    preview_items,
)
from .core.compatibility import detect_filesystem, display_filesystem
from .core.manifest import default_manifest_path
from .core.models import DriveInfo, ExtractionOptions, ExtractionProgress, ExtractionReport, PreviewItem
from .core.reporter import write_report
from .platforms.current import platform_adapter


SCOPES = ("all", "documents", "photos", "videos", "audio", "archives")
CONFLICT_POLICIES = ("skip", "rename", "replace")


def format_bytes(value: int | None) -> str:
    if value is None:
        return "Unknown"
    amount = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if amount < 1024 or unit == "TB":
            return f"{int(amount)} {unit}" if unit == "B" else f"{amount:.2f} {unit}"
        amount /= 1024
    return f"{value} B"


def drive_list_label(drive: DriveInfo) -> str:
    detail = str(drive.mount_path) if drive.mount_path else "Not mounted"
    kind = "External" if drive.is_external or drive.is_removable else "Internal"
    return f"{kind}: {drive.name}  -  {detail}"


def choose_directory(title: str, parent: tk.Misc) -> str:
    """Open a folder picker that is correctly attached to the desktop window."""
    if platform.system() == "Linux":
        choice = _choose_linux_directory(title)
        if choice is not None:
            return choice

    return filedialog.askdirectory(
        parent=parent,
        title=title,
        initialdir=str(Path.home()),
        mustexist=True,
    )


def _choose_linux_directory(title: str) -> str | None:
    """Use Mint's native folder chooser when Zenity is available.

    ``None`` means Zenity is unavailable and lets the caller use Tk's picker.
    An empty string is a normal cancel action and must not open a second dialog.
    """
    if shutil.which("zenity") is None:
        return None

    try:
        result = subprocess.run(
            [
                "zenity",
                "--file-selection",
                "--directory",
                "--title",
                title,
                "--filename",
                f"{Path.home()}/",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            check=False,
        )
    except OSError:
        return None

    if result.returncode == 0:
        return result.stdout.strip()
    if result.returncode == 1:
        return ""
    return None


class DriveRescueDesktop(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Drive Rescue Assistant")
        self.geometry("1040x700")
        self.minsize(860, 600)
        self._set_window_icon()

        self.drives: list[DriveInfo] = []
        self.preview_items: list[PreviewItem] = []
        self.preview_search_var = tk.StringVar()
        self.preview_item_by_id: dict[str, PreviewItem] = {}
        self.worker_messages: queue.Queue[tuple[str, object]] = queue.Queue()
        self.cancel_event = threading.Event()
        self.extraction_started_at: float | None = None
        self.last_report_path: Path | None = None
        self.last_diagnostic_path: Path | None = None

        self.source_var = tk.StringVar()
        self.destination_var = tk.StringVar()
        self.destination_details_var = tk.StringVar(value="Choose a writable destination, preferably on another drive.")
        self.scope_var = tk.StringVar(value="all")
        self.compress_var = tk.BooleanVar(value=False)
        self.verify_var = tk.BooleanVar(value=False)
        self.resume_var = tk.BooleanVar(value=True)
        self.conflict_var = tk.StringVar(value="skip")
        self.status_var = tk.StringVar(value="Connect a drive or choose a source folder.")
        self.summary_var = tk.StringVar(value="No preview yet")
        self.timing_var = tk.StringVar(value="")

        self._configure_style()
        self._build_ui()
        self._build_menu()
        self.after(100, self._poll_worker)
        self.refresh_drives()

    def _set_window_icon(self) -> None:
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
        candidates = (
            bundle_root / "assets" / "brand" / "DriveRescueAssistant-windows-256.png",
            bundle_root / "assets" / "brand" / "DriveRescueAssistant-linux-512.png",
            Path(__file__).resolve().parents[2] / "assets" / "brand" / "DriveRescueAssistant-linux-512.png",
        )
        for candidate in candidates:
            if candidate.exists():
                try:
                    self._window_icon = tk.PhotoImage(file=str(candidate))
                    self.iconphoto(True, self._window_icon)
                except tk.TclError:
                    pass
                return

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        available = style.theme_names()
        if "vista" in available:
            style.theme_use("vista")
        elif "clam" in available:
            style.theme_use("clam")
        style.configure("Title.TLabel", font=("TkDefaultFont", 20, "bold"))
        style.configure("Section.TLabel", font=("TkDefaultFont", 11, "bold"))
        style.configure("Muted.TLabel", foreground="#666666")
        style.configure("Primary.TButton", padding=(14, 8))

    def _build_menu(self) -> None:
        menu_bar = tk.Menu(self)
        help_menu = tk.Menu(menu_bar, tearoff=False)
        help_menu.add_command(label="About Drive Rescue Assistant", command=self.show_about)
        help_menu.add_command(label="Privacy", command=self.show_privacy)
        help_menu.add_separator()
        help_menu.add_command(label="Support and Tester Feedback", command=self.open_support)
        menu_bar.add_cascade(label="Help", menu=help_menu)
        self.configure(menu=menu_bar)

    def show_about(self) -> None:
        messagebox.showinfo(
            "About Drive Rescue Assistant",
            "Drive Rescue Assistant v0.9.0\n\n"
            "Preview readable files and copy what you select to a separate destination. "
            "The source is not modified by the normal rescue workflow.\n\n"
            "MIT License. This app does not guarantee recovery from damaged, deleted, "
            "or encrypted drives.",
        )

    def show_privacy(self) -> None:
        messagebox.showinfo(
            "Privacy",
            "Drive Rescue Assistant runs locally. It does not upload file contents, names, "
            "paths, reports, or drive details. Reports and Safe Diagnostics are shared only "
            "when you choose to export or attach them.",
        )

    def open_support(self) -> None:
        messagebox.showinfo(
            "Support and Tester Feedback",
            "Support will open in your browser. No drive data, report, or diagnostic is sent automatically. "
            "Attach a Safe Diagnostic only if you choose to share it.",
        )
        webbrowser.open("https://github.com/jibolufc/Drive-Rescue-Assistant/issues/new/choose")

    def _build_ui(self) -> None:
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        sidebar = ttk.Frame(self, padding=(16, 18))
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.rowconfigure(2, weight=1)
        ttk.Label(sidebar, text="Connected Drives", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Button(sidebar, text="Refresh", command=self.refresh_drives).grid(row=1, column=0, sticky="ew", pady=(10, 10))
        self.drive_list = tk.Listbox(sidebar, width=28, height=18, exportselection=False)
        self.drive_list.grid(row=2, column=0, sticky="nsew")
        self.drive_list.bind("<<ListboxSelect>>", self._drive_selected)
        self.drive_list.bind("<Double-Button-1>", self._use_selected_drive)
        self.use_selected_drive_button = ttk.Button(
            sidebar,
            text="Use Selected as Source",
            command=self._use_selected_drive,
            state="disabled",
        )
        self.use_selected_drive_button.grid(row=3, column=0, sticky="ew", pady=(10, 0))

        content = ttk.Frame(self, padding=(28, 22))
        content.grid(row=0, column=1, sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(8, weight=1)

        ttk.Label(content, text="Drive Rescue Assistant", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            content,
            text="Preview and copy readable files without changing the source.",
            style="Muted.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(2, 18))

        source = ttk.Frame(content)
        source.grid(row=2, column=0, sticky="ew")
        source.columnconfigure(0, weight=1)
        ttk.Label(source, text="Source", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Entry(source, textvariable=self.source_var, state="readonly").grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(source, text="Choose Folder", command=self.choose_source).grid(row=1, column=1, padx=(8, 0), pady=(6, 0))

        destination = ttk.Frame(content)
        destination.grid(row=3, column=0, sticky="ew", pady=(15, 0))
        destination.columnconfigure(0, weight=1)
        ttk.Label(destination, text="Extraction Destination", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Entry(destination, textvariable=self.destination_var, state="readonly").grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(destination, text="Choose Folder", command=self.choose_destination).grid(row=1, column=1, padx=(8, 0), pady=(6, 0))
        ttk.Label(destination, textvariable=self.destination_details_var, style="Muted.TLabel").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(5, 0)
        )

        options = ttk.Frame(content)
        options.grid(row=4, column=0, sticky="ew", pady=(16, 0))
        ttk.Label(options, text="File type").grid(row=0, column=0, sticky="w")
        scope = ttk.Combobox(options, textvariable=self.scope_var, values=SCOPES, state="readonly", width=16)
        scope.grid(row=0, column=1, padx=(8, 24))
        scope.bind("<<ComboboxSelected>>", lambda _event: self._clear_preview())
        ttk.Checkbutton(
            options,
            text="Compress selection to ZIP",
            variable=self.compress_var,
            command=self._sync_reliability_options,
        ).grid(row=0, column=2, sticky="w")
        self.verify_check = ttk.Checkbutton(
            options,
            text="Verify copied files (SHA-256)",
            variable=self.verify_var,
        )
        self.verify_check.grid(row=1, column=2, sticky="w", pady=(8, 0))
        self.resume_check = ttk.Checkbutton(
            options,
            text="Resume completed files",
            variable=self.resume_var,
        )
        self.resume_check.grid(row=2, column=2, sticky="w", pady=(8, 0))
        ttk.Label(options, text="Existing files").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Combobox(
            options,
            textvariable=self.conflict_var,
            values=CONFLICT_POLICIES,
            state="readonly",
            width=12,
        ).grid(row=1, column=1, sticky="w", padx=(8, 24), pady=(8, 0))

        actions = ttk.Frame(content)
        actions.grid(row=5, column=0, sticky="ew", pady=(18, 12))
        self.preview_button = ttk.Button(actions, text="Preview Files", command=self.preview, style="Primary.TButton")
        self.preview_button.grid(row=0, column=0)
        self.extract_button = ttk.Button(actions, text="Extract Selected", command=self.extract, state="disabled", style="Primary.TButton")
        self.extract_button.grid(row=0, column=1, padx=(8, 0))
        self.cancel_button = ttk.Button(actions, text="Cancel", command=self.cancel_extraction, state="disabled")
        self.cancel_button.grid(row=0, column=2, padx=(8, 0))

        preview_header = ttk.Frame(content)
        preview_header.grid(row=6, column=0, sticky="ew")
        preview_header.columnconfigure(0, weight=1)
        ttk.Label(preview_header, text="Preview", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(preview_header, textvariable=self.summary_var, style="Muted.TLabel").grid(row=0, column=1, padx=(8, 12))
        ttk.Button(preview_header, text="Select All", command=self.select_all).grid(row=0, column=2)
        ttk.Button(preview_header, text="Clear", command=self.clear_selection).grid(row=0, column=3, padx=(6, 0))

        self.preview_search_var.trace_add("write", lambda *_args: self._render_preview_tree())
        ttk.Entry(content, textvariable=self.preview_search_var).grid(row=7, column=0, sticky="ew", pady=(8, 0))

        columns = ("status", "size")
        self.preview_tree = ttk.Treeview(content, columns=columns, show="tree headings", selectmode="extended")
        self.preview_tree.heading("#0", text="File or folder")
        self.preview_tree.heading("status", text="Status")
        self.preview_tree.heading("size", text="Size")
        self.preview_tree.column("#0", minwidth=280, width=450, stretch=True)
        self.preview_tree.column("status", minwidth=120, width=140, stretch=False)
        self.preview_tree.column("size", minwidth=90, width=110, stretch=False, anchor="e")
        self.preview_tree.grid(row=8, column=0, sticky="nsew", pady=(7, 0))
        self.preview_tree.bind("<<TreeviewSelect>>", lambda _event: self._update_selected_summary())

        status = ttk.Frame(content)
        status.grid(row=9, column=0, sticky="ew", pady=(12, 0))
        status.columnconfigure(0, weight=1)
        ttk.Label(status, textvariable=self.status_var, wraplength=680).grid(row=0, column=0, sticky="w")
        self.progress = ttk.Progressbar(status, mode="indeterminate", length=150)
        self.progress.grid(row=0, column=1, padx=(12, 0))
        ttk.Label(status, textvariable=self.timing_var, style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.open_report_button = ttk.Button(status, text="Open Report", command=self.open_report, state="disabled")
        self.open_report_button.grid(row=1, column=1, padx=(12, 0), pady=(4, 0))
        self.open_diagnostic_button = ttk.Button(
            status,
            text="Open Safe Diagnostic",
            command=self.open_diagnostic,
            state="disabled",
        )
        self.open_diagnostic_button.grid(row=2, column=1, padx=(12, 0), pady=(4, 0))

    def refresh_drives(self) -> None:
        self.status_var.set("Scanning connected drives...")
        self._set_busy(True)
        self._run_worker("drives", self._scan_drives)

    @staticmethod
    def _scan_drives() -> list[DriveInfo]:
        adapter = platform_adapter()
        return adapter.scan_drives() if hasattr(adapter, "scan_drives") else []

    def _drive_selected(self, _event: object = None) -> None:
        # Some Linux/Tk themes update a Listbox selection after this virtual event.
        # Deferring once keeps sidebar selection reliable across the desktop builds.
        self.after_idle(self._apply_selected_drive)

    def _use_selected_drive(self, _event: object = None) -> None:
        self._apply_selected_drive()

    def _apply_selected_drive(self) -> None:
        selection = self.drive_list.curselection()
        if not selection:
            self.use_selected_drive_button.configure(state="disabled")
            return
        drive = self.drives[selection[0]]
        self.use_selected_drive_button.configure(state="normal")
        if drive.mount_path is None:
            self.status_var.set("This drive is visible but not mounted. Mount it in the operating system first.")
            return
        self.source_var.set(str(drive.mount_path))
        guidance = " ".join(drive.guidance[:2])
        self.status_var.set(
            guidance or f"Source selected: {drive.name}. Preview before extracting."
        )
        self._clear_preview()

    def choose_source(self) -> None:
        self.status_var.set("Choose the mounted source folder in the folder picker.")
        self.update_idletasks()
        path = choose_directory("Choose a source drive or folder", self)
        if path:
            self.source_var.set(path)
            self.status_var.set("Source selected. Choose a destination, then preview.")
            self._clear_preview()

    def choose_destination(self) -> None:
        self.status_var.set("Choose a writable destination folder in the folder picker.")
        self.update_idletasks()
        path = choose_directory("Choose an extraction destination", self)
        if path:
            self.destination_var.set(path)
            destination = Path(path)
            writable = os.access(destination, os.W_OK)
            filesystem = display_filesystem(detect_filesystem(destination))
            free = format_bytes(shutil.disk_usage(destination).free)
            same_device = self._source_and_destination_share_device(destination)
            self.destination_details_var.set(
                f"{filesystem}  |  {free} free  |  {'Writable' if writable else 'Read-only'}"
            )
            if not writable:
                self.status_var.set("The destination is read-only. Choose a writable folder or drive.")
            elif same_device:
                self.status_var.set(
                    "Source and destination are on the same storage device. Another drive is safer for rescue."
                )
            else:
                self.status_var.set("Destination selected. Preview is ready when you are.")
            self._clear_preview()

    def _source_and_destination_share_device(self, destination: Path) -> bool:
        if not self.source_var.get():
            return False
        try:
            return Path(self.source_var.get()).stat().st_dev == destination.stat().st_dev
        except OSError:
            return False

    def preview(self) -> None:
        source = self._validated_source()
        destination = self._validated_destination()
        if source is None or destination is None:
            return
        if source == destination or source in destination.parents:
            messagebox.showerror("Choose another destination", "The destination must not be inside the source folder.")
            return
        self.status_var.set("Reading file names and sizes. The source is not being changed...")
        self._set_busy(True)
        self._run_worker(
            "preview",
            lambda: preview_items(
                source,
                destination,
                self.scope_var.get(),
                include_hidden=False,
                manifest_path=default_manifest_path(
                    source,
                    destination / "Drive Rescue Reports",
                ),
                compressed=self.compress_var.get(),
            ),
        )

    def extract(self) -> None:
        source = self._validated_source()
        destination = self._validated_destination()
        if source is None or destination is None:
            return
        if source == destination or source in destination.parents:
            messagebox.showerror("Choose another destination", "The destination must not be inside the source folder.")
            return
        selected = self._selected_preview_items()
        if not selected:
            messagebox.showinfo("Nothing selected", "Select at least one file from the preview.")
            return
        if self.conflict_var.get() == "replace" and not messagebox.askyesno(
            "Replace existing files?",
            "Matching files at the destination will be replaced. The source remains unchanged.",
        ):
            self.status_var.set("Extraction cancelled before replacing any destination files.")
            return
        selected_paths = frozenset(item.path for item in selected)
        self.cancel_event.clear()
        self.extraction_started_at = time.monotonic()
        self.last_report_path = None
        self.last_diagnostic_path = None
        self.open_report_button.configure(state="disabled")
        self.open_diagnostic_button.configure(state="disabled")
        options = ExtractionOptions(
            source=source,
            destination=destination,
            include_hidden=False,
            scope=self.scope_var.get(),
            compress=self.compress_var.get(),
            selected_paths=selected_paths,
            progress_callback=lambda progress: self.worker_messages.put(("progress", progress)),
            cancel_check=self.cancel_event.is_set,
            verify_copies=self.verify_var.get(),
            resume=self.resume_var.get(),
            manifest_path=default_manifest_path(source, destination / "Drive Rescue Reports"),
            conflict_policy=self.conflict_var.get(),
        )
        self.status_var.set("Copying selected files. Keep both drives connected...")
        self.timing_var.set("Preparing extraction...")
        self._set_busy(True, cancellable=True)
        self._run_worker("extract", lambda: self._perform_extraction(options))

    def cancel_extraction(self) -> None:
        if self.extraction_started_at is None:
            return
        self.cancel_event.set()
        self.cancel_button.configure(state="disabled")
        self.status_var.set("Cancelling safely. A partial ZIP will not be kept...")

    @staticmethod
    def _perform_extraction(options: ExtractionOptions) -> tuple[str, ExtractionReport]:
        report_dir = options.destination / "Drive Rescue Reports"
        try:
            report = extract_files(options)
            write_report(report, report_dir)
            return ("complete", report)
        except ExtractionCancelled as exc:
            write_report(exc.report, report_dir)
            return ("cancelled", exc.report)
        except (SourceDisconnectedError, DestinationDisconnectedError) as exc:
            if isinstance(exc, SourceDisconnectedError):
                try:
                    write_report(exc.report, report_dir)
                except OSError:
                    pass
            return (exc.report.status, exc.report)
        except DestinationCompatibilityError as exc:
            return ("destination_incompatible", exc.report)

    def open_report(self) -> None:
        if self.last_report_path is None:
            return
        webbrowser.open(self.last_report_path.resolve().as_uri())

    def open_diagnostic(self) -> None:
        if self.last_diagnostic_path is None:
            return
        webbrowser.open(self.last_diagnostic_path.resolve().as_uri())

    def select_all(self) -> None:
        items = [item_id for item_id in self.preview_item_by_id if item_id.startswith("file:")]
        if items:
            self.preview_tree.selection_set(items)
            self._update_selected_summary()

    def clear_selection(self) -> None:
        self.preview_tree.selection_remove(self.preview_tree.selection())
        self._update_selected_summary()

    def _validated_source(self) -> Path | None:
        if not self.source_var.get():
            messagebox.showinfo("Choose a source", "Choose a connected drive or source folder first.")
            return None
        path = Path(self.source_var.get()).expanduser().resolve()
        if not path.is_dir():
            messagebox.showerror("Source unavailable", "The source is not mounted or is no longer available.")
            return None
        return path

    def _validated_destination(self) -> Path | None:
        if not self.destination_var.get():
            messagebox.showinfo("Choose a destination", "Choose where the extracted files should be saved.")
            return None
        destination = Path(self.destination_var.get()).expanduser().resolve()
        if not destination.is_dir() or not os.access(destination, os.W_OK):
            messagebox.showerror("Destination unavailable", "Choose a mounted, writable destination folder.")
            return None
        return destination

    def _clear_preview(self) -> None:
        self.preview_items = []
        self.preview_item_by_id = {}
        self.preview_search_var.set("")
        for item in self.preview_tree.get_children():
            self.preview_tree.delete(item)
        self.summary_var.set("No preview yet")
        self.extract_button.configure(state="disabled")

    def _sync_reliability_options(self) -> None:
        self._clear_preview()
        if self.compress_var.get():
            self.verify_var.set(False)
            self.resume_var.set(False)
            self.verify_check.configure(state="disabled")
            self.resume_check.configure(state="disabled")
        else:
            self.verify_check.configure(state="normal")
            self.resume_check.configure(state="normal")

    def _show_preview(self, items: list[PreviewItem]) -> None:
        self._clear_preview()
        self.preview_items = items
        recommended: list[str] = []
        for index, item in enumerate(items):
            item_id = f"file:{index}"
            self.preview_item_by_id[item_id] = item
            if item.status != "already_recovered":
                recommended.append(item_id)
        if items:
            self._render_preview_tree(recommended)
            self._update_selected_summary()
            recovered = sum(item.status == "already_recovered" for item in items)
            existing = sum(item.status == "destination_exists" for item in items)
            details = []
            if recovered:
                details.append(f"{recovered} already recovered")
            if existing:
                details.append(f"{existing} already at destination")
            suffix = f" ({', '.join(details)})" if details else ""
            self.status_var.set(
                "Preview complete. Already-recovered files are deselected by default."
                f"{suffix}"
            )
        else:
            self.status_var.set("No readable files matched this file type.")

    def _update_selected_summary(self) -> None:
        selected = self._selected_preview_items()
        total = sum(item.size for item in selected)
        self.summary_var.set(f"{len(selected)} selected, {format_bytes(total)}")
        self.extract_button.configure(state="normal" if selected else "disabled")

    def _render_preview_tree(self, selected_ids: list[str] | None = None) -> None:
        if not hasattr(self, "preview_tree"):
            return
        for item in self.preview_tree.get_children():
            self.preview_tree.delete(item)
        query = self.preview_search_var.get().strip().lower()
        folders: dict[str, str] = {}
        visible_ids: list[str] = []
        for item_id, item in self.preview_item_by_id.items():
            if query and query not in str(item.path).lower():
                continue
            folder = str(item.path.parent)
            folder_id = folders.get(folder)
            if folder_id is None:
                folder_id = f"folder:{folder}"
                folders[folder] = folder_id
                self.preview_tree.insert("", "end", iid=folder_id, text=folder, values=("Folder", ""), open=True)
            self.preview_tree.insert(
                folder_id,
                "end",
                iid=item_id,
                text=item.path.name,
                values=(self._preview_status_label(item.status), format_bytes(item.size)),
            )
            visible_ids.append(item_id)
        if selected_ids is not None:
            self.preview_tree.selection_set([item_id for item_id in selected_ids if item_id in visible_ids])
        self._update_selected_summary()

    def _selected_preview_items(self) -> list[PreviewItem]:
        selected: dict[str, PreviewItem] = {}
        for item_id in self.preview_tree.selection():
            if item_id.startswith("file:") and item_id in self.preview_item_by_id:
                selected[item_id] = self.preview_item_by_id[item_id]
            elif item_id.startswith("folder:"):
                for child_id in self.preview_tree.get_children(item_id):
                    if child_id in self.preview_item_by_id:
                        selected[child_id] = self.preview_item_by_id[child_id]
        return list(selected.values())

    @staticmethod
    def _preview_status_label(status: str) -> str:
        return {
            "already_recovered": "Already recovered",
            "destination_exists": "Exists at destination",
            "new": "New",
        }.get(status, "New")

    def _run_worker(self, kind: str, operation) -> None:
        def run() -> None:
            try:
                self.worker_messages.put((kind, operation()))
            except Exception as exc:  # GUI boundary: show actionable errors instead of crashing.
                self.worker_messages.put(("error", exc))

        threading.Thread(target=run, daemon=True).start()

    def _poll_worker(self) -> None:
        try:
            while True:
                kind, payload = self.worker_messages.get_nowait()
                self._handle_worker_message(kind, payload)
        except queue.Empty:
            pass

        self._update_elapsed_time()
        self.after(100, self._poll_worker)

    def _handle_worker_message(self, kind: str, payload: object) -> None:
        if kind == "progress":
            self._show_progress(payload)  # type: ignore[arg-type]
            return

        self._set_busy(False)
        if kind == "drives":
            self.drives = payload  # type: ignore[assignment]
            self.drive_list.delete(0, tk.END)
            self.use_selected_drive_button.configure(state="disabled")
            for drive in self.drives:
                self.drive_list.insert(tk.END, drive_list_label(drive))
            self.status_var.set(f"Found {len(self.drives)} mounted drive{'s' if len(self.drives) != 1 else ''}.")
        elif kind == "preview":
            self._show_preview(payload)  # type: ignore[arg-type]
        elif kind == "extract":
            outcome, report = payload  # type: ignore[misc]
            self.extraction_started_at = None
            self.last_report_path = report.report_path
            self.last_diagnostic_path = report.diagnostic_path
            if self.last_report_path is not None:
                self.open_report_button.configure(state="normal")
            if self.last_diagnostic_path is not None:
                self.open_diagnostic_button.configure(state="normal")
            if outcome == "cancelled":
                self.status_var.set(
                    f"Cancelled safely. {report.files_copied} completed file"
                    f"{'s were' if report.files_copied != 1 else ' was'} kept."
                )
                messagebox.showinfo("Extraction cancelled", self.status_var.get())
            elif outcome == "source_disconnected":
                self.status_var.set(
                    "Source disconnected. Reconnect the same drive, keep Resume enabled, "
                    "then select Extract Files again."
                )
                messagebox.showwarning("Reconnect the source drive", self.status_var.get())
            elif outcome == "destination_disconnected":
                self.status_var.set(
                    "Destination disconnected or changed. Reconnect the same destination, "
                    "keep Resume enabled, then select Extract Files again."
                )
                messagebox.showwarning("Reconnect the destination drive", self.status_var.get())
            elif outcome == "destination_incompatible":
                self.status_var.set(
                    "The destination format cannot store one or more selected files. "
                    "Choose another destination."
                )
                messagebox.showerror("Choose another destination", self.status_var.get())
            elif report.files_failed:
                self.status_var.set(
                    f"Finished with unreadable files: {report.files_copied} copied, "
                    f"{report.files_failed} could not be read, {format_bytes(report.bytes_copied)} written."
                )
                messagebox.showwarning("Extraction finished with issues", self.status_var.get())
            else:
                verified = (
                    f" {report.files_verified} verified with SHA-256."
                    if report.verify_copies
                    else ""
                )
                resumed = (
                    f" {report.files_resumed} resumed."
                    if report.files_resumed
                    else ""
                )
                conflicts = ""
                if report.files_renamed:
                    conflicts += f" {report.files_renamed} renamed."
                if report.files_replaced:
                    conflicts += f" {report.files_replaced} replaced."
                protected = (
                    f" {report.files_protected} protected item"
                    f"{'s were' if report.files_protected != 1 else ' was'} skipped."
                    if report.files_protected
                    else ""
                )
                self.status_var.set(
                    f"Finished: {report.files_copied} files copied, "
                    f"{format_bytes(report.bytes_copied)} written.{verified}{resumed}{conflicts}{protected}"
                )
                if report.warnings:
                    messagebox.showwarning(
                        "Extraction complete with destination warnings",
                        f"{self.status_var.get()}\n\n" + "\n".join(report.warnings),
                    )
                else:
                    messagebox.showinfo("Extraction complete", self.status_var.get())
        else:
            self.extraction_started_at = None
            if isinstance(payload, PermissionError) and platform.system() == "Darwin":
                self.status_var.set(
                    "macOS blocked this source. Give this copy of Drive Rescue Assistant Full Disk Access, "
                    "then reopen the app. Replacing a beta build can reset this permission."
                )
                messagebox.showerror("Full Disk Access needed", self.status_var.get())
                return
            self.status_var.set(f"Could not complete the operation: {payload}")
            messagebox.showerror("Drive Rescue Assistant", str(payload))

    def _show_progress(self, progress: ExtractionProgress) -> None:
        if progress.phase == "scanning":
            self.status_var.set(
                f"Scanning source: {progress.files_completed:,} file"
                f"{'s' if progress.files_completed != 1 else ''} checked."
            )
            self.progress.configure(mode="indeterminate")
            self.progress.start(12)
            self.progress_fraction = 0.0
            return
        if progress.phase == "planned":
            self.status_var.set(
                f"Ready to copy {progress.files_total} file"
                f"{'s' if progress.files_total != 1 else ''} ({format_bytes(progress.bytes_total)})."
            )
        elif progress.phase == "destination_warning" and progress.message:
            self.status_var.set(progress.message)
        elif progress.current_path is not None:
            if progress.phase == "verifying":
                action = "Verifying"
            elif progress.phase == "resumed":
                action = "Already recovered"
            else:
                action = "Copying"
            self.status_var.set(f"{action}: {progress.current_path}")

        fraction = 0.0
        if progress.bytes_total > 0:
            fraction = progress.bytes_completed / progress.bytes_total
        elif progress.files_total > 0:
            fraction = progress.files_completed / progress.files_total
        self.progress.stop()
        self.progress.configure(mode="determinate", maximum=100, value=max(0, min(fraction * 100, 100)))
        self.progress_fraction = fraction

    def _update_elapsed_time(self) -> None:
        if self.extraction_started_at is None:
            return
        elapsed = max(time.monotonic() - self.extraction_started_at, 0)
        text = f"Elapsed {self._format_duration(elapsed)}"
        fraction = getattr(self, "progress_fraction", 0.0)
        if elapsed >= 2 and 0 < fraction < 1:
            remaining = elapsed * (1 - fraction) / fraction
            text += f" • About {self._format_duration(remaining)} remaining"
        self.timing_var.set(text)

    @staticmethod
    def _format_duration(seconds: float) -> str:
        total = max(int(seconds), 0)
        if total >= 3600:
            return f"{total // 3600}h {(total % 3600) // 60}m"
        if total >= 60:
            return f"{total // 60}m {total % 60}s"
        return f"{total}s"

    def _set_busy(self, busy: bool, cancellable: bool = False) -> None:
        if busy:
            self.progress.configure(mode="indeterminate", value=0)
            self.progress.start(12)
            self.preview_button.configure(state="disabled")
            self.extract_button.configure(state="disabled")
            self.cancel_button.configure(state="normal" if cancellable else "disabled")
        else:
            self.progress.stop()
            self.progress.configure(mode="determinate", value=0)
            self.preview_button.configure(state="normal")
            self.cancel_button.configure(state="disabled")
            if self.preview_tree.selection():
                self.extract_button.configure(state="normal")


def main() -> int:
    app = DriveRescueDesktop()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

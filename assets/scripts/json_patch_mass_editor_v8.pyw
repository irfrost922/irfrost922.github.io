"""JSON Patch Mass Editor v8

Designed for JSON files shaped like:

[
  {
    "301204": {...},
    "301209": {...}
  }
]

The app discovers numeric dataset IDs by walking the JSON tree and stores their
full JSON Pointer paths, for example:

    /0/301204
    /0/301209

"""

from __future__ import annotations

import json
import re
import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Optional


@dataclass
class PatchTemplate:
    op: str
    summary: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class DsidScanReport:
    discovered_paths: int = 0
    unique_dsid_numbers: int = 0
    duplicate_dsid_numbers: int = 0
    numeric_dict_keys_seen: int = 0
    numeric_non_dict_keys_seen: int = 0
    pointer_like_keys_seen: int = 0
    non_standard_numeric_keys_seen: int = 0
    examples: dict[str, list[str]] = field(default_factory=dict)

    def add_example(self, category: str, value: str, limit: int = 12) -> None:
        bucket = self.examples.setdefault(category, [])
        if len(bucket) < limit:
            bucket.append(value)

    def to_text(self) -> str:
        lines = [
            "DSID scan report",
            "",
            f"Discovered DSID paths: {self.discovered_paths}",
            f"Unique DSID numbers: {self.unique_dsid_numbers}",
            f"Duplicate DSID numbers: {self.duplicate_dsid_numbers}",
            f"Numeric dict keys seen: {self.numeric_dict_keys_seen}",
            f"Numeric non-dict keys seen: {self.numeric_non_dict_keys_seen}",
            f"Pointer-like numeric keys seen: {self.pointer_like_keys_seen}",
            f"Non-standard numeric keys seen: {self.non_standard_numeric_keys_seen}",
        ]

        for category, values in self.examples.items():
            lines.append("")
            lines.append(f"{category}:")
            for value in values:
                lines.append(f"  - {value}")

        return "\n".join(lines)


def normalize_pointer(path: str) -> str:
    """Normalize a JSON pointer-ish string."""
    path = (path or "").strip()
    if not path:
        return ""
    if not path.startswith("/"):
        path = "/" + path
    path = re.sub(r"/{2,}", "/", path)
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path


def join_pointer(base: str, extra: str) -> str:
    base = normalize_pointer(base)
    extra = normalize_pointer(extra)

    if not base:
        return extra
    if not extra:
        return base
    return base + extra


def is_dsid_key_text(key_text: str) -> bool:
    """
    A DSID is normally a 5- to 8-digit numeric key. ATLAS DSIDs are usually
    six digits, but the wider range prevents accidental misses.
    """

    return bool(re.fullmatch(r"\d{5,8}", key_text.strip()))


def scan_dsids(obj: Any) -> tuple[list[str], DsidScanReport]:
    """
    Robustly discover DSIDs by walking the JSON tree and building full JSON
    Pointer paths.

    Handles:
    - normal numeric keys: "301204" -> /0/301204
    - numeric keys with stray whitespace: " 301204 " -> /0/301204
    - pointer-like keys: "/0/301204" remains /0/301204

    The scanner records only numeric keys whose value is a dict, because DSIDs
    in these metadata files point to metadata objects. Numeric scalar fields are
    counted in diagnostics but not treated as DSIDs.
    """

    found: list[str] = []
    seen_paths: set[str] = set()
    report = DsidScanReport()

    def add_path(path: str, category: str) -> None:
        normalized = normalize_pointer(path)
        if normalized not in seen_paths:
            seen_paths.add(normalized)
            found.append(normalized)
        report.add_example(category, normalized)

    def walk(node: Any, current_path: str = "") -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                raw_key_text = str(key)
                key_text = raw_key_text.strip()

                if key_text.startswith("/") and re.search(r"/\d{5,8}(?:/)?$", key_text):
                    report.pointer_like_keys_seen += 1
                    new_path = normalize_pointer(key_text)
                    if isinstance(value, dict):
                        add_path(new_path, "pointer-like DSID keys")
                    else:
                        report.numeric_non_dict_keys_seen += 1
                        report.add_example("pointer-like numeric non-dict keys", new_path)
                    walk(value, new_path)
                    continue

                escaped_key = key_text.replace("~", "~0").replace("/", "~1")
                new_path = f"{current_path}/{escaped_key}"

                if key_text.isdigit():
                    if isinstance(value, dict):
                        report.numeric_dict_keys_seen += 1

                        if is_dsid_key_text(key_text):
                            add_path(new_path, "numeric DSID keys")
                        else:
                            report.non_standard_numeric_keys_seen += 1
                            report.add_example("non-standard numeric dict keys", new_path)
                    else:
                        report.numeric_non_dict_keys_seen += 1
                        report.add_example("numeric non-dict keys", new_path)

                walk(value, new_path)

        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, f"{current_path}/{idx}")

    walk(obj)

    found = sorted(found, key=lambda p: (int(p.split("/")[-1]), p))

    dsid_numbers: dict[str, int] = {}
    for path in found:
        number = path.split("/")[-1]
        dsid_numbers[number] = dsid_numbers.get(number, 0) + 1

    report.discovered_paths = len(found)
    report.unique_dsid_numbers = len(dsid_numbers)
    report.duplicate_dsid_numbers = sum(count - 1 for count in dsid_numbers.values() if count > 1)

    for num, count in dsid_numbers.items():
        if count > 1:
            report.add_example("duplicate DSID numbers", num)

    return found, report


def extract_ids(obj: Any) -> list[str]:
    ids, _report = scan_dsids(obj)
    return ids


def normalize_dsid_input(value: str, loaded_ids: list[str]) -> str:
    """
    Accept either a bare DSID, such as:

        301209

    or a full JSON pointer, such as:

        /0/301209

    and normalize it to a full discovered JSON Pointer path when possible.
    """

    value = (value or "").strip()

    if not value:
        return ""

    if value.startswith("/"):
        return normalize_pointer(value)

    if value.isdigit():
        suffix = "/" + value

        for path in loaded_ids:
            if path.endswith(suffix):
                return path

        # Fallback for files that use the common ATLAS shape [{DSID: {...}}]
        return "/0/" + value

    return normalize_pointer(value)


def expand_existing_ids(start_id: str, end_id: str, loaded_ids: list[str]) -> list[str]:
    """
    Expand a DSID range using only DSIDs that actually exist in the loaded JSON.

    Example:
        loaded IDs: /0/301204, /0/301209, /0/301243, /0/301247

        301209 -> 301247 expands to:
        /0/301209, /0/301243, /0/301247
    """

    if not loaded_ids:
        raise ValueError("No IDs have been discovered. Load a JSON file first.")

    start_id = normalize_dsid_input(start_id, loaded_ids)
    end_id = normalize_dsid_input(end_id, loaded_ids)

    try:
        start_num = int(start_id.split("/")[-1])
        end_num = int(end_id.split("/")[-1])
    except ValueError as exc:
        raise ValueError("Start and end DSIDs must end with numeric values.") from exc

    if end_num < start_num:
        raise ValueError("End DSID must be greater than or equal to Start DSID.")

    selected: list[str] = []

    for path in loaded_ids:
        try:
            dsid = int(path.split("/")[-1])
        except ValueError:
            continue

        if start_num <= dsid <= end_num:
            selected.append(path)

    if not selected:
        raise ValueError(
            f"No discovered DSIDs exist in the selected range {start_num} to {end_num}."
        )

    return selected


def parse_json_value(raw: str) -> Any:
    raw = raw.strip()
    if raw == "":
        raise ValueError("Value cannot be empty.")
    return json.loads(raw)


def safe_json_clone(value: Any) -> Any:
    return json.loads(json.dumps(value))


def json_key(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def split_dsid_path(path: str, loaded_ids: list[str]) -> tuple[str, str]:
    """
    Split a path such as /0/301209/physics_short into:
        /0/301209
        /physics_short

    It prefers known loaded DSID paths, then falls back to the last numeric
    segment in the path.
    """

    path = normalize_pointer(path)

    for dsid_path in sorted(loaded_ids, key=len, reverse=True):
        if path == dsid_path:
            return dsid_path, ""
        if path.startswith(dsid_path + "/"):
            return dsid_path, path[len(dsid_path):]

    parts = path.strip("/").split("/")
    numeric_indices = [i for i, token in enumerate(parts) if token.isdigit()]

    if not numeric_indices:
        return "", path

    idx = numeric_indices[-1]
    dsid_path = "/" + "/".join(parts[: idx + 1])
    subpath_parts = parts[idx + 1 :]
    subpath = "/" + "/".join(subpath_parts) if subpath_parts else ""

    return dsid_path, subpath


def summarize_dsid_span(ids: list[str]) -> str:
    if not ids:
        return ""
    if len(ids) == 1:
        return ids[0]
    return f"{ids[0]} .. {ids[-1]}"


def split_into_complete_loaded_blocks(ids: list[str], loaded_ids: list[str]) -> list[list[str]]:
    """
    Split imported DSID paths into blocks that are contiguous in the currently
    loaded dataset.

    A block is only considered a mass/blanket operation if every loaded DSID
    between the first and last imported DSID is also present in the imported
    patch.

    Example:
        loaded:   301204, 301205, 402303
        imported: 301204, 402303

    returns:
        [[/0/301204], [/0/402303]]

    so the import will not summarize this as /0/301204 .. /0/402303.
    """

    if not ids:
        return []

    id_set = set(ids)

    if loaded_ids:
        known = [path for path in loaded_ids if path in id_set]

        # Include any imported paths not found in loaded_ids as isolated blocks.
        known_set = set(known)
        unknown = [path for path in ids if path not in known_set]

        blocks: list[list[str]] = []
        current: list[str] = []

        for path in loaded_ids:
            if path in id_set:
                current.append(path)
            elif current:
                blocks.append(current)
                current = []

        if current:
            blocks.append(current)

        blocks.extend([[path] for path in unknown])
        return blocks

    # Without a loaded dataset, we cannot prove what is really consecutive.
    # Keep adjacent numeric IDs together only when they are literally consecutive.
    sorted_ids = sorted(ids, key=lambda p: int(p.split("/")[-1]))
    blocks = []
    current = [sorted_ids[0]]

    for path in sorted_ids[1:]:
        previous_num = int(current[-1].split("/")[-1])
        current_num = int(path.split("/")[-1])

        if current_num == previous_num + 1:
            current.append(path)
        else:
            blocks.append(current)
            current = [path]

    blocks.append(current)
    return blocks




class JsonPatchMassEditor(tk.Tk):
    def __init__(self) -> None:
        super().__init__()

        self.title("JSON Patch Mass Editor v8")
        self.geometry("1300x820")
        self.minsize(1100, 720)

        self.json_path: Optional[Path] = None
        self.loaded_json: Any = None
        self.loaded_ids: list[str] = []
        self.filtered_ids: list[str] = []
        self.last_scan_report: Optional[DsidScanReport] = None
        self.patch_queue: list[PatchTemplate] = []
        self.has_unexported_changes = False
        self.editing_index: Optional[int] = None

        self._build_style()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("Title.TLabel", font=("Segoe UI", 14, "bold"))
        style.configure("Small.TLabel", font=("Segoe UI", 9))

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=10)
        root.pack(fill="both", expand=True)

        header = ttk.Frame(root)
        header.pack(fill="x")

        ttk.Label(header, text="JSON Patch Mass Editor v8", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text=(
                "Load a JSON file, discover DSIDs, queue patch operations, "
                "then export a standard JSON Patch file."
            ),
            style="Small.TLabel",
        ).pack(anchor="w", pady=(2, 10))

        top = ttk.Frame(root)
        top.pack(fill="x")

        ttk.Button(top, text="Load JSON File", command=self.load_json_file).pack(side="left")
        ttk.Button(top, text="Load Existing Patch", command=self.load_patch_file).pack(side="left", padx=6)
        ttk.Button(top, text="Rescan DSIDs", command=self.rescan_ids).pack(side="left")
        ttk.Button(top, text="Scan Report", command=self.show_scan_report).pack(side="left", padx=6)
        ttk.Button(top, text="Export Patch", command=self.export_patch).pack(side="right")

        info = ttk.Frame(root)
        info.pack(fill="x", pady=(10, 0))

        self.file_label = ttk.Label(info, text="No JSON loaded.")
        self.file_label.pack(anchor="w")

        self.ids_label = ttk.Label(info, text="DSIDs found: 0")
        self.ids_label.pack(anchor="w")

        main_pane = ttk.Panedwindow(root, orient="vertical")
        main_pane.pack(fill="both", expand=True, pady=(10, 0))

        upper = ttk.Frame(main_pane)
        main_pane.add(upper, weight=5)

        body = ttk.Panedwindow(upper, orient="horizontal")
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body, padding=(0, 0, 8, 0))
        right = ttk.Frame(body, padding=(8, 0, 0, 0))

        body.add(left, weight=2)
        body.add(right, weight=3)

        ids_box = ttk.LabelFrame(left, text="Loaded DSIDs", padding=8)
        ids_box.pack(fill="both", expand=True)

        ids_search_row = ttk.Frame(ids_box)
        ids_search_row.pack(fill="x", pady=(0, 6))

        ttk.Label(ids_search_row, text="Search:").pack(side="left")
        self.dsid_search_var = tk.StringVar()
        self.dsid_search_var.trace_add("write", lambda *_args: self.refresh_dsid_list())
        ttk.Entry(ids_search_row, textvariable=self.dsid_search_var).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(ids_search_row, text="Clear", command=self.clear_dsid_search).pack(side="left")

        ids_list_frame = ttk.Frame(ids_box)
        ids_list_frame.pack(fill="both", expand=True)

        self.ids_list = tk.Listbox(ids_list_frame, height=12, activestyle="dotbox")
        ids_scroll = ttk.Scrollbar(ids_list_frame, orient="vertical", command=self.ids_list.yview)
        self.ids_list.configure(yscrollcommand=ids_scroll.set)
        self.ids_list.pack(side="left", fill="both", expand=True)
        ids_scroll.pack(side="right", fill="y")

        queue_box = ttk.LabelFrame(left, text="Patch Queue", padding=8)
        queue_box.pack(fill="both", expand=True, pady=(10, 0))

        queue_search_row = ttk.Frame(queue_box)
        queue_search_row.pack(fill="x", pady=(0, 6))

        ttk.Label(queue_search_row, text="Search:").pack(side="left")
        self.patch_search_var = tk.StringVar()
        self.patch_search_var.trace_add("write", lambda *_args: self.refresh_queue_list())
        ttk.Entry(queue_search_row, textvariable=self.patch_search_var).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(queue_search_row, text="Clear", command=self.clear_patch_search).pack(side="left")

        queue_list_frame = ttk.Frame(queue_box)
        queue_list_frame.pack(fill="both", expand=True)

        self.queue_list = tk.Listbox(queue_list_frame, height=12, activestyle="dotbox")
        self.queue_list.bind("<Double-Button-1>", self.edit_selected_template)
        queue_scroll = ttk.Scrollbar(queue_list_frame, orient="vertical", command=self.queue_list.yview)
        self.queue_list.configure(yscrollcommand=queue_scroll.set)
        self.queue_list.pack(side="left", fill="both", expand=True)
        queue_scroll.pack(side="right", fill="y")

        queue_buttons = ttk.Frame(left)
        queue_buttons.pack(fill="x", pady=(6, 0))

        ttk.Button(queue_buttons, text="Remove Selected", command=self.remove_selected_template).pack(side="left")
        ttk.Button(queue_buttons, text="Clear Queue", command=self.clear_queue).pack(side="left", padx=6)
        ttk.Button(queue_buttons, text="Preview Patch JSON", command=self.preview_patch).pack(side="right")

        builder = ttk.LabelFrame(right, text="Operation Builder", padding=10)
        builder.pack(fill="both", expand=True)

        op_row = ttk.Frame(builder)
        op_row.pack(fill="x")

        ttk.Label(op_row, text="Operation:").pack(side="left")

        self.op_var = tk.StringVar(value="add")
        self.op_combo = ttk.Combobox(
            op_row,
            textvariable=self.op_var,
            values=["add", "remove", "replace", "copy", "move", "test"],
            state="readonly",
            width=16,
        )
        self.op_combo.pack(side="left", padx=6)
        self.op_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_op_frames())

        self.form_area = ttk.Frame(builder)
        self.form_area.pack(fill="both", expand=True, pady=(10, 0))

        self.range_frame = ttk.LabelFrame(self.form_area, text="Range / Path", padding=8)
        self.copy_frame = ttk.LabelFrame(self.form_area, text="Copy", padding=8)
        self.move_frame = ttk.LabelFrame(self.form_area, text="Move", padding=8)

        self._build_range_frame()
        self._build_copy_frame()
        self._build_move_frame()

        self.action_row = ttk.Frame(builder)
        self.action_row.pack(fill="x", pady=(10, 0))

        self.add_button = ttk.Button(self.action_row, text="Add Operation to Queue", command=self.add_template)
        self.add_button.pack(side="left")
        self.clear_button = ttk.Button(self.action_row, text="Clear Builder", command=self.clear_builder)
        self.clear_button.pack(side="left", padx=6)

        self.save_edit_button = ttk.Button(self.action_row, text="Save", command=self.save_template_edit)
        self.dont_save_edit_button = ttk.Button(self.action_row, text="Don't Save", command=self.cancel_template_edit)

        self.hint = ttk.Label(
            builder,
            text=(
                "You can type DSIDs as bare numbers, like 301209, or as full paths, like /0/301209. "
                "Ranges only include DSIDs actually discovered in the loaded file."
            ),
            wraplength=560,
            style="Small.TLabel",
            justify="left",
        )
        self.hint.pack(fill="x", pady=(10, 0))

        self.refresh_op_frames()

        preview_box = ttk.LabelFrame(main_pane, text="Patch Preview", padding=8)
        main_pane.add(preview_box, weight=2)

        self.preview_text = scrolledtext.ScrolledText(preview_box, height=8, wrap="none")
        self.preview_text.pack(fill="both", expand=True)
        self.preview_text.insert("1.0", "Load a JSON file, add operations, then export or preview the patch.")
        self.preview_text.configure(state="disabled")

    def _build_range_frame(self) -> None:
        self.range_frame.grid_columnconfigure(1, weight=1)
        self.range_frame.grid_columnconfigure(3, weight=1)

        ttk.Label(self.range_frame, text="Start DSID:").grid(row=0, column=0, sticky="w", padx=(0, 6), pady=4)
        self.start_id_var = tk.StringVar()
        start_box = ttk.Frame(self.range_frame)
        start_box.grid(row=0, column=1, sticky="ew", pady=4)
        start_box.grid_columnconfigure(0, weight=1)
        ttk.Entry(start_box, textvariable=self.start_id_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(start_box, text="◀", width=3, command=lambda: self.use_selected_dsid(self.start_id_var)).grid(row=0, column=1, padx=(4, 0))

        ttk.Label(self.range_frame, text="End DSID:").grid(row=0, column=2, sticky="w", padx=(12, 6), pady=4)
        self.end_id_var = tk.StringVar()
        end_box = ttk.Frame(self.range_frame)
        end_box.grid(row=0, column=3, sticky="ew", pady=4)
        end_box.grid_columnconfigure(0, weight=1)
        ttk.Entry(end_box, textvariable=self.end_id_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(end_box, text="◀", width=3, command=lambda: self.use_selected_dsid(self.end_id_var)).grid(row=0, column=1, padx=(4, 0))

        ttk.Label(self.range_frame, text="Optional subpath:").grid(row=1, column=0, sticky="w", padx=(0, 6), pady=4)
        self.subpath_var = tk.StringVar()
        ttk.Entry(self.range_frame, textvariable=self.subpath_var).grid(
            row=1, column=1, columnspan=3, sticky="ew", pady=4
        )

        ttk.Label(self.range_frame, text="Value (JSON):").grid(row=2, column=0, sticky="nw", padx=(0, 6), pady=4)
        self.value_text = scrolledtext.ScrolledText(self.range_frame, height=9, wrap="word")
        self.value_text.grid(row=2, column=1, columnspan=3, sticky="nsew", pady=4)

        self.range_frame.grid_rowconfigure(2, weight=1)

    def _build_copy_frame(self) -> None:
        self.copy_frame.grid_columnconfigure(1, weight=1)
        self.copy_frame.grid_columnconfigure(3, weight=1)

        ttk.Label(self.copy_frame, text="Copy from DSID:").grid(row=0, column=0, sticky="w", padx=(0, 6), pady=4)
        self.copy_from_id_var = tk.StringVar()
        copy_from_box = ttk.Frame(self.copy_frame)
        copy_from_box.grid(row=0, column=1, sticky="ew", pady=4)
        copy_from_box.grid_columnconfigure(0, weight=1)
        ttk.Entry(copy_from_box, textvariable=self.copy_from_id_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(copy_from_box, text="◀", width=3, command=lambda: self.use_selected_dsid(self.copy_from_id_var)).grid(row=0, column=1, padx=(4, 0))

        ttk.Label(self.copy_frame, text="Source path:").grid(row=0, column=2, sticky="w", padx=(12, 6), pady=4)
        self.copy_from_path_var = tk.StringVar()
        ttk.Entry(self.copy_frame, textvariable=self.copy_from_path_var).grid(row=0, column=3, sticky="ew", pady=4)

        ttk.Label(self.copy_frame, text="Copy to start DSID:").grid(row=1, column=0, sticky="w", padx=(0, 6), pady=4)
        self.copy_to_start_id_var = tk.StringVar()
        copy_to_start_box = ttk.Frame(self.copy_frame)
        copy_to_start_box.grid(row=1, column=1, sticky="ew", pady=4)
        copy_to_start_box.grid_columnconfigure(0, weight=1)
        ttk.Entry(copy_to_start_box, textvariable=self.copy_to_start_id_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(copy_to_start_box, text="◀", width=3, command=lambda: self.use_selected_dsid(self.copy_to_start_id_var)).grid(row=0, column=1, padx=(4, 0))

        ttk.Label(self.copy_frame, text="Copy to end DSID:").grid(row=1, column=2, sticky="w", padx=(12, 6), pady=4)
        self.copy_to_end_id_var = tk.StringVar()
        copy_to_end_box = ttk.Frame(self.copy_frame)
        copy_to_end_box.grid(row=1, column=3, sticky="ew", pady=4)
        copy_to_end_box.grid_columnconfigure(0, weight=1)
        ttk.Entry(copy_to_end_box, textvariable=self.copy_to_end_id_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(copy_to_end_box, text="◀", width=3, command=lambda: self.use_selected_dsid(self.copy_to_end_id_var)).grid(row=0, column=1, padx=(4, 0))

        ttk.Label(self.copy_frame, text="Destination path:").grid(row=2, column=0, sticky="w", padx=(0, 6), pady=4)
        self.copy_to_path_var = tk.StringVar()
        ttk.Entry(self.copy_frame, textvariable=self.copy_to_path_var).grid(
            row=2, column=1, columnspan=3, sticky="ew", pady=4
        )

    def _build_move_frame(self) -> None:
        self.move_frame.grid_columnconfigure(1, weight=1)
        self.move_frame.grid_columnconfigure(3, weight=1)

        ttk.Label(self.move_frame, text="Move from DSID:").grid(row=0, column=0, sticky="w", padx=(0, 6), pady=4)
        self.move_from_id_var = tk.StringVar()
        move_from_box = ttk.Frame(self.move_frame)
        move_from_box.grid(row=0, column=1, sticky="ew", pady=4)
        move_from_box.grid_columnconfigure(0, weight=1)
        ttk.Entry(move_from_box, textvariable=self.move_from_id_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(move_from_box, text="◀", width=3, command=lambda: self.use_selected_dsid(self.move_from_id_var)).grid(row=0, column=1, padx=(4, 0))

        ttk.Label(self.move_frame, text="Source path:").grid(row=0, column=2, sticky="w", padx=(12, 6), pady=4)
        self.move_from_path_var = tk.StringVar()
        ttk.Entry(self.move_frame, textvariable=self.move_from_path_var).grid(row=0, column=3, sticky="ew", pady=4)

        ttk.Label(self.move_frame, text="Move to DSID:").grid(row=1, column=0, sticky="w", padx=(0, 6), pady=4)
        self.move_to_id_var = tk.StringVar()
        move_to_box = ttk.Frame(self.move_frame)
        move_to_box.grid(row=1, column=1, sticky="ew", pady=4)
        move_to_box.grid_columnconfigure(0, weight=1)
        ttk.Entry(move_to_box, textvariable=self.move_to_id_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(move_to_box, text="◀", width=3, command=lambda: self.use_selected_dsid(self.move_to_id_var)).grid(row=0, column=1, padx=(4, 0))

        ttk.Label(self.move_frame, text="Destination path:").grid(row=1, column=2, sticky="w", padx=(12, 6), pady=4)
        self.move_to_path_var = tk.StringVar()
        ttk.Entry(self.move_frame, textvariable=self.move_to_path_var).grid(row=1, column=3, sticky="ew", pady=4)

    def refresh_op_frames(self) -> None:
        for child in self.form_area.winfo_children():
            child.pack_forget()

        op = self.op_var.get()

        if op in {"add", "remove", "replace", "test"}:
            self.range_frame.pack(fill="both", expand=True)
        elif op == "copy":
            self.copy_frame.pack(fill="both", expand=True)
        elif op == "move":
            self.move_frame.pack(fill="both", expand=True)

        self._set_field_enablement()

    def _set_field_enablement(self) -> None:
        op = self.op_var.get()

        state_range = "normal" if op in {"add", "remove", "replace", "test"} else "disabled"
        state_copy = "normal" if op == "copy" else "disabled"
        state_move = "normal" if op == "move" else "disabled"

        self._set_children_state(self.range_frame, state_range)
        self._set_children_state(self.copy_frame, state_copy)
        self._set_children_state(self.move_frame, state_move)

    def _set_children_state(self, parent: tk.Widget, state: str) -> None:
        for widget in parent.winfo_children():
            if isinstance(widget, (ttk.Entry, ttk.Button, tk.Text, scrolledtext.ScrolledText)):
                try:
                    widget.configure(state=state)
                except tk.TclError:
                    pass
            self._set_children_state(widget, state)

    def get_selected_dsid(self) -> str:
        sel = self.ids_list.curselection()

        if not sel:
            raise ValueError("Select a DSID from the loaded DSIDs list first.")

        return self.ids_list.get(sel[0])


    def use_selected_dsid(self, target_var: tk.StringVar) -> None:
        try:
            target_var.set(self.get_selected_dsid())
        except Exception as e:
            messagebox.showinfo("No DSID selected", str(e))

    def mark_dirty(self) -> None:
        self.has_unexported_changes = True

    def mark_clean(self) -> None:
        self.has_unexported_changes = False

    def templates_from_patch_ops(self, patch_data: list[dict[str, Any]]) -> list[PatchTemplate]:
        """
        Import existing patches. If multiple operations are the same operation,
        same value, and same subpath across different DSIDs, collapse them into
        one imported mass queue item while preserving the exact imported DSID list. Single supported DSID operations are also imported as editable one-DSID templates.
        """

        groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
        passthrough: list[dict[str, Any]] = []

        for idx, raw in enumerate(patch_data, start=1):
            item = safe_json_clone(raw)
            op = str(item.get("op", "")).lower()
            path = item.get("path", "")

            dsid_path, subpath = split_dsid_path(path, self.loaded_ids)

            if op in {"add", "remove", "replace", "test"} and dsid_path:
                key: tuple[Any, ...] = (
                    op,
                    subpath,
                    json_key(item.get("value")) if op in {"add", "replace", "test"} else "",
                )
                groups.setdefault(key, []).append(
                    {
                        "idx": idx,
                        "raw": item,
                        "dsid_path": dsid_path,
                        "subpath": subpath,
                    }
                )
                continue

            if op == "copy" and "from" in item and dsid_path:
                from_path = normalize_pointer(str(item.get("from", "")))
                key = ("copy", from_path, subpath)
                groups.setdefault(key, []).append(
                    {
                        "idx": idx,
                        "raw": item,
                        "dsid_path": dsid_path,
                        "subpath": subpath,
                    }
                )
                continue

            passthrough.append({"idx": idx, "raw": item})

        templates_with_order: list[tuple[int, PatchTemplate]] = []

        for key, items in groups.items():
            first_idx = min(int(i["idx"]) for i in items)
            op = str(key[0])
            items_sorted = sorted(items, key=lambda x: int(str(x["dsid_path"]).split("/")[-1]))

            ids_to_items = {str(i["dsid_path"]): i for i in items_sorted}
            blocks = split_into_complete_loaded_blocks(list(ids_to_items.keys()), self.loaded_ids)

            for block in blocks:
                block_items = [ids_to_items[path] for path in block]
                block_first_idx = min(int(i["idx"]) for i in block_items)
                subpath = str(block_items[0]["subpath"])
                summary = f"IMPORTED {op} {summarize_dsid_span(block)}" + (f" {subpath}" if subpath else "")

                if op == "copy":
                    from_path = str(key[1])
                    from_dsid, from_subpath = split_dsid_path(from_path, self.loaded_ids)

                    if from_dsid:
                        template = PatchTemplate(
                            op="copy_imported_mass",
                            summary=summary,
                            payload={
                                "ids": block,
                                "from": from_path,
                                "from_id": from_dsid,
                                "from_path": from_subpath,
                                "subpath": subpath,
                                "ops": [safe_json_clone(i["raw"]) for i in block_items],
                            },
                        )
                        templates_with_order.append((block_first_idx, template))
                    else:
                        # The destination is DSID-based, but the source is not compatible with
                        # the copy form. Keep it raw rather than guessing.
                        for block_item in block_items:
                            raw = block_item["raw"]
                            raw_summary = f"IMPORTED {block_item['idx']}: {str(raw.get('op', 'raw')).upper()} {raw.get('path', '')}"
                            templates_with_order.append(
                                (
                                    int(block_item["idx"]),
                                    PatchTemplate(op="raw", summary=raw_summary, payload={"ops": [safe_json_clone(raw)]}),
                                )
                            )
                else:
                    payload = {
                        "imported_op": op,
                        "ids": block,
                        "subpath": subpath,
                        "ops": [safe_json_clone(i["raw"]) for i in block_items],
                    }
                    if op in {"add", "replace", "test"}:
                        payload["value"] = safe_json_clone(block_items[0]["raw"].get("value"))

                    template = PatchTemplate(op="imported_mass", summary=summary, payload=payload)
                    templates_with_order.append((block_first_idx, template))

        for item in passthrough:
            raw = item["raw"]
            summary = f"IMPORTED {item['idx']}: {str(raw.get('op', 'raw')).upper()} {raw.get('path', '')}"
            templates_with_order.append(
                (int(item["idx"]), PatchTemplate(op="raw", summary=summary, payload={"ops": [safe_json_clone(raw)]}))
            )

        return [template for _idx, template in sorted(templates_with_order, key=lambda pair: pair[0])]

    def load_patch_file(self) -> None:
        filename = filedialog.askopenfilename(
            title="Open existing JSON Patch file",
            filetypes=[("JSON Patch files", "*.json"), ("All files", "*.*")],
        )

        if not filename:
            return

        try:
            with open(filename, "r", encoding="utf-8") as f:
                patch_data = json.load(f)

            if not isinstance(patch_data, list):
                raise ValueError("A JSON Patch file must contain a top-level JSON array.")

            for i, item in enumerate(patch_data, start=1):
                if not isinstance(item, dict):
                    raise ValueError(f"Patch operation #{i} is not a JSON object.")
                if "op" not in item or "path" not in item:
                    raise ValueError(f"Patch operation #{i} must contain at least 'op' and 'path'.")

            imported_templates = self.templates_from_patch_ops(patch_data)

            for template in imported_templates:
                self.patch_queue.append(template)

            self.refresh_queue_list()
            self.mark_dirty()
            grouped_count = sum(1 for t in imported_templates if t.op in {"imported_mass", "copy_imported_mass"})
            self.preview_patch_text(
                f"Loaded {len(patch_data)} patch operations from {filename}.\n"
                f"Imported queue items: {len(imported_templates)}.\n"
                f"Recognized mass/blanket groups: {grouped_count}."
            )

        except Exception as e:
            messagebox.showerror("Patch load failed", f"Could not load patch file:\n{e}")


    def clear_dsid_search(self) -> None:
        self.dsid_search_var.set("")

    def clear_patch_search(self) -> None:
        self.patch_search_var.set("")

    def refresh_dsid_list(self) -> None:
        query = self.dsid_search_var.get().strip().lower() if hasattr(self, "dsid_search_var") else ""

        if query:
            self.filtered_ids = [path for path in self.loaded_ids if query in path.lower()]
        else:
            self.filtered_ids = list(self.loaded_ids)

        self.ids_list.delete(0, tk.END)

        for path in self.filtered_ids:
            self.ids_list.insert(tk.END, path)

        if query:
            self.ids_label.configure(text=f"DSIDs found: {len(self.loaded_ids)} | matching search: {len(self.filtered_ids)}")
        else:
            duplicate_note = ""
            if self.last_scan_report and self.last_scan_report.duplicate_dsid_numbers:
                duplicate_note = f" | duplicate DSID numbers: {self.last_scan_report.duplicate_dsid_numbers}"
            self.ids_label.configure(text=f"DSIDs found: {len(self.loaded_ids)}{duplicate_note}")

    def refresh_queue_list(self) -> None:
        query = self.patch_search_var.get().strip().lower() if hasattr(self, "patch_search_var") else ""

        self.queue_list.delete(0, tk.END)

        for idx, template in enumerate(self.patch_queue):
            display = f"{idx + 1}: {template.summary}"
            if not query or query in display.lower():
                self.queue_list.insert(tk.END, display)

    def get_selected_queue_index(self) -> Optional[int]:
        sel = self.queue_list.curselection()

        if not sel:
            return None

        visible_text = self.queue_list.get(sel[0])
        match = re.match(r"^(\d+):", visible_text)

        if match:
            return int(match.group(1)) - 1

        return sel[0]

    def show_scan_report(self) -> None:
        if self.last_scan_report is None:
            messagebox.showinfo("No scan report", "Load or rescan a JSON dataset first.")
            return

        dialog = tk.Toplevel(self)
        dialog.title("DSID Scan Report")
        dialog.geometry("760x520")
        dialog.transient(self)

        frame = ttk.Frame(dialog, padding=10)
        frame.pack(fill="both", expand=True)

        text = scrolledtext.ScrolledText(frame, wrap="none")
        text.pack(fill="both", expand=True)
        text.insert("1.0", self.last_scan_report.to_text())
        text.configure(state="disabled")

        ttk.Button(frame, text="Close", command=dialog.destroy).pack(anchor="e", pady=(8, 0))

    def load_json_file(self) -> None:
        filename = filedialog.askopenfilename(
            title="Open JSON file",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )

        if not filename:
            return

        try:
            with open(filename, "r", encoding="utf-8") as f:
                self.loaded_json = json.load(f)

            self.json_path = Path(filename)
            self.file_label.configure(text=f"Loaded: {self.json_path}")
            self.rescan_ids()

        except Exception as e:
            messagebox.showerror("Load failed", f"Could not read JSON file:\n{e}")

    def rescan_ids(self) -> None:
        if self.loaded_json is None:
            return

        try:
            self.loaded_ids, self.last_scan_report = scan_dsids(self.loaded_json)
        except Exception as e:
            messagebox.showerror("DSID scan failed", f"Could not scan DSIDs:\n{e}")
            return

        self.refresh_dsid_list()

        if self.loaded_ids:
            first = self.loaded_ids[0]
            last = self.loaded_ids[-1]
            self.preview_patch_text(
                f"Loaded {len(self.loaded_ids)} DSID paths. First: {first} | Last: {last}\n"
                "Use Scan Report if this count is lower than expected."
            )
        else:
            self.preview_patch_text("No DSID metadata objects were discovered. Use Scan Report for details.")


    def add_template(self) -> None:
        op = self.op_var.get().strip()

        try:
            template = self._collect_template(op)
        except Exception as e:
            messagebox.showerror("Invalid operation", str(e))
            return

        self.patch_queue.append(template)
        self.refresh_queue_list()
        self.mark_dirty()
        self.preview_patch_text(f"Queued: {template.summary}")
        self.clear_builder(keep_op=True)

    def _collect_template(self, op: str) -> PatchTemplate:
        if op in {"add", "remove", "replace", "test"}:
            start_id = normalize_dsid_input(self.start_id_var.get(), self.loaded_ids)
            end_id = normalize_dsid_input(self.end_id_var.get(), self.loaded_ids)

            if not start_id or not end_id:
                raise ValueError("Start DSID and End DSID are required.")

            subpath = normalize_pointer(self.subpath_var.get())

            payload = {
                "start_id": start_id,
                "end_id": end_id,
                "subpath": subpath,
            }

            if op in {"add", "replace", "test"}:
                value = parse_json_value(self.value_text.get("1.0", "end"))
                payload["value"] = value

            summary = f"{op.upper()} {start_id} .. {end_id}" + (f" {subpath}" if subpath else "")
            return PatchTemplate(op=op, summary=summary, payload=payload)

        if op == "copy":
            src_id = normalize_dsid_input(self.copy_from_id_var.get(), self.loaded_ids)
            src_path = normalize_pointer(self.copy_from_path_var.get())
            to_start = normalize_dsid_input(self.copy_to_start_id_var.get(), self.loaded_ids)
            to_end = normalize_dsid_input(self.copy_to_end_id_var.get(), self.loaded_ids)
            dst_path = normalize_pointer(self.copy_to_path_var.get())

            if not (src_id and src_path and to_start and to_end and dst_path):
                raise ValueError(
                    "Copy requires source DSID, source path, destination start DSID, "
                    "destination end DSID, and destination path."
                )

            payload = {
                "from_id": src_id,
                "from_path": src_path,
                "to_start_id": to_start,
                "to_end_id": to_end,
                "to_path": dst_path,
            }

            summary = f"COPY {src_id}{src_path} -> {to_start}..{to_end}{dst_path}"
            return PatchTemplate(op=op, summary=summary, payload=payload)

        if op == "move":
            src_id = normalize_dsid_input(self.move_from_id_var.get(), self.loaded_ids)
            src_path = normalize_pointer(self.move_from_path_var.get())
            dst_id = normalize_dsid_input(self.move_to_id_var.get(), self.loaded_ids)
            dst_path = normalize_pointer(self.move_to_path_var.get())

            if not (src_id and src_path and dst_id and dst_path):
                raise ValueError("Move requires source DSID, source path, destination DSID, and destination path.")

            payload = {
                "from_id": src_id,
                "from_path": src_path,
                "to_id": dst_id,
                "to_path": dst_path,
            }

            summary = f"MOVE {src_id}{src_path} -> {dst_id}{dst_path}"
            return PatchTemplate(op=op, summary=summary, payload=payload)

        raise ValueError(f"Unsupported operation: {op}")

    def remove_selected_template(self) -> None:
        idx = self.get_selected_queue_index()

        if idx is None:
            return

        del self.patch_queue[idx]
        self.refresh_queue_list()
        self.mark_dirty()
        self.preview_patch_text(f"Removed queued operation #{idx + 1}.")


    def clear_queue(self) -> None:
        self.patch_queue.clear()
        self.refresh_queue_list()
        self.mark_dirty()
        self.preview_patch_text("Queue cleared.")

    def clear_builder(self, keep_op: bool = False) -> None:
        if not keep_op:
            self.op_var.set("add")

        self.start_id_var.set("")
        self.end_id_var.set("")
        self.subpath_var.set("")
        self.value_text.delete("1.0", tk.END)

        self.copy_from_id_var.set("")
        self.copy_from_path_var.set("")
        self.copy_to_start_id_var.set("")
        self.copy_to_end_id_var.set("")
        self.copy_to_path_var.set("")

        self.move_from_id_var.set("")
        self.move_from_path_var.set("")
        self.move_to_id_var.set("")
        self.move_to_path_var.set("")

        self.refresh_op_frames()

    def expand_templates(self) -> list[dict[str, Any]]:
        patch_ops: list[dict[str, Any]] = []

        for template in self.patch_queue:
            patch_ops.extend(self._expand_template(template))

        return patch_ops

    def _expand_template(self, template: PatchTemplate) -> list[dict[str, Any]]:
        op = template.op
        p = template.payload

        if op == "raw":
            return safe_json_clone(p.get("ops", []))

        if op == "imported_mass":
            imported_op = p["imported_op"]
            out: list[dict[str, Any]] = []
            for dsid_path in p["ids"]:
                item: dict[str, Any] = {
                    "op": imported_op,
                    "path": join_pointer(dsid_path, p.get("subpath", "")),
                }
                if imported_op in {"add", "replace", "test"}:
                    item["value"] = safe_json_clone(p.get("value"))
                out.append(item)
            return out

        if op == "copy_imported_mass":
            return [
                {
                    "op": "copy",
                    "from": p["from"],
                    "path": join_pointer(dsid_path, p.get("subpath", "")),
                }
                for dsid_path in p["ids"]
            ]

        if op in {"add", "remove", "replace", "test"}:
            ids = expand_existing_ids(p["start_id"], p["end_id"], self.loaded_ids)
            subpath = p.get("subpath", "")

            out: list[dict[str, Any]] = []

            for dsid_path in ids:
                path = join_pointer(dsid_path, subpath)
                item: dict[str, Any] = {
                    "op": op,
                    "path": path,
                }

                if op in {"add", "replace", "test"}:
                    item["value"] = p["value"]

                out.append(item)

            return out

        if op == "copy":
            ids = expand_existing_ids(p["to_start_id"], p["to_end_id"], self.loaded_ids)

            out = []

            for dsid_path in ids:
                out.append(
                    {
                        "op": "copy",
                        "from": join_pointer(p["from_id"], p["from_path"]),
                        "path": join_pointer(dsid_path, p["to_path"]),
                    }
                )

            return out

        if op == "move":
            return [
                {
                    "op": "move",
                    "from": join_pointer(p["from_id"], p["from_path"]),
                    "path": join_pointer(p["to_id"], p["to_path"]),
                }
            ]

        raise ValueError(f"Unsupported operation: {op}")

    def preview_patch(self) -> None:
        try:
            patch_ops = self.expand_templates()
        except Exception as e:
            messagebox.showerror("Preview failed", str(e))
            return

        self.preview_patch_text(json.dumps(patch_ops, indent=2, ensure_ascii=False))

    def export_patch(self) -> bool:
        if not self.patch_queue:
            messagebox.showinfo("Nothing to export", "Queue is empty.")
            return False

        try:
            patch_ops = self.expand_templates()
        except Exception as e:
            messagebox.showerror("Export failed", str(e))
            return False

        default_name = "patch.json"

        if self.json_path is not None:
            default_name = f"{self.json_path.stem}.patch.json"

        out = filedialog.asksaveasfilename(
            title="Save patch file",
            defaultextension=".json",
            initialfile=default_name,
            filetypes=[("JSON Patch", "*.json"), ("All files", "*.*")],
        )

        if not out:
            return False

        try:
            with open(out, "w", encoding="utf-8") as f:
                json.dump(patch_ops, f, indent=2, ensure_ascii=False)
                f.write("\n")

        except Exception as e:
            messagebox.showerror("Save failed", f"Could not write patch file:\n{e}")
            return False

        self.mark_clean()
        self.preview_patch_text(f"Patch exported to {out}\nTotal operations: {len(patch_ops)}")
        messagebox.showinfo("Export complete", f"Created patch file with {len(patch_ops)} operations.")
        return True


    def edit_selected_template(self, _event: object = None) -> None:
        idx = self.get_selected_queue_index()

        if idx is None:
            return

        template = self.patch_queue[idx]

        if template.op == "raw":
            messagebox.showinfo(
                "Raw import",
                "This imported operation cannot be edited in the form because it does not match a supported mass-edit template."
            )
            return

        self.editing_index = idx
        self.populate_builder_from_template(template)
        self.set_edit_mode(True)


    def populate_builder_from_template(self, template: PatchTemplate) -> None:
        self.clear_builder(keep_op=False)

        op = template.op
        p = template.payload

        if op == "imported_mass":
            op = str(p["imported_op"])

        if op == "copy_imported_mass":
            op = "copy"

        self.op_var.set(op)
        self.refresh_op_frames()

        if template.op in {"add", "remove", "replace", "test"}:
            self.start_id_var.set(p["start_id"])
            self.end_id_var.set(p["end_id"])
            self.subpath_var.set(p.get("subpath", ""))
            if template.op in {"add", "replace", "test"}:
                self.value_text.insert("1.0", json.dumps(p.get("value"), indent=2, ensure_ascii=False))
            return

        if template.op == "imported_mass":
            ids = p.get("ids", [])
            self.start_id_var.set(ids[0] if ids else "")
            self.end_id_var.set(ids[-1] if ids else "")
            self.subpath_var.set(p.get("subpath", ""))
            if op in {"add", "replace", "test"}:
                self.value_text.insert("1.0", json.dumps(p.get("value"), indent=2, ensure_ascii=False))
            return

        if template.op == "copy":
            self.copy_from_id_var.set(p["from_id"])
            self.copy_from_path_var.set(p["from_path"])
            self.copy_to_start_id_var.set(p["to_start_id"])
            self.copy_to_end_id_var.set(p["to_end_id"])
            self.copy_to_path_var.set(p["to_path"])
            return

        if template.op == "copy_imported_mass":
            from_path = p.get("from", "")
            from_id = p.get("from_id")
            from_subpath = p.get("from_path")

            if not from_id:
                from_id, from_subpath = split_dsid_path(from_path, self.loaded_ids)

            ids = p.get("ids", [])
            self.copy_from_id_var.set(from_id or from_path)
            self.copy_from_path_var.set(from_subpath or "")
            self.copy_to_start_id_var.set(ids[0] if ids else "")
            self.copy_to_end_id_var.set(ids[-1] if ids else "")
            self.copy_to_path_var.set(p.get("subpath", ""))
            return

        if template.op == "move":
            self.move_from_id_var.set(p["from_id"])
            self.move_from_path_var.set(p["from_path"])
            self.move_to_id_var.set(p["to_id"])
            self.move_to_path_var.set(p["to_path"])
            return

    def set_edit_mode(self, editing: bool) -> None:
        if editing:
            self.add_button.pack_forget()
            self.clear_button.pack_forget()
            self.save_edit_button.pack(side="left")
            self.dont_save_edit_button.pack(side="left", padx=6)
            self.preview_patch_text(f"Editing queue item #{self.editing_index + 1}.")
        else:
            self.save_edit_button.pack_forget()
            self.dont_save_edit_button.pack_forget()
            self.add_button.pack(side="left")
            self.clear_button.pack(side="left", padx=6)
            self.editing_index = None

    def save_template_edit(self) -> None:
        if self.editing_index is None:
            return

        op = self.op_var.get().strip()

        try:
            template = self._collect_template(op)
        except Exception as e:
            messagebox.showerror("Invalid operation", str(e))
            return

        idx = self.editing_index
        self.patch_queue[idx] = template
        self.refresh_queue_list()
        self.queue_list.selection_clear(0, tk.END)
        for visible_idx in range(self.queue_list.size()):
            if self.queue_list.get(visible_idx).startswith(f"{idx + 1}:"):
                self.queue_list.selection_set(visible_idx)
                break
        self.mark_dirty()
        self.set_edit_mode(False)
        self.clear_builder(keep_op=True)
        self.preview_patch_text(f"Saved edited queue item #{idx + 1}: {template.summary}")

    def cancel_template_edit(self) -> None:
        self.set_edit_mode(False)
        self.clear_builder(keep_op=True)
        self.preview_patch_text("Edit cancelled.")

    def confirm_exit_without_export(self) -> str:
        dialog = tk.Toplevel(self)
        dialog.title("Unsaved patch changes")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()

        result = tk.StringVar(value="cancel")

        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame,
            text="Are you sure you want to exit without exporting?",
            wraplength=360,
            justify="left",
        ).pack(anchor="w", pady=(0, 14))

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")

        ttk.Button(buttons, text="Export", command=lambda: result.set("export")).pack(side="left")
        ttk.Button(buttons, text="Don't Export", command=lambda: result.set("dont_export")).pack(side="left", padx=8)
        ttk.Button(buttons, text="Cancel", command=lambda: result.set("cancel")).pack(side="right")

        def on_result(*_args: object) -> None:
            if result.get() != "cancel" or not dialog.winfo_exists():
                try:
                    dialog.destroy()
                except tk.TclError:
                    pass

        result.trace_add("write", on_result)
        dialog.protocol("WM_DELETE_WINDOW", lambda: result.set("cancel"))

        self.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() // 2) - 190
        y = self.winfo_rooty() + (self.winfo_height() // 2) - 70
        dialog.geometry(f"+{x}+{y}")

        self.wait_window(dialog)
        return result.get()

    def on_close(self) -> None:
        if not self.has_unexported_changes:
            self.destroy()
            return

        choice = self.confirm_exit_without_export()

        if choice == "export":
            if self.export_patch():
                self.destroy()
            return

        if choice == "dont_export":
            self.destroy()
            return

    def preview_patch_text(self, text: str) -> None:
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", tk.END)
        self.preview_text.insert("1.0", text)
        self.preview_text.configure(state="disabled")


if __name__ == "__main__":
    app = JsonPatchMassEditor()
    app.mainloop()

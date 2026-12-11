"""
RuleDSL Workbench — the desktop authoring & replay companion for the engine.

It is a developer-desktop tool, never a server component: production rulesets
are compiled to artifacts by `ruledslc` and evaluated in-process by your
server through the C ABI. The workbench covers the two human ends of that
pipeline:

  Authoring — edit a ruleset (or File > Open Rules…), run it against sample
  inputs, and read the decision, its output fields, the engine's own
  evaluation trace (why this decision), and a canonical decision hash.
  "Run 100x" re-evaluates and asserts every run produced the identical
  decision hash — the determinism contract, live.

  Replay — File > Open Bytecode (Replay)… loads a compiled .axbc exactly as
  the server ran it (no recompilation; the rules editor is disabled), and
  File > Load Inputs from JSON… restores an incident's inputs. Same bytecode,
  same input, same options -> the same decision and trace, on your desk.
  The workbench deliberately does NOT export .axbc: production artifacts come
  from `ruledslc`, which stamps the authenticity manifest.

The decision hash is the producer-side convention used by
examples/replay_proof_producer.py: SHA-256 over a canonical JSON view of the
decision. The engine itself does not hand out a hash; deterministic
serialization is the host's choice, and this tool uses the documented one.

Usage:
    python workbench.py [--dll path/to/ruledsl_capi.dll]

Library resolution order: --dll argument, RULEDSL_DLL environment variable,
the SDK bundle layout relative to this file (../../bin/), then the binding's
own auto-discovery.

Requires: Python 3.7+ with Tkinter (both in the standard CPython installer),
no third-party dependencies.
"""

import argparse
import hashlib
import json
import os
import platform
import sys
import tkinter as tk
from datetime import datetime, timezone
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ruledsl import Bytecode, RuleDSL, RuleDSLError  # noqa: E402


# ---------------------------------------------------------------------------
# Scenarios — the same rulesets shipped under examples/.
# ---------------------------------------------------------------------------

SCENARIOS = {
    "01 Risk Scoring — threshold decline": {
        "rules": """\
rule high_risk {
  when amount >= 1000;
  then decline;
}

rule default_allow {
  when amount < 1000;
  then allow;
}
""",
        "inputs": "amount = 1200\n",
        "now_utc_ms": "",
    },
    "04 KYC Compliance — lists, match, priority": {
        "rules": """\
# KYC Compliance — boolean logic, IN lists, MATCH, and priority

rule block_sanctioned_country priority 200 {
  when ip_country in [KP, IR, SY];
  then reason = "sanctioned_country", decline;
}

rule flag_suspicious_email priority 100 {
  when email match "@tempmail" or email match "@throwaway";
  then reason = "disposable_email", review;
}

rule trusted_verified_customer priority 50 {
  when is_verified and not is_new_device and amount <= 5000;
  then reason = "trusted_customer", allow;
}

rule new_device_review priority 40 {
  when is_new_device and (amount > 1000 or not is_verified);
  then reason = "new_device_risk", review;
}

rule default_allow {
  when true;
  then reason = "baseline", allow;
}
""",
        "inputs": (
            "ip_country = \"US\"\n"
            "email = \"someone@tempmail.com\"\n"
            "is_verified = true\n"
            "is_new_device = false\n"
            "amount = 800\n"
        ),
        "now_utc_ms": "",
    },
    "05 Velocity Limit — arithmetic, limit windows": {
        "rules": """\
# Velocity Limits — arithmetic, limit clauses, and currency thresholds

rule block_extreme priority 200 {
  when amount > 25000;
  then reason = "extreme_amount", risk_score = 99, decline;
}

rule high_value_daily_cap priority 100 {
  when amount > 5000 and amount <= 25000;
  then reason = "daily_cap", risk_score = (amount / 500) + 20, limit 3000 USD per 1 D;
}

rule medium_hourly_cap priority 50 {
  when amount > 1000 and amount <= 5000;
  then reason = "hourly_cap", risk_score = (amount / 1000) * 10, limit 10000 USD per 1 H;
}

rule allow_small {
  when amount <= 1000;
  then reason = "low_value", risk_score = 5, allow;
}
""",
        "inputs": "amount = 2500\n",
        # Time-based rules REQUIRE an explicit clock — the engine never reads
        # the system clock. Clear this box to see the deterministic error.
        # (This ISO timestamp is exactly 1700000000000 ms.)
        "now_utc_ms": "2023-11-14T22:13:20Z",
    },
}

_ACTION_COLORS = {"ALLOW": "#1a7f37", "DECLINE": "#c62828",
                  "REVIEW": "#e07b00", "LIMIT": "#1565c0"}


# ---------------------------------------------------------------------------
# Input parsing: one "name = value" per line.
# ---------------------------------------------------------------------------

def parse_inputs(text):
    """Parse 'name = value' lines into a fields dict.

    Values: true/false -> bool, null -> None (MISSING), "quoted" -> string,
    numeric literal -> int or float, anything else -> string.
    """
    fields = {}
    # A line separator such as U+2028 can be part of a quoted JSON string.
    for lineno, raw in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"inputs line {lineno}: expected 'name = value', got: {raw!r}")
        name, value = line.split("=", 1)
        name, value = name.strip(), value.strip()
        if not name:
            raise ValueError(f"inputs line {lineno}: empty field name")
        if name in fields:
            raise ValueError(f"inputs line {lineno}: duplicate field {name!r}")
        low = value.lower()
        if low == "true":
            fields[name] = True
        elif low == "false":
            fields[name] = False
        elif low in ("null", "none", "missing"):
            fields[name] = None
        elif value.startswith('"'):
            # JSON files are rendered as one JSON scalar per line. Decode
            # the escapes exactly once, including quotes and newlines.
            fields[name] = json.loads(value)
        elif len(value) >= 2 and value[0] == value[-1] == "'":
            fields[name] = value[1:-1]
        elif value.lstrip("+-").isdigit():
            fields[name] = int(value)
        else:
            try:
                fields[name] = float(value)
            except ValueError:
                fields[name] = value
    return fields


def _unique_fields(pairs):
    fields = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError(f"duplicate field {name!r}")
        fields[name] = value
    return fields


def _read_entry(entry, panel_now=None):
    """Validate the original JSON types before any editor conversion."""
    if not isinstance(entry, dict):
        raise ValueError("Each input must be a JSON object")
    wrapped = isinstance(entry.get("fields"), dict)
    fields = dict(entry["fields"] if wrapped else entry)
    now = panel_now
    if wrapped and "now_utc_ms" in entry:
        if "now_utc_ms" in fields:
            raise ValueError("duplicate now_utc_ms in the envelope and fields")
        now = RuleDSL._check_now_utc_ms(entry["now_utc_ms"])
    elif "now_utc_ms" in fields:
        now = RuleDSL._check_now_utc_ms(fields.pop("now_utc_ms"))
    for name, value in fields.items():
        RuleDSL._check_field(name, value)
        if (name.strip() != name or name.startswith("#") or "=" in name
                or name.splitlines() != [name]):
            raise ValueError(f"Cannot display field name {name!r} in the input editor")
    return fields, now


def _action(decision):
    return decision.action if decision.matched else "NO MATCH"


def _display_number(value):
    return str(int(value)) if value == int(value) else repr(value)


def parse_now(text):
    """Parse the explicit clock: epoch milliseconds or ISO-8601 (UTC assumed
    for naive timestamps). Returns float ms, or None for empty. The engine
    never reads the system clock — this field is an INPUT, so the workbench
    only ever fills it on an explicit user action.
    """
    text = text.strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        pass
    iso = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        raise ValueError(
            f"clock {text!r} is neither epoch milliseconds nor ISO-8601 "
            f"(e.g. 2023-11-14T22:13:20Z)")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    # Round to whole milliseconds: now_utc_ms IS epoch milliseconds, and a
    # sub-millisecond ISO timestamp (or float error in the multiply) would
    # otherwise produce a fractional value that the binding refuses.
    return float(round(dt.timestamp() * 1000.0))


def decision_hash(decision):
    """Canonical decision hash — same payload as replay_proof_producer.py."""
    payload = {
        "matched": decision.matched,
        "action_type": decision.action_type,
        "amount": decision.amount,
        "currency": decision.currency,
        "window_count": decision.window_count,
        "window_unit": decision.window_unit,
        "rule_name": decision.rule_name,
        "outputs": decision.outputs,
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def resolve_library(cli_dll):
    """Resolve the engine library path (see module docstring for the order)."""
    if cli_dll:
        return cli_dll
    env = os.environ.get("RULEDSL_DLL")
    if env:
        return env
    libname = "ruledsl_capi.dll" if platform.system() == "Windows" else "libruledsl_capi.so"
    bundled = Path(__file__).resolve().parent.parent.parent / "bin" / libname
    if bundled.exists():
        return str(bundled)
    return None  # binding auto-discovery


# ---------------------------------------------------------------------------
# The app
# ---------------------------------------------------------------------------

class Workbench(tk.Tk):
    RUNS = 100

    def __init__(self, engine, library_label):
        super().__init__()
        self.engine = engine
        self.replay_bc = None          # Bytecode loaded from an .axbc file
        self.replay_path = None
        self.title(f"RuleDSL Workbench — {engine.version()}")
        self.geometry("1080x720")
        self.minsize(860, 560)
        self._build_menu()
        self._build_ui(library_label)
        self.load_scenario(next(iter(SCENARIOS)))

    def _build_menu(self):
        menubar = tk.Menu(self)
        filemenu = tk.Menu(menubar, tearoff=0)
        filemenu.add_command(label="Open Rules…", accelerator="Ctrl+O",
                             command=self.open_rules)
        filemenu.add_command(label="Save Rules As…", accelerator="Ctrl+S",
                             command=self.save_rules)
        filemenu.add_separator()
        filemenu.add_command(label="Open Bytecode (Replay)…",
                             command=self.open_replay)
        filemenu.add_command(label="Load Inputs from JSON…",
                             command=self.load_inputs)
        filemenu.add_command(label="Open Cases (JSON / JSONL)…",
                             command=self.open_cases)
        filemenu.add_separator()
        filemenu.add_command(label="Exit Replay Mode", command=self.exit_replay)
        menubar.add_cascade(label="File", menu=filemenu)
        self.configure(menu=menubar)
        self.bind_all("<Control-o>", lambda _e: self.open_rules())
        self.bind_all("<Control-s>", lambda _e: self.save_rules())

    # -- UI construction ----------------------------------------------------

    def _build_ui(self, library_label):
        mono = ("Consolas", 10) if platform.system() == "Windows" else ("Courier", 10)

        top = ttk.Frame(self, padding=(8, 6))
        top.pack(fill="x")
        ttk.Label(top, text="Scenario:").pack(side="left")
        self.scenario_var = tk.StringVar()
        self.scenario_box = ttk.Combobox(
            top, textvariable=self.scenario_var, state="readonly",
            width=44, values=list(SCENARIOS))
        self.scenario_box.pack(side="left", padx=(6, 4))
        self.scenario_box.bind("<<ComboboxSelected>>",
                               lambda _e: self.load_scenario(self.scenario_var.get()))
        ttk.Label(top, text=self.engine.version()).pack(side="right")

        # Replay strip — visible only while evaluating a loaded .axbc.
        self.replay_strip = tk.Frame(self, bg="#B45309")
        self.replay_var = tk.StringVar()
        tk.Label(self.replay_strip, textvariable=self.replay_var, bg="#B45309",
                 fg="white", font=("Segoe UI", 10, "bold")).pack(padx=10, pady=4)

        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=8)
        self._panes = panes

        left = ttk.Frame(panes)
        ttk.Label(left, text="Rules").pack(anchor="w")
        self.rules_text = tk.Text(left, font=mono, wrap="none", undo=True)
        self.rules_text.pack(fill="both", expand=True)
        panes.add(left, weight=3)

        right = ttk.Frame(panes)
        ttk.Label(right, text="Inputs — one per line:  name = value").pack(anchor="w")
        self.inputs_text = tk.Text(right, font=mono, wrap="none", undo=True, height=12)
        self.inputs_text.pack(fill="both", expand=True)
        clock = ttk.Frame(right)
        clock.pack(fill="x", pady=(6, 0))
        ttk.Label(clock, text="clock:").pack(side="left")
        self.now_var = tk.StringVar()
        ttk.Entry(clock, textvariable=self.now_var, width=22).pack(side="left", padx=(6, 4))
        ttk.Button(clock, text="Now (UTC)", width=10,
                   command=self._fill_now).pack(side="left", padx=(0, 6))
        self.now_echo = tk.StringVar()
        tk.Label(clock, textvariable=self.now_echo, fg="#5B6774").pack(side="left")
        self.now_var.trace_add("write", lambda *_: self._update_now_echo())
        self._update_now_echo()
        panes.add(right, weight=2)

        actions = ttk.Frame(self, padding=(8, 6))
        actions.pack(fill="x")
        ttk.Button(actions, text="Compile & Run", command=self.run_once).pack(side="left")
        ttk.Button(actions, text=f"Run {self.RUNS}×",
                   command=self.run_many).pack(side="left", padx=(6, 0))
        self.stability_var = tk.StringVar(value="")
        self.stability_label = tk.Label(actions, textvariable=self.stability_var, anchor="w")
        self.stability_label.pack(side="left", padx=(12, 0))

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        self.notebook = notebook
        result_tab = ttk.Frame(notebook)
        self.result_text = tk.Text(result_tab, font=mono, wrap="word", state="disabled", height=12)
        self.result_text.pack(fill="both", expand=True)
        notebook.add(result_tab, text="Result")
        trace_tab = ttk.Frame(notebook)
        self.trace_text = tk.Text(trace_tab, font=mono, wrap="none", state="disabled", height=12)
        self.trace_text.pack(fill="both", expand=True)
        notebook.add(trace_tab, text="Trace — why this decision")

        cases_tab = ttk.Frame(notebook)
        self.cases_summary = tk.StringVar(
            value="File > Open Cases (JSON / JSONL)… — run many inputs against "
                  "the current ruleset (or the loaded bytecode in replay mode)")
        tk.Label(cases_tab, textvariable=self.cases_summary, anchor="w",
                 fg="#5B6774").pack(fill="x", padx=4, pady=(4, 2))
        columns = ("case", "inputs", "action", "rule", "outputs", "hash")
        self.cases_tree = ttk.Treeview(cases_tab, columns=columns,
                                       show="headings", height=10)
        widths = {"case": 50, "inputs": 320, "action": 90, "rule": 170,
                  "outputs": 260, "hash": 140}
        for col in columns:
            self.cases_tree.heading(col, text=col)
            self.cases_tree.column(col, width=widths[col],
                                   anchor="w", stretch=(col in ("inputs", "outputs")))
        scroll = ttk.Scrollbar(cases_tab, orient="vertical",
                               command=self.cases_tree.yview)
        self.cases_tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.cases_tree.pack(fill="both", expand=True, padx=(4, 0), pady=(0, 4))
        for action, color in _ACTION_COLORS.items():
            self.cases_tree.tag_configure(action, foreground=color)
        self.cases_tree.tag_configure("ERROR", foreground="#c62828")
        self.cases_tree.bind("<Double-1>", self._case_selected)
        self._cases = []
        self._case_source = None
        self.rules_text.bind("<<Modified>>", self._rules_modified)
        notebook.add(cases_tab, text="Cases")
        for text in (self.result_text, self.trace_text):
            for action, color in _ACTION_COLORS.items():
                text.tag_configure(action, foreground=color, font=mono + ("bold",))
            text.tag_configure("ERROR", foreground="#c62828", font=mono + ("bold",))

        status = ttk.Frame(self, padding=(8, 2))
        status.pack(fill="x")
        self.status_var = tk.StringVar(value=f"engine: {library_label}")
        ttk.Label(status, textvariable=self.status_var, anchor="w").pack(fill="x")

    # -- Behaviors ----------------------------------------------------------

    def _clear_cases(self):
        self._cases = []
        self._case_source = None
        for item in self.cases_tree.get_children():
            self.cases_tree.delete(item)
        self.cases_summary.set("Open Cases to evaluate inputs against the current rules.")

    def _source(self):
        if self.replay_bc is not None:
            return self.replay_bc.data
        return self.rules_text.get("1.0", "end-1c")

    def _rules_modified(self, _event):
        if self.rules_text.edit_modified():
            self.rules_text.edit_modified(False)
            if self._cases and self._case_source != self._source():
                self._clear_cases()

    def load_scenario(self, name):
        self.exit_replay()
        scenario = SCENARIOS[name]
        self.scenario_var.set(name)
        self.rules_text.delete("1.0", "end")
        self.rules_text.insert("1.0", scenario["rules"])
        self.inputs_text.delete("1.0", "end")
        self.inputs_text.insert("1.0", scenario["inputs"])
        self.now_var.set(scenario["now_utc_ms"])
        self.stability_var.set("")
        self._set_text(self.result_text, [("Scenario loaded. Compile & Run to evaluate.", None)])
        self._set_text(self.trace_text, [])

    # -- Files: authoring & replay ------------------------------------------

    def open_rules(self, path=None):
        path = path or filedialog.askopenfilename(
            title="Open rules", filetypes=[("RuleDSL rules", "*.rule"),
                                           ("All files", "*.*")])
        if not path:
            return
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        self.exit_replay()
        self.rules_text.delete("1.0", "end")
        self.rules_text.insert("1.0", content)
        self.stability_var.set("")
        self._set_text(self.result_text, [("Rules loaded. Compile & Run to evaluate.", None)])
        self._set_text(self.trace_text, [])
        self.status_var.set(f"rules loaded: {path}")

    def save_rules(self, path=None):
        path = path or filedialog.asksaveasfilename(
            title="Save rules as", defaultextension=".rule",
            filetypes=[("RuleDSL rules", "*.rule"), ("All files", "*.*")])
        if not path:
            return
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(self.rules_text.get("1.0", "end-1c"))
        self.status_var.set(f"rules saved: {path}")

    def open_replay(self, path=None):
        """Load a compiled .axbc and evaluate IT — exactly what the server ran.
        No recompilation happens; the rules editor is disabled to make that
        unmistakable."""
        path = path or filedialog.askopenfilename(
            title="Open bytecode for replay",
            filetypes=[("RuleDSL bytecode", "*.axbc"), ("All files", "*.*")])
        if not path:
            return
        with open(path, "rb") as f:
            data = f.read()
        self._clear_cases()
        self.replay_bc = Bytecode(data)
        self.replay_path = path
        sha = hashlib.sha256(data).hexdigest()
        self.rules_text.configure(state="disabled", bg="#F3F4F6")
        self.replay_var.set(
            f"REPLAY MODE — {os.path.basename(path)} · {len(data)} bytes · "
            f"sha256 {sha[:16]}… · rules editor disabled, evaluating the loaded bytecode")
        self.replay_strip.pack(fill="x", before=self._panes)
        self.stability_var.set("")
        self._set_text(self.result_text,
                       [("Bytecode loaded for replay. Set the inputs "
                         "(File > Load Inputs from JSON…) and Run.", None)])
        self._set_text(self.trace_text, [])
        self.status_var.set(f"replaying {path}")

    def exit_replay(self):
        self._clear_cases()
        if self.replay_bc is None:
            return
        self.replay_bc = None
        self.replay_path = None
        self.rules_text.configure(state="normal", bg="white")
        self.replay_strip.pack_forget()

    def load_inputs(self, path=None):
        """Accepts a flat fields dict, or {"fields": {...}, "now_utc_ms": ...}
        — the shapes used by the replay tooling."""
        path = path or filedialog.askopenfilename(
            title="Load inputs from JSON",
            filetypes=[("JSON", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                fields, now = _read_entry(json.load(f, object_pairs_hook=_unique_fields))
        except (RuleDSLError, ValueError, OSError) as exc:
            self._reject_input(exc)
            return
        self._set_inputs(fields, now)
        self._set_text(self.result_text, [("Inputs loaded. Run to evaluate.", None)])
        self._set_text(self.trace_text, [])
        self.status_var.set(f"inputs loaded: {path}")

    def _set_inputs(self, fields, now):
        self.inputs_text.delete("1.0", "end")
        for name, value in fields.items():
            self.inputs_text.insert("end", f"{name} = {json.dumps(value)}\n")
        self.now_var.set("" if now is None else str(int(now)))
        self.stability_var.set("")

    def _reject_input(self, exc):
        # Leave a visibly invalid line so Run cannot evaluate the previous
        # transaction or an empty set of fields after an unsuccessful load.
        self.inputs_text.delete("1.0", "end")
        self.inputs_text.insert("1.0", "Input rejected. Replace this line or load another file.")
        self.now_var.set("")
        self._show_error(exc)
        self.notebook.select(0)

    def _gather(self):
        """Returns (bytecode, fields, now_utc_ms) — the loaded .axbc in replay
        mode, a fresh compile of the editor otherwise."""
        fields = parse_inputs(self.inputs_text.get("1.0", "end"))
        now_utc_ms = parse_now(self.now_var.get())
        if self.replay_bc is not None:
            return self.replay_bc, fields, now_utc_ms
        bytecode = self.engine.compile(self.rules_text.get("1.0", "end"))
        return bytecode, fields, now_utc_ms

    # -- Explicit clock helpers ----------------------------------------------

    def _fill_now(self):
        """Explicit user action: stamp the CURRENT time into the clock field
        (readable ISO form; the echo shows the milliseconds)."""
        self.now_var.set(datetime.now(timezone.utc)
                         .strftime("%Y-%m-%dT%H:%M:%SZ"))

    def _update_now_echo(self):
        raw = self.now_var.get().strip()
        if not raw:
            self.now_echo.set("empty = omitted — the engine never reads the system clock")
            return
        try:
            ms = parse_now(raw)
        except ValueError:
            self.now_echo.set("unrecognized — use epoch ms or ISO-8601 (…T…Z)")
            return
        try:
            float(raw)
            dt = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
            self.now_echo.set(dt.strftime("= %Y-%m-%d %H:%M:%S UTC"))
        except (ValueError, OverflowError, OSError):
            self.now_echo.set(f"= {ms:.0f} ms")

    # -- Cases: many inputs against one ruleset -------------------------------

    def open_cases(self, path=None):
        """Load a JSON array or JSONL file of input cases and run them all
        against the current ruleset (or the loaded bytecode in replay mode).
        Each case uses the panel clock unless it carries its own now_utc_ms."""
        path = path or filedialog.askopenfilename(
            title="Open cases (JSON array or JSONL)",
            filetypes=[("JSON / JSONL", "*.json *.jsonl"), ("All files", "*.*")])
        if not path:
            return
        self._clear_cases()
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = f.read()
            try:
                data = json.loads(raw, object_pairs_hook=_unique_fields)
                entries = data if isinstance(data, list) else [data]
            except json.JSONDecodeError:
                entries = [json.loads(line, object_pairs_hook=_unique_fields)
                           for line in raw.split("\n") if line.strip(" \t")]
            self._run_cases(os.path.basename(path), entries)
        except (RuleDSLError, ValueError, OSError) as exc:
            self._clear_cases()
            self._show_error(exc)
            self.notebook.select(0)

    def _run_cases(self, label, entries):
        panel_now = parse_now(self.now_var.get())
        if self.replay_bc is not None:
            bytecode = self.replay_bc
        else:
            bytecode = self.engine.compile(self.rules_text.get("1.0", "end"))
        self._case_source = self._source()
        counts, errors = {}, 0
        for i, entry in enumerate(entries, 1):
            try:
                fields, now = _read_entry(entry, panel_now)
                decision = self.engine.evaluate(bytecode, fields, now_utc_ms=now)
            except (RuleDSLError, ValueError) as exc:
                errors += 1
                self._cases.append((None, None, exc.with_traceback(None)))
                code = exc.code_name if isinstance(exc, RuleDSLError) else "INPUT ERROR"
                self.cases_tree.insert(
                    "", "end", tags=("ERROR",),
                    values=(i, json.dumps(entry), "ERROR", code, str(exc)[:60], "—"))
                continue
            self._cases.append((fields, now, None))
            action = _action(decision)
            outputs = ", ".join(f"{k}={decision.outputs[k]!r}"
                                for k in sorted(decision.outputs))
            self.cases_tree.insert(
                "", "end", tags=(action,),
                values=(i, json.dumps(fields, ensure_ascii=False), action,
                        decision.rule_name or "-", outputs,
                        decision_hash(decision)[:16] + "…"))
            counts[action] = counts.get(action, 0) + 1
        totals = [f"{n} {a}" for a, n in sorted(counts.items())]
        if errors:
            totals.append(f"{errors} ERROR")
        summary = " · ".join(totals)
        mode = "replay bytecode" if self.replay_bc is not None else "current ruleset"
        self.cases_summary.set(
            f"{label}: {len(self._cases)} cases against the {mode} — {summary}"
            + "   (double-click a row to inspect it in Result/Trace)")
        self.notebook.select(2)
        self.status_var.set(f"cases run: {label}")

    def _case_selected(self, _event):
        selection = self.cases_tree.selection()
        if not selection:
            return
        if self._source() != self._case_source:
            self._clear_cases()
            return
        index = int(self.cases_tree.item(selection[0], "values")[0]) - 1
        fields, now, error = self._cases[index]
        if error is not None:
            self._reject_input(error)
            return
        self._set_inputs(fields, now)
        self.run_once()
        self.notebook.select(0)

    def run_once(self):
        self.stability_var.set("")
        try:
            bytecode, fields, now_utc_ms = self._gather()
            trace = []
            decision = self.engine.evaluate(bytecode, fields, now_utc_ms=now_utc_ms,
                                            on_trace=trace.append)
        except (RuleDSLError, ValueError) as exc:
            self._show_error(exc)
            return
        digest = decision_hash(decision)
        lines = [(_action(decision), decision.action if decision.matched else None),
                 (f"matched      : {decision.matched}", None),
                 (f"rule         : {decision.rule_name or '-'}", None)]
        if decision.matched and decision.action == "LIMIT":
            window = f" per {_display_number(decision.window_count)} {decision.window_unit}" \
                if decision.window_unit else ""
            currency = f" {decision.currency}" if decision.currency else ""
            lines.append((f"limit        : {_display_number(decision.amount)}{currency}{window}", None))
        if decision.outputs:
            lines.append(("outputs      :", None))
            for key in sorted(decision.outputs):
                lines.append((f"    {key} = {decision.outputs[key]!r}", None))
        lines += [(f"bytecode     : {len(bytecode)} bytes", None),
                  (f"decision hash: {digest}", None)]
        self._set_text(self.result_text, lines)
        self._set_text(self.trace_text,
                       [(line, None) for line in trace] or [("(no trace lines)", None)])
        self.status_var.set(f"evaluated with {self.engine.version()}")

    def run_many(self):
        try:
            bytecode, fields, now_utc_ms = self._gather()
            hashes = set()
            trace = []
            for i in range(self.RUNS):
                collector = trace.append if i == 0 else None
                decision = self.engine.evaluate(bytecode, fields, now_utc_ms=now_utc_ms,
                                                on_trace=collector)
                hashes.add(decision_hash(decision))
        except (RuleDSLError, ValueError) as exc:
            self._show_error(exc)
            return
        self.run_once()
        if len(hashes) == 1:
            digest = next(iter(hashes))
            self.stability_var.set(
                f"{self.RUNS}/{self.RUNS} runs → identical decision hash "
                f"({digest[:16]}…)  ✓")
            self.stability_label.configure(fg="#1a7f37")
        else:
            self.stability_var.set(
                f"NON-DETERMINISTIC: {len(hashes)} distinct hashes across "
                f"{self.RUNS} runs ✗")
            self.stability_label.configure(fg="#c62828")

    def _show_error(self, exc):
        if isinstance(exc, RuleDSLError):
            lines = [(f"{exc.code_name} (code={exc.code})", "ERROR"),
                     (str(exc), None),
                     ("", None),
                     ("Deterministic by contract: the same inputs raise this same "
                      "error on every run.", None)]
        else:
            lines = [("INPUT ERROR", "ERROR"), (str(exc), None)]
        self._set_text(self.result_text, lines)
        self._set_text(self.trace_text, [])
        self.stability_var.set("")

    @staticmethod
    def _set_text(widget, lines):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        for content, tag in lines:
            widget.insert("end", content + "\n", tag or ())
        widget.configure(state="disabled")


def main(argv=None):
    parser = argparse.ArgumentParser(description="RuleDSL Workbench (Tkinter GUI)")
    parser.add_argument("--dll", help="path to ruledsl_capi.dll / libruledsl_capi.so")
    args = parser.parse_args(argv)

    library = resolve_library(args.dll)
    try:
        engine = RuleDSL(library)
    except Exception as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "RuleDSL Workbench",
            "Could not load the RuleDSL engine library.\n\n"
            f"{exc}\n\n"
            "Pass it explicitly:  python workbench.py --dll path/to/ruledsl_capi.dll")
        return 1

    app = Workbench(engine, library or "(auto-discovered)")
    app.mainloop()
    engine.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# batch_renamer_gui.py
# 需要: Python 3.8+ （包含 tkinter）
# 用途: 可视化批量重命名，支持后缀匹配规则和正则替换规则，带预览、应用和撤销功能

import os
import re
import json
import time
import shutil
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

# -------------------- 核心逻辑 --------------------
def scan_files(root_dir, exts=None, recursive=False):
    """返回目录下的文件列表（绝对路径）"""
    exts_set = None
    if exts:
        exts_set = set(e.lower().strip().lstrip('.') for e in exts.split(',') if e.strip())
    files = []
    if recursive:
        for dirpath, _, filenames in os.walk(root_dir):
            for fn in filenames:
                if exts_set:
                    if os.path.splitext(fn)[1].lstrip('.').lower() not in exts_set:
                        continue
                files.append(os.path.join(dirpath, fn))
    else:
        for entry in os.scandir(root_dir):
            if entry.is_file():
                if exts_set:
                    if os.path.splitext(entry.name)[1].lstrip('.').lower() not in exts_set:
                        continue
                files.append(entry.path)
    return files

def build_rename_plan(files, rules, skip_existing=True):
    """
    rules: list of rule dicts, applied in order. Rule types:
      - {"type":"suffix", "olds": ["_day","_night"], "news": ["_0","_1"]}
      - {"type":"regex", "pattern": r"...", "repl": r"..."}
    returns: list of tuples (src_fullpath, dst_fullpath, reason)
    """
    plan = []
    seen_dst = set()
    for src in files:
        dirname, fname = os.path.split(src)
        base, ext = os.path.splitext(fname)
        new_fname = None
        for rule in rules:
            if rule["type"] == "suffix":
                olds = rule["olds"]
                news = rule["news"]
                # match any old suffix in order
                for i, old in enumerate(olds):
                    if old == "":  # empty suffix: match exact base equals provided? skip empty unless explicitly intended
                        # we only match empty if user specified '', but be careful: only match if base equals rule['base_name'] present
                        # In suffix mode empty means base itself -> we skip to avoid catching everything accidentally.
                        continue
                    if base.endswith(old):
                        newbase = base[:-len(old)] + news[i]
                        new_fname = newbase + ext
                        break
                if new_fname:
                    break
            elif rule["type"] == "regex":
                pat = rule["pattern"]
                repl = rule["repl"]
                m = re.search(pat, fname)
                if m:
                    new_fname = re.sub(pat, repl, fname)
                    if new_fname and new_fname == fname:
                        new_fname = None

                    break
        if new_fname:
            dst = os.path.join(dirname, new_fname)
            if skip_existing and os.path.exists(dst) and os.path.abspath(dst) != os.path.abspath(src):
                plan.append((src, dst, "SKIP_EXISTS"))
            else:
                # detect duplicate destination
                if dst in seen_dst and os.path.abspath(dst) != os.path.abspath(src):
                    plan.append((src, dst, "CONFLICT_WITHIN_PLAN"))
                else:
                    seen_dst.add(dst)
                    plan.append((src, dst, "OK"))
    return plan

def execute_plan(plan, overwrite=False):
    """
    执行重命名计划（更鲁棒的实现，含兜底策略）
    plan: list of (src, dst, reason) 其中 reason == "OK" 的才会尝试
    overwrite: 是否覆盖已存在的目标文件
    返回: (log, errors)
      - log: list of {"src":src, "dst":dst, "method": "..."}
      - errors: list of (src, dst, reason_string)
    """
    log = []
    errors = []

    for src, dst, reason in plan:
        if reason != "OK":
            errors.append((src, dst, reason))
            continue

        try:
            abs_src = os.path.abspath(src)
            abs_dst = os.path.abspath(dst)
            real_src = os.path.realpath(abs_src)
            real_dst = os.path.realpath(abs_dst)
            norm_src = os.path.normcase(os.path.normpath(real_src))
            norm_dst = os.path.normcase(os.path.normpath(real_dst))

            # Debug info (可以把这些写到GUI的预览区，便于排查)
            debug_info = f"ABS_SRC={abs_src} | ABS_DST={abs_dst} | NORM_SRC={norm_src} | NORM_DST={norm_dst}"

            # If dst exists and is same file as src (os.path.samefile requires both exist)
            samefile_flag = False
            try:
                if os.path.exists(abs_src) and os.path.exists(abs_dst):
                    # If both exist and are the same inode (unix) or refer same file
                    samefile_flag = os.path.samefile(abs_src, abs_dst)
            except Exception:
                # ignore platform issues
                samefile_flag = False

            # Case: normalized paths are identical -> could be case-only change on case-insensitive FS
            if norm_src == norm_dst and not samefile_flag:
                # This is the "case-only rename" or equivalent; use intermediate temp name to force change
                ts = int(time.time() * 1000)
                temp = abs_dst + f".rename_tmp_{ts}"
                try:
                    # If dst already exists and overwrite False, we must either remove it or error.
                    if os.path.exists(abs_dst) and not overwrite:
                        errors.append((src, dst, f"DEST_EXISTS_NO_OVERWRITE | {debug_info}"))
                        continue
                    # Ensure temp does not exist
                    if os.path.exists(temp):
                        os.remove(temp)
                    os.rename(abs_src, temp)
                    # if dst exists and overwrite True, remove it before moving
                    if os.path.exists(abs_dst):
                        os.remove(abs_dst)
                    os.rename(temp, abs_dst)
                    log.append({"src": src, "dst": dst, "method": "rename_via_temp_case_fix"})
                    continue
                except Exception as e:
                    # fallback to copy method below
                    errors.append((src, dst, f"TEMP_RENAME_FAILED: {e} | {debug_info}"))
                    # attempt fallback below

            # Normal case: if dst exists
            if os.path.exists(abs_dst):
                if overwrite:
                    try:
                        os.remove(abs_dst)
                    except Exception as e:
                        errors.append((src, dst, f"REMOVE_DST_FAILED: {e} | {debug_info}"))
                        continue
                else:
                    errors.append((src, dst, f"DEST_EXISTS_NO_OVERWRITE | {debug_info}"))
                    continue

            # Try atomic/fast rename first
            try:
                os.rename(abs_src, abs_dst)
                log.append({"src": src, "dst": dst, "method": "os.rename"})
                continue
            except Exception as e:
                # Maybe cross-device link, permission, or locking issue; fall back to copy+remove
                fallback_exc = e

            # Fallback: copy2 then remove src
            try:
                shutil.copy2(abs_src, abs_dst)
                os.remove(abs_src)
                log.append({"src": src, "dst": dst, "method": "copy2_then_remove", "fallback_error": str(fallback_exc)})
                continue
            except Exception as e:
                errors.append((src, dst, f"FALLBACK_COPY_FAILED: {e} | {debug_info}"))
                continue

        except Exception as e:
            errors.append((src, dst, f"UNEXPECTED_ERROR: {e}"))

    return log, errors

def save_log(directory, log):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f".rename_log_{ts}.json"
    path = os.path.join(directory, fname)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"timestamp": ts, "ops": log}, f, ensure_ascii=False, indent=2)
    return path

def find_latest_log(directory):
    files = [f for f in os.listdir(directory) if f.startswith(".rename_log_") and f.endswith(".json")]
    if not files:
        return None
    files.sort()
    return os.path.join(directory, files[-1])

def undo_log(logpath):
    with open(logpath, "r", encoding="utf-8") as f:
        data = json.load(f)
    ops = data.get("ops", [])
    # reverse order
    errors = []
    for op in reversed(ops):
        src = op["src"]
        dst = op["dst"]
        # reverse rename: dst -> src (if dst exists)
        if os.path.exists(dst):
            try:
                # if src exists already, skip or rename with suffix
                if os.path.exists(src):
                    errors.append((dst, src, "SRC_ALREADY_EXISTS"))
                    continue
                os.rename(dst, src)
            except Exception as e:
                errors.append((dst, src, str(e)))
        else:
            errors.append((dst, src, "DST_MISSING"))
    return errors

# -------------------- GUI --------------------
class RenamerGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Batch Renamer Tool (Suffix & Regex)")
        self.geometry("980x640")
        self.rules = []  # list of rule dicts
        self.create_widgets()
        self.preview_plan = []

        # Add two helpful presets shown in UI
        self._load_presets()

    def create_widgets(self):
        main = ttk.Frame(self)
        main.pack(fill="both", expand=True, padx=8, pady=8)

        top = ttk.Frame(main)
        top.pack(fill="x", pady=4)

        # Directory selection
        ttk.Label(top, text="Directory:").grid(row=0, column=0, sticky="w")
        self.dir_var = tk.StringVar()
        self.dir_entry = ttk.Entry(top, textvariable=self.dir_var, width=60)
        self.dir_entry.grid(row=0, column=1, sticky="w")
        ttk.Button(top, text="Browse", command=self.browse_dir).grid(row=0, column=2, padx=6)
        ttk.Label(top, text="Extension filter (comma-separated, optional):").grid(row=1, column=0, sticky="w")
        self.ext_var = tk.StringVar(value="png")
        ttk.Entry(top, textvariable=self.ext_var, width=20).grid(row=1, column=1, sticky="w")
        self.recursive_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Recursive subdirectories", variable=self.recursive_var).grid(row=1, column=2, sticky="w")
        ttk.Separator(main, orient="horizontal").pack(fill="x", pady=6)

        middle = ttk.Frame(main)
        middle.pack(fill="both", expand=True)

        # Left: rule builder
        left = ttk.LabelFrame(middle, text="Rules (Add multiple, applied in order)", width=380)
        left.pack(side="left", fill="y", padx=4, pady=4)

        # rule type
        ttk.Label(left, text="Rule Type:").pack(anchor="w", padx=6, pady=(6,0))
        self.rule_type = tk.StringVar(value="suffix")
        rbf = ttk.Frame(left)
        rbf.pack(anchor="w", padx=6)
        ttk.Radiobutton(rbf, text="Suffix Mapping (Simple)", variable=self.rule_type, value="suffix", command=self.toggle_rule_fields).pack(side="left")
        ttk.Radiobutton(rbf, text="Regex Replacement (Advanced)", variable=self.rule_type, value="regex", command=self.toggle_rule_fields).pack(side="left")

        # suffix frame
        self.suffix_frame = ttk.Frame(left)
        self.suffix_frame.pack(fill="x", padx=6, pady=6)
        ttk.Label(self.suffix_frame, text="Old suffixes (comma-separated, e.g.: _day,_night):").pack(anchor="w")
        self.old_suffixes = tk.StringVar()
        ttk.Entry(self.suffix_frame, textvariable=self.old_suffixes, width=40).pack(anchor="w")
        ttk.Label(self.suffix_frame, text="New suffixes (match old count, e.g.: _0,_1):").pack(anchor="w", pady=(6,0))
        self.new_suffixes = tk.StringVar()
        ttk.Entry(self.suffix_frame, textvariable=self.new_suffixes, width=40).pack(anchor="w")

        # regex frame
        self.regex_frame = ttk.Frame(left)
        ttk.Label(self.regex_frame, text="Regex pattern (match filename, e.g.: ^(p_a)_c(\\.png)$):").pack(anchor="w")
        self.regex_pattern = tk.StringVar()
        ttk.Entry(self.regex_frame, textvariable=self.regex_pattern, width=40).pack(anchor="w")
        ttk.Label(self.regex_frame, text="Replacement template (use \\1 \\2 etc., e.g.: \\1_1\\2):").pack(anchor="w", pady=(6,0))
        self.regex_repl = tk.StringVar()
        ttk.Entry(self.regex_frame, textvariable=self.regex_repl, width=40).pack(anchor="w")

        # rule buttons
        rf = ttk.Frame(left)
        rf.pack(fill="x", padx=6, pady=8)
        ttk.Button(rf, text="Add Rule", command=self.add_rule).pack(side="left")
        ttk.Button(rf, text="Clear Rules", command=self.clear_rules).pack(side="left", padx=6)
        ttk.Button(rf, text="Load Examples", command=self._load_presets).pack(side="left")

        ttk.Label(left, text="Current Rules (in order):").pack(anchor="w", padx=6)
        self.rules_listbox = tk.Listbox(left, height=8)
        self.rules_listbox.pack(fill="both", padx=6, pady=(4,6), expand=True)
        rb2 = ttk.Frame(left)
        rb2.pack(fill="x", padx=6)
        ttk.Button(rb2, text="Delete Selected", command=self.delete_selected_rule).pack(side="left")
        ttk.Button(rb2, text="Move Up", command=lambda: self.move_rule(-1)).pack(side="left", padx=6)
        ttk.Button(rb2, text="Move Down", command=lambda: self.move_rule(1)).pack(side="left")

        # Right: preview & actions
        right = ttk.LabelFrame(middle, text="Preview & Actions")
        right.pack(side="left", fill="both", expand=True, padx=4, pady=4)

        # preview area
        self.preview_text = ScrolledText(right, wrap="none", height=20)
        self.preview_text.pack(fill="both", expand=True, padx=6, pady=6)

        # bottom action buttons
        bf = ttk.Frame(right)
        bf.pack(fill="x", padx=6, pady=6)
        self.skip_existing_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(bf, text="Skip if target exists (uncheck to overwrite)", variable=self.skip_existing_var).pack(side="left")
        ttk.Button(bf, text="Scan & Preview", command=self.do_preview).pack(side="right")
        ttk.Button(bf, text="Apply Rename", command=self.do_apply).pack(side="right", padx=6)

        bf2 = ttk.Frame(right)
        bf2.pack(fill="x", padx=6, pady=(0,6))
        ttk.Button(bf2, text="Undo Last Operation", command=self.do_undo).pack(side="left")
        ttk.Button(bf2, text="Open Log Directory", command=self.open_log_dir).pack(side="left", padx=6)
        ttk.Label(bf2, text="(Logs are saved as .rename_log_YYYYMMDD_HHMMSS.json)").pack(side="left", padx=8)

        # tips area (bottom)
        tips = ttk.LabelFrame(main, text="Usage Instructions & Examples")
        tips.pack(fill="x", padx=4, pady=(6,4))
        help_text = (
            "Example 1 (Day/Night):\n"
            "  1) Rule Type: Suffix Mapping\n"
            "  2) Old suffixes: _day,_night\n"
            "  3) New suffixes: _0,_1\n"
            "  4) Extensions: png (or leave blank for all files)\n\n"
            "Example 2 (Key textures p_a/p_a_c):\n"
            "  Recommended regex:\n"
            "    Rule A: pattern=^(p_a)_c(\\.[^.]+)$  repl=\\1_1\\2\n"
            "    Rule B: pattern=^(p_a)(\\.[^.]+)$     repl=\\1_0\\2\n"
            "  Rules apply in order: first match _c, then non-_c.\n\n"
            "Important: Click 'Scan & Preview' to verify mappings, then 'Apply Rename'."
        )
        ttk.Label(tips, text=help_text, justify="left").pack(anchor="w", padx=6, pady=6)

    def browse_dir(self):
        d = filedialog.askdirectory()
        if d:
            self.dir_var.set(d)

    def toggle_rule_fields(self):
        if self.rule_type.get() == "suffix":
            self.regex_frame.pack_forget()
            self.suffix_frame.pack(fill="x", padx=6, pady=6)
        else:
            self.suffix_frame.pack_forget()
            self.regex_frame.pack(fill="x", padx=6, pady=6)

    def add_rule(self):
        rtype = self.rule_type.get()
        if rtype == "suffix":
            olds = [s.strip() for s in self.old_suffixes.get().split(',') if s.strip()!='']
            news = [s.strip() for s in self.new_suffixes.get().split(',') if s.strip()!='']
            if not olds or not news or len(olds) != len(news):
                messagebox.showerror("Error", "Suffix rule requires equal number of old and new suffixes (comma-separated)")
                return
            rule = {"type":"suffix", "olds": olds, "news": news}
            self.rules.append(rule)
            self.rules_listbox.insert("end", f"SUFFIX: {olds} -> {news}")
        else:
            pat = self.regex_pattern.get().strip()
            repl = self.regex_repl.get()
            if not pat or repl is None:
                messagebox.showerror("Error", "Regex rule requires pattern and replacement")
                return
            # test compile
            try:
                re.compile(pat)
            except re.error as e:
                messagebox.showerror("Error", f"Regex compilation failed: {e}")
                return
            rule = {"type":"regex", "pattern": pat, "repl": repl}
            self.rules.append(rule)
            self.rules_listbox.insert("end", f"REGEX: {pat} -> {repl}")

    def clear_rules(self):
        if messagebox.askyesno("Confirm", "Clear all rules?"):
            self.rules = []
            self.rules_listbox.delete(0, "end")

    def delete_selected_rule(self):
        sel = self.rules_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        del self.rules[idx]
        self.rules_listbox.delete(idx)

    def move_rule(self, delta):
        sel = self.rules_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        new = idx + delta
        if new < 0 or new >= len(self.rules):
            return
        self.rules[idx], self.rules[new] = self.rules[new], self.rules[idx]
        # refresh listbox
        self.rules_listbox.delete(0, "end")
        for r in self.rules:
            if r["type"] == "suffix":
                self.rules_listbox.insert("end", f"SUFFIX: {r['olds']} -> {r['news']}")
            else:
                self.rules_listbox.insert("end", f"REGEX: {r['pattern']} -> {r['repl']}")
        self.rules_listbox.selection_set(new)

    def do_preview(self):
        directory = self.dir_var.get().strip()
        if not directory or not os.path.isdir(directory):
            messagebox.showerror("Error", "Please select a valid directory first")
            return
        exts = self.ext_var.get().strip()
        recursive = self.recursive_var.get()
        files = scan_files(directory, exts, recursive)
        if not files:
            messagebox.showinfo("Info", "No matching files found in directory.")
            return
        plan = build_rename_plan(files, self.rules, skip_existing=self.skip_existing_var.get())
        self.preview_plan = plan
        # show in text
        self.preview_text.delete("1.0", "end")
        ok = [p for p in plan if p[2]=="OK"]
        skips = [p for p in plan if p[2]!="OK"]
        self.preview_text.insert("end", f"Scanned files: {len(files)}, matching rename items: {len(plan)} (renamable: {len(ok)}, skipped/conflicted/existing: {len(skips)})\n\n")
        for src, dst, reason in plan:
            self.preview_text.insert("end", f"{reason:12}  {os.path.relpath(src,directory)}  ->  {os.path.relpath(dst,directory)}\n")
        self.preview_text.see("1.0")

    def do_apply(self):
        if not self.preview_plan:
            if messagebox.askyesno("Confirm", "No preview plan, scan and generate preview first?"):
                self.do_preview()
            if not self.preview_plan:
                return
        directory = self.dir_var.get().strip()
        if not directory:
            messagebox.showerror("Error", "Please select a directory first")
            return
        # confirm
        if not messagebox.askyesno("Confirm", "Rename operation is irreversible (unless undone). Proceed?"):
            return
        overwrite = not self.skip_existing_var.get()
        # execute
        plan_ok = [p for p in self.preview_plan if p[2]=="OK"]
        if not plan_ok:
            messagebox.showinfo("Info", "No executable rename items (all skipped or conflicted).")
            return
        log, errors = execute_plan(plan_ok, overwrite=overwrite)
        if log:
            logpath = save_log(directory, log)
            messagebox.showinfo("Completed", f"Successfully renamed {len(log)} files.\nLog saved: {logpath}")
        else:
            messagebox.showinfo("Completed", "No files were renamed.")
        if errors:
            self.preview_text.insert("end", "\n=== Error List ===\n")
            for e in errors:
                self.preview_text.insert("end", f"ERR: {e}\n")
        # clear preview_plan to force re-scan next time
        self.preview_plan = []
        self.do_preview()  # refresh preview to reflect current state

    def do_undo(self):
        directory = self.dir_var.get().strip()
        if not directory or not os.path.isdir(directory):
            messagebox.showerror("Error", "Please select a valid directory to find log files")
            return
        latest = find_latest_log(directory)
        if not latest:
            messagebox.showinfo("Info", "No log files found (.rename_log_*.json)")
            return
        if not messagebox.askyesno("Confirm Undo", f"Attempt to undo based on log: {os.path.basename(latest)}. Confirm?"):
            return
        errors = undo_log(latest)
        if errors:
            messagebox.showwarning("Undo Completed (with errors)", f"{len(errors)} issues during undo. See preview area for details.")
            self.preview_text.insert("end", "\n=== Undo Errors ===\n")
            for e in errors:
                self.preview_text.insert("end", f"{e}\n")
        else:
            messagebox.showinfo("Undo Completed", "Successfully undone based on log.")
        self.do_preview()

    def open_log_dir(self):
        d = self.dir_var.get().strip()
        if not d:
            messagebox.showerror("Error", "Please select a directory first")
            return
        try:
            if os.name == 'nt':
                os.startfile(d)
            elif os.uname().sysname == 'Darwin':
                os.system(f'open "{d}"')
            else:
                os.system(f'xdg-open "{d}"')
        except Exception:
            messagebox.showinfo("Info", f"Log directory: {d}")

    def _load_presets(self):
        # clear existing rules & add two example rules
        self.rules = []
        self.rules_listbox.delete(0, "end")
        # Preset 1: day/night -> 0/1
        r1 = {"type":"suffix", "olds":["_day","_night"], "news":["_0","_1"]}
        self.rules.append(r1)
        self.rules_listbox.insert("end", f"SUFFIX: {r1['olds']} -> {r1['news']}")
        # Preset 2: p_a_c.png -> p_a_1.png ; p_a.png -> p_a_0.png  (regex)
        r2 = {"type":"regex", "pattern": r'^(p_a)_c(\\.[^.]+)$', "repl": r'\\1_1\\2'}
        r3 = {"type":"regex", "pattern": r'^(p_a)(\\.[^.]+)$', "repl": r'\\1_0\\2'}
        # Note: in the UI, backslashes need escaping so we store them as raw strings
        self.rules.append(r2)
        self.rules_listbox.insert("end", f"REGEX: {r2['pattern']} -> {r2['repl']}")
        self.rules.append(r3)
        self.rules_listbox.insert("end", f"REGEX: {r3['pattern']} -> {r3['repl']}")

if __name__ == "__main__":
    app = RenamerGUI()
    app.mainloop()

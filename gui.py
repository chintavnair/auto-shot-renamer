"""Shot Renamer window: drop clips in, listen, fix names, rename."""
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from tkinterdnd2 import DND_FILES, TkinterDnD

import shotrename as sr

ON, OFF = "☑", "☐"


class App:
    def __init__(self, root):
        self.root = root
        root.title("Shot Renamer")
        root.geometry("980x540")
        root.minsize(760, 380)
        self.rows = {}  # iid -> {path, heard, new, status, ticked}
        self.model = None
        self.last = None  # (log, [(iid, old_path, new_path)])
        self.q = queue.Queue()
        self.busy = False

        pad = {"padx": 12}
        top = ttk.Frame(root)
        top.pack(fill="x", pady=(12, 6), **pad)
        drop = ttk.Label(top, text="Drop clips or folders here", anchor="center", relief="groove", padding=14)
        drop.pack(side="left", fill="x", expand=True)
        for text, cmd in (("Add Files", self.add_files), ("Add Folder", self.add_folder), ("Clear", self.clear)):
            ttk.Button(top, text=text, command=cmd).pack(side="left", padx=(8, 0))
        for w in (root, drop):
            w.drop_target_register(DND_FILES)
            w.dnd_bind("<<Drop>>", lambda e: self.add(root.tk.splitlist(e.data)))

        mid = ttk.Frame(root)
        mid.pack(fill="both", expand=True, pady=6, **pad)
        cols = ("tick", "file", "heard", "new", "status")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="browse")
        for c, text, w in (("tick", "", 34), ("file", "File", 190), ("heard", "Heard", 270),
                           ("new", "New name", 260), ("status", "Status", 110)):
            self.tree.heading(c, text=text)
            self.tree.column(c, width=w, minwidth=w if c == "tick" else 60, stretch=c != "tick", anchor="center" if c == "tick" else "w")
        sb = ttk.Scrollbar(mid, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<Button-1>", self.on_click)
        self.tree.bind("<space>", lambda e: self.toggle(self.tree.focus()))
        self.tree.bind("<Double-1>", self.on_double)

        bot = ttk.Frame(root)
        bot.pack(fill="x", pady=(6, 12), **pad)
        self.status = tk.StringVar(value="Add some clips to begin. Double-click a row to edit its name.")
        ttk.Label(bot, textvariable=self.status).pack(side="top", anchor="w")
        self.bar = ttk.Progressbar(bot, mode="determinate")
        self.bar.pack(side="top", fill="x", pady=6)
        self.btn_listen = ttk.Button(bot, text="Listen", command=self.listen)
        self.btn_rename = ttk.Button(bot, text="Rename Ticked", command=self.rename)
        self.btn_undo = ttk.Button(bot, text="Undo Last Rename", command=self.undo, state="disabled")
        for b in (self.btn_listen, self.btn_rename, self.btn_undo):
            b.pack(side="left", padx=(0, 8))
        self.poll()

    # ---- list handling
    def add_files(self):
        exts = " ".join("*" + e for e in sorted(sr.EXTS))
        self.add(filedialog.askopenfilenames(title="Add clips", filetypes=[("Media", exts), ("All", "*.*")]))

    def add_folder(self):
        d = filedialog.askdirectory(title="Add folder")
        if d:
            self.add([d])

    def add(self, paths):
        known = {r["path"] for r in self.rows.values()}
        for f in sr.find_files(paths):
            if f not in known:
                iid = self.tree.insert("", "end")
                self.rows[iid] = dict(path=f, heard="", new="", status="added", ticked=False)
                self.refresh(iid)

    def clear(self):
        if not self.busy:
            self.tree.delete(*self.tree.get_children())
            self.rows.clear()

    def refresh(self, iid):
        r = self.rows[iid]
        self.tree.item(iid, values=(ON if r["ticked"] else OFF, r["path"].name, r["heard"], r["new"], r["status"]))

    def toggle(self, iid):
        if iid in self.rows and self.rows[iid]["new"] and self.rows[iid]["status"] in ("ok", "edited"):
            self.rows[iid]["ticked"] = not self.rows[iid]["ticked"]
            self.refresh(iid)

    def on_click(self, e):
        if self.tree.identify_region(e.x, e.y) == "cell" and self.tree.identify_column(e.x) == "#1":
            self.toggle(self.tree.identify_row(e.y))

    def on_double(self, e):
        iid = self.tree.identify_row(e.y)
        if iid not in self.rows or self.tree.identify_column(e.x) == "#1" or self.busy:
            return
        r = self.rows[iid]
        if r["status"] == "renamed":
            return
        while True:
            text = simpledialog.askstring("New name", f"New name for {r['path'].name}", initialvalue=r["new"] or r["path"].name, parent=self.root)
            if text is None:
                return
            name = sr.clean_name(text, r["path"].suffix)
            if name:
                break
            messagebox.showerror("Invalid name", 'Names cannot be empty or contain  < > : " / \\ | ? *', parent=self.root)
        r.update(new=name, status="edited" if name != r["path"].name else "added", ticked=name != r["path"].name)
        self.refresh(iid)

    # ---- listening (worker thread -> queue -> Tk thread)
    def listen(self):
        todo = [(i, r["path"]) for i, r in self.rows.items() if r["status"] == "added"]
        if self.busy or not todo:
            return self.status.set("Nothing new to listen to.")
        self.set_busy(True)
        self.bar.configure(maximum=len(todo), value=0)
        threading.Thread(target=self.work, args=(todo,), daemon=True).start()

    def work(self, todo):
        try:
            if self.model is None:
                self.q.put(("msg", "Loading speech model (first run downloads ~500 MB)..."))
                self.model = sr.load_model()
            for n, (iid, path) in enumerate(todo, 1):
                self.q.put(("msg", f"Listening {n}/{len(todo)}: {path.name}"))
                self.q.put(("row", iid, *sr.listen(path, self.model)))
        except Exception as e:  # e.g. no internet on first run
            self.q.put(("error", str(e)))
        self.q.put(("done",))

    def poll(self):
        results = getattr(self, "_batch", [])
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "msg":
                    self.status.set(m[1])
                elif m[0] == "row":
                    _, iid, heard, slate, note = m
                    r = self.rows[iid]
                    r.update(heard=heard, status=note or "heard")
                    results.append((iid, (r["path"], heard, slate, note)))
                    self.bar.step(1)
                    self.refresh(iid)
                elif m[0] == "error":
                    messagebox.showerror("Could not listen", m[1], parent=self.root)
                elif m[0] == "done":
                    self.finish(results)
                    results = []
        except queue.Empty:
            pass
        self._batch = results
        self.root.after(100, self.poll)

    def finish(self, results):
        planned = sr.plan([x for _, x in results])
        for (iid, _), (_, _, new, status) in zip(results, planned):
            r = self.rows[iid]
            r.update(new=new or "", status=status, ticked=status == "ok")
            self.refresh(iid)
        for iid, r in self.rows.items():  # rows that never got heard (error) go back to the queue
            if r["status"] == "added":
                self.refresh(iid)
        self.set_busy(False)
        self.status.set(f"Done. {sum(r['ticked'] for r in self.rows.values())} ticked. Review, edit if needed, then Rename Ticked.")

    def set_busy(self, busy):
        self.busy = busy
        for b in (self.btn_listen, self.btn_rename):
            b.configure(state="disabled" if busy else "normal")

    # ---- rename / undo
    def rename(self):
        picked = [(i, r) for i, r in self.rows.items() if r["ticked"] and r["new"]]
        seen, ok = set(), []
        for iid, r in picked:
            target = r["path"].with_name(r["new"])
            key = str(target).lower()  # Windows names are case-insensitive
            if (target.exists() and key != str(r["path"]).lower()) or key in seen:
                r.update(status="CONFLICT", ticked=False)
                self.refresh(iid)
            else:
                seen.add(key)
                ok.append((iid, r))
        if not ok:
            return self.status.set("Nothing to rename.")
        if not messagebox.askyesno("Rename", f"Rename {len(ok)} file(s)?", parent=self.root):
            return
        try:
            log = sr.rename([(r["path"], r["new"]) for _, r in ok])
        except OSError as e:
            return messagebox.showerror("Rename failed", str(e), parent=self.root)
        self.last = (log, [(i, r["path"], r["path"].with_name(r["new"])) for i, r in ok])
        for iid, r in ok:
            r.update(path=r["path"].with_name(r["new"]), new="", status="renamed", ticked=False)
            self.refresh(iid)
        self.btn_undo.configure(state="normal")
        self.status.set(f"Renamed {len(ok)} file(s). Undo log: {log}")

    def undo(self):
        log, moves = self.last
        sr.undo(log)
        for iid, old, new in moves:
            if old.exists() and iid in self.rows:
                self.rows[iid].update(path=old, status="restored", new="", ticked=False)
                self.refresh(iid)
        self.last = None
        self.btn_undo.configure(state="disabled")
        self.status.set("Restored the original names.")


def main():
    root = TkinterDnD.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()

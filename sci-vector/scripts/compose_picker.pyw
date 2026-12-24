"""Local paper or brief to a new, editable PowerPoint document."""

import os
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

import sci_vector  # noqa: F401  Set up the skill's vendored dependencies.


def options(path, description, seed):
    args = {}
    if seed.strip():
        try:
            args["seed"] = int(seed)
        except ValueError:
            raise ValueError("Choose an integer seed or leave it blank.") from None
    text = description.strip()
    if not path:
        if not text:
            raise ValueError("Enter an idea or choose a paper.")
        args["idea"] = text
    elif Path(path).suffix.lower() == ".json":
        if text:
            raise ValueError("Clear the brief or remove the saved scene.")
        args["scene"] = path
    else:
        args["paper"] = path
        if text:
            args["brief"] = text
    return args


def start():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("Sci Vector  |  Illustration studio")
    root.resizable(False, False)
    panel = ttk.Frame(root, padding=(25, 23))
    panel.grid()
    status = tk.StringVar(
        value="Files stay local. PowerPoint will open the result in a new presentation."
    )
    source = tk.StringVar()
    seed = tk.StringVar()
    state = {"busy": False, "last": None}
    done = Queue()

    def label(row, text, **kwargs):
        ttk.Label(panel, text=text, **kwargs).grid(
            row=row, column=0, columnspan=3, sticky="w", pady=4
        )

    label(0, "Create a scientific illustration", font=("Segoe UI", 16, "bold"))
    label(1, "Enter a brief, select a paper, or combine them.")

    def choose():
        path = filedialog.askopenfilename(
            title="Choose a paper or saved scene",
            filetypes=[
                ("Paper or scene", "*.docx *.pdf *.txt *.md *.json"),
                ("All files", "*.*"),
            ],
        )
        if path:
            source.set(path)

    ttk.Button(panel, text="Choose file", command=choose).grid(
        row=2, column=0, sticky="w", pady=9
    )
    ttk.Entry(panel, textvariable=source, width=40, state="readonly").grid(
        row=2, column=1, padx=6, sticky="ew"
    )
    ttk.Button(panel, text="Clear", command=lambda: source.set("")).grid(
        row=2, column=2, sticky="e"
    )
    label(3, "Art direction", font=("Segoe UI", 10, "bold"))
    area = tk.Text(
        panel,
        width=56,
        height=5,
        wrap="word",
        font=("Segoe UI", 10),
        padx=8,
        pady=6,
        undo=True,
    )
    area.grid(row=4, column=0, columnspan=3, sticky="ew")
    examples = [
        (
            "Antibodies",
            "Two membranes with 6 gold Y-shaped antibodies and 6 purple receptors. Some antibodies bind to receptors. Dense free proteins.",
        ),
        ("Tissue", "Tumor tissue with 3 strata in distinct colors."),
        (
            "RNA vesicle",
            "A vesicle containing one RNA strand, with 5 purple receptors and dense proteins outside.",
        ),
    ]

    def sample(value):
        if area.get("1.0", "end").strip() and not messagebox.askyesno(
            "Insert example", "Replace your current brief with this example?"
        ):
            return
        area.delete("1.0", "end")
        area.insert("1.0", value)

    box = ttk.Frame(panel)
    box.grid(row=5, column=0, columnspan=3, sticky="w", pady=9)
    ttk.Label(box, text="Try an example  ").pack(side="left")
    for name, value in examples:
        ttk.Button(box, text=name, command=lambda v=value: sample(v)).pack(
            side="left", padx=2
        )
    ttk.Label(panel, text="Seed").grid(row=6, column=0, sticky="w")
    ttk.Entry(panel, textvariable=seed, width=10).grid(
        row=6, column=1, sticky="w", padx=6
    )
    ttk.Label(panel, text="Change this number to vary the layout.").grid(
        row=6, column=1, columnspan=2, sticky="e"
    )
    label(
        7, "Scenes are schematic. Colors and quantities do not reflect measured data."
    )
    bar = ttk.Progressbar(panel, mode="indeterminate")
    bar.grid(row=9, column=0, columnspan=3, sticky="ew", pady=10)
    ttk.Label(panel, textvariable=status, wraplength=510).grid(
        row=10, column=0, columnspan=3, sticky="w"
    )

    def work(out, args):
        try:
            import pythoncom

            pythoncom.CoInitialize()
            try:
                from compose import make

                make(out, **args, verify_ppt=True, live=True)
            finally:
                pythoncom.CoUninitialize()
            done.put((out, None))
        except Exception as exc:  # noqa: BLE001  Return all worker failures to the UI thread.
            done.put((out, str(exc) or type(exc).__name__))

    def poll():
        try:
            out, error = done.get_nowait()
        except Empty:
            root.after(200, poll)
            return
        state["busy"] = False
        draw.configure(state="normal")
        bar.stop()
        if out.is_dir():
            state["last"] = out
            folder.configure(state="normal")
        if error:
            status.set("Drawing stopped. Check the output folder for partial files.")
            messagebox.showerror("Drawing incomplete", error)
        else:
            status.set("Saved  " + str(out))

    def render():
        if state["busy"]:
            return
        try:
            args = options(source.get(), area.get("1.0", "end"), seed.get())
        except ValueError as exc:
            messagebox.showerror("Check the input", str(exc))
            return
        dest = filedialog.askdirectory(
            title="Choose an output folder, a new subfolder will be created"
        )
        if not dest:
            return
        out = Path(dest) / datetime.now().strftime("Sci-Vector-%Y%m%d-%H%M%S-%f")
        state["busy"] = True
        draw.configure(state="disabled")
        bar.start(14)
        status.set("Drawing shapes and checking the PowerPoint file…")
        Thread(target=work, args=(out, args), daemon=True).start()
        poll()

    draw = ttk.Button(panel, text="Create and open in PowerPoint", command=render)
    draw.grid(row=8, column=0, columnspan=2, sticky="ew", pady=6)
    folder = ttk.Button(
        panel,
        text="Open folder",
        state="disabled",
        command=lambda: os.startfile(state["last"]),
    )
    folder.grid(row=8, column=2, padx=(8, 0), sticky="ew")
    root.protocol("WM_DELETE_WINDOW", lambda: None if state["busy"] else root.destroy())
    root.mainloop()


if __name__ == "__main__":
    start()

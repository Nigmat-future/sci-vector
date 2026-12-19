"""Windows shortcut for the complex-figure reconstruction command."""
from datetime import datetime
from pathlib import Path
from queue import Queue,Empty
from threading import Thread
import tkinter as tk
from tkinter import filedialog,messagebox,ttk

import sci_vector


def start():
    import pythoncom
    from live import selected_picture
    from win32com.client import GetActiveObject
    from rebuild import run
    root=tk.Tk()
    root.title("Sci Vector  |  Figure reconstruction")
    root.resizable(False,False)
    panel=ttk.Frame(root,padding=22)
    panel.grid()
    status=tk.StringVar(value="Choose a file or select one picture in PowerPoint.")
    detail=tk.BooleanVar(value=False)
    ocr=tk.BooleanVar(value=True)
    proof=tk.BooleanVar(value=True)
    active=tk.BooleanVar(value=False)
    layout=tk.StringVar()
    busy=False
    ttk.Label(panel,text="Rebuild as PowerPoint shapes",font=("Segoe UI",15,"bold")).grid(
        row=0,column=0,columnspan=2,sticky="w",pady=(0,8))
    ttk.Label(panel,text="Your original stays intact. Output includes a deck and object map.").grid(
        row=1,column=0,columnspan=2,sticky="w",pady=(0,10))
    for j,(text,v) in enumerate([("Extra detail, larger files",detail),("Editable text with OCR",ocr),
                                 ("Export PowerPoint proof",proof),("Append to the current deck",active)]):
        ttk.Checkbutton(panel,text=text,variable=v).grid(row=2+j//2,column=j%2,sticky="w",padx=(0,18),pady=4)
    def choose_layout():
        path=filedialog.askopenfilename(title="Optional layout",filetypes=[("Layout","*.json")])
        if path:
            layout.set(path)
    ttk.Button(panel,text="Load layout (optional)",command=choose_layout).grid(row=4,column=0,sticky="ew",pady=10)
    ttk.Entry(panel,textvariable=layout,width=27).grid(row=4,column=1,sticky="ew")
    bar=ttk.Progressbar(panel,mode="indeterminate")
    bar.grid(row=7,column=0,columnspan=2,sticky="ew",pady=12)
    ttk.Label(panel,textvariable=status,wraplength=410).grid(row=8,column=0,columnspan=2,sticky="w")
    def close():
        if not busy:
            root.destroy()
    root.protocol("WM_DELETE_WINDOW",close)
    def launch(selection):
        nonlocal busy
        path=expected=None
        append=selection or active.get()
        try:
            if selection:
                deck,_=selected_picture()
                expected=deck.FullName
                base=filedialog.askdirectory(title="Choose an output directory")
                if not base:
                    return
                base=Path(base)
            else:
                source=filedialog.askopenfilename(title="Select an illustration",filetypes=[
                    ("Images","*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp")])
                if not source:
                    return
                path=Path(source)
                base=path.parent
                if append:
                    expected=GetActiveObject("PowerPoint.Application").ActivePresentation.FullName
            if expected and not messagebox.askokcancel("Confirm the destination",
                    f"Append a slide to {Path(expected).name}? Save the deck manually."):
                return
        except Exception as exc:
            messagebox.showerror("Check PowerPoint",str(exc))
            return
        folder=base/("PPT_Redraw_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
        options=dict(active=append,expected=expected,live=not append,detail=detail.get(),ocr=ocr.get(),
                     verify_ppt=proof.get(),layout_path=Path(layout.get().strip()) if layout.get().strip() else None)
        queue=Queue()
        def worker():
            pythoncom.CoInitialize()
            try:
                queue.put(run(folder,path,**options))
            except Exception as exc:
                queue.put(str(exc))
            finally:
                pythoncom.CoUninitialize()
        def poll():
            nonlocal busy
            try:
                result=queue.get_nowait()
            except Empty:
                root.after(250,poll)
                return
            busy=False
            for button in buttons:
                button.configure(state="normal")
            bar.stop()
            status.set(str(folder))
            if isinstance(result,str):
                messagebox.showerror("Unable to finish",result+"\n\nIntermediate files are preserved.")
            else:
                messagebox.showinfo("Presentation ready",
                    f"{result['parts']} foreground regions, {result['live_text']} text boxes.\n"
                    "Press Alt+F10 to view objects. Review grouping, text and overlaps in parts.png.\n\n"+str(folder))
        busy=True
        for button in buttons:
            button.configure(state="disabled")
        status.set("Separating objects, tracing shapes and writing PPT. Complex images can take a while.")
        bar.start()
        Thread(target=worker,daemon=True).start()
        root.after(250,poll)
    buttons=[ttk.Button(panel,text="Choose a local image",command=lambda:launch(False)),
             ttk.Button(panel,text="Redraw selection on a new slide",command=lambda:launch(True))]
    for i,button in enumerate(buttons):
        button.grid(row=6,column=i,sticky="ew",pady=(6,0),ipady=7)
    root.mainloop()


if __name__=="__main__":
    try:
        start()
    except Exception as error:
        messagebox.showerror("Sci Vector",str(error))

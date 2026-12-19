"""Windows image picker for drawing in PowerPoint with the installed local skill."""
from argparse import Namespace
from datetime import datetime
import json
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

import sci_vector


def run(root):
    from live import draw,selected_picture
    from win32com.client import GetActiveObject
    import pythoncom

    active_name=None
    try:
        app=GetActiveObject("PowerPoint.Application")
        if app.Presentations.Count and not app.ActivePresentation.ReadOnly:
            active_name=app.ActivePresentation.FullName
    except pythoncom.com_error:
        pass
    if "--active" in sys.argv and not active_name:
        raise RuntimeError("Open an editable PowerPoint presentation first.")
    if active_name:
        try:
            deck,picture=selected_picture()
        except RuntimeError:
            picture=None
        if picture is not None:
            use=messagebox.askyesnocancel("Sci Vector",
                f"Redraw the selection in {Path(active_name).name}?\n\n"
                "Yes    Draw on a new slide, preserve the original\nNo    Choose a file\nCancel    Exit",parent=root)
            if use is None:
                return
            if use:
                base=filedialog.askdirectory(parent=root,title="Choose a folder for the output")
                if not base:
                    return
                target=Path(base)/("PPT_vector_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
                info=sci_vector.from_selection(target,expected=active_name)
                messagebox.showinfo("Drawing complete",f"New slide with {info['drawn']} objects. Review the slide and save the PPT.\nFiles in {target}",parent=root)
                return
    path=filedialog.askopenfilename(parent=root,title="Select an illustration",filetypes=[
        ("Illustration","*.png *.jpg *.jpeg *.webp *.tif *.tiff *.bmp")])
    if not path:
        return
    src=Path(path)
    target=src.parent/(src.stem+"_vector_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
    current=False
    if active_name:
        current=messagebox.askyesnocancel("Destination",
            f"Append a slide to {Path(active_name).name}?\n\n"
            "Yes    Add a slide, save the original manually\nNo    Create a new deck\nCancel    Exit",
            parent=root)
        if current is None:
            return
    root.title("Sci Vector")
    label=tk.Label(root,text="Reading text and paths locally…",font=("Segoe UI",12),padx=30,pady=24)
    label.pack()
    root.deiconify()
    root.update()
    opts=Namespace(cmd="trace",input=src,out=target,layout=None,no_ocr=False,min_score=.85,
                   no_gradients=False,profile="balanced",pptx=False)
    sci_vector.execute(opts)
    report=json.loads((target/"report.json").read_text(encoding="utf8"))
    root.withdraw()
    if report["objects"]>1000 and not messagebox.askokcancel("Complex image",
            f"Found {report['objects']} shapes. PowerPoint drawing may be slow. Continue?\n"
            f"SVG saved in {target}",parent=root):
        return
    info=draw(target,active=current,expected=active_name if current else None,
              delay=60 if report["objects"]<300 else 0)
    action="Slide added. Save the presentation manually." if current else "Saved as live.pptx."
    messagebox.showinfo("Drawing complete",f"Drew {info['drawn']} objects, including {report['live_text']} text boxes.\n"
        f"{action}\nReview labels, thin lines and arrows.\n\nOutput\n{target}",parent=root)


if __name__=="__main__":
    root=tk.Tk()
    root.withdraw()
    try:
        run(root)
    except Exception as exc:
        messagebox.showerror("Sci Vector",str(exc),parent=root)
    finally:
        root.destroy()

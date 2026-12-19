"""Start the native PowerPoint editor for the parametric vesicle cover."""
from datetime import datetime
from pathlib import Path
from tkinter import Tk, filedialog, messagebox, simpledialog
import sci_vector
from cover import build


def pick(root):
    from win32com.client import GetActiveObject
    import pythoncom
    title=simpledialog.askstring("Sci Vector  ·  Vesicle cover","Enter a title, leave blank for art only",initialvalue="Vesicle uptake",parent=root)
    if title is None:
        return
    active=None
    try:
        app=GetActiveObject("PowerPoint.Application")
        if app.Presentations.Count and not app.ActivePresentation.ReadOnly:
            active=app.ActivePresentation.FullName
    except pythoncom.com_error:
        pass
    existing=False
    if active:
        existing=messagebox.askyesnocancel("Destination",
          f"Add a cover to {Path(active).name}?\n\nYes    Add a slide, save the original manually\nNo    New portrait deck\nCancel    Exit",
          default="no",parent=root)
        if existing is None:
            return
    base=filedialog.askdirectory(title="Choose a folder for the PPTX file",parent=root)
    if not base:
        return
    dest=Path(base)/datetime.now().strftime("Vesicle_%Y%m%d_%H%M%S")
    info=build(dest,title.strip(),"CELL BIOLOGY" if title.strip() else "",live=True,parts=True,
               active=existing,expected=active if existing else None)
    messagebox.showinfo("Sci Vector",f"Saved {info['native_shapes']} PowerPoint objects.\n"
        f"Press Alt+F10 to open the Selection Pane and select proteins or nucleic acids.\n\n{dest}",parent=root)


if __name__=="__main__":
    root=Tk()
    root.withdraw()
    try:
        pick(root)
    except Exception as e:
        messagebox.showerror("Sci Vector",str(e),parent=root)
    finally:
        root.destroy()

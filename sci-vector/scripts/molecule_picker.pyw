"""Navigate an indexed native drawing without modifying the user's slides."""
import json
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import sci_vector
import numpy as np
from PIL import Image, ImageTk
from molecule_ppt import EVIDENCE


def select(folder,item,app=None):
    import win32com.client as win
    if app is None:
        app=win.Dispatch("PowerPoint.Application")
    target=(folder/"Redraw.pptx").resolve()
    doc=None
    for j in range(1,app.Presentations.Count+1):
        existing=app.Presentations.Item(j)
        if Path(existing.FullName)==target and existing.Windows.Count:
            doc=existing
            break
    if doc is None:
        doc=app.Presentations.Open(str(target),WithWindow=True)
    window=doc.Windows(1)
    window.Activate()
    window.ViewType=9
    window.View.GotoSlide(1)
    shape=doc.Slides(1).Shapes.Item(item["ppt_name"])
    if shape.Name!=item["ppt_name"]:
        raise ValueError("The object name has changed.")
    shape.Select(-1)
    return doc


def main(root,folder):
    root.title("Sci Vector  ·  Object picker")
    data=json.loads((folder/"report.json").read_text(encoding="utf-8"))
    img=Image.open(folder/"Source.png").convert("RGB")
    index=np.array(Image.open(folder/"index.png"))
    items={o["id"]:o for o in data["objects"]}
    w,h=img.size
    if index.shape!=(h,w) or set(np.unique(index))-{0}!=set(items):
        raise ValueError("The index does not match the presentation.")
    root.configure(bg="#eef2ef")
    root.attributes("-topmost",True)
    root.resizable(False,False)
    scale=min(1, (root.winfo_screenheight()-275)/h,root.winfo_screenwidth()*.34/w)
    size=(max(240,round(w*scale)),max(270,round(h*scale)))
    frame=ttk.Frame(root,padding=12)
    frame.pack()
    info=tk.StringVar(value="Click the preview to select a PPT objects")
    status=tk.StringVar(value="Scroll to zoom, right-click to reset. The map retains original positions.")
    ttk.Label(frame,textvariable=info,font=("Segoe UI",12,"bold")).pack(anchor="w",pady=(0,8))
    canvas=tk.Canvas(frame,width=size[0],height=size[1],highlightthickness=0,cursor="crosshair")
    canvas.pack()
    photo=canvas.create_image(0,0,anchor="nw")
    state=dict(x=0,y=0,zoom=1,current=0)
    def draw():
        x,y,z=state["x"],state["y"],state["zoom"]
        view=img.crop((x,y,x+w/z,y+h/z))
        if state["current"]:
            mask=Image.fromarray(np.uint8(index==state["current"])*125).crop((x,y,x+w/z,y+h/z))
            view.paste((0,247,233),(0,0,view.width,view.height),mask)
        canvas.image=ImageTk.PhotoImage(view.resize(size,Image.Resampling.BILINEAR))
        canvas.itemconfigure(photo,image=canvas.image)
    def point(event):
        return (min(w-1,int(state["x"]+event.x*w/size[0]/state["zoom"])),
                min(h-1,int(state["y"]+event.y*h/size[1]/state["zoom"])))
    def inspect(i):
        if i!=state["current"]:
            state["current"]=i
            info.set(items[i]["ppt_name"] if i else "Background or gap")
            if i:
                p=items[i]
                status.set(EVIDENCE[p["evidence"]]+f' · {p["shapes"]} shapes · {p["subcontours"]} subpaths')
            else:
                status.set("Scroll to inspect smaller contours, right-click to reset.")
            draw()
    def zoom(event):
        x,y=point(event)
        z=min(8,max(1,state["zoom"]*(2 if event.delta>0 else .5)))
        state.update(zoom=z,x=round(np.clip(x-event.x*w/size[0]/z,0,w-w/z)),
                     y=round(np.clip(y-event.y*h/size[1]/z,0,h-h/z)))
        draw()
    def hover(event):
        x,y=point(event)
        inspect(int(index[y,x]))
    def click(event=None):
        try:
            if event is not None:
                hover(event)
                i=state["current"]
                if not i:
                    return
            else:
                i=int(entry.get())
                if i not in items:
                    raise ValueError("Unknown object ID.")
                state.update(x=0,y=0,zoom=1,current=-1)
                inspect(i)
            state["doc"]=select(folder,items[i])
        except Exception as error:
            messagebox.showerror("Selection failed",str(error),parent=root)
    def reset(event):
        state.update(zoom=1,x=0,y=0)
        draw()
    canvas.bind("<Motion>",hover)
    canvas.bind("<MouseWheel>",zoom)
    canvas.bind("<Button-1>",click)
    canvas.bind("<Button-3>",reset)
    ttk.Label(frame,textvariable=status,wraplength=size[0]).pack(anchor="w",pady=7)
    row=ttk.Frame(frame)
    row.pack(fill="x")
    ttk.Label(row,text="ID").pack(side="left")
    entry=ttk.Entry(row,width=7)
    entry.pack(side="left",padx=6)
    entry.bind("<Return>",lambda e:click())
    ttk.Button(row,text="Select in PPT  ",command=click).pack(side="left")
    ttk.Button(row,text="Reset",command=lambda:reset(None)).pack(side="right")
    draw()
    root.deiconify()
    root.mainloop()


if __name__=="__main__":
    root=tk.Tk()
    root.withdraw()
    try:
        path=sys.argv[1] if len(sys.argv)>1 else filedialog.askdirectory(title="Choose the molecular redraw folder")
        if path:
            main(root,Path(path).resolve())
    except Exception as exc:
        messagebox.showerror("Object picker",str(exc),parent=root)

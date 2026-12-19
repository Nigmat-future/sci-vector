"""Windows Illustrator handoff. Only opens a private copy of a generated SVG."""
from pathlib import Path
import json
import re
import tempfile
from scene_check import validate




SCRIPT = r'''
(function(base) {
    var src = new File(base+"/source.svg");
    var dst = new File(base+"/figure.ai");
    var preview = new File(base+"/illustrator.png");
    var oldLevel = app.userInteractionLevel;
    var previous = app.documents.length ? app.activeDocument : null;
    var doc = null;
    try {
        app.userInteractionLevel = UserInteractionLevel.DONTDISPLAYALERTS;
        if (!src.exists || dst.exists || preview.exists) throw Error("Invalid job paths");
        doc = app.open(src);
        var result = [String(app.version),doc.pathItems.length,doc.textFrames.length,
                      doc.groupItems.length,doc.rasterItems.length,doc.placedItems.length];
        if (doc.rasterItems.length || doc.placedItems.length) throw Error("Unexpected raster or placed artwork");
        var opts = new IllustratorSaveOptions();
        opts.pdfCompatible = true;
        doc.saveAs(dst, opts);
        var png = new ExportOptionsPNG24();
        png.antiAliasing = true;
        png.artBoardClipping = true;
        png.transparency = true;
        doc.exportFile(preview,ExportType.PNG24,png);
        return result.join("|");
    } catch (e) {
        return "ERROR: "+String(e)+" at line "+e.line;
    } finally {
        if (doc) doc.close(SaveOptions.DONOTSAVECHANGES);
        if (previous) previous.activate();
        app.userInteractionLevel = oldLevel;
    }
})(__BASE__)
'''


def export(folder, launch):
    import win32com.client
    import pythoncom
    names = ["figure.ai","illustrator.png","illustrator.json"]
    if any((folder/name).exists() for name in names):
        raise FileExistsError("Illustrator output exists. Choose a fresh trace directory.")
    data = (folder/"figure.svg").read_bytes()
    report = json.loads((folder/"report.json").read_text(encoding="utf8"))
    validate(data,report)
    try:
        app = (win32com.client.Dispatch if launch else win32com.client.GetActiveObject)("Illustrator.Application")
    except pythoncom.com_error as exc:
        raise RuntimeError("Cannot connect to Illustrator. Open it or use --launch. "+str(exc)) from exc
    with tempfile.TemporaryDirectory(dir=folder,prefix="ai-") as tmp:
        work = Path(tmp)
        (work/"source.svg").write_bytes(data)
        code = SCRIPT.replace("__BASE__", json.dumps(work.as_posix()))
        try:
            raw = str(app.DoJavaScript(code))
        except pythoncom.com_error as exc:
            raise RuntimeError("Illustrator failed to run JSX. "+str(exc)) from exc
        if not re.fullmatch(r"[\d.]+(?:\|\d+){5}",raw):
            raise RuntimeError("Illustrator: "+raw)
        version,*values = raw.split("|")
        details = dict(zip(["paths","text_frames","groups","rasters","placed"],map(int,values)))
        details.update(version=version, expected_text=report["live_text"])
        if details["text_frames"] < report["live_text"]:
            raise ValueError("Illustrator lost live text. Check installed fonts and SVG.")
        if not all((work/name).stat().st_size>0 for name in names[:2]):
            raise RuntimeError("Illustrator output is empty.")
        (work/names[2]).write_text(json.dumps(details,indent=2),encoding="utf8")
        for name in names:
            (work/name).rename(folder/name)
        return json.dumps(details,indent=2)

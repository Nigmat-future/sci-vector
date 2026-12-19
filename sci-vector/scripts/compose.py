"""Local, transparent planning from a document, a short brief or an editable art direction."""
from pathlib import Path
import re,json
from hashlib import sha256
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from io import BytesIO
from watercolour import Painter,W,H
from rebuild import dump,audit

WORDS={
    "vesicle":r"\b(?:vesicles?|exosomes?|liposomes?)\b",
    "membrane":r"\b(?:membranes?|bilayers?)\b",
    "receptor":r"\breceptors?\b",
    "antibody":r"\bantibod(?:y|ies)\b|\bIgG\b",
    "cell":r"\bcell(?:s|ular)?\b|\btissues?\b|\bmelanoma\b|\btumou?r",
    "validation":r"\bcohorts?\b|\bstrata\b|external validation",
}
NUM=dict(zip("one two three four five six seven eight nine ten".split(),range(1,11)))
COLORS={"gold":"FBC52B","purple":"9652AB","blue":"498BD1","yellow":"F4CE40",
        "pink":"DA608F","green":"4DAB83","red":"E35252","orange":"F28A3B"}


def read_paper(path):
    suffix=path.suffix.lower()
    if suffix==".docx":
        with ZipFile(path) as z:
            root=ET.fromstring(z.read("word/document.xml"))
        content="\n".join("".join(t.text or "" for t in p.iterfind(".//{*}t")) for p in root.iterfind(".//{*}p"))
    elif suffix==".pdf":
        from pypdf import PdfReader
        pdf=PdfReader(path)
        content="\n".join(p.extract_text() or "" for p in pdf.pages[:4])
    elif suffix in (".md",".txt"):
        content=path.read_text(encoding="utf-8-sig")
    else:
        raise ValueError("Use DOCX, searchable PDF, Markdown or TXT.")
    lines=[line.strip("#* \t") for line in content.splitlines() if line.strip("#* \t")]
    if not lines or len(content.strip())<40:
        raise ValueError("No usable text. A searchable paper or typed brief is needed.")
    title=lines[0]
    body="\n".join(lines)
    match=re.search(r"(?im)^abstract\b\s*:?\s*",body)
    abstract=body[match.end():] if match else "\n".join(lines[1:]) or body
    abstract=re.split(r"(?im)^\s*(?:key\s*words?|introduction|background and aims|1\.\s+introduction)\b",abstract)[0]
    return title,re.sub(r"\s+"," ",abstract).strip()[:5500]


def number(text,noun,fallback):
    token=r"(\d+|"+'|'.join(NUM)+r")"
    m=re.search(r"\b"+token+r"\s+(?:groups?\s+of\s+)?(?:gold(?:en)?|purple|blue|pink|green|red|orange|yellow)?\s*(?:Y-shaped|transmembrane|cell|lipid)?\s*(?:"+noun+")",text,re.I)
    if not m:return fallback
    value=m[1].lower()
    return int(value) if value.isdigit() else NUM[value]


def pigment(text,noun,default):
    for word,color in COLORS.items():
        if re.search(re.escape(word)+r"(?:en)?\s*(?:Y-shaped|transmembrane)?\s*(?:"+noun+")",text,re.I):
            return color
    return default


def research_facts(abstract):
    """Capture only explicit, paired AUROCs from a non-replication statement."""
    paired=re.search(r"Neither primary state replicated.{0,85}?responder-oriented stratified AUROC was (0\.\d+) for "
                     r"([a-zA-Z0-9_-]+)\b.{0,140}?\band (0\.\d+) for ([a-zA-Z0-9_-]+)\b",abstract,re.I)
    size=re.search(r"\bin (\d+) external [^.;]{1,70}?patients across (\w+) strata\b",abstract,re.I)
    if not (paired and size):return {}
    strata=NUM.get(size[2].lower(),int(size[2]) if size[2].isdigit() else None)
    if not strata:return {}
    return dict(patients=int(size[1]),strata=strata,
                scores=[[paired[2],paired[1]],[paired[4],paired[3]]],
                evidence=[paired[0],size[0]],finding="Neither primary state replicated")


def paper_excerpt(abstract):
    """Keep a whole sentence for the proof, or omit it. Never shorten a qualifier."""
    sentences=re.split(r"(?<=[.?!])\s+(?=[A-Z])",abstract)
    for sentence in reversed(sentences):
        s=sentence.strip()
        if re.search(r"[.?!]$",s) and 20<=len(s)<=240 and line_units(s)<=233:
            return s
    return ""


def line_units(s):
    return sum(2 if ord(c)>255 else 1 for c in s)


def wrap_lines(s,limit):
    lines=[]
    line=""
    for part in re.findall(r"[A-Za-z0-9.‘’_/%-]+|.",s):
        if line and line_units(line+part)>limit:
            lines.append(line.strip())
            line=""
        line+=part
    if line.strip():lines.append(line.strip())
    return "\n".join(lines)


def plan_from_text(text,*,paper=False,seed=43):
    signals={key:bool(re.search(p,text,re.I)) for key,p in WORDS.items()}
    if not any(signals[k] for k in ("membrane","receptor","antibody","cell","vesicle")):
        raise ValueError("Describe tissue, membranes, antibodies or a vesicle. For a paper, add --brief to guide the scene.")
    mode="membranes" if signals["membrane"] or signals["receptor"] or signals["antibody"] else "tissues"
    if paper and signals["validation"] and signals["cell"]:mode="tissues"
    elif signals["vesicle"]:mode="vesicle"
    use="" if paper else text
    membrane=number(use,WORDS["membrane"],2 if re.search(r"two membranes",use,re.I) else 1)
    antibodies=number(use,WORDS["antibody"],5) if signals["antibody"] else 0
    receptors=number(use,WORDS["receptor"],4) if signals["receptor"] else 0
    if re.search(r"without antibodies|no antibodies",use,re.I):antibodies=0
    if re.search(r"without receptors|no receptors",use,re.I):receptors=0
    if mode=="vesicle" and antibodies and not paper:
        raise ValueError("Use extra in scene.json to place antibodies on a vesicle.")
    if mode!="membranes":antibodies=0
    if mode=="tissues":receptors=0
    cargo=r"(?:m?RNA)"
    rna=number(use,cargo,1) if mode=="vesicle" and re.search(cargo,text,re.I) else 0
    if re.search(r"(?:without |no )\s*"+cargo,use,re.I):rna=0
    bound=bool(re.search(r"bind(?:s|ing)?\b|bound to",use,re.I)) and not re.search(r"unbound|(?:does|do|did) not bind|not bound|without binding",use,re.I)
    return dict(mode=mode,seed=seed,membranes=membrane,antibodies=antibodies,receptors=receptors,rna=rna,
                bound=bool(bound and antibodies and receptors),strata=number(use,r"strata|cohorts?",3 if signals["validation"] else 2),
                density=324 if re.search(r"dense",use,re.I) else 235,
                antibody_color=pigment(use,WORDS["antibody"],"FBC52B"),
                receptor_color=pigment(use,WORDS["receptor"],"AC568B"),extra=[],matched_topics=signals)


def validate(plan):
    if plan["mode"] not in ("tissues","membranes","vesicle"):raise ValueError("Unknown scene family.")
    plan.setdefault("rna",0)
    for k,lo,hi in (("membranes",1,2),("antibodies",0,9),("receptors",0,10),("density",0,450),("strata",1,5),("rna",0,3)):
        if type(plan[k]) is not int or not lo<=plan[k]<=hi:
            raise ValueError(f"Check {k} in the scene plan. Supported range {lo}..{hi}")
    for key in ("antibody_color","receptor_color"):
        if not re.fullmatch("[0-9A-Fa-f]{6}",plan[key]):raise ValueError("Use six hexadecimal digits.")
    for part in plan["extra"]:
        if part['kind'] not in ('cell','antibody','protein','receptor'):raise ValueError("Unknown extra motif")
        if not 0<=part["x"]<=W or not 0<=part["y"]<=H or not 5<=part["r"]<=250:raise ValueError("Check motif coordinates")
        if not re.fullmatch("[a-fA-F0-9]{6}",part["color"]):raise ValueError("Invalid pigment")


def render(plan,folder,notes):
    validate(plan)
    artist=Painter(plan["seed"])
    getattr(artist,plan["mode"])(plan)
    for obj in plan["extra"]:
        p=(obj["x"],obj["y"])
        a,c,r=obj.get("angle",0),obj["color"],obj["r"]
        if obj["kind"]=="protein":artist.small(p,r,c,a,obj.get("name","Protein"))
        elif obj["kind"]=="antibody":artist.antibody(p,r,a,c)
        elif obj["kind"]=="cell":artist.cell(p,r,c,a)
        else:artist.receptor(p,a,False,c)
    title=plan.get("title") or "Molecular watercolour"
    art=folder/"Artwork.pptx"
    artist.sheet.write(art,title=title[:200],notes=notes)
    counts=audit(art,artist.sheet.shapes)
    visible={layer.name for layer in artist.sheet.layers}
    records=[obj for obj in artist.record if obj["name"] in visible]
    dump(folder/"objects.json",records)
    return dict(**counts,objects=len(records),top_level=len(artist.sheet.layers))


def summary_sheet(folder,plan,notes):
    """Compose an editable result figure alongside a scaled copy of the native art."""
    from pptx import Presentation
    from pptx.util import Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_AUTO_SIZE
    from pptx.oxml.ns import qn
    from pptx.oxml.xmlchemy import OxmlElement
    from zipfile import ZIP_DEFLATED
    facts=plan.get('facts')
    deck=Presentation()
    deck.slide_width,deck.slide_height=Pt(1280),Pt(800)
    slide=deck.slides.add_slide(deck.slide_layouts[6])
    slide.notes_slide.notes_text_frame.text=notes
    shapes=slide.shapes
    navy="152A34";muted="516873";teal="0B716E"
    def shape(label,x,y,w,h,colour,kind=MSO_SHAPE.RECTANGLE):
        o=shapes.add_shape(kind,Pt(x),Pt(y),Pt(w),Pt(h))
        o.name=label
        o.fill.solid()
        o.fill.fore_color.rgb=RGBColor.from_string(colour)
        o.line.fill.background()
    def text(label,value,x,y,width,height,size,col=navy,bold=False,family="Arial"):
        o=shapes.add_textbox(Pt(x),Pt(y),Pt(width),Pt(height))
        o.name=label
        tf=o.text_frame
        tf.auto_size=MSO_AUTO_SIZE.NONE
        tf.word_wrap=False
        tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
        for i,line in enumerate(value.splitlines()):
            para=tf.paragraphs[0] if i==0 else tf.add_paragraph()
            para.line_spacing=Pt(size*1.16)
            run=para.add_run()
            run.text=line
            font=run.font
            font.name=family
            font.size=Pt(size)
            font.bold=bold
            font.color.rgb=RGBColor.from_string(col)
            ea=OxmlElement("a:ea");ea.set("typeface","Arial")
            run._r.get_or_add_rPr().append(ea)
    shape("Paper",0,0,1280,800,"FAF8F0")
    x=690
    def plot_validation():
        text("Study design","EXTERNAL VALIDATION",x,65,510,30,17,teal,True)
        text("Main finding","Neither primary state\nreplicated",x,117,550,129,47,navy,True,"Georgia")
        text("Population",f'{facts["patients"]} patients across {facts["strata"]} strata',x,262,552,46,23,muted)
        shape("rule",x,318,534,1,"BBCAC5")
        text("Metric","Responder-oriented stratified AUROC",x,349,540,42,23,navy,True)
        x0=x+146
        width=324
        for j,(name,value) in enumerate(facts["scores"]):
            y=444+j*86
            text("Signature",name,x,y-14,140,35,18,navy,True)
            shape("scale",x0,y-1,width,2,"C6D5CC")
            shade=["C8523B","0B776E"][j]
            v=float(value)
            shape(name+" displacement",x0+width*min(.5,v),y-3,width*abs(.5-v),6,shade)
            shape(name+" point",x0+width*v-9,y-9,18,18,shade,MSO_SHAPE.OVAL)
            text(name+" AUROC",value,1172,y-14,83,33,20,shade,True)
        for i,t in enumerate(["0","0.5","1"]):
            text("AUROC tick",t,x0+i*width/2-(10 if i==1 else 4),571,40,23,15,muted)
        for j in range(14):
            shape("0.5 reference",x0+width/2-1,411+j*11,2,6,"8DA5A0")
    if facts:
        plot_validation()
    else:
        text("Study design","RESEARCH ILLUSTRATION",x,65,510,30,17,teal,True)
        title=plan.get("title","").strip()
        if not title or line_units(title)>195 or re.search(r"[a-zA-Z0-9_-]{34}",title):
            title="Study overview"
        for size in range(36,17,-1):
            lines=wrap_lines(title,int(815/size))
            if len(lines.splitlines())*size*1.16<=222:break
        text("Paper title",lines,x,116,548,228,size,navy,True,"Georgia")
        shape("rule",x,360,534,1,"BBCAC5")
        text("Evidence label","MANUSCRIPT EXCERPT",x,387,520,30,15,teal,True)
        for size in range(24,13,-1):
            lines=wrap_lines(plan["excerpt"],int(868/size))
            if len(lines.splitlines())*size*1.16<=182:break
        text("Verbatim excerpt",lines,x,430,540,184,size,navy)
    shape("rule",x,643,534,1,"BBCAC5")
    origin="Source   ·   Supplied manuscript" + (", abstract" if facts else "")
    text("Source",origin,x,683,560,32,17,muted)
    if facts and plan["mode"]=="tissues" and facts["strata"]==plan["strata"] and not plan.get("brief"):
        art_note="The illustration represents strata. Cell counts are schematic."
    else:
        art_note="Conceptual illustration. Colours and counts are schematic."
    text("Art disclaimer",art_note,x,722,563,30,16,muted)
    blank=BytesIO()
    deck.save(blank)
    # Separate ID space keeps all original drawing groups intact and selectable.
    with ZipFile(folder/"Artwork.pptx") as z:
        original=z.read("ppt/slides/slide1.xml").split(b"<p:grpSpPr/>",1)[1].split(b"</p:spTree>",1)[0]
    scale=Pt(800)/(H*6520)
    def adapt(m):
        tag,a,b=m[1],int(m[2]),int(m[3])
        if tag in ("off","chOff"):
            return f'<a:{tag} x="{round(a*scale)}" y="{round(b*scale)}"/>'
        return f'<a:{tag} cx="{max(1,round(a*scale))}" cy="{max(1,round(b*scale))}"/>'
    marks=original.decode()
    marks=re.sub(r'<p:cNvPr id="(\d+)"',lambda m:f'<p:cNvPr id="{int(m[1])+5000}"',marks)
    marks=re.sub(r'<a:(off|chOff|ext|chExt) c?x="(-?\d+)" c?y="(-?\d+)"/>',adapt,marks)
    marks=re.sub(r'<a:ln w="(\d+)"',lambda m:'<a:ln w="'+str(max(1,round(int(m[1])*scale)))+'"',marks)
    with ZipFile(blank) as z,ZipFile(folder/"Research.pptx","x",ZIP_DEFLATED) as o:
        for k in z.namelist():
            buf=z.read(k)
            if k=="ppt/slides/slide1.xml":buf=buf.replace(b'</p:spTree>',marks.encode()+b'</p:spTree>')
            o.writestr(k,buf)


def office(folder,name,dimensions):
    import win32com.client as win
    app=win.Dispatch("PowerPoint.Application")
    doc=app.Presentations.Open(str(folder/(name+".pptx")),ReadOnly=True,WithWindow=False)
    try:
        slide=doc.Slides(1)
        slide.Export(str(folder/(name+".png")),"PNG",*dimensions)
        return int(slide.Shapes.Count)
    finally:doc.Close()


def make(out,*,idea=None,paper=None,scene=None,seed=None,brief=None,verify_ppt=False,live=False):
    folder=Path(out).resolve()
    if sum(v is not None for v in [idea,paper,scene])!=1:raise ValueError("Choose one input.")
    if brief and paper is None:raise ValueError("--brief requires a paper.")
    if scene is not None:
        plan=json.loads(Path(scene).read_text(encoding="utf-8-sig"))
    elif paper is not None:
        paper=Path(paper)
        title,abstract=read_paper(paper)
        plan=plan_from_text(brief) if brief else plan_from_text(title+"\n"+abstract,paper=True)
        facts=research_facts(abstract)
        plan.update(title=title,facts=facts,source=paper.name,source_hash=sha256(paper.read_bytes()).hexdigest(),
                    basis="The illustration is conceptual. Icons and colours do not encode counts or biological phenotypes.")
        if brief:plan["brief"]=brief
        if facts and not brief and facts["strata"]<=5:plan["strata"]=facts["strata"]
        if not facts:plan["excerpt"]=paper_excerpt(abstract)
    else:
        plan=plan_from_text(idea)
        plan.update(idea=idea,basis="Original conceptual drawing based on the supplied idea. Binding and relative abundance are schematic.")
    if seed is not None:plan["seed"]=seed
    validate(plan)
    folder.mkdir(parents=True,exist_ok=False)
    dump(folder/"scene.json",plan)
    notes=plan.get("title",plan.get("idea",""))+"\n"+plan.get("basis","")
    if plan.get("brief"):notes+="\nArt direction only: "+plan["brief"]
    if plan.get("excerpt"):notes+="\nManuscript excerpt: "+plan["excerpt"]
    show_paper=bool(plan.get("facts") or plan.get("excerpt"))
    if plan.get("facts"):
        notes+="\n"+"\n".join(plan["facts"]["evidence"])
    summary=render(plan,folder,notes)
    if show_paper:
        summary_sheet(folder,plan,notes)
    if verify_ppt:
        count=office(folder,"Artwork",(W,H))
        if count!=summary["top_level"]:raise RuntimeError("Unexpected PowerPoint group count")
        summary["native_render"]=True
        if show_paper:
            summary["research_objects"]=office(folder,"Research",(1536,960))
    dump(folder/"report.json",summary)
    if live:
        import win32com.client as win
        win.Dispatch("PowerPoint.Application").Presentations.Open(str(folder/("Research.pptx" if show_paper else "Artwork.pptx")))
    return summary

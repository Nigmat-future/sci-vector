"""Synthetic fixture with known geometry and text, without experimental data."""
from pathlib import Path
import json, sys, math
import resvg_py

def example(dest):
    dest.mkdir(parents=True,exist_ok=True)
    svg=['''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="500">
    <defs><linearGradient id="wash" x1="0" x2="1" y1="0" y2="0">
    <stop offset="0" stop-color="#EBFBF5"/><stop offset="1" stop-color="#88D9C7"/>
    </linearGradient></defs>
    <rect width="1200" height="500" fill="white"/>
    <g fill="#163950" font-family="Arial">
    <text x="55" y="71" font-size="36" font-weight="bold">Vesicle uptake</text>
    <path d="M55 99H1145" stroke="#BFCDD4" stroke-width="2"/>
    <text x="129" y="450" font-size="27">Free vesicle</text>
    <text x="536" y="450" font-size="27">Binding</text>
    <text x="897" y="450" font-size="27">Internalization</text></g>
    <g fill="#34648B"><path d="M342 257H417V244L443 261L417 278V265H342Z"/>
    <path d="M757 257H832V244L858 261L832 278V265H757Z"/></g>
    <g stroke="#207F7F" stroke-width="5">
    <circle cx="600" cy="291" r="92" fill="#B9EAE2"/>
    <circle cx="984" cy="264" r="116" fill="url(#wash)"/></g>
    <g fill="#6BB5B5" stroke="#207F7F" stroke-width="4">
    <ellipse cx="610" cy="314" rx="40" ry="32"/><ellipse cx="1009" cy="299" rx="45" ry="38"/></g>''']
    for x,y,rad in [(201,259,77),(550,198,42),(946,222,32)]:
        svg.append(f'<circle cx="{x}" cy="{y}" r="{rad}" stroke="#B94E39" fill="#FFE8CD" stroke-width="4"/>')
        for j in range(10):
            px=x+math.cos(math.pi*j/5)*rad*.72
            py=y+math.sin(math.pi*j/5)*rad*.72
            svg.append(f'<circle cx="{px}" cy="{py}" r="{rad*.09}" fill="#E98252"/>')
        svg.append(f'<circle cx="{x}" cy="{y}" r="{rad*.30}" fill="#DA6742"/>')
    svg.append("</svg>")
    (dest/"source.png").write_bytes(resvg_py.svg_to_bytes(svg_string="".join(svg)))
    layout={"regions":[{"name":name,"box":b} for name,b in [
        ("Vesicle",[110,166,294,350]),("Bound vesicle",[495,145,716,396]),
        ("Uptake",[864,133,1115,390])]]}
    (dest/"regions.json").write_text(json.dumps(layout,indent=2),encoding="utf8")

if __name__=="__main__":
    example(Path(sys.argv[1]))

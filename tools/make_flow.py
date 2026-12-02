"""README "How we searched" diagram as static SVGs (no mermaid controls): assets/flow_light.svg + assets/flow_dark.svg.
Two rows (zig-zag), big type, poster palette; README picks the theme with <picture> + prefers-color-scheme.
  python tools/make_flow.py"""
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STEPS = [("1v1 TABLES", "every set vs every Cynthia mon"), ("CP-SAT", "optimizer builds a 90.6% core"),
         ("MAP-ELITES + RACING", "many styles, cut the losers"), ("ML SURROGATE", "LightGBM pre-screens mutations"),
         ("FILLER RACES", "3,000 cheap-mon trios"), ("HOLDOUT", "fresh seeds, original sim"),
         ("POLICY TUNING", "optional backup, P 85%")]
THEMES = {
    "light": dict(bg="#F6EEE3", card="#FFFFFF", ink="#1A1416", sub="#5A4A50", accent="#F08FA8", arrow="#3A2540", gold="#D8B46A"),
    "dark": dict(bg="#0D1117", card="#1C1520", ink="#F6EEE3", sub="#D8C8CE", accent="#F08FA8", arrow="#F6C1CE", gold="#D8B46A"),
}
W, BW, BH, STEP, PAD, TOP = 640, 560, 92, 122, 40, 110
FONT = "DejaVu Sans, Arial, Helvetica, sans-serif"


def svg(t):
    """Single vertical column: readable on phones (img width ~ screen width) and desktop (img width 520)."""
    H = TOP + len(STEPS) * STEP - (STEP - BH) + 36
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" '
           f'aria-label="How we searched: ' + " then ".join(s for s, _ in STEPS) + '">',
           f'<rect x="3" y="3" width="{W-6}" height="{H-6}" rx="8" fill="{t["bg"]}" stroke="{t["ink"]}" stroke-width="5"/>',
           f'<circle cx="{W-52}" cy="58" r="24" fill="{t["accent"]}"/>',
           f'<text x="{PAD}" y="76" font-family="Impact, Anton, \'Arial Narrow Bold\', {FONT}" font-size="42" font-weight="bold" '
           f'fill="{t["ink"]}" letter-spacing="1">HOW WE SEARCHED</text>',
           f'<defs><marker id="a" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="4" markerHeight="4" orient="auto">'
           f'<path d="M0,0 L10,5 L0,10 z" fill="{t["arrow"]}"/></marker></defs>']
    for i, (title, sub) in enumerate(STEPS):
        x, y = PAD, TOP + i * STEP
        hi = i == len(STEPS) - 2
        out.append(f'<rect x="{x}" y="{y}" width="{BW}" height="{BH}" rx="12" fill="{t["card"]}" '
                   f'stroke="{t["gold"] if hi else t["ink"]}" stroke-width="{6 if hi else 4}"/>')
        out.append(f'<circle cx="{x+46}" cy="{y+BH/2}" r="28" fill="{t["accent"]}"/>'
                   f'<text x="{x+46}" y="{y+BH/2+11}" text-anchor="middle" font-family="{FONT}" font-weight="bold" '
                   f'font-size="30" fill="#1A1416">{i+1}</text>')
        out.append(f'<text x="{x+96}" y="{y+42}" font-family="{FONT}" font-weight="bold" font-size="32" fill="{t["ink"]}">{title}</text>')
        out.append(f'<text x="{x+96}" y="{y+76}" font-family="{FONT}" font-size="23" fill="{t["sub"]}">{sub}</text>')
        if i < len(STEPS) - 1:
            out.append(f'<line x1="{x+46}" y1="{y+BH+2}" x2="{x+46}" y2="{y+STEP-6}" stroke="{t["arrow"]}" stroke-width="7" marker-end="url(#a)"/>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    for name, t in THEMES.items():
        (REPO / "assets" / f"flow_{name}.svg").write_text(svg(t))
    print("flow -> assets/flow_light.svg, assets/flow_dark.svg")

"""Reconstrói o símbolo e o logotipo da EquAItor em SVG a partir dos PNGs do designer (2026-12-13).

Provisório até o designer mandar os vetores originais (spec 040). Medidas em px do PNG de 1081 px:
símbolo = anel (raio externo 152, interno 120,5, cortado 23 px acima e abaixo do centro) + lente
(dois arcos de círculo, 646 px de comprimento e 28 px no meio); logotipo = Axiforma Medium com cada
letra encaixada na caixa medida no PNG (o designer esticou a fonte ~26% na horizontal).

Uso: uv run --with fonttools --with brotli python -I gerar.py ../fontes/axiforma-medium.woff2 <pasta>
"""
import math, sys
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen
fonte, saida = sys.argv[1], sys.argv[2]
n=lambda v: (f"{v:.2f}".rstrip("0").rstrip(".")) or "0"
ROXO, CIANO = "#7C3AED", "#00DAFF"

# --- símbolo (medidas em px do PNG 1081, origem no canto da caixa do símbolo) ---
OX, OY = 217, 388.5
cx, cy = 540 - OX + 0.5, 540.5 - OY      # 323.5, 152
R, r, CORTE, METADE, FLECHA = 152, 120.5, 23, 323, 14
RL = (METADE**2 + FLECHA**2) / (2 * FLECHA)
def anel(sinal):
    yo = cy + sinal * CORTE
    xo, xi = math.sqrt(R*R - CORTE*CORTE), math.sqrt(r*r - CORTE*CORTE)
    sw = 1 if sinal < 0 else 0
    return (f"M{n(cx-xo)} {n(yo)}A{R} {R} 0 0 {sw} {n(cx+xo)} {n(yo)}"
            f"L{n(cx+xi)} {n(yo)}A{r} {r} 0 0 {1-sw} {n(cx-xi)} {n(yo)}Z")
lente = (f"M{n(cx-METADE)} {n(cy)}A{n(RL)} {n(RL)} 0 0 1 {n(cx+METADE)} {n(cy)}"
         f"A{n(RL)} {n(RL)} 0 0 1 {n(cx-METADE)} {n(cy)}Z")
W, H = 2*METADE + 1, 2*R
sim = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n(W)} {H}" role="img" aria-label="EquAItor">
  <defs>
    <linearGradient id="eixo" gradientUnits="userSpaceOnUse" x1="{n(430.8-OX)}" y1="{n(489.4-OY)}" x2="{n(744.9-OX)}" y2="{n(636.4-OY)}">
      <stop offset="0" stop-color="{ROXO}"/><stop offset="1" stop-color="{CIANO}"/>
    </linearGradient>
  </defs>
  <g fill="url(#eixo)">
    <path d="{anel(-1)}"/>
    <path d="{anel(1)}"/>
    <path d="{lente}"/>
  </g>
</svg>
'''
open(f"{saida}/simbolo.svg","w").write(sim)

# --- logotipo: Axiforma Medium, cada letra encaixada na caixa medida no PNG ---
f=TTFont(fonte); gs=f.getGlyphSet(); cmap=f.getBestCmap()
LX, LY, BASE = 209, 461, 555.5
CAIXA={"E":(209,289),"q":(297,385),"u":(398,472),"A":(480,583),"I":(592,609),"t":(623,688),"o":(692,782),"r":(793,843)}
s=93/739
def letra(ch, x0, x1, sy=s, base=BASE):
    g=gs[cmap[ord(ch)]]; bp=BoundsPen(gs); g.draw(bp); gx0,_,gx1,_=bp.bounds
    sx=(x1-x0+1)/(gx1-gx0)
    pen=SVGPathPen(gs, ntos=n)
    g.draw(TransformPen(pen,(sx,0,0,-sy,x0-gx0*sx-LX,base-LY)))
    return pen.getCommands()
equ="".join(letra(c,*CAIXA[c]) for c in "Equ")
ai="".join(letra(c,*CAIXA[c]) for c in "AI")
tor="".join(letra(c,*CAIXA[c]) for c in "tor")
# ® encaixado em 846..870 x 531..555
g=gs[cmap[0xAE]]; bp=BoundsPen(gs); g.draw(bp); gx0,gy0,gx1,gy1=bp.bounds
k=25/(gy1-gy0)
pen=SVGPathPen(gs, ntos=n); g.draw(TransformPen(pen,(k,0,0,-k,846-gx0*k-LX,555.5+gy0*k-LY)))
reg=pen.getCommands()
def logo(com_reg):
    W = (870 if com_reg else 843) - LX + 1
    extra = f'\n    <path d="{reg}"/>' if com_reg else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} 123" role="img" aria-label="EquAItor">
  <defs>
    <linearGradient id="eixo-ai" gradientUnits="userSpaceOnUse" x1="{n(511.3-LX)}" y1="{n(549.3-LY)}" x2="{n(611.7-LX)}" y2="{n(426.3-LY)}">
      <stop offset="0" stop-color="{ROXO}"/><stop offset="1" stop-color="{CIANO}"/>
    </linearGradient>
  </defs>
  <g fill="currentColor">
    <path d="{equ}"/>
    <path d="{tor}"/>{extra}
  </g>
  <path fill="url(#eixo-ai)" d="{ai}"/>
</svg>
'''
open(f"{saida}/logotipo.svg","w").write(logo(False))
open(f"{saida}/logotipo-registro.svg","w").write(logo(True))

"""Build the contours of the leaded glass, with an independent compact drawing."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from shapely import Polygon, Point, box, union_all, affinity, get_parts
from fontTools.pens.basePen import BasePen
from fontTools.svgLib.path import parse_path

from styles_advanced import voronoi


def disk(x,y,r):
    return Point(x,y).buffer(r,quad_segs=32)
def bezier(a,b,c,d,steps=24):
    return [tuple(round((1-u)**3*A+3*u*(1-u)**2*B+3*u*u*(1-u)*C+u**3*D,6)
                  for A,B,C,D in zip(a,b,c,d)) for u in (j/steps for j in range(steps+1))]
def smooth(g,dist):
    if dist<=0:return g
    return g.buffer(-dist,quad_segs=5).buffer(dist,quad_segs=5)

class Pen(BasePen):
    def __init__(self):
        super().__init__(None)
        self.loops=[]
    def _moveTo(self,p):self.loops.append([p])
    def _lineTo(self,p):self.loops[-1].append(p)
    def _curveToOne(self,a,b,c):self.loops[-1].extend(bezier(self.loops[-1][-1],a,b,c,16)[1:])
    def geometry(self):
        shape=Polygon()
        for loop in self.loops:
            if len(loop)>2:
                p=Polygon(loop).buffer(0)
                shape=shape.symmetric_difference(p)
        return shape

def svg_geometry(node):
    tag=node.tag.rsplit('}',1)[-1]
    get=lambda k:float(node.get(k,0))
    if tag=='path':
        pen=Pen()
        parse_path(node.get('d'),pen)
        g=pen.geometry()
    elif tag=='rect':
        x,y,w,h,r=map(get,['x','y','width','height','rx'])
        r = min(r, w/2, h/2)
        if r and (w == 2*r or h == 2*r):
            from shapely import LineString
            g = LineString([(x+r, y+r), (x+w-r, y+h-r)]).buffer(r, quad_segs=12)
        else:
            g = smooth(box(x, y, x+w, y+h), r)
    elif tag in ('ellipse','circle'):
        x,y=get('cx'),get('cy')
        rx,ry=(get('r'),get('r')) if tag=='circle' else (get('rx'),get('ry'))
        g=affinity.scale(disk(x,y,1),rx,ry,origin=(x,y))
    elif tag in ('polygon', 'polyline'):
        coords = list(map(float, re.split(r"[,\s]+", node.attrib['points'].strip())))
        g = Polygon(list(zip(coords[::2], coords[1::2]))).buffer(0)
    elif tag in ('svg','g'):
        g=union_all([svg_geometry(c) for c in node])
    elif tag in ('title','desc','metadata'):
        return Polygon()
    else: raise ValueError(tag)
    for op,params in reversed(re.findall(r'([a-z]+)\(([^)]*)\)',node.get('transform',''))):
        values=list(map(float,params.replace(',',' ').split()))
        if op=='rotate':g=affinity.rotate(g,values[0],origin=tuple(values[1:]) or (0,0))
        elif op=='scale':g=affinity.scale(g,values[0],values[-1],origin=(0,0))
        elif op=='translate':g=affinity.translate(g,*values)
        elif op == 'matrix':
            a,b,c,d,e,f = values
            g = affinity.affine_transform(g, [a,c,b,d,e,f])
        else: raise ValueError(op)
    return g



def artwork(parts, logo=False):
    """Treat both logo holes and the details of a project emblem as negative space."""
    layers = {}
    for key, src in parts.items():
        svg = ET.fromstring(Path(src).read_text(encoding="utf-8-sig"))
        if not logo and len(svg) == 1 and svg[0].get('id') == key:
            svg = svg[0]
        layers[key] = svg_geometry(svg)
    g = layers['shape'] if logo else layers['shape'].difference(layers.get('details', Polygon()))
    if g.is_empty or not g.area:
        raise ValueError("The SVG has no filled silhouette")
    return g


WIDTHS = {"Music": 64, "GitHub": 63, "Games": 70, "Docker": 69, "Downloads": 60, "Settings": 62}


def glyph(name, g, compact, gamepad):
    x, y, X, Y = g.bounds
    # Broader silhouettes benefit from an optical increase in width.
    aspect = max(X-x, Y-y) / min(X-x, Y-y)
    width = WIDTHS.get(name, min(72, 62 + 12 * (aspect - 1)))
    if compact:
        width = width * 1.065 + 1
    scale = width / max(X-x, Y-y)
    g = affinity.scale(affinity.translate(g, -(x+X)*.5, -(y+Y)*.5), scale, -scale, origin=(0, 0))
    if compact and gamepad:
        g = union_all([Polygon(p.exterior) for p in get_parts(g) if p.geom_type == "Polygon"])
        g = g.difference(union_all([box(-25, 1, -11, 6), box(-20.5, -3, -15.5, 11), disk(18, 4, 5)]))
    if compact and name == "Music":
        g = g.buffer(.56)
    if name not in WIDTHS and compact and g.area < 1250:
        g = g.buffer(.35)
    radius = (.31 if name == "Docker" else .68) if name in WIDTHS else .32
    return smooth(g, radius).simplify(.035, preserve_topology=True)


def pieces(name, artwork, colors, compact, gamepad=False, joints=1.0):
    """Work in a 100-unit square, then convert closed rings to Blender units."""
    seed = sum(ord(c)*(1+k) for k, c in enumerate(name))
    gap = (2.25 if compact else 2.04) * joints
    inner = box(-25, -25, 25, 25).buffer(22.15 if compact else 21.85, quad_segs=32)
    mark = glyph(name, artwork, compact, gamepad)
    border = (2.18 if compact else .87) if name == "Docker" else (2.72 if compact else 1.4)
    zone = inner.difference(mark.buffer(border * joints))
    chunks = []

    def coords(ring):
        return [[round(x*.02, 6), round(y*.02, 6)] for x, y in list(ring.coords)[:-1]]

    def save(obj, tone, kind):
        for p in get_parts(obj):
            if p.geom_type != "Polygon" or p.area < (.43 if kind == "amber" else 1.1):
                continue
            if p.is_valid:
                loops = [coords(p.exterior)] + [coords(t) for t in p.interiors]
                chunks.append(dict(loops=loops, color=tone, kind=kind))

    def pane(raw, tone):
        g = raw.buffer(-gap*.5, quad_segs=6)
        save(smooth(g, .51).simplify(.04, preserve_topology=True), colors[tone], 'glass')

    for k, poly in enumerate(voronoi(seed, 9 if compact else 14)):
        raw = Polygon([((x-.5)*100, (.5-y)*100) for x, y in poly])
        tone = [3, 1, 4, 6, 2, 5, 0, 3, 4, 1, 3, 2, 5, 1][k]
        if name == 'Music':
            tone = {3: 6, 6: 1, 10: 7}.get(k, tone)
        pane(zone.intersection(raw), tone)
        zone = zone.difference(raw)
    if not zone.is_empty:
        pane(zone, 0)
    save(mark, 'FFF0BB', 'amber')
    if not any(p['kind'] == 'amber' for p in chunks):
        raise ValueError(f"{name}: no usable amber silhouette after cutting the glass")
    return chunks

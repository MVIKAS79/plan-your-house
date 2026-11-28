#!/usr/bin/env python3
"""Draws plan.json as a builder-website floor plan (plan_paper.png), a blueprint variant
(plan_blueprint.png) and a 4800 px ground texture for the 3D scene (tex/plan_paper_4800.png).
Run with the scratch venv python (needs Pillow + numpy)."""
import json, math, os, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
plan = json.load(open(os.path.join(ROOT, "plan.json")))
SS = 4                                 # supersample factor relative to the 2400 px sheet
sh = plan["sheet"]; PXM = sh["px_per_m"] * SS
W, H = sh["width_px"] * SS, sh["height_px"] * SS
OX, OY = sh["origin_px"][0] * SS, sh["origin_px"][1] * SS

AV = "/System/Library/Fonts/Avenir Next.ttc"; BK = "/System/Library/Fonts/Supplemental/Baskerville.ttc"
def font(size, idx=7, path=AV): return ImageFont.truetype(path, int(round(size * SS)), index=idx)

PALS = {
    "paper": dict(bg=(250, 247, 240), ink=(38, 36, 34), mid=(120, 114, 104), light=(176, 169, 157), faint=(226, 220, 208), text=(38, 36, 34), sub=(110, 104, 95)),
    "blue": dict(bg=(24, 66, 128), ink=(244, 248, 255), mid=(196, 214, 240), light=(150, 180, 224), faint=(58, 100, 162), text=(244, 248, 255), sub=(190, 210, 238)),
}

def P(x, y): return (OX + x * PXM, OY - y * PXM)

def draw(pal_name, walls_only=False):
    pal = PALS[pal_name]
    im = Image.new("RGB", (W, H), pal["bg"]); d = ImageDraw.Draw(im)
    lw = lambda w: max(1, int(round(w * SS)))

    def line(a, b, col, w=1.2): d.line([P(*a), P(*b)], fill=col, width=lw(w))
    def dashed(a, b, col, w=1.2, dash=0.22, gap=0.14):
        L = math.dist(a, b); n = max(1, int(L / (dash + gap)))
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        s = 0
        while s < L:
            e = min(L, s + dash)
            line((a[0] + ux * s, a[1] + uy * s), (a[0] + ux * e, a[1] + uy * e), col, w); s += dash + gap
    def rect(r, outline=None, fill=None, w=1.2, dash=False):
        x0, y0, x1, y1 = r
        if fill is not None: d.rectangle([P(x0, y1), P(x1, y0)], fill=fill)
        if outline is not None:
            pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
            for i in range(4): (dashed if dash else line)(pts[i], pts[i + 1], outline, w)
    def circle(c, r, outline=None, fill=None, w=1.2):
        x, y = P(*c); rr = r * PXM
        d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=outline, fill=fill, width=lw(w))
    def text(xy_px, s, f, col, anchor="mm", track=0.0):
        if track == 0: d.text(xy_px, s, font=f, fill=col, anchor=anchor); return
        widths = [d.textlength(ch, font=f) for ch in s]; tr = track * f.size
        total = sum(widths) + tr * (len(s) - 1)
        x = xy_px[0] - (total / 2 if anchor[0] == "m" else (total if anchor[0] == "r" else 0))
        for ch, wd in zip(s, widths):
            d.text((x, xy_px[1]), ch, font=f, fill=col, anchor="l" + anchor[1]); x += wd + tr

    wallmap = {w["id"]: w for w in plan["walls"]}
    def wall_rect(w):
        (x0, y0), (x1, y1) = w["start"], w["end"]; t = w["thickness"] / 2
        if abs(y0 - y1) < 1e-9: return [min(x0, x1) - w["ext_start"], y0 - t, max(x0, x1) + w["ext_end"], y0 + t]
        return [x0 - t, min(y0, y1) - w["ext_start"], x0 + t, max(y0, y1) + w["ext_end"]]
    def op_rect(o, grow=0.0):
        w = wallmap[o["wall"]]; t = w["thickness"] / 2 + grow
        if abs(w["start"][1] - w["end"][1]) < 1e-9: return [o["lo"], w["start"][1] - t, o["hi"], w["start"][1] + t], True
        return [w["start"][0] - t, o["lo"], w["start"][0] + t, o["hi"]], False

    if not walls_only:
        site = plan["site"]
        # --- yard / patio / pool (site context, light)
        lx0, ly0, lx1, ly1 = site["lawn"]
        dashed((lx0, ly1), (lx0, ly0), pal["light"], 1.0); dashed((lx0, ly0), (lx1, ly0), pal["light"], 1.0); dashed((lx1, ly0), (lx1, ly1), pal["light"], 1.0)
        px0, py0, px1, py1 = site["patio"]
        x = px0
        while x <= px1 + 1e-6: line((x, py0), (x, py1), pal["faint"], 0.8); x += 1.0
        y = py0
        while y < py1 - 0.2: line((px0, y), (px1, y), pal["faint"], 0.8); y += 0.85
        rect(site["patio"], outline=pal["mid"], w=1.2)
        for (cx, cy) in site["patio_posts"]: rect([cx - 0.07, cy - 0.07, cx + 0.07, cy + 0.07], fill=pal["ink"])
        qx0, qy0, qx1, qy1 = site["pool"]
        rect([qx0 - 0.3, qy0 - 0.3, qx1 + 0.3, qy1 + 0.3], outline=pal["mid"], w=1.0)
        rect(site["pool"], outline=pal["mid"], w=1.6)
        for i in range(1, 9):   # water ripples
            yy = qy0 + (qy1 - qy0) * i / 9
            for k in range(12):
                xa = qx0 + 0.25 + (qx1 - qx0 - 0.5) * k / 12 + (0.2 if i % 2 else 0)
                line((xa, yy), (xa + 0.22, yy), pal["faint"], 0.9)
        rx0, ry0, rx1, ry1 = site["roof"]
        for a, b in (((rx0, ry0), (rx1, ry0)), ((rx1, ry0), (rx1, ry1)), ((rx1, ry1), (rx0, ry1)), ((rx0, ry1), (rx0, ry0))):
            dashed(a, b, pal["light"], 0.9, 0.3, 0.16)
        # porch slab
        rect([6.48, 15.3, 8.72, 16.4], outline=pal["light"], w=0.9)
        line((6.48, 16.4), (8.72, 16.4), pal["mid"], 1.0)
        # --- fixtures
        fc = pal["mid"]; fw = 1.05
        for f in plan["fixtures"]:
            det = f.get("detail", "")
            if f["type"] == "circle":
                if det == "plant":
                    c, r = f["c"], f["r"]
                    circle(c, r * 0.55, outline=fc, w=0.9)
                    for k in range(9):
                        a = k * 2 * math.pi / 9 + 0.3
                        line((c[0] + math.cos(a) * r * 0.3, c[1] + math.sin(a) * r * 0.3), (c[0] + math.cos(a) * r * 1.25, c[1] + math.sin(a) * r * 1.25), fc, 0.9)
                else: circle(f["c"], f["r"], outline=fc, w=fw)
                continue
            x0, y0, x1, y1 = f["rect"]
            if det == "rug": rect(f["rect"], outline=pal["light"], w=0.8, dash=True); continue
            rect(f["rect"], outline=fc, w=fw)
            fx, fy = f.get("facing", [0, 0])
            if det == "hob":
                for cx_, cy_ in ((0.3, 0.27), (0.7, 0.27), (0.3, 0.73), (0.7, 0.73)):
                    circle((x0 + (x1 - x0) * cx_, y0 + (y1 - y0) * cy_), 0.085, outline=fc, w=0.9)
            elif det == "sink":
                rect([x0 + 0.05, y0 + 0.05, x1 - 0.05, y1 - 0.05], outline=fc, w=0.9); circle(((x0 + x1) / 2, (y0 + y1) / 2), 0.03, outline=fc, w=0.9)
            elif det in ("sofa", "armchair", "chair"):
                b = 0.2 if det != "chair" else 0.08
                if abs(fx) > abs(fy):
                    xb = x1 - b if fx < 0 else x0 + b; line((xb, y0), (xb, y1), fc, 0.9)
                    if det != "chair": line((x0 if fx > 0 else x1, y0 + b), (xb, y0 + b), fc, 0.9); line((x0 if fx > 0 else x1, y1 - b), (xb, y1 - b), fc, 0.9)
                else:
                    yb = y1 - b if fy < 0 else y0 + b; line((x0, yb), (x1, yb), fc, 0.9)
                    if det != "chair":
                        ye = y0 if fy < 0 else y1
                        line((x0 + b, ye), (x0 + b, yb), fc, 0.9); line((x1 - b, ye), (x1 - b, yb), fc, 0.9)
                        if det == "sofa":
                            for k in (1, 2): xx = x0 + b + (x1 - x0 - 2 * b) * k / 3; line((xx, ye), (xx, yb), fc, 0.8)
            elif det == "lounger": line((x0, y1 - 0.55), (x1, y1 - 0.55), fc, 0.9)
            elif det == "bed":
                if fx > 0: line((x0 + 0.55, y0), (x0 + 0.55, y1), fc, 0.9); rect([x0 + 0.1, y0 + 0.12, x0 + 0.45, (y0 + y1) / 2 - 0.06], outline=fc, w=0.8); rect([x0 + 0.1, (y0 + y1) / 2 + 0.06, x0 + 0.45, y1 - 0.12], outline=fc, w=0.8)
                else: line((x1 - 0.55, y0), (x1 - 0.55, y1), fc, 0.9); rect([x1 - 0.45, y0 + 0.12, x1 - 0.1, (y0 + y1) / 2 - 0.06], outline=fc, w=0.8); rect([x1 - 0.45, (y0 + y1) / 2 + 0.06, x1 - 0.1, y1 - 0.12], outline=fc, w=0.8)
            elif det == "tub":
                X0, Y0 = P(x0 + 0.08, y1 - 0.08); X1, Y1 = P(x1 - 0.08, y0 + 0.08)
                d.rounded_rectangle([X0, Y0, X1, Y1], radius=0.22 * PXM, outline=fc, width=lw(0.9))
            elif det in ("vanity", "vanity2"):
                n = 2 if det == "vanity2" else 1
                for k in range(n):
                    cy_ = y0 + (y1 - y0) * (k + 0.5) / n; cx_ = (x0 + x1) / 2
                    X, Y = P(cx_, cy_); d.ellipse([X - 0.16 * PXM, Y - 0.22 * PXM, X + 0.16 * PXM, Y + 0.22 * PXM], outline=fc, width=lw(0.9))
            elif det in ("wc", "wc_e"):
                d.rectangle([P(x0, y1), P(x1, y0)], fill=pal["bg"])
                if det == "wc":
                    rect([x0, y1 - 0.2, x1, y1], outline=fc, w=fw); X, Y = P((x0 + x1) / 2, y0 + 0.25)
                    d.ellipse([X - 0.19 * PXM, Y - 0.26 * PXM, X + 0.19 * PXM, Y + 0.26 * PXM], outline=fc, width=lw(fw))
                else:
                    rect([x0, y0, x0 + 0.2, y1], outline=fc, w=fw); X, Y = P(x0 + 0.44, (y0 + y1) / 2)
                    d.ellipse([X - 0.26 * PXM, Y - 0.19 * PXM, X + 0.26 * PXM, Y + 0.19 * PXM], outline=fc, width=lw(fw))
            elif det == "wd":
                xm = (x0 + x1) / 2; line((xm, y0), (xm, y1), fc, 0.9)
                circle(((x0 + xm) / 2, (y0 + y1) / 2), 0.2, outline=fc, w=0.9); circle(((x1 + xm) / 2, (y0 + y1) / 2), 0.2, outline=fc, w=0.9)
            elif det == "shelf":
                if (x1 - x0) < (y1 - y0): dashed(((x0 + x1) / 2, y0 + 0.05), ((x0 + x1) / 2, y1 - 0.05), fc, 0.8, 0.12, 0.1)
                else: dashed((x0 + 0.05, (y0 + y1) / 2), (x1 - 0.05, (y0 + y1) / 2), fc, 0.8, 0.12, 0.1)
        # garage: car outlines (dashed) and slab line
        for cx_ in (1.75, 4.65):
            X0, Y0 = P(cx_ - 0.92, 15.6); X1, Y1 = P(cx_ + 0.92, 10.9)
            d.rounded_rectangle([X0, Y0, X1, Y1], radius=0.35 * PXM, outline=pal["faint"], width=lw(1.0))

    # --- wall poché
    for w in plan["walls"]:
        x0, y0, x1, y1 = wall_rect(w); d.rectangle([P(x0, y1), P(x1, y0)], fill=pal["ink"])
    for o in plan["openings"]:
        (x0, y0, x1, y1), horiz = op_rect(o, 0.004)
        d.rectangle([P(x0, y1), P(x1, y0)], fill=pal["bg"])
    if walls_only: return im
    # --- opening symbols
    for o in plan["openings"]:
        (x0, y0, x1, y1), horiz = op_rect(o); w = wallmap[o["wall"]]; t = w["thickness"] / 2
        cxy = w["start"][1] if horiz else w["start"][0]
        ink = pal["ink"]
        if o["type"] == "window":
            rect([x0, y0, x1, y1], outline=ink, w=1.0)
            if horiz: line((x0, cxy), (x1, cxy), ink, 1.0)
            else: line((cxy, y0), (cxy, y1), ink, 1.0)
        elif o["type"] == "slider":
            line((x0, y0), (x1, y0), pal["mid"], 0.8); line((x0, y1), (x1, y1), pal["mid"], 0.8)
            pw = (x1 - x0) / 4
            for (a, b, off) in ((x0, x0 + pw, 0.045), (x0 + 0.06, x0 + pw + 0.06, -0.02), (x1 - pw, x1, 0.045), (x1 - pw - 0.06, x1 - 0.06, -0.02)):
                line((a, cxy + off), (b, cxy + off), ink, 1.7)
        elif o["type"] == "garage_door":
            dashed((x0, cxy), (x1, cxy), ink, 1.2, 0.3, 0.15); line((x0, y0), (x1, y0), pal["mid"], 0.8)
        elif o["type"] == "opening":
            if horiz: dashed((x0, y0), (x1, y0), pal["mid"], 0.8); dashed((x0, y1), (x1, y1), pal["mid"], 0.8)
            else: dashed((x0, y0), (x0, y1), pal["mid"], 0.8); dashed((x1, y0), (x1, y1), pal["mid"], 0.8)
        elif o["type"] == "door":
            wd = o["width"]; s = o["swing"]
            hpos = o["lo"] if o["hinge"] == "lo" else o["hi"]; opos = o["hi"] if o["hinge"] == "lo" else o["lo"]
            if horiz:
                hinge = (hpos, cxy + s * t); tip = (hpos, cxy + s * (t + wd)); other = (opos, cxy + s * t)
            else:
                hinge = (cxy + s * t, hpos); tip = (cxy + s * (t + wd), hpos); other = (cxy + s * t, opos)
            line(hinge, tip, ink, 1.6)
            a0 = math.degrees(math.atan2(tip[1] - hinge[1], tip[0] - hinge[0])); a1 = math.degrees(math.atan2(other[1] - hinge[1], other[0] - hinge[0]))
            p0, p1 = -a0 % 360, -a1 % 360
            if (p1 - p0) % 360 > 180: p0, p1 = p1, p0
            X, Y = P(*hinge); r = wd * PXM
            d.arc([X - r, Y - r, X + r, Y + r], p0, p1, fill=pal["mid"], width=lw(0.9))
            # threshold lines
            if horiz: line((x0, y0), (x0, y1), ink, 1.0); line((x1, y0), (x1, y1), ink, 1.0)
            else: line((x0, y0), (x1, y0), ink, 1.0); line((x0, y1), (x1, y1), ink, 1.0)

    # --- room labels
    fn = font(15.5, 2); fs = font(12.5, 7); fa = font(11.5, 7)
    small = {"Hall", "Mud Hall", "Porch", "Walk-in Closet", "Laundry", "Bath 2", "Primary Bath"}
    for r in plan["rooms"]:
        X, Y = P(*r["label"]); nm = r["name"].upper()
        if r["name"] in small:
            f2 = font(11.5, 2); text((X, Y - 7 * SS), (r["short"] if r["name"] in ("Hall", "Mud Hall", "Walk-in Closet") else r["name"]).upper(), f2, pal["text"], track=0.09)
            if r["name"] != "Porch": text((X, Y + 8 * SS), f'{r["area"]:.1f} m²', fa, pal["sub"])
            continue
        text((X, Y - 17 * SS), nm, fn, pal["text"], track=0.1)
        text((X, Y + 2 * SS), f'{r["size"][0]:.1f} × {r["size"][1]:.1f} m', fs, pal["sub"])
        text((X, Y + 18 * SS), f'{r["area"]:.1f} m²', fa, pal["sub"])
    fk = font(11.5, 2)
    text(P(5.95, 5.55), "KITCHEN", font(12.5, 2), pal["text"], track=0.1) if False else None
    # rotated kitchen label in the aisle
    def rot_text(xy, s, f, col, track=0.1, ang=90):
        tw = int(d.textlength(s, font=f) + track * f.size * len(s)) + 8 * SS; th = int(f.size * 1.6)
        tmp = Image.new("L", (tw, th), 0); td = ImageDraw.Draw(tmp); x = 4 * SS
        for ch in s: td.text((x, th / 2), ch, font=f, fill=255, anchor="lm"); x += td.textlength(ch, font=f) + track * f.size
        tmp = tmp.rotate(ang, expand=True); X, Y = xy
        im.paste(Image.new("RGB", tmp.size, col), (int(X - tmp.size[0] / 2), int(Y - tmp.size[1] / 2)), tmp)
    rot_text(P(6.28, 5.7), "KITCHEN", font(12.5, 2), pal["text"])
    text(P(7.3, 3.55), "DINING", font(12.5, 2), pal["text"], track=0.1)
    text(P(11.65, 4.3), "LIVING", font(12.5, 2), pal["text"], track=0.1)
    text(P(10.0, -6.2), "POOL", font(13, 2), pal["mid"], track=0.14); text((P(10.0, -6.2)[0], P(10.0, -6.2)[1] + 17 * SS), "optional · 6.8 × 3.2 m", fa, pal["mid"])
    text(P(2.6, -4.2), "LAWN", font(13, 2), pal["mid"], track=0.14)
    text((P(9.9, -1.75)[0], P(9.9, -1.75)[1] + 34 * SS), "roof over", font(10.5, 4), pal["mid"])
    text(P(10.0, 0.52), "4-PANEL MULTI-SLIDE DOOR · 8.6 m", font(10.5, 5), pal["sub"], track=0.06)

    # --- dimensions
    fd = font(12.5, 5)
    def dim_h(xa, xb, y, label=None, above=True):
        line((xa, y), (xb, y), pal["ink"], 1.0)
        for x in (xa, xb): line((x - 0.13, y - 0.13), (x + 0.13, y + 0.13), pal["ink"], 1.5); line((x, y - 0.28), (x, y + 0.28), pal["ink"], 0.9)
        X, Y = P((xa + xb) / 2, y); text((X, Y - 11 * SS if above else Y + 12 * SS), label or f"{abs(xb - xa):.2f} m", fd, pal["text"])
    def dim_v(ya, yb, x, label=None, left=True):
        line((x, ya), (x, yb), pal["ink"], 1.0)
        for y in (ya, yb): line((x - 0.13, y - 0.13), (x + 0.13, y + 0.13), pal["ink"], 1.5); line((x - 0.28, y), (x + 0.28, y), pal["ink"], 0.9)
        X, Y = P(x, (ya + yb) / 2); rot_text((X - 11 * SS if left else X + 12 * SS, Y), label or f"{abs(yb - ya):.2f} m", fd, pal["text"], track=0.0, ang=90)
    dim_h(0, 15.0, 17.75)
    dim_h(0, 6.4, 17.15); dim_h(6.4, 8.8, 17.15); dim_h(8.8, 15.0, 17.15)
    dim_v(0, 16.4, -0.95)
    dim_v(0, 8.0, 15.9, left=False); dim_v(8.0, 16.4, 15.9, left=False)
    dim_h(5.0, 15.0, -3.95, above=False)

    # --- left column: title block
    LX = 112 * SS; y = 150 * SS
    text((LX, y), "FENNROW HOMES", font(12.5, 2), pal["sub"], anchor="lm", track=0.22); y += 26 * SS
    d.line([(LX, y), (LX + 470 * SS, y)], fill=pal["ink"], width=lw(1.2)); y += 44 * SS
    text((LX, y), "Plan 2140 — The Linden", font(40, 0, BK), pal["text"], anchor="lm"); y += 46 * SS
    text((LX, y), "Single-storey modern · 3 bed · 2 bath · 2-car", font(15, 5), pal["sub"], anchor="lm"); y += 46 * SS
    facts = [("Living area", f'{plan["conditioned_area_m2"]:.0f} m²  ·  2,140 sq ft'), ("Garage", "43.5 m²  ·  2 cars"), ("Covered patio", "34.0 m²"),
             ("Overall", "15.00 × 16.40 m"), ("Ceiling height", "2.80 m"), ("Bedrooms", "3"), ("Bathrooms", "2")]
    for k, v in facts:
        text((LX, y), k.upper(), font(11, 2), pal["sub"], anchor="lm", track=0.1); text((LX + 470 * SS, y), v, font(14, 5), pal["text"], anchor="rm")
        y += 15 * SS; d.line([(LX, y), (LX + 470 * SS, y)], fill=pal["faint"], width=lw(1)); y += 17 * SS
    y += 16 * SS
    para = ["A 10 × 8 m great room runs the full rear of", "the home: kitchen with a 2.8 m stone island,", "dining and living under one oak-slat ceiling,",
            "opening through an 8.6 m multi-slide door", "onto the covered patio and pool lawn.", "", "The primary suite sits apart from bedrooms", "2 and 3, with the laundry and mud hall on", "the way in from the garage."]
    for s in para: text((LX, y), s, font(14.5, 0, BK), pal["text"], anchor="lm"); y += 22 * SS
    # legend
    y += 22 * SS; text((LX, y), "LEGEND", font(11, 2), pal["sub"], anchor="lm", track=0.2); y += 26 * SS
    d.rectangle([LX, y - 5 * SS, LX + 60 * SS, y + 5 * SS], fill=pal["ink"]); text((LX + 78 * SS, y), "Wall", font(12.5, 7), pal["text"], anchor="lm"); y += 24 * SS
    d.rectangle([LX, y - 5 * SS, LX + 60 * SS, y + 5 * SS], outline=pal["ink"], width=lw(1)); d.line([(LX, y), (LX + 60 * SS, y)], fill=pal["ink"], width=lw(1)); text((LX + 78 * SS, y), "Window", font(12.5, 7), pal["text"], anchor="lm"); y += 24 * SS
    d.line([(LX, y + 6 * SS), (LX, y - 16 * SS)], fill=pal["ink"], width=lw(1.6)); d.arc([LX - 22 * SS, y - 16 * SS, LX + 22 * SS, y + 28 * SS], 270, 360, fill=pal["mid"], width=lw(0.9)); text((LX + 78 * SS, y), "Door + swing", font(12.5, 7), pal["text"], anchor="lm"); y += 24 * SS
    x_ = LX
    while x_ < LX + 60 * SS: d.line([(x_, y), (x_ + 8 * SS, y)], fill=pal["light"], width=lw(1)); x_ += 13 * SS
    text((LX + 78 * SS, y), "Roof line over", font(12.5, 7), pal["text"], anchor="lm")
    # north arrow + scale bar
    nx, ny = LX + 60 * SS, 1440 * SS; R_ = 46 * SS
    d.ellipse([nx - R_, ny - R_, nx + R_, ny + R_], outline=pal["ink"], width=lw(1.2))
    ang = math.radians(plan["site"]["north_deg_from_up"]); ux, uy = math.sin(ang), -math.cos(ang); vx, vy = -uy, ux
    tip = (nx + ux * R_ * 0.92, ny + uy * R_ * 0.92); tail = (nx - ux * R_ * 0.92, ny - uy * R_ * 0.92)
    d.polygon([tip, (nx + vx * R_ * 0.26, ny + vy * R_ * 0.26), tail, (nx, ny)], fill=pal["ink"])
    d.polygon([tip, (nx - vx * R_ * 0.26, ny - vy * R_ * 0.26), tail, (nx, ny)], outline=pal["ink"], fill=pal["bg"])
    d.line([tip, (nx - vx * R_ * 0.26, ny - vy * R_ * 0.26), tail, (nx, ny), tip], fill=pal["ink"], width=lw(1.0))
    text((nx + ux * R_ * 1.32, ny + uy * R_ * 1.32), "N", font(16, 2), pal["text"])
    sx, sy = LX + 170 * SS, 1452 * SS; m = sh["px_per_m"] * SS
    for i in range(5):
        d.rectangle([sx + i * m, sy - 5 * SS, sx + (i + 1) * m, sy + 5 * SS], fill=pal["ink"] if i % 2 == 0 else pal["bg"], outline=pal["ink"], width=lw(1))
    for i in (0, 1, 2, 5): text((sx + i * m, sy + 22 * SS), f"{i}", font(11.5, 5), pal["text"])
    text((sx + 5 * m + 16 * SS, sy + 22 * SS), "m", font(11.5, 5), pal["text"])
    text((sx, sy - 24 * SS), "SCALE 1 : 100 AT A3", font(10.5, 2), pal["sub"], anchor="lm", track=0.14)
    text((LX, 1560 * SS), "Sheet A-101  ·  Floor plan  ·  Rev C", font(11.5, 7), pal["sub"], anchor="lm")

    # --- right column: room schedule + elevation + notes
    RX = 1790 * SS; RW = 500 * SS; y = 150 * SS
    text((RX, y), "ROOM SCHEDULE", font(12.5, 2), pal["sub"], anchor="lm", track=0.22); y += 26 * SS
    d.line([(RX, y), (RX + RW, y)], fill=pal["ink"], width=lw(1.2)); y += 26 * SS
    for a, b, c in [("ROOM", "SIZE (m)", "AREA")]:
        text((RX, y), a, font(10.5, 2), pal["sub"], anchor="lm", track=0.12); text((RX + 330 * SS, y), b, font(10.5, 2), pal["sub"], anchor="rm", track=0.12); text((RX + RW, y), c, font(10.5, 2), pal["sub"], anchor="rm", track=0.12)
    y += 22 * SS
    for r in plan["rooms"]:
        text((RX, y), r["name"], font(14, 5), pal["text"], anchor="lm")
        text((RX + 330 * SS, y), f'{r["size"][0]:.2f} × {r["size"][1]:.2f}', font(13.5, 7), pal["text"], anchor="rm")
        text((RX + RW, y), f'{r["area"]:.1f} m²', font(13.5, 7), pal["text"], anchor="rm")
        y += 15 * SS; d.line([(RX, y), (RX + RW, y)], fill=pal["faint"], width=lw(1)); y += 16 * SS
    y += 6 * SS
    text((RX, y), "Living area (conditioned)", font(14, 2), pal["text"], anchor="lm"); text((RX + RW, y), f'{plan["conditioned_area_m2"]:.1f} m²', font(14, 2), pal["text"], anchor="rm")
    # front elevation
    y += 74 * SS; text((RX, y), "FRONT ELEVATION", font(12.5, 2), pal["sub"], anchor="lm", track=0.22); y += 26 * SS
    d.line([(RX, y), (RX + RW, y)], fill=pal["ink"], width=lw(1.2))
    es = (RW - 40 * SS) / 16.0; ex0 = RX + 20 * SS + 0.5 * es; gy = y + 190 * SS
    def E(x, z): return (ex0 + (15.0 - x) * es, gy - z * es)     # viewed from the street: mirrored x
    def er(x0, z0, x1, z1, **kw):
        a = E(x1, z1); b = E(x0, z0); d.rectangle([a[0], a[1], b[0], b[1]], **kw)
    d.line([(RX, gy), (RX + RW, gy)], fill=pal["ink"], width=lw(1.6))
    er(0, 0, 15, 2.8, outline=pal["ink"], width=lw(1.2)); er(-0.5, 2.8, 15.5, 3.12, outline=pal["ink"], fill=pal["bg"], width=lw(1.2))
    er(0.9, 0, 5.7, 2.25, outline=pal["ink"], width=lw(1.0))
    for k in range(1, 5): z = 2.25 * k / 5; d.line([E(0.9, z), E(5.7, z)], fill=pal["light"], width=lw(0.9))
    er(6.48, 0, 8.72, 2.8, outline=pal["mid"], fill=pal["faint"], width=lw(0.9)); er(7.3, 0, 8.4, 2.4, outline=pal["ink"], fill=pal["bg"], width=lw(1.0)); er(6.68, 0, 7.08, 2.4, outline=pal["ink"], fill=pal["bg"], width=lw(1.0))
    er(10.6, 0.6, 13.4, 2.4, outline=pal["ink"], width=lw(1.0))
    for k in (1, 2): xx = 10.6 + 2.8 * k / 3; d.line([E(xx, 0.6), E(xx, 2.4)], fill=pal["ink"], width=lw(0.9))
    text((RX + RW / 2, gy + 24 * SS), "Flat roof · ivory render · black steel frames · oak entry", font(11.5, 4), pal["sub"])
    # notes
    y = 1452 * SS
    for s in ["Floor plan is for illustration only. Dimensions are to wall", "centre lines and may vary with site and finish selections.", "Furniture, pool and landscaping are not included."]:
        text((RX, y), s, font(11.5, 7), pal["sub"], anchor="lm"); y += 18 * SS
    text((RX, 1560 * SS), "© Fennrow Homes  ·  fictional sample plan", font(11.5, 7), pal["sub"], anchor="lm")
    return im

def finish(im, name, blue=False):
    big = im.resize((W // 2, H // 2), Image.LANCZOS)          # 4800 x 3400
    if blue:
        a = np.asarray(big).astype(np.float32)
        rng = np.random.default_rng(7)
        yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
        grid = ((xx % 106 < 2) | (yy % 106 < 2)).astype(np.float32)          # 1 m grid at 4800 px
        ink = (a.mean(axis=2, keepdims=True) > 150)
        a = np.where(ink, a, a + grid[..., None] * 14)
        n = rng.normal(0, 1, (a.shape[0] // 8, a.shape[1] // 8)).astype(np.float32)
        n = np.asarray(Image.fromarray(((n * 30 + 128).clip(0, 255)).astype(np.uint8)).resize((a.shape[1], a.shape[0]), Image.BICUBIC).filter(ImageFilter.GaussianBlur(6))).astype(np.float32) - 128
        vig = 1 - 0.16 * (((xx / a.shape[1] - .5) * 2) ** 2 + ((yy / a.shape[0] - .5) * 2) ** 2)
        a = (a + n[..., None] * 0.35) * vig[..., None]
        big = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    small = big.resize((W // SS, H // SS), Image.LANCZOS)
    small.save(os.path.join(ROOT, name), optimize=True)
    return big

if __name__ == "__main__":
    big = finish(draw("paper"), "plan_paper.png")
    os.makedirs(os.path.join(ROOT, "tex"), exist_ok=True)
    big.save(os.path.join(ROOT, "tex", "plan_paper_4800.png"))
    finish(draw("blue"), "plan_blueprint.png", blue=True)
    # minimap for the web viewer: walls only, cropped to the house + patio
    wm = draw("paper", walls_only=True).resize((W // SS, H // SS), Image.LANCZOS)
    wm.save(os.path.join(ROOT, "tex", "walls_only.png"))
    print("done")

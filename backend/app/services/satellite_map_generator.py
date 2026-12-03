"""Satellite Field Cadastral Map Generator.
Generates authentic satellite imagery map cards matching the exact design:
- Real satellite background (Google Satellite / Esri World Imagery)
- Vibrant neon green cadastral parcel boundary outline (#00e676) with translucent fill
- Central dark navy badge with gold/amber border: 'Gat No. {gat}'
- Floating top-left pill badge: '● Malegaon Kh • Gat Number {gat}   {acres} Acres'
- Bottom-right watermark: '© Google — Esri'
- Smooth rounded corners (rounded-2xl)
"""

import os
import json
import math
import io
import hashlib
import urllib.request
from pathlib import Path
from typing import Any, List, Optional, Tuple, Union
from PIL import Image, ImageDraw, ImageFont


BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
TILE_CACHE_DIR = BACKEND_DIR / "cache" / "tiles"
CROP_PLOT_CACHE_DIR = BACKEND_DIR / "cache" / "crop_plots"

SUITABILITY_COLORS = {
    "S1": ((22, 163, 74, 108), (0, 230, 118, 255)),     # Emerald Green
    "S2": ((234, 179, 8, 115), (250, 204, 21, 255)),     # Warm Amber/Yellow
    "S3": ((249, 115, 22, 118), (251, 146, 60, 255)),    # Vibrant Orange
    "N":  ((220, 38, 38, 118), (248, 113, 113, 255)),    # Crimson Red
}


def deg2num(lat_deg, lon_deg, zoom):
    lat_rad = math.radians(lat_deg)
    n = 2.0 ** zoom
    xtile = (lon_deg + 180.0) / 360.0 * n
    ytile = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
    return (xtile, ytile)


def num2deg(xtile, ytile, zoom):
    n = 2.0 ** zoom
    lon_deg = xtile / n * 360.0 - 180.0
    lat_rad = math.atan(math.sinh(math.pi * (1 - 2 * ytile / n)))
    lat_deg = math.degrees(lat_rad)
    return (lat_deg, lon_deg)


def fetch_tile(x, y, z):
    """Fetch satellite tile with disk cache in backend/cache/tiles."""
    try:
        os.makedirs(TILE_CACHE_DIR, exist_ok=True)
        cache_path = TILE_CACHE_DIR / f"{z}_{x}_{y}.png"
        if cache_path.exists() and cache_path.stat().st_size > 200:
            return Image.open(cache_path).convert("RGBA")
    except Exception:
        cache_path = None

    # Try Google Satellite first, fallback to Esri World Imagery
    urls = [
        f"https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}",
        f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    ]
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read()
                img = Image.open(io.BytesIO(raw)).convert("RGBA")
                if cache_path is not None:
                    try:
                        img.save(cache_path, format="PNG")
                    except Exception:
                        pass
                return img
        except Exception:
            continue
    # Fallback dark field background if offline
    return Image.new("RGBA", (256, 256), (35, 52, 40, 255))


_GEOJSON_CACHE = None


def get_geojson_data():
    global _GEOJSON_CACHE
    if _GEOJSON_CACHE is not None:
        return _GEOJSON_CACHE

    base_dir = Path(__file__).resolve().parent.parent.parent.parent
    paths = [
        base_dir / "frontend" / "public" / "data" / "malegaon_plots.geojson",
        base_dir / "MALEGAON_SOIL_PREDICTION_PRODUCTION_PACKAGE" / "cadastre" / "Malegaon_Cadastral_Boundaries.geojson",
    ]
    for p in paths:
        if p.exists():
            try:
                with open(p, "r", encoding="utf-8") as f:
                    _GEOJSON_CACHE = json.load(f)
                    return _GEOJSON_CACHE
            except Exception:
                pass
    return None


def get_font(size: int, bold: bool = False):
    font_paths = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibrib.ttf" if bold else "C:/Windows/Fonts/calibri.ttf",
    ]
    for fp in font_paths:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _normalize_to_lon_lat(coords: Optional[List[List[float]]]) -> List[Tuple[float, float]]:
    """Convert polygon coordinate list ([lat, lng] from Leaflet OR [lng, lat] from GeoJSON) into (lon, lat) tuples."""
    if not coords:
        return []
    out: List[Tuple[float, float]] = []
    for pt in coords:
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            continue
        a, b = float(pt[0]), float(pt[1])
        # Malegaon / Maharashtra: lat ~ 18.x, lon ~ 74.x
        if abs(a) < 40.0 and abs(b) > 55.0:
            out.append((b, a))  # [lat, lng] -> (lon, lat)
        else:
            out.append((a, b))  # [lng, lat] -> (lon, lat)
    return out


def _find_gat_feature(gat_str: str) -> Tuple[Optional[dict], str]:
    clean_gat = str(gat_str).replace("Gat", "").replace("gat", "").strip()
    clean_gat_num = "".join(filter(str.isdigit, clean_gat)) or "35"

    geojson = get_geojson_data()
    if not geojson or "features" not in geojson:
        return None, clean_gat_num

    for f in geojson["features"]:
        gn = str(f["properties"].get("gat_no", "")).replace("Gat", "").replace("gat", "").strip()
        gn_num = "".join(filter(str.isdigit, gn))
        if gn_num == clean_gat_num or gn == clean_gat:
            return f, (gn or clean_gat_num)

    feat = geojson["features"][0]
    fallback_gn = str(feat["properties"].get("gat_no", clean_gat_num)).replace("Gat", "").replace("gat", "").strip()
    return feat, fallback_gn


def _extract_feature_lon_lat(feat: Optional[dict]) -> List[Tuple[float, float]]:
    if not feat:
        return []
    geom = feat.get("geometry", {})
    if geom.get("type") == "Polygon":
        coords = geom["coordinates"][0]
    elif geom.get("type") == "MultiPolygon":
        # Pick largest ring
        rings = [poly[0] for poly in geom.get("coordinates", []) if poly and poly[0]]
        coords = max(rings, key=len) if rings else []
    else:
        coords = []
    return [(float(p[0]), float(p[1])) for p in coords if len(p) >= 2]


def _render_satellite_crop(
    focus_coords_lon_lat: List[Tuple[float, float]],
    target_w: int,
    target_h: int,
    pad_factor: float = 2.15,
):
    """Fetch/stitch satellite tiles around focus_coords_lon_lat and return (cropped_rgba, to_pixel_fn)."""
    lons = [p[0] for p in focus_coords_lon_lat]
    lats = [p[1] for p in focus_coords_lon_lat]
    min_lon, max_lon = min(lons), max(lons)
    min_lat, max_lat = min(lats), max(lats)

    cx = (min_lon + max_lon) / 2.0
    cy = (min_lat + max_lat) / 2.0
    d_lon = max(max_lon - min_lon, 0.0005)
    d_lat = max(max_lat - min_lat, 0.0005)

    aspect = float(target_w) / float(target_h)
    cos_lat = math.cos(math.radians(cy))

    target_view_h_lat = d_lat * pad_factor
    target_view_w_lon = target_view_h_lat * aspect * cos_lat

    if d_lon > target_view_w_lon * 0.72:
        target_view_w_lon = d_lon * pad_factor
        target_view_h_lat = target_view_w_lon / (aspect * cos_lat)

    view_min_lon = cx - target_view_w_lon / 2.0
    view_max_lon = cx + target_view_w_lon / 2.0
    view_min_lat = cy - target_view_h_lat / 2.0
    view_max_lat = cy + target_view_h_lat / 2.0

    if target_view_w_lon > 0.08:
        zoom = 14
    elif target_view_w_lon > 0.032:
        zoom = 15
    elif target_view_w_lon > 0.012:
        zoom = 16
    else:
        zoom = 17

    min_tx_f, min_ty_f = deg2num(view_max_lat, view_min_lon, zoom)
    max_tx_f, max_ty_f = deg2num(view_min_lat, view_max_lon, zoom)

    min_tx = int(math.floor(min_tx_f))
    max_tx = int(math.floor(max_tx_f))
    min_ty = int(math.floor(min_ty_f))
    max_ty = int(math.floor(max_ty_f))

    num_tiles_x = max_tx - min_tx + 1
    num_tiles_y = max_ty - min_ty + 1
    canvas_w = num_tiles_x * 256
    canvas_h = num_tiles_y * 256
    canvas = Image.new("RGBA", (canvas_w, canvas_h), (35, 52, 40, 255))

    for tx in range(min_tx, max_tx + 1):
        for ty in range(min_ty, max_ty + 1):
            tile_img = fetch_tile(tx, ty, zoom)
            canvas.paste(tile_img, ((tx - min_tx) * 256, (ty - min_ty) * 256))

    def geo_to_px(lon, lat):
        xf, yf = deg2num(lat, lon, zoom)
        return ((xf - min_tx) * 256.0, (yf - min_ty) * 256.0)

    c_px, c_py = geo_to_px(cx, cy)
    vx0, vy0 = geo_to_px(view_min_lon, view_max_lat)
    vx1, vy1 = geo_to_px(view_max_lon, view_min_lat)
    crop_w = max(1, int(vx1 - vx0))
    crop_h = max(1, int(vy1 - vy0))
    x0 = int(c_px - crop_w / 2.0)
    y0 = int(c_py - crop_h / 2.0)
    x1 = x0 + crop_w
    y1 = y0 + crop_h

    if x0 < 0:
        x0, x1 = 0, min(canvas_w, crop_w)
    if y0 < 0:
        y0, y1 = 0, min(canvas_h, crop_h)
    if x1 > canvas_w:
        x1 = canvas_w
        x0 = max(0, canvas_w - crop_w)
    if y1 > canvas_h:
        y1 = canvas_h
        y0 = max(0, canvas_h - crop_h)

    actual_crop_w = max(1, x1 - x0)
    actual_crop_h = max(1, y1 - y0)

    cropped = canvas.crop((x0, y0, x1, y1)).resize((target_w, target_h), Image.Resampling.LANCZOS)
    scale_x = target_w / float(actual_crop_w)
    scale_y = target_h / float(actual_crop_h)

    def to_card_xy(lon: float, lat: float) -> Tuple[float, float]:
        px, py = geo_to_px(lon, lat)
        return ((px - x0) * scale_x, (py - y0) * scale_y)

    return cropped, to_card_xy


def generate_satellite_card(
    gat_str: str,
    out_path: str = None,
    polygon_coords: Optional[List[List[float]]] = None,
    custom_area_acres: Optional[float] = None,
    custom_plot_name: Optional[str] = None,
    return_bytes: bool = False,
) -> Union[str, bytes]:
    """Generate high-resolution satellite map card for a Gat parcel or custom farm polygon."""
    feat, clean_gat = _find_gat_feature(gat_str)
    gat_coords = _extract_feature_lon_lat(feat)
    custom_coords = _normalize_to_lon_lat(polygon_coords)
    is_custom = len(custom_coords) >= 3

    focus_coords = custom_coords if is_custom else gat_coords
    if len(focus_coords) < 3:
        return b"" if return_bytes else ""

    target_w, target_h = 600, 324
    cropped, to_card_xy = _render_satellite_crop(
        focus_coords, target_w=target_w, target_h=target_h, pad_factor=2.25 if is_custom else 2.15
    )

    # 1. If custom polygon is active, draw enclosing Gat lightly in background for cadastral context
    if is_custom and len(gat_coords) >= 3:
        gat_pts = [to_card_xy(lon, lat) for lon, lat in gat_coords]
        gat_fill = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
        ImageDraw.Draw(gat_fill).polygon(gat_pts, fill=(34, 197, 94, 20))
        cropped = Image.alpha_composite(cropped, gat_fill)
        ctx_draw = ImageDraw.Draw(cropped, "RGBA")
        ctx_draw.line(gat_pts + [gat_pts[0]], fill=(134, 239, 172, 185), width=2)

    # 2. Primary active boundary (Custom Polygon OR Full Gat)
    active_pts = [to_card_xy(lon, lat) for lon, lat in focus_coords]
    fill_layer = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    fill_color = (6, 182, 212, 52) if is_custom else (34, 197, 94, 38)
    stroke_color = (34, 211, 238, 255) if is_custom else (0, 230, 118, 255)
    ImageDraw.Draw(fill_layer).polygon(active_pts, fill=fill_color)
    cropped = Image.alpha_composite(cropped, fill_layer)

    draw = ImageDraw.Draw(cropped, "RGBA")
    draw.line(active_pts + [active_pts[0]], fill=stroke_color, width=3)

    # 3. Typography Fonts
    font_bold = get_font(13, bold=True)
    font_bold_sm = get_font(11, bold=True)
    font_reg = get_font(12, bold=False)
    font_attr = get_font(9, bold=False)

    # 4. Centered Boundary Badge with Gold/Amber Outline
    poly_xs = [p[0] for p in active_pts]
    poly_ys = [p[1] for p in active_pts]
    center_px = sum(poly_xs) / len(poly_xs)
    center_py = sum(poly_ys) / len(poly_ys)

    if is_custom:
        badge_text = custom_plot_name.strip() if custom_plot_name and custom_plot_name.strip() else f"Farm Polygon \u2022 Gat {clean_gat}"
        if len(badge_text) > 28:
            badge_text = badge_text[:25] + "..."
    else:
        badge_text = f"Gat No. {clean_gat}"

    try:
        bbox = font_bold.getbbox(badge_text)
        tw = (bbox[2] - bbox[0]) + 20
        th = (bbox[3] - bbox[1]) + 12
    except Exception:
        tw = len(badge_text) * 8 + 18
        th = 24

    bx0 = int(max(12, min(target_w - tw - 12, center_px - tw / 2)))
    by0 = int(max(46, min(target_h - th - 16, center_py - th / 2)))
    bx1 = bx0 + tw
    by1 = by0 + th
    bcx = (bx0 + bx1) / 2.0
    bcy = (by0 + by1) / 2.0

    badge_outline = (34, 211, 238, 240) if is_custom else (245, 158, 11, 240)
    draw.rounded_rectangle([bx0 - 1, by0 - 1, bx1 + 1, by1 + 1], radius=6, outline=badge_outline, width=2)
    draw.rounded_rectangle([bx0, by0, bx1, by1], radius=5, fill=(15, 23, 42, 235))
    draw.text((bcx, bcy), badge_text, font=font_bold, fill=(255, 255, 255, 255), anchor="mm")

    # 5. Floating Top-Left Pill Badge
    props = feat.get("properties", {}) if feat else {}
    if is_custom and custom_area_acres:
        area_acres = f"{float(custom_area_acres):.2f}"
    else:
        area_acres = props.get("area_acres")
        if not area_acres:
            raw_ha = props.get("area_ha") or props.get("area") or 1.49
            area_acres = f"{float(raw_ha) * 2.47105:.2f}"
        else:
            area_acres = f"{float(area_acres):.2f}"

    village = props.get("village", "Malegaon Kh")
    pill_text = (
        f"{village} \u2022 Gat {clean_gat} Polygon"
        if is_custom
        else f"{village} \u2022 Gat Number {clean_gat}"
    )
    acres_text = f"{area_acres} Acres"

    try:
        t_bbox = font_reg.getbbox(pill_text)
        text_w = t_bbox[2] - t_bbox[0]
        a_bbox = font_bold_sm.getbbox(acres_text)
        ac_w = (a_bbox[2] - a_bbox[0]) + 16
    except Exception:
        text_w = len(pill_text) * 7
        ac_w = len(acres_text) * 7 + 14

    pill_h = 28
    pill_w = 28 + text_w + 12 + ac_w + 8
    pill_x0 = 14
    pill_y0 = 12

    draw.rounded_rectangle(
        [pill_x0, pill_y0, pill_x0 + pill_w, pill_y0 + pill_h],
        radius=14,
        fill=(255, 255, 255, 245),
        outline=(226, 232, 240, 220),
        width=1,
    )
    dot_fill = (6, 182, 212, 255) if is_custom else (34, 197, 94, 255)
    draw.ellipse([pill_x0 + 10, pill_y0 + 9, pill_x0 + 20, pill_y0 + 19], fill=dot_fill)
    draw.text((pill_x0 + 26, pill_y0 + 14), pill_text, font=font_reg, fill=(30, 41, 59, 255), anchor="lm")

    ac_x0 = pill_x0 + pill_w - ac_w - 5
    pill_bg = (207, 250, 254, 255) if is_custom else (220, 252, 231, 255)
    pill_fg = (14, 116, 144, 255) if is_custom else (21, 128, 61, 255)
    draw.rounded_rectangle(
        [ac_x0, pill_y0 + 4, ac_x0 + ac_w, pill_y0 + pill_h - 4],
        radius=10,
        fill=pill_bg,
    )
    draw.text((ac_x0 + ac_w / 2, pill_y0 + 14), acres_text, font=font_bold_sm, fill=pill_fg, anchor="mm")

    # 6. Bottom-Right Watermark
    attr_text = "\u00a9 Google \u2014 Esri"
    try:
        abbox = font_attr.getbbox(attr_text)
        aw = abbox[2] - abbox[0] + 10
    except Exception:
        aw = 90
    draw.rounded_rectangle(
        [target_w - aw - 6, target_h - 18, target_w - 6, target_h - 5],
        radius=3,
        fill=(255, 255, 255, 210),
    )
    draw.text((target_w - 6 - aw / 2, target_h - 12), attr_text, font=font_attr, fill=(71, 85, 105, 255), anchor="mm")

    # 7. Rounded Corners on the card (rounded-2xl)
    mask = Image.new("L", (target_w, target_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, target_w, target_h], radius=16, fill=255)

    final_card = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    final_card.paste(cropped, (0, 0), mask=mask)

    if return_bytes:
        buf = io.BytesIO()
        final_card.save(buf, format="PNG")
        return buf.getvalue()

    if not out_path:
        base_dir = Path(__file__).resolve().parent.parent.parent.parent
        safe_gn = clean_gat.replace("/", "_").replace("\\", "_")
        out_path = str(base_dir / "frontend" / "public" / "data" / "cadastre_thumbnails" / f"gat_{safe_gn}.png")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    final_card.save(out_path, format="PNG")
    return out_path


def generate_crop_suitability_plot_card(
    gat_str: str,
    crop_code: str,
    suitability_class: str = "S1",
    score: float = 80.0,
    polygon_coords: Optional[List[List[float]]] = None,
) -> bytes:
    """Generate clean 340x196 satellite plot thumbnail colored by suitability class with no popups."""
    feat, clean_gat = _find_gat_feature(gat_str)
    gat_coords = _extract_feature_lon_lat(feat)
    custom_coords = _normalize_to_lon_lat(polygon_coords)
    is_custom = len(custom_coords) >= 3

    focus_coords = custom_coords if is_custom else gat_coords
    if len(focus_coords) < 3:
        return b""

    s_class = str(suitability_class or "S1").strip().upper()
    if s_class not in SUITABILITY_COLORS:
        s_class = "S1"

    poly_sig = (
        hashlib.md5(json.dumps(polygon_coords, sort_keys=True).encode("utf-8")).hexdigest()[:10]
        if is_custom
        else "full"
    )
    safe_crop = "".join(c for c in str(crop_code).lower() if c.isalnum()) or "crop"
    cache_file = None
    try:
        os.makedirs(CROP_PLOT_CACHE_DIR, exist_ok=True)
        cache_file = CROP_PLOT_CACHE_DIR / f"gat_{clean_gat}_{poly_sig}_{safe_crop}_{s_class}.png"
        if cache_file.exists() and cache_file.stat().st_size > 500:
            return cache_file.read_bytes()
    except Exception:
        cache_file = None

    target_w, target_h = 340, 196
    cropped, to_card_xy = _render_satellite_crop(
        focus_coords, target_w=target_w, target_h=target_h, pad_factor=1.75
    )

    if is_custom and len(gat_coords) >= 3:
        gat_pts = [to_card_xy(lon, lat) for lon, lat in gat_coords]
        ctx_draw = ImageDraw.Draw(cropped, "RGBA")
        ctx_draw.line(gat_pts + [gat_pts[0]], fill=(255, 255, 255, 130), width=1)

    fill_rgba, stroke_rgba = SUITABILITY_COLORS[s_class]
    active_pts = [to_card_xy(lon, lat) for lon, lat in focus_coords]

    fill_layer = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    ImageDraw.Draw(fill_layer).polygon(active_pts, fill=fill_rgba)
    cropped = Image.alpha_composite(cropped, fill_layer)

    draw = ImageDraw.Draw(cropped, "RGBA")
    draw.line(active_pts + [active_pts[0]], fill=stroke_rgba, width=3)

    # Subtle rounded border for crisp table thumbnails
    mask = Image.new("L", (target_w, target_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, target_w, target_h], radius=8, fill=255)
    final_img = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    final_img.paste(cropped, (0, 0), mask=mask)

    buf = io.BytesIO()
    final_img.save(buf, format="PNG")
    out_bytes = buf.getvalue()

    if cache_file is not None:
        try:
            cache_file.write_bytes(out_bytes)
        except Exception:
            pass

    return out_bytes

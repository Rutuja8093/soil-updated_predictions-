# -*- coding: utf-8 -*-
"""SoilPilot Final Report PDF Generation Service.
Produces a crisp, aligned 2-page A4 Final Report covering ONLY:
  Page 1: Header + Section 1. Soil Health Report (Gat/Polygon Satellite Boundary Card + 23 Soil Parameters)
  Page 2: Section 2. Crop Suitability Report (Gat/Polygon Plot Overlays for 7 Crops) + Section 3. Market Pricing
"""
import io
import os
import re
from xml.sax.saxutils import escape as xml_escape
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, List

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
    Image as RLImage,
)
from reportlab.pdfgen import canvas

from app.services.satellite_map_generator import (
    generate_satellite_card,
    generate_crop_suitability_plot_card,
)

IST = timezone(timedelta(hours=5, minutes=30))

# Brand Palette
CLR_PRIMARY = colors.HexColor("#065f46")      # Dark Forest Green
CLR_SECONDARY = colors.HexColor("#0f766e")    # Deep Teal
CLR_HEADER_BG = colors.HexColor("#1e3a2f")    # Deep Slate Green Header
CLR_DARK = colors.HexColor("#0f172a")         # Slate 900
CLR_TEXT = colors.HexColor("#1e293b")         # Slate 800
CLR_MUTED = colors.HexColor("#64748b")        # Slate 500
CLR_BG_LIGHT = colors.HexColor("#f8fafc")     # Slate 50
CLR_CARD_BG = colors.HexColor("#f1f5f9")      # Slate 100
CLR_BORDER = colors.HexColor("#cbd5e1")       # Slate 300
CLR_ALERT_BG = colors.HexColor("#fefce8")     # Yellow 50
CLR_ALERT_BORDER = colors.HexColor("#fef08a") # Yellow 200


def _clean_latin(text: Any) -> str:
    """Escape XML entities and strip Devanagari parentheticals so Helvetica renders cleanly."""
    s = str(text if text is not None else "")
    s = re.sub(r"[\u0900-\u097F]+", "", s)
    s = re.sub(r"\(\s*[,\-/]*\s*\)", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return xml_escape(s)


def _format_inr(amount: float, signed: bool = False) -> str:
    val = round(float(amount))
    sign = "+" if (signed and val > 0) else ("-" if val < 0 else "")
    abs_val = abs(val)
    # Indian comma grouping or standard formatting
    s = str(abs_val)
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.insert(0, rest)
        formatted = ",".join(parts) + "," + last3
    else:
        formatted = s
    return f"{sign}Rs. {formatted}"


class UnifiedNumberedCanvas(canvas.Canvas):
    """Two-pass canvas for page numbering and running header/footer."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, total_pages: int):
        self.saveState()
        self.setFont("Helvetica", 7.5)
        self.setFillColor(CLR_MUTED)

        boundary_label = getattr(self, "boundary_label", "Gat 43")
        village_label = getattr(self, "village_label", "Malegaon Kh.")
        live_date = getattr(self, "live_date", datetime.now(IST).strftime("%d-%b-%Y"))

        if self._pageNumber > 1:
            self.setStrokeColor(CLR_BORDER)
            self.setLineWidth(0.5)
            self.line(12 * mm, 287 * mm, 198 * mm, 287 * mm)
            self.drawString(
                12 * mm,
                289 * mm,
                f"SoilPilot Final Report — Soil Health, Crop Suitability & Market Pricing | {boundary_label}",
            )
            self.drawRightString(198 * mm, 289 * mm, f"{village_label}, Baramati • {live_date}")

        self.setStrokeColor(CLR_BORDER)
        self.setLineWidth(0.5)
        self.line(12 * mm, 12 * mm, 198 * mm, 12 * mm)
        self.drawString(
            12 * mm,
            8 * mm,
            "SoilPilot Agronomic Engine • ADT AI Training Foundation, Baramati • ICAR-NBSS&LUP & MPKV Rahuri",
        )
        self.drawRightString(198 * mm, 8 * mm, f"Page {self._pageNumber} of {total_pages}")
        self.restoreState()


def generate_unified_soil_report_pdf(
    report_data: Dict[str, Any],
    lang: str = "en",
    verify_url: Optional[str] = None,
    crop_code: Optional[str] = None,
) -> bytes:
    """Delegate Final Report PDF generation to the Soil Health Card structure builder."""
    from app.services.pdf_service import pdf_service
    return pdf_service.generate_detailed_soil_report_pdf(
        report_data=report_data,
        lang=lang,
        verify_url=verify_url,
        crop_code=crop_code,
    )
    """Generate streamlined 2-page PDF containing Soil Health, Crop Suitability & Market Pricing."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=10 * mm,
        bottomMargin=14 * mm,
    )

    field = report_data.get("field", {}) or {}
    farmer = report_data.get("farmer", {}) or {}
    report_meta = report_data.get("report", {}) or {}
    parameters: List[Dict[str, Any]] = report_data.get("parameters", []) or []
    crop_suitability: List[Dict[str, Any]] = report_data.get("crop_suitability", []) or []
    market_pricing: Dict[str, Any] = report_data.get("market_pricing", {}) or {}

    gat_no = str(field.get("gat_no") or "43").strip()
    is_custom_poly = bool(field.get("is_custom_polygon"))
    polygon_coords = field.get("polygon_coords")
    plot_name = str(field.get("plot_name") or (f"Custom Farm Polygon (Gat {gat_no})" if is_custom_poly else f"Cadastral Gat {gat_no}"))

    raw_farmer_name = str(farmer.get("name") or "Ramesh Patil")
    farmer_name_clean = _clean_latin(raw_farmer_name) or "Farmer"

    village = _clean_latin(field.get("village") or "Malegaon Kh.")
    taluka = _clean_latin(field.get("taluka") or "Baramati")
    district = _clean_latin(field.get("district") or "Pune")

    area_ha = float(field.get("area") or 16.41)
    area_acres = float(field.get("area_acres") or round(area_ha * 2.47105, 2))
    area_gunthas = float(field.get("area_gunthas") or round(area_acres * 40.0, 1))
    texture_val = _clean_latin(field.get("texture") or "Sandy Clay Loam")

    report_no = _clean_latin(report_meta.get("report_no") or f"SPL/2026/SL-{gat_no.zfill(3)}")
    receipt_no = _clean_latin(report_meta.get("receipt_no") or "REC-7842/26")
    sample_date = _clean_latin(report_meta.get("sample_date") or (datetime.now(IST) - timedelta(days=5)).strftime("%d-%m-%Y"))
    report_date = _clean_latin(report_meta.get("report_date") or datetime.now(IST).strftime("%d-%m-%Y"))

    boundary_scope_label = (
        f"Custom Farm Polygon ({_clean_latin(plot_name)} in Gat {gat_no})"
        if is_custom_poly
        else f"Full Cadastral Boundary (Gat No. {gat_no})"
    )

    # Generate live Gat-wise or Polygon-wise satellite boundary image
    boundary_img = None
    try:
        card_bytes = generate_satellite_card(
            gat_str=gat_no,
            polygon_coords=polygon_coords if is_custom_poly else None,
            custom_area_acres=area_acres if is_custom_poly else None,
            custom_plot_name=plot_name if is_custom_poly else None,
            return_bytes=True,
        )
        if card_bytes:
            boundary_img = RLImage(io.BytesIO(card_bytes), width=46 * mm, height=24.8 * mm)
    except Exception:
        boundary_img = None

    title_style = ParagraphStyle("DocTitle", fontName="Helvetica-Bold", fontSize=11.5, leading=14, textColor=colors.white, alignment=1)
    subtitle_style = ParagraphStyle("DocSubtitle", fontName="Helvetica", fontSize=7.2, leading=9.5, textColor=colors.HexColor("#e2e8f0"), alignment=1)
    org_title = ParagraphStyle("OrgTitle", fontName="Helvetica-Bold", fontSize=9.5, leading=11.5, textColor=CLR_PRIMARY, alignment=1)
    org_subtitle = ParagraphStyle("OrgSubtitle", fontName="Helvetica", fontSize=6.8, leading=8.5, textColor=CLR_MUTED, alignment=1)
    sec_heading = ParagraphStyle("SectionHeading", fontName="Helvetica-Bold", fontSize=9, leading=11, textColor=CLR_PRIMARY, spaceBefore=3, spaceAfter=2.5)

    th_style = ParagraphStyle("TH", fontName="Helvetica-Bold", fontSize=6, leading=7.5, textColor=colors.white)
    th_center = ParagraphStyle("THC", fontName="Helvetica-Bold", fontSize=6, leading=7.5, textColor=colors.white, alignment=1)
    tb_cell = ParagraphStyle("TC", fontName="Helvetica", fontSize=5.8, leading=7.2, textColor=CLR_TEXT)
    tb_cell_center = ParagraphStyle("TCC", fontName="Helvetica", fontSize=5.8, leading=7.2, textColor=CLR_TEXT, alignment=1)
    tb_cell_muted = ParagraphStyle("TCM", fontName="Helvetica", fontSize=5.3, leading=6.4, textColor=CLR_MUTED)

    story = []

    # =========================================================================
    # PAGE 1: ORGANIZATION BANNER + SECTION 1: SOIL HEALTH REPORT
    # =========================================================================
    story.append(Paragraph("ADT AI TRAINING FOUNDATION, BARAMATI", org_title))
    story.append(Paragraph("Pune, Maharashtra", org_subtitle))
    story.append(Spacer(1, 1 * mm))

    hdr_data = [
        [Paragraph("SOILPILOT — FINAL SOIL HEALTH, CROP SUITABILITY &amp; MARKET PRICING REPORT", title_style)],
        [Paragraph(
            f"{_clean_latin(boundary_scope_label)} • Area: {area_ha:.2f} Ha ({area_acres:.2f} Acres)<br/>"
            f"Village: {village} • Taluka: {taluka} • District: {district} • Maharashtra | Standard: ICAR-NBSS&amp;LUP &amp; MPKV Rahuri",
            subtitle_style,
        )],
    ]
    hdr_table = Table(hdr_data, colWidths=[186 * mm])
    hdr_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CLR_HEADER_BG),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(hdr_table)
    story.append(Spacer(1, 2.5 * mm))

    story.append(Paragraph("1. SOIL HEALTH REPORT", sec_heading))

    cap_label = (
        f"<b>{_clean_latin(plot_name)}</b> • {area_acres:.2f} Ac Polygon"
        if is_custom_poly
        else f"<b>Gat No. {gat_no}</b> • {area_acres:.2f} Ac Cadastre"
    )
    info_data = [
        [
            Paragraph(f"<b>Farmer Name:</b> {farmer_name_clean}", tb_cell),
            Paragraph(f"<b>Report No.:</b> {report_no}", tb_cell),
            Paragraph(f"<b>Boundary Type:</b> {'Farm Polygon' if is_custom_poly else 'Cadastral Gat'}", tb_cell),
            boundary_img or Paragraph("Satellite Boundary", tb_cell_center),
        ],
        [
            Paragraph(f"<b>Gat / Survey No.:</b> Gat No. {gat_no}", tb_cell),
            Paragraph(f"<b>Receipt No.:</b> {receipt_no}", tb_cell),
            Paragraph(f"<b>Area (Ha / Ac):</b> {area_ha:.2f} Ha ({area_acres:.2f} Ac)", tb_cell),
            "",
        ],
        [
            Paragraph(f"<b>Village / Taluka:</b> {village}, {taluka}", tb_cell),
            Paragraph(f"<b>Sample Date:</b> {sample_date}", tb_cell),
            Paragraph(f"<b>Area (Guntha):</b> {area_gunthas:.1f} Gunthas", tb_cell),
            "",
        ],
        [
            Paragraph(f"<b>District / State:</b> {district}, MH", tb_cell),
            Paragraph(f"<b>Audit Date:</b> {report_date}", tb_cell),
            Paragraph(f"<b>USDA Texture:</b> {texture_val}", tb_cell),
            "",
        ],
        [
            Paragraph("<b>Sample Depth:</b> Surface (0–15 cm)", tb_cell),
            Paragraph(f"<b>Plot Label:</b> {_clean_latin(plot_name)}", tb_cell),
            Paragraph("<b>Spatial Source:</b> 15m DSM + Sentinel-2", tb_cell),
            Paragraph(cap_label, ParagraphStyle("Cap", fontName="Helvetica", fontSize=5.5, alignment=1, textColor=CLR_MUTED)),
        ],
    ]
    info_table = Table(info_data, colWidths=[45 * mm, 44 * mm, 47 * mm, 50 * mm])
    info_table.setStyle(TableStyle([
        ("SPAN", (3, 0), (3, 3)),
        ("BACKGROUND", (0, 0), (-1, -1), CLR_CARD_BG),
        ("GRID", (0, 0), (-1, -1), 0.5, CLR_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 1.3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.3),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (3, 0), (3, -1), "CENTER"),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 2.5 * mm))

    # Soil Diagnostics Table (dynamic 23 parameters)
    param_rows = [[
        Paragraph("SR.", th_center),
        Paragraph("SOIL PARAMETER", th_style),
        Paragraph("OBSERVED", th_center),
        Paragraph("UNIT", th_center),
        Paragraph("INTERPRETATION", th_style),
        Paragraph("REFERENCE RANGE", th_style),
        Paragraph("AGRONOMIC RECOMMENDATION", th_style),
    ]]

    for idx, p in enumerate(parameters, start=1):
        sr_no = p.get("sr_no") or idx
        p_name = _clean_latin(p.get("name") or p.get("key") or "")
        unit = _clean_latin(p.get("unit") or "—")
        raw_val = p.get("value")
        is_blank = bool(p.get("is_blank"))
        if is_blank or raw_val is None:
            val_str = "Lab Test Req."
        elif isinstance(raw_val, (int, float)):
            val_str = f"{float(raw_val):.2f}"
        else:
            val_str = _clean_latin(raw_val)

        interp = _clean_latin(p.get("interpretation") or "—")
        interp_lower = interp.lower()
        if any(w in interp_lower for w in ["low", "deficient", "acidic", "saline", "problematic"]):
            interp_markup = f"<font color='#dc2626'><b>{interp}</b></font>"
        elif any(w in interp_lower for w in ["alkaline", "medium", "requires", "moderate"]):
            interp_markup = f"<font color='#b45309'><b>{interp}</b></font>"
        else:
            interp_markup = f"<font color='#15803d'><b>{interp}</b></font>"

        ref_raw = _clean_latin(p.get("reference_range") or "—").replace("\n", "<br/>")
        rec_str = _clean_latin(p.get("recommendation") or "Maintain balanced soil health.")

        param_rows.append([
            Paragraph(str(sr_no), tb_cell_center),
            Paragraph(f"<b>{p_name}</b>", tb_cell),
            Paragraph(f"<b>{val_str}</b>" if not is_blank else val_str, tb_cell_center),
            Paragraph(unit, tb_cell_center),
            Paragraph(interp_markup, tb_cell),
            Paragraph(ref_raw, tb_cell_muted),
            Paragraph(rec_str, tb_cell),
        ])

    param_table = Table(param_rows, colWidths=[9 * mm, 41 * mm, 18 * mm, 13 * mm, 27 * mm, 33 * mm, 45 * mm])
    param_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), CLR_PRIMARY),
        ("GRID", (0, 0), (-1, -1), 0.5, CLR_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 1.0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.0),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, CLR_BG_LIGHT]),
    ]))
    story.append(param_table)

    story.append(PageBreak())

    # =========================================================================
    # PAGE 2: SECTION 2 (CROP SUITABILITY REPORT) + SECTION 3 (MARKET PRICING)
    # =========================================================================
    story.append(Paragraph("2. CROP SUITABILITY REPORT", sec_heading))

    suit_ind = report_data.get("suitability_indicators") or {}
    ph_disp = suit_ind.get("ph", "—")
    soc_disp = suit_ind.get("soc", "—")
    n_disp = suit_ind.get("nitrogen", "—")

    intro_text = (
        f"<b>{'Custom Polygon' if is_custom_poly else f'Cadastral Gat {gat_no}'} ({area_ha:.2f} Ha / {area_acres:.2f} Acres) — Multi-Crop Suitability:</b> "
        f"Evaluated under FAO / ICAR-NBSS&amp;LUP Parametric Guidelines (Texture: <b>{texture_val}</b>, pH: <b>{ph_disp}</b>, "
        f"SOC: <b>{soc_disp}%</b>, Available N: <b>{n_disp} kg/ha</b>). "
        "Each row displays this exact parcel's satellite boundary overlaid with the crop suitability class."
    )
    banner_box = Table(
        [[Paragraph(intro_text, ParagraphStyle("Intro", fontName="Helvetica", fontSize=6.2, leading=8.4, textColor=CLR_TEXT))]],
        colWidths=[186 * mm],
    )
    banner_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f0fdf4")),
        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#86efac")),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(banner_box)
    story.append(Spacer(1, 2 * mm))

    crop_rows = [[
        Paragraph("PLOT MAP", th_center),
        Paragraph("CROP NAME", th_style),
        Paragraph("SUITABILITY CLASS", th_center),
        Paragraph("SCORE", th_center),
        Paragraph("PRIMARY LIMITING FACTOR(S)", th_style),
        Paragraph("YIELD POTENTIAL", th_center),
    ]]

    for c in crop_suitability:
        c_code = str(c.get("crop_code") or "sugarcane").lower()
        c_name = _clean_latin(c.get("crop_name") or c_code.title())
        s_class = str(c.get("suitability_class") or "S1").upper()
        c_label = _clean_latin(c.get("class_label_en") or "Highly Suitable")
        score = float(c.get("suitability_score") or 80.0)
        lim_text = _clean_latin(c.get("limiting_factors_text_en") or "No major edaphic limitation")
        y_pot = _clean_latin(c.get("yield_potential_en") or "—")

        cls_color = "#16a34a" if s_class == "S1" else ("#d97706" if s_class == "S2" else ("#ea580c" if s_class == "S3" else "#dc2626"))

        plot_flowable: Any
        try:
            plot_bytes = generate_crop_suitability_plot_card(
                gat_str=gat_no,
                crop_code=c_code,
                suitability_class=s_class,
                score=score,
                polygon_coords=polygon_coords if is_custom_poly else None,
            )
            plot_flowable = (
                RLImage(io.BytesIO(plot_bytes), width=24 * mm, height=13.8 * mm)
                if plot_bytes
                else Paragraph("Plot Map", tb_cell_center)
            )
        except Exception:
            plot_flowable = Paragraph("Plot Map", tb_cell_center)

        crop_rows.append([
            plot_flowable,
            Paragraph(f"<b>{c_name}</b>", tb_cell),
            Paragraph(f"<font color='{cls_color}'><b>{s_class} ({c_label})</b></font>", tb_cell_center),
            Paragraph(f"<b>{score:.1f}%</b>", tb_cell_center),
            Paragraph(lim_text, tb_cell),
            Paragraph(y_pot, tb_cell_center),
        ])

    crop_table = Table(crop_rows, colWidths=[26 * mm, 31 * mm, 31 * mm, 15 * mm, 53 * mm, 30 * mm])
    crop_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), CLR_PRIMARY),
        ("GRID", (0, 0), (-1, -1), 0.5, CLR_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 1.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 1), (0, -1), "CENTER"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, CLR_BG_LIGHT]),
    ]))
    story.append(crop_table)
    story.append(Spacer(1, 3.5 * mm))

    # =========================================================================
    # SECTION 3: MARKET PRICING
    # =========================================================================
    story.append(Paragraph("3. MARKET PRICING &amp; PARCEL CULTIVATION ECONOMICS", sec_heading))

    ref_mkt = _clean_latin(market_pricing.get("reference_market") or "Pune APMC (Gultekdi)")
    mkt_date = _clean_latin(market_pricing.get("market_date") or report_date)
    story.append(Paragraph(
        f"Reference Mandi: <b>{ref_mkt}</b> • Live Auction Date: <b>{mkt_date}</b> • Evaluated Parcel Area: <b>{area_acres:.2f} Acres ({area_ha:.2f} Ha)</b>",
        ParagraphStyle("MktSub", fontName="Helvetica", fontSize=6.2, leading=8, textColor=CLR_MUTED),
    ))
    story.append(Spacer(1, 1.5 * mm))

    mkt_rows = [[
        Paragraph("CROP", th_style),
        Paragraph("OBSERVED MANDI PRICE", th_center),
        Paragraph("EXP. YIELD / AC", th_center),
        Paragraph("COST / ACRE (A2+FL / C2)", th_style),
        Paragraph("EST. NET RETURN / AC", th_center),
        Paragraph(f"TOTAL PARCEL ({area_acres:.2f} AC)", th_center),
    ]]

    for item in market_pricing.get("items", []):
        cname = _clean_latin(item.get("crop_name") or item.get("crop_name_en") or item.get("crop_code") or "")
        obs_p = float(item.get("observed_price") or 0)
        p_unit = _clean_latin(item.get("price_unit") or "Qtl")
        min_p = float(item.get("min_price") or 0)
        max_p = float(item.get("max_price") or 0)
        raw_yield = item.get("expected_yield_per_ac")
        if isinstance(raw_yield, (int, float)):
            y_unit = _clean_latin(item.get("yield_unit") or "Tonne")
            exp_y_str = f"{float(raw_yield):.1f} {y_unit}s"
        else:
            exp_y_str = _clean_latin(raw_yield or "—")
        cost_a2 = float(item.get("cost_a2fl_per_ac") or 0)
        cost_c2 = float(item.get("cost_c2_per_ac") or 0)
        net_ac = float(item.get("net_return_per_ac") or 0)
        net_parcel = float(item.get("parcel_net_return") or 0)
        ret_color = "#16a34a" if net_ac >= 0 else "#dc2626"

        mkt_rows.append([
            Paragraph(f"<b>{cname}</b>", tb_cell),
            Paragraph(
                f"<b>{_format_inr(obs_p)} / {p_unit}</b><br/><font color='#64748b'>Range: {int(min_p):,}–{int(max_p):,}</font>",
                tb_cell_center,
            ),
            Paragraph(exp_y_str, tb_cell_center),
            Paragraph(f"A2+FL: {_format_inr(cost_a2)}<br/>C2: {_format_inr(cost_c2)}", tb_cell),
            Paragraph(f"<b><font color='{ret_color}'>{_format_inr(net_ac, signed=True)} / Ac</font></b>", tb_cell_center),
            Paragraph(f"<b><font color='{ret_color}'>{_format_inr(net_parcel, signed=True)}</font></b>", tb_cell_center),
        ])

    mkt_table = Table(mkt_rows, colWidths=[34 * mm, 33 * mm, 22 * mm, 35 * mm, 30 * mm, 32 * mm])
    mkt_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), CLR_PRIMARY),
        ("GRID", (0, 0), (-1, -1), 0.5, CLR_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, CLR_BG_LIGHT]),
    ]))
    story.append(mkt_table)
    story.append(Spacer(1, 2.5 * mm))

    notice_text = (
        "<b>Market Transparency Notice:</b> Observed prices reflect daily mandi physical auctions from Pune APMC (Gultekdi) "
        "paired with CACP / MPKV Rahuri A2+FL and C2 cultivation cost benchmarks. Total parcel economics automatically scale "
        f"to the verified active boundary area ({area_acres:.2f} Acres). Figures provide agronomic decision support only and do not guarantee future mandi realization."
    )
    notice_table = Table(
        [[Paragraph(notice_text, ParagraphStyle("Not", fontName="Helvetica", fontSize=6.0, leading=8.0, textColor=colors.HexColor("#78350f")))]],
        colWidths=[186 * mm],
    )
    notice_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CLR_ALERT_BG),
        ("BOX", (0, 0), (-1, -1), 0.5, CLR_ALERT_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(notice_table)

    class CustomCanvas(UnifiedNumberedCanvas):
        pass

    CustomCanvas.boundary_label = _clean_latin(plot_name) if is_custom_poly else f"Gat {gat_no}"
    CustomCanvas.village_label = village
    CustomCanvas.live_date = datetime.now(IST).strftime("%d-%b-%Y")

    doc.build(story, canvasmaker=CustomCanvas)
    buffer.seek(0)
    return buffer.getvalue()

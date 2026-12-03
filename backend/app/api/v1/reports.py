"""Versioned REST API Endpoints for Reports & PDF Generation.
SoilPilot Phase 9: /api/v1/reports/*
"""
import json
from typing import Dict, Any, Optional, List
from fastapi import APIRouter, Depends, Query, Response, Request, status
from fastapi.responses import Response as FastApiResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.v1.auth import extract_token
from app.services.auth_service import auth_service
from app.services.report_service import report_service
from app.services.satellite_map_generator import generate_satellite_card
from app.services.polygon_analysis_service import calculate_geodesic_area_latlng

router = APIRouter(prefix="/reports", tags=["Reports & PDF Generation"])


class ReportRequestPayload(BaseModel):
    farmer_name: Optional[str] = None
    lang: str = "en"
    include_crop_decision: bool = False
    polygon: Optional[List[List[float]]] = None
    plot_name: Optional[str] = None
    crop_code: Optional[str] = None


class BoundaryImagePayload(BaseModel):
    polygon: Optional[List[List[float]]] = None
    area_acres: Optional[float] = None
    plot_name: Optional[str] = None


def _parse_polygon_param(polygon_str: Optional[str]) -> Optional[List[List[float]]]:
    if not polygon_str or not polygon_str.strip():
        return None
    try:
        parsed = json.loads(polygon_str)
        if isinstance(parsed, list) and len(parsed) >= 3:
            return [[float(p[0]), float(p[1])] for p in parsed if isinstance(p, (list, tuple)) and len(p) >= 2]
    except Exception:
        return None
    return None


def get_token_payload(
    token: Optional[str] = Depends(extract_token),
) -> Optional[Dict[str, Any]]:
    """Extract and verify session token payload if provided."""
    if token:
        return auth_service.verify_session_token(token)
    return None


@router.get(
    "/verify/{report_no:path}",
    response_model=Dict[str, Any],
    summary="Verify Soil Report Authenticity",
    description="Validates a report number scanned from a QR code or entered manually to verify laboratory authenticity.",
)
def verify_soil_report(
    report_no: str,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return report_service.verify_report(db, report_no)


@router.get(
    "/boundary-image/{gat_no}",
    summary="Get Gat or Polygon Satellite Boundary Card PNG",
)
def get_boundary_image_get(
    gat_no: str,
    polygon: Optional[str] = Query(None, description="JSON encoded [[lat, lng], ...] custom polygon"),
    area_acres: Optional[float] = Query(None),
    plot_name: Optional[str] = Query(None),
) -> Response:
    poly_coords = _parse_polygon_param(polygon)
    resolved_acres = area_acres
    if poly_coords and resolved_acres is None:
        resolved_acres = calculate_geodesic_area_latlng(poly_coords).get("area_acres")
    img_bytes = generate_satellite_card(
        gat_no,
        polygon_coords=poly_coords,
        custom_area_acres=resolved_acres,
        custom_plot_name=plot_name,
        return_bytes=True,
    )
    return Response(
        content=img_bytes if isinstance(img_bytes, (bytes, bytearray)) else b"",
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=300" if not poly_coords else "no-store"},
    )


@router.post(
    "/boundary-image/{gat_no}",
    summary="Render Custom Polygon Satellite Boundary Card PNG",
)
def get_boundary_image_post(
    gat_no: str,
    payload: BoundaryImagePayload,
) -> Response:
    poly_coords = payload.polygon if payload.polygon and len(payload.polygon) >= 3 else None
    resolved_acres = payload.area_acres
    if poly_coords and resolved_acres is None:
        resolved_acres = calculate_geodesic_area_latlng(poly_coords).get("area_acres")
    img_bytes = generate_satellite_card(
        gat_no,
        polygon_coords=poly_coords,
        custom_area_acres=resolved_acres,
        custom_plot_name=payload.plot_name,
        return_bytes=True,
    )
    return Response(
        content=img_bytes if isinstance(img_bytes, (bytes, bytearray)) else b"",
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/{field_id}",
    response_model=Dict[str, Any],
    summary="Get Field Soil Report Metadata & Parameters",
    description="Retrieves complete report structure, farmer context, laboratory parameters, crop suitability, and market pricing.",
)
def get_field_report(
    field_id: str,
    farmer_name: Optional[str] = Query(None, description="Optional selected farmer name override"),
    include_crop_decision: bool = Query(False, description="Whether to include legacy crop decision payload"),
    polygon: Optional[str] = Query(None, description="Optional JSON [[lat, lng], ...] custom farm polygon"),
    plot_name: Optional[str] = Query(None, description="Optional custom plot name"),
    db: Session = Depends(get_db),
    token_payload: Optional[Dict[str, Any]] = Depends(get_token_payload),
) -> Dict[str, Any]:
    report_service.verify_field_access(db, field_id, token_payload)
    poly_coords = _parse_polygon_param(polygon)
    return report_service.get_report_data(
        db,
        field_id,
        farmer_name=farmer_name,
        include_crop_decision=include_crop_decision,
        polygon_coords=poly_coords,
        plot_name=plot_name,
    )


@router.post(
    "/{field_id}",
    response_model=Dict[str, Any],
    summary="Get Polygon-Wise Field Report Data",
    description="Computes Soil Health, 7-Crop Suitability, and Pune APMC Market Pricing for a custom polygon or Gat.",
)
def post_field_report(
    field_id: str,
    payload: ReportRequestPayload,
    db: Session = Depends(get_db),
    token_payload: Optional[Dict[str, Any]] = Depends(get_token_payload),
) -> Dict[str, Any]:
    report_service.verify_field_access(db, field_id, token_payload)
    return report_service.get_report_data(
        db,
        field_id,
        farmer_name=payload.farmer_name,
        include_crop_decision=payload.include_crop_decision,
        polygon_coords=payload.polygon,
        plot_name=payload.plot_name,
    )


@router.get(
    "/{field_id}/soil-health-card",
    response_model=Dict[str, Any],
    summary="Get Soil Health Card Data",
    description="Returns targeted diagnostic parameters and classifications for the Soil Health Card.",
)
def get_soil_health_card_data(
    field_id: str,
    farmer_name: Optional[str] = Query(None, description="Optional selected farmer name override"),
    polygon: Optional[str] = Query(None, description="Optional JSON [[lat, lng], ...] custom farm polygon"),
    plot_name: Optional[str] = Query(None, description="Optional custom plot name"),
    db: Session = Depends(get_db),
    token_payload: Optional[Dict[str, Any]] = Depends(get_token_payload),
) -> Dict[str, Any]:
    report_service.verify_field_access(db, field_id, token_payload)
    poly_coords = _parse_polygon_param(polygon)
    return report_service.get_report_data(
        db,
        field_id,
        farmer_name=farmer_name,
        polygon_coords=poly_coords,
        plot_name=plot_name,
    )


@router.get(
    "/{field_id}/soil-health-card/pdf",
    summary="Download Official Soil Health Card PDF",
    description="Generates and streams an A4 printer-ready Soil Health Card PDF via ReportLab in English or Marathi.",
)
def download_soil_health_card_pdf(
    field_id: str,
    request: Request,
    lang: str = Query("en", description="Language code: 'en' for English or 'mr' for Marathi"),
    farmer_name: Optional[str] = Query(None, description="Optional selected farmer name override"),
    polygon: Optional[str] = Query(None, description="Optional JSON [[lat, lng], ...] custom farm polygon"),
    plot_name: Optional[str] = Query(None, description="Optional custom plot name"),
    db: Session = Depends(get_db),
    token_payload: Optional[Dict[str, Any]] = Depends(get_token_payload),
) -> Response:
    report_service.verify_field_access(db, field_id, token_payload)
    base_url = str(request.base_url).rstrip("/")
    poly_coords = _parse_polygon_param(polygon)
    pdf_bytes, filename = report_service.generate_soil_health_card_pdf(
        db=db,
        field_identifier=field_id,
        lang=lang,
        base_url=base_url,
        farmer_name=farmer_name,
        polygon_coords=poly_coords,
        plot_name=plot_name,
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-cache, no-store, must-revalidate",
        },
    )


@router.post(
    "/{field_id}/soil-health-card/pdf",
    summary="Download Polygon-Wise Soil Health Card PDF",
    description="Generates and streams the Soil Health Card PDF scoped to a custom polygon boundary or Gat.",
)
def post_download_soil_health_card_pdf(
    field_id: str,
    request: Request,
    payload: ReportRequestPayload,
    db: Session = Depends(get_db),
    token_payload: Optional[Dict[str, Any]] = Depends(get_token_payload),
) -> Response:
    report_service.verify_field_access(db, field_id, token_payload)
    base_url = str(request.base_url).rstrip("/")
    pdf_bytes, filename = report_service.generate_soil_health_card_pdf(
        db=db,
        field_identifier=field_id,
        lang=payload.lang,
        base_url=base_url,
        farmer_name=payload.farmer_name,
        polygon_coords=payload.polygon,
        plot_name=payload.plot_name,
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-cache, no-store, must-revalidate",
        },
    )


@router.get(
    "/{field_id}/detailed/pdf",
    summary="Download Final Report PDF (Soil Health, Crop Suitability & Market Pricing)",
    description="Generates and streams the Final Report PDF via ReportLab matching Soil Health Card structure.",
)
def download_detailed_soil_report_pdf(
    field_id: str,
    request: Request,
    lang: str = Query("en", description="Language code: 'en' for English or 'mr' for Marathi"),
    farmer_name: Optional[str] = Query(None, description="Optional selected farmer name override"),
    polygon: Optional[str] = Query(None, description="Optional JSON [[lat, lng], ...] custom farm polygon"),
    plot_name: Optional[str] = Query(None, description="Optional custom plot name"),
    crop_code: Optional[str] = Query(None, description="Optional active crop code for My Crop filtering"),
    db: Session = Depends(get_db),
    token_payload: Optional[Dict[str, Any]] = Depends(get_token_payload),
) -> Response:
    report_service.verify_field_access(db, field_id, token_payload)
    base_url = str(request.base_url).rstrip("/")
    poly_coords = _parse_polygon_param(polygon)
    pdf_bytes, filename = report_service.generate_detailed_soil_report_pdf(
        db=db,
        field_identifier=field_id,
        lang=lang,
        base_url=base_url,
        farmer_name=farmer_name,
        polygon_coords=poly_coords,
        plot_name=plot_name,
        crop_code=crop_code,
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-cache, no-store, must-revalidate",
        },
    )


@router.post(
    "/{field_id}/detailed/pdf",
    summary="Download Polygon-Wise Final Report PDF",
    description="Generates and streams the Final Report PDF scoped to a custom polygon boundary or Gat.",
)
def post_download_detailed_soil_report_pdf(
    field_id: str,
    request: Request,
    payload: ReportRequestPayload,
    db: Session = Depends(get_db),
    token_payload: Optional[Dict[str, Any]] = Depends(get_token_payload),
) -> Response:
    report_service.verify_field_access(db, field_id, token_payload)
    base_url = str(request.base_url).rstrip("/")
    pdf_bytes, filename = report_service.generate_detailed_soil_report_pdf(
        db=db,
        field_identifier=field_id,
        lang=payload.lang,
        base_url=base_url,
        farmer_name=payload.farmer_name,
        polygon_coords=payload.polygon,
        plot_name=payload.plot_name,
        crop_code=payload.crop_code,
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-cache, no-store, must-revalidate",
        },
    )

"""Crop Ranking & Decision Engine Service.
SoilPilot Phase 9: Multi-Criteria Crop Comparison & Decision Engine.

Authoritative agronomic & economic benchmarks derived from:
- Commission for Agricultural Costs and Prices (CACP), Ministry of Agriculture & Farmers Welfare, GoI
- Comprehensive Scheme for the Study of Cost of Cultivation of Principal Crops in India (Maharashtra Vertisols)
- Mahatma Phule Krishi Vidyapeeth (MPKV), Rahuri (Department of Agricultural Economics & Krishi Darshani 2025-26)
- ICAR-Directorate of Onion and Garlic Research (DOGR), Rajgurunagar, Pune
- Vasantdada Sugar Institute (VSI), Manjari, Pune

Strict Non-Negotiable Rules:
- Transparent multi-criteria decision tiers without opaque or arbitrary single-score black boxes.
- Decision support only: NEVER guarantee yields, profits, or future market prices.
- Hard constraints: High returns CANNOT override a verified critical agronomic soil constraint.
- Never label gross revenue as profit; explicit separation of A2+FL (operational) and C2 (total) costs.
- Transparent handling of missing/unverified factors (e.g. farmer irrigation access unrecorded).
"""

import math
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional, Dict, Any, List, Tuple, Iterable, Set
from sqlalchemy.orm import Session
from sqlalchemy import select, and_, or_

from app.models.field import Field
from app.models.farmer import Farmer
from app.models.geography import Village, Taluka, District, State
from app.models.market_intelligence import (
    Commodity,
    MarketApmc,
    CropCalendar,
    PriceForecast,
    CropCostEstimate,
    DataSourceRegistry,
    MarketPriceObservation,
    ApmcDailyMarketPrice,
)
from app.models.crop_suitability import FieldCropSuitabilityAssessment
from app.models.crop_decision import FieldCropDecisionPlan
from app.services.crop_suitability_service import crop_suitability_service, AGRONOMIC_CROP_CRITERIA
from app.services.crop_calendar_service import crop_calendar_service
from app.services.market_forecasting_service import MarketForecastingEngine
from app.schemas.crop_decision import (
    CostComponentItem,
    CultivationCostBreakdown,
    YieldEstimateBenchmark,
    FinancialScenarioResult,
    CropFinancialAnalysis,
    CropDecisionItem,
    DecisionPlanningContext,
    FieldCropDecisionResponse,
)

logger = logging.getLogger(__name__)

DECISION_ENGINE_VERSION = "SOILPILOT_DECISION_ENGINE_2026_V1"

DISCLAIMER_PHASE_9 = (
    "Agricultural Decision Support Disclaimer: This crop comparison and decision engine synthesizes field soil "
    "suitability, university-recommended planting calendars, historical APMC price forecasts, and government cost of "
    "cultivation benchmarks. It provides comparative decision-support to help farmers evaluate trade-offs between "
    "agronomic suitability, resource needs, and market outlook. It does NOT constitute a guarantee of crop success, "
    "realized yield, harvest market price, or financial profit. Actual farm results will vary depending on microclimate, "
    "seasonal monsoon behavior, local water availability, pest outbreaks, and farm management practices."
)

ACRE_TO_HA_RATIO = 0.404685642
HA_TO_ACRE_RATIO = 2.471053815

# =========================================================================
# AUTHORITATIVE CULTIVATION COST & YIELD BENCHMARKS (CACP / MPKV / VSI)
# =========================================================================

VERIFIED_COST_AND_YIELD_BENCHMARKS: Dict[str, Dict[str, Any]] = {
    "CHANA": {
        "crop_code": "CHANA",
        "alt_code": "GRAM",
        "crop_name": "Bengal Gram",
        "season": "RABI",
        "operational_cost_per_ha": 26500.0,  # A2 + FL (₹/ha)
        "total_cost_per_ha": 40500.0,        # C2 Comprehensive (₹/ha)
        "yield_min_ha": 1.0,                 # Tonnes/ha
        "yield_expected_ha": 1.2,
        "yield_max_ha": 1.4,
        "yield_unit": "TONNE",
        "source_org": "CACP & MPKV Rahuri",
        "source_ref": "CACP Price Policy for Rabi Crops 2024-25 & MPKV Pulse Economics",
        "cost_components": [
            {"component_name": "Certified Seed (Digvijay/Phule Vikram) & Biofertilizers", "pct": 18.1},
            {"component_name": "Land Preparation, Deep Summer Ploughing & Rotavator", "pct": 15.8},
            {"component_name": "Fertilizers (DAP, Micronutrients, Rhizobium culture)", "pct": 13.2},
            {"component_name": "Plant Protection (Helicoverpa Pheromone Traps & Spray)", "pct": 12.1},
            {"component_name": "Interculture & Manual Weedings", "pct": 21.9},
            {"component_name": "Harvesting, Threshing & Post-Harvest Bagging", "pct": 18.9},
        ],
    },
    "ONION": {
        "crop_code": "ONION",
        "alt_code": "ONION",
        "crop_name": "Rabi Onion",
        "season": "RABI",
        "operational_cost_per_ha": 88000.0,  # A2 + FL (₹/ha)
        "total_cost_per_ha": 132000.0,       # C2 Comprehensive (₹/ha)
        "yield_min_ha": 18.0,                # Tonnes/ha
        "yield_expected_ha": 21.0,
        "yield_max_ha": 24.0,
        "yield_unit": "TONNE",
        "source_org": "ICAR-DOGR & MPKV Rahuri",
        "source_ref": "ICAR-DOGR Technical Bulletin No. 22 & MPKV Package of Practices",
        "cost_components": [
            {"component_name": "Nursery Raising, Seed Cost & Raised Beds", "pct": 15.9},
            {"component_name": "Land Preparation & Field Layout", "pct": 9.1},
            {"component_name": "Fertilizers, FYM & Micronutrient Complex", "pct": 20.5},
            {"component_name": "Drip Irrigation Maintenance & Fertigation Turns", "pct": 11.4},
            {"component_name": "Thrips & Purple Blotch Pest Management", "pct": 11.4},
            {"component_name": "Transplanting & Manual Weeding Operations", "pct": 18.2},
            {"component_name": "Harvesting, Curing, Grading & Mandi Transport", "pct": 13.6},
        ],
    },
    "WHEAT": {
        "crop_code": "WHEAT",
        "alt_code": "WHEAT",
        "crop_name": "Wheat",
        "season": "RABI",
        "operational_cost_per_ha": 29500.0,  # A2 + FL
        "total_cost_per_ha": 46000.0,        # C2
        "yield_min_ha": 2.5,                 # Tonnes/ha
        "yield_expected_ha": 3.0,
        "yield_max_ha": 3.5,
        "yield_unit": "TONNE",
        "source_org": "CACP & MPKV Rahuri",
        "source_ref": "CACP Comprehensive Scheme (Peninsular Zone Irrigated Wheat)",
        "cost_components": [
            {"component_name": "Certified Seed (Netravati/Phule Samadhan)", "pct": 13.6},
            {"component_name": "Land Preparation & Sowing Equipment", "pct": 15.3},
            {"component_name": "Balanced NPK Fertilizers & Zinc Application", "pct": 22.0},
            {"component_name": "Irrigation Energy & Water Application (5 Turns)", "pct": 13.6},
            {"component_name": "Weedicide & Crop Protection", "pct": 8.5},
            {"component_name": "Manual Interculture Operations", "pct": 11.9},
            {"component_name": "Combine Harvesting, Threshing & Cleaning", "pct": 15.3},
        ],
    },
    "MAIZE": {
        "crop_code": "MAIZE",
        "alt_code": "MAIZE",
        "crop_name": "Rabi Maize",
        "season": "RABI",
        "operational_cost_per_ha": 32000.0,  # A2 + FL
        "total_cost_per_ha": 49000.0,        # C2
        "yield_min_ha": 4.5,                 # Tonnes/ha
        "yield_expected_ha": 5.2,
        "yield_max_ha": 6.0,
        "yield_unit": "TONNE",
        "source_org": "MPKV Rahuri & CACP",
        "source_ref": "MPKV Rabi Maize Package of Practices & Directorate of Economics & Statistics",
        "cost_components": [
            {"component_name": "Hybrid Seed (Single Cross Hybrids)", "pct": 17.2},
            {"component_name": "Land Preparation & Ridge-Furrow Layout", "pct": 14.1},
            {"component_name": "Heavy Nitrogen & Potash Fertilizer Split", "pct": 25.0},
            {"component_name": "Irrigation Operations (5 Turns)", "pct": 14.1},
            {"component_name": "Fall Armyworm Integrated Pest Control", "pct": 10.9},
            {"component_name": "Cob Harvesting, Mechanical Shelling & Drying", "pct": 18.8},
        ],
    },
    "SUGARCANE": {
        "crop_code": "SUGARCANE",
        "alt_code": "SUGARCANE",
        "crop_name": "Sugarcane",
        "season": "ANNUAL",
        "operational_cost_per_ha": 118000.0, # A2 + FL
        "total_cost_per_ha": 175000.0,       # C2
        "yield_min_ha": 85.0,                # Tonnes/ha
        "yield_expected_ha": 100.0,
        "yield_max_ha": 115.0,
        "yield_unit": "TONNE",
        "source_org": "Vasantdada Sugar Institute & CACP",
        "source_ref": "VSI Manjari Sugarcane Agronomy Manual & CACP Sugarcane Price Reports",
        "cost_components": [
            {"component_name": "Certified Seed Cane Setts (Co 86032 / CoM 0265)", "pct": 18.6},
            {"component_name": "Deep Ploughing, Subsoiling & Deep Furrows", "pct": 10.2},
            {"component_name": "Organic Manures & Comprehensive NPK Split Dose", "pct": 23.7},
            {"component_name": "Perennial Irrigation Operations (25-30 Turns)", "pct": 20.3},
            {"component_name": "Earthing-Up, Weeding & Trash Mulching", "pct": 10.2},
            {"component_name": "Cane Cutting, Field Haulage & Sugar Mill Transport", "pct": 16.9},
        ],
    },
    "SOYBEAN": {
        "crop_code": "SOYBEAN",
        "alt_code": "SOYBEAN",
        "crop_name": "Soybean",
        "season": "KHARIF",
        "operational_cost_per_ha": 27500.0,  # A2 + FL
        "total_cost_per_ha": 41000.0,        # C2
        "yield_min_ha": 1.5,                 # Tonnes/ha
        "yield_expected_ha": 1.75,
        "yield_max_ha": 2.0,
        "yield_unit": "TONNE",
        "source_org": "CACP & ICAR-IISR Indore",
        "source_ref": "CACP Comprehensive Scheme (Maharashtra Soybean) & ICAR-IISR Bulletin 34",
        "cost_components": [
            {"component_name": "Certified Seed (JS 335 / Phule Sangam)", "pct": 21.8},
            {"component_name": "Land Preparation & Broad Bed Furrow (BBF)", "pct": 15.3},
            {"component_name": "Basal Fertilizers & Rhizobium / PSB Inoculation", "pct": 16.4},
            {"component_name": "Pre-emergence Weed Control & Chemical Sprays", "pct": 13.8},
            {"component_name": "Girdle Beetle & Spodoptera Pest Control", "pct": 12.7},
            {"component_name": "Mechanical Harvesting & Threshing", "pct": 20.0},
        ],
    },
    "TUR": {
        "crop_code": "TUR",
        "alt_code": "TUR",
        "crop_name": "Pigeon Pea",
        "season": "KHARIF",
        "operational_cost_per_ha": 29000.0,  # A2 + FL
        "total_cost_per_ha": 43000.0,        # C2
        "yield_min_ha": 1.0,                 # Tonnes/ha
        "yield_expected_ha": 1.25,
        "yield_max_ha": 1.5,
        "yield_unit": "TONNE",
        "source_org": "CACP & MPKV Rahuri",
        "source_ref": "CACP Comprehensive Scheme (Maharashtra Pulses) & MPKV Pulses Technology",
        "cost_components": [
            {"component_name": "Hybrid/Certified Seeds (Vipula / Rajeshwari)", "pct": 15.5},
            {"component_name": "Deep Summer Ploughing & Ridge Furrows", "pct": 15.5},
            {"component_name": "Basal DAP, Zinc Sulphate & Biofertilizers", "pct": 17.2},
            {"component_name": "Interculture, Manual Hoeing & Weedings", "pct": 19.0},
            {"component_name": "Pod Borer & Plume Moth Integrated Management", "pct": 15.5},
            {"component_name": "Harvesting, Pod Beating & Seed Cleaning", "pct": 17.2},
        ],
    },
    "COTTON": {
        "crop_code": "COTTON",
        "alt_code": "COTTON",
        "crop_name": "Cotton",
        "season": "KHARIF",
        "operational_cost_per_ha": 45000.0,  # A2 + FL
        "total_cost_per_ha": 68000.0,        # C2
        "yield_min_ha": 1.4,                 # Tonnes/ha (Seed cotton)
        "yield_expected_ha": 1.65,
        "yield_max_ha": 2.0,
        "yield_unit": "TONNE",
        "source_org": "CACP & ICAR-CICR Nagpur",
        "source_ref": "CACP Kharif Price Policy & ICAR-CICR Cotton Economics Bulletin",
        "cost_components": [
            {"component_name": "Certified Bt Cotton Hybrid Seeds", "pct": 15.6},
            {"component_name": "Land Preparation, Deep Ploughing & Bed Formation", "pct": 13.3},
            {"component_name": "Balanced NPK Fertilizers & Foliar Nutrition", "pct": 20.0},
            {"component_name": "Sucking Pest & Pink Bollworm Resistance Control", "pct": 15.6},
            {"component_name": "Interculture, Dibbling & Hand Weedings", "pct": 13.3},
            {"component_name": "Multi-Stage Manual Cotton Picking Rounds (4-5 rounds)", "pct": 22.2},
        ],
    },
    "TOMATO": {
        "crop_code": "TOMATO",
        "alt_code": "TOMATO",
        "crop_name": "Hybrid Tomato",
        "season": "RABI",
        "operational_cost_per_ha": 95000.0,
        "total_cost_per_ha": 142000.0,
        "yield_min_ha": 28.0,
        "yield_expected_ha": 34.0,
        "yield_max_ha": 40.0,
        "yield_unit": "TONNE",
        "source_org": "MPKV Rahuri & CACP",
        "source_ref": "MPKV Vegetable Package of Practices",
        "cost_components": [
            {"component_name": "Hybrid Seedlings Pro-tray Nursery Raising", "pct": 24.7},
            {"component_name": "Land Preparation, Raised Beds & Plastic Mulch", "pct": 22.4},
            {"component_name": "Trellis Bamboo Staking & Wire Support", "pct": 27.6},
            {"component_name": "Drip Fertigation & Water Soluble NPK", "pct": 28.4},
            {"component_name": "Integrated Pest & Early/Late Blight Control", "pct": 20.9},
            {"component_name": "Multi-harvest Picking, Sorting & Crating", "pct": 25.4},
        ],
    },
    "POMEGRANATE": {
        "crop_code": "POMEGRANATE",
        "alt_code": "POMEGRANATE",
        "crop_name": "Bhagwa Pomegranate",
        "season": "ANNUAL",
        "operational_cost_per_ha": 145000.0,
        "total_cost_per_ha": 220000.0,
        "yield_min_ha": 9.0,
        "yield_expected_ha": 12.0,
        "yield_max_ha": 15.0,
        "yield_unit": "TONNE",
        "source_org": "ICAR-NRCP Solapur & MPKV Rahuri",
        "source_ref": "NRCP Research Technical Bulletin",
        "cost_components": [
            {"component_name": "Tissue Culture Air-Layered Saplings", "pct": 18.0},
            {"component_name": "Pit Excavation, Organic Manuring & Basal Dosage", "pct": 15.0},
            {"component_name": "Bacterial Blight & Wilt Management Protocols", "pct": 25.0},
            {"component_name": "Bahar Treatment Regulation & Defoliation", "pct": 14.0},
            {"component_name": "Drip Fertigation & Micro-sprinkler Operations", "pct": 12.0},
            {"component_name": "Export-Grade Fruit Harvesting, Bagging & Grading", "pct": 16.0},
        ],
    },
    "BANANA": {
        "crop_code": "BANANA",
        "alt_code": "BANANA",
        "crop_name": "Grand Naine Banana",
        "season": "ANNUAL",
        "operational_cost_per_ha": 135000.0,
        "total_cost_per_ha": 195000.0,
        "yield_min_ha": 55.0,
        "yield_expected_ha": 65.0,
        "yield_max_ha": 75.0,
        "yield_unit": "TONNE",
        "source_org": "NRCB & Jain Irrigation R&D Jalgaon",
        "source_ref": "NRCB Jalgaon Commercial Cultivation Manual",
        "cost_components": [
            {"component_name": "Secondary Hardened Tissue Culture Plants", "pct": 22.0},
            {"component_name": "Deep Ploughing, Bed Layout & Drip Installation", "pct": 14.0},
            {"component_name": "Intensive Potash & Nitrogen Fertigation Regimen", "pct": 26.0},
            {"component_name": "Desuckering, De-naveling & Bunch Sleeving", "pct": 12.0},
            {"component_name": "Sigatoka Leaf Spot & Nematode Control", "pct": 10.0},
            {"component_name": "Bunch Harvesting, Dehanding & Foam Packing", "pct": 16.0},
        ],
    },
}


class CropDecisionService:
    """
    Core Decision Engine integrating Field Suitability, Crop Calendars,
    Market Price Forecasts, and Cultivation Economics for Maharashtra crops.
    """

    def ensure_seed_cost_estimates(self, db: Session):
        """Populates baseline CropCostEstimate records in database if empty."""
        try:
            existing = db.scalar(select(CropCostEstimate).limit(1))
            if existing:
                return

            commodities = {c.code.upper(): c.id for c in db.query(Commodity).all()}
            # Also map GRAM <-> CHANA
            if "GRAM" in commodities and "CHANA" not in commodities:
                commodities["CHANA"] = commodities["GRAM"]

            # Lookup Pune district
            pune_dist = db.scalar(select(District).filter(District.name.ilike("%pune%")))
            dist_id = pune_dist.id if pune_dist else 1

            for code, data in VERIFIED_COST_AND_YIELD_BENCHMARKS.items():
                comm_id = commodities.get(code) or commodities.get(data.get("alt_code", ""))
                if not comm_id:
                    continue

                est = CropCostEstimate(
                    commodity_id=comm_id,
                    district_id=dist_id,
                    taluka_id=None,
                    field_id=None,
                    farmer_id=None,
                    season=data["season"],
                    area=1.0,
                    area_unit="HECTARE",
                    cost_breakdown={
                        "operational_cost_per_ha": data["operational_cost_per_ha"],
                        "total_cost_per_ha": data["total_cost_per_ha"],
                        "components": data["cost_components"],
                    },
                    estimated_cost_per_unit_area=data["operational_cost_per_ha"],
                    estimated_yield_min=data["yield_min_ha"],
                    estimated_yield_expected=data["yield_expected_ha"],
                    estimated_yield_max=data["yield_max_ha"],
                    yield_unit="TONNE_PER_HECTARE",
                    risk_level="MEDIUM",
                    assumptions=f"Verified CACP Comprehensive Scheme & MPKV Rahuri benchmarks (1 ha Vertisol basis)",
                    source_reference=f"{data['source_org']} — {data['source_ref']}",
                    calculation_version=DECISION_ENGINE_VERSION,
                    estimate_status="ESTIMATED",
                )
                db.add(est)

            db.commit()
            logger.info("Successfully seeded baseline CropCostEstimate records into database.")
        except Exception as e:
            db.rollback()
            logger.warning(f"Error seeding CropCostEstimate records: {e}")

    def calculate_financials(
        self,
        crop_code: str,
        area_acres: float,
        price_modal: Optional[float] = None,
        price_lower: Optional[float] = None,
        price_upper: Optional[float] = None,
        price_source_type: str = "NOT_AVAILABLE",
        forecast_period: Optional[str] = None,
    ) -> CropFinancialAnalysis:
        """
        Calculates cultivation costs, expected gross revenue, and net return scenarios.
        Uses verified CACP/MPKV benchmarks scaled to per-acre, per-ha, and field total.
        Never labels gross revenue as profit.
        """
        benchmark = VERIFIED_COST_AND_YIELD_BENCHMARKS.get(crop_code)
        if not benchmark:
            # Check alternative code e.g. GRAM vs CHANA
            for b in VERIFIED_COST_AND_YIELD_BENCHMARKS.values():
                if b.get("alt_code") == crop_code or b.get("crop_code") == crop_code:
                    benchmark = b
                    break

        if not benchmark:
            return CropFinancialAnalysis(
                is_available=False,
                unavailability_reason="No verified cultivation cost or yield benchmarks available for this crop in Maharashtra database.",
                cost_breakdown=None,
                yield_benchmark=None,
                central_scenario=None,
                conservative_scenario=None,
                optimistic_scenario=None,
                price_source_type=price_source_type,
                assumed_price_modal=None,
                forecast_target_period=forecast_period,
                disclaimer="Financial calculations unavailable due to missing agronomic cost benchmarks.",
            )

        # 1. Cost Calculations
        op_cost_ha = benchmark["operational_cost_per_ha"]
        total_cost_ha = benchmark["total_cost_per_ha"]
        op_cost_acre = round(op_cost_ha * ACRE_TO_HA_RATIO, 2)
        total_cost_acre = round(total_cost_ha * ACRE_TO_HA_RATIO, 2)

        components: List[CostComponentItem] = []
        for c in benchmark.get("cost_components", []):
            amt_ha = round((c["pct"] / 100.0) * op_cost_ha, 2)
            amt_acre = round(amt_ha * ACRE_TO_HA_RATIO, 2)
            components.append(
                CostComponentItem(
                    component_name=c["component_name"],
                    amount_per_ha=amt_ha,
                    amount_per_acre=amt_acre,
                    percentage_of_operational=c["pct"],
                    notes=None,
                )
            )

        cost_breakdown = CultivationCostBreakdown(
            operational_cost_per_ha=op_cost_ha,
            operational_cost_per_acre=op_cost_acre,
            total_cost_per_ha=total_cost_ha,
            total_cost_per_acre=total_cost_acre,
            components=components,
            source_reference=benchmark["source_ref"],
            source_organization=benchmark["source_org"],
            benchmark_year=2025,
        )

        # 2. Yield Calculations
        y_min_ha = benchmark["yield_min_ha"]
        y_exp_ha = benchmark["yield_expected_ha"]
        y_max_ha = benchmark["yield_max_ha"]
        y_min_acre = round(y_min_ha * ACRE_TO_HA_RATIO, 2)
        y_exp_acre = round(y_exp_ha * ACRE_TO_HA_RATIO, 2)
        y_max_acre = round(y_max_ha * ACRE_TO_HA_RATIO, 2)

        yield_benchmark = YieldEstimateBenchmark(
            yield_min_per_ha=y_min_ha,
            yield_expected_per_ha=y_exp_ha,
            yield_max_per_ha=y_max_ha,
            yield_min_per_acre=y_min_acre,
            yield_expected_per_acre=y_exp_acre,
            yield_max_per_acre=y_max_acre,
            yield_unit=benchmark.get("yield_unit", "TONNE"),
            source_reference=benchmark["source_ref"],
        )

        # If price is unavailable, we still present costs and yield benchmarks,
        # but mark revenue and net return scenarios as unavailable rather than fabricating.
        if price_modal is None or price_modal <= 0:
            return CropFinancialAnalysis(
                is_available=True,
                unavailability_reason="Cultivation costs and yield benchmarks available, but harvest-period price forecast is unavailable.",
                cost_breakdown=cost_breakdown,
                yield_benchmark=yield_benchmark,
                central_scenario=None,
                conservative_scenario=None,
                optimistic_scenario=None,
                price_source_type=price_source_type,
                assumed_price_modal=None,
                forecast_target_period=forecast_period,
                disclaimer="Gross revenue and net return estimates withheld until verified market price forecast is available.",
            )

        # 3. Financial Scenarios
        p_central = float(price_modal)
        p_low = float(price_lower) if price_lower is not None and price_lower > 0 else round(p_central * 0.88, 2)
        p_high = float(price_upper) if price_upper is not None and price_upper > 0 else round(p_central * 1.12, 2)

        # Parcel scaling
        field_ha = area_acres * ACRE_TO_HA_RATIO
        op_cost_field = round(op_cost_acre * area_acres, 2)
        total_cost_field = round(total_cost_acre * area_acres, 2)

        def make_scenario(name: str, label: str, price: float, y_acre: float, y_ha: float) -> FinancialScenarioResult:
            rev_acre = round(y_acre * price, 2)
            rev_ha = round(y_ha * price, 2)
            rev_field = round(rev_acre * area_acres, 2)

            net_op_acre = round(rev_acre - op_cost_acre, 2)
            net_op_ha = round(rev_ha - op_cost_ha, 2)
            net_op_field = round(rev_field - op_cost_field, 2)

            net_tot_acre = round(rev_acre - total_cost_acre, 2)
            net_tot_ha = round(rev_ha - total_cost_ha, 2)
            net_tot_field = round(rev_field - total_cost_field, 2)

            return FinancialScenarioResult(
                scenario_name=name,
                scenario_label=label,
                assumed_price_per_unit=price,
                price_unit="RS_PER_TONNE",
                assumed_yield_per_acre=y_acre,
                assumed_yield_per_ha=y_ha,
                gross_revenue_per_acre=rev_acre,
                operational_cost_per_acre=op_cost_acre,
                total_cost_per_acre=total_cost_acre,
                net_return_operational_per_acre=net_op_acre,
                net_return_total_per_acre=net_tot_acre,
                gross_revenue_per_ha=rev_ha,
                operational_cost_per_ha=op_cost_ha,
                total_cost_per_ha=total_cost_ha,
                net_return_operational_per_ha=net_op_ha,
                net_return_total_per_ha=net_tot_ha,
                field_area_evaluated=area_acres,
                field_area_unit="ACRE",
                gross_revenue_field_total=rev_field,
                operational_cost_field_total=op_cost_field,
                total_cost_field_total=total_cost_field,
                net_return_operational_field_total=net_op_field,
                net_return_total_field_total=net_tot_field,
                is_profitable_operational=(net_op_acre > 0),
                is_profitable_total=(net_tot_acre > 0),
            )

        central_scenario = make_scenario("CENTRAL", "Central Estimate (Expected Yield × Modal Forecast Price)", p_central, y_exp_acre, y_exp_ha)
        conservative_scenario = make_scenario("CONSERVATIVE_LOW", "Conservative Scenario (Lower Yield × Lower Price Bound)", p_low, y_min_acre, y_min_ha)
        optimistic_scenario = make_scenario("OPTIMISTIC_HIGH", "Optimistic Scenario (Upper Yield × Upper Price Bound)", p_high, y_max_acre, y_max_ha)

        return CropFinancialAnalysis(
            is_available=True,
            unavailability_reason=None,
            cost_breakdown=cost_breakdown,
            yield_benchmark=yield_benchmark,
            central_scenario=central_scenario,
            conservative_scenario=conservative_scenario,
            optimistic_scenario=optimistic_scenario,
            price_source_type=price_source_type,
            assumed_price_modal=p_central,
            price_unit="RS_PER_TONNE",
            forecast_target_period=forecast_period,
            disclaimer="Scenario analysis based on CACP/MPKV cultivation costs and time-series price forecasts. Not a guaranteed return.",
        )

    def evaluate_field_crop_decision(
        self,
        db: Session,
        field_identifier: str,
        planning_date: Optional[date] = None,
        planning_horizon: str = "IMMEDIATE_15_DAYS",
        planning_season: str = "RABI",
        market_id: Optional[int] = None,
        exclude_crops: Optional[Iterable[str]] = None,
        polygon_coords: Optional[List[List[float]]] = None,
    ) -> FieldCropDecisionResponse:
        """
        Executes complete multi-criteria decision assessment for all candidate crops
        on the selected farmer field parcel.
        """
        eval_date = planning_date or date.today()
        self.ensure_seed_cost_estimates(db)
        crop_calendar_service.ensure_seed_calendars(db)

        # 1. Execute Phase 8 Field Suitability Assessment (unified with GIS Crop Suitability Engine)
        suitability_resp = crop_suitability_service.evaluate_field_crop_suitability(
            db=db,
            field_identifier=field_identifier,
            evaluation_date=eval_date,
            planning_season=planning_season,
            polygon_coords=polygon_coords,
        )
        field_summary = suitability_resp.field_summary
        area_acres = field_summary.area_acres or 2.48
        area_ha = field_summary.area_ha or round(area_acres * ACRE_TO_HA_RATIO, 2)

        # 2. Get Phase 7 Crop Calendars
        calendars = db.query(CropCalendar).filter(CropCalendar.is_active == True).all()
        cal_by_comm_id = {c.commodity_id: c for c in calendars}

        # 3. Resolve Market APMC
        if not market_id:
            baramati = db.scalar(select(MarketApmc).filter(MarketApmc.name.ilike("%baramati%")))
            market_id = baramati.id if baramati else 1

        # 4. Forecaster Engine
        forecaster = MarketForecastingEngine(db)

        # 5. Evaluate each candidate crop from Phase 8 assessment
        evaluated_decision_crops: List[CropDecisionItem] = []

        # Index suitability items by crop_code
        suit_by_code = {item.crop_code: item for item in suitability_resp.crops}

        # Index registered commodities
        commodities = db.query(Commodity).filter(Commodity.is_active == True).all()
        comm_map = {c.code.upper(): c for c in commodities}

        excluded_set = {c.upper() for c in exclude_crops} if exclude_crops else set()

        for crop_code, crop_info in AGRONOMIC_CROP_CRITERIA.items():
            if crop_code.upper() in excluded_set or crop_info.get("crop_code", "").upper() in excluded_set:
                continue

            comm_obj = comm_map.get(crop_code)
            if not comm_obj and crop_code == "CHANA":
                comm_obj = comm_map.get("GRAM")

            comm_id = comm_obj.id if comm_obj else 0
            suit_item = suit_by_code.get(crop_code)

            # A. Sowing Window & Harvest Calculation
            cal = cal_by_comm_id.get(comm_id) if comm_id else None
            planting_window_status = "OFF_SEASON"
            planting_window_text = "Unrecorded in regional calendar"
            expected_harvest_text = "Unrecorded"
            h_start: Optional[date] = None
            h_end: Optional[date] = None
            price_modal = None
            price_lower = None
            price_upper = None
            price_source_type = "NOT_AVAILABLE"
            forecast_period_str = None

            if cal:
                # Check current window status
                curr_year = eval_date.year
                w_start = date(curr_year, cal.planting_window_start_month, cal.planting_window_start_day)
                w_end = date(curr_year, cal.planting_window_end_month, cal.planting_window_end_day)
                if w_end < w_start:
                    w_end = date(curr_year + 1, cal.planting_window_end_month, cal.planting_window_end_day)

                planting_window_text = f"{w_start.strftime('%b %d')} – {w_end.strftime('%b %d')}"

                # Sowing Window classification
                if w_start <= eval_date <= w_end:
                    days_left = (w_end - eval_date).days
                    if days_left <= 7:
                        planting_window_status = "CLOSING_SOON"
                    else:
                        planting_window_status = "OPTIMAL_NOW"
                elif eval_date < w_start:
                    days_ahead = (w_start - eval_date).days
                    if days_ahead <= 15:
                        planting_window_status = "OPENING_SOON"
                    else:
                        planting_window_status = "OFF_SEASON"
                else:
                    planting_window_status = "OFF_SEASON"

                # Calculate harvest period
                dur_min = cal.duration_min_days or 90
                dur_max = cal.duration_max_days or 120
                h_start = eval_date + timedelta(days=dur_min)
                h_end = eval_date + timedelta(days=dur_max)
                expected_harvest_text = f"{h_start.strftime('%b %d, %Y')} – {h_end.strftime('%b %d, %Y')} ({dur_min}–{dur_max} days)"

                # B. Harvest-Period Price Forecast Link
                if comm_id:
                    horizon_days = max(7, (h_start - eval_date).days)
                    try:
                        fc_res = forecaster.generate_forecast(
                            commodity_id=comm_id,
                            market_id=market_id,
                            horizon_days=horizon_days,
                            target_date=h_start,
                            persist=False,
                        )
                        if fc_res.status in ("PUBLISHED", "EXPERIMENTAL") and fc_res.predicted_modal_price is not None:
                            price_modal = fc_res.predicted_modal_price
                            price_lower = fc_res.lower_uncertainty_bound
                            price_upper = fc_res.upper_uncertainty_bound
                            price_source_type = "FORECAST_MODAL"
                            forecast_period_str = f"{fc_res.target_period_start} to {fc_res.target_period_end}"
                    except Exception as e:
                        logger.debug(f"Forecast error for crop {crop_code}: {e}")

            # Live Pune APMC Mandi Price Lookup (ApmcDailyMarketPrice table)
            apmc_row = db.scalar(
                select(ApmcDailyMarketPrice)
                .filter(
                    or_(
                        ApmcDailyMarketPrice.commodity_code == crop_code.upper(),
                        ApmcDailyMarketPrice.commodity_name.ilike(f"%{crop_code}%"),
                    )
                )
                .order_by(ApmcDailyMarketPrice.market_date.desc(), ApmcDailyMarketPrice.id.desc())
                .limit(1)
            )
            apmc_live_rate: Optional[Dict[str, Any]] = None
            apmc_is_per_tonne = False
            if apmc_row:
                unit_txt = str(apmc_row.unit or "")
                apmc_is_per_tonne = ("टन" in unit_txt) or ("TON" in unit_txt.upper()) or crop_code.upper() == "SUGARCANE"
                apmc_live_rate = {
                    "commodity_code": apmc_row.commodity_code or crop_code.upper(),
                    "commodity_name": apmc_row.commodity_name,
                    "original_commodity_name": apmc_row.original_commodity_name,
                    "market_name": apmc_row.market_name,
                    "market_date": apmc_row.market_date.isoformat() if apmc_row.market_date else None,
                    "unit": apmc_row.unit,
                    "minimum_price": apmc_row.minimum_price,
                    "maximum_price": apmc_row.maximum_price,
                    "average_price": apmc_row.average_price,
                    "arrival_quantity": apmc_row.arrival_quantity,
                    "source_url": apmc_row.source_url,
                }

            # Fallback to latest verified Mandi observation or live Pune APMC rate if time-series forecast unavailable
            price_scale = 10.0
            if price_modal is None and comm_id:
                obs = db.scalar(
                    select(MarketPriceObservation)
                    .filter(MarketPriceObservation.commodity_id == comm_id)
                    .order_by(MarketPriceObservation.observation_date.desc(), MarketPriceObservation.id.desc())
                    .limit(1)
                )
                if obs and obs.modal_price and obs.modal_price > 0:
                    price_modal = float(obs.modal_price)
                    price_lower = float(obs.min_price) if obs.min_price else round(price_modal * 0.9, 2)
                    price_upper = float(obs.max_price) if obs.max_price else round(price_modal * 1.1, 2)
                    price_source_type = "APMC_PUNE_DAILY_OBSERVED"
                    forecast_period_str = f"Live APMC Pune ({obs.observation_date})"
                    if obs.price_unit and ("TON" in obs.price_unit.upper()):
                        price_scale = 1.0
                elif apmc_row and apmc_row.average_price and apmc_row.average_price > 0:
                    price_modal = float(apmc_row.average_price)
                    price_lower = float(apmc_row.minimum_price) if apmc_row.minimum_price else round(price_modal * 0.88, 2)
                    price_upper = float(apmc_row.maximum_price) if apmc_row.maximum_price else round(price_modal * 1.12, 2)
                    price_source_type = "APMC_PUNE_DAILY_OBSERVED"
                    forecast_period_str = f"Live APMC Pune ({apmc_row.market_date})"
                    if apmc_is_per_tonne:
                        price_scale = 1.0

            # C. Financial Return Analysis
            # Scale Rs/Quintal -> Rs/Tonne (* 10) unless source rate is already Rs/Tonne (e.g. Sugarcane FRP ~3400/Tonne)
            if crop_code.upper() == "SUGARCANE" and price_modal is not None and price_modal > 1000.0:
                price_scale = 1.0
            scaled_modal = round(price_modal * price_scale, 2) if price_modal is not None else None
            scaled_lower = round(price_lower * price_scale, 2) if price_lower is not None else None
            scaled_upper = round(price_upper * price_scale, 2) if price_upper is not None else None

            financials = self.calculate_financials(
                crop_code=crop_code,
                area_acres=area_acres,
                price_modal=scaled_modal,
                price_lower=scaled_lower,
                price_upper=scaled_upper,
                price_source_type=price_source_type,
                forecast_period=forecast_period_str,
            )
            if apmc_live_rate:
                financials.apmc_live_rate = apmc_live_rate

            # D. Multi-Criteria Decision Tier Synthesis
            # Hard constraints: Soil Potential Constraint / GIS class N takes absolute precedence over revenue!
            suit_status = suit_item.overall_status if suit_item else "INSUFFICIENT_DATA"
            gis_class = suit_item.gis_suitability_class if suit_item else None
            gis_score = suit_item.gis_suitability_score if suit_item else None
            gis_label_en = suit_item.gis_class_label_en if suit_item else None
            gis_label_mr = suit_item.gis_class_label_mr if suit_item else None
            if gis_class and gis_score is not None:
                suit_summary = f"{gis_class}: {gis_label_en} ({gis_score:.1f}%)"
            else:
                suit_summary = suit_item.overall_status_label if suit_item else "Insufficient data"
            constraints = list(suit_item.identified_constraints) if suit_item else []
            missing = list(suit_item.missing_parameters) if suit_item else []
            gis_limiting_list = [
                f"{r.criterion_name}: {r.evaluated_value} {r.unit} ({r.status})"
                for r in (suit_item.criteria_results if suit_item else [])
                if r.status in ("MARGINAL", "UNSUITABLE") and r.evaluated_value is not None
            ]

            # Water and labor
            water_req = crop_info.get("water_requirement", "MEDIUM")
            labor_req = "MODERATE"
            if water_req == "VERY_HIGH" or crop_code in ("ONION", "COTTON"):
                labor_req = "INTENSIVE"

            # Determine Tier and Risk
            contributing: List[str] = []
            tier = "INSUFFICIENT_DATA"
            tier_label = "Insufficient Evidence"
            priority = 5
            risk_level = "MODERATE"
            risk_summary = ""
            explanation = ""
            guidance = ""

            if suitability_resp.overall_field_readiness == "INSUFFICIENT_DATA":
                tier = "INSUFFICIENT_DATA"
                tier_label = "Insufficient Field Data"
                priority = 5
                risk_level = "UNKNOWN"
                risk_summary = "Missing primary diagnostic soil test parameters."
                explanation = f"Assessment cannot be finalized for {crop_info['crop_name']} because fundamental soil test parameters (pH, EC) are unrecorded for this parcel."
                guidance = "Obtain an official certified soil laboratory test report to evaluate agronomic compatibility."
            elif suit_status == "POTENTIAL_CONSTRAINT" or gis_class == "N":
                tier = "CONSTRAINED"
                tier_label = "Agronomic Soil Constraint Identified"
                priority = 4
                risk_level = "HIGH_CONSTRAINT"
                risk_summary = f"Severe agronomic constraint: {'; '.join(constraints)}"
                explanation = (
                    f"{crop_info['crop_name']} is NOT recommended for this parcel due to physiological limitations. "
                    f"Identified constraint(s): {'; '.join(constraints)}. "
                    "Economic projections, even if seemingly high, cannot overcome this biological soil barrier."
                )
                guidance = "Select an alternative tolerant crop or apply specific soil reclamation amendments before planting."
            elif planting_window_status == "OFF_SEASON" and planning_horizon == "IMMEDIATE_15_DAYS":
                tier = "OFF_SEASON"
                tier_label = "Off-Season for Immediate Horizon"
                priority = 3
                risk_level = "MODERATE"
                risk_summary = f"Outside active sowing window (Recommended sowing: {planting_window_text})."
                explanation = (
                    f"{crop_info['crop_name']} is edaphically {suit_summary} for this soil, but the current date "
                    f"({eval_date.strftime('%b %d')}) is outside the university-verified sowing window ({planting_window_text})."
                )
                guidance = "Plan this crop for its upcoming seasonal window or switch to an active season crop."
            elif (
                (
                    suit_status == "PRELIMINARY_SUITABLE"
                    or (suit_status == "CONDITIONAL_SUITABILITY" and water_req == "LOW" and not constraints)
                    or (gis_class == "S1" and not constraints)
                )
                and planting_window_status != "OFF_SEASON"
            ):
                tier = "RECOMMENDED"
                tier_label = "Recommended Suitable Option"
                priority = 1
                risk_level = "LOW"
                contributing.append(f"Crop Suitability: {suit_summary}")
                contributing.append(f"Sowing window is {planting_window_status.replace('_', ' ').title()}")
                if financials.central_scenario and financials.central_scenario.net_return_operational_per_acre:
                    contributing.append(f"Estimated net return: ₹{financials.central_scenario.net_return_operational_per_acre:,.0f}/acre (operational)")
                risk_summary = (
                    "Highly suitable soil; sowing window closing soon — act promptly."
                    if planting_window_status == "CLOSING_SOON"
                    else "Low edaphic risk. Timing is optimal for planting."
                )
                explanation = (
                    f"Crop suitability ({suit_summary}) strongly supports {crop_info['crop_name']}. Soil parameters are well suited "
                    f"and the planting window ({planting_window_text}) is currently active ({planting_window_status.replace('_', ' ').lower()})."
                )
                guidance = "Verify local seed availability (certified variety) and ensure recommended nutrient management."
            else:
                # Conditional suitability: marginal soil parameter (S2/S3) or off-season seasonal horizon
                tier = "CONDITIONALLY_SUITABLE"
                tier_label = "Conditionally Suitable — Soil Care Needed"
                priority = 2
                risk_level = "MODERATE"
                cond_factors = []
                if gis_limiting_list:
                    cond_factors.append(f"Marginal soil factor(s): {', '.join(gis_limiting_list)}")
                elif suit_status == "CONDITIONAL_SUITABILITY":
                    cond_factors.append("One or more soil properties in S2/S3 marginal range")
                if planting_window_status == "CLOSING_SOON":
                    cond_factors.append("Sowing window closing soon")
                elif planting_window_status == "OFF_SEASON":
                    cond_factors.append(f"Plan for sowing window ({planting_window_text})")
                if not cond_factors:
                    cond_factors.append("Standard soil and organic matter management advised")

                risk_summary = f"Management attention needed: {'; '.join(cond_factors)}."
                explanation = (
                    f"{crop_info['crop_name']} ({suit_summary}) is viable on this parcel with targeted soil care. "
                    f"Key considerations: {'; '.join(cond_factors)}."
                )
                guidance = "Follow balanced fertilizer and organic matter management for optimal yield."

            # Append evaluated crop item
            item = CropDecisionItem(
                crop_id=comm_id,
                crop_code=crop_code,
                crop_name=crop_info["crop_name"],
                crop_name_mr=crop_info["crop_name_mr"],
                category=crop_info["category"],
                season=crop_info["season"],
                decision_tier=tier,
                decision_tier_label=tier_label,
                rank_priority=priority,
                suitability_status=suit_status,
                suitability_summary=suit_summary,
                planting_window_status=planting_window_status,
                planting_window_text=planting_window_text,
                expected_harvest_text=expected_harvest_text,
                harvest_window_start=h_start,
                harvest_window_end=h_end,
                water_requirement=water_req,
                labor_intensity=labor_req,
                risk_level=risk_level,
                risk_summary=risk_summary,
                financials=financials,
                identified_constraints=constraints,
                missing_evidence=missing,
                contributing_factors=contributing,
                explanation=explanation,
                recommendation_guidance=guidance,
                agronomic_sources=crop_info.get("sources", []),
                gis_suitability_class=gis_class,
                gis_suitability_score=gis_score,
                gis_class_label_en=gis_label_en,
                gis_class_label_mr=gis_label_mr,
                gis_limiting_factors=gis_limiting_list,
            )
            evaluated_decision_crops.append(item)

        # 6. Multi-Factor Sorting
        # Primary: Tier Priority (1: RECOMMENDED, 2: CONDITIONAL, 3: OFF_SEASON, 4: CONSTRAINED, 5: INSUFFICIENT)
        # Secondary: Estimated Net Return per acre (descending), if available
        def sort_key(crop: CropDecisionItem):
            net_val = -999999.0
            if crop.financials and crop.financials.central_scenario and crop.financials.central_scenario.net_return_operational_per_acre is not None:
                net_val = crop.financials.central_scenario.net_return_operational_per_acre
            return (crop.rank_priority, -net_val)

        evaluated_decision_crops.sort(key=sort_key)

        # 7. Tier summary counts
        rec_count = sum(1 for c in evaluated_decision_crops if c.decision_tier == "RECOMMENDED")
        cond_count = sum(1 for c in evaluated_decision_crops if c.decision_tier == "CONDITIONALLY_SUITABLE")
        off_count = sum(1 for c in evaluated_decision_crops if c.decision_tier == "OFF_SEASON")
        con_count = sum(1 for c in evaluated_decision_crops if c.decision_tier == "CONSTRAINED")
        ins_count = sum(1 for c in evaluated_decision_crops if c.decision_tier == "INSUFFICIENT_DATA")

        # 8. Planning context schema
        soil_map_ctx = {p.parameter_key: p for p in field_summary.soil_parameters}
        plan_context = DecisionPlanningContext(
            gat_no=field_summary.gat_no,
            field_id=field_summary.field_id,
            farmer_name=field_summary.farmer_name,
            village_name=field_summary.village_name,
            taluka_name=field_summary.taluka_name,
            district_name=field_summary.district_name,
            state_name="Maharashtra",
            area_acres=area_acres,
            area_ha=area_ha,
            is_custom_polygon=field_summary.is_custom_polygon,
            planning_date=eval_date,
            planning_horizon=planning_horizon,
            selected_season=planning_season,
            soil_data_readiness=suitability_resp.overall_field_readiness,
            irrigation_status="UNKNOWN (Farmer irrigation access unverified in portal)",
            soil_ph=soil_map_ctx["ph"].value if "ph" in soil_map_ctx and soil_map_ctx["ph"].is_available else None,
            soil_ec=soil_map_ctx["ec"].value if "ec" in soil_map_ctx and soil_map_ctx["ec"].is_available else None,
            soil_texture=soil_map_ctx["soil_texture"].text_value if "soil_texture" in soil_map_ctx and soil_map_ctx["soil_texture"].is_available else None,
            discrepancies_count=len(field_summary.discrepancies_found),
        )

        # 9. Persist Decision Plan for Reproducibility & Auditing
        try:
            persisted_plan = FieldCropDecisionPlan(
                field_id=field_summary.field_id,
                farmer_id=None,
                gat_no=field_summary.gat_no,
                planning_date=eval_date,
                planning_horizon=planning_horizon,
                season=planning_season,
                area_evaluated=area_acres,
                area_unit="ACRE",
                evaluated_crops=[c.model_dump(mode="json") for c in evaluated_decision_crops],
                decision_tier_summary={
                    "recommended": rec_count,
                    "conditional": cond_count,
                    "off_season": off_count,
                    "constrained": con_count,
                    "insufficient_data": ins_count,
                },
                planning_context=plan_context.model_dump(mode="json"),
                engine_version=DECISION_ENGINE_VERSION,
                disclaimer=DISCLAIMER_PHASE_9,
            )
            db.add(persisted_plan)
            db.commit()
        except Exception as e:
            db.rollback()
            logger.debug(f"Decision plan persistence skipped: {e}")

        return FieldCropDecisionResponse(
            planning_context=plan_context,
            total_crops_evaluated=len(evaluated_decision_crops),
            recommended_count=rec_count,
            conditional_count=cond_count,
            off_season_count=off_count,
            constrained_count=con_count,
            insufficient_data_count=ins_count,
            crops=evaluated_decision_crops,
            engine_version=DECISION_ENGINE_VERSION,
            disclaimers=[
                DISCLAIMER_PHASE_9,
                "Gross Revenue is NOT profit. Operational cost (A2+FL) and Total Cost (C2) must both be evaluated.",
                "Farmer irrigation access is unverified in portal profile; on-farm water availability must be confirmed.",
            ],
            generated_at=datetime.now(timezone.utc),
        )


crop_decision_service = CropDecisionService()

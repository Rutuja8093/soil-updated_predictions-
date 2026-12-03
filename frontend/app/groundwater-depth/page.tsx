import React, { Suspense } from "react";
import type { Metadata } from "next";
import { GroundwaterDepthView } from "@/components/groundwater/GroundwaterDepthView";

export const metadata: Metadata = {
  title: "Groundwater Depth & Hydrological Forecasts | SoilPilot",
  description:
    "Gat-wise groundwater depth, DEM water-table elevation, seasonal drawdown, and 2027 LightGBM forecast scenarios for Malegaon Khurd.",
};

export default function GroundwaterDepthPage() {
  return (
    <Suspense
      fallback={
        <div className="max-w-7xl mx-auto py-16 text-center text-sm font-semibold text-text-muted">
          Loading Groundwater Depth &amp; Hydrological Forecasts...
        </div>
      }
    >
      <GroundwaterDepthView />
    </Suspense>
  );
}

/**
 * Helpers for tracking and normalizing the farmer's selected crop ("My Crop")
 * across My Farm, Crop Suitability, and Final Report modules.
 */

export interface ReportCropOption {
  crop_code: string;
  name_en: string;
  name_mr: string;
}

export const REPORT_CROPS: ReportCropOption[] = [
  { crop_code: "sugarcane", name_en: "Sugarcane (Us)", name_mr: "ऊस" },
  { crop_code: "pomegranate", name_en: "Pomegranate (Dalimb)", name_mr: "डाळिंब" },
  { crop_code: "soybean", name_en: "Soybean (Soyabean)", name_mr: "सोयाबीन" },
  { crop_code: "maize", name_en: "Maize (Maka)", name_mr: "मका" },
  { crop_code: "tomato", name_en: "Tomato", name_mr: "टोमॅटो" },
  { crop_code: "onion", name_en: "Rabi Onion (Kanda)", name_mr: "रब्बी कांदा" },
  { crop_code: "banana", name_en: "Banana (Keli)", name_mr: "केळी" },
];

const CROP_STORAGE_KEY = "soilpilot_selected_crop";

export function normalizeCropCode(rawCrop?: string | null): string | null {
  if (!rawCrop) return null;
  const val = String(rawCrop).trim().toLowerCase();
  if (!val) return null;

  if (val.includes("sugar") || val.includes("ऊस") || val === "us") return "sugarcane";
  if (val.includes("pomegran") || val.includes("dalimb") || val.includes("डाळिंब")) return "pomegranate";
  if (val.includes("soy") || val.includes("सोयाबीन")) return "soybean";
  if (val.includes("maize") || val.includes("corn") || val.includes("मका")) return "maize";
  if (val.includes("tomato") || val.includes("टोमॅटो")) return "tomato";
  if (val.includes("onion") || val.includes("kanda") || val.includes("कांदा")) return "onion";
  if (val.includes("banana") || val.includes("keli") || val.includes("केळी")) return "banana";
  return null;
}

export function getSelectedCropCode(customBoundaryCrop?: string | null, fallback: string = "sugarcane"): string {
  const fromBoundary = normalizeCropCode(customBoundaryCrop);
  if (fromBoundary) return fromBoundary;

  if (typeof window !== "undefined") {
    try {
      const stored = localStorage.getItem(CROP_STORAGE_KEY);
      const fromStorage = normalizeCropCode(stored);
      if (fromStorage) return fromStorage;
    } catch (_) {}
  }

  return fallback;
}

export function saveSelectedCropCode(rawCrop: string): string | null {
  const normalized = normalizeCropCode(rawCrop);
  if (!normalized) return null;

  if (typeof window !== "undefined") {
    try {
      localStorage.setItem(CROP_STORAGE_KEY, normalized);
      window.dispatchEvent(new CustomEvent("soilpilot_crop_changed", { detail: normalized }));
    } catch (_) {}
  }
  return normalized;
}

"use client";

import React from "react";
import { FarmerAccessForm } from "@/components/auth/FarmerAccessForm";
import { useI18n } from "@/i18n/useI18n";
import { Sprout, MapPin, Globe } from "lucide-react";

export default function LandingPage() {
  const { language, setLanguage } = useI18n();

  return (
    <div className="min-h-screen bg-[#F5F7F3] flex flex-col items-center justify-center px-4 py-8 sm:py-12">
      {/* Top Brand Bar */}
      <div className="w-full max-w-3xl flex items-center justify-between mb-5">
        <div className="flex items-center gap-2.5">
          <div className="w-10 h-10 rounded-xl bg-soil-primary flex items-center justify-center text-white shadow-xs">
            <Sprout className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-extrabold text-lg text-text-main tracking-tight">SoilPilot</span>
              <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200">
                Malegaon Khurd
              </span>
            </div>
            <p className="text-[11px] text-text-muted">
              {language === "mr" ? "डिजिटल माती व पीक उपयुक्तता प्रणाली" : "Digital Soil Mapping & Crop Suitability"}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setLanguage(language === "en" ? "mr" : "en")}
          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl border border-surface-border bg-white text-xs font-bold text-text-main hover:bg-surface-border transition-colors cursor-pointer shadow-2xs"
        >
          <Globe className="w-3.5 h-3.5 text-soil-primary" />
          <span>{language === "en" ? "मराठी" : "English"}</span>
        </button>
      </div>

      {/* Farmer Gat Login Card */}
      <div className="w-full max-w-3xl bg-white rounded-3xl p-6 sm:p-10 shadow-lg border border-surface-border">
        <div className="mb-6 pb-4 border-b border-surface-border flex items-center justify-between">
          <div>
            <h2 className="text-xl sm:text-2xl font-bold text-text-main flex items-center gap-2">
              <MapPin className="w-5 h-5 text-soil-primary" />
              <span>
                {language === "mr" ? "शेतकरी प्रवेश / गट लॉगिन" : "Farmer Field Access / Gat Login"}
              </span>
            </h2>
            <p className="text-xs sm:text-sm text-text-muted mt-1">
              {language === "mr"
                ? "आपला गट क्रमांक निवडून शेताचे माती परीक्षण व पीक सल्ला पहा."
                : "Select your Gat parcel to view soil diagnosis and crop advice."}
            </p>
          </div>
          <span className="text-[11px] font-bold px-3 py-1 rounded-full bg-soil-cream text-soil-primary border border-soil-secondary/30 shrink-0 ml-3">
            {language === "mr" ? "पासवर्डची गरज नाही" : "No Password Needed"}
          </span>
        </div>

        <FarmerAccessForm />
      </div>
    </div>
  );
}

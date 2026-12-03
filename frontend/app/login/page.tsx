"use client";

import React from "react";
import Link from "next/link";
import { FarmerAccessForm } from "@/components/auth/FarmerAccessForm";
import { useI18n } from "@/i18n/useI18n";
import { Sprout, Globe, ArrowLeft, ShieldCheck } from "lucide-react";

export default function LoginPage() {
  const { language, setLanguage } = useI18n();

  return (
    <div className="min-h-screen bg-[#F5F7F3] text-text-main flex flex-col justify-between">
      {/* Top Header */}
      <header className="bg-white/90 backdrop-blur-md border-b border-surface-border">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <Link href="/" className="flex items-center gap-3 group">
            <div className="w-10 h-10 rounded-xl bg-soil-primary flex items-center justify-center text-white shadow-xs group-hover:scale-105 transition-transform">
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
                {language === "mr" ? "शेतकरी प्रवेश पोर्टल" : "Farmer Login Portal"}
              </p>
            </div>
          </Link>

          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-surface-border bg-white text-xs font-semibold text-text-muted hover:text-text-main hover:bg-surface-subtle transition-colors"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>{language === "mr" ? "मुख्यपृष्ठ" : "Home"}</span>
            </Link>

            {/* Language Switcher */}
            <button
              type="button"
              onClick={() => setLanguage(language === "en" ? "mr" : "en")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-surface-border bg-surface-subtle text-xs font-bold text-text-main hover:bg-surface-border transition-colors cursor-pointer"
            >
              <Globe className="w-3.5 h-3.5 text-soil-primary" />
              <span>{language === "en" ? "मराठी" : "English"}</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main Login Form Container */}
      <main className="flex-1 max-w-5xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-8 sm:py-12 flex flex-col justify-center">
        <div className="text-center mb-6">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold mb-3">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
            <span>
              {language === "mr"
                ? "पासवर्डलेस गट-आधारित शेतकरी प्रमाणीकरण"
                : "Passwordless Gat-Based Farmer Authentication"}
            </span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-text-main tracking-tight">
            {language === "mr" ? "माती परीक्षण व पीक पोर्टल लॉगिन" : "Soil Testing & Crop Portal Login"}
          </h1>
          <p className="text-sm text-text-muted mt-1 max-w-xl mx-auto">
            {language === "mr"
              ? "आपला जिल्हा, तालुका, गाव निवडा आणि आपल्या ७/१२ गट क्रमांकावर क्लिक करून थेट शेतकरी डॅशबोर्डवर प्रवेश करा."
              : "Select District, Taluka, Village and select your 7/12 Gat number to access your precision soil parcel dashboard."}
          </p>
        </div>

        {/* Embedded Farmer Access Form */}
        <div className="bg-white rounded-3xl p-4 sm:p-8 shadow-xl border border-surface-border">
          <FarmerAccessForm />
        </div>
      </main>

      {/* Footer */}
      <footer className="py-6 border-t border-surface-border bg-white text-center text-xs text-text-muted">
        <p>
          SoilPilot • ICAR-NBSS&LUP & MPKV Rahuri Benchmarks • Malegaon Khurd, Baramati, Pune (413115)
        </p>
      </footer>
    </div>
  );
}

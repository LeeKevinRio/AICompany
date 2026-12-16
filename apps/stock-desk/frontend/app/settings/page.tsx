"use client";

import Link from "next/link";
import { useEffect } from "react";
import { ALERT_RULES_ANCHOR_ID, shouldScrollToAlertRules } from "../lib/alertRulesAnchor";
import { ApiError } from "../lib/api";
import { useSettings } from "../lib/queries";
import { SkeletonBlock } from "../components/SkeletonBlock";
import { SettingsFallbackNotice } from "./SettingsFallbackNotice";
import { SettingsForm } from "./SettingsForm";
import { NetWorthSection } from "./NetWorthSection";
import { DataSourcesSection } from "./DataSourcesSection";
import { DirectorySection } from "./DirectorySection";
import { AlertRulesSection } from "./AlertRulesSection";
import { KellyInputsSection } from "./KellyInputsSection";

export default function SettingsPage() {
  const settings = useSettings(true);
  const settingsLoaded = !settings.isPending;

  // Sections above the alert rules change height once settings load, which
  // moves the target after the browser already honoured the URL hash; scroll
  // again when loading has finished.
  useEffect(() => {
    if (!shouldScrollToAlertRules(window.location.hash, settingsLoaded)) return;
    document.getElementById(ALERT_RULES_ANCHOR_ID)?.scrollIntoView();
  }, [settingsLoaded]);

  return (
    <main className="mx-auto max-w-4xl px-4 py-8">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-neutral-100">設定</h1>
        <Link href="/" className="text-sm text-sky-400 underline hover:text-sky-300">
          回總覽
        </Link>
      </div>

      <div className="mt-6 space-y-8">
        {settings.isPending && (
          <>
            <SkeletonBlock className="h-64 w-full" />
            <SkeletonBlock className="h-40 w-full" />
          </>
        )}
        {settings.isError && (
          <p role="alert" className="rounded-md border border-red-900 bg-red-950/40 px-4 py-3 text-sm text-red-300">
            無法載入設定：{settings.error instanceof ApiError ? settings.error.message : "未知錯誤"}
          </p>
        )}
        {settings.isSuccess && (
          <>
            {/* ADR-0032: standing block at the top of the page, only when a section fell back. */}
            {settings.data.settings_fallback !== null && (
              <SettingsFallbackNotice fallback={settings.data.settings_fallback} />
            )}
            <NetWorthSection settings={settings.data} />
            <SettingsForm settings={settings.data} />
            <KellyInputsSection />
            <DataSourcesSection />
            <DirectorySection />
          </>
        )}

        <AlertRulesSection />
      </div>
    </main>
  );
}

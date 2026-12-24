"use client";
import { LEVEL_COLOR } from "@/lib/i18n";
import { usePrefs } from "@/lib/prefs";
import { useEffect, useRef } from "react";

// Collapsible so it does not cover the map on phones; open by default on wider screens.
export default function Legend() {
  const { t } = usePrefs();
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (ref.current && window.matchMedia("(min-width: 768px)").matches) ref.current.open = true;
  }, []);
  return (
    <details ref={ref} className="card text-xs">
      <summary className="cursor-pointer font-semibold">{t("legend")}</summary>
      <div className="mt-1">
        {(["green", "yellow", "orange", "red"] as const).map((l) => (
          <div key={l} className="flex items-center gap-2">
            <span className="inline-block h-1.5 w-6 rounded" style={{ background: LEVEL_COLOR[l] }} />
            {t(l)}
          </div>
        ))}
        <div className="flex items-center gap-2">
          <span className="inline-block h-1.5 w-6 rounded border border-black" style={{ background: "repeating-linear-gradient(90deg,#000 0 4px,#fff 4px 8px)" }} />
          {t("closed")}
        </div>
      </div>
    </details>
  );
}

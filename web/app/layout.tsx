import type { Metadata, Viewport } from "next";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";
import { PrefsProvider } from "@/lib/prefs";
import Shell from "@/components/Shell";

export const metadata: Metadata = {
  title: "LandslideGuard Murree (student research)",
  description: "Experimental road landslide risk map around Murree. Not an official warning system.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" dir="ltr">
      <body className="bg-slate-50 text-slate-900">
        <PrefsProvider>
          <Shell>{children}</Shell>
        </PrefsProvider>
      </body>
    </html>
  );
}

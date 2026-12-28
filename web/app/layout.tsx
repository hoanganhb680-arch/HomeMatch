import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "leaflet/dist/leaflet.css";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";
import "./login.css";
import "./research-preview.css";
import "./motion.css";
import "./rentals.css";
import "./studio.css";
import "./discovery.css";

// Vendored from @fontsource/be-vietnam-pro 5.3.1 under OFL-1.1 (fonts/OFL.txt).
const latin = localFont({
  src: [
    { path: "./fonts/be-vietnam-pro-latin-400-normal.woff2", weight: "400" },
    { path: "./fonts/be-vietnam-pro-latin-600-normal.woff2", weight: "600" },
    { path: "./fonts/be-vietnam-pro-latin-700-normal.woff2", weight: "700" },
  ],
  variable: "--font-be-vietnam-pro-latin",
  adjustFontFallback: false,
  display: "swap",
  preload: false,
});

const vietnamese = localFont({
  src: [
    { path: "./fonts/be-vietnam-pro-vietnamese-400-normal.woff2", weight: "400" },
    { path: "./fonts/be-vietnam-pro-vietnamese-600-normal.woff2", weight: "600" },
    { path: "./fonts/be-vietnam-pro-vietnamese-700-normal.woff2", weight: "700" },
  ],
  variable: "--font-be-vietnam-pro-vietnamese",
  adjustFontFallback: false,
  display: "swap",
  preload: false,
});

export const metadata: Metadata = {
  title: "HomeMatch | Hồ sơ tìm nhà",
  description: "Ghi và quản lý nhu cầu thuê nhà.",
};

export const viewport: Viewport = {
  interactiveWidget: "resizes-content",
  viewportFit: "cover",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="vi"><body className={`${latin.variable} ${vietnamese.variable}`}>{children}</body></html>;
}

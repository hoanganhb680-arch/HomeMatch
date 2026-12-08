import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "HomeMatch | Hồ sơ tìm nhà",
  description: "Ghi và quản lý nhu cầu thuê nhà.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="vi"><body>{children}</body></html>;
}

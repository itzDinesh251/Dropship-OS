import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TrendScout — Automated Product Research for Dropshipping",
  description:
    "Daily/weekly social trend scanning, auto-sourcing with reverse image search, and a human-review dashboard with approve-to-import.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

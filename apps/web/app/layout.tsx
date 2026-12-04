import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Tellr — Live Sales Coach",
  description: "Real-time AI coaching for sales calls",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

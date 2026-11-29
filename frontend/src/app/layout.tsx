import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "GenTwin – Caterpillar 3406C predictive maintenance",
  description: "Digital twin + XGBoost predictive maintenance platform for Caterpillar 3406C generator sets",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-paper text-ink antialiased">{children}</body>
    </html>
  );
}
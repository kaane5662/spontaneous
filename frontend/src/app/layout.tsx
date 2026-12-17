import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "leaflet/dist/leaflet.css";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
});

export const metadata: Metadata = {
  title: "Spontaneous — Discover Places by Vibe, Mood & Budget",
  description:
    "Location-based activity discovery powered by H3 spatial indexing, AI vibe classification, and real-time approximate social presence.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} dark`}>
      <body className="min-h-screen bg-brand-bg font-sans text-brand-text antialiased selection:bg-brand-primary selection:text-white">
        {children}
      </body>
    </html>
  );
}

import type { Metadata, Viewport } from "next";
import { AccountLoader } from "@/components/Account/AccountLoader";
import { LevelUpShow } from "@/components/Game/LevelUpShow";
import { Toasts } from "@/components/Game/Toasts";
import { LocaleSync } from "@/components/I18n/LocaleToggle";
import { SentryInit } from "@/components/Monitoring/SentryInit";
import { ServiceWorker } from "@/components/Pwa/ServiceWorker";
import "@/lib/fonts";
import "./globals.css";

export const metadata: Metadata = {
  title: "雀龍 Powered by 麥缯",
  description: "香港十三張與台灣十六張麻將：線上對戰與 AI 對手",
  applicationName: "雀龍",
  authors: [{ name: "ShiYu Huang (黃士育)", url: "https://github.com/ShiYu0318" }],
  creator: "ShiYu Huang (黃士育)",
  appleWebApp: { capable: true, title: "雀龍", statusBarStyle: "black-translucent" },
  icons: {
    icon: [{ url: "/icons/icon-192.png", sizes: "192x192" }],
    apple: "/icons/apple-touch-icon.png",
  },
};

export const viewport: Viewport = {
  themeColor: "#12302b",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-Hant-TW">
      <body className="min-h-dvh antialiased">
        {children}
        <ServiceWorker />
        <LocaleSync />
        <AccountLoader />
        <SentryInit />
        <Toasts />
        <LevelUpShow />
      </body>
    </html>
  );
}

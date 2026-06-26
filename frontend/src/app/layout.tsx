import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

const jetbrainsMono = JetBrains_Mono({
  variable: "--font-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "News Verification Pipeline — Real-Time AI Agent Briefings",
  description:
    "High-velocity streaming multi-agent news briefing and verification system. " +
    "AI agents analyze, fact-check, and synthesize verified news briefings in real-time.",
  keywords: ["news", "verification", "AI", "agents", "fact-check", "briefing"],
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${inter.variable} ${jetbrainsMono.variable} h-full antialiased dark`}
    >
      <body className="min-h-full flex flex-col bg-[#07070b] text-white font-sans">
        {children}
      </body>
    </html>
  );
}

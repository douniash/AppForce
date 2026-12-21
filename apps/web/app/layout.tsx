import type { Metadata } from "next";
import { IBM_Plex_Sans } from "next/font/google";
import { AuthShell } from "@/components/AuthShell";
import { ThemeProvider } from "@/components/ThemeProvider";
import "./carbon.scss";
import "./globals.css";

const plex = IBM_Plex_Sans({
  subsets: ["latin", "greek"],
  weight: ["400", "500", "600"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "AppForge AI",
  description: "AI Software Development Orchestration",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-carbon-theme="g10">
      <body className={plex.className}>
        <ThemeProvider>
          <AuthShell>{children}</AuthShell>
        </ThemeProvider>
      </body>
    </html>
  );
}

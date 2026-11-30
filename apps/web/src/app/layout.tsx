import type { Metadata } from "next";
import "./globals.css";
import { JetBrains_Mono } from "next/font/google";
import { cn } from "@/lib/utils";

const jetbrainsMono = JetBrains_Mono({subsets:['latin'],variable:'--font-mono'});

export const metadata: Metadata = {
  title: "AI Music Studio",
  description: "Rights-aware music playlist production workspace.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning className="dark'">
      <body
        className="bg-neutral-950 text-neutral-100 antialiased"
        suppressHydrationWarning
      >
        {children}
      </body>
    </html>
  );
}
import type { Metadata } from "next";
import "./globals.css";
import { Raleway, Geist } from "next/font/google";
import { cn } from "@/lib/utils";

const geistHeading = Geist({subsets:['latin'],variable:'--font-heading'});

const raleway = Raleway({subsets:['latin'],variable:'--font-sans'});

export const metadata: Metadata = {
  title: "AI Music Studio",
  description: "Rights-aware music playlist production workspace.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning className={cn("dark'", "font-sans", raleway.variable, geistHeading.variable)}>
      <body
        className="bg-neutral-950 text-neutral-100 antialiased"
        suppressHydrationWarning
      >
        {children}
      </body>
    </html>
  );
}
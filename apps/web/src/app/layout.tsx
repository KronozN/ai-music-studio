import type { Metadata } from "next";
import "./globals.css";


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
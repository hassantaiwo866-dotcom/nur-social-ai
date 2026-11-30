import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Nūr Studio — AI Media Production",
  description: "Create thoughtful, high-quality Nūr social media campaigns."
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en-GB"><body>{children}</body></html>;
}
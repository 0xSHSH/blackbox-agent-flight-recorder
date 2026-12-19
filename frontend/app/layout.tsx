import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "BlackBox — AI Agent Flight Recorder",
  description:
    "Trace, detect, investigate and heal AI-agent failures with SigNoz + OpenTelemetry.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen grid-bg antialiased">{children}</body>
    </html>
  );
}

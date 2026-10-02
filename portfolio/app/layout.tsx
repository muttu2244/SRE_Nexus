import type { Metadata } from "next";
import "./globals.css";
import { profile } from "@/lib/projects";

export const metadata: Metadata = {
  title: `${profile.name} — ${profile.role}`,
  description:
    "Portfolio of Shivayogi Math, AI/ML Ops Specialist. Agentic tooling, automation platforms " +
    "and applied machine learning.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <div className="bg-grid" aria-hidden="true" />
        <div className="container">{children}</div>
      </body>
    </html>
  );
}
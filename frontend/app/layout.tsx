import type { Metadata } from "next";
import "./globals.css";
import "./phase-two.css";
import "./workbench.css";
import "./lens.css";

export const metadata: Metadata = {
  title: "RepoLens · Repository health",
  description: "Evidence-based repository review",
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}

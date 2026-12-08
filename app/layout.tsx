import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Grant Management System",
  description:
    "Predict research grant acceptance with a TF-IDF + RandomForest model, then set up and track funded projects. Ported from the Streamlit app to Next.js + Vercel Python.",
};

const NAV = [
  { href: "/predict", label: "Predict Acceptance" },
  { href: "/setup", label: "Project Setup" },
  { href: "/tracking", label: "Project Tracking" },
  { href: "/reports", label: "Reports" },
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="topbar">
          <div className="container topbar-inner">
            <Link href="/predict" className="brand">
              🚀 AI Grant Management System
            </Link>
            <nav>
              {NAV.map((item) => (
                <Link key={item.href} href={item.href} className="nav-link">
                  {item.label}
                </Link>
              ))}
            </nav>
          </div>
        </header>
        <main className="container">{children}</main>
        <footer className="container">
          Predictions come from a TF-IDF (1,000 features) + scikit-learn
          RandomForest model plus rule-based heuristic boosts — not SciBERT,
          XGBoost, or SHAP. See the README for the honest architecture note.
        </footer>
      </body>
    </html>
  );
}

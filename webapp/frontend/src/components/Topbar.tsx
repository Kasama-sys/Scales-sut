import type { ReactNode } from "react";
import logo from "../assets/logo.png";
import { Icon } from "./Icon";

/** The two marks at the left of the header: department logo, then the app's own scale icon. */
export function BrandMarks({ large = false }: { large?: boolean }) {
  return (
    <span className="brand-marks">
      <span className={`brand-logo-frame${large ? " lg" : ""}`}>
        <img className="brand-logo" src={logo} alt="Electronic Engineering, Suranaree University of Technology" />
      </span>
      <span className={`brand-mark${large ? " lg" : ""}`}><Icon name="scale" size={large ? 24 : 18} /></span>
    </span>
  );
}

/** App header shared by the admin and monitor pages. */
export function Topbar({ subtitle, children }: { subtitle?: string; children?: ReactNode }) {
  return (
    <header className="topbar">
      <div className="brand">
        <BrandMarks />
        <div className="brand-text">
          <h1>Scale Monitor</h1>
          {subtitle && <span className="brand-sub">{subtitle}</span>}
        </div>
      </div>
      {children && <div className="right">{children}</div>}
    </header>
  );
}

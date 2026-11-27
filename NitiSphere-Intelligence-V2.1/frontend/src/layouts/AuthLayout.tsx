import { ReactNode } from "react";
import { BrandLogo } from "../components/Brand";
import styles from "./AuthLayout.module.css";

export function AuthLayout({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return (
    <div className={styles.page}>
      <div className={styles.hero}>
        <div className={styles.logoCard}><BrandLogo width={300} /></div>
        <p className={styles.lead}>Structured, evidence-linked assessments across six stages: Rationale, Objective, Appraisal, Monitoring, Evaluation and Feedback.</p>
        <ul>
          <li>Uploaded documents are the primary evidence</li>
          <li>Six specialised agents and one orchestrator</li>
          <li>Reviewable, editable reports with PDF and Word export</li>
        </ul>
      </div>
      <div className={styles.formWrap}>
        <div className={styles.form}>
          <h2>{title}</h2>
          {subtitle && <p className="muted">{subtitle}</p>}
          {children}
        </div>
      </div>
    </div>
  );
}

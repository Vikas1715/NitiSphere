import { HelpCircle } from "lucide-react";
import { Link } from "react-router-dom";

/** Contextual help: links to a Help Centre article. */
export function HelpLink({ topic, label = "Help" }: { topic: string; label?: string }) {
  return <Link to={`/help/${topic}`} className="btn sm" title="Open the Help Centre article" aria-label={`${label}: open help article`}><HelpCircle size={14} /> {label}</Link>;
}

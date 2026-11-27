import { Link } from "react-router-dom";

export function BrandMark({ size = 32 }: { size?: number }) {
  return <img src="/brand/nitisphere-mark.png" width={size} height={size * 0.76} alt="" aria-hidden="true" style={{ objectFit: "contain" }} />;
}
export function BrandLogo({ width = 180, to }: { width?: number; to?: string }) {
  const img = <img src="/brand/nitisphere-logo-full.png" width={width} alt="NitiSphere Intelligence: Intelligence. Evidence. Impact." style={{ display: "block", height: "auto" }} />;
  return to ? <Link to={to} aria-label="NitiSphere Intelligence home">{img}</Link> : img;
}

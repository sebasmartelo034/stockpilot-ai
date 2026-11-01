// Símbolo: tres cajas apiladas (inventario) bajo una retícula de precisión (el piloto que apunta).
export function LogoMark({ size = 32, tone = "light" }: { size?: number; tone?: "light" | "dark" }) {
  const box = tone === "light" ? "#FFFFFF" : "#0E1B36";
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect x="6" y="17" width="9" height="8" rx="1.2" fill={box} opacity="0.92" />
      <rect x="17" y="17" width="9" height="8" rx="1.2" fill={box} opacity="0.92" />
      <rect x="11.5" y="8" width="9" height="8" rx="1.2" fill={box} opacity="0.55" />
      <circle cx="16" cy="16" r="13" fill="none" stroke="#1D5BD6" strokeWidth="1.8" />
      <path d="M16 1.5v5M16 25.5v5M1.5 16h5M25.5 16h5" stroke="#1D5BD6" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

export function Logo({ tone = "light" }: { tone?: "light" | "dark" }) {
  const text = tone === "light" ? "text-white" : "text-navy";
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark tone={tone} />
      <span className={`text-lg font-bold tracking-tight ${text}`}>
        StockPilot<span className="font-medium text-pilot"> AI</span>
      </span>
    </span>
  );
}

import type { CSSProperties } from "react";
import { accent } from "../../theme/colors";
import "./staffTelemetry.css";

const geometry = {
  dock: { height: 1448, gpu: [201, 407], ram: [249, 353] },
} as const;

type Props = {
  variant: keyof typeof geometry;
  gpu: number;
  ram: number;
};

const level = (value: number) =>
  Number.isFinite(value) ? Math.max(0, Math.min(1, value / 100)) : 0;

// Masks are aligned to the native WebP canvas; the painted metal stays untouched.
export function StaffTelemetry({ variant, gpu, ram }: Readonly<Props>) {
  const spec = geometry[variant];
  const renderChannel = (channel: "gpu" | "ram", usage: number) => {
    const fraction = level(usage);
    const [top, bottom] = spec[channel];
    const critical = channel === "ram" && fraction >= 0.9;
    const style: CSSProperties = {
      maskImage: `url("/images/2d-${variant}-${channel}-mask.png")`,
    };
    const energyStyle: CSSProperties = {
      top: `${top / spec.height * 100}%`,
      height: `${(bottom - top) / spec.height * 100}%`,
      transform: `scaleY(${fraction})`,
      opacity: fraction ? 0.32 + 0.48 * fraction : 0,
      animationDuration: channel === "gpu" ? `${3 - 1.8 * fraction}s` : undefined,
      background: `linear-gradient(to top, ${accent.dark.main}, ${accent.dark.strong})`,
    };
    return (
      <div key={channel} className="staff-telemetry-channel" style={style}>
        <div className="staff-telemetry-energy" style={energyStyle} data-critical={critical}
          data-active={channel === "gpu" && fraction >= 0.08} />
      </div>
    );
  };
  return (
    <div className="staff-telemetry" aria-hidden="true">
      {renderChannel("gpu", gpu)}
      {renderChannel("ram", ram)}
    </div>
  );
}

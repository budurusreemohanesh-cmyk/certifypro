/** Fine interlaced lines, as engraved on banknotes and certificates. Drawn from two simple curves. */

const rosette = (radius: number, wave: number, petals: number, phase: number) => {
  let path = "";
  const steps = petals * 24;
  for (let i = 0; i <= steps; i++) {
    const angle = (i / steps) * Math.PI * 2;
    const r = radius + wave * Math.sin(petals * angle + phase);
    path += `${i ? "L" : "M"}${(r * Math.cos(angle)).toFixed(1)} ${(r * Math.sin(angle)).toFixed(1)}`;
  }
  return path;
};

const ROSETTE = [
  [168, 26, 18],
  [118, 22, 14],
  [72, 18, 10],
  [34, 12, 7],
].flatMap(([radius, wave, petals]) => Array.from({ length: 9 }, (_, i) => rosette(radius, wave, petals, (i / 9) * Math.PI * 2)));

export function Rosette({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="-200 -200 400 400" fill="none" stroke="currentColor" strokeWidth="0.6" aria-hidden className={`pointer-events-none ${className}`}>
      {ROSETTE.map((path) => (
        <path key={path.slice(0, 40)} d={path} />
      ))}
    </svg>
  );
}

const BAND = Array.from({ length: 12 }, (_, line) => {
  let path = "";
  for (let x = 0; x <= 600; x += 6) {
    const y = 20 + 15 * Math.sin(x / 38 + (line / 12) * Math.PI * 2) * Math.cos(x / 95);
    path += `${x ? "L" : "M"}${x} ${y.toFixed(1)}`;
  }
  return path;
});

export function Band({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 600 40" preserveAspectRatio="none" fill="none" stroke="currentColor" strokeWidth="0.7" aria-hidden className={`pointer-events-none ${className}`}>
      {BAND.map((path) => (
        <path key={path.slice(0, 60)} d={path} vectorEffect="non-scaling-stroke" />
      ))}
    </svg>
  );
}

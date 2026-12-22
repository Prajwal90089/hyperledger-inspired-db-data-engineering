import { ReactNode, useEffect, useId, useRef, useState } from "react";
import { num } from "./api";

// Colours follow meaning: "before" is always grey, "after" is always the main blue, and exceptions are orange.
const COLOR: Record<string, string> = { Before: "var(--quiet-mark)", Unchanged: "var(--quiet-mark)", False: "var(--quiet-mark)", After: "var(--s1)", Changed: "var(--s1)", Normal: "var(--s1)", Removed: "var(--s2)", Outlier: "var(--s2)", Marked: "var(--s2)", True: "var(--s2)" };
const colorOf = (name: string, i: number) => COLOR[name] ?? `var(--s${(i % 3) + 1})`;

type Tip = { x: number; y: number; body: ReactNode } | null;

function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [w, set] = useState(520);
  useEffect(() => {
    const o = new ResizeObserver(([e]) => set(Math.max(220, e.contentRect.width)));
    if (ref.current) o.observe(ref.current);
    return () => o.disconnect();
  }, []);
  return [ref, w] as const;
}

function ticks(min: number, max: number, n = 4) {
  if (!(max > min)) max = min + 1;
  const rough = (max - min) / n, p = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * p).find((s) => s >= rough)!;
  const out = [];
  for (let v = Math.ceil(min / step) * step; v <= max + step * 1e-6; v += step) out.push(Math.abs(v) < step * 1e-6 ? 0 : v);
  return out;
}

const Rows = ({ title, items }: { title: string; items: [string, string, string?][] }) => (
  <>
    <b>{title}</b>
    {items.map(([k, v, c]) => <div key={k} className="tip-row">{c && <i style={{ background: c }} />}<span>{k}</span><strong>{v}</strong></div>)}
  </>
);

/** Shared frame: title, legend, tooltip, and a table for people who cannot use the picture. */
function Frame({ spec, legend, table, children }: { spec: any; legend?: string[]; table: [string[], (string | number | null)[][]]; children: (w: number, tip: (t: Tip) => void) => ReactNode }) {
  const [ref, w] = useWidth();
  const [tip, setTip] = useState<Tip>(null);
  const [asTable, setAsTable] = useState(false);
  const note = [spec.note, spec.clipped && "The end bars include every value beyond them."].filter(Boolean).join(" ");
  return (
    <figure className="chart">
      <figcaption>
        <span>{spec.title}</span>
        <button className="link" onClick={() => setAsTable(!asTable)}>{asTable ? "Show chart" : "Show table"}</button>
      </figcaption>
      {legend && legend.length > 1 && !asTable && <div className="legend">{legend.map((l, i) => <span key={l}><i style={{ background: colorOf(l, i) }} />{l}</span>)}</div>}
      <div ref={ref} className="plot" onMouseLeave={() => setTip(null)}>
        {asTable ? (
          <div className="mini-table"><table><thead><tr>{table[0].map((h) => <th key={h}>{h}</th>)}</tr></thead><tbody>{table[1].map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{typeof c === "number" ? num(c) : c}</td>)}</tr>)}</tbody></table></div>
        ) : children(w, setTip)}
        {tip && !asTable && <div className="tip" style={{ left: Math.min(Math.max(tip.x, 80), w - 80), top: tip.y }}>{tip.body}</div>}
      </div>
      {note && <small>{note}</small>}
    </figure>
  );
}

const topRounded = (x: number, y: number, w: number, h: number) => {
  const r = Math.min(4, w / 2, h);
  return h <= 0 ? "" : `M${x} ${y + h}V${y + r}Q${x} ${y} ${x + r} ${y}H${x + w - r}Q${x + w} ${y} ${x + w} ${y + r}V${y + h}Z`;
};
const rightRounded = (x: number, y: number, w: number, h: number) => {
  const r = Math.min(4, h / 2, w);
  return w <= 0 ? "" : `M${x} ${y}H${x + w - r}Q${x + w} ${y} ${x + w} ${y + r}V${y + h - r}Q${x + w} ${y + h} ${x + w - r} ${y + h}H${x}Z`;
};
const cut = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

/** Horizontal bars, one or two series. Long names stay readable. */
function Bars({ spec }: { spec: any }) {
  const { categories, series } = spec;
  return (
    <Frame spec={spec} legend={series.map((s: any) => s.name)} table={[["", ...series.map((s: any) => s.name)], categories.map((c: string, i: number) => [c, ...series.map((s: any) => s.values[i])])]}>
      {(w, tip) => {
        const bar = series.length > 1 ? 9 : 14, row = series.length * (bar + 2) + 12, left = Math.min(150, 14 + 7 * Math.max(...categories.map((c: string) => c.length)));
        const all = series.flatMap((s: any) => s.values.map((v: number) => v ?? 0)), max = Math.max(...all, 0) || 1, min = Math.min(...all, 0);
        const x = (v: number) => left + ((v - min) / (max - min)) * (w - left - 58), h = categories.length * row + 4;
        return (
          <svg width={w} height={h}>
            <line x1={x(0)} x2={x(0)} y1={0} y2={h} className="axis" />
            {categories.map((c: string, i: number) => (
              <g key={i} onMouseMove={() => tip({ x: w / 2, y: i * row, body: <Rows title={c} items={series.map((s: any, k: number) => [s.name, num(s.values[i]), colorOf(s.name, k)])} /> })}>
                <rect x={0} y={i * row} width={w} height={row} className="hit" />
                <text x={left - 8} y={i * row + row / 2} textAnchor="end" dominantBaseline="middle">{cut(c, 20)}</text>
                {series.map((s: any, k: number) => {
                  const v = s.values[i] ?? 0, y = i * row + 6 + k * (bar + 2);
                  return (
                    <g key={k}>
                      {v >= 0 ? <path d={rightRounded(x(0), y, x(v) - x(0), bar)} fill={colorOf(s.name, k)} /> : <rect x={x(v)} y={y} width={x(0) - x(v)} height={bar} fill={colorOf(s.name, k)} />}
                      <text x={Math.max(x(v), x(0)) + 6} y={y + bar / 2} dominantBaseline="middle" className="value">{num(s.values[i])}</text>
                    </g>
                  );
                })}
              </g>
            ))}
          </svg>
        );
      }}
    </Frame>
  );
}

function Histogram({ spec }: { spec: any }) {
  const { edges, series, stacked, marks = [] } = spec, n = edges.length - 1, H = 190, B = 26, T = 16, L = 44;
  if (n < 1) return null;
  return (
    <Frame spec={spec} legend={series.map((s: any) => s.name)} table={[[spec.x, ...series.map((s: any) => s.name)], series[0].values.map((_: number, i: number) => [`${num(edges[i])} to ${num(edges[i + 1])}`, ...series.map((s: any) => s.values[i])])]}>
      {(w, tip) => {
        const totals = series[0].values.map((_: number, i: number) => (stacked ? series.reduce((a: number, s: any) => a + s.values[i], 0) : Math.max(...series.map((s: any) => s.values[i]))));
        const max = Math.max(...totals, 1), y = (v: number) => H - B - (v / max) * (H - B - T), x = (v: number) => L + ((v - edges[0]) / (edges[n] - edges[0] || 1)) * (w - L - 10), slot = (w - L - 10) / n;
        return (
          <svg width={w} height={H}>
            {ticks(0, max, 3).map((t) => <g key={t}><line x1={L} x2={w - 10} y1={y(t)} y2={y(t)} className="grid" /><text x={L - 6} y={y(t)} textAnchor="end" dominantBaseline="middle">{num(t)}</text></g>)}
            {totals.map((_: number, i: number) => {
              const x0 = L + i * slot, bw = Math.max(1, slot - 2);
              let base = 0;
              return (
                <g key={i} onMouseMove={() => tip({ x: x0 + slot / 2, y: -44, body: <Rows title={`${num(edges[i])} to ${num(edges[i + 1])}`} items={series.map((s: any, k: number) => [s.name, num(s.values[i]), colorOf(s.name, k)])} /> })}>
                  <rect x={x0} y={0} width={slot} height={H - B} className="hit" />
                  {series.map((s: any, k: number) => {
                    const v = s.values[i], inset = !stacked && series.length > 1 && k === 1 ? bw * 0.2 : 0, from = stacked ? base : 0;
                    base += v;
                    return <path key={k} d={topRounded(x0 + 1 + inset, y(from + v), bw - 2 * inset, Math.max(0, y(from) - y(from + v) - (stacked && from ? 2 : 0)))} fill={colorOf(s.name, k)} />;
                  })}
                </g>
              );
            })}
            <line x1={L} x2={w - 10} y1={H - B} y2={H - B} className="axis" />
            {ticks(edges[0], edges[n], 5).filter((t) => t <= edges[n]).map((t) => <text key={t} x={x(t)} y={H - B + 16} textAnchor="middle">{num(t)}</text>)}
            {marks.filter((m: any) => m.value >= edges[0] && m.value <= edges[n]).map((m: any, i: number) => (
              <g key={m.label}><line x1={x(m.value)} x2={x(m.value)} y1={12} y2={H - B} className="ref" /><text x={x(m.value) + (i ? 4 : -4)} y={9} textAnchor={i || x(m.value) < 90 ? "start" : "end"} className="ref-label">{num(m.value)}</text></g>
            ))}
          </svg>
        );
      }}
    </Frame>
  );
}

function Line({ spec }: { spec: any }) {
  const { categories, series } = spec, H = 220, B = 28, L = 52;
  return (
    <Frame spec={spec} legend={series.map((s: any) => s.name)} table={[[spec.x ?? "", ...series.map((s: any) => s.name)], categories.map((c: any, i: number) => [String(c), ...series.map((s: any) => s.values[i])])]}>
      {(w, tip) => {
        const all = series.flatMap((s: any) => s.values).filter((v: any) => v != null), lo = spec.min ?? Math.min(...all, 0), hi = spec.max ?? Math.max(...all), n = categories.length;
        const x = (i: number) => L + (n < 2 ? 0.5 : i / (n - 1)) * (w - L - 24), y = (v: number) => H - B - ((v - lo) / (hi - lo || 1)) * (H - B - 14), every = Math.ceil(n / Math.max(2, Math.floor((w - L) / 90)));
        return (
          <svg width={w} height={H} onMouseMove={(e) => {
            const i = Math.max(0, Math.min(n - 1, Math.round(((e.nativeEvent.offsetX - L) / (w - L - 24)) * (n - 1))));
            tip({ x: x(i), y: 4, body: <Rows title={String(categories[i])} items={series.map((s: any, k: number) => [s.name, num(s.values[i]), colorOf(s.name, k)])} /> });
          }}>
            <rect width={w} height={H} className="hit" />
            {ticks(lo, hi).map((t) => <g key={t}><line x1={L} x2={w - 10} y1={y(t)} y2={y(t)} className="grid" /><text x={L - 6} y={y(t)} textAnchor="end" dominantBaseline="middle">{num(t)}</text></g>)}
            {categories.map((c: any, i: number) => i % every === 0 && <text key={i} x={x(i)} y={H - 8} textAnchor="middle">{cut(String(c), 12)}</text>)}
            {series.map((s: any, k: number) => (
              <g key={k}>
                <polyline fill="none" stroke={colorOf(s.name, k)} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" points={s.values.map((v: any, i: number) => (v == null ? "" : `${x(i)},${y(v)}`)).join(" ")} />
                {n <= 30 && s.values.map((v: any, i: number) => v != null && <circle key={i} cx={x(i)} cy={y(v)} r={4} fill={colorOf(s.name, k)} className="dot" />)}
              </g>
            ))}
          </svg>
        );
      }}
    </Frame>
  );
}

function Scatter({ spec }: { spec: any }) {
  const { points } = spec, H = 280, B = 42, L = 60, clip = useId();
  return (
    <Frame spec={spec} table={[[spec.x, spec.y], points.slice(0, 100)]}>
      {(w, tip) => {
        const xs = points.map((p: number[]) => p[0]), ys = points.map((p: number[]) => p[1]);
        const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
        const x = (v: number) => L + 6 + ((v - x0) / (x1 - x0 || 1)) * (w - L - 22), y = (v: number) => H - B - 6 - ((v - y0) / (y1 - y0 || 1)) * (H - B - 18);
        return (
          <svg width={w} height={H} onMouseMove={(e) => {
            const { offsetX: mx, offsetY: my } = e.nativeEvent;
            let best = 400, hit: number[] | null = null;
            for (const p of points) { const d = (x(p[0]) - mx) ** 2 + (y(p[1]) - my) ** 2; if (d < best) { best = d; hit = p; } }
            tip(hit && { x: x(hit[0]), y: y(hit[1]) + 12, body: <Rows title="Row" items={[[spec.x, num(hit[0])], [spec.y, num(hit[1])]]} /> });
          }}>
            <rect width={w} height={H} className="hit" />
            <clipPath id={clip}><rect x={L} y={0} width={w - L} height={H - B} /></clipPath>
            {ticks(y0, y1).map((t) => <g key={t}><line x1={L} x2={w - 10} y1={y(t)} y2={y(t)} className="grid" /><text x={L - 6} y={y(t)} textAnchor="end" dominantBaseline="middle">{num(t)}</text></g>)}
            {ticks(x0, x1, 5).map((t) => <text key={t} x={x(t)} y={H - B + 16} textAnchor="middle">{num(t)}</text>)}
            <text x={(w + L) / 2} y={H - 6} textAnchor="middle" className="axis-title">{spec.x}</text>
            {spec.diagonal && <line x1={x(Math.max(x0, y0))} y1={y(Math.max(x0, y0))} x2={x(Math.min(x1, y1))} y2={y(Math.min(x1, y1))} className="ref" />}
            <g clipPath={`url(#${clip})`}>{points.map((p: number[], i: number) => <circle key={i} cx={x(p[0])} cy={y(p[1])} r={4} fill="var(--s1)" fillOpacity={0.55} />)}</g>
          </svg>
        );
      }}
    </Frame>
  );
}

function Box({ spec }: { spec: any }) {
  const { boxes } = spec, row = 34, L = 120, B = 24;
  if (!boxes.length) return null;
  return (
    <Frame spec={{ ...spec, note: "The box holds the middle half of the values, and the line inside it is the median." }} table={[["", "Low", "Q1", "Median", "Q3", "High", "Outliers"], boxes.map((b: any) => [b.label, b.low, b.q1, b.median, b.q3, b.high, b.outliers])]}>
      {(w, tip) => {
        const lo = Math.min(...boxes.map((b: any) => b.low)), hi = Math.max(...boxes.map((b: any) => b.high)), x = (v: number) => L + ((v - lo) / (hi - lo || 1)) * (w - L - 20), h = boxes.length * row + B;
        return (
          <svg width={w} height={h}>
            {ticks(lo, hi, 5).map((t) => <g key={t}><line x1={x(t)} x2={x(t)} y1={0} y2={h - B} className="grid" /><text x={x(t)} y={h - 8} textAnchor="middle">{num(t)}</text></g>)}
            {boxes.map((b: any, i: number) => {
              const y = i * row + row / 2;
              return (
                <g key={i} onMouseMove={() => tip({ x: x(b.median), y: y + 14, body: <Rows title={b.label} items={[["High", num(b.high)], ["Median", num(b.median)], ["Low", num(b.low)], ["Outliers", num(b.outliers)]]} /> })}>
                  <rect x={0} y={i * row} width={w} height={row} className="hit" />
                  <text x={L - 8} y={y} textAnchor="end" dominantBaseline="middle">{cut(b.label, 16)}</text>
                  <line x1={x(b.low)} x2={x(b.high)} y1={y} y2={y} stroke="var(--s1)" strokeWidth={2} />
                  <rect x={x(b.q1)} y={y - 8} width={Math.max(2, x(b.q3) - x(b.q1))} height={16} rx={4} fill="var(--s1)" />
                  <line x1={x(b.median)} x2={x(b.median)} y1={y - 8} y2={y + 8} stroke="var(--card)" strokeWidth={2} />
                </g>
              );
            })}
          </svg>
        );
      }}
    </Frame>
  );
}

/** One whole split into parts. */
function Split({ spec }: { spec: any }) {
  const parts = spec.parts.filter((p: any) => p.value > 0), total = parts.reduce((a: number, p: any) => a + p.value, 0) || 1;
  return (
    <Frame spec={spec} table={[["", "Rows", "Share"], spec.parts.map((p: any) => [p.label, p.value, `${((100 * p.value) / total).toFixed(1)}%`])]}>
      {(w, tip) => (
        <>
          <div className="split">{parts.map((p: any) => <div key={p.label} style={{ flexGrow: p.value, background: colorOf(p.label, 0) }} onMouseMove={(e) => tip({ x: e.nativeEvent.offsetX + (e.target as HTMLElement).offsetLeft, y: 34, body: <Rows title={p.label} items={[["Rows", num(p.value)], ["Share", `${((100 * p.value) / total).toFixed(1)}%`]]} /> })} />)}</div>
          <div className="legend">{parts.map((p: any) => <span key={p.label}><i style={{ background: colorOf(p.label, 0) }} />{p.label} <b>{num(p.value)}</b></span>)}</div>
        </>
      )}
    </Frame>
  );
}

export function Heatmap({ columns, matrix, title }: { columns: string[]; matrix: (number | null)[][]; title: string }) {
  return (
    <Frame spec={{ title, note: "Blue means the columns rise together. Red means one falls as the other rises. Grey means little link." }} table={[["", ...columns], matrix.map((r, i) => [columns[i], ...r])]}>
      {(w, tip) => {
        const L = 116, T = 74, cell = Math.min(54, Math.max(20, (w - L - 56) / columns.length)), W = L + cell * columns.length + 56;
        return (
          <div style={{ overflowX: "auto" }}>
            <svg width={W} height={T + cell * columns.length + 4}>
              {columns.map((c, i) => <text key={c} transform={`translate(${L + i * cell + cell / 2 + 3} ${T - 8}) rotate(-40)`}>{cut(c, 13)}</text>)}
              {matrix.map((r, i) => (
                <g key={i}>
                  <text x={L - 8} y={T + i * cell + cell / 2} textAnchor="end" dominantBaseline="middle">{cut(columns[i], 15)}</text>
                  {r.map((v, j) => (
                    <g key={j} onMouseMove={() => tip({ x: L + j * cell, y: T + i * cell + cell + 4, body: <Rows title={`${columns[i]} and ${columns[j]}`} items={[["Correlation", v == null ? "–" : v.toFixed(2)]]} /> })}>
                      <rect x={L + j * cell + 1} y={T + i * cell + 1} width={cell - 2} height={cell - 2} rx={3} fill={v == null ? "none" : `color-mix(in oklab, var(${v >= 0 ? "--pos" : "--neg"}) ${Math.round(Math.abs(v) * 100)}%, var(--mid))`} />
                      {cell >= 38 && v != null && <text x={L + j * cell + cell / 2} y={T + i * cell + cell / 2} textAnchor="middle" dominantBaseline="middle" style={{ fill: Math.abs(v) > 0.55 ? "#fff" : "var(--ink)" }}>{v.toFixed(2)}</text>}
                    </g>
                  ))}
                </g>
              ))}
            </svg>
          </div>
        );
      }}
    </Frame>
  );
}

export function Chart({ spec }: { spec: any }) {
  switch (spec.type) {
    case "bar": case "grouped_bar": return <Bars spec={spec} />;
    case "histogram": return <Histogram spec={spec} />;
    case "line": return <Line spec={spec} />;
    case "scatter": return <Scatter spec={spec} />;
    case "box": return <Box spec={spec} />;
    case "split": return <Split spec={spec} />;
    default: return null;
  }
}

export function Spark({ counts }: { counts: number[] }) {
  const max = Math.max(...counts, 1), bw = 84 / counts.length;
  return <svg width={84} height={20} aria-hidden>{counts.map((c, i) => <rect key={i} x={i * bw} y={20 - Math.max(c ? 1.5 : 0, (c / max) * 20)} width={Math.max(1, bw - 1)} height={Math.max(c ? 1.5 : 0, (c / max) * 20)} fill="var(--s1)" />)}</svg>;
}

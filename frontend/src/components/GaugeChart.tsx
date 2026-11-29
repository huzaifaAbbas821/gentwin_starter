"use client";
import { useEffect, useState } from "react";
import { CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from "recharts";
import { api, type Series } from "@/lib/api";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/utils";
import { Select, Skeleton } from "./ui";

const HEALTH_COLOR: Record<string, string> = { Normal: "#0ca30c", Warning: "#fab219", High: "#ec835a", Critical: "#d03b3b" };

/**
 * One gauge of a generator over time: the logged readings (dots) against what the HEALTHY digital twin expects at
 * the same load (line), with the AI's health class for every reading as a coloured strip underneath.
 * The gap between dots and line is exactly what the AI looks at (the residual).
 */
export default function GaugeChart({ assetId }: { assetId: string }) {
  const serverNow = useStore((s) => s.serverNow);
  const [days, setDays] = useState(14);
  const [gauge, setGauge] = useState("Water_Temp");
  const [data, setData] = useState<Series | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    api.series(assetId, days).then((s) => { if (live) { setData(s); setError(""); } }).catch((e) => live && setError(String(e.message ?? e)));
    return () => { live = false; };
  }, [assetId, days, serverNow]);

  if (error) return <p className="text-sm">{error}</p>;
  if (!data) return <Skeleton className="h-72" />;
  if (!data.ts.length) return <p className="text-sm opacity-70">No readings yet for this generator.</p>;
  const g = data.gauges[gauge] ?? data.gauges[Object.keys(data.gauges)[0]];
  const points = data.ts.map((t, i) => ({ t: new Date(t).getTime(), reading: g.reading[i], expected: g.expected?.[i] ?? null, health: data.health[i] }));
  const resets = data.resets.map((r) => new Date(r).getTime()).filter((r) => r >= points[0].t);

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <Select aria-label="Gauge" className="w-56" value={gauge} onChange={(e) => setGauge(e.target.value)}>
          {Object.entries(data.gauges).map(([k, v]) => <option key={k} value={k}>{v.label} ({v.unit})</option>)}
        </Select>
        <Select aria-label="Period" className="w-36" value={days} onChange={(e) => setDays(Number(e.target.value))}>
          <option value={3}>Last 3 days</option><option value={7}>Last 7 days</option><option value={14}>Last 14 days</option><option value={30}>Last 30 days</option><option value={0}>All readings</option>
        </Select>
        <span className="text-xs opacity-70">● reading &nbsp; — healthy twin at the same load (shifted to this unit&apos;s own normal level)</span>
      </div>
      <div className="h-72 w-full">
        <ResponsiveContainer>
          <ComposedChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid strokeOpacity={0.15} />
            <XAxis dataKey="t" type="number" domain={["dataMin", "dataMax"]} scale="time" tickFormatter={(v) => new Date(v).toLocaleDateString(undefined, { day: "numeric", month: "short" })} fontSize={11} />
            <YAxis domain={["auto", "auto"]} fontSize={11} width={48} />
            <Tooltip labelFormatter={(v) => fmt(new Date(Number(v)).toISOString())} formatter={(v, n) => [v == null ? "—" : `${v} ${g.unit}`, n === "expected" ? "Healthy twin" : "Reading"]} />
            {g.expected && <Line dataKey="expected" stroke="#1e5a85" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />}
            <Scatter dataKey="reading" fill="#1d2528" isAnimationActive={false} />
            {resets.map((r) => <ReferenceLine key={r} x={r} stroke="#78848a" strokeDasharray="4 3" label={{ value: "AI baseline reset", fontSize: 10, position: "insideTopLeft" }} />)}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-1 flex h-3 w-full overflow-hidden rounded" title="AI health class of every reading">
        {points.map((p, i) => <div key={i} style={{ flex: 1, background: p.health ? HEALTH_COLOR[p.health] : "#e2e6e5" }} />)}
      </div>
      <div className="mt-1 flex flex-wrap gap-3 text-xs opacity-80">{Object.entries(HEALTH_COLOR).map(([k, c]) => <span key={k} className="flex items-center gap-1"><span className="inline-block h-2 w-3" style={{ background: c }} />{k}</span>)}<span>AI health per reading</span></div>
    </div>
  );
}

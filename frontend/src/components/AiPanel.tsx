"use client";
import { useEffect, useState } from "react";
import { api, type AiDetail } from "@/lib/api";
import { useStore } from "@/lib/store";
import { FAULT_CATALOG, READING_META, SEVERITIES } from "@/lib/config";
import { fmt, hours, pct } from "@/lib/utils";
import { Badge, Card, SeverityBadge, Skeleton } from "./ui";

const BAR: Record<string, string> = { Normal: "#0ca30c", Warning: "#fab219", High: "#ec835a", Critical: "#d03b3b" };

/** What the AI says about one generator right now, and why (manager also sees the hidden demo truth of twin units). */
export default function AiPanel({ assetId }: { assetId: string }) {
  const serverNow = useStore((s) => s.serverNow);
  const role = useStore((s) => s.user?.role);
  const [d, setD] = useState<AiDetail | null>(null);
  useEffect(() => {
    let live = true;
    api.aiDetail(assetId).then((x) => live && setD(x)).catch(() => undefined);
    return () => { live = false; };
  }, [assetId, serverNow]);
  if (!d) return <Skeleton className="h-64" />;
  const s = d.status;
  const rule = d.alarmRule.threshold == null ? `top class High or Critical, ${d.alarmRule.run} readings in a row` : `chance of High+Critical ≥ ${Math.round(d.alarmRule.threshold * 100)}%, ${d.alarmRule.run} readings in a row`;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <SeverityBadge severity={s.health} />
        <b>{s.faultName ?? (s.health === "Warning" ? "Early signs" : "No fault")}</b>
        {s.learning && <Badge tone="dashed">Learning normal level: {s.n} of 24 readings</Badge>}
      </div>
      <div>
        <div className="flex h-5 overflow-hidden rounded border border-ink/30">{SEVERITIES.map((c) => <div key={c} style={{ width: `${100 * (s.p?.[c] ?? 0)}%`, background: BAR[c] }} title={`${c} ${pct(s.p?.[c])}`} />)}</div>
        <div className="mt-1 flex flex-wrap gap-3 text-xs">{SEVERITIES.map((c) => <span key={c}>{c} {pct(s.p?.[c])}</span>)}</div>
      </div>
      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div><dt className="text-xs opacity-70">Model</dt><dd className="font-medium">{d.model}</dd></div>
        <div><dt className="text-xs opacity-70">Latest reading</dt><dd className="font-medium">{fmt(s.last_ts)}{s.kW != null && ` · ${s.kW} kW`}</dd></div>
        <div><dt className="text-xs opacity-70">Time to Critical</dt><dd className="font-medium">{s.health === "Critical" ? "Critical now" : hours(s.to_critical)}</dd></div>
        <div><dt className="text-xs opacity-70">Fault confidence</dt><dd className="font-medium">{s.faultName ? pct(s.fault_prob) : "—"}</dd></div>
        <div className="col-span-2"><dt className="text-xs opacity-70">Alarm rule (chosen on validation data)</dt><dd className="font-medium">{rule}</dd></div>
      </dl>
      <div>
        <h3 className="mb-1 text-sm font-semibold">What moved since the start of the record</h3>
        {s.signals.length ? <ul className="space-y-1 text-sm">{s.signals.map((x) => <li key={x.gauge} className="flex justify-between rounded border border-ink/15 px-2 py-1"><span>{READING_META[x.gauge]?.label ?? x.gauge} {x.change > 0 ? "+" : ""}{x.change} {READING_META[x.gauge]?.unit}</span><b>{Math.abs(x.z).toFixed(1)} × normal scatter</b></li>)}</ul>
          : <p className="text-sm opacity-70">No gauge has moved beyond its normal scatter.</p>}
      </div>
      {s.faultName && FAULT_CATALOG[s.faultName] && <Card className="border-accent"><b>What to check on site</b><p className="text-sm">{FAULT_CATALOG[s.faultName].action}</p></Card>}
      {d.invisible.length > 0 && (
        <div className="rounded border border-dashed border-ink/40 p-3 text-xs">
          <b>Sensor advice:</b> with logbook gauges only, this unit cannot see {d.invisible.filter((x) => x.fixed_by_extra).map((x) => x.name.toLowerCase()).join(", ")} in time. A fuel flow meter, an exhaust thermocouple and a boost gauge make them visible.
        </div>
      )}
      {role === "manager" && d.truth !== undefined && (
        <div className="rounded border border-ink/30 bg-ink/5 p-3 text-xs">
          <b>Demo truth (hidden from the AI):</b>{" "}
          {d.truth ? <>{d.truth.faultName} started {fmt(d.truth.onset)}, severity now {Math.round(d.truth.severity * 100)}%, Critical from {fmt(d.truth.critical_at)}.</> : "no simulated fault – this twin generator is healthy."}
        </div>
      )}
    </div>
  );
}

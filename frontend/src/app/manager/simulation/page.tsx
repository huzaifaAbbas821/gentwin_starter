"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { FastForward } from "lucide-react";
import { Button, Card, Field, Input, PageHeader, Select, SeverityBadge, StatusBadge, toast } from "@/components/ui";
import { api, type SimOverview } from "@/lib/api";
import { useStore } from "@/lib/store";
import { SOURCE_LABEL } from "@/lib/config";
import { fmt } from "@/lib/utils";

const STEPS: [number, string][] = [[1, "+1 hour"], [6, "+6 hours"], [24, "+1 day"], [72, "+3 days"], [168, "+7 days"]];

export default function SimulationPage() {
  const { advanceClock, startSimFault, serverNow } = useStore();
  const [sim, setSim] = useState<SimOverview | null>(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ assetId: "GEN-06", fault: "Battery charging failure", days: 5, shape: "steady" as "steady" | "speeding", target: "Exhaust_Temp" });

  const load = useCallback(() => { api.sim().then(setSim).catch((e) => toast(String(e.message ?? e), "error")); }, []);
  useEffect(() => { load(); }, [load, serverNow]);

  async function advance(h: number) {
    setBusy(true);
    const r = await advanceClock(h);
    setBusy(false);
    if (r) toast(`Clock moved to ${fmt(r.clock)} · ${r.readings} new readings${r.newFaults ? ` · ${r.newFaults} new fault(s) from the AI` : ""}`);
  }
  async function start() {
    const e = await startSimFault(form.assetId, form.fault, form.days, form.shape, form.fault === "Gauge drift" ? form.target : undefined);
    if (e) return toast(e, "error");
    toast(`${form.fault} started on ${form.assetId}. Advance the clock and watch the AI.`); load();
  }
  const twins = sim?.generators.filter((g) => g.source === "DIGITAL_TWIN") ?? [];

  return (
    <>
      <PageHeader title="Simulation (demo control)" subtitle="There are no live sensors in this demo: readings arrive when the demo clock moves. ARC-P / ARC-S replay the REAL ARC Gloria logbook hour by hour; GEN-03…06 are produced by the digital twin, with faults you can start here. The AI never sees the hidden truth." />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <h2 className="mb-2 font-bold">Demo clock</h2>
          <p className="text-2xl font-bold">{fmt(serverNow)}</p>
          <p className="mb-3 text-xs opacity-70">Demo started {fmt(sim?.demoStart)}. Each step adds the readings of that period, runs the AI on every new reading, and opens a fault when the alarm rule fires.</p>
          <div className="flex flex-wrap gap-2">{STEPS.map(([h, l]) => <Button key={h} variant={h === 168 ? "accent" : "outline"} disabled={busy} onClick={() => advance(h)}><FastForward size={14} />{l}</Button>)}</div>
          {busy && <p className="mt-2 text-sm">Running the model on the new readings…</p>}
        </Card>
        <Card>
          <h2 className="mb-2 font-bold">Start a fault on a twin generator</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Generator"><Select value={form.assetId} onChange={(e) => setForm({ ...form, assetId: e.target.value })}>{twins.map((g) => <option key={g.assetId} value={g.assetId}>{g.assetId}{g.sensorSet === "logbook+3" ? " (+3 sensors)" : ""}</option>)}</Select></Field>
            <Field label="Fault"><Select value={form.fault} onChange={(e) => setForm({ ...form, fault: e.target.value })}>{sim?.faults.map((f) => <option key={f.code} value={f.name}>{f.name}</option>)}</Select></Field>
            <Field label="Days until Critical"><Input type="number" min={1} max={30} value={form.days} onChange={(e) => setForm({ ...form, days: Number(e.target.value) })} /></Field>
            <Field label="How it worsens"><Select value={form.shape} onChange={(e) => setForm({ ...form, shape: e.target.value as "steady" | "speeding" })}><option value="steady">Steady wear</option><option value="speeding">Speeding up</option></Select></Field>
            {form.fault === "Gauge drift" && <Field label="Gauge that drifts"><Select value={form.target} onChange={(e) => setForm({ ...form, target: e.target.value })}><option value="Exhaust_Temp">Exhaust temperature</option><option value="Water_Temp">Coolant temperature</option><option value="Oil_Temp">Oil temperature</option></Select></Field>}
          </div>
          <p className="mt-2 text-xs opacity-70">{sim?.faults.find((f) => f.name === form.fault)?.effect}. Air filter, injector and turbocharger faults are invisible on logbook gauges (GEN-03, 04, 06) – try them on GEN-05.</p>
          <div className="mt-3 flex justify-end"><Button onClick={start}>Start fault</Button></div>
        </Card>
        <Card className="lg:col-span-2 p-0">
          <table className="w-full text-sm">
            <thead className="bg-ink text-paper"><tr><th className="p-2 text-left">Generator</th><th className="p-2 text-left">Readings from</th><th className="p-2 text-left">Sensors</th><th className="p-2 text-left">AI says</th><th className="p-2 text-left">Hidden truth (demo only)</th></tr></thead>
            <tbody>{sim?.generators.map((g) => (
              <tr key={g.assetId} className="border-t border-ink/15">
                <td className="p-2"><Link className="font-semibold underline" href={`/manager/generators/${g.assetId}`}>{g.assetId}</Link></td>
                <td className="p-2">{SOURCE_LABEL[g.source]}</td>
                <td className="p-2">{g.sensorSet === "logbook+3" ? "Logbook + 3" : "Logbook"}</td>
                <td className="p-2"><SeverityBadge severity={g.aiHealth} /></td>
                <td className="p-2">{g.source === "LOGBOOK_REPLAY" ? <span className="opacity-70">real data – no labels</span> : g.truth ? <span>{g.truth.faultName}: severity {Math.round(g.truth.severity * 100)}%, Critical from {fmt(g.truth.critical_at)}</span> : <StatusBadge status="Running" />}</td>
              </tr>))}</tbody>
          </table>
        </Card>
        <Card className="lg:col-span-2 text-sm">
          <h2 className="mb-2 font-bold">Suggested 5-minute demo</h2>
          <ol className="list-decimal space-y-1 pl-5">
            <li>Press <b>+7 days</b>: the AI opens faults on GEN-04 (oil cooler), GEN-03 (cooling-water pump) and GEN-05 (air filter) about 3–4 days before they turn Critical.</li>
            <li>Open <Link className="underline" href="/manager/faults">Faults</Link> → <i>Create work order &amp; recommend</i> → approve the top technician.</li>
            <li>Sign in as that technician (e.g. imran@gentwin.pk / tech123), accept, start, record the repair and complete with &quot;Fault rectified&quot;.</li>
            <li>Back here: the hidden truth of that generator is gone and the AI relearns its normal level – the closed loop.</li>
          </ol>
          <p className="mt-2 text-xs opacity-70">To start again: <Link className="underline" href="/manager/settings">Settings → Reset demo data</Link>.</p>
        </Card>
      </div>
    </>
  );
}

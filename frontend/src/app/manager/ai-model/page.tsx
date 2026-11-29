"use client";
import { useEffect, useState } from "react";
import { Badge, Card, PageHeader, Skeleton, Tabs } from "@/components/ui";
import { api, figureUrl, type ModelInfo } from "@/lib/api";
import { SEVERITIES } from "@/lib/config";

const SETS = ["logbook", "logbook+3"] as const;
const f3 = (v: unknown) => (typeof v === "number" ? v.toFixed(3) : "—");
const p0 = (v: unknown) => (typeof v === "number" ? `${Math.round(v * 100)}%` : "—");
const FIGS: [string, string][] = [
  ["ml_confusion_all_logbook.png", "Confusion matrices of all 8 models (logbook gauges)"],
  ["ml_model_comparison.png", "Test balanced accuracy of the 8 models"],
  ["ml_early_warning.png", "Warned at least a day before Critical, by fault"],
  ["faults_detectability.png", "Which fault each gauge can see"],
  ["module3_temperatures.png", "Twin vs real logbook temperatures (validation)"],
  ["arc_health.png", "The AI on the real ARC Gloria logbook"],
];

export default function AiModelPage() {
  const [m, setM] = useState<ModelInfo | null>(null);
  const [err, setErr] = useState("");
  const [set, setSet] = useState<(typeof SETS)[number]>("logbook");
  useEffect(() => { api.model().then(setM).catch((e) => setErr(String(e.message ?? e))); }, []);
  if (err) return <p>{err}</p>;
  if (!m) return <Skeleton className="h-96" />;

  const res = (model: string) => m.results?.find((r) => r.model === model && r.sensors === set);
  const health = res("health class"), fault = res("fault type"), rul = res("readings to Critical");
  const pc = m.perClass?.filter((r) => r.sensors === set) ?? [];
  const cm = m.confusion?.filter((r) => r.sensors === set) ?? [];
  const cell = (t: string, p: string) => cm.find((r) => r.true === t && r.predicted === p)?.count ?? 0;
  const rowSum = (t: string) => SEVERITIES.reduce((s, p) => s + cell(t, p), 0);
  const cmp = (m.comparison ?? []).filter((r) => r.sensors === set).sort((a, b) => b.cv_balanced_accuracy_mean - a.cv_balanced_accuracy_mean);
  const rule = m.alarmRules[set];

  return (
    <>
      <PageHeader title="AI Model" subtitle={`How the platform's AI works and how well it does. ${m.models[set]} · ${m.version}. Every number is read from the training scripts' output files.`} />
      <Card className="mb-5">
        <h2 className="mb-3 font-bold">How it works, step by step</h2>
        <ol className="grid gap-3 text-sm md:grid-cols-5">
          {[
            ["1. Reading", "Every hour the generator logs load (kW) and 10 gauges (13 with the extra sensors)."],
            ["2. Digital twin", "The physics twin of the Caterpillar 3406C says what each gauge SHOULD read at that load."],
            ["3. Features", "Reading − twin (the residual), its 24- and 6-reading means, spread, trend and change since the start of the record."],
            ["4. XGBoost", "Three models: health class (Normal…Critical), fault type (10 faults) and readings left until Critical."],
            ["5. Alarm rule", rule.threshold == null ? `Fault opened when High/Critical is the top class ${rule.run} readings in a row.` : `Fault opened when the chance of High+Critical is ≥ ${Math.round(rule.threshold * 100)}% for ${rule.run} readings in a row (chosen on validation data).`],
          ].map(([t, d]) => <li key={t} className="rounded border border-ink/25 p-3"><b>{t}</b><p className="mt-1 opacity-80">{d}</p></li>)}
        </ol>
        <p className="mt-3 text-xs opacity-70">Trained on 570,000 simulated readings (1,900 episodes: 10 faults × 150 + 400 healthy), each on a real stretch of the ARC Gloria load profile. Test = 25% of the episodes, never seen in training. Chosen as the best of 8 models (cross-validation, then tested once).</p>
      </Card>

      <Tabs tabs={SETS} value={set} onChange={setSet} />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 font-bold">Test results ({set === "logbook" ? "logbook gauges only" : "logbook + 3 extra sensors"})</h2>
          <table className="w-full text-sm"><tbody>
            <tr className="border-b border-ink/15"><td className="py-1">Health class – balanced accuracy</td><td className="py-1 text-right font-bold">{f3(health?.balanced_accuracy)}</td></tr>
            <tr className="border-b border-ink/15"><td className="py-1">Health class – macro F1</td><td className="py-1 text-right font-bold">{f3(health?.macro_F1)}</td></tr>
            <tr className="border-b border-ink/15"><td className="py-1">Critical recall (Critical readings caught)</td><td className="py-1 text-right font-bold">{p0(health?.recall_Critical)}</td></tr>
            <tr className="border-b border-ink/15"><td className="py-1">Fault type – balanced accuracy (from High on)</td><td className="py-1 text-right font-bold">{f3(fault?.balanced_accuracy)}</td></tr>
            <tr><td className="py-1">Readings left until Critical – mean error (fixed guess: {Number(rul?.MAE_if_always_median ?? 0).toFixed(1)})</td><td className="py-1 text-right font-bold">{Number(rul?.MAE_readings ?? 0).toFixed(1)}</td></tr>
          </tbody></table>
        </Card>
        <Card>
          <h2 className="mb-3 font-bold">Per class: precision, recall, F1</h2>
          <table className="w-full text-sm"><thead><tr className="text-left"><th>Class</th><th>Precision</th><th>Recall</th><th>F1</th><th>Readings</th></tr></thead>
            <tbody>{pc.map((r) => <tr key={r.class} className="border-t border-ink/15"><td className="py-1">{r.class}</td><td>{f3(r.precision)}</td><td>{f3(r.recall)}</td><td>{f3(r.f1)}</td><td>{r.support.toLocaleString()}</td></tr>)}</tbody></table>
        </Card>
        <Card>
          <h2 className="mb-3 font-bold">Confusion matrix (test readings)</h2>
          <table className="w-full text-center text-sm"><thead><tr><th className="text-left">Truth ↓ / AI →</th>{SEVERITIES.map((c) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>{SEVERITIES.map((t) => <tr key={t} className="border-t border-ink/15"><td className="py-1 text-left font-semibold">{t}</td>{SEVERITIES.map((p) => { const n = cell(t, p), share = rowSum(t) ? n / rowSum(t) : 0; return <td key={p} className="py-1" style={{ background: `rgba(30,90,133,${share * 0.7})`, color: share > 0.5 ? "white" : undefined }}>{Math.round(share * 100)}%<div className="text-[10px] opacity-80">{n.toLocaleString()}</div></td>; })}</tr>)}</tbody></table>
          <p className="mt-2 text-xs opacity-70">With logbook gauges, the Critical readings called Normal are all air-filter, injector or turbocharger faults – the logbook cannot see them; the 3 extra sensors fix that.</p>
        </Card>
        <Card>
          <h2 className="mb-3 font-bold">Early warning (test episodes)</h2>
          <table className="w-full text-sm"><thead><tr className="text-left"><th>System</th><th>Before Critical</th><th>A day ahead</th><th>False alarms</th></tr></thead>
            <tbody>{m.earlyWarning?.map((r) => <tr key={r.system} className="border-t border-ink/15"><td className="py-1">{r.system}</td><td>{p0(r.before)}</td><td>{p0(r.dayAhead)}</td><td>{r.healthyFalse} of {r.healthy} healthy</td></tr>)}</tbody></table>
          <p className="mt-2 text-xs opacity-70">Gauge alarms = the ship&apos;s normal operating ranges. Only an alarm after the fault started counts as a warning.</p>
        </Card>
        <Card className="lg:col-span-2 p-0">
          <div className="p-4 pb-2"><h2 className="font-bold">Why XGBoost: comparison of 8 models</h2><p className="text-xs opacity-70">Same features and split for all; each tuned with 6 settings × 5-fold GroupKFold on training episodes; tested once. Winner chosen by cross-validation only.</p></div>
          <div className="overflow-x-auto"><table className="w-full text-sm">
            <thead className="bg-ink text-paper"><tr><th className="p-2 text-left">Model</th><th className="p-2 text-left">CV balanced acc</th><th className="p-2 text-left">CV Critical recall</th><th className="p-2 text-left">Test balanced acc</th><th className="p-2 text-left">Test macro F1</th><th className="p-2 text-left">Train (min)</th><th className="p-2 text-left">ms / 1,000 readings</th></tr></thead>
            <tbody>{cmp.map((r) => <tr key={r.model} className="border-t border-ink/15"><td className="p-2">{r.model} {r.model === "XGBoost" && <Badge tone="accent">platform model</Badge>}</td><td className="p-2">{f3(r.cv_balanced_accuracy_mean)} ± {f3(r.cv_balanced_accuracy_std)}</td><td className="p-2">{f3(r.cv_critical_recall_mean)}</td><td className="p-2 font-semibold">{f3(r.test_balanced_accuracy)}</td><td className="p-2">{f3(r.test_macro_F1)}</td><td className="p-2">{r.train_minutes.toFixed(1)}</td><td className="p-2">{r.test_infer_ms_per_1000.toFixed(1)}</td></tr>)}</tbody>
          </table></div>
        </Card>
        {FIGS.filter(([f]) => m.figures.includes(f)).map(([f, cap]) => (
          <Card key={f}><h3 className="mb-2 text-sm font-semibold">{cap}</h3>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={figureUrl(f)} alt={cap} className="w-full rounded border border-ink/15" loading="lazy" />
          </Card>
        ))}
      </div>
    </>
  );
}

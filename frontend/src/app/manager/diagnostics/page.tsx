"use client";
import { useState } from "react";
import Link from "next/link";
import type { ColumnDef } from "@tanstack/react-table";
import { Play } from "lucide-react";
import { Badge, Button, Card, Field, LinkButton, Modal, PageHeader, Select, SeverityBadge, Tabs, toast } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { useStore } from "@/lib/store";
import { useSimulatedLoad } from "@/lib/hooks";
import { FAULT_CATALOG, READING_META, SEVERITIES, SOURCE_LABEL } from "@/lib/config";
import { fmt, hours, pct } from "@/lib/utils";
import type { DiagnosticRecord } from "@/lib/types";

const TABS = ["All", "Engine", "Electrical", "Instrumentation"] as const;
const BAR: Record<string, string> = { Normal: "bg-[#0ca30c]", Warning: "bg-[#fab219]", High: "bg-[#ec835a]", Critical: "bg-[#d03b3b]" };

export default function DiagnosticsPage() {
  const { diagnostics, generators, faults, runDiagnostic } = useStore();
  const loading = useSimulatedLoad();
  const [tab, setTab] = useState<(typeof TABS)[number]>("All");
  const [selected, setSelected] = useState<DiagnosticRecord | null>(null);
  const [runOpen, setRunOpen] = useState(false);
  const [asset, setAsset] = useState("");
  const [busy, setBusy] = useState(false);

  const data = diagnostics.filter((d) => tab === "All" || d.subsystem === tab);

  async function run() {
    const target = asset || generators.find((g) => g.active)?.id;
    if (!target) return toast("Register an asset first");
    setBusy(true);
    const d = await runDiagnostic(target);
    setBusy(false);
    if (!d) return;
    setRunOpen(false); setSelected(d);
    toast(`Diagnostic ${d.id}: ${d.predictedClass} (${d.severity})`);
  }

  const columns: ColumnDef<DiagnosticRecord>[] = [
    { id: "t", header: "Time", accessorFn: (d) => d.timestamp, cell: ({ row }) => fmt(row.original.timestamp) },
    { header: "Asset", accessorFn: (d) => d.assetId },
    { header: "AI says", accessorFn: (d) => d.predictedClass },
    { id: "s", header: "Health", accessorFn: (d) => d.severity, cell: ({ row }) => <SeverityBadge severity={row.original.severity} /> },
    { id: "c", header: "Confidence", accessorFn: (d) => d.confidence, cell: ({ row }) => pct(row.original.confidence) },
    { header: "Why recorded", accessorFn: (d) => d.trigger ?? "" },
    { header: "Model", accessorFn: (d) => d.modelName },
  ];

  const linkedFault = selected && faults.find((f) => f.diagnosticId === selected.id);

  return (
    <>
      <PageHeader title="Diagnostics" subtitle="What the AI (XGBoost on physics-residual features from the digital twin) said, and when. A record is made when a generator's health class changes, when the alarm rule opens a fault, or when you run the model."
        actions={<Button variant="accent" onClick={() => setRunOpen(true)}><Play size={15} />Run diagnostic now</Button>} />
      <Tabs tabs={TABS} value={tab} onChange={setTab} />
      <DataTable data={data} columns={columns} loading={loading} onRowClick={setSelected} searchPlaceholder="Search asset, class, model…" emptyTitle="No diagnostic records yet" />

      <Modal open={runOpen} onClose={() => setRunOpen(false)} title="Run the AI model on the latest readings">
        <Field label="Asset"><Select value={asset} onChange={(e) => setAsset(e.target.value)}>{generators.filter((g) => g.active).map((g) => <option key={g.id} value={g.id}>{g.id} · {g.siteName}</option>)}</Select></Field>
        <p className="mt-3 text-xs opacity-70">The backend compares every gauge with what the healthy digital twin expects at the logged load, builds the 24-reading features and runs the trained XGBoost model for this generator&apos;s sensor set. Nothing is random.</p>
        <div className="mt-4 flex justify-end gap-2"><Button variant="outline" onClick={() => setRunOpen(false)}>Cancel</Button><Button onClick={run} disabled={busy}>{busy ? "Running…" : "Run diagnostic"}</Button></div>
      </Modal>

      <Modal open={!!selected} onClose={() => setSelected(null)} title={selected ? `Diagnostic ${selected.id}` : ""} wide>
        {selected && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-3"><SeverityBadge severity={selected.severity} /><b>{selected.predictedClass}</b><Badge tone="outline">{selected.subsystem}</Badge>{selected.learning && <Badge tone="dashed">Still learning this generator&apos;s normal level</Badge>}</div>
            <Card><div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
              {([["Asset", selected.assetId], ["Reading time", fmt(selected.timestamp)], ["Confidence", pct(selected.confidence)], ["Model", `${selected.modelName} v${selected.modelVersion}`], ["Readings from", SOURCE_LABEL[selected.dataSource] ?? selected.dataSource], ["Critical in", selected.severity === "Critical" ? "Critical now" : hours(selected.toCriticalHours)]] as const).map(([k, v]) => <div key={k}><div className="text-xs opacity-70">{k}</div><b>{v}</b></div>)}
            </div>{selected.trigger && <p className="mt-2 text-xs opacity-70">Recorded because: {selected.trigger}</p>}</Card>
            {selected.probabilities && (
              <div><h3 className="mb-2 font-semibold">Health class probabilities</h3>
                <div className="flex h-5 overflow-hidden rounded border border-ink/30">{SEVERITIES.map((c) => <div key={c} className={BAR[c]} style={{ width: `${100 * (selected.probabilities?.[c] ?? 0)}%` }} title={`${c} ${pct(selected.probabilities?.[c])}`} />)}</div>
                <div className="mt-1 flex flex-wrap gap-3 text-xs">{SEVERITIES.map((c) => <span key={c}>{c} {pct(selected.probabilities?.[c])}</span>)}</div>
              </div>
            )}
            {!!selected.signals?.length && (
              <div><h3 className="mb-2 font-semibold">What moved (against the healthy twin, since the start of the record)</h3>
                <ul className="space-y-1 text-sm">{selected.signals.map((s) => <li key={s.gauge} className="flex justify-between rounded border border-ink/15 px-2 py-1"><span>{READING_META[s.gauge]?.label ?? s.gauge}: {s.change > 0 ? "+" : ""}{s.change} {READING_META[s.gauge]?.unit}</span><b>{Math.abs(s.z).toFixed(1)} × normal scatter</b></li>)}</ul>
              </div>
            )}
            <div><h3 className="mb-2 font-semibold">Input readings</h3>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">{Object.entries(selected.inputSummary).map(([k, v]) => <div key={k} className="rounded border border-ink/20 p-2 text-sm"><div className="text-xs opacity-70">{READING_META[k]?.label ?? k}</div><b>{v} {READING_META[k]?.unit}</b></div>)}</div></div>
            {FAULT_CATALOG[selected.predictedClass] && selected.severity !== "Normal" && <Card className="border-accent"><b>What to check on site</b><p className="text-sm">{FAULT_CATALOG[selected.predictedClass].action}</p></Card>}
            <div className="flex flex-wrap justify-end gap-2">
              {linkedFault && <LinkButton variant="outline" href="/manager/faults">View fault {linkedFault.id}</LinkButton>}
              {linkedFault && !linkedFault.workOrderId && <LinkButton variant="accent" href={`/manager/recommendations?fault=${linkedFault.id}`}>Recommend technician</LinkButton>}
              <Link href={`/manager/generators/${selected.assetId}`} className="self-center text-sm underline">Open asset</Link>
            </div>
          </div>
        )}
      </Modal>
    </>
  );
}

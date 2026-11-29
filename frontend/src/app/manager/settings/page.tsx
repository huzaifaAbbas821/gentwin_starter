"use client";
import { useState } from "react";
import { Badge, Button, Card, ConfirmDialog, Field, Input, PageHeader, toast } from "@/components/ui";
import { useStore } from "@/lib/store";
import { GENERATOR_MODEL } from "@/lib/config";

export default function SettingsPage() {
  const { user, resetDemo } = useStore();
  const [confirm, setConfirm] = useState(false);
  const [prefs, setPrefs] = useState({ critical: true, parts: true, completion: true });

  return (
    <>
      <PageHeader title="Profile & Settings" />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 font-bold">Profile</h2>
          <div className="space-y-3">
            <Field label="Name"><Input value={user?.name ?? ""} readOnly disabled /></Field>
            <Field label="Email"><Input value={user?.email ?? ""} readOnly disabled /></Field>
            <Field label="Role"><Input value="Manager" readOnly disabled /></Field>
          </div>
        </Card>

        <Card>
          <h2 className="mb-3 font-bold">Project configuration (fixed)</h2>
          <p className="text-sm">Generator model: <Badge tone="accent">{GENERATOR_MODEL}</Badge> (260 ekW / 325 kVA, 1800 rpm)</p>
          <p className="mt-2 text-xs opacity-70">The digital twin and the AI are built for this one engine model (the first defense panel asked for one specific model). Fault classes and gauges come from <code>backend/catalog.py</code>.</p>
        </Card>

        <Card>
          <h2 className="mb-3 font-bold">Notification preferences (UI only)</h2>
          {([["critical", "Critical & High alerts"], ["parts", "Part requests"], ["completion", "Task completion"]] as const).map(([k, label]) => (
            <label key={k} className="mb-2 flex items-center gap-2 text-sm"><input type="checkbox" className="accent-ink" checked={prefs[k]} onChange={(e) => setPrefs({ ...prefs, [k]: e.target.checked })} />{label}</label>
          ))}
          <Button size="sm" variant="outline" onClick={() => toast("Preferences saved (local only)")}>Save</Button>
        </Card>

        <Card>
          <h2 className="mb-3 font-bold">Demo data</h2>
          <p className="mb-3 text-sm">All data lives in the backend database (data/platform/backend.db). Reset rebuilds the demo: six generators, the first week of readings, no faults or work orders yet (takes about a minute).</p>
          <Button variant="outline" onClick={() => setConfirm(true)}>Reset demo data</Button>
        </Card>
      </div>
      <ConfirmDialog open={confirm} title="Reset all demo data?" message="Every fault, work order, assignment and part change will be deleted and the demo clock goes back to 8 July 2025." confirmLabel="Reset"
        onCancel={() => setConfirm(false)} onConfirm={async () => { setConfirm(false); toast("Rebuilding the demo…"); await resetDemo(); toast("Demo data reset"); }} />
    </>
  );
}
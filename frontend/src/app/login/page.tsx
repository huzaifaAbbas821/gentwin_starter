"use client";
import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Zap } from "lucide-react";
import { Button, Card, Field, Input } from "@/components/ui";
import { useStore } from "@/lib/store";
import { useMounted } from "@/lib/hooks";
import { APP_NAME } from "@/lib/config";

export default function LoginPage() {
  const router = useRouter();
  const mounted = useMounted();
  const { user, login } = useStore();   
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (mounted && user) router.replace(user.role === "manager" ? "/manager/dashboard" : "/technician/dashboard");
  }, [mounted, user, router]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const r = await login(email.trim(), password);
    if (r.error) setError(r.error);
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden flex-col justify-between bg-ink p-10 text-paper lg:flex">
        <div className="flex items-center gap-2 text-xl font-bold"><span className="rounded bg-accent p-1.5 text-ink"><Zap /></span>{APP_NAME}</div>
        <div>
          <h1 className="text-4xl font-bold leading-tight">Digital twin + AI predictive maintenance for <span className="text-accent">Caterpillar 3406C generator sets</span></h1>
          <p className="mt-4 max-w-md opacity-80">A physics digital twin, an XGBoost model trained on 570,000 simulated readings and tested on a real ship&apos;s logbook: detect faults early, send the right technician, and learn from every repair.</p>
        </div>
        <p className="text-xs opacity-60">Final Year Project · Bahria University, Islamabad</p>
      </div>
      <div className="flex items-center justify-center p-6">
        <Card className="w-full max-w-md p-6">
          <h2 className="text-2xl font-bold">Sign in</h2>
          <p className="mb-5 text-sm opacity-70">Use a demo account. The backend (START_GENTWIN.bat) must be running.</p>
          <form onSubmit={submit} className="space-y-4">
            <Field label="Email"><Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="manager@gentwin.pk" /></Field>
            <Field label="Password" error={error}><Input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
            <Button type="submit" className="w-full">Sign in</Button>
          </form>
          <div className="mt-3 text-right text-sm"><Link href="/forgot-password" className="underline">Forgot password?</Link></div>
          <div className="mt-5 rounded-md border border-dashed border-ink/50 p-3 text-xs">
            <div className="mb-2 font-semibold">Demo accounts</div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" onClick={() => { setEmail("manager@gentwin.pk"); setPassword("manager123"); }}>Manager</Button>
              <Button size="sm" variant="outline" onClick={() => { setEmail("imran@gentwin.pk"); setPassword("tech123"); }}>Technician (Imran – cooling, Rawalpindi)</Button>
              <Button size="sm" variant="outline" onClick={() => { setEmail("sana@gentwin.pk"); setPassword("tech123"); }}>Technician (Sana – fuel & turbo, Lahore)</Button>
              <Button size="sm" variant="outline" onClick={() => { setEmail("zainab@gentwin.pk"); setPassword("tech123"); }}>Technician (Zainab – lubrication, Faisalabad)</Button>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
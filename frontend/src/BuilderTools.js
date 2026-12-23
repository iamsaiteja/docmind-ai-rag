import React, { useEffect, useRef, useState } from "react";
import axios from "axios";
import { API, API_TIMEOUT } from "./apiClient";

const button = "rounded-xl border border-current px-3 py-2 text-sm font-semibold disabled:opacity-50 hover:underline";
const input = "block mt-1 mb-3 w-full rounded-lg border border-teal-200 bg-white px-3 py-2 text-ink";
const money = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });

export function Recovery({ close }) {
  const [step, setStep] = useState("forgot");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const payload = Object.fromEntries(new FormData(event.currentTarget));
    try {
      await axios.post(API + "/auth/" + step, payload, { timeout: API_TIMEOUT });
      setStep(step === "forgot" ? "reset" : "done");
    } catch (err) {
      setError(err.response?.data?.detail || "Request failed. Please try again.");
    } finally { setBusy(false); }
  }
  return <main className="min-h-screen grid place-items-center p-4 bg-teal-50 text-ink">
    <section className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-lg">
      <h1 className="text-xl font-bold mb-4">Reset your password</h1>
      {step === "done" ? <p role="status">Password changed. Sign in again on each device.</p> :
        <form key={step} onSubmit={submit}>
          {step === "forgot" ? <>
            <p className="text-sm mb-4">For email accounts only. Google users should continue with Google.</p>
            <label>Account email<input type="email" name="email" required autoComplete="email" className={input} /></label>
          </> : <>
            <p className="text-sm mb-4">If this account is eligible, a code is on its way. It expires in 15 minutes.</p>
            <label>Email code<input name="code" required autoComplete="one-time-code" className={input} /></label>
            <label>New password (12+ characters)<input name="password" type="password" minLength={12} maxLength={128} required autoComplete="new-password" className={input} /></label>
          </>}
          <button className={button} disabled={busy}>{step === "forgot" ? "Send reset code" : "Save password"}</button>
        </form>}
      {error && <p role="alert" className="mt-3 text-brand">{error}</p>}
      <button onClick={close} disabled={busy} className="text-sm font-semibold mt-5 text-brand">Back to sign in</button>
    </section>
  </main>;
}

export function ShareAnswer({ text }) {
  function share() {
    if (!window.confirm("Open this answer in WhatsApp? Its text will be shared with WhatsApp. Check for private details before continuing.")) return;
    window.open("https://wa.me/?text=" + encodeURIComponent(text), "_blank", "noopener,noreferrer");
  }
  return text?.length <= 1500 ? <button onClick={share} className="py-2 text-xs font-semibold text-ink/75 hover:underline">Share on WhatsApp</button> : null;
}

function save(blob, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}

export function Estimates({ api, close }) {
  const dialog = useRef(null);
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const el = dialog.current;
    el.showModal();
    return () => el.close();
  }, []);
  async function run(action) {
    setBusy(true);
    setError("");
    try {
      const binary = { responseType: "blob" };
      if (action === "sample") {
        save((await api.get("/boq/template", binary)).data, "BOQ-template.xlsx");
      } else {
        const body = new FormData();
        body.append("file", file);
        if (action === "export") save((await api.post("/boq?export=true", body, binary)).data, "BOQ-comparison.xlsx");
        else setResult((await api.post("/boq", body)).data);
      }
    } catch (err) {
      setError(err.response?.data?.detail || "Could not process this request. Try the template.");
    } finally { setBusy(false); }
  }
  return <dialog ref={dialog} onCancel={close} aria-labelledby="estimate-title" className="m-auto w-[94vw] max-w-xl max-h-[90dvh] rounded-2xl bg-page text-ink p-5 backdrop:bg-black/60">
    <div className="flex justify-between items-center mb-4">
      <h2 id="estimate-title" className="text-xl font-bold">BOQ &amp; quotations</h2>
      <button className={button} onClick={close}>Close</button>
    </div>
    <p className="text-sm mb-3">Use one Excel sheet with Supplier, Item, Unit, Quantity and Rate (₹). Repeat the basket for each supplier. Use values only, up to 1,000 rows and 2 MiB.</p>
    <button disabled={busy} onClick={() => run("sample")} className="text-sm underline">Download sample XLSX</button>
    <input type="file" aria-label="BOQ workbook" accept=".xlsx" className="block text-sm w-full my-4" disabled={busy}
      onChange={e => { setFile(e.target.files[0]); setResult(null); setError(""); }} />
    <button disabled={!file || busy} onClick={() => run("compare")} className={button}>{busy ? "Working…" : "Calculate totals"}</button>
    {error && <p role="alert" className="mt-3 text-brand">{error}</p>}
    {result && <section className="my-4">
      {result.totals.map(([name, total]) => <div className="flex justify-between gap-3 border-b border-ink/15 py-2 break-all" key={name}>
        <span>{name}</span><strong className="shrink-0">{money.format(total)}</strong>
      </div>)}
      <p role="status" className="my-3 font-medium">{!result.comparable ? "Items, units or quantities differ. No winner selected." :
        result.lowest.length ? "Lowest total · " + result.lowest.join(", ") : "Single supplier estimate"}</p>
      <div className="max-h-48 overflow-auto mb-3">
        {result.items.map(([supplier, item, unit, qty, rate, cost], i) =>
          <p className="text-xs py-1 break-words" key={i}>{supplier} · {item} · {qty} {unit} × {money.format(rate)} = {money.format(cost)}</p>)}
      </div>
      <button className={button} onClick={() => run("export")} disabled={busy}>Export comparison</button>
    </section>}
    <p className="mt-4 text-xs opacity-80">Only entered rates are included. No extra taxes or freight are added. This workbook is processed separately from AI chat and is not saved.</p>
  </dialog>;
}

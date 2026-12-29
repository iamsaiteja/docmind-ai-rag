import React, { useState } from "react";

export default function AgentMetrics({ api }) {
  const [report, setReport] = useState(null);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  async function refresh() {
    setBusy(true);
    setError(false);
    try {
      setReport((await api.get("/admin/agent-metrics")).data);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  return <>
    <button className="text-sm underline" onClick={refresh} disabled={busy}>Agent metrics</button>
    {(report || error) && <div className="fixed inset-0 z-50 bg-black/50 grid place-items-center p-4">
      <section role="dialog" aria-label="Agent metrics" className="bg-white text-slate-900 rounded-2xl p-5 w-full max-w-lg max-h-[85vh] overflow-auto text-sm">
        <div className="flex justify-between items-center mb-3">
          <strong>Agent metrics</strong>
          <button onClick={() => { setReport(null); setError(false); }}>Close</button>
        </div>
        {error && <p role="alert">Unable to load metrics.</p>}
        {report && <>
          <p>Last {report.requests} requests within 30 days · {report.mean_ms} ms average</p>
          <p>{report.known_tokens} reported tokens across {report.metered} metered requests</p>
          <p className="my-3">{report.drift == null ? "Topic drift needs 100 requests." :
            (report.alert ? "Review topic shift" : "Topic shift") + " · " + Math.round(report.drift * 100) + "% across two groups of 50"}</p>
          <div className="flex gap-2 flex-wrap">{Object.entries(report.outcomes).map(([name, count]) =>
            <span className="rounded-lg bg-slate-100 p-2" key={name}>{name} · {count}</span>)}</div>
          <h3 className="font-semibold mt-4">Recent activity</h3>
          {report.recent.map(row => <div className="py-2 border-b" key={row.id}>
            {row.kind} · {row.topic} · {row.outcome} · {row.ms} ms
            <div className="text-xs">{new Date(row.at * 1000).toLocaleString()} · {row.model} · {row.policy}</div>
          </div>)}
        </>}
      </section>
    </div>}
  </>;
}

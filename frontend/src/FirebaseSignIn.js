import React, { useRef, useState } from "react";
import { googleLogin } from "./googleSession";

const messages = {
  "auth/popup-closed-by-user": "Google sign-in was closed. Try again when you’re ready.",
  "auth/popup-blocked": "Allow pop-ups for DocMind, then try Google sign-in again.",
  "auth/network-request-failed": "Could not reach the sign-in service. Check your connection.",
};

export default function FirebaseSignIn({ pending, setPending, clearError, exchange, apiError, actionClass }) {
  const [message, setMessage] = useState("");
  const [remember, setRemember] = useState(true);
  const active = useRef(false);

  async function signIn() {
    if (active.current || pending) return;
    active.current = true;
    setPending("google");
    clearError();
    setMessage("");
    try {
      await googleLogin(remember, exchange);
    } catch (error) {
      setMessage(error.response ? apiError(error) : messages[error.code] || "Google sign-in could not be completed. Please try again.");
    } finally {
      active.current = false;
      setPending("");
    }
  }

  return (
    <div className="mt-3 space-y-3 border-t border-teal-100 pt-3">
      <label className="flex gap-2 text-sm items-center">
        <input type="checkbox" className="accent-teal-700 h-4 w-4" disabled={Boolean(pending)}
          checked={remember} onChange={e => setRemember(e.target.checked)} />
        Keep me signed in with Google on this device
      </label>
      <p className="text-xs text-ink/70">Turn this off on shared devices.</p>
      <button type="button" className={`${actionClass} w-full border border-teal-300 bg-white text-ink enabled:hover:bg-teal-50`}
        disabled={Boolean(pending)} onClick={signIn}>
        {pending === "google" ? "Opening Google sign-in…" : "Continue with Google"}
      </button>
      {message && <p className="rounded-lg bg-teal-50 p-3 text-sm text-teal-800" role="alert">{message}</p>}
    </div>
  );
}

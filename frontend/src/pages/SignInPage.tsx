import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Welcome } from "../components/Welcome";

export function SignInPage({ blocked, onSignedIn }: { blocked: string; onSignedIn: () => void }) {
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  const signIn = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setProblem("");
    try {
      await api("/login", "POST", Object.fromEntries(new FormData(event.currentTarget)));
      onSignedIn();
    } catch (error) {
      setProblem((error as Error).message);
      setBusy(false);
    }
  };

  return (
    <Welcome title="Sign in">
      <form onSubmit={signIn} className="space-y-4">
        <label className="block">Email<input className="field mt-1" name="email" type="email" autoComplete="username" required /></label>
        <label className="block">Password<input className="field mt-1" name="password" type="password" autoComplete="current-password" required /></label>
        {(problem || blocked) && <p role="alert" className="text-bad-ink">{problem || blocked}</p>}
        <button className="button button-main w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
      <p className="mt-6 text-soft">Does your bank need access? <Link className="text-brand underline" to="/signup">Ask for an account</Link></p>
    </Welcome>
  );
}

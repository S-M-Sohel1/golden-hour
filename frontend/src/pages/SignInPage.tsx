import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, useAction } from "../api";
import { Welcome } from "../components/Welcome";

export function SignInPage({ blocked, onSignedIn }: { blocked: string; onSignedIn: () => void }) {
  const { busy, problem, run } = useAction();

  const signIn = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const login = Object.fromEntries(new FormData(event.currentTarget));
    run(async () => {
      await api("/login", "POST", login);
      onSignedIn();
    });
  };

  return (
    <Welcome title="Sign in">
      <form onSubmit={signIn} className="space-y-4">
        <label className="block">Email<input className="field mt-1" name="email" type="email" autoComplete="username" required /></label>
        <label className="block">Password<input className="field mt-1" name="password" type="password" autoComplete="current-password" required /></label>
        {(problem || blocked) && <p role="alert" className="text-bad-ink">{problem || blocked}</p>}
        <button className="button button-main w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
      <p className="mt-6 text-soft">Does your bank need access? <Link className="link" to="/signup">Ask for an account</Link></p>
    </Welcome>
  );
}

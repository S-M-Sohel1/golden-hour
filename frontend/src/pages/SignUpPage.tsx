import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, useAction } from "../api";
import { Welcome } from "../components/Welcome";
import { BANKS } from "../types";

export function SignUpPage() {
  const [sent, setSent] = useState(false);
  const { busy, problem, run } = useAction();

  const signUp = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const request = Object.fromEntries(new FormData(event.currentTarget));
    run(async () => {
      await api("/signup", "POST", request);
      setSent(true);
    });
  };

  if (sent) {
    return (
      <Welcome title="Waiting for approval">
        <p>Your request was sent. An administrator checks it first. After that you can sign in and see your bank's cases.</p>
        <p className="mt-6"><Link className="link" to="/">Back to sign in</Link></p>
      </Welcome>
    );
  }
  return (
    <Welcome title="Ask for a bank account">
      <form onSubmit={signUp} className="space-y-4">
        <label className="block">Your name<input className="field mt-1" name="name" autoComplete="name" minLength={2} required /></label>
        <label className="block">Work email<input className="field mt-1" name="email" type="email" autoComplete="username" required /></label>
        <label className="block">Bank
          <select className="field mt-1" name="bank" required defaultValue="">
            <option value="" disabled>Choose your bank</option>
            {BANKS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        </label>
        <label className="block">Password<input className="field mt-1" name="password" type="password" autoComplete="new-password" minLength={8} required /><span className="text-sm text-soft">At least 8 characters</span></label>
        {problem && <p role="alert" className="text-bad-ink">{problem}</p>}
        <button className="button button-main w-full" disabled={busy}>{busy ? "Sending…" : "Send request"}</button>
      </form>
      <p className="mt-6 text-soft">Already approved? <Link className="link" to="/">Sign in</Link></p>
    </Welcome>
  );
}

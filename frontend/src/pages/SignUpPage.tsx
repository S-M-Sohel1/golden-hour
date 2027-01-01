import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Welcome } from "../components/Welcome";

const BANKS = [["BCB", "Byte City Bank"], ["DOEL", "Doel Wallet"], ["NEON", "Neon Bank"], ["OHB", "Old Harbour Bank"], ["SKY", "Skyline Bank"]];

export function SignUpPage() {
  const [sent, setSent] = useState(false);
  const [problem, setProblem] = useState("");

  const signUp = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setProblem("");
    try {
      await api("/signup", "POST", Object.fromEntries(new FormData(event.currentTarget)));
      setSent(true);
    } catch (error) {
      setProblem((error as Error).message);
    }
  };

  if (sent) {
    return (
      <Welcome title="Waiting for approval">
        <p>Your request was sent. An administrator checks it first. After that you can sign in and see your bank's cases.</p>
        <p className="mt-6"><Link className="text-brand underline" to="/">Back to sign in</Link></p>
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
        <button className="button button-main w-full">Send request</button>
      </form>
      <p className="mt-6 text-soft">Already approved? <Link className="text-brand underline" to="/">Sign in</Link></p>
    </Welcome>
  );
}

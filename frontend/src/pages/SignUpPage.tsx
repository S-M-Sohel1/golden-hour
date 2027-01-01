import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, ApiError, useAction } from "../api";
import { checkEmail, FieldRow, focusField, PasswordField, TextField, useChecks, wrong } from "../components/Field";
import { Welcome } from "../components/Welcome";
import { BANKS } from "../types";

const PASSWORD_RULES: [string, (password: string) => boolean][] = [
  ["At least 8 characters", (password) => [...password].length >= 8],
  ["At least one letter", (password) => /\p{L}/u.test(password)],
  ["At least one number", (password) => /\p{Nd}/u.test(password)],
];

const CHECKS = {
  name: (value: string) => (value.trim().length >= 2 ? undefined : value.trim() ? "Use at least 2 characters." : "Enter your name."),
  email: checkEmail,
  bank: (value: string) => (value ? undefined : "Choose your bank."),
  password: (value: string) => {
    if (!value) return "Choose a password.";
    return PASSWORD_RULES.every(([, met]) => met(value)) ? undefined : "This password is too weak.";
  },
};

export function SignUpPage() {
  const [sent, setSent] = useState(false);
  const [password, setPassword] = useState("");
  const { busy, problem, run } = useAction();
  const { errors, setErrors, clear, onBlur, read } = useChecks(CHECKS);

  const signUp = (event: FormEvent<HTMLFormElement>) => {
    const form = event.currentTarget;
    const request = read(event);
    if (!request) return;
    run(async () => {
      try {
        await api("/signup", "POST", { ...request, name: request.name.trim(), email: request.email.trim() });
      } catch (error) {
        const fields = error instanceof ApiError ? (error.status === 409 ? { email: error.message } : error.fields) : {};
        const first = Object.keys(CHECKS).find((name) => name in fields);
        if (!first) throw error;
        setErrors(fields);
        focusField(form, first);
        return;
      }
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
      <form onSubmit={signUp} onBlur={onBlur} noValidate className="space-y-2">
        <TextField name="name" label="Your name" autoComplete="name" maxLength={80} error={errors.name} onChange={() => clear("name")} />
        <TextField name="email" label="Work email" type="email" autoComplete="username" maxLength={120} error={errors.email} onChange={() => clear("email")} />
        <FieldRow name="bank" label="Bank" error={errors.bank}>
          <select className="field" defaultValue="" onChange={() => clear("bank")} {...wrong("bank", errors.bank)}>
            <option value="" disabled>Choose your bank</option>
            {BANKS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        </FieldRow>
        <PasswordField name="password" label="Password" autoComplete="new-password" error={errors.password} hint="password-rules" onChange={(e) => { setPassword(e.target.value); clear("password"); }} />
        <ul id="password-rules" className="pb-3 text-sm">
          {PASSWORD_RULES.map(([rule, met]) => (
            <li key={rule} className={met(password) ? "text-good-ink" : errors.password ? "text-bad-ink" : "text-soft"}>
              <span aria-hidden className="inline-block w-5">{met(password) ? "✓" : errors.password ? "×" : "•"}</span>{rule}
              <span className="sr-only">{met(password) ? ", done" : ", still missing"}</span>
            </li>
          ))}
        </ul>
        {problem && <p role="alert" className="alert">{problem}</p>}
        <button className="button button-main min-h-11 w-full" disabled={busy}>{busy ? "Sending…" : "Send request"}</button>
      </form>
      <p className="mt-6 text-soft">Already approved? <Link className="link" to="/">Sign in</Link></p>
    </Welcome>
  );
}

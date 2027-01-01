import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, ApiError, useAction } from "../api";
import { checkEmail, focusField, PasswordField, TextField, useChecks } from "../components/Field";
import { Welcome } from "../components/Welcome";

const CHECKS = {
  email: checkEmail,
  password: (value: string) => (value ? undefined : "Enter your password."),
};

export function SignInPage({ blocked, onSignedIn }: { blocked: string; onSignedIn: () => void }) {
  const { busy, problem, run } = useAction();
  const { errors, setErrors, clear, onBlur, read } = useChecks(CHECKS);
  // A refused login marks both fields, without saying which one is wrong.
  const refused = errors.email === "";

  const signIn = (event: FormEvent<HTMLFormElement>) => {
    const form = event.currentTarget;
    const login = read(event);
    if (!login) return;
    run(async () => {
      try {
        await api("/login", "POST", { ...login, email: login.email.trim() });
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 401)) throw error;
        setErrors({ email: "", password: error.message });
        focusField(form, "password");
        return;
      }
      onSignedIn();
    });
  };
  const alert = problem || (!errors.email && !errors.password && blocked);

  return (
    <Welcome title="Sign in">
      <form onSubmit={signIn} onBlur={onBlur} noValidate className="space-y-2">
        <TextField name="email" label="Email" type="email" autoComplete="username" error={errors.email} hint={refused ? "password-error" : undefined} onChange={() => (refused ? clear("email", "password") : clear("email"))} />
        <PasswordField name="password" label="Password" autoComplete="current-password" error={errors.password} onChange={() => (refused ? clear("email", "password") : clear("password"))} />
        {alert && <p role="alert" className="alert">{alert}</p>}
        <button className="button button-main min-h-11 w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
      <p className="mt-6 text-soft">Does your bank need access? <Link className="link" to="/signup">Ask for an account</Link></p>
    </Welcome>
  );
}

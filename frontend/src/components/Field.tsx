import { useState, type FocusEvent, type FormEvent, type InputHTMLAttributes, type ReactNode } from "react";

export type Errors = Record<string, string | undefined>;
export type Checks = Record<string, (value: string) => string | undefined>;

// The server checks the same rules.
export const checkEmail = (value: string) => {
  if (!value.trim()) return "Enter your email.";
  return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value.trim()) ? undefined : "Enter an email like name@bank.com.";
};

/** Checks a form when a field is left and when it is sent. A message goes away while its field is being corrected. */
export function useChecks(checks: Checks) {
  const [errors, setErrors] = useState<Errors>({});

  const onBlur = (event: FocusEvent<HTMLFormElement>) => {
    const { name, value } = event.target as unknown as HTMLInputElement;
    // An empty field is only wrong once the form is sent.
    if (checks[name] && value) setErrors((now) => ({ ...now, [name]: now[name] ?? checks[name](value) }));
  };
  const clear = (...names: string[]) => setErrors((now) => ({ ...now, ...Object.fromEntries(names.map((name) => [name, undefined])) }));

  /** The values of the form, or null if a field is wrong. Then the first wrong one gets the focus. */
  const read = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    const found: Errors = Object.fromEntries(Object.keys(checks).map((name) => [name, checks[name](values[name] ?? "")]));
    setErrors(found);
    const first = Object.keys(checks).find((name) => found[name]);
    if (!first) return values;
    focusField(event.currentTarget, first);
    return null;
  };
  return { errors, setErrors, clear, onBlur, read };
}

export function focusField(form: HTMLFormElement, name: string) {
  (form.elements.namedItem(name) as HTMLElement | null)?.focus();
}

/** What a control needs so that its message is seen and read aloud. */
export const wrong = (name: string, error?: string, hint?: string) => ({
  id: name,
  name,
  "aria-invalid": error !== undefined,
  "aria-describedby": [error && `${name}-error`, hint].filter(Boolean).join(" ") || undefined,
});

interface RowProps { name: string; label: string; error?: string; children: ReactNode }

/** The line for the message is always there, so nothing jumps when one appears. */
export function FieldRow({ name, label, error, children }: RowProps) {
  return (
    <div>
      <label htmlFor={name} className="mb-1 block font-medium">{label}</label>
      {children}
      <p id={`${name}-error`} role="alert" className="min-h-6 pt-1 text-sm text-bad-ink">{error}</p>
    </div>
  );
}

type InputProps = InputHTMLAttributes<HTMLInputElement> & { name: string; label: string; error?: string; hint?: string };

export function TextField({ name, label, error, hint, ...input }: InputProps) {
  return <FieldRow name={name} label={label} error={error}><input className="field" {...input} {...wrong(name, error, hint)} /></FieldRow>;
}

export function PasswordField({ name, label, error, hint, ...input }: InputProps) {
  const [shown, setShown] = useState(false);
  return (
    <FieldRow name={name} label={label} error={error}>
      <div className="relative">
        <input className="field pr-16" {...input} {...wrong(name, error, hint)} type={shown ? "text" : "password"} autoCapitalize="none" spellCheck={false} />
        {/* Pressing it must not take the focus out of the field. */}
        <button type="button" aria-label={shown ? "Hide password" : "Show password"} aria-controls={name} onMouseDown={(e) => e.preventDefault()} onClick={() => setShown(!shown)} className="absolute inset-y-0 right-0 cursor-pointer rounded-md px-3 text-sm font-medium text-brand hover:text-ink">
          {shown ? "Hide" : "Show"}
        </button>
      </div>
    </FieldRow>
  );
}

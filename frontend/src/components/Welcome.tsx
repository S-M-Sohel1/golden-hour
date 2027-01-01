import type { ReactNode } from "react";

export function Welcome({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_1.1fr]">
      <section className="flex flex-col justify-between gap-10 bg-ink p-8 text-white lg:p-12">
        <p className="flex items-center gap-2 text-lg font-semibold"><img src="/icon.svg" alt="" className="size-8" /> Golden Hour</p>
        <div className="max-w-md">
          <p className="text-3xl leading-tight font-semibold text-balance">Stolen money moves in minutes. So do we.</p>
          <p className="mt-4 text-white/75">The fraud desk shared by five banks. It reads each report, follows the money, freezes it under the right bank's rules, and writes down every step.</p>
        </div>
        <p className="text-sm text-white/60">Byte City is a made-up city. No real bank or customer data is used.</p>
      </section>
      <section className="grid place-items-center p-8">
        <div className="w-full max-w-sm">
          <h1 className="mb-6 text-2xl font-semibold">{title}</h1>
          {children}
        </div>
      </section>
    </div>
  );
}

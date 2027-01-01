const CITY = "Asia/Dhaka";
const clock = new Intl.DateTimeFormat("en-GB", { timeZone: CITY, hour: "2-digit", minute: "2-digit" });
const day = new Intl.DateTimeFormat("en-GB", { timeZone: CITY, day: "numeric", month: "short", year: "numeric" });

export const taka = (amount: number) => `${amount.toLocaleString("en-US")} Tk`;
export const time = (at: string) => clock.format(new Date(at));
export const date = (at: string) => day.format(new Date(at));
export const dollars = (cost: number | null) => (cost === null ? "price unknown" : `$${cost.toFixed(5)}`);
export const count = (number: number) => number.toLocaleString("en-US");
export const words = (code: string) => code.charAt(0).toUpperCase() + code.slice(1).toLowerCase().replaceAll(/[_-]/g, " ");

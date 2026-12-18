// Local tareekh YYYY-MM-DD mein. toISOString UTC hoti hai, is liye
// raat ke pehle ghanton mein tareekh ek din peeche aa jati thi.
export function isoDate(offsetDays: number, from = new Date()): string {
  const d = new Date(from);
  d.setDate(d.getDate() + offsetDays);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

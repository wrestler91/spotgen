// Общее для экранов дня: запись дня в форме.
export const dayOf = (form, number) => form.days.find((d) => d.day === number);

export function updateDay(form, number, change) {
  return { ...form, days: form.days.map((d) => (d.day === number ? { ...d, ...change(d) } : d)) };
}

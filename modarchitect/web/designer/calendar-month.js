const node = (tag, text = "", cls = "") => { const el = document.createElement(tag); el.textContent = text; if (cls) el.className = cls; return el; };

export function monthDays(month) {
  const [year, number] = month.split("-").map(Number), first = new Date(Date.UTC(year, number - 1, 1));
  const length = new Date(Date.UTC(year, number, 0)).getUTCDate(), offset = first.getUTCDay();
  return Array.from({ length: Math.ceil((offset + length) / 7) * 7 }, (_, index) => {
    const day = new Date(Date.UTC(year, number - 1, 1 - offset + index)).toISOString().slice(0, 10);
    return { day, inMonth: day.startsWith(month) };
  });
}

export function executionDay(value) {
  const parts = new Intl.DateTimeFormat("en", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date(value));
  return ["year", "month", "day"].map((key) => parts.find((part) => part.type === key).value).join("-");
}

export function monthGrid(month, events, { dateOf, card }) {
  const scroll = node("div", "", "calendar-scroll"), grid = node("div", "", "calendar-grid"), dates = new Map();
  for (const row of events) { const date = dateOf(row); if (!dates.has(date)) dates.set(date, []); dates.get(date).push(row); }
  for (const day of ["周日", "周一", "周二", "周三", "周四", "周五", "周六"]) grid.append(node("div", day, "weekday"));
  const today = executionDay(new Date());
  for (const { day, inMonth } of monthDays(month)) {
    const cell = node("div", "", "calendar-day" + (inMonth ? "" : " outside") + (day === today ? " today" : "")), rows = dates.get(day) || [];
    cell.dataset.date = day;
    const label = node("div", "", "day-heading"); label.append(node("span", String(Number(day.slice(-2))), "day-number"), node("span", rows.length ? rows.length + " 项" : "", "caption")); cell.append(label);
    rows.slice(0, 3).forEach((row) => cell.append(card(row)));
    if (rows.length > 3) {
      const more = node("button", "展开其余 " + (rows.length - 3) + " 项", "day-more"); more.type = "button";
      more.addEventListener("click", () => { more.remove(); rows.slice(3).forEach((row) => cell.append(card(row))); }); cell.append(more);
    }
    grid.append(cell);
  }
  scroll.append(grid); return scroll;
}

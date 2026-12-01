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
  const windows = [], lanes = [];
  for (const row of [...events].sort((a, b) => dateOf(a).localeCompare(dateOf(b)))) {
    const range = row.collection_window;
    if (range && range.end_date > range.start_date) {
      let lane = lanes.findIndex(end => end < range.start_date); if (lane < 0) lane = lanes.length;
      lanes[lane] = range.end_date; windows.push({ row, range, lane });
    } else { const date = dateOf(row); if (!dates.has(date)) dates.set(date, []); dates.get(date).push(row); }
  }
  for (const day of ["周日", "周一", "周二", "周三", "周四", "周五", "周六"]) grid.append(node("div", day, "weekday"));
  const today = executionDay(new Date()), days = monthDays(month);
  for (const [index, { day, inMonth }] of days.entries()) {
    const cell = node("div", "", "calendar-day" + (inMonth ? "" : " outside") + (day === today ? " today" : "")), rows = dates.get(day) || [];
    cell.dataset.date = day;
    const count = rows.length + windows.filter(({ range }) => range.start_date <= day && day <= range.end_date).length;
    const label = node("div", "", "day-heading"); label.append(node("span", String(Number(day.slice(-2))), "day-number"), node("span", count ? count + " 项" : "", "caption")); cell.append(label);
    const week = days.slice(Math.floor(index / 7) * 7, Math.floor(index / 7) * 7 + 7);
    const weekWindows = windows.filter(({ range }) => range.start_date <= week.at(-1).day && range.end_date >= week[0].day);
    if (weekWindows.length) {
      const tracks = node("div", "", "calendar-window-lanes");
      for (let lane = 0; lane <= Math.max(...weekWindows.map(item => item.lane)); lane++) {
        const item = weekWindows.find(item => item.lane === lane && item.range.start_date <= day && day <= item.range.end_date);
        const track = node("div", "", "calendar-window-track");
        if (item) {
          const bar = card(item.row, day); bar.classList.add("calendar-window"); bar.dataset.windowDate = day;
          if (day === item.range.start_date) bar.classList.add("window-start");
          if (day === item.range.end_date) bar.classList.add("window-end");
          const title = bar.textContent + " · " + item.range.start_date + " 至 " + item.range.end_date + " · 完成一次 · " + day;
          bar.setAttribute("aria-label", title); bar.title = title; track.append(bar);
        }
        tracks.append(track);
      }
      cell.append(tracks);
    }
    rows.slice(0, 3).forEach((row) => cell.append(card(row, day)));
    if (rows.length > 3) {
      const more = node("button", "展开其余 " + (rows.length - 3) + " 项", "day-more"); more.type = "button";
      more.addEventListener("click", () => { more.remove(); rows.slice(3).forEach((row) => cell.append(card(row, day))); }); cell.append(more);
    }
    grid.append(cell);
  }
  scroll.append(grid); return scroll;
}

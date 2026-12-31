// stage_group.typ — A4 portrait, grouped by day (Phase 2)
#import "_common.typ": *

#let d = load-data()
#show: setup-page.with(paper: "a4", flipped: false, margin: (x: 10mm, y: 9mm))

#render-header(d, "按天 · A4 竖版")
#render-kpi-strip(d)
#render-dist-bar(d)
#render-assign-grid(d)

#let render-day(day) = {
  // day banner
  block(
    width: 100%,
    fill: c-head,
    radius: 3pt,
    inset: (x: 8pt, y: 5pt),
    below: 4pt,
  )[
    #grid(
      columns: (1fr, auto),
      align: (left + horizon, right + horizon),
      text(fill: white, weight: "bold", size: 9pt)[#day.date_cn · #day.date],
      text(fill: rgb("#f0e6d6"), size: 8pt)[#day.dur · #str(day.session_count) 次],
    )
  ]

  if day.groups.len() == 0 {
    text(size: 8.5pt, fill: c-muted)[（当天无明细）]
    v(4pt)
  } else {
    for (gi, g) in day.groups.enumerate() {
      let color = pal(gi)
      // group head
      grid(
        columns: (1fr, auto),
        align: (left + horizon, right + horizon),
        [
          #box(width: 3pt, height: 9pt, fill: color, radius: 1pt, baseline: -1pt)
          #h(4pt)
          #text(size: 9pt, weight: "bold")[#g.name]
          #h(4pt)
          #text(size: 7.5pt, fill: c-muted)[#str(g.session_count) 次]
        ],
        text(size: 8.5pt, weight: "bold", fill: c-accent)[#g.dur],
      )
      v(2pt)

      // session rows as compact table
      let tbl = table(
        columns: (40pt, 32pt, 32pt, 1fr),
        inset: (x: 4pt, y: 2.2pt),
        stroke: (x: none, y: 0.3pt + c-line),
        fill: (_, y) => if calc.odd(y) { c-paper } else { rgb("#fcf9f3") },
        ..g.sessions.map(s => (
          text(size: 7.8pt, fill: c-req)[#s.tempo],
          text(size: 7.8pt)[#s.reps],
          text(size: 7.8pt, weight: "bold", fill: c-accent)[#s.dur],
          text(size: 8pt)[#s.content],
        )).flatten(),
      )
      if g.sessions.len() <= 6 { block(breakable: false, tbl) } else { tbl }
      v(4pt)
    }
  }
  v(2pt)
}

#if d.days.len() == 0 {
  text(fill: c-muted)[本阶段暂无练习明细]
} else {
  for day in d.days {
    render-day(day)
  }
}

#render-footer(d)

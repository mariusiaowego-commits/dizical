// stage_subject.typ — A4 portrait, subject-grouped (Phase 2 default)
#import "_common.typ": *

#let d = load-data()
#show: setup-page.with(paper: "a4", flipped: false, margin: (x: 10mm, y: 9mm))

#render-header(d, "按科目 · A4 竖版")
#render-kpi-strip(d)
#render-dist-bar(d)
#render-assign-grid(d)

#let render-subject-card(i, it) = {
  let rows = it.sessions
  let tbl = table(
    columns: (46pt, 44pt, 26pt, 30pt, 1fr),
    inset: (x: 4pt, y: 2.6pt),
    stroke: (x: none, y: 0.35pt + c-line),
    fill: (_, y) => if y == 0 { c-card } else if calc.odd(y) { c-paper } else { rgb("#fcf9f3") },
    table.header(
      repeat: true,
      table.cell(colspan: 5, inset: (x: 6pt, y: 4.5pt), stroke: (bottom: 0.8pt + pal(i)))[
        #grid(
          columns: (auto, 1fr, auto),
          align: (left + horizon, left, right + horizon),
          [
            #box(width: 3pt, height: 11pt, fill: pal(i), radius: 1pt, baseline: -1pt)
            #h(4pt)
            #text(size: 10.5pt, weight: "bold")[#it.name]
            #if it.tempo != "" and it.tempo != "-" {
              h(5pt)
              text(size: 8.2pt, weight: "bold", fill: c-req)[#it.tempo]
            }
            #if it.reps_total != "" and it.reps_total != "-" {
              h(5pt)
              text(size: 8pt, fill: c-muted)[共 #it.reps_total]
            }
          ],
          [],
          [
            #text(size: 10pt, weight: "bold", fill: c-accent)[#it.dur]
            #h(3pt)
            #text(size: 8pt, fill: c-muted)[#str(it.pct)%]
          ],
        )
      ],
    ),
    ..rows.map(r => (
      text(size: 8pt, fill: c-muted)[#r.date_cn],
      text(size: 8pt, fill: c-req)[#r.tempo],
      text(size: 8pt)[#r.reps],
      text(size: 8pt, weight: "bold", fill: c-accent)[#r.dur],
      text(size: 8.5pt)[#r.content],
    )).flatten(),
  )
  if rows.len() <= 6 { block(breakable: false, tbl) } else { tbl }
  v(4pt)
}

// Flatten by_item into rows (per-session rows grouped by subject)
#let subject_blocks = d.by_item.enumerate().map(((i, it)) => {
  // collect rows for this item across days in order
  let rows = ()
  for day in d.days {
    for g in day.groups {
      if g.item_id == it.item_id {
        for s in g.sessions {
          rows.push((
            date_cn: day.date_cn,
            tempo: s.tempo,
            reps: s.reps,
            dur: s.dur,
            content: s.content,
          ))
        }
      }
    }
  }
  (index: i, name: it.name, dur: it.dur, pct: it.pct, tempo: it.tempo, reps_total: it.reps_total, sessions: rows)
})

#if subject_blocks.len() == 0 {
  text(fill: c-muted)[本阶段暂无练习明细]
} else {
  for blk in subject_blocks {
    render-subject-card(blk.index, blk)
  }
}

#render-footer(d)

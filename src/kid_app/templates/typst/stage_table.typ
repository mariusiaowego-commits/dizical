// stage_table.typ — A3 landscape, full-week matrix (Phase 2 optional)
#import "_common.typ": *

#let d = load-data()
#show: setup-page.with(paper: "a3", flipped: true, margin: (x: 8mm, y: 8mm))

#render-header(d, "全周总表 · A3 横版")
#render-kpi-strip(d)

#let days = d.days
#let items = d.by_item

#if days.len() == 0 or items.len() == 0 {
  text(fill: c-muted)[本阶段暂无练习明细]
} else {
  // lookup: "itemId|date" -> sessions array
  let lookup = (:)
  for day in days {
    for g in day.groups {
      let key = str(g.item_id) + "|" + day.date
      lookup.insert(key, g.sessions)
    }
  }

  // columns: 科目 + per day (总时长, 速度, 遍数, 单次, 明细)
  let col_spec = (56pt,)
  for _ in days {
    col_spec.push(28pt)
    col_spec.push(34pt)
    col_spec.push(22pt)
    col_spec.push(26pt)
    col_spec.push(1fr)
  }

  // header row 1
  let h1 = ()
  h1.push(table.cell(rowspan: 2, fill: c-head, inset: (x: 4pt, y: 5pt), stroke: 0.35pt + rgb("#2a2015"))[
    #text(fill: white, weight: "bold", size: 8pt)[科目]
  ])
  for day in days {
    h1.push(table.cell(colspan: 5, fill: c-head, align: center, inset: (x: 2pt, y: 4pt), stroke: 0.35pt + rgb("#2a2015"))[
      #text(fill: white, weight: "bold", size: 7.5pt)[#day.date_cn]
    ])
  }

  // header row 2
  let h2 = ()
  let sub = ("总时长", "速度", "遍数", "单次", "明细")
  for _ in days {
    for lab in sub {
      h2.push(table.cell(fill: c-head2, align: center, inset: (x: 2pt, y: 3pt), stroke: 0.35pt + rgb("#2a2015"))[
        #text(fill: white, size: 6.8pt)[#lab]
      ])
    }
  }

  // body
  let body = ()
  for (i, it) in items.enumerate() {
    // max rows for this item across all days
    let max_rows = 1
    for day in days {
      let key = str(it.item_id) + "|" + day.date
      let sess = lookup.at(key, default: ())
      if sess.len() > max_rows { max_rows = sess.len() }
    }

    for r in range(max_rows) {
      let stripe = if calc.odd(i) { c-paper } else { rgb("#faf6ee") }

      if r == 0 {
        body.push(table.cell(
          rowspan: max_rows,
          fill: rgb("#f4efe4"),
          stroke: (right: 0.8pt + rgb("#c9a030"), rest: 0.35pt + c-line),
          inset: (x: 4pt, y: 3pt),
        )[#text(weight: "bold", size: 8pt)[#it.name]])
      }

      for day in days {
        let key = str(it.item_id) + "|" + day.date
        let sess = lookup.at(key, default: ())

        // day total (rowspan)
        let day_total = {
          let secs = 0
          for s in sess { secs = secs + s.dur_sec }
          if secs > 0 {
            let m = calc.floor(secs / 60)
            let sec = calc.rem(secs, 60)
            str(m) + ":" + if sec < 10 { "0" + str(sec) } else { str(sec) }
          } else { "-" }
        }

        if r == 0 {
          let total_fill = if sess.len() == 0 { rgb("#f8f5ee") } else { rgb("#fff8f0") }
          body.push(table.cell(
            rowspan: max_rows,
            align: center,
            fill: total_fill,
            inset: (x: 2pt, y: 2pt),
            stroke: 0.35pt + c-line,
          )[#text(size: 7pt, weight: "bold", fill: c-accent)[#day_total]])
        }

        if r < sess.len() {
          let s = sess.at(r)
          body.push(table.cell(align: center, fill: stripe, inset: (x: 2pt, y: 2pt), stroke: 0.35pt + c-line)[
            #text(size: 6.8pt, fill: c-req)[#s.tempo]
          ])
          body.push(table.cell(align: center, fill: stripe, inset: (x: 2pt, y: 2pt), stroke: 0.35pt + c-line)[
            #text(size: 6.8pt)[#s.reps]
          ])
          body.push(table.cell(align: center, fill: stripe, inset: (x: 2pt, y: 2pt), stroke: 0.35pt + c-line)[
            #text(size: 6.8pt, fill: c-accent)[#s.dur]
          ])
          body.push(table.cell(fill: stripe, inset: (x: 2pt, y: 2pt), stroke: 0.35pt + c-line)[
            #text(size: 6.8pt)[#s.content]
          ])
        } else {
          let empty_fill = rgb("#faf8f2")
          body.push(table.cell(align: center, fill: empty_fill, inset: (x: 2pt, y: 2pt), stroke: 0.35pt + c-line)[])
          body.push(table.cell(align: center, fill: empty_fill, inset: (x: 2pt, y: 2pt), stroke: 0.35pt + c-line)[])
          body.push(table.cell(align: center, fill: empty_fill, inset: (x: 2pt, y: 2pt), stroke: 0.35pt + c-line)[])
          body.push(table.cell(fill: empty_fill, inset: (x: 2pt, y: 2pt), stroke: 0.35pt + c-line)[])
        }
      }
    }
  }

  // Footer: day totals
  let foot1 = ()
  foot1.push(table.cell(fill: rgb("#f2ece0"), inset: (x: 4pt, y: 3pt), stroke: 0.35pt + c-line)[
    #text(weight: "bold", size: 7.5pt)[日总时长]
  ])
  for day in days {
    foot1.push(table.cell(colspan: 5, align: center, fill: rgb("#f2ece0"), inset: (x: 2pt, y: 3pt), stroke: 0.35pt + c-line)[
      #text(size: 7.5pt, weight: "bold", fill: c-accent)[#day.dur]
    ])
  }

  // Footer: summary
  let foot2 = ()
  foot2.push(table.cell(fill: rgb("#f2ece0"), inset: (x: 4pt, y: 3pt), stroke: 0.35pt + c-line)[
    #text(weight: "bold", size: 7.5pt)[小结]
  ])
  foot2.push(table.cell(colspan: days.len() * 5, fill: rgb("#f2ece0"), inset: (x: 4pt, y: 3pt), stroke: 0.35pt + c-line)[
    #text(size: 7.5pt)[本阶段练习 #str(d.summary.practice_days) 天 · 总时长 #d.summary.total_dur · #str(d.summary.session_count) 次 · #str(d.summary.item_count) 科]
  ])

  table(
    columns: col_spec,
    stroke: 0.35pt + c-line,
    inset: 0pt,
    table.header(repeat: true, ..h1, ..h2),
    ..body,
    ..foot1,
    ..foot2,
  )
}

#render-footer(d)

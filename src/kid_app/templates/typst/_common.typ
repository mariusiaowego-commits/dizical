// _common.typ — Phase 2 stage report PDF shared components
// Font chain (REAL family names; "Noto Sans Symbols2" has NO space):
//   "Noto Serif CJK SC" -> "DejaVu Sans" -> "Noto Sans Symbols2"
#let load-data() = json(bytes(sys.inputs.at("data")))

#let c-ink    = rgb("#2c2416")
#let c-muted  = rgb("#665848")
#let c-line   = rgb("#e5d9c5")
#let c-paper  = rgb("#fffdf7")
#let c-accent = rgb("#c45c26")
#let c-card   = rgb("#faf6ee")
#let c-req    = rgb("#8b6914")
#let c-head   = rgb("#3d2e1e")
#let c-head2  = rgb("#5c4a36")
#let palette  = (
  rgb("#c45c26"), rgb("#8b6914"), rgb("#3d6b59"), rgb("#4b6073"),
  rgb("#7c5366"), rgb("#a8763e"), rgb("#5b7a6b"), rgb("#946b4a"),
)
#let pal(i) = palette.at(calc.rem(i, palette.len()))
#let font-stack = ("Noto Serif CJK SC", "DejaVu Sans", "Noto Sans Symbols2")

// 页面/文字设置必须用 show rule 包装, 不能写成普通函数:
// 普通函数里的 `set page(...)` / `set text(...)` 在函数块返回后立即销毁,
// 会导致纸张尺寸、底色、字体回退链、边距全部丢失 (实测 A3 横排会退回 A4 竖排)。
#let setup-page(paper: "a4", flipped: false, margin: (x: 10mm, y: 9mm), body) = {
  set page(paper: paper, flipped: flipped, margin: margin, fill: c-paper)
  set text(font: font-stack, size: 9pt, fill: c-ink, lang: "zh", region: "CN")
  set par(leading: 0.58em)
  body
}

#let render-header(d, view-label) = {
  let title = if d.stage_order != none and str(d.stage_order) != "" {
    [竹笛练习明细 · Stage #str(d.stage_order)]
  } else {
    [竹笛练习明细]
  }
  grid(
    columns: (1fr, auto),
    align: (left + top, right + top),
    gutter: 8pt,
    [
      #text(size: 16pt, weight: "bold", fill: c-ink)[#title]
      #v(2pt)
      #text(size: 8.5pt, fill: c-muted)[
        #if d.range_zh != "" [#d.range_zh]
        #if d.lesson_date != "" [ · 上课日 #d.lesson_date]
        #if d.effective_end != "" [ · 截止 #d.effective_end]
      ]
      #if d.notes != "" {
        v(1.5pt)
        text(size: 8pt, fill: c-muted)[备注：#d.notes]
      }
    ],
    [
      #align(right)[
        #text(size: 14pt, weight: "bold", fill: c-accent)[#d.summary.total_dur]
        #v(1pt)
        #text(size: 8pt, fill: c-muted)[
          #str(d.summary.practice_days) 天 · #str(d.summary.session_count) 次 · #str(d.summary.item_count) 科
        ]
        #v(1pt)
        #text(size: 7.5pt, fill: c-muted)[#view-label]
      ]
    ],
  )
  v(4pt)
  line(length: 100%, stroke: 1pt + c-ink)
  v(5pt)
}

#let render-kpi-strip(d) = {
  let cell(label, value, accent: false) = {
    box(inset: (x: 8pt, y: 5pt), radius: 4pt, fill: c-card, stroke: 0.5pt + c-line)[
      #text(size: 7pt, fill: c-muted)[#label]
      #h(4pt)
      #text(size: 10pt, weight: "bold", fill: if accent { c-accent } else { c-ink })[#value]
    ]
  }
  grid(
    columns: (auto, auto, auto, auto),
    gutter: 6pt,
    cell("总时长", d.summary.total_dur, accent: true),
    cell("练习天数", str(d.summary.practice_days) + " 天"),
    cell("练习次数", str(d.summary.session_count) + " 次"),
    cell("练习科目", str(d.summary.item_count) + " 科"),
  )
  v(5pt)
}

#let render-dist-bar(d) = {
  let items = d.by_item
  if items.len() == 0 { return }
  let total = items.map(it => it.dur_sec).sum(default: 0)
  if total <= 0 { return }
  // stacked bar
  box(width: 100%, height: 8pt, radius: 4pt, clip: true, fill: rgb("#ece3d4"))[
    #grid(
      columns: items.map(it => (it.dur_sec / total) * 100%),
      gutter: 0pt,
      ..items.enumerate().map(((i, it)) => box(width: 100%, height: 8pt, fill: pal(i)))
    )
  ]
  v(3pt)
  // legend (wrap)
  set text(size: 7.5pt)
  let legend = items.enumerate().map(((i, it)) => {
    box(inset: (right: 10pt, bottom: 1pt))[
      #box(width: 6pt, height: 6pt, radius: 1pt, fill: pal(i), baseline: -0.5pt)
      #h(3pt)
      #text(fill: c-ink)[#it.name]
      #h(2pt)
      #text(fill: c-muted)[#it.dur (#str(it.pct)%)]
    ]
  })
  legend.join()
  v(4pt)
}

#let render-assign-grid(d) = {
  if not d.include_assign { return }
  let a = d.assignments
  if a.len() == 0 { return }
  v(2pt)
  text(size: 9pt, weight: "bold", fill: c-req)[本周老师要求]
  v(3pt)
  grid(
    columns: (1fr, 1fr),
    gutter: 6pt,
    ..a.map(it => box(
      width: 100%, inset: (x: 7pt, y: 5pt), radius: 3pt,
      fill: c-card, stroke: (left: 2pt + c-line, rest: 0.5pt + c-line),
    )[
      #text(size: 8.5pt, weight: "bold")[#it.item]
      #if it.metronome != "" and it.metronome != "-" {
        h(4pt)
        text(size: 8pt, weight: "bold", fill: c-req)[#it.metronome]
      }
      #if it.requirements != "" {
        v(1.5pt)
        text(size: 7.8pt, fill: c-muted)[#it.requirements]
      }
    ])
  )
  v(4pt)
}

#let render-footer(d) = {
  v(4pt)
  line(length: 100%, stroke: 0.4pt + c-line)
  v(2pt)
  grid(
    columns: (1fr, auto),
    text(size: 7pt, fill: c-muted)[数据: practice_sessions · 展示 #str(d.summary.practice_days) 天 / #str(d.days.len()) 日有记录],
    text(size: 7pt, fill: c-muted)[Dizical · Stage #if d.stage_order != none { str(d.stage_order) } else { "-" }],
  )
}

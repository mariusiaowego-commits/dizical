// 样例：服务端 Typst 渲染 —— 按科目视图（A4 竖版，手机阅读友好）
// 数据来源：_build_stage_detail_payload() 的输出，全程无 AI 生图
// 样例 stage：18（2026-08-09 ~ 2026-08-15，7 练习日 / 10 科目 / 88 次 / 7 条老师要求）

#let c-ink    = rgb("#2c2416")
#let c-muted  = rgb("#7a6a5a")
#let c-line   = rgb("#e8dcc8")
#let c-paper  = rgb("#fffdf7")
#let c-accent = rgb("#c45c26")
#let c-card   = rgb("#faf6ee")
#let c-req    = rgb("#8b6914")
#let palette  = (rgb("#c45c26"), rgb("#8b6914"), rgb("#4a7c59"), rgb("#3d6b8f"),
                 rgb("#8b5a8b"), rgb("#a8763e"), rgb("#5b7a6b"), rgb("#946b4a"),
                 rgb("#6b8f3d"), rgb("#b04a6b"))

#let d = json("report-data.json")

#set page(paper: "a4", margin: (x: 13mm, y: 12mm), fill: c-paper)
#set text(font: "Songti SC", size: 10pt, fill: c-ink, lang: "zh")

// ── 页眉 ──────────────────────────────────────────
#grid(columns: (1fr, auto), align: (left + bottom, right + bottom),
  [
    #text(size: 19pt, weight: "bold")[竹笛练习明细]
    #h(5pt)
    #text(size: 13pt, weight: "bold", fill: c-accent)[Stage #d.stage_order]
    #linebreak()
    #text(size: 9pt, fill: c-muted)[#d.range]
  ],
  [#text(size: 8pt, fill: c-muted)[按科目 · 老师审阅版]]
)

#v(3pt)
#line(length: 100%, stroke: 0.8pt + c-line)
#v(4pt)

// ── 概览指标 ────────────────────────────────────
#let stat(label, value) = box(width: 1fr, inset: (y: 5pt), stroke: (paint: c-line, thickness: 0.5pt), radius: 4pt, fill: c-card)[
  #set align(center)
  #text(size: 15pt, weight: "bold")[#value]
  #v(1pt)
  #text(size: 7.5pt, fill: c-muted)[#label]
]
#grid(columns: (1fr, 1fr, 1fr, 1fr), gutter: 6pt,
  stat("练习天数", d.days),
  stat("总时长", d.total),
  stat("科目数", d.items.len()),
  stat("练习次数", d.sessions),
)

#v(8pt)

// ── 每日练习时长迷你柱状（7 天分布一眼看出）──────
#grid(columns: (1fr,) * d.daylist.len(), gutter: 4pt,
  ..d.daylist.map(day => [
    #text(size: 8pt, fill: c-muted)[#day.date]
    #v(2pt)
    #text(size: 9pt, weight: "bold")[#day.dur]
  ])
)

#v(8pt)

// ── 科目时长占比横条 ────────────────────────────
#grid(columns: d.items.map(it => it.pct * 1%), gutter: 1pt,
  ..d.items.enumerate().map(((i, it)) => rect(width: 100%, height: 9pt, fill: palette.at(i), radius: 2pt))
)
#v(4pt)
#grid(columns: (1fr, 1fr, 1fr), gutter: (0pt, 8pt), row-gutter: 4pt,
  ..d.items.enumerate().map(((i, it)) => [
    #box(width: 5pt, height: 5pt, fill: palette.at(i), radius: 1pt)
    #h(2pt)
    #text(size: 8.5pt)[#it.name]
    #h(3pt)
    #text(size: 8.5pt, weight: "bold", fill: c-accent)[#it.pct%]
    #h(2pt)
    #text(size: 8pt, fill: c-muted)[#it.dur]
  ])
)

#v(10pt)

// ── 本周老师要求（折叠卡片样式，这里默认展开）────
#if d.assign.len() > 0 {
  block(width: 100%, inset: (x: 8pt, y: 7pt), stroke: (paint: c-req, thickness: 0.6pt), radius: 5pt, fill: rgb("#fdf8ec"))[
    #grid(columns: (auto, 1fr), align: (left + horizon, left + horizon),
      [
        #text(size: 11pt, weight: "bold", fill: c-req)[本周老师要求]
        #h(5pt)
        #text(size: 8pt, fill: c-muted)[#d.assign.len() 项 · 节拍器目标与练习要求]
      ],
      []
    )
    #v(4pt)
    #for (i, a) in d.assign.enumerate() {
      if i > 0 { v(2.5pt) }
      grid(columns: (52pt, 1fr), align: (left + top, left + top),
        [
          #text(size: 9pt, weight: "bold")[#a.item]
          #v(1pt)
          #text(size: 8pt, fill: c-req)[#a.metro]
        ],
        [#text(size: 8.5pt, fill: c-muted)[#a.req]]
      )
    }
  ]
  v(8pt)
}

// ── 每个科目一张卡 ──────────────────────────────
#for (i, it) in d.items.enumerate() {
  block(width: 100%, inset: (x: 8pt, y: 7pt), stroke: (paint: c-line, thickness: 0.5pt), radius: 5pt, fill: c-card)[
    #grid(columns: (auto, 1fr, auto), align: (left + horizon, left + horizon, right + horizon),
      [
        #box(width: 3pt, height: 13pt, fill: palette.at(i), radius: 1pt)
        #h(5pt)
        #text(size: 12pt, weight: "bold")[#it.name]
        #if it.metro != "" {
          h(4pt)
          text(size: 8.5pt, fill: c-req)[#it.metro]
        }
      ],
      [],
      [
        #text(size: 11pt, weight: "bold", fill: c-accent)[#it.dur]
        #h(3pt)
        #text(size: 8pt, fill: c-muted)[#it.pct%]
      ]
    )
    #v(4pt)

    #for (j, day) in it.days.enumerate() {
      if j > 0 { v(2pt); line(length: 100%, stroke: 0.4pt + c-line); v(3pt) }
      grid(columns: (28pt, 46pt, 1fr), align: (left + top, left + top, left + top),
        [#text(size: 8.5pt, fill: c-muted)[#day.date]],
        [#text(size: 8.5pt, weight: "bold")[#day.dur]],
        [
          #for (k, e) in day.entries.enumerate() {
            if k > 0 { v(2pt) }
            grid(columns: (1fr, auto), align: (left + top, right + top),
              [#text(size: 9pt)[#e.content]],
              [
                #text(size: 8.5pt, fill: c-muted)[#e.note#e.bpm]
                #h(3pt)
                #text(size: 8.5pt, fill: c-muted)[#e.dur]
              ]
            )
          }
        ]
      )
    }
  ]
  v(6pt)
}

#v(2pt)
#line(length: 100%, stroke: 0.5pt + c-line)
#v(3pt)
#text(size: 7.5pt, fill: c-muted)[
  由 dizical 服务端 Typst 直接渲染 · 数据源 /api/practices/stage-detail · 排版与页面所见完全一致
]

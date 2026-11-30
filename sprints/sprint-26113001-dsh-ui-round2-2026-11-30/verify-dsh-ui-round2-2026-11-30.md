---
type: sprint
id: "26113001"
status: 进行中
branch: practice-frontend
version: v3.58
date: 2026-11-30
---

# VERIFY · 练习助手 UI 第二轮（v3.58）

环境：临时预览 `8797`（`/private/tmp/dizical-ui/serve.py`，独立 DB，auth stub user_id=7/student），
headless Chrome CDP `9223`，模板走 Jinja 自动重载。

## 一、字号与溢出（computed-style 实测）
命令：`/opt/homebrew/bin/python3 /private/tmp/dizical-ui/verify_type.py`（三视口）
```
744×1133  chip 11.5  hint 12  tag 13  title 19.344  session 15  bpm 17/13
          bar 612×149  sh=149 ch=149  tags 584×32  xOverflow=false
          document sh=1697 ch=1697
1133×744  chip 10  hint 10.5  tag 12  title 19  session 14  bpm 16/12
          bar 260×106  sh=106 ch=106   document sh=855 ch=855
440×956   chip 12  hint 13  tag 15  title 16  session 12  bpm 13.5/12
          bar 308×111  sh=111 ch=111   document sh=1718 ch=1718
```
`window.__errs` 三视口均为空。

## 二、刻度尺下移
命令：`probe_a.py`
```
744×1133  .ruler-wrap margin-block-start = 12px  top 266.3（原 254.2，+12.1）
1133×744  margin-block-start = 12px  top 225.3（原 210.3，+15；含 A 卡排版差异）
A 卡 overflow: 744/715 == clientHeight，未撑破
```
修复前实测为 `0px`（被 `margin: 0 auto !important` 覆盖）。

## 三、展开卡
命令：`verify_expand2.py`
```
wide 1133：popup 300×355.4  sh=353 ch=353  reqClipped=false
feed  744：popup 520×311.9  sh=310 ch=310  reqClipped=false
art：/static/badges/tech_chang_yin_v1.png（与所选 1034 一致）
```

## 四、封面跟随科目
```
1034 吸气长音 → tech_chang_yin_v1.png
1352 春耕曲   → rep_chun_geng_qu_v1.png
```

## 五、组合卡
命令：`verify_arqt744.py`
```
1133×744 5 卡：scrollLeft=0  A x=16 w=360（整卡可见） sw=1476 cw=1079 is-hscroll
1133×744 7 卡：A(360)@20 / R(330)@396 / Q(310)@742 / T(302)@1068  恰四张
744×1133 7 卡：A(712,716) → R(712,187) → Q(712,132) → T(712,300) 纵向堆叠
              sw=cw=712（无横滚） document 1449/1449
```

## 六、主题 token
命令：`verify_final2.py`
```
themes = light/ink/warm/night
--dash-page : #FFF8F0 / #1C2127 / #F6E6D0 / #161311
ink 实测：stage bg rgb(28,33,39) color rgb(222,215,205)
          .card-records-mini bg rgb(35,41,49) / color rgb(222,215,205)
          .mini-date color rgb(222,215,205)
（token 化前后取值逐项相同，无观感漂移）
```

## 七、默认 tab
```
/practice 无参 → activeTab = 练习助手，dshSrc = /practice-dsh?v=v3.58，dshOn = true
```

## 八、测试
```
pytest tests/test_practice_dsh.py tests/test_practice_dsh_save.py tests/test_practice_dsh_popout_data.py -q
→ 62 passed
node --check（13 段内联 JS）→ 0 fail
```

## 九、failed / skipped（分开记）
- **failed（既有，与本轮无关）**：全量 `pytest tests/` = 1232 passed / 8 skipped / 9 failed。
  9 条为 `test_achievements_card_no` ×1、`test_badge_store_p1` ×4、`test_calc_seasonal_count` ×1、
  `test_config_design` ×3。已在干净基线复现（`git archive cebb735` 解到 `/private/tmp/dizical-head`
  后同样 9 failed / 47 passed），确认非本轮引入。
- **skipped**：生产 8765 登录态实测（无 prod 凭据，且本轮不部署）；Obsidian 镜像写入
  （目标目录在沙箱可写范围外，见 handoff 记录）。
- 两处版本钉死测试随版本号同步更新：`test_asset_cache_version_follows_dsh_version`
  （21→22 处资源引用）、`test_version_is_v358`。

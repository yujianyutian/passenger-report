# 客运报表分析（Passenger Report）

把一张客运售票明细表，变成一个能直接分享、打印、手机上看的分析报表。

- **在线试用（零安装）**：https://yujianyutian.github.io/passenger-report/
- **命令行批量出报表**：`python skill/scripts/build_report.py --input 明细.csv --output 报表.html`

## 两种用法

### 1. 浏览器直接上传（不需要装任何东西）

打开在线地址 → 拖入 CSV → 立刻出报表。文件只在浏览器里解析，不上传服务器。

### 2. 本地命令行（适合批量、归档）

```bash
python skill/scripts/build_report.py --input skill/samples/售票明细_示例.csv --output 报表.html
```

生成的是单个 HTML 文件，样式、脚本、数据都打包在里面，断网也能打开。

## 输入格式

至少四列（中英文表头均可）：日期、线路、售票张数、售票金额。
可选：退票张数、退票金额、发车时间、驾驶员、票种、车牌。

样例文件在 `samples/` 与 `skill/samples/`，均为程序合成的假数据。

## 输出内容

六个指标（售票张数/金额、退票张数/金额、客单价、退票率）、每日趋势折线（含退票虚线）、线路金额 TOP10、驾驶员 TOP8、发车时段分布、票种占比、明细预览（可搜索）、汇总 CSV 导出、打印。

缺少可选字段时，对应图表自动隐藏。

## 目录

```
index.html            在线版（上传即出报表）
samples/              在线版示例数据
skill/
  SKILL.md            Skill 说明（触发场景、输入要求、执行步骤、边界）
  scripts/build_report.py
  scripts/make_samples.py
  templates/report.html
  samples/*.csv
```

## 说明

- 仅做汇总统计与展示，不做去重、不做金额单位换算
- 数据不上传，报表文件本身包含数据，对外分享前请自行脱敏
- 语法与样式无外部依赖，可离线使用

> AI生成

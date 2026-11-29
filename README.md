# ledger-cat 🐾


[![test](https://github.com/AAAAyano206/ledger-cat/actions/workflows/test.yml/badge.svg)](https://github.com/AAAAyano206/ledger-cat/actions/workflows/test.yml)
[![release](https://github.com/AAAAyano206/ledger-cat/actions/workflows/release.yml/badge.svg)](https://github.com/AAAAyano206/ledger-cat/actions/workflows/release.yml)
把支付宝 / 微信 / 通用 CSV 账单喂给一只记账猫：自动分类、月度报表、单文件 HTML 图表、预算提醒。

纯标准库（Python 3.9+），账本存在本地 SQLite，**不联网、不上传**。

```
🐾 2026-11 · 账单月报
  支出 ¥14,986.65   收入 ¥18,012.30   结余 +¥3,025.65
  48 笔 · 日均支出 ¥499.55

支出分类
  旅行    ██████████████████   34.2%  ¥5,120.00  4 笔
  居住    ████████████████░░   31.2%  ¥4,672.04  2 笔
  购物    ██████░░░░░░░░░░░░   11.6%  ¥1,738.97  13 笔
  餐饮    ████░░░░░░░░░░░░░░    8.1%  ¥1,212.08  7 笔
  …
```

## 用法

```bash
ledger import 账单.csv            # 支付宝/微信/通用 CSV 自动识别
ledger report --month 2026-11     # 终端月报
ledger html -o report.html        # 单文件 HTML 图表
```

## 安装

```bash
pipx install git+https://github.com/AAAAyano206/ledger-cat
# 或者
uv tool install git+https://github.com/AAAAyano206/ledger-cat
```

也可以本地开发：

```bash
git clone https://github.com/AAAAyano206/ledger-cat
cd ledger-cat
uv venv && uv pip install -e ".[dev]"
```

## 快速开始

1. 从支付宝「账单 → 开具交易流水证明」或微信「账单 → 下载账单」导出 CSV。
2. 导入、看报表：

```bash
ledger import ~/Downloads/alipay_record.csv
ledger budget set 6000 -m 2026-11            # 总预算
ledger budget set 1500 -m 2026-11 -c 餐饮     # 分类预算
ledger report -m 2026-11
ledger html -m 2026-11 -o 月报.html --title 月月
```

`月报.html` 是单文件，双击就能看：支出分类条形图、每日支出曲线、商家 Top 5、预算进度和明细表，不依赖任何外部资源。

## 支持的账单

| 格式 | 来源 | 说明 |
| --- | --- | --- |
| `alipay` | 支付宝交易明细 | 自动跳过「交易关闭」「不计收支」；GBK 编码也能读 |
| `wechat` | 微信支付账单 | 自动去掉行首反引号和 `¥`；UTF-8 BOM 兼容 |
| `generic` | 任意 CSV | 需要有「日期」和「金额」列，可选「收/支」「对方」「摘要」 |

格式是自动嗅探的，也可以用 `--format alipay|wechat|generic` 指定。重复导入不会重复记账（按「日期+时间+金额+方向+对方+说明+账户」算哈希去重）。

## 命令

| 命令 | 作用 |
| --- | --- |
| `ledger init` | 初始化账本（默认 `~/.ledger-cat/ledger.db`） |
| `ledger import 账单.csv...` | 导入，支持多个文件；`--dry-run` 只看不写，`--account 招行` 标记来源 |
| `ledger list -m 2026-11 -c 餐饮 -s 星巴克 -n 20` | 查明细，每行带 ID |
| `ledger report [-m 月]` | 终端月报（分类、商家、预算） |
| `ledger html [-m 月] [-o 文件] [--title 名字]` | 单文件 HTML 报表 |
| `ledger budget set 3000 [-c 分类] [-m 月]` / `ledger budget show` | 预算设置与进度 |
| `ledger categorize <id> <分类>` | 手动改分类，**并记住这个商家** |
| `ledger rules ls/add/rm` | 查看、添加、删除分类规则 |
| `ledger export [-m 月] [-o 文件]` | 导出成 CSV（带 BOM，Excel 直接打开） |
| `ledger months` | 列出有记录的月份 |

全局参数：`--db 路径`、`--no-color`。

## 分类规则

内置一份中文关键词词典（美团/饿了么→餐饮，地铁/滴滴→交通，淘宝/京东→购物，房租→居住，Apple/耳机→数码，iCloud/Netflix→订阅…），先匹配用户规则，再匹配内置词典，最后落到「其他」。

`ledger categorize 7 娱乐` 会把那条记录改成「娱乐」，同时把商家名（比如「星巴克」）写进规则表，下次同样的商家直接归到娱乐——越用越准。规则可以用 `ledger rules ls` 看到来源（手写 / 学习）。

## 数据与隐私

- 默认账本：`~/.ledger-cat/ledger.db`（SQLite），不会离开本机。
- 金额一律按「分」存整数，不用浮点数，避免 0.1 + 0.2 的经典问题。
- 报表 HTML 不含任何远程请求、不含脚本，可以随便转发。

## 开发

```
ledgercat/
├── db.py          # SQLite：交易 / 规则 / 预算
├── importers.py   # 支付宝、微信、通用 CSV 解析 + 去重哈希
├── rules.py       # 内置词典 + 用户规则 + 学习
├── report.py      # 终端报表
├── html.py        # 单文件 HTML 报表
└── cli.py         # 命令行入口
```

```bash
pytest            # 31 个测试
```

## 发版

改版本号 + CHANGELOG，然后：

```bash
git push origin main
git tag -a v0.2.0 -m "v0.2.0" && git push origin v0.2.0
```

Release 工作流会跑测试、构建 wheel/sdist 并创建 Release；要重发已有版本，在 Actions 里手动跑 `release` 并填上 tag。

小坑：别把 tag 打在 `[skip ci]` 的 bot 提交上——GitHub 会跳过那次 push 的所有工作流。

## License

MIT

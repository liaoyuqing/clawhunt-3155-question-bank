# 商机经理练习题库（32 题）：匹配候选复核与引荐简报纠错

面向会员空间平台商机经理的分岗训练题库：共 32 题（单选 10、多选 8、判断 4、情景 8、简答 2），
其中 10 道匹配候选复核题（情景 6、单选 1、多选 2、判断 1）每题各附一张虚构匹配结果卡片，2 道简答题各附一份含 3 处错误的虚构引荐简报、
参考答案与 5 条评分要点。题库以 JSON 与 CSV 两种格式同源交付，全部产物由脚本确定性生成，
一条命令即可完成逐条验收自检。

## 交付物清单

| 文件 | 内容 | 数量 |
| --- | --- | --- |
| data/question_bank.json | 题库（JSON 数组，32 个题目对象） | 32 题 |
| data/question_bank.csv | 题库（CSV，UTF-8，8 列） | 32 行 |
| cards/CARD-01.json 至 cards/CARD-10.json | 匹配结果卡片素材 | 10 张 |
| data/short_answer_keys.json | 简答题参考答案与评分要点（按题号索引） | 2 份 |
| docs/short-answer-keys.md | 简答题人工阅卷版：简报原文、错误清单、参考答案、评分表 | 2 份 |
| docs/knowledge-coverage.md | 知识点覆盖表（含题型、难度、卡片索引） | 7 个知识点 |
| scripts/generate.py | 生成脚本（确定性输出） | 1 |
| scripts/verify.py | 验收脚本（AC1 至 AC8 逐条断言） | 1 |
| tests/test_question_bank.py | pytest 用例 | 13 个 |

## 环境与运行

- Python 3.11（3.9 及以上均可，仅用标准库生成与验证）。
- 测试依赖 pytest 8.0 及以上，安装：pip install -r requirements.txt。
- 本单不依赖其他工单接口，无接口桩或 mock；题库为纯离线素材，不连接任何外部服务。

一条命令验收：

```powershell
python scripts/verify.py
```

预期输出 8 行 `ACn PASS` 与最后一行 `SUMMARY passed=8 failed=0`，退出码 0。

其他命令：

```powershell
python scripts/generate.py     # 重新生成 data/、cards/、docs/ 下的全部产物
python -m pytest -q            # 13 个测试，覆盖题量、卡片、简答、CSV 一致性、虚构名与确定性
```

生成脚本不读取时间、随机数与网络，两次运行结果逐字节一致；`verify.py` 会把仓库产物与脚本输出逐文件比对。

## 目录结构

```
.
├── README.md
├── requirements.txt
├── .gitignore
├── cards
│   ├── CARD-01.json
│   ├── CARD-02.json
│   ├── CARD-03.json
│   ├── CARD-04.json
│   ├── CARD-05.json
│   ├── CARD-06.json
│   ├── CARD-07.json
│   ├── CARD-08.json
│   ├── CARD-09.json
│   └── CARD-10.json
├── data
│   ├── question_bank.json
│   ├── question_bank.csv
│   └── short_answer_keys.json
├── docs
│   ├── knowledge-coverage.md
│   └── short-answer-keys.md
├── scripts
│   ├── quiz_cards.py       # 知识点、虚构实体、10 张卡片、2 份简答案例
│   ├── quiz_questions.py   # Q01 至 Q30 题干、选项、答案与解析
│   ├── generate.py         # 渲染题库、卡片与文档
│   └── verify.py           # AC1 至 AC8 断言与 SUMMARY 汇总
└── tests
    └── test_question_bank.py
```

## 题目字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| question_id | string | Q01 至 Q32，连续且唯一 |
| type | string | 单选、多选、判断、情景、简答 |
| stem | string | 题干；带卡片的题目内嵌卡片全文，简答题内嵌简报全文 |
| options | array | 单选与情景 4 项；多选 5 至 6 项；判断为「正确」「错误」；简答为空数组 |
| answer | string | 单选与情景为选项字母；多选为升序字母组合（如 ABC）；判断为「正确」或「错误」；简答为参考答案全文 |
| explanation | string | 解析；简答题为 3 处错误说明与评分要点 |
| knowledge_point | string | 7 个知识点之一 |
| difficulty | string | 基础、进阶、挑战 |

CSV 与 JSON 字段一一对应，`options` 列存放 JSON 数组字符串（例如 `["A. ...", "B. ..."]`），便于程序解析；
两边的逐字段一致性由 `verify.py` 的 AC4 与 pytest 用例同时校验。

## 匹配结果卡片

字段：`card_id`、`question_id`、`demander`、`demand`、`candidate`、`candidate_profile`、
`match_score`（0 至 100）、`match_reasons`（固定 3 条）、`risk_notes`、`review_decision`
（采纳、不采纳、暂缓，供讲师与复核使用）。

题干由同一份卡片数据渲染，因此卡片文件的候选企业、匹配分、3 条理由与风险提示与题干逐字一致；
正确答案取自卡片的标准处置，解析中说明判断依据。10 张卡片与 10 道匹配复核题按题号一对一，覆盖三种处置：
采纳 3 张（CARD-01、CARD-06、CARD-07）、暂缓 3 张（CARD-02、CARD-08、CARD-10）、
不采纳 4 张（CARD-03 同一集团、CARD-04 低分无效匹配、CARD-05 直接竞争、CARD-09 未结纠纷冲突硬性条件）。

## 知识点覆盖

| 知识点 | 题数 |
| --- | --- |
| 商机状态流转与完成标准 | 4 |
| 匹配候选复核 | 10 |
| 利益冲突识别 | 4 |
| 引荐简报必备要素 | 4 |
| 仅员工撮合 | 2 |
| 撮合证明条件 | 4 |
| Agent 使用边界 | 4 |

逐题型、逐难度的完整矩阵见 `docs/knowledge-coverage.md`，其数字由生成脚本按题库统计，`verify.py` 会逐格复核。

## 简答题与评分

两道简答题各含一份虚构引荐简报与 3 处可枚举错误，满分各 20 分，5 条评分要点各 4 分，逐条对应错误编号：

- Q31：缺少保密事项、预算与内部立项时间超范围披露、未识别双方同场竞标的竞争关系。
- Q32：披露候选方内部底价与成本结构、让候选方直接联系需求方而绕过仅员工撮合、未披露双方同属一个控股集团。

人工阅卷版见 `docs/short-answer-keys.md`，含简报原文、错误清单表与修改建议。

## 验收映射

| 验收项 | 判据 | 实现 |
| --- | --- | --- |
| AC1 题量 32 与题型分布 | 计数断言 | AC1 |
| AC2 匹配复核题不少于 6 道且每题附卡片 | 卡片与匹配复核题号一对一，逐字段比对题干与答案 | AC2 |
| AC3 2 道简答各附参考答案与不少于 3 条评分要点 | 错误编号、评分要点映射与总分 | AC3 |
| AC4 JSON 可解析、explanation 非空、CSV 同源 | 标准库解析与逐字段比对 | AC4 |
| 覆盖表数字与题库一致 | 解析 Markdown 表格复核 | AC5 |
| 字段完整、题号连续、答案格式合法 | 结构校验 | AC6 |
| 企业名全部虚构，无真实主体与联系方式 | 实体后缀、黑名单、残留公司名、号码正则 | AC7 |
| 产物可由脚本复现 | 两次生成比对与磁盘逐字节比对 | AC8 |

## 已知限制

1. 题库只提供题目与答案素材，不含作答端程序；简答题需按 `docs/short-answer-keys.md` 的评分要点人工判分，未提供自动评分逻辑。
2. 卡片中的匹配分、案例数量与风险描述均为教学用虚构示例，不代表真实匹配引擎输出；接入真实系统时需按引擎字段做一次映射。
3. 题量与题型比例按本单口径固定为 32 题；增删题目需同步修改 `scripts/quiz_cards.py` 中的 `TYPE_TARGET` 并重跑 `python scripts/verify.py`，否则 AC1 会失败。
4. CSV 为 UTF-8 无 BOM；用 Excel 直接双击可能显示乱码，请用「数据 → 自文本/CSV」并选择 UTF-8 编码导入。
5. 未提供 QTI 或 Moodle 等学习平台的导入包，如需导入需另做格式转换。

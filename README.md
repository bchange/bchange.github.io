# 社会治理知识图谱提取器

围绕《习近平谈治国理政》等论述著作，自动提取社会治理领域知识图谱的工具。
按照"建模 → 抽取 → 融合 → 加工 → 迭代"五步法实现，专为教材编写、思政课教学、政策研究设计。

**在线演示**：<https://bchange.github.io/>（基于示例文本生成的交互式图谱）

## 核心能力

| 模块 | 说明 |
|------|------|
| 章节自动检测 | 识别"第X章/节"等结构，每个实体/关系标注原文出处 |
| 同义对齐 | "社会管理 → 社会治理" 等概念演化关系保留 |
| 实体识别 | 内置 6 类 100+ 标准实体（顶层概念/核心主体/关键领域/重要理念/具体举措/目标成果）|
| 关系抽取 | 领域先验 + 同句共现 + 关系动词模式三层叠加 |
| 知识推理 | 传递闭包规则，发现隐含关系 |
| 标识性概念识别 | 综合词频 + 度中心度 + 类型权重，自动标出 Top-10 核心概念 |
| 讨论提纲生成 | 围绕每个标识性概念生成 3 个层次递进的讨论问题 |
| 多书合并 | 跨卷次合并，构建总图谱 |

## 输出格式

每次运行产生 4 个文件：

- `*.html` — 交互式知识图谱可视化（D3.js，含图谱/讨论提纲双视图）
- `*.json` — 结构化数据（图谱 + 讨论提纲 + 本体定义）
- `*.cypher` — Neo4j 导入脚本（保留同义词、标识标记、推理标记）
- `*_报告.md` — Markdown 学习报告（标识性概念排名、讨论提纲、关系清单）

## 用法

```bash
# 单本书提取
python3 extract_knowledge_graph.py extract 习近平谈治国理政第四卷.pdf -o output/

# 多本书合并
python3 extract_knowledge_graph.py merge v1.json v2.json v3.json -o 总图谱/
```

支持格式：

- `.txt` 无需依赖
- `.pdf` 需要 `pip install pdfplumber`
- `.epub` 需要 `pip install ebooklib beautifulsoup4`

## 示例输出

`sample_outputs/` 目录提供基于示例文本的四种格式输出，供参考。

## 五步法对应关系

| 方法论步骤 | 工具实现 |
|------|------|
| ① 知识建模 | `ENTITY_SCHEMA`（6 类实体 + Neo4j 标签）、`RELATION_PATTERNS`、`PRIOR_RELATIONS` |
| ② 知识抽取 | `recognize_entities` + `extract_relations`（含同义对齐与来源标注） |
| ③ 知识融合 | 别名 → 标准词映射；多书合并时累加 occurrences 与 evidence |
| ④ 知识加工 | `infer_implicit_relations`（传递闭包）；4 种格式导出 |
| ⑤ 迭代运维 | `merge` 子命令支持新卷出版后的增量合并 |

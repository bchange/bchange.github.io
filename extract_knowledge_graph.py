#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
社会治理知识图谱提取器 v1.0
=========================================
从习近平社会治理论述电子书中自动提取知识图谱，
输出可交互的 HTML 可视化文件。

用法:
    python3 extract_knowledge_graph.py <书籍文件> [输出.html]

支持格式:
    .txt   纯文本（无需额外依赖）
    .pdf   需要: pip install pdfplumber
    .epub  需要: pip install ebooklib beautifulsoup4

示例:
    python3 extract_knowledge_graph.py 习近平谈治国理政第四卷.pdf
    python3 extract_knowledge_graph.py speeches.txt governance_graph.html
"""

import sys
import json
import re
import os
import math
from pathlib import Path
from collections import defaultdict, Counter
from datetime import datetime
import html as html_module

# ============================================================
# 模块1：知识图谱本体定义（社会治理专用词典）
# ============================================================

ENTITY_SCHEMA = {
    "顶层概念": {
        "color": "#C0392B",
        "size": 32,
        "entities": [
            "社会治理", "社会建设", "国家治理", "中国式现代化",
            "全面建成小康社会", "全面建设社会主义现代化国家",
            "人类命运共同体", "共同富裕", "新时代",
            "中国特色社会主义", "社会主义现代化", "伟大复兴",
            "第二个百年奋斗目标", "两个一百年", "社会管理",
            "国家治理体系", "国家治理能力", "治理现代化",
        ]
    },
    "核心主体": {
        "color": "#2980B9",
        "size": 26,
        "entities": [
            "中国共产党", "人民", "政府", "国家", "党",
            "社会组织", "基层群众自治组织", "群众", "公民",
            "党委", "党政机关", "企业", "市场主体",
            "居委会", "村委会", "志愿者", "社会力量",
            "专业社会工作者", "基层干部", "网格员",
        ]
    },
    "关键领域": {
        "color": "#27AE60",
        "size": 22,
        "entities": [
            "民生保障", "教育", "医疗", "社保", "住房", "就业",
            "基层治理", "公共安全", "乡村振兴", "生态文明",
            "文化建设", "社区治理", "网络治理", "食品安全",
            "养老服务", "城乡治理", "社会救助", "民政工作",
            "妇女儿童权益", "残疾人事业", "扶贫开发",
            "收入分配", "社会保障体系", "医疗卫生",
        ]
    },
    "重要理念": {
        "color": "#8E44AD",
        "size": 24,
        "entities": [
            "以人民为中心", "共建共治共享", "全过程人民民主",
            "枫桥经验", "精准治理", "数字治理", "智慧治理",
            "社会主义核心价值观", "法治", "德治", "自治",
            "党的领导", "系统治理", "源头治理", "综合治理",
            "依法治国", "以德治国", "群众路线",
            "共建共享", "人民主体地位", "公平正义",
            "三治融合", "自治法治德治", "党建引领",
        ]
    },
    "具体举措": {
        "color": "#D68910",
        "size": 20,
        "entities": [
            "脱贫攻坚", "疫情防控", "扫黑除恶", "放管服改革",
            "乡村振兴战略", "新型城镇化", "三社联动",
            "网格化管理", "一站式服务", "诉源治理",
            "平安建设", "信访制度改革", "社会信用体系",
            "基层党建", "党员志愿服务", "群防群治",
            "矛盾纠纷化解", "多元调解", "12345热线",
            "数字政府", "政务服务", "智慧城市",
        ]
    },
    "目标成果": {
        "color": "#17A589",
        "size": 22,
        "entities": [
            "社会和谐稳定", "人民幸福", "公平正义",
            "平安中国", "法治中国", "美丽中国",
            "人民安居乐业", "全面小康", "中华民族伟大复兴",
            "社会主义和谐社会", "社会公平", "共同富裕",
            "幸福感", "获得感", "安全感",
        ]
    },
}

# 关系提取词汇（动词/短语模式）
RELATION_PATTERNS = [
    ("领导", r"(?:领导|统领|引领|主导|掌舵)"),
    ("指导", r"(?:指导|指引|引导|指明|指出|强调)"),
    ("包含", r"(?:包括|包含|涵盖|涉及|囊括)"),
    ("推进", r"(?:推进|推动|促进|加快|加强|深化|推行)"),
    ("保障", r"(?:保障|保证|维护|捍卫|确保|维系)"),
    ("实现", r"(?:实现|达到|完成|取得|达成|促成)"),
    ("服务", r"(?:服务|服务于|服务好|为.*?服务)"),
    ("依靠", r"(?:依靠|依赖|借助|运用|发挥)"),
    ("协同", r"(?:协同|配合|联动|协调|统筹|整合)"),
    ("强化", r"(?:强化|增强|提升|提高|完善|健全)"),
    ("属于", r"(?:是|属于|归属|纳入|列为)"),
    ("目标", r"(?:目标是|目的是|旨在|致力于|追求)"),
]

# 实体之间的先验关系（基于领域知识预设）
PRIOR_RELATIONS = [
    ("中国共产党", "领导", "社会治理"),
    ("以人民为中心", "指导", "社会治理"),
    ("共建共治共享", "是", "社会治理格局"),
    ("社会治理", "包含", "民生保障"),
    ("社会治理", "包含", "基层治理"),
    ("社会治理", "包含", "公共安全"),
    ("民生保障", "包含", "教育"),
    ("民生保障", "包含", "医疗"),
    ("民生保障", "包含", "社保"),
    ("民生保障", "包含", "住房"),
    ("民生保障", "包含", "就业"),
    ("枫桥经验", "属于", "基层治理"),
    ("数字治理", "推进", "社会治理"),
    ("脱贫攻坚", "实现", "全面小康"),
    ("乡村振兴", "协同", "基层治理"),
    ("国家治理", "包含", "社会治理"),
    ("社会建设", "包含", "社会治理"),
    ("人民", "是", "社会治理的主体"),
    ("法治", "保障", "社会治理"),
    ("党的领导", "保障", "社会治理"),
    ("全过程人民民主", "保障", "人民主体地位"),
    ("三治融合", "推进", "基层治理"),
    ("平安建设", "目标", "社会和谐稳定"),
    ("中国式现代化", "包含", "国家治理"),
    ("网格化管理", "推进", "基层治理"),
    ("社会主义核心价值观", "指导", "社会建设"),
]


# ============================================================
# 模块2：文本提取
# ============================================================

def extract_text_from_txt(path: str) -> str:
    """从 TXT 文件提取文本"""
    for enc in ("utf-8", "gbk", "gb18030", "utf-16"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, LookupError):
            continue
    raise ValueError(f"无法解码文件 {path}，请将其转换为 UTF-8 编码。")


def extract_text_from_pdf(path: str) -> str:
    """从 PDF 文件提取文本（需要 pdfplumber）"""
    try:
        import pdfplumber
    except ImportError:
        raise ImportError("处理 PDF 需要安装 pdfplumber：pip install pdfplumber")
    pages_text = []
    with pdfplumber.open(path) as pdf:
        total = len(pdf.pages)
        for i, page in enumerate(pdf.pages):
            sys.stderr.write(f"\r  正在提取 PDF 第 {i+1}/{total} 页...")
            t = page.extract_text()
            if t:
                pages_text.append(t)
    sys.stderr.write("\n")
    return "\n".join(pages_text)


def extract_text_from_epub(path: str) -> str:
    """从 EPUB 文件提取文本（需要 ebooklib + bs4）"""
    try:
        import ebooklib
        from ebooklib import epub
        from bs4 import BeautifulSoup
    except ImportError:
        raise ImportError("处理 EPUB 需要安装依赖：pip install ebooklib beautifulsoup4")
    book = epub.read_epub(path)
    texts = []
    for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        soup = BeautifulSoup(item.get_content(), "html.parser")
        texts.append(soup.get_text())
    return "\n".join(texts)


def extract_text(path: str) -> str:
    """根据文件扩展名自动选择提取方式"""
    ext = Path(path).suffix.lower()
    print(f"[1/4] 正在提取文本（格式: {ext or '未知'}）...")
    if ext == ".pdf":
        return extract_text_from_pdf(path)
    elif ext == ".epub":
        return extract_text_from_epub(path)
    else:
        return extract_text_from_txt(path)


# ============================================================
# 模块3：文本预处理与分句
# ============================================================

def split_sentences(text: str) -> list:
    """将中文文本分割为句子列表"""
    # 清理多余空白
    text = re.sub(r"[\r\n\t ]{2,}", "\n", text)
    # 按句末标点分割
    sentences = re.split(r"(?<=[。！？；\n])", text)
    # 过滤太短的片段
    return [s.strip() for s in sentences if len(s.strip()) >= 8]


def clean_text(text: str) -> str:
    """去除页眉页脚、页码等噪声"""
    # 去除页码（纯数字行）
    text = re.sub(r"^\d{1,4}\s*$", "", text, flags=re.MULTILINE)
    # 去除常见页眉关键词
    text = re.sub(r"^(习近平谈治国理政|第[一二三四五六七八九十]+[卷册章节])\s*$",
                  "", text, flags=re.MULTILINE)
    return text


# ============================================================
# 模块4：实体识别
# ============================================================

def build_entity_dict() -> dict:
    """构建实体→类型映射字典，长词优先"""
    entity_dict = {}
    for etype, info in ENTITY_SCHEMA.items():
        for ent in info["entities"]:
            entity_dict[ent] = etype
    return entity_dict


def find_entities_in_text(text: str, entity_dict: dict) -> tuple:
    """
    在文本中查找所有实体出现，返回：
    - entity_counts: Counter {entity: frequency}
    - entity_sentences: {entity: [sentence, ...]}  最多保留5条例句
    """
    sentences = split_sentences(text)
    entity_counts = Counter()
    entity_sentences = defaultdict(list)

    # 按实体名称长度降序匹配，避免短词屏蔽长词
    sorted_entities = sorted(entity_dict.keys(), key=len, reverse=True)

    for sent in sentences:
        matched_in_sent = set()
        for ent in sorted_entities:
            if ent in sent:
                entity_counts[ent] += 1
                matched_in_sent.add(ent)
                if len(entity_sentences[ent]) < 5:
                    entity_sentences[ent].append(sent[:120])

    return entity_counts, entity_sentences


# ============================================================
# 模块5：关系抽取
# ============================================================

def extract_relations_from_text(text: str, entity_dict: dict,
                                 entity_counts: Counter) -> list:
    """
    从文本中抽取实体间关系。
    策略：
      1. 先用先验关系库（对书中有提及的实体）
      2. 再用同句共现 + 关系动词模式抽取
    返回三元组列表：[(head, relation, tail, weight, evidence), ...]
    """
    found_entities = set(entity_counts.keys())
    relation_counter = Counter()
    relation_evidence = defaultdict(list)

    # ---- 策略1：先验关系（只保留书中出现的实体对）
    for head, rel, tail in PRIOR_RELATIONS:
        # 尾实体可能带修饰语，直接检索头尾核心词
        h_found = any(head in e for e in found_entities) or head in found_entities
        t_core = tail.replace("的主体", "").replace("格局", "").replace("的", "")
        t_found = any(t_core in e for e in found_entities) or tail in found_entities
        if h_found and (t_found or t_core in text):
            key = (head, rel, tail)
            relation_counter[key] += 5  # 先验关系给予较高初始权重
            relation_evidence[key].append("（领域先验知识）")

    # ---- 策略2：同句共现 + 关系动词
    sorted_entities = sorted(found_entities, key=len, reverse=True)
    sentences = split_sentences(text)

    # 编译关系模式
    compiled_patterns = [(name, re.compile(pat)) for name, pat in RELATION_PATTERNS]

    for sent in sentences:
        # 找出句中出现的实体
        in_sent = [e for e in sorted_entities if e in sent]
        if len(in_sent) < 2:
            continue
        # 两两检查是否有关系动词连接
        for i, head in enumerate(in_sent):
            for tail in in_sent[i+1:]:
                if head == tail:
                    continue
                # 检查句中 head...verb...tail 或 tail...verb...head
                for rel_name, pat in compiled_patterns:
                    # 简化：只要句中同时出现两实体和关系词，就记录
                    if pat.search(sent):
                        # 判断顺序
                        hi, ti = sent.find(head), sent.find(tail)
                        if hi < ti:
                            key = (head, rel_name, tail)
                        else:
                            key = (tail, rel_name, head)
                        relation_counter[key] += 1
                        if len(relation_evidence[key]) < 3:
                            relation_evidence[key].append(sent[:100])

    # ---- 构造最终关系列表（去重，按权重降序）
    relations = []
    for (head, rel, tail), weight in relation_counter.most_common():
        if head in found_entities or tail in found_entities:
            relations.append({
                "head": head,
                "relation": rel,
                "tail": tail,
                "weight": weight,
                "evidence": relation_evidence[(head, rel, tail)][:2],
            })

    return relations


# ============================================================
# 模块6：图谱构建
# ============================================================

def build_graph(entity_counts: Counter, entity_dict: dict,
                entity_sentences: dict, relations: list) -> dict:
    """将抽取结果组织为图谱节点/边数据结构"""
    nodes = []
    node_ids = {}
    for ent, count in entity_counts.most_common():
        etype = entity_dict.get(ent, "其他")
        info = ENTITY_SCHEMA.get(etype, {"color": "#95A5A6", "size": 16})
        nid = len(nodes)
        node_ids[ent] = nid
        nodes.append({
            "id": nid,
            "label": ent,
            "type": etype,
            "color": info["color"],
            "size": info["size"] + math.log(count + 1) * 3,
            "count": count,
            "sentences": entity_sentences.get(ent, []),
        })

    edges = []
    seen_edges = set()
    for rel in relations:
        h, t = rel["head"], rel["tail"]
        if h not in node_ids or t not in node_ids:
            continue
        eid = (node_ids[h], node_ids[t])
        if eid in seen_edges:
            continue
        seen_edges.add(eid)
        edges.append({
            "source": node_ids[h],
            "target": node_ids[t],
            "relation": rel["relation"],
            "weight": rel["weight"],
            "evidence": rel["evidence"],
        })

    return {"nodes": nodes, "edges": edges}


# ============================================================
# 模块7：HTML 报告生成
# ============================================================

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>社会治理知识图谱 — {source_name}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@400;600;700&family=Noto+Sans+SC:wght@300;400;500&display=swap" rel="stylesheet">
<script src="https://d3js.org/d3.v7.min.js"></script>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:'Noto Sans SC',sans-serif;background:#0f172a;color:#e2e8f0;min-height:100vh}}

/* ── 顶栏 ── */
header{{background:linear-gradient(135deg,#1e3a5f 0%,#1a1a2e 100%);
  padding:20px 32px;display:flex;align-items:center;justify-content:space-between;
  border-bottom:1px solid #334155;box-shadow:0 2px 20px rgba(0,0,0,.4)}}
.logo{{font-family:'Noto Serif SC',serif;font-size:1.3rem;font-weight:700;
  color:#60a5fa;letter-spacing:.05em}}
.meta{{font-size:.78rem;color:#94a3b8;text-align:right;line-height:1.7}}

/* ── 主布局 ── */
.layout{{display:grid;grid-template-columns:280px 1fr 300px;height:calc(100vh - 65px);overflow:hidden}}

/* ── 左侧面板 ── */
.panel-left{{background:#1e293b;border-right:1px solid #334155;overflow-y:auto;padding:16px}}
.panel-title{{font-size:.7rem;text-transform:uppercase;letter-spacing:.1em;color:#64748b;
  margin-bottom:12px;padding-bottom:6px;border-bottom:1px solid #334155}}
.stat-card{{background:#0f172a;border-radius:8px;padding:12px 16px;margin-bottom:8px;
  border:1px solid #1e3a5f}}
.stat-num{{font-size:1.6rem;font-weight:700;color:#60a5fa;line-height:1}}
.stat-label{{font-size:.72rem;color:#94a3b8;margin-top:4px}}

/* 图例 */
.legend-item{{display:flex;align-items:center;gap:8px;padding:7px 10px;
  border-radius:6px;cursor:pointer;transition:background .15s;margin-bottom:2px;
  font-size:.82rem}}
.legend-item:hover,.legend-item.active{{background:#334155}}
.legend-dot{{width:12px;height:12px;border-radius:50%;flex-shrink:0}}
.legend-count{{margin-left:auto;font-size:.7rem;color:#64748b;
  background:#0f172a;padding:1px 6px;border-radius:10px}}

/* 词频榜 */
.freq-item{{display:flex;align-items:center;gap:8px;padding:5px 0;font-size:.8rem;
  border-bottom:1px solid #1e293b}}
.freq-rank{{width:18px;text-align:right;color:#64748b;font-size:.7rem}}
.freq-bar-wrap{{flex:1}}
.freq-bar{{height:4px;border-radius:2px;background:#3b82f6;transition:width .3s}}
.freq-name{{color:#cbd5e1;min-width:80px}}
.freq-val{{font-size:.7rem;color:#64748b;margin-left:auto}}

/* ── 中央画布 ── */
.canvas-wrap{{position:relative;overflow:hidden;background:radial-gradient(ellipse at 50% 50%,#0d2137 0%,#0f172a 100%)}}
#graph-svg{{width:100%;height:100%}}
.toolbar{{position:absolute;top:14px;left:50%;transform:translateX(-50%);
  display:flex;gap:8px;z-index:10}}
.btn{{background:#1e293b;border:1px solid #334155;color:#cbd5e1;
  padding:6px 14px;border-radius:20px;font-size:.78rem;cursor:pointer;
  font-family:inherit;transition:all .15s}}
.btn:hover{{background:#334155;border-color:#475569}}
.search-wrap{{position:absolute;top:14px;right:14px;z-index:10}}
.search-input{{background:#1e293b;border:1px solid #334155;color:#e2e8f0;
  padding:6px 12px;border-radius:20px;font-size:.8rem;width:160px;
  font-family:inherit;outline:none}}
.search-input:focus{{border-color:#60a5fa}}
.node-label{{font-size:11px;fill:#e2e8f0;pointer-events:none;
  text-shadow:0 1px 3px rgba(0,0,0,.9)}}
.link{{stroke-opacity:.5;fill:none}}
.link-label{{font-size:9px;fill:#94a3b8;pointer-events:none}}
.node{{cursor:pointer;transition:opacity .2s}}
.node:hover circle{{filter:brightness(1.3)}}

/* ── 右侧详情面板 ── */
.panel-right{{background:#1e293b;border-left:1px solid #334155;overflow-y:auto;padding:16px}}
.detail-empty{{color:#475569;font-size:.85rem;text-align:center;margin-top:40px;
  line-height:1.8}}
.detail-title{{font-family:'Noto Serif SC',serif;font-size:1.1rem;font-weight:600;
  color:#f1f5f9;margin-bottom:4px}}
.detail-type{{display:inline-block;font-size:.7rem;padding:2px 8px;
  border-radius:10px;margin-bottom:14px;color:#fff}}
.detail-section{{margin-bottom:16px}}
.detail-section-title{{font-size:.7rem;text-transform:uppercase;letter-spacing:.08em;
  color:#64748b;margin-bottom:8px;padding-bottom:4px;border-bottom:1px solid #334155}}
.evidence-item{{background:#0f172a;border-radius:6px;padding:10px;
  font-size:.78rem;line-height:1.7;color:#94a3b8;margin-bottom:6px;
  border-left:2px solid #3b82f6}}
.rel-tag{{display:inline-block;background:#1e3a5f;color:#93c5fd;
  font-size:.72rem;padding:3px 8px;border-radius:4px;margin:3px 2px}}
.related-node{{display:flex;align-items:center;gap:8px;padding:6px 0;
  border-bottom:1px solid #0f172a;cursor:pointer;font-size:.82rem}}
.related-node:hover{{color:#60a5fa}}

/* 滚动条 */
::-webkit-scrollbar{{width:4px}}
::-webkit-scrollbar-track{{background:#0f172a}}
::-webkit-scrollbar-thumb{{background:#334155;border-radius:2px}}

@media(max-width:900px){{
  .layout{{grid-template-columns:1fr}}
  .panel-left,.panel-right{{display:none}}
}}
</style>
</head>
<body>
<header>
  <div class="logo">社会治理知识图谱</div>
  <div class="meta">
    来源：{source_name}<br>
    节点 {node_count} 个 &nbsp;|&nbsp; 关系 {edge_count} 条 &nbsp;|&nbsp;
    生成于 {gen_time}
  </div>
</header>

<div class="layout">
  <!-- 左侧：统计 + 图例 + 词频 -->
  <aside class="panel-left">
    <div class="panel-title">图谱统计</div>
    <div class="stat-card">
      <div class="stat-num">{node_count}</div>
      <div class="stat-label">知识节点</div>
    </div>
    <div class="stat-card">
      <div class="stat-num">{edge_count}</div>
      <div class="stat-label">关系连接</div>
    </div>
    <div class="stat-card">
      <div class="stat-num">{total_mentions}</div>
      <div class="stat-label">实体总出现次数</div>
    </div>

    <div class="panel-title" style="margin-top:20px">实体类型</div>
    <div id="legend"></div>

    <div class="panel-title" style="margin-top:20px">高频词前20</div>
    <div id="freq-list"></div>
  </aside>

  <!-- 中央：D3 图谱画布 -->
  <main class="canvas-wrap">
    <div class="toolbar">
      <button class="btn" onclick="resetZoom()">重置视图</button>
      <button class="btn" onclick="toggleLabels()">切换标签</button>
      <button class="btn" onclick="downloadSVG()">导出 SVG</button>
    </div>
    <div class="search-wrap">
      <input class="search-input" id="search" placeholder="搜索节点…"
             oninput="searchNode(this.value)">
    </div>
    <svg id="graph-svg"></svg>
  </main>

  <!-- 右侧：节点详情 -->
  <aside class="panel-right">
    <div id="detail">
      <div class="detail-empty">
        点击图谱中的节点<br>查看详情、例句与关联关系
      </div>
    </div>
  </aside>
</div>

<script>
// ── 图谱数据 ──
const GRAPH = {graph_json};

// ── D3 初始化 ──
const svg = d3.select("#graph-svg");
const container = svg.append("g");

const width  = () => svg.node().clientWidth  || 900;
const height = () => svg.node().clientHeight || 600;

// 箭头标记
svg.append("defs").selectAll("marker")
  .data(["end"])
  .join("marker")
    .attr("id", d => d)
    .attr("viewBox", "0 -5 10 10")
    .attr("refX", 22)
    .attr("refY", 0)
    .attr("markerWidth", 6)
    .attr("markerHeight", 6)
    .attr("orient", "auto")
  .append("path")
    .attr("d", "M0,-5L10,0L0,5")
    .attr("fill", "#475569");

// 力模拟
const sim = d3.forceSimulation(GRAPH.nodes)
  .force("link", d3.forceLink(GRAPH.edges)
    .id(d => d.id)
    .distance(d => 80 + 100 / (d.weight || 1))
    .strength(0.4))
  .force("charge", d3.forceManyBody().strength(-320))
  .force("center", d3.forceCenter(width() / 2, height() / 2))
  .force("collide", d3.forceCollide(d => d.size + 10));

// 边
const linkG = container.append("g");
const link = linkG.selectAll("line")
  .data(GRAPH.edges)
  .join("line")
    .attr("class", "link")
    .attr("stroke", "#334155")
    .attr("stroke-width", d => Math.min(Math.sqrt(d.weight) * 1.2, 5))
    .attr("marker-end", "url(#end)");

// 边标签
const linkLabel = container.append("g")
  .selectAll("text")
  .data(GRAPH.edges)
  .join("text")
    .attr("class", "link-label")
    .text(d => d.relation);

// 节点组
const nodeG = container.append("g");
const node = nodeG.selectAll("g")
  .data(GRAPH.nodes)
  .join("g")
    .attr("class", "node")
    .call(d3.drag()
      .on("start", dragStart)
      .on("drag",  dragged)
      .on("end",   dragEnd))
    .on("click", (e, d) => showDetail(d));

node.append("circle")
  .attr("r", d => d.size / 2)
  .attr("fill", d => d.color)
  .attr("fill-opacity", 0.85)
  .attr("stroke", d => d.color)
  .attr("stroke-width", 1.5)
  .attr("stroke-opacity", 0.5);

node.append("text")
  .attr("class", "node-label")
  .attr("dy", d => d.size / 2 + 12)
  .attr("text-anchor", "middle")
  .text(d => d.label);

// 缩放
const zoom = d3.zoom()
  .scaleExtent([0.2, 4])
  .on("zoom", e => container.attr("transform", e.transform));
svg.call(zoom);

// 模拟 tick
sim.on("tick", () => {{
  link
    .attr("x1", d => d.source.x)
    .attr("y1", d => d.source.y)
    .attr("x2", d => d.target.x)
    .attr("y2", d => d.target.y);
  linkLabel
    .attr("x", d => (d.source.x + d.target.x) / 2)
    .attr("y", d => (d.source.y + d.target.y) / 2);
  node.attr("transform", d => `translate(${{d.x}},${{d.y}})`);
}});

// 拖拽
function dragStart(e, d) {{ sim.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y; }}
function dragged(e, d)    {{ d.fx = e.x; d.fy = e.y; }}
function dragEnd(e, d)    {{ sim.alphaTarget(0); d.fx = null; d.fy = null; }}

// ── 工具栏 ──
function resetZoom() {{
  svg.transition().duration(600)
    .call(zoom.transform, d3.zoomIdentity.translate(width()/2, height()/2).scale(0.8));
}}

let labelsVisible = true;
function toggleLabels() {{
  labelsVisible = !labelsVisible;
  d3.selectAll(".node-label").style("display", labelsVisible ? null : "none");
}}

function downloadSVG() {{
  const s = new XMLSerializer();
  const src = '<?xml version="1.0" standalone="no"?>\r\n' + s.serializeToString(svg.node());
  const url = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(src);
  const a = document.createElement("a"); a.href = url;
  a.download = "knowledge_graph.svg"; a.click();
}}

// ── 搜索 ──
function searchNode(q) {{
  if (!q) {{ node.style("opacity", 1); return; }}
  node.style("opacity", d => d.label.includes(q) ? 1 : 0.15);
  const found = GRAPH.nodes.find(d => d.label === q);
  if (found) showDetail(found);
}}

// ── 详情面板 ──
const typeLabels = {type_labels};

function showDetail(d) {{
  const rels = GRAPH.edges.filter(e =>
    (e.source.id ?? e.source) === d.id || (e.target.id ?? e.target) === d.id);
  const related = rels.map(e => {{
    const other = (e.source.id ?? e.source) === d.id ? e.target : e.source;
    const otherNode = typeof other === "object" ? other : GRAPH.nodes[other];
    return {{node: otherNode, rel: e.relation, evidence: e.evidence}};
  }});

  let evidenceHtml = (d.sentences || []).map(s =>
    `<div class="evidence-item">"…${{escHtml(s)}}…"</div>`
  ).join("") || '<div style="color:#475569;font-size:.8rem">暂无例句</div>';

  let relHtml = related.map(r =>
    `<div class="related-node" onclick="showDetail(GRAPH.nodes[${{r.node?.id}}])">
      <span class="legend-dot" style="background:${{r.node?.color}}"></span>
      <span>${{escHtml(r.node?.label || '')}}</span>
      <span class="rel-tag">${{r.rel}}</span>
    </div>`
  ).join("") || '<div style="color:#475569;font-size:.8rem">暂无关联</div>';

  document.getElementById("detail").innerHTML = `
    <div class="detail-title">${{escHtml(d.label)}}</div>
    <span class="detail-type" style="background:${{d.color}}">
      ${{typeLabels[d.type] || d.type}}
    </span>
    <div class="detail-section">
      <div class="detail-section-title">出现频次</div>
      <div style="font-size:1.4rem;color:#60a5fa;font-weight:600">
        ${{d.count}} 次
      </div>
    </div>
    <div class="detail-section">
      <div class="detail-section-title">原文例句</div>
      ${{evidenceHtml}}
    </div>
    <div class="detail-section">
      <div class="detail-section-title">关联实体（${{related.length}} 条）</div>
      ${{relHtml}}
    </div>`;

  // 高亮节点
  node.style("opacity", n => n.id === d.id || related.some(r => r.node?.id === n.id) ? 1 : 0.25);
  link.style("opacity", e =>
    (e.source.id ?? e.source) === d.id || (e.target.id ?? e.target) === d.id ? 1 : 0.1);
}}

function escHtml(s) {{
  return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}}

// ── 图例 ──
const legend = document.getElementById("legend");
const typeGroups = {{}};
GRAPH.nodes.forEach(n => {{ typeGroups[n.type] = (typeGroups[n.type]||[]).concat(n); }});

Object.entries(typeLabels).forEach(([type, label]) => {{
  const nodes = typeGroups[type] || [];
  if (!nodes.length) return;
  const color = nodes[0].color;
  const item = document.createElement("div");
  item.className = "legend-item";
  item.innerHTML = `<span class="legend-dot" style="background:${{color}}"></span>
    ${{label}}<span class="legend-count">${{nodes.length}}</span>`;
  item.onclick = () => {{
    item.classList.toggle("active");
    node.style("opacity", n => n.type === type ? 1 : 0.2);
  }};
  legend.appendChild(item);
}});

// ── 词频榜 ──
const freqList = document.getElementById("freq-list");
const top20 = [...GRAPH.nodes].sort((a,b) => b.count - a.count).slice(0, 20);
const maxC = top20[0]?.count || 1;
top20.forEach((n, i) => {{
  const el = document.createElement("div");
  el.className = "freq-item";
  el.innerHTML = `
    <span class="freq-rank">${{i+1}}</span>
    <span class="freq-name">${{escHtml(n.label)}}</span>
    <div class="freq-bar-wrap">
      <div class="freq-bar" style="width:${{(n.count/maxC*100).toFixed(0)}}%;background:${{n.color}}"></div>
    </div>
    <span class="freq-val">${{n.count}}</span>`;
  el.onclick = () => showDetail(n);
  freqList.appendChild(el);
}});

// 自适应居中
window.addEventListener("resize", () => {{
  sim.force("center", d3.forceCenter(width()/2, height()/2));
  sim.alpha(0.2).restart();
}});
</script>
</body>
</html>"""


def generate_html(graph: dict, source_name: str) -> str:
    entity_counts_total = sum(n["count"] for n in graph["nodes"])
    type_labels = {
        "顶层概念": "顶层概念",
        "核心主体": "核心主体",
        "关键领域": "关键领域",
        "重要理念": "重要理念",
        "具体举措": "具体举措",
        "目标成果": "目标成果",
        "其他":     "其他",
    }
    return HTML_TEMPLATE.format(
        source_name=html_module.escape(source_name),
        node_count=len(graph["nodes"]),
        edge_count=len(graph["edges"]),
        total_mentions=entity_counts_total,
        gen_time=datetime.now().strftime("%Y-%m-%d %H:%M"),
        graph_json=json.dumps(graph, ensure_ascii=False),
        type_labels=json.dumps(type_labels, ensure_ascii=False),
    )


# ============================================================
# 主流程
# ============================================================

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) >= 3 else None

    if not os.path.isfile(input_path):
        print(f"错误：找不到文件 {input_path!r}")
        sys.exit(1)

    if output_path is None:
        stem = Path(input_path).stem
        output_path = stem + "_knowledge_graph.html"

    source_name = Path(input_path).name

    print(f"\n  社会治理知识图谱提取器")
    print(f"  {'─'*40}")
    print(f"  输入：{input_path}")
    print(f"  输出：{output_path}")
    print()

    # Step 1: 提取文本
    raw_text = extract_text(input_path)
    text = clean_text(raw_text)
    sentences = split_sentences(text)
    print(f"[1/4] 文本提取完成：{len(text):,} 字，{len(sentences):,} 句")

    # Step 2: 实体识别
    print("[2/4] 正在识别实体…")
    entity_dict = build_entity_dict()
    entity_counts, entity_sentences = find_entities_in_text(text, entity_dict)
    print(f"      识别到 {len(entity_counts)} 个实体，共出现 "
          f"{sum(entity_counts.values())} 次")

    # Step 3: 关系抽取
    print("[3/4] 正在抽取关系…")
    relations = extract_relations_from_text(text, entity_dict, entity_counts)
    print(f"      抽取到 {len(relations)} 条关系")

    # Step 4: 构建图谱并生成 HTML
    print("[4/4] 正在生成知识图谱…")
    graph = build_graph(entity_counts, entity_dict, entity_sentences, relations)
    html_content = generate_html(graph, source_name)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    print()
    print(f"  ✓ 完成！")
    print(f"  节点：{len(graph['nodes'])} 个")
    print(f"  关系：{len(graph['edges'])} 条")
    print(f"  输出：{output_path}")
    print()
    print(f"  用浏览器打开 {output_path} 即可交互浏览知识图谱。")


if __name__ == "__main__":
    main()

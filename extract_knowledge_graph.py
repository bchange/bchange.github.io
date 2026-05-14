#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
社会治理知识图谱提取器 v2.0
=========================================
从习近平社会治理论述电子书中自动提取知识图谱。
对应五步法：建模 → 抽取 → 融合（含同义对齐）→ 加工（含推理与多种存储）→ 迭代（多书合并）

特色：
  ✓ 章节自动检测，每个实体/关系记录原文出处
  ✓ 同义对齐：社会管理→社会治理（保留演化痕迹）
  ✓ 知识推理：传递闭包，发现隐含关系
  ✓ 标识性概念识别：基于中心度+频次自动标出核心概念
  ✓ 讨论提纲自动生成：围绕每个标识性概念生成讨论问题
  ✓ 多格式输出：HTML 可视化 + Neo4j Cypher + JSON + Markdown 学习报告
  ✓ 多书合并：将多本论述著作合并为一张总图谱

用法:
  # 处理单本书
  python3 extract_knowledge_graph.py extract <书籍文件> [-o 输出目录]

  # 合并多本书的图谱
  python3 extract_knowledge_graph.py merge <图谱1.json> <图谱2.json> ... [-o 输出目录]

支持格式: .txt（无依赖）/ .pdf（pdfplumber）/ .epub（ebooklib + bs4）

示例:
  python3 extract_knowledge_graph.py extract 第四卷.pdf -o output/
  python3 extract_knowledge_graph.py merge v1.json v2.json v3.json -o 总图谱/
"""

import sys
import json
import re
import os
import math
import argparse
from pathlib import Path
from collections import defaultdict, Counter
from datetime import datetime
import html as html_module


# ============================================================
# 模块 1：知识图谱本体（实体类型 + 同义词字典）
# ============================================================
# 设计思路：以"标准词"为键，aliases 是该实体的其他表述方式。
# 抽取时所有别名都映射回标准词（解决同义对齐问题）。

ENTITY_SCHEMA = {
    "顶层概念": {
        "color": "#C0392B", "size": 32, "neo4j_label": "Concept",
        "entities": {
            "社会治理": ["社会管理"],   # 同义演化：早期"社会管理"→后期"社会治理"
            "社会建设": [],
            "国家治理": ["治国理政"],
            "中国式现代化": ["中国式的现代化"],
            "全面建成小康社会": ["全面小康"],
            "全面建设社会主义现代化国家": ["建设社会主义现代化国家"],
            "人类命运共同体": [],
            "共同富裕": [],
            "新时代": ["新时代中国特色社会主义"],
            "中国特色社会主义": [],
            "国家治理体系": [],
            "国家治理能力": [],
            "治理现代化": ["治理体系和治理能力现代化", "国家治理现代化"],
        }
    },
    "核心主体": {
        "color": "#2980B9", "size": 26, "neo4j_label": "Actor",
        "entities": {
            "中国共产党": ["党中央", "我们党", "党"],
            "人民": ["人民群众", "广大人民", "群众"],
            "政府": ["各级政府", "人民政府"],
            "社会组织": ["社会团体", "民间组织"],
            "基层群众自治组织": ["居委会", "村委会", "村民委员会", "居民委员会"],
            "公民": [],
            "企业": ["市场主体"],
            "志愿者": ["志愿服务队伍", "志愿服务者"],
            "专业社会工作者": ["社工"],
            "基层干部": ["基层党员干部"],
            "网格员": [],
        }
    },
    "关键领域": {
        "color": "#27AE60", "size": 22, "neo4j_label": "Field",
        "entities": {
            "民生保障": ["民生事业", "民生工作"],
            "教育": ["教育事业"],
            "医疗": ["医疗卫生", "卫生健康"],
            "社保": ["社会保障", "社会保障体系"],
            "住房": ["住房保障", "保障性住房"],
            "就业": ["就业工作"],
            "基层治理": ["基层社会治理"],
            "公共安全": ["公共安全体系"],
            "乡村振兴": ["乡村振兴战略"],
            "生态文明": ["生态文明建设"],
            "文化建设": ["文化事业"],
            "社区治理": ["城乡社区治理"],
            "网络治理": ["网络空间治理", "网络综合治理"],
            "食品安全": [],
            "养老服务": ["养老事业"],
            "扶贫开发": ["脱贫工作"],
            "收入分配": ["分配制度"],
        }
    },
    "重要理念": {
        "color": "#8E44AD", "size": 24, "neo4j_label": "Theory",
        "entities": {
            "以人民为中心": ["人民至上", "人民中心"],
            "共建共治共享": ["共建共治共享社会治理格局"],
            "全过程人民民主": [],
            "枫桥经验": ["新时代枫桥经验"],
            "精准治理": [],
            "数字治理": [],
            "智慧治理": [],
            "社会主义核心价值观": ["核心价值观"],
            "法治": ["法治化"],
            "德治": [],
            "自治": [],
            "党的领导": ["党中央的领导"],
            "系统治理": [],
            "源头治理": [],
            "综合治理": [],
            "依法治国": ["全面依法治国"],
            "以德治国": [],
            "群众路线": [],
            "人民主体地位": [],
            "公平正义": ["社会公平正义"],
            "三治融合": ["自治法治德治融合", "自治法治德治"],
            "党建引领": ["党建引领基层治理"],
        }
    },
    "具体举措": {
        "color": "#D68910", "size": 20, "neo4j_label": "Policy",
        "entities": {
            "脱贫攻坚": ["脱贫攻坚战", "扶贫攻坚"],
            "疫情防控": ["新冠疫情防控", "抗击疫情"],
            "扫黑除恶": ["扫黑除恶专项斗争"],
            "放管服改革": ["放管服"],
            "新型城镇化": [],
            "三社联动": [],
            "网格化管理": ["网格化"],
            "一站式服务": [],
            "诉源治理": [],
            "平安建设": ["平安中国建设"],
            "信访制度": ["信访制度改革"],
            "社会信用体系": ["信用体系建设"],
            "基层党建": ["党的基层组织建设"],
            "群防群治": [],
            "矛盾纠纷化解": ["矛盾化解", "纠纷化解"],
            "多元调解": ["多元化纠纷解决"],
            "12345热线": ["12345政务服务热线"],
            "数字政府": ["数字政府建设"],
            "政务服务": [],
            "智慧城市": ["智慧城市建设"],
        }
    },
    "目标成果": {
        "color": "#17A589", "size": 22, "neo4j_label": "Outcome",
        "entities": {
            "社会和谐稳定": ["社会稳定", "社会和谐"],
            "人民幸福": ["人民群众幸福"],
            "公平正义": [],
            "平安中国": [],
            "法治中国": [],
            "美丽中国": [],
            "人民安居乐业": ["安居乐业"],
            "中华民族伟大复兴": ["伟大复兴"],
            "社会主义和谐社会": ["和谐社会"],
            "幸福感": [],
            "获得感": [],
            "安全感": [],
        }
    },
}

# 关系动词（模式抽取）
RELATION_PATTERNS = [
    ("领导", r"(?:领导|统领|引领|主导|掌舵)"),
    ("指导", r"(?:指导|指引|引导|指明|要求)"),
    ("包含", r"(?:包括|包含|涵盖|涉及|囊括)"),
    ("推进", r"(?:推进|推动|促进|加快|加强|深化|推行)"),
    ("保障", r"(?:保障|保证|维护|捍卫|确保)"),
    ("实现", r"(?:实现|达到|完成|取得|达成|促成)"),
    ("服务", r"(?:服务|服务于|服务好)"),
    ("依靠", r"(?:依靠|依赖|借助|运用|发挥)"),
    ("协同", r"(?:协同|配合|联动|协调|统筹|整合)"),
    ("强化", r"(?:强化|增强|提升|提高|完善|健全)"),
    ("属于", r"(?:是|属于|纳入|列为)"),
    ("目标", r"(?:目标是|目的是|旨在|致力于|追求)"),
]

# 领域先验关系（高权威）
PRIOR_RELATIONS = [
    ("中国共产党", "领导", "社会治理"),
    ("中国共产党", "领导", "国家治理"),
    ("以人民为中心", "指导", "社会治理"),
    ("共建共治共享", "属于", "社会治理"),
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
    ("脱贫攻坚", "实现", "全面建成小康社会"),
    ("乡村振兴", "协同", "基层治理"),
    ("国家治理", "包含", "社会治理"),
    ("社会建设", "包含", "社会治理"),
    ("法治", "保障", "社会治理"),
    ("党的领导", "保障", "社会治理"),
    ("全过程人民民主", "保障", "人民主体地位"),
    ("三治融合", "推进", "基层治理"),
    ("平安建设", "目标", "社会和谐稳定"),
    ("中国式现代化", "包含", "国家治理"),
    ("网格化管理", "推进", "基层治理"),
    ("社会主义核心价值观", "指导", "社会建设"),
    ("党建引领", "推进", "基层治理"),
    ("诉源治理", "属于", "基层治理"),
    ("智慧城市", "属于", "数字治理"),
]

# 知识推理规则：[(关系A, 关系B) → 推出关系C]，用于传递闭包
# 例：A 包含 B，B 包含 C ⇒ A 包含 C
REASONING_RULES = [
    (("包含", "包含"), "包含"),
    (("属于", "属于"), "属于"),
    (("指导", "包含"), "指导"),  # 以人民为中心 指导 社会治理；社会治理 包含 民生 ⇒ 以人民为中心 指导 民生
    (("领导", "包含"), "领导"),
]


# ============================================================
# 模块 2：文本提取（TXT/PDF/EPUB）
# ============================================================

def extract_text_from_txt(path):
    for enc in ("utf-8", "gbk", "gb18030", "utf-16"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, LookupError):
            continue
    raise ValueError(f"无法解码文件 {path!r}")


def extract_text_from_pdf(path):
    try:
        import pdfplumber
    except ImportError:
        raise ImportError("处理 PDF 需要：pip install pdfplumber")
    pages = []
    with pdfplumber.open(path) as pdf:
        total = len(pdf.pages)
        for i, page in enumerate(pdf.pages):
            sys.stderr.write(f"\r  PDF 第 {i+1}/{total} 页...")
            t = page.extract_text()
            if t:
                pages.append(t)
    sys.stderr.write("\n")
    return "\n".join(pages)


def extract_text_from_epub(path):
    try:
        import ebooklib
        from ebooklib import epub
        from bs4 import BeautifulSoup
    except ImportError:
        raise ImportError("处理 EPUB 需要：pip install ebooklib beautifulsoup4")
    book = epub.read_epub(path)
    parts = []
    for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        soup = BeautifulSoup(item.get_content(), "html.parser")
        parts.append(soup.get_text())
    return "\n".join(parts)


def extract_text(path):
    ext = Path(path).suffix.lower()
    print(f"  [1/6] 提取文本（{ext}）...")
    if ext == ".pdf":
        return extract_text_from_pdf(path)
    if ext == ".epub":
        return extract_text_from_epub(path)
    return extract_text_from_txt(path)


# ============================================================
# 模块 3：章节检测 + 分句
# ============================================================

CHAPTER_PATTERNS = [
    r"^第[一二三四五六七八九十百零〇0-9]+[章节卷部篇](?:\s|[一-龥]).*",
    r"^[一二三四五六七八九十]{1,3}、\s*[一-龥].*",
    r"^\d+[\.、]\s*[一-龥]{2,}.*",
    r"^[（(][一二三四五六七八九十]{1,3}[)）]\s*[一-龥].*",
]


def clean_text(text):
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    # 去页码
    text = re.sub(r"^\s*\d{1,4}\s*$", "", text, flags=re.MULTILINE)
    return text


def parse_chapters(text):
    """
    将文本切分为章节列表：[{"title": "...", "content": "...", "start": idx}, ...]
    若未检测到章节，则将全文作为单一章节。
    """
    lines = text.split("\n")
    chapters = []
    cur_title = "正文"
    cur_lines = []
    char_pos = 0
    chapter_start = 0
    compiled = [re.compile(p) for p in CHAPTER_PATTERNS]

    for line in lines:
        stripped = line.strip()
        is_chapter = (
            stripped
            and len(stripped) <= 60
            and any(p.match(stripped) for p in compiled)
        )
        if is_chapter and cur_lines:
            chapters.append({
                "title": cur_title,
                "content": "\n".join(cur_lines),
                "start": chapter_start,
            })
            chapter_start = char_pos
            cur_title = stripped
            cur_lines = []
        elif is_chapter:
            cur_title = stripped
            chapter_start = char_pos
        else:
            cur_lines.append(line)
        char_pos += len(line) + 1

    if cur_lines or cur_title != "正文":
        chapters.append({
            "title": cur_title,
            "content": "\n".join(cur_lines),
            "start": chapter_start,
        })
    if not chapters:
        chapters = [{"title": "正文", "content": text, "start": 0}]
    return chapters


def split_sentences(text):
    text = re.sub(r"\s+", " ", text)
    sents = re.split(r"(?<=[。！？；])", text)
    return [s.strip() for s in sents if len(s.strip()) >= 8]


# ============================================================
# 模块 4：实体识别（含同义对齐 + 来源标注）
# ============================================================

def build_alias_index():
    """
    构建 {alias_or_canonical: (canonical_name, entity_type)} 字典，
    长度降序排列以便长词优先匹配。
    """
    alias_to_canonical = {}
    for etype, info in ENTITY_SCHEMA.items():
        for canonical, aliases in info["entities"].items():
            alias_to_canonical[canonical] = (canonical, etype)
            for a in aliases:
                alias_to_canonical[a] = (canonical, etype)
    return alias_to_canonical


def recognize_entities(chapters, alias_index):
    """
    返回:
      entities: { canonical: {
          "type": str, "count": int, "aliases_seen": set,
          "occurrences": [ {"chapter": str, "sentence": str}, ... ]
      }}
    """
    entities = defaultdict(lambda: {
        "type": None, "count": 0, "aliases_seen": set(), "occurrences": []
    })
    sorted_aliases = sorted(alias_index.keys(), key=len, reverse=True)

    for ch in chapters:
        sentences = split_sentences(ch["content"])
        for sent in sentences:
            for alias in sorted_aliases:
                if alias in sent:
                    canonical, etype = alias_index[alias]
                    e = entities[canonical]
                    e["type"] = etype
                    e["count"] += 1
                    e["aliases_seen"].add(alias)
                    if len(e["occurrences"]) < 8:
                        e["occurrences"].append({
                            "chapter": ch["title"],
                            "sentence": sent[:140],
                        })
    return dict(entities)


# ============================================================
# 模块 5：关系抽取（先验 + 同句共现 + 模式匹配）
# ============================================================

def extract_relations(chapters, alias_index, entities):
    """
    返回 [{"head", "relation", "tail", "weight", "evidence":[
        {"chapter": str, "sentence": str}, ...]}, ...]
    """
    rel_counter = Counter()
    rel_evidence = defaultdict(list)
    found_canonicals = set(entities.keys())

    # ---- 策略 A：领域先验关系（仅保留两端在书中出现的）
    for h, r, t in PRIOR_RELATIONS:
        if h in found_canonicals and t in found_canonicals:
            key = (h, r, t)
            rel_counter[key] += 8
            rel_evidence[key].append({"chapter": "（领域先验）", "sentence": "—"})

    # ---- 策略 B：同句共现 + 关系动词
    compiled_rels = [(name, re.compile(pat)) for name, pat in RELATION_PATTERNS]
    sorted_aliases = sorted(alias_index.keys(), key=len, reverse=True)

    for ch in chapters:
        for sent in split_sentences(ch["content"]):
            # 找出该句中出现的所有 canonical 实体
            in_sent = []
            seen_pos = []
            for alias in sorted_aliases:
                pos = sent.find(alias)
                if pos >= 0:
                    canonical = alias_index[alias][0]
                    # 避免同一 canonical 多次记录
                    if not any(c == canonical for c, _ in in_sent):
                        in_sent.append((canonical, pos))
                        seen_pos.append(pos)
            if len(in_sent) < 2:
                continue

            for i, (h, hp) in enumerate(in_sent):
                for (t, tp) in in_sent[i+1:]:
                    if h == t:
                        continue
                    for rel_name, pat in compiled_rels:
                        if pat.search(sent):
                            # 按出现顺序确定方向
                            if hp < tp:
                                key = (h, rel_name, t)
                            else:
                                key = (t, rel_name, h)
                            rel_counter[key] += 1
                            if len(rel_evidence[key]) < 3:
                                rel_evidence[key].append({
                                    "chapter": ch["title"],
                                    "sentence": sent[:140],
                                })
                            break  # 一句中一对实体只取一种最先匹配的关系

    relations = []
    for (h, r, t), weight in rel_counter.most_common():
        relations.append({
            "head": h, "relation": r, "tail": t,
            "weight": weight,
            "evidence": rel_evidence[(h, r, t)][:3],
        })
    return relations


# ============================================================
# 模块 6：知识推理（传递闭包）
# ============================================================

def infer_implicit_relations(relations, max_new=80):
    """
    应用规则 (rel_a, rel_b) → rel_c：
      若存在 A --rel_a--> B 和 B --rel_b--> C，则推出 A --rel_c--> C
    返回新增的 inferred relations 列表。
    """
    by_head = defaultdict(list)
    existing = set()
    for r in relations:
        by_head[r["head"]].append(r)
        existing.add((r["head"], r["relation"], r["tail"]))

    rule_map = {(a, b): c for (a, b), c in REASONING_RULES}
    inferred = []

    for r1 in relations:
        mid = r1["tail"]
        for r2 in by_head.get(mid, []):
            new_rel = rule_map.get((r1["relation"], r2["relation"]))
            if not new_rel:
                continue
            h, t = r1["head"], r2["tail"]
            if h == t:
                continue
            key = (h, new_rel, t)
            if key in existing:
                continue
            existing.add(key)
            inferred.append({
                "head": h, "relation": new_rel, "tail": t,
                "weight": min(r1["weight"], r2["weight"]),
                "inferred": True,
                "via": mid,
                "evidence": [{"chapter": "（推理）",
                              "sentence": f"经 {mid} 推导：{h} → {mid} → {t}"}],
            })
            if len(inferred) >= max_new:
                return inferred
    return inferred


# ============================================================
# 模块 7：标识性概念识别 + 讨论提纲生成
# ============================================================

def identify_marker_concepts(entities, relations, top_k=10):
    """
    综合 (词频 + 度中心度 + 类型权重) 计算每个实体的"标识性得分"，
    返回 Top-K 标识性概念列表。
    """
    type_weight = {
        "顶层概念": 1.4, "重要理念": 1.3, "核心主体": 1.1,
        "关键领域": 1.0, "具体举措": 0.9, "目标成果": 1.0,
    }
    degree = Counter()
    for r in relations:
        degree[r["head"]] += 1
        degree[r["tail"]] += 1

    scored = []
    for name, info in entities.items():
        score = (
            math.log(info["count"] + 1) * 2.0
            + math.log(degree[name] + 1) * 2.5
        ) * type_weight.get(info["type"], 1.0)
        scored.append((name, score, info))
    scored.sort(key=lambda x: -x[1])
    return scored[:top_k]


DISCUSSION_TEMPLATES = {
    "顶层概念": [
        "{e}的科学内涵是什么？它与其他相关概念（如{neighbors}）的逻辑关系是怎样的？",
        "结合原文，论述{e}在中国式现代化进程中的战略地位。",
        "{e}的提出经历了怎样的理论演进？体现了怎样的实践逻辑？",
    ],
    "核心主体": [
        "{e}在社会治理中扮演什么角色？发挥了哪些不可替代的作用？",
        "如何理解{e}与{neighbors}之间的协同关系？",
        "为什么说{e}的主体地位必须坚持和加强？",
    ],
    "关键领域": [
        "推进{e}建设需要把握哪些重点和难点？",
        "{e}与{neighbors}如何形成系统合力？",
        "请结合原文，分析{e}领域的政策演变与未来方向。",
    ],
    "重要理念": [
        "{e}的核心要义是什么？它如何引领社会治理实践？",
        "{e}与{neighbors}之间存在怎样的内在联系？",
        "如何在基层工作中践行{e}？请结合案例分析。",
    ],
    "具体举措": [
        "{e}的提出背景、主要内容和实施成效是什么？",
        "{e}对{neighbors}产生了哪些影响？体现了什么治理智慧？",
        "总结{e}的经验，对推进国家治理现代化有何启示？",
    ],
    "目标成果": [
        "实现{e}的关键路径有哪些？",
        "{e}与{neighbors}之间存在何种逻辑关联？",
        "如何衡量{e}的实现程度？请提出可操作的评价框架。",
    ],
}


def generate_discussion_outline(marker_concepts, relations):
    """
    为每个标识性概念生成讨论提纲（问题列表）。
    """
    # 建立邻接表，找出每个概念的关联实体
    adj = defaultdict(set)
    for r in relations:
        adj[r["head"]].add(r["tail"])
        adj[r["tail"]].add(r["head"])

    outline = []
    for name, score, info in marker_concepts:
        etype = info["type"]
        templates = DISCUSSION_TEMPLATES.get(etype, DISCUSSION_TEMPLATES["顶层概念"])
        neighbors = list(adj.get(name, []))[:3]
        neighbors_str = "、".join(neighbors) if neighbors else "相关要素"
        questions = [t.format(e=name, neighbors=neighbors_str) for t in templates]
        outline.append({
            "concept": name,
            "type": etype,
            "score": round(score, 2),
            "frequency": info["count"],
            "neighbors": neighbors,
            "questions": questions,
            "evidence": info["occurrences"][:3],
        })
    return outline


# ============================================================
# 模块 8：多格式输出
# ============================================================

def build_graph_data(entities, relations, marker_set):
    """
    转换为可序列化的 nodes/edges 结构（用于 HTML 与 JSON）。
    """
    name_to_id = {}
    nodes = []
    for name, info in sorted(entities.items(), key=lambda x: -x[1]["count"]):
        etype = info["type"]
        schema_info = ENTITY_SCHEMA[etype]
        nid = len(nodes)
        name_to_id[name] = nid
        nodes.append({
            "id": nid,
            "label": name,
            "type": etype,
            "color": schema_info["color"],
            "size": schema_info["size"] + math.log(info["count"] + 1) * 3,
            "count": info["count"],
            "is_marker": name in marker_set,
            "aliases": sorted(info["aliases_seen"]),
            "occurrences": info["occurrences"],
        })

    edges = []
    seen = set()
    for r in relations:
        if r["head"] not in name_to_id or r["tail"] not in name_to_id:
            continue
        key = (name_to_id[r["head"]], r["relation"], name_to_id[r["tail"]])
        if key in seen:
            continue
        seen.add(key)
        edges.append({
            "source": name_to_id[r["head"]],
            "target": name_to_id[r["tail"]],
            "relation": r["relation"],
            "weight": r["weight"],
            "inferred": r.get("inferred", False),
            "evidence": r.get("evidence", []),
        })
    return {"nodes": nodes, "edges": edges}


def export_json(graph, outline, source_info, path):
    payload = {
        "source": source_info,
        "generated_at": datetime.now().isoformat(),
        "graph": graph,
        "discussion_outline": outline,
        "schema": {
            etype: {k: v for k, v in info.items() if k != "entities"}
            for etype, info in ENTITY_SCHEMA.items()
        },
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def export_cypher(graph, source_info, path):
    """生成 Neo4j Cypher 导入脚本"""
    lines = [
        "// ========================================",
        "// 社会治理知识图谱 Neo4j 导入脚本",
        f"// 来源: {source_info.get('source_name', 'unknown')}",
        f"// 生成时间: {datetime.now().isoformat()}",
        "// ========================================",
        "",
        "// 清空旧数据（首次导入可注释掉）",
        "// MATCH (n) DETACH DELETE n;",
        "",
        "// 创建来源节点",
    ]
    src_id = source_info.get("source_name", "Source").replace("'", "\\'")
    lines.append(f"MERGE (src:Source {{name: '{src_id}'}});")
    lines.append("")
    lines.append("// ---- 实体节点 ----")
    for n in graph["nodes"]:
        label = ENTITY_SCHEMA[n["type"]]["neo4j_label"]
        name = n["label"].replace("'", "\\'")
        aliases = "[" + ", ".join(f"'{a}'" for a in n["aliases"]) + "]"
        lines.append(
            f"MERGE (n:{label} {{name: '{name}'}}) "
            f"SET n.count = {n['count']}, n.aliases = {aliases}, "
            f"n.is_marker = {str(n['is_marker']).lower()};"
        )
    lines.append("")
    lines.append("// ---- 节点→来源 ----")
    for n in graph["nodes"]:
        name = n["label"].replace("'", "\\'")
        lines.append(
            f"MATCH (n {{name: '{name}'}}), (s:Source {{name: '{src_id}'}}) "
            f"MERGE (n)-[:FROM_SOURCE]->(s);"
        )
    lines.append("")
    lines.append("// ---- 关系边 ----")
    rel_map = {
        "包含": "INCLUDES", "属于": "BELONGS_TO", "指导": "GUIDES",
        "领导": "LEADS", "推进": "PROMOTES", "保障": "GUARANTEES",
        "实现": "ACHIEVES", "服务": "SERVES", "依靠": "RELIES_ON",
        "协同": "COORDINATES_WITH", "强化": "STRENGTHENS", "目标": "AIMS_AT",
    }
    for e in graph["edges"]:
        src = graph["nodes"][e["source"]]["label"].replace("'", "\\'")
        tgt = graph["nodes"][e["target"]]["label"].replace("'", "\\'")
        rel = rel_map.get(e["relation"], "RELATED_TO")
        inferred = "true" if e["inferred"] else "false"
        lines.append(
            f"MATCH (h {{name: '{src}'}}), (t {{name: '{tgt}'}}) "
            f"MERGE (h)-[r:{rel}]->(t) "
            f"SET r.weight = {e['weight']}, r.inferred = {inferred};"
        )
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def export_markdown(graph, outline, source_info, path):
    """生成 Markdown 学习报告"""
    md = []
    md.append(f"# 社会治理知识图谱 · 学习报告\n")
    md.append(f"**来源**：{source_info.get('source_name', 'unknown')}  ")
    md.append(f"**生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M')}  ")
    md.append(f"**节点数**：{len(graph['nodes'])} 个  ")
    md.append(f"**关系数**：{len(graph['edges'])} 条  \n")

    md.append("## 一、标识性概念（Top 10）\n")
    md.append("这些概念是论述中频次高、关联广的核心节点，建议作为学生学习与讨论的切入点。\n")
    md.append("| 排名 | 概念 | 类型 | 频次 | 综合得分 |")
    md.append("|------|------|------|------|----------|")
    for i, item in enumerate(outline, 1):
        md.append(f"| {i} | **{item['concept']}** | {item['type']} | "
                  f"{item['frequency']} | {item['score']} |")
    md.append("")

    md.append("## 二、讨论提纲\n")
    for i, item in enumerate(outline, 1):
        md.append(f"### {i}. {item['concept']}（{item['type']}）\n")
        if item['neighbors']:
            md.append(f"**关联概念**：{ '、'.join(item['neighbors']) }\n")
        md.append("**讨论问题**：")
        for j, q in enumerate(item["questions"], 1):
            md.append(f"  {j}. {q}")
        md.append("")
        if item["evidence"]:
            md.append("**原文摘录**：")
            for ev in item["evidence"]:
                md.append(f"  > [{ev['chapter']}] 「…{ev['sentence']}…」")
            md.append("")

    md.append("## 三、按类型分布的实体清单\n")
    by_type = defaultdict(list)
    for n in graph["nodes"]:
        by_type[n["type"]].append(n)
    for etype, nodes in by_type.items():
        md.append(f"### {etype}（{len(nodes)}）\n")
        for n in sorted(nodes, key=lambda x: -x["count"]):
            aliases = (" / " + " / ".join(n["aliases"])) if len(n["aliases"]) > 1 else ""
            md.append(f"- **{n['label']}**{aliases} — {n['count']} 次")
        md.append("")

    md.append("## 四、核心关系（按权重 Top 30）\n")
    md.append("| 头实体 | 关系 | 尾实体 | 权重 | 类型 |")
    md.append("|--------|------|--------|------|------|")
    sorted_edges = sorted(graph["edges"], key=lambda e: -e["weight"])[:30]
    for e in sorted_edges:
        src = graph["nodes"][e["source"]]["label"]
        tgt = graph["nodes"][e["target"]]["label"]
        kind = "推理" if e["inferred"] else "原文"
        md.append(f"| {src} | {e['relation']} | {tgt} | {e['weight']} | {kind} |")

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(md))


def export_html(graph, outline, source_info, path):
    """生成交互式 HTML 知识图谱"""
    html_content = HTML_TEMPLATE.format(
        source_name=html_module.escape(source_info.get("source_name", "")),
        node_count=len(graph["nodes"]),
        edge_count=len(graph["edges"]),
        marker_count=sum(1 for n in graph["nodes"] if n["is_marker"]),
        inferred_count=sum(1 for e in graph["edges"] if e["inferred"]),
        gen_time=datetime.now().strftime("%Y-%m-%d %H:%M"),
        graph_json=json.dumps(graph, ensure_ascii=False),
        outline_json=json.dumps(outline, ensure_ascii=False),
        type_labels=json.dumps(
            {k: k for k in ENTITY_SCHEMA.keys()},
            ensure_ascii=False
        ),
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(html_content)


# ============================================================
# 模块 9：HTML 模板（含标识性概念高亮 + 讨论提纲面板）
# ============================================================

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>社会治理知识图谱 — {source_name}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@400;600;700&family=Noto+Sans+SC:wght@300;400;500;700&display=swap" rel="stylesheet">
<script src="https://d3js.org/d3.v7.min.js"></script>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:'Noto Sans SC',sans-serif;background:#0f172a;color:#e2e8f0;height:100vh;overflow:hidden}}
header{{background:linear-gradient(135deg,#1e3a5f 0%,#1a1a2e 100%);
  padding:14px 28px;display:flex;align-items:center;justify-content:space-between;
  border-bottom:1px solid #334155}}
.logo{{font-family:'Noto Serif SC',serif;font-size:1.25rem;font-weight:700;color:#60a5fa}}
.tabs{{display:flex;gap:4px}}
.tab{{padding:6px 16px;border-radius:6px;cursor:pointer;font-size:.85rem;
  background:transparent;border:1px solid #334155;color:#94a3b8;transition:all .15s}}
.tab.active{{background:#1e3a5f;color:#60a5fa;border-color:#3b82f6}}
.tab:hover{{background:#1e293b}}
.meta{{font-size:.72rem;color:#94a3b8;text-align:right;line-height:1.6}}

.layout{{display:grid;grid-template-columns:260px 1fr 320px;height:calc(100vh - 60px);overflow:hidden}}
.panel{{overflow-y:auto;padding:14px}}
.panel-left{{background:#1e293b;border-right:1px solid #334155}}
.panel-right{{background:#1e293b;border-left:1px solid #334155}}

.section-title{{font-size:.7rem;text-transform:uppercase;letter-spacing:.1em;color:#64748b;
  margin:14px 0 8px;padding-bottom:6px;border-bottom:1px solid #334155}}
.section-title:first-child{{margin-top:0}}

.stat-row{{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px}}
.stat-card{{background:#0f172a;border-radius:6px;padding:8px 10px;border:1px solid #1e3a5f}}
.stat-num{{font-size:1.3rem;font-weight:700;color:#60a5fa;line-height:1}}
.stat-label{{font-size:.65rem;color:#94a3b8;margin-top:2px}}

.legend-item{{display:flex;align-items:center;gap:8px;padding:6px 8px;
  border-radius:5px;cursor:pointer;font-size:.78rem}}
.legend-item:hover{{background:#334155}}
.legend-dot{{width:11px;height:11px;border-radius:50%;flex-shrink:0}}
.legend-count{{margin-left:auto;font-size:.68rem;color:#64748b;
  background:#0f172a;padding:1px 6px;border-radius:8px}}

.freq-item{{display:flex;align-items:center;gap:6px;padding:4px 0;font-size:.76rem;
  cursor:pointer;border-bottom:1px solid #1e293b}}
.freq-item:hover{{color:#60a5fa}}
.freq-rank{{width:14px;text-align:right;color:#64748b;font-size:.66rem}}
.freq-marker{{color:#fbbf24;font-size:.7rem}}
.freq-name{{flex:1}}
.freq-val{{font-size:.65rem;color:#64748b}}

.canvas-wrap{{position:relative;overflow:hidden;
  background:radial-gradient(ellipse at 50% 50%,#0d2137 0%,#0f172a 100%)}}
#graph-svg{{width:100%;height:100%}}
.toolbar{{position:absolute;top:12px;left:50%;transform:translateX(-50%);
  display:flex;gap:6px;z-index:10}}
.btn{{background:#1e293b;border:1px solid #334155;color:#cbd5e1;
  padding:5px 12px;border-radius:18px;font-size:.74rem;cursor:pointer;
  font-family:inherit;transition:all .15s}}
.btn:hover{{background:#334155}}
.search-input{{position:absolute;top:12px;right:14px;z-index:10;
  background:#1e293b;border:1px solid #334155;color:#e2e8f0;
  padding:5px 12px;border-radius:18px;font-size:.76rem;width:160px;
  font-family:inherit;outline:none}}
.search-input:focus{{border-color:#60a5fa}}
.node-label{{font-size:11px;fill:#e2e8f0;pointer-events:none;
  text-shadow:0 1px 3px rgba(0,0,0,.9)}}
.node-marker-ring{{fill:none;stroke:#fbbf24;stroke-width:2;stroke-dasharray:3,2}}
.link{{stroke-opacity:.5}}
.link-inferred{{stroke-dasharray:4,3}}
.link-label{{font-size:9px;fill:#94a3b8;pointer-events:none}}
.node{{cursor:pointer}}
.node:hover circle{{filter:brightness(1.4)}}

.detail-empty{{color:#475569;font-size:.85rem;text-align:center;margin-top:30px;line-height:1.8}}
.detail-title{{font-family:'Noto Serif SC',serif;font-size:1.15rem;font-weight:600;
  color:#f1f5f9;margin-bottom:4px;display:flex;align-items:center;gap:6px}}
.marker-badge{{font-size:.6rem;background:#fbbf24;color:#1a1a2e;padding:2px 6px;
  border-radius:8px;font-weight:600}}
.detail-type{{display:inline-block;font-size:.68rem;padding:2px 8px;
  border-radius:8px;margin-bottom:12px;color:#fff}}
.detail-section{{margin-bottom:14px}}
.detail-section-title{{font-size:.66rem;text-transform:uppercase;letter-spacing:.08em;
  color:#64748b;margin-bottom:6px;padding-bottom:3px;border-bottom:1px solid #334155}}
.evidence-item{{background:#0f172a;border-radius:5px;padding:8px 10px;
  font-size:.74rem;line-height:1.65;color:#94a3b8;margin-bottom:5px;
  border-left:2px solid #3b82f6}}
.evidence-chap{{color:#60a5fa;font-size:.65rem;margin-bottom:3px;font-weight:500}}
.rel-tag{{display:inline-block;background:#1e3a5f;color:#93c5fd;
  font-size:.66rem;padding:2px 7px;border-radius:4px;margin-left:auto}}
.rel-tag.inferred{{background:#3d2c1a;color:#fbbf24}}
.related-node{{display:flex;align-items:center;gap:6px;padding:5px 0;
  border-bottom:1px solid #0f172a;cursor:pointer;font-size:.78rem}}
.related-node:hover{{color:#60a5fa}}

.outline-view{{display:none;padding:24px 32px;overflow-y:auto;
  background:#0f172a;height:100%}}
.outline-view.active{{display:block}}
.outline-intro{{color:#94a3b8;font-size:.9rem;line-height:1.7;
  margin-bottom:20px;padding:14px 18px;background:#1e293b;border-radius:8px;
  border-left:3px solid #60a5fa}}
.outline-card{{background:#1e293b;border-radius:8px;padding:18px 22px;
  margin-bottom:14px;border:1px solid #334155}}
.outline-head{{display:flex;align-items:baseline;gap:10px;margin-bottom:10px;flex-wrap:wrap}}
.outline-rank{{background:#fbbf24;color:#1a1a2e;font-weight:700;
  width:24px;height:24px;border-radius:50%;display:flex;align-items:center;
  justify-content:center;font-size:.8rem;flex-shrink:0}}
.outline-name{{font-family:'Noto Serif SC',serif;font-size:1.15rem;
  color:#f1f5f9;font-weight:600}}
.outline-type{{font-size:.72rem;padding:2px 8px;border-radius:10px;
  background:#334155;color:#cbd5e1}}
.outline-meta{{font-size:.72rem;color:#64748b;margin-left:auto}}
.outline-neighbors{{font-size:.78rem;color:#94a3b8;margin-bottom:10px}}
.outline-neighbors strong{{color:#cbd5e1}}
.outline-questions{{padding-left:8px}}
.outline-q{{padding:6px 0 6px 18px;font-size:.85rem;line-height:1.7;
  color:#cbd5e1;position:relative}}
.outline-q:before{{content:"?";position:absolute;left:0;color:#60a5fa;font-weight:700}}
.outline-evidence{{margin-top:8px;padding-top:8px;border-top:1px dashed #334155}}
.outline-evidence-item{{font-size:.72rem;color:#64748b;line-height:1.6;margin-bottom:3px}}
.outline-evidence-item span{{color:#60a5fa}}

::-webkit-scrollbar{{width:4px}}
::-webkit-scrollbar-track{{background:#0f172a}}
::-webkit-scrollbar-thumb{{background:#334155;border-radius:2px}}
</style>
</head>
<body>
<header>
  <div class="logo">社会治理知识图谱</div>
  <div class="tabs">
    <button class="tab active" onclick="switchView('graph')">图谱可视化</button>
    <button class="tab" onclick="switchView('outline')">讨论提纲</button>
  </div>
  <div class="meta">
    {source_name}<br>
    {node_count} 节点 · {edge_count} 关系 · {marker_count} 标识性概念 · {inferred_count} 推理边
  </div>
</header>

<div class="layout" id="graph-view">
  <aside class="panel panel-left">
    <div class="section-title">图谱统计</div>
    <div class="stat-row">
      <div class="stat-card"><div class="stat-num">{node_count}</div><div class="stat-label">实体</div></div>
      <div class="stat-card"><div class="stat-num">{edge_count}</div><div class="stat-label">关系</div></div>
      <div class="stat-card"><div class="stat-num">{marker_count}</div><div class="stat-label">标识概念</div></div>
      <div class="stat-card"><div class="stat-num">{inferred_count}</div><div class="stat-label">推理边</div></div>
    </div>
    <div class="section-title">实体类型筛选</div>
    <div id="legend"></div>
    <div class="section-title">高频实体 TOP 20</div>
    <div id="freq-list"></div>
  </aside>

  <main class="canvas-wrap">
    <div class="toolbar">
      <button class="btn" onclick="resetZoom()">重置视图</button>
      <button class="btn" onclick="toggleLabels()">切换标签</button>
      <button class="btn" onclick="toggleInferred()">隐藏推理边</button>
      <button class="btn" onclick="toggleMarkersOnly()">仅看标识概念</button>
      <button class="btn" onclick="downloadSVG()">导出 SVG</button>
    </div>
    <input class="search-input" id="search" placeholder="搜索节点…"
           oninput="searchNode(this.value)">
    <svg id="graph-svg"></svg>
  </main>

  <aside class="panel panel-right">
    <div id="detail">
      <div class="detail-empty">
        点击图谱中的节点<br>查看详情、原文出处与关联
        <br><br>
        <span style="color:#fbbf24">★</span> 标记为"标识性概念"
      </div>
    </div>
  </aside>
</div>

<div class="outline-view" id="outline-view">
  <div class="outline-intro">
    <strong style="color:#f1f5f9">讨论提纲</strong><br>
    本提纲围绕图谱中识别出的 <strong style="color:#fbbf24">标识性概念</strong>
    （综合词频与关联度计算）自动生成，每个概念附 3 个层次递进的讨论问题。
    建议学生结合原文出处，准备课堂研讨或作业。
  </div>
  <div id="outline-list"></div>
</div>

<script>
const GRAPH = {graph_json};
const OUTLINE = {outline_json};
const typeLabels = {type_labels};

// ===== 视图切换 =====
function switchView(view) {{
  document.getElementById("graph-view").style.display = view === "graph" ? "grid" : "none";
  document.getElementById("outline-view").classList.toggle("active", view === "outline");
  document.querySelectorAll(".tab").forEach((t, i) => {{
    t.classList.toggle("active", (i === 0 && view === "graph") || (i === 1 && view === "outline"));
  }});
}}

// ===== D3 图谱 =====
const svg = d3.select("#graph-svg");
const container = svg.append("g");
const W = () => svg.node().clientWidth || 900;
const H = () => svg.node().clientHeight || 600;

svg.append("defs").selectAll("marker")
  .data(["arrow", "arrow-inferred"])
  .join("marker")
    .attr("id", d => d)
    .attr("viewBox", "0 -5 10 10")
    .attr("refX", 22).attr("refY", 0)
    .attr("markerWidth", 6).attr("markerHeight", 6)
    .attr("orient", "auto")
  .append("path")
    .attr("d", "M0,-5L10,0L0,5")
    .attr("fill", d => d === "arrow-inferred" ? "#fbbf24" : "#475569");

const sim = d3.forceSimulation(GRAPH.nodes)
  .force("link", d3.forceLink(GRAPH.edges).id(d => d.id)
    .distance(d => 80 + 60 / (d.weight || 1)).strength(0.4))
  .force("charge", d3.forceManyBody().strength(-350))
  .force("center", d3.forceCenter(W()/2, H()/2))
  .force("collide", d3.forceCollide(d => d.size/2 + 12));

const link = container.append("g").selectAll("line")
  .data(GRAPH.edges).join("line")
    .attr("class", d => "link" + (d.inferred ? " link-inferred" : ""))
    .attr("stroke", d => d.inferred ? "#92711a" : "#334155")
    .attr("stroke-width", d => Math.min(Math.sqrt(d.weight)*1.2, 4))
    .attr("marker-end", d => "url(#" + (d.inferred ? "arrow-inferred" : "arrow") + ")");

const linkLabel = container.append("g").selectAll("text")
  .data(GRAPH.edges).join("text")
    .attr("class", "link-label")
    .text(d => d.relation);

const node = container.append("g").selectAll("g")
  .data(GRAPH.nodes).join("g")
    .attr("class", "node")
    .call(d3.drag().on("start", ds).on("drag", dd).on("end", de))
    .on("click", (e, d) => showDetail(d));

// 标识性概念外圈
node.filter(d => d.is_marker).append("circle")
  .attr("class", "node-marker-ring")
  .attr("r", d => d.size/2 + 4);

node.append("circle")
  .attr("r", d => d.size/2)
  .attr("fill", d => d.color)
  .attr("fill-opacity", 0.88)
  .attr("stroke", d => d.color)
  .attr("stroke-width", 1.5);

node.append("text")
  .attr("class", "node-label")
  .attr("dy", d => d.size/2 + 12)
  .attr("text-anchor", "middle")
  .text(d => (d.is_marker ? "★ " : "") + d.label);

const zoom = d3.zoom().scaleExtent([0.2, 4])
  .on("zoom", e => container.attr("transform", e.transform));
svg.call(zoom);

sim.on("tick", () => {{
  link.attr("x1", d=>d.source.x).attr("y1", d=>d.source.y)
      .attr("x2", d=>d.target.x).attr("y2", d=>d.target.y);
  linkLabel.attr("x", d=>(d.source.x+d.target.x)/2)
           .attr("y", d=>(d.source.y+d.target.y)/2);
  node.attr("transform", d => `translate(${{d.x}},${{d.y}})`);
}});

function ds(e,d){{sim.alphaTarget(0.3).restart();d.fx=d.x;d.fy=d.y;}}
function dd(e,d){{d.fx=e.x;d.fy=e.y;}}
function de(e,d){{sim.alphaTarget(0);d.fx=null;d.fy=null;}}

// ===== 工具栏 =====
function resetZoom() {{
  svg.transition().duration(500).call(zoom.transform,
    d3.zoomIdentity.translate(W()/2, H()/2).scale(0.7));
}}
let labelsOn = true;
function toggleLabels(){{labelsOn=!labelsOn;d3.selectAll(".node-label").style("display",labelsOn?null:"none");}}
let inferredOn = true;
function toggleInferred() {{
  inferredOn = !inferredOn;
  d3.selectAll(".link-inferred").style("display", inferredOn ? null : "none");
}}
let markersOnly = false;
function toggleMarkersOnly() {{
  markersOnly = !markersOnly;
  node.style("opacity", n => markersOnly && !n.is_marker ? 0.15 : 1);
  link.style("opacity", e => {{
    if (!markersOnly) return null;
    const s = typeof e.source === "object" ? e.source : GRAPH.nodes[e.source];
    const t = typeof e.target === "object" ? e.target : GRAPH.nodes[e.target];
    return (s.is_marker && t.is_marker) ? 0.5 : 0.05;
  }});
}}
function downloadSVG() {{
  const src = '<?xml version="1.0"?>\n' + new XMLSerializer().serializeToString(svg.node());
  const url = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(src);
  const a = document.createElement("a"); a.href = url; a.download = "knowledge_graph.svg"; a.click();
}}
function searchNode(q){{
  if(!q){{node.style("opacity",1);return;}}
  node.style("opacity", d => d.label.includes(q) ? 1 : 0.15);
  const f = GRAPH.nodes.find(d => d.label === q);
  if (f) showDetail(f);
}}

// ===== 详情面板 =====
function showDetail(d) {{
  const rels = GRAPH.edges.filter(e =>
    (e.source.id ?? e.source) === d.id || (e.target.id ?? e.target) === d.id);
  const related = rels.map(e => {{
    const otherId = (e.source.id ?? e.source) === d.id ? (e.target.id ?? e.target) : (e.source.id ?? e.source);
    return {{node: GRAPH.nodes[otherId], rel: e.relation, inferred: e.inferred}};
  }});
  const evHtml = (d.occurrences || []).map(o =>
    `<div class="evidence-item">
       <div class="evidence-chap">${{esc(o.chapter)}}</div>
       …${{esc(o.sentence)}}…
     </div>`).join("") || '<div style="color:#475569;font-size:.78rem">暂无例句</div>';
  const aliasHtml = d.aliases && d.aliases.length > 1
    ? `<div class="detail-section"><div class="detail-section-title">同义/别称</div>
        <div style="color:#94a3b8;font-size:.78rem">${{d.aliases.map(esc).join(" · ")}}</div></div>` : "";
  const relHtml = related.map(r =>
    `<div class="related-node" onclick="showDetail(GRAPH.nodes[${{r.node.id}}])">
       <span class="legend-dot" style="background:${{r.node.color}}"></span>
       <span>${{esc(r.node.label)}}</span>
       <span class="rel-tag${{r.inferred ? ' inferred' : ''}}">${{r.rel}}${{r.inferred?' · 推理':''}}</span>
     </div>`).join("") || '<div style="color:#475569;font-size:.78rem">暂无关联</div>';

  document.getElementById("detail").innerHTML = `
    <div class="detail-title">
      ${{esc(d.label)}}${{d.is_marker ? '<span class="marker-badge">标识</span>' : ''}}
    </div>
    <span class="detail-type" style="background:${{d.color}}">${{typeLabels[d.type] || d.type}}</span>
    <div class="detail-section">
      <div class="detail-section-title">出现频次</div>
      <div style="font-size:1.3rem;color:#60a5fa;font-weight:600">${{d.count}} 次</div>
    </div>
    ${{aliasHtml}}
    <div class="detail-section">
      <div class="detail-section-title">原文出处与例句</div>
      ${{evHtml}}
    </div>
    <div class="detail-section">
      <div class="detail-section-title">关联实体（${{related.length}} 条）</div>
      ${{relHtml}}
    </div>`;
  node.style("opacity", n => n.id === d.id || related.some(r => r.node.id === n.id) ? 1 : 0.2);
  link.style("opacity", e =>
    (e.source.id ?? e.source) === d.id || (e.target.id ?? e.target) === d.id ? 1 : 0.1);
}}
function esc(s){{return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}}

// ===== 图例 =====
const legend = document.getElementById("legend");
const typeGroups = {{}};
GRAPH.nodes.forEach(n => {{ (typeGroups[n.type] = typeGroups[n.type] || []).push(n); }});
Object.keys(typeLabels).forEach(type => {{
  const nodes = typeGroups[type] || [];
  if (!nodes.length) return;
  const color = nodes[0].color;
  const item = document.createElement("div");
  item.className = "legend-item";
  item.innerHTML = `<span class="legend-dot" style="background:${{color}}"></span>
    ${{typeLabels[type]}}<span class="legend-count">${{nodes.length}}</span>`;
  item.onclick = () => {{
    node.style("opacity", n => n.type === type ? 1 : 0.2);
  }};
  legend.appendChild(item);
}});

// ===== 高频榜 =====
const freqList = document.getElementById("freq-list");
const top = [...GRAPH.nodes].sort((a,b)=>b.count-a.count).slice(0,20);
top.forEach((n,i) => {{
  const el = document.createElement("div");
  el.className = "freq-item";
  el.innerHTML = `<span class="freq-rank">${{i+1}}</span>
    ${{n.is_marker?'<span class="freq-marker">★</span>':''}}
    <span class="freq-name">${{esc(n.label)}}</span>
    <span class="freq-val">${{n.count}}</span>`;
  el.onclick = () => showDetail(n);
  freqList.appendChild(el);
}});

// ===== 讨论提纲 =====
const outlineList = document.getElementById("outline-list");
OUTLINE.forEach((item, i) => {{
  const evHtml = item.evidence.map(ev =>
    `<div class="outline-evidence-item"><span>[${{esc(ev.chapter)}}]</span> 「…${{esc(ev.sentence)}}…」</div>`
  ).join("");
  const qHtml = item.questions.map(q => `<div class="outline-q">${{esc(q)}}</div>`).join("");
  const neighHtml = item.neighbors.length
    ? `<div class="outline-neighbors"><strong>关联概念：</strong>${{item.neighbors.map(esc).join("、")}}</div>`
    : "";
  const card = document.createElement("div");
  card.className = "outline-card";
  card.innerHTML = `
    <div class="outline-head">
      <div class="outline-rank">${{i+1}}</div>
      <div class="outline-name">${{esc(item.concept)}}</div>
      <div class="outline-type">${{esc(item.type)}}</div>
      <div class="outline-meta">频次 ${{item.frequency}} · 得分 ${{item.score}}</div>
    </div>
    ${{neighHtml}}
    <div class="outline-questions">${{qHtml}}</div>
    ${{evHtml ? '<div class="outline-evidence">'+evHtml+'</div>' : ''}}`;
  outlineList.appendChild(card);
}});

resetZoom();
</script>
</body>
</html>"""


# ============================================================
# 模块 10：单本书处理流程
# ============================================================

def process_book(input_path, output_dir):
    source_name = Path(input_path).name
    print(f"\n  社会治理知识图谱提取器 v2.0")
    print(f"  {'─' * 48}")
    print(f"  输入：{input_path}")
    print(f"  输出目录：{output_dir}")
    print()

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # Step 1: 文本提取
    raw = extract_text(input_path)
    text = clean_text(raw)
    print(f"          → {len(text):,} 字符")

    # Step 2: 章节切分
    print("  [2/6] 章节切分...")
    chapters = parse_chapters(text)
    print(f"          → {len(chapters)} 个章节")

    # Step 3: 实体识别（含同义对齐）
    print("  [3/6] 实体识别（含同义对齐）...")
    alias_index = build_alias_index()
    entities = recognize_entities(chapters, alias_index)
    print(f"          → {len(entities)} 个标准实体，"
          f"共 {sum(e['count'] for e in entities.values())} 次出现")

    # Step 4: 关系抽取
    print("  [4/6] 关系抽取（先验+同句共现+模式）...")
    relations = extract_relations(chapters, alias_index, entities)
    print(f"          → {len(relations)} 条原文关系")

    # Step 5: 知识推理
    print("  [5/6] 知识推理（传递闭包）...")
    inferred = infer_implicit_relations(relations)
    print(f"          → 推出 {len(inferred)} 条隐含关系")
    all_relations = relations + inferred

    # Step 6: 标识性概念 + 讨论提纲 + 多格式导出
    print("  [6/6] 识别标识性概念，生成讨论提纲与多格式输出...")
    markers = identify_marker_concepts(entities, all_relations, top_k=10)
    marker_set = {m[0] for m in markers}
    outline = generate_discussion_outline(markers, all_relations)

    graph = build_graph_data(entities, all_relations, marker_set)
    source_info = {
        "source_name": source_name,
        "input_path": str(Path(input_path).resolve()),
        "chapter_count": len(chapters),
    }

    stem = Path(input_path).stem
    html_path = Path(output_dir) / f"{stem}.html"
    json_path = Path(output_dir) / f"{stem}.json"
    cypher_path = Path(output_dir) / f"{stem}.cypher"
    md_path = Path(output_dir) / f"{stem}_报告.md"

    export_html(graph, outline, source_info, str(html_path))
    export_json(graph, outline, source_info, str(json_path))
    export_cypher(graph, source_info, str(cypher_path))
    export_markdown(graph, outline, source_info, str(md_path))

    print()
    print(f"  ✓ 完成。生成文件：")
    print(f"    {html_path}     — 交互式 HTML 可视化")
    print(f"    {json_path}     — 结构化 JSON 数据（含图谱+讨论提纲）")
    print(f"    {cypher_path}   — Neo4j Cypher 导入脚本")
    print(f"    {md_path}        — Markdown 学习报告（含讨论提纲）")
    print()
    print(f"  标识性概念 Top 10：")
    for i, (name, score, info) in enumerate(markers, 1):
        print(f"    {i:2d}. {name:<14s} ({info['type']}) "
              f"频次 {info['count']:>3d}  得分 {score:.2f}")
    print()


# ============================================================
# 模块 11：多书合并
# ============================================================

def merge_graphs(json_paths, output_dir):
    """
    合并多本书的 JSON 输出，生成一张总图谱。
    - 同名实体的 count、occurrences 累加
    - 同向同关系的 weight 累加，evidence 累积
    """
    print(f"\n  社会治理知识图谱 · 多书合并")
    print(f"  {'─'*48}")
    for p in json_paths:
        print(f"  输入：{p}")
    print()
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    merged_entities = {}
    merged_rel = defaultdict(lambda: {"weight": 0, "evidence": [], "inferred_count": 0})
    sources = []

    for p in json_paths:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        sources.append(data.get("source", {}).get("source_name", Path(p).stem))
        g = data["graph"]
        id_to_label = {n["id"]: n["label"] for n in g["nodes"]}

        for n in g["nodes"]:
            label = n["label"]
            if label not in merged_entities:
                merged_entities[label] = {
                    "type": n["type"],
                    "count": 0,
                    "aliases_seen": set(),
                    "occurrences": [],
                }
            e = merged_entities[label]
            e["count"] += n["count"]
            e["aliases_seen"].update(n.get("aliases", []))
            for o in n.get("occurrences", []):
                e["occurrences"].append({
                    "chapter": f"{sources[-1]} · {o['chapter']}",
                    "sentence": o["sentence"],
                })

        for ed in g["edges"]:
            h = id_to_label[ed["source"]]
            t = id_to_label[ed["target"]]
            key = (h, ed["relation"], t)
            merged_rel[key]["weight"] += ed["weight"]
            for ev in ed.get("evidence", [])[:2]:
                merged_rel[key]["evidence"].append({
                    "chapter": f"{sources[-1]} · {ev.get('chapter','')}",
                    "sentence": ev.get("sentence", ""),
                })
            if ed.get("inferred"):
                merged_rel[key]["inferred_count"] += 1

    # 限制每实体例句数量
    for e in merged_entities.values():
        e["occurrences"] = e["occurrences"][:12]

    relations = []
    for (h, r, t), info in merged_rel.items():
        relations.append({
            "head": h, "relation": r, "tail": t,
            "weight": info["weight"],
            "inferred": info["inferred_count"] > 0 and info["weight"] == info["inferred_count"],
            "evidence": info["evidence"][:4],
        })

    markers = identify_marker_concepts(merged_entities, relations, top_k=15)
    marker_set = {m[0] for m in markers}
    outline = generate_discussion_outline(markers, relations)

    graph = build_graph_data(merged_entities, relations, marker_set)
    source_info = {
        "source_name": " + ".join(sources),
        "merged_from": sources,
        "book_count": len(json_paths),
    }

    html_path = Path(output_dir) / "merged.html"
    json_path = Path(output_dir) / "merged.json"
    cypher_path = Path(output_dir) / "merged.cypher"
    md_path = Path(output_dir) / "merged_报告.md"

    export_html(graph, outline, source_info, str(html_path))
    export_json(graph, outline, source_info, str(json_path))
    export_cypher(graph, source_info, str(cypher_path))
    export_markdown(graph, outline, source_info, str(md_path))

    print(f"  ✓ 合并完成。")
    print(f"  来源：{len(sources)} 本书")
    print(f"  节点：{len(graph['nodes'])} 个")
    print(f"  关系：{len(graph['edges'])} 条")
    print(f"  输出：{output_dir}/")
    print()


# ============================================================
# CLI
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="社会治理知识图谱提取器 v2.0",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ext = sub.add_parser("extract", help="从单本书提取知识图谱")
    p_ext.add_argument("input", help="输入文件 (.txt/.pdf/.epub)")
    p_ext.add_argument("-o", "--output", default="output",
                       help="输出目录（默认 output/）")

    p_mrg = sub.add_parser("merge", help="合并多本书的 JSON 图谱")
    p_mrg.add_argument("inputs", nargs="+", help="多个 JSON 文件路径")
    p_mrg.add_argument("-o", "--output", default="merged_output",
                       help="输出目录（默认 merged_output/）")

    args = parser.parse_args()

    if args.cmd == "extract":
        if not os.path.isfile(args.input):
            print(f"错误：找不到文件 {args.input!r}")
            sys.exit(1)
        process_book(args.input, args.output)
    elif args.cmd == "merge":
        for p in args.inputs:
            if not os.path.isfile(p):
                print(f"错误：找不到文件 {p!r}")
                sys.exit(1)
        merge_graphs(args.inputs, args.output)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
将 Fantasia1999/kaoyanzhenti 中的近 10 年（2017–2026）考研英语（一）和英语（二）
阅读理解 Part A（Text 1 - Text 4）PDF 批量提取并转换为工作台可直接加载的 papers_bundle.json。

依赖: pip install pymupdf
用法: python3 scripts/pdf_to_papers.py
"""

import json
import os
import re
import sys
from pathlib import Path

try:
    import fitz  # PyMuPDF
except ImportError:
    print("缺少 PyMuPDF，请先运行: pip3 install pymupdf")
    sys.exit(1)

BASE_DIR = Path(__file__).resolve().parent.parent
ZENTI_DIR = BASE_DIR.parent / "kaoyanzhenti" / "公共课" / "英语真题"
OUT_FILE = BASE_DIR / "app" / "papers_bundle.json"

TARGET_YEARS = list(range(2017, 2027))


def extract_pdf_text(pdf_path: Path) -> str:
    doc = fitz.open(pdf_path)
    pages = []
    for page in doc:
        pages.append(page.get_text("text"))
    return "\n".join(pages)


def clean_line_breaks(text: str) -> str:
    # 去掉单独页码行
    lines = [ln.strip() for ln in text.splitlines()]
    filtered = [ln for ln in lines if not re.fullmatch(r"\d{1,2}", ln)]
    # 合并被换行拆开的英文单词或句子
    joined = "\n".join(filtered)
    joined = re.sub(r"-\n([a-zA-Z])", r"\1", joined)
    return joined


def split_sentences(para_text: str, start_idx: int):
    # 按句末标点拆分成带编号的句子
    raw_sents = re.split(r"(?<=[.!?])\s+(?=[A-Z\"“])", para_text.strip())
    sents = []
    idx = start_idx
    for s in raw_sents:
        s_clean = re.sub(r"\s+", " ", s).strip()
        if len(s_clean) > 3:
            sents.append({"id": f"s{idx}", "text": s_clean})
            idx += 1
    return sents, idx


def parse_questions(q_block: str, expected_start_num: int):
    questions = []
    # 匹配 21. ... A. ... B. ... C. ... D. ...
    pattern = re.compile(
        r"(?:^|\n)\s*(\d{2})\.\s*(.+?)\n\s*A\.\s*(.+?)\n\s*B\.\s*(.+?)\n\s*C\.\s*(.+?)\n\s*D\.\s*(.+?)(?=\n\s*\d{2}\.|\Z)",
        re.S,
    )
    for m in pattern.finditer(q_block):
        qnum = int(m.group(1))
        stem = re.sub(r"\s+", " ", m.group(2)).strip()
        opts = [
            re.sub(r"\s+", " ", m.group(3)).strip(),
            re.sub(r"\s+", " ", m.group(4)).strip(),
            re.sub(r"\s+", " ", m.group(5)).strip(),
            re.sub(r"\s+", " ", m.group(6)).strip(),
        ]
        questions.append(
            {
                "id": qnum,
                "type": "阅读理解",
                "q": f"{qnum}. {stem}",
                "opts": opts,
                "ans": "",  # 由大模型实时判分或后续补充标准答案
                "anchorId": "s1",
                "anchorNote": "配置大模型 API Key 后，交卷时将自动定位原文并按 12 类干扰项进行实时命题剖析。",
                "distractors": [],
            }
        )
    return questions


def parse_part_a(full_text: str, year: int, track: str):
    # 定位 Section II Reading Comprehension Part A 到 Part B 之间
    m_start = re.search(r"Part\s+A\s+Directions:", full_text, re.I)
    if not m_start:
        return []
    sub = full_text[m_start.end():]
    m_end = re.search(r"\n\s*Part\s+B\s*\n", sub, re.I)
    if m_end:
        sub = sub[:m_end.start()]

    sub = clean_line_breaks(sub)

    # 按 Text 1 ~ Text 4 切分
    text_splits = re.split(r"(?:^|\n)\s*Text\s+([1-4])\s*\n", sub)
    papers = []
    # text_splits: [prefix, '1', body1, '2', body2, ...]
    for i in range(1, len(text_splits), 2):
        t_num = int(text_splits[i])
        body = text_splits[i + 1] if i + 1 < len(text_splits) else ""
        start_q = 21 + (t_num - 1) * 5

        # 在第 start_q 题处切分文章与题目
        m_q = re.search(rf"(?:^|\n)\s*{start_q}\.\s", body)
        if not m_q:
            continue
        passage_raw = body[:m_q.start()].strip()
        q_raw = body[m_q.start():].strip()

        # 段落切分：空行或缩进/句末换行启发式分段
        raw_paras = [p.strip() for p in re.split(r"\n\s*\n", passage_raw) if p.strip()]
        if len(raw_paras) == 1:
            # 如果没有空行，按句末换行分段（约每 3-4 句或独立行）
            raw_paras = [p.strip() for p in passage_raw.split("\n") if p.strip()]
            merged = []
            buf = ""
            for line in raw_paras:
                buf = (buf + " " + line).strip() if buf else line
                if re.search(r"[.!?\"”]$", line) and len(buf) > 180:
                    merged.append(buf)
                    buf = ""
            if buf:
                merged.append(buf)
            raw_paras = merged

        paragraphs = []
        sent_idx = 1
        for p_idx, p_txt in enumerate(raw_paras, start=1):
            sents, sent_idx = split_sentences(p_txt, sent_idx)
            if sents:
                paragraphs.append({"num": p_idx, "sentences": sents})

        questions = parse_questions(q_raw, start_q)
        if not paragraphs or not questions:
            continue

        track_cn = "英语（一）" if track == "en1" else "英语（二）"
        papers.append(
            {
                "id": f"{track}-{year}-t{t_num}",
                "track": track,
                "label": f"{year} {track_cn} Text {t_num}",
                "tag": f"{year} 考研{track_cn} · 阅读理解 Text {t_num}",
                "title": f"{year} 考研{track_cn}真题 · Reading Text {t_num}",
                "syntaxNote": "长难句拆解：建议重点关注转折词（Yet/However）、not...but... 结构及例证前后主旨句。",
                "paragraphs": paragraphs,
                "questions": questions,
            }
        )
    return papers


def main():
    if not ZENTI_DIR.exists():
        print(f"未找到真题目录: {ZENTI_DIR}")
        sys.exit(1)

    all_papers = []
    configs = [
        ("en1", ZENTI_DIR / "英语一", "{year}年考研英语一真题.pdf"),
        ("en2", ZENTI_DIR / "英语二", "{year}年考研英语二真题.pdf"),
    ]

    for track, folder, pattern in configs:
        for year in TARGET_YEARS:
            pdf_path = folder / pattern.format(year=year)
            if not pdf_path.exists():
                print(f"[跳过] 未找到 {pdf_path.name}")
                continue
            txt = extract_pdf_text(pdf_path)
            parsed = parse_part_a(txt, year, track)
            print(f"[完成] {pdf_path.name} -> 提取 {len(parsed)} 篇阅读")
            all_papers.extend(parsed)

    OUT_FILE.write_text(json.dumps(all_papers, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n全部完成！共生成 {len(all_papers)} 篇真题，已写入: {OUT_FILE}")


if __name__ == "__main__":
    main()

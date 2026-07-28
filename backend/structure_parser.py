"""
结构解析引擎（中英双语 · 数学向 · 罗马数字）

识别：
- Chapter（4 种策略：罗马数字 / "Chapter N" / 纯数字+标题+页码 / "第X章"）
- Section / Subsection（"N.M" 形式 + 论文 "N. Title"）
- Theorem / Lemma / Definition 等（中英文，覆盖 19+ 种环境）
- Proof 段（标记 has_proof）
- Display formula 段（标记 has_formula）
"""
from __future__ import annotations
import re
from typing import Any, Dict, List

# ============ 数字映射 ============
_CN_NUM_MAP = {
    "一": "1", "二": "2", "三": "3", "四": "4", "五": "5",
    "六": "6", "七": "7", "八": "8", "九": "9", "十": "10",
    "十一": "11", "十二": "12", "十三": "13", "十四": "14", "十五": "15",
    "十六": "16", "十七": "17", "十八": "18", "十九": "19", "二十": "20",
}
_ROMAN_MAP = {
    "I": "1", "II": "2", "III": "3", "IV": "4", "V": "5",
    "VI": "6", "VII": "7", "VIII": "8", "IX": "9", "X": "10",
    "XI": "11", "XII": "12", "XIII": "13", "XIV": "14", "XV": "15",
    "XVI": "16", "XVII": "17", "XVIII": "18", "XIX": "19", "XX": "20",
}

# ============ 定理环境 ============
EN_TYPES = (
    "Theorem|Lemma|Proposition|Corollary|Definition|Remark|Example|"
    "Conjecture|Property|Notation|Assumption|Claim|Fact|Observation|"
    "Problem|Exercise|Question"
)
CN_TYPES = (
    "定理|引理|命题|推论|定义|注记|注|例|例题|猜想|性质|记号|假设|"
    "断言|事实|观察|问题|习题|问答"
)
ALL_THEOREM_TYPES = f"({EN_TYPES}|{CN_TYPES})"

RE_THEOREM = re.compile(
    rf"(?:^|\n)\s*{ALL_THEOREM_TYPES}\s*"
    r"(\d+(?:[A-Za-z])?(?:\.\d+)*)"
    rf"(?:\.?\s*\(?([^\n]{{0,120}}?)\)?)?"
    r"(?:\.?\s*\n)",
    re.IGNORECASE,
)

# 中 → 英 标准化
CN_TO_EN = {
    "定理": "theorem", "引理": "lemma", "命题": "proposition",
    "推论": "corollary", "定义": "definition", "注记": "remark",
    "注": "remark", "例": "example", "例题": "example",
    "猜想": "conjecture", "性质": "property", "记号": "notation",
    "假设": "assumption", "断言": "claim", "事实": "fact",
    "观察": "observation", "问题": "problem", "习题": "exercise",
    "问答": "question",
}

# 跳过：非结构的章节关键词
SKIP_KEYWORDS = re.compile(
    r"^(Preface|Introduction|Notations|Contents|"
    r"Appendix|Appendices|Bibliography|References|Index|Part|"
    r"前言|引言|符号|目录|附录|参考文献|索引|部分)\b",
    re.IGNORECASE,
)

# Proof 段 / 证毕符号
RE_PROOF_END = re.compile(
    r"(\\end\{proof\}|\\qed|\\blacksquare|证毕|QED|□|∎)"
)

# Display 公式
RE_DISPLAY_FORMULA = re.compile(
    r"\\begin\{(?:equation|align|gather|multline|cases|matrix|pmatrix|bmatrix)\*?\}.*?"
    r"\\end\{(?:equation|align|gather|multline|cases|matrix|pmatrix|bmatrix)\*?\}",
    re.DOTALL,
)

# 合并跨行章标题时的"下一行"匹配模式
NEXT_LINE_BLOCKLIST = [
    r"^\d+(?:\.\d+)+\s",
    r"^\d{1,4}$",
    r"^Chapter\s+\d+",
    r"^(?:X{0,3})(?:IX|IV|V?I{0,3})\s+[A-Z]",
    r"^第[一二三四五六七八九十\d]+章",
    rf"^({ALL_THEOREM_TYPES})\s",
]


def _cn_to_arabic(s: str) -> str:
    return _CN_NUM_MAP.get(s, s)


def _merge_chapter_lines(full_text: str) -> str:
    """合并跨行章标题（仅 Chapter 级）"""
    lines = full_text.split("\n")
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        is_chapter = (
            re.match(r"^\d{1,2}\s+[A-Z]", s)
            or re.match(r"^Chapter\s+\d+", s, re.IGNORECASE)
            or re.match(r"^(?:X{0,3})(?:IX|IV|V?I{0,3})\s+[A-Z]", s)
            or re.match(r"^第[一二三四五六七八九十\d]+章", s)
        )
        if is_chapter and not re.search(r"\b\d{1,4}\s*$", s):
            while i + 1 < len(lines):
                nxt = lines[i + 1].strip()
                if not nxt:
                    break
                if any(re.match(p, nxt) for p in NEXT_LINE_BLOCKLIST):
                    break
                if SKIP_KEYWORDS.match(nxt):
                    break
                line = line.rstrip() + " " + nxt
                i += 1
        out.append(line)
        i += 1
    return "\n".join(out)


def extract_structures(full_text: str, source: str) -> List[Dict[str, Any]]:
    """主入口：从 PDF 全文提取结构索引"""
    fixed = _merge_chapter_lines(full_text)
    # 修复 PDF 页码粘连
    fixed = re.sub(r"(\d)(\d+\.\d+)", r"\1\n\2", fixed)

    structures: List[Dict[str, Any]] = []
    seen_chapters: Dict[str, Dict[str, Any]] = {}

    # --- Chapter 策略 A：罗马数字 ---
    for m in re.finditer(
        r"(?:^|\n)\s*((?:X{0,3})(?:IX|IV|V?I{0,3}))\s+([A-Z][^\n]{5,200}?)(?:\s+(\d{1,4}))?\s*\n",
        fixed, re.MULTILINE,
    ):
        roman = m.group(1).strip()
        title_text = m.group(2).strip()
        if SKIP_KEYWORDS.match(title_text):
            continue
        if len(roman) == 1 and len(title_text) < 8:
            continue
        num = _ROMAN_MAP.get(roman.upper())
        if not num:
            continue
        title = f"{roman} {title_text}"
        s = {"source": source, "type": "chapter", "id": num, "title": title,
             "start_char": m.start(), "end_char": m.end()}
        if num not in seen_chapters or len(title) > len(seen_chapters[num]["title"]):
            seen_chapters[num] = s

    # --- Chapter 策略 B：Chapter N（权威） ---
    for m in re.finditer(
        r"(?:^|\n)\s*Chapter\s+(\d{1,2})\s+([^\n]{5,200}?)(?:\s+\d{1,4})?\s*\n",
        fixed, re.IGNORECASE | re.MULTILINE,
    ):
        num, title_text = m.group(1), m.group(2).strip()
        if SKIP_KEYWORDS.match(title_text):
            continue
        seen_chapters[num] = {"source": source, "type": "chapter", "id": num,
                              "title": f"Chapter {num} {title_text}",
                              "start_char": m.start(), "end_char": m.end()}

    # --- Chapter 策略 C：纯数字+标题+页码 ---
    for m in re.finditer(
        r"(?:^|\n)\s*(\d{1,2})\s+([A-Z][^\n]{5,200}?)\s+(\d{1,4})\s*\n",
        fixed, re.MULTILINE,
    ):
        num = m.group(1)
        if num in seen_chapters:
            continue
        title_text = m.group(2).strip()
        if SKIP_KEYWORDS.match(title_text):
            continue
        seen_chapters[num] = {"source": source, "type": "chapter", "id": num,
                              "title": f"{num} {title_text}",
                              "start_char": m.start(), "end_char": m.end()}

    # --- Chapter 策略 D：第X章 ---
    for m in re.finditer(
        r"(?:^|\n)\s*第([一二三四五六七八九十\d]{1,3})章\s*([^\n]{3,120}?)(?:\s+\d{1,4})?\s*\n",
        fixed, re.MULTILINE,
    ):
        raw_num = m.group(1).strip()
        num = _cn_to_arabic(raw_num)
        title_text = m.group(2).strip()
        if SKIP_KEYWORDS.match(title_text):
            continue
        title = f"第{raw_num}章 {title_text}"
        s = {"source": source, "type": "chapter", "id": num, "title": title,
             "start_char": m.start(), "end_char": m.end()}
        if num not in seen_chapters or len(title) > len(seen_chapters[num]["title"]):
            seen_chapters[num] = s

    structures.extend(seen_chapters.values())

    # --- Section：N.M.K Title ---
    for m in re.finditer(
        r"(?:^|\n)\s*(\d+(?:\.\d+)+)\s+([^\n]{3,120}?)(?:\s+\d{1,4})?\s*\n",
        fixed, re.MULTILINE,
    ):
        sec_id, sec_title = m.group(1).strip(), m.group(2).strip()
        if len(sec_id) <= 2:
            continue
        # Decimal table values such as "0.001 0.01" are frequently emitted on
        # their own line by PDF extractors. A real paper section never starts
        # with zero and must have a natural-language title.
        if sec_id.split(".", 1)[0] == "0":
            continue
        if not re.search(r"[A-Za-z一-鿿]", sec_title):
            continue
        if SKIP_KEYWORDS.match(sec_title):
            continue
        structures.append({"source": source, "type": "section", "id": sec_id,
                            "title": f"{sec_id} {sec_title}",
                            "start_char": m.start(), "end_char": m.end()})

    # --- 论文顶层节：N. Title ---
    for m in re.finditer(
        r"(?:^|\n)\s*(\d{1,2})\.\s+([A-Z一-鿿][^\n]{5,120}?)(?:\s+\d{1,4})?\s*\n",
        fixed, re.MULTILINE,
    ):
        sec_id, sec_title = m.group(1).strip(), m.group(2).strip()
        if SKIP_KEYWORDS.match(sec_title):
            continue
        if sec_id in seen_chapters:
            continue
        structures.append({"source": source, "type": "section", "id": sec_id,
                            "title": f"{sec_id}. {sec_title}",
                            "start_char": m.start(), "end_char": m.end()})

    # --- Theorem / Lemma / Definition 等 ---
    for m in RE_THEOREM.finditer(fixed):
        env_type, env_id = m.group(1).strip(), m.group(2).strip()
        env_desc = (m.group(3) or "").strip()
        norm_type = CN_TO_EN.get(env_type, env_type.lower())
        title = f"{env_type} {env_id}"
        if env_desc:
            title += f" ({env_desc})"
        structures.append({"source": source, "type": norm_type, "id": env_id,
                            "title": title,
                            "start_char": m.start(), "end_char": m.end()})

    structures.sort(key=lambda s: s["start_char"])
    return structures


def add_proof_formula_flags(text: str, structures: List[Dict[str, Any]]) -> None:
    """给结构追加 has_proof / has_formula / formula_count（原地修改）"""
    for s in structures:
        # 默认 False
        s.setdefault("has_proof", False)
        s.setdefault("has_formula", False)
        s.setdefault("formula_count", 0)


def detect_proof_formula_spans(full_text: str, structures: List[Dict[str, Any]]) -> None:
    """扫描全文，标记包含 proof / formula 的定理结构"""
    # 预扫描 proof / formula 区间
    proof_spans = [(m.start(), m.end()) for m in RE_PROOF_END.finditer(full_text)]
    formula_spans = [(m.start(), m.end()) for m in RE_DISPLAY_FORMULA.finditer(full_text)]

    for s in structures:
        if s["type"] not in CN_TO_EN.values() and s["type"] not in {
            "theorem", "lemma", "proposition", "corollary", "definition",
            "remark", "example", "conjecture", "property", "notation",
            "assumption", "claim", "fact", "observation", "problem", "exercise", "question"
        }:
            continue
        # `dict.get` evaluates its default argument eagerly.  Assign the start
        # position first; otherwise `s_start + 1` is evaluated before this loop
        # iteration has bound `s_start`, causing every PDF import to fail.
        s_start = s["start_char"]
        s_end = s.get("end_char", s_start + 1)
        # has_proof
        s["has_proof"] = any(p_start >= s_start and p_start < s_end
                             for p_start, _ in proof_spans)
        # has_formula + formula_count
        s["has_formula"] = any(f_start >= s_start and f_start < s_end
                              for f_start, _ in formula_spans)
        s["formula_count"] = sum(1 for f_start, _ in formula_spans
                                 if f_start >= s_start and f_start < s_end)


def merge_adjacent(structures: List[Dict[str, Any]], full_text_len: int) -> List[Dict[str, Any]]:
    """把每条结构的 end_char 扩展到下一条起点（确保涵盖完整内容）"""
    for i, s in enumerate(structures):
        if i + 1 < len(structures):
            s["end_char"] = structures[i + 1]["start_char"]
        else:
            s["end_char"] = full_text_len
    return structures

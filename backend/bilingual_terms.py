"""
中英 / 别名同义词扩展
- 查询时：对 query 里的关键词做扩展，得到多组 query 串
- 检索时：每组 query 单独检索，最后合并去重
- 设计目标：对"Cauchy–Schwarz 不等式"这种中英混用查询也能命中英文 PDF

规则：
- 同义词表（terms.json）按"主词"分组，组内所有词互相等价
- 扩展策略：把 query 里出现的同义词换成组内全部成员
- 用法：expand_query("Cauchy–Schwarz 不等式") → ["Cauchy–Schwarz 不等式", "Cauchy inequality 不等式", ...]
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

from .config import DATA_DIR

# ============ 内置默认同义词表 ============
# 数据结构：{主词: [同义词1, 同义词2, ...]}
# 设计原则：
#   1. 同一概念放一组（不区分主从）
#   2. 覆盖：人名（中英）、定理名、概念、操作
#   3. 优先收录"用户最可能搜的"作为组内成员
DEFAULT_TERMS: Dict[str, List[str]] = {
    # --- 不等式 ---
    "Cauchy-Schwarz": ["Cauchy-Schwarz", "Cauchy–Schwarz", "Cauchy-Schwarz inequality",
                        "柯西-施瓦茨", "柯西施瓦茨", "柯西不等式", "施瓦茨不等式",
                        "CS inequality", "CBS inequality"],
    "AM-GM": ["AM-GM", "AMGM", "arithmetic-geometric mean", "算术-几何平均", "均值不等式"],
    "Holder": ["Holder", "Hölder", "赫尔德", "Hölder inequality"],
    "Minkowski": ["Minkowski", "闵可夫斯基", "Minkowski inequality"],
    "Jensen": ["Jensen", "詹森", "Jensen inequality"],

    # --- 经典定理 ---
    "Godel incompleteness": ["Gödel incompleteness", "Gödel's incompleteness",
                              "哥德尔不完备定理", "哥德尔", "Gödel"],
    "Fermat Last": ["Fermat Last Theorem", "FLT", "费马大定理", "费马最后定理"],
    "Pythagorean": ["Pythagorean", "勾股定理", "毕达哥拉斯"],
    "Fundamental Theorem of Calculus": ["Fundamental Theorem of Calculus", "FTC",
                                          "微积分基本定理", "牛顿-莱布尼茨"],
    "Mean Value Theorem": ["Mean Value Theorem", "MVT", "中值定理", "拉格朗日中值定理"],
    "Intermediate Value Theorem": ["Intermediate Value Theorem", "IVT", "介值定理"],
    "Bolzano-Weierstrass": ["Bolzano-Weierstrass", "BWT", "Bolzano–Weierstrass",
                              "波尔扎诺-魏尔斯特拉斯"],
    "Heine-Borel": ["Heine-Borel", "海涅-博雷尔"],
    "Cantor": ["Cantor", "康托", "康托尔", "Cantor's theorem"],
    "Zorn Lemma": ["Zorn's Lemma", "Zorn 引理", "佐恩引理"],
    "Axiom of Choice": ["Axiom of Choice", "AC", "选择公理"],
    "Well-Ordering": ["Well-Ordering Theorem", "良序定理"],

    # --- 重要人物（双向） ---
    "Lagrange": ["Lagrange", "拉格朗日"],
    "Euler": ["Euler", "欧拉"],
    "Gauss": ["Gauss", "高斯"],
    "Riemann": ["Riemann", "黎曼"],
    "Hilbert": ["Hilbert", "希尔伯特"],
    "Noether": ["Noether", "诺特", "Emmy Noether"],
    "Cantor_person": ["Georg Cantor", "康托尔"],
    "Banach": ["Banach", "巴拿赫"],
    "Hilbert_space": ["Hilbert space", "希尔伯特空间"],

    # --- 数学概念 ---
    "vector space": ["vector space", "向量空间"],
    "linear map": ["linear map", "linear transformation", "线性映射", "线性变换"],
    "eigenvalue": ["eigenvalue", "特征值", "本征值"],
    "eigenvector": ["eigenvector", "特征向量", "本征向量"],
    "inner product": ["inner product", "scalar product", "内积", "数量积", "点积"],
    "orthogonal": ["orthogonal", "正交"],
    "basis": ["basis", "基", "基底"],
    "dimension": ["dimension", "维数", "维"],
    "determinant": ["determinant", "det", "行列式"],
    "trace": ["trace", "迹", "tr"],
    "rank": ["rank", "秩"],
    "null space": ["null space", "kernel", "零空间", "核"],
    "image": ["image", "range", "像", "值域"],
    "dual": ["dual", "对偶"],
    "manifold": ["manifold", "流形"],
    "homeomorphism": ["homeomorphism", "同胚"],
    "isomorphism": ["isomorphism", "同构"],
    "homomorphism": ["homomorphism", "同态"],
    "monoid": ["monoid", "幺半群"],
    "group": ["group", "群"],
    "ring": ["ring", "环"],
    "field": ["field", "域"],
    "module": ["module", "模"],
    "category": ["category", "范畴"],
    "functor": ["functor", "函子"],
    "topology": ["topology", "拓扑"],
    "metric": ["metric", "度量"],

    # --- 分析 / 拓扑 ---
    "compact": ["compact", "紧", "紧致"],
    "connected": ["connected", "连通"],
    "continuous": ["continuous", "连续"],
    "differentiable": ["differentiable", "可微"],
    "integrable": ["integrable", "可积"],
    "convergent": ["convergent", "收敛"],
    "limit": ["limit", "极限", "lim"],
    "derivative": ["derivative", "导数", "微商"],
    "integral": ["integral", "积分"],
    "series": ["series", "级数"],

    # --- 概率统计 ---
    "probability": ["probability", "概率"],
    "random variable": ["random variable", "随机变量"],
    "expected value": ["expected value", "expectation", "期望", "期望值"],
    "variance": ["variance", "方差"],
    "Markov": ["Markov", "马尔可夫"],
    "Bayes": ["Bayes", "贝叶斯"],

    # --- 操作动词 ---
    "proof": ["proof", "证明", "证", "Proof of"],
    "prove": ["prove", "证明", "证"],
    "show": ["show", "证", "证明", "show that"],
    "definition": ["definition", "定义", "Def"],
    "example": ["example", "例", "例子", "例题"],
    "remark": ["remark", "注", "注记", "备注"],
    "proposition": ["proposition", "命题", "Prop"],
    "corollary": ["corollary", "推论", "系", "Cor"],
    "lemma": ["lemma", "引理", "Lem"],
    "theorem": ["theorem", "定理", "Thm", "Th"],
    "problem": ["problem", "问题", "题"],
    "exercise": ["exercise", "习题", "练习"],
    "QED": ["QED", "证毕", "□", "∎", "\\qed", "\\blacksquare"],
    "since": ["since", "因为", "由"],
    "therefore": ["therefore", "所以", "故", "因此", "hence", "thus", "\\therefore"],
    "because": ["because", "因为", "\\because"],
}


def _build_inverted_index(terms: Dict[str, List[str]]) -> Dict[str, Set[str]]:
    """反向索引：每个 term → 它所在的 group 的所有成员"""
    inv: Dict[str, Set[str]] = {}
    for group_members in terms.values():
        for m in group_members:
            inv.setdefault(m, set()).update(group_members)
    return inv


# 一次性构建反向索引（按词长倒序排，避免短词先匹配）
INVERTED_INDEX = _build_inverted_index(DEFAULT_TERMS)
INDEX_BY_LENGTH = sorted(INVERTED_INDEX.keys(), key=lambda s: -len(s))

# 排除"会污染编号引用"的术语（避免把 "Theorem 2.1.3" 变成 "Thm 2.1.3"）
EXCLUDED_TERMS = {
    "theorem", "lemma", "proposition", "corollary", "definition",
    "remark", "example", "conjecture", "property", "notation",
    "assumption", "claim", "fact", "observation", "problem", "exercise", "question",
    "proof", "prove", "show",  # 这些会污染"证明"等正常用法
    "QED", "since", "therefore", "because",
    "Thm", "Th", "Lem", "Prop", "Cor", "Def",  # 缩写会污染
}
INDEX_BY_LENGTH = [t for t in INDEX_BY_LENGTH if t not in EXCLUDED_TERMS]


# ============ 用户可扩展表 ============
USER_TERMS_FILE = Path(DATA_DIR) / "user_terms.json"


def load_user_terms() -> Dict[str, List[str]]:
    """加载用户的自定义同义词表（如有）"""
    if USER_TERMS_FILE.exists():
        try:
            with open(USER_TERMS_FILE, "r", encoding="utf-8") as f:
                user_data = json.load(f)
            # 合并到默认表
            merged = {**DEFAULT_TERMS, **{k: v for k, v in user_data.items()}}
            return merged
        except Exception as e:
            sys.stderr.write(f"[synonyms] 加载 user_terms.json 失败: {e}\n")
    return DEFAULT_TERMS


def save_user_terms(terms: Dict[str, List[str]]) -> None:
    """保存用户自定义同义词表"""
    USER_TERMS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(USER_TERMS_FILE, "w", encoding="utf-8") as f:
        json.dump(terms, f, ensure_ascii=False, indent=2)


# ============ 扩展入口 ============
def expand_query(query: str, max_alternatives: int = 4,
                 use_user_terms: bool = True) -> List[str]:
    """扩展查询：返回一组等价 query 串

    Args:
        query: 原始查询
        max_alternatives: 最多生成多少个变体（避免爆炸）
        use_user_terms: 是否叠加用户自定义表

    Returns:
        至少包含原 query；可能包含若干扩展变体
    """
    if not query or not query.strip():
        return []

    inv = INVERTED_INDEX
    if use_user_terms:
        inv = _build_inverted_index(load_user_terms())

    # 在 query 中找到所有命中的同义词（不区分大小写）
    # 记录格式：(matched_term_in_query, group_members)
    query_lower = query.lower()
    matched_groups: List[Tuple[str, Set[str]]] = []
    used_spans: List[Tuple[int, int]] = []
    for term in INDEX_BY_LENGTH:
        if term.lower() not in query_lower:
            continue
        start = 0
        while True:
            idx = query_lower.find(term.lower(), start)
            if idx < 0:
                break
            end = idx + len(term)
            overlap = any(not (end <= s or idx >= e) for s, e in used_spans)
            if not overlap:
                used_spans.append((idx, end))
                group = inv.get(term, {term})
                matched_groups.append((term, group))
            start = end

    if not matched_groups:
        return [query]

    # 构造变体：对每个 group 选 1 个非原词的成员替换
    # 改进：跳过不自然的成员（太短 / 跟原词太相似的缩略形式）
    alternatives = set()
    alternatives.add(query)

    def _is_natural_member(matched_term: str, member: str) -> bool:
        """判断替换目标是否自然（避免 'Godel 不完备Thm' 这种怪结果）"""
        # 1) 单字符 / 双字符成员太短
        if len(member.strip()) <= 2:
            return False
        # 2) 缩略形式（如 Thm, Lem, Cor, Prop, Def 等）跳过
        abbrevs = {"Thm", "Th", "Lem", "Prop", "Cor", "Def", "iff", "s.t.",
                   "QED", "证", "证毕", "证", "证", "□", "∎"}
        if member in abbrevs:
            return False
        # 3) 跟原词完全相同（大小写除外）
        if member.lower() == matched_term.lower():
            return False
        return True

    for matched_term, group in matched_groups:
        # 按长度倒序，优先换更"自然"的成员
        for member in sorted(group, key=lambda s: -len(s)):
            if not _is_natural_member(matched_term, member):
                continue
            new_q = re.sub(
                re.escape(matched_term), member, query, flags=re.IGNORECASE
            )
            if new_q != query:
                alternatives.add(new_q)
                break  # 每组只产生一个变体
        if len(alternatives) >= max_alternatives:
            break

    return list(alternatives)[:max_alternatives]


# ============ 调试入口 ============
if __name__ == "__main__":
    import sys, io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    test_queries = [
        "Cauchy–Schwarz 不等式",
        "证明 Godel 不完备定理",
        "向量空间的维数",
        "内积的定义",
        "柯西施瓦茨",
        "Gödel 哥德尔",
        "AM-GM 证明",
        "Theorem 2.1.3",  # 不应扩展
    ]
    for q in test_queries:
        alts = expand_query(q)
        print(f"\n  Q: {q}")
        for a in alts:
            print(f"    -> {a}")

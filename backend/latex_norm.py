"""
LaTeX / 数学符号规范化（增强版）
- 目标：让 BM25 和 embedding 在公式 / 符号上更鲁棒
- 保留原 LaTeX 块不做"暴力展开"，避免破坏结构
- 增强：
  1) 多层 \\frac 嵌套处理
  2) x^{n+1} / x_{i+1} 上下标 Unicode 化
  3) 行内/块级公式分别提取（带 type 标记）
  4) 常见数学环境：cases / pmatrix / bmatrix / matrix
  5) 补充希腊字母 / 关系符号 / 操作符
"""
from __future__ import annotations
import re
from typing import List, Tuple

# ==================== LaTeX 命令 → Unicode ====================
LATEX_ALIAS = {
    # --- 希腊字母（小写） ---
    r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ",
    r"\epsilon": "ε", r"\varepsilon": "ε", r"\zeta": "ζ", r"\eta": "η",
    r"\theta": "θ", r"\vartheta": "ϑ", r"\iota": "ι", r"\kappa": "κ",
    r"\lambda": "λ", r"\mu": "μ", r"\nu": "ν", r"\xi": "ξ",
    r"\pi": "π", r"\varpi": "ϖ", r"\rho": "ρ", r"\varrho": "ϱ",
    r"\sigma": "σ", r"\varsigma": "ς", r"\tau": "τ", r"\upsilon": "υ",
    r"\phi": "φ", r"\varphi": "ϕ", r"\chi": "χ", r"\psi": "ψ", r"\omega": "ω",
    # --- 希腊字母（大写） ---
    r"\Gamma": "Γ", r"\Delta": "Δ", r"\Theta": "Θ", r"\Lambda": "Λ",
    r"\Xi": "Ξ", r"\Pi": "Π", r"\Sigma": "Σ", r"\Upsilon": "Υ",
    r"\Phi": "Φ", r"\Psi": "Ψ", r"\Omega": "Ω",
    # --- 大型算子 ---
    r"\sum": "Σ", r"\prod": "Π", r"\coprod": "∐",
    r"\int": "∫", r"\iint": "∬", r"\iiint": "∭", r"\oint": "∮",
    r"\bigcup": "⋃", r"\bigcap": "⋂", r"\bigoplus": "⊕", r"\bigotimes": "⊗",
    r"\bigvee": "⋁", r"\bigwedge": "⋀",
    # --- 关系符 ---
    r"\partial": "∂", r"\nabla": "∇", r"\infty": "∞",
    r"\to": "→", r"\rightarrow": "→", r"\longrightarrow": "⟶",
    r"\leftarrow": "←", r"\longleftarrow": "⟵",
    r"\Rightarrow": "⇒", r"\Longrightarrow": "⟹",
    r"\Leftarrow": "⇐", r"\Longleftarrow": "⟸",
    r"\leftrightarrow": "↔", r"\longleftrightarrow": "⟷",
    r"\Leftrightarrow": "⇔", r"\Longleftrightarrow": "⟺",
    r"\mapsto": "↦", r"\longmapsto": "⟼",
    r"\hookrightarrow": "↪", r"\hookleftarrow": "↩",
    # --- 集合关系 ---
    r"\in": "∈", r"\notin": "∉", r"\ni": "∋",
    r"\subset": "⊂", r"\subseteq": "⊆", r"\nsubseteq": "⊄",
    r"\supset": "⊃", r"\supseteq": "⊇", r"\nsupseteq": "⊅",
    r"\cup": "∪", r"\cap": "∩",
    r"\setminus": "∖", r"\emptyset": "∅", r"\varnothing": "∅",
    r"\sqcup": "⊔", r"\sqcap": "⊓",
    r"\subsetneq": "⊊", r"\supsetneq": "⊋",
    # --- 量词 ---
    r"\forall": "∀", r"\exists": "∃", r"\nexists": "∄",
    # --- 不等号 ---
    r"\le": "≤", r"\leq": "≤", r"\leqq": "≦",
    r"\ge": "≥", r"\geq": "≥", r"\geqq": "≧",
    r"\ne": "≠", r"\neq": "≠", r"\nleq": "≰", r"\ngeq": "≱",
    r"\approx": "≈", r"\sim": "∼", r"\simeq": "≃",
    r"\equiv": "≡", r"\cong": "≅", r"\propto": "∝",
    r"\prec": "≺", r"\preceq": "⪯", r"\succ": "≻", r"\succeq": "⪰",
    r"\ll": "≪", r"\gg": "≫",
    # --- 运算 ---
    r"\cdot": "·", r"\times": "×", r"\div": "÷", r"\pm": "±", r"\mp": "∓",
    r"\ast": "∗", r"\star": "⋆", r"\circ": "∘", r"\bullet": "•",
    r"\oplus": "⊕", r"\ominus": "⊖", r"\otimes": "⊗", r"\oslash": "⊘",
    r"\odot": "⊙",
    # --- 省略号 / 间距 ---
    r"\cdots": "⋯", r"\ldots": "…", r"\dots": "…",
    r"\quad": "  ", r"\qquad": "    ", r"\,": " ", r"\;": " ", r"\!": "",
    # --- 括号 ---
    r"\langle": "⟨", r"\rangle": "⟩",
    r"\lceil": "⌈", r"\rceil": "⌉", r"\lfloor": "⌊", r"\rfloor": "⌋",
    r"\lVert": "‖", r"\rVert": "‖",
    # --- 其它 ---
    r"\because": "∵", r"\therefore": "∴",
    r"\hbar": "ℏ", r"\ell": "ℓ", r"\Re": "ℜ", r"\Im": "ℑ",
    r"\aleph": "ℵ", r"\wp": "℘",
    r"\triangle": "△", r"\square": "□", r"\diamond": "◇",
    r"\triangleq": "≜", r"\equiv": "≡",
    r"\bigcirc": "◯", r"\blacksquare": "■", r"\blacktriangle": "▲",
    r"\prime": "′", r"\dprime": "″", r"\backprime": "‵",
    # --- 逻辑 ---
    r"\land": "∧", r"\wedge": "∧",
    r"\lor": "∨", r"\vee": "∨",
    r"\lnot": "¬", r"\neg": "¬",
    r"\models": "⊨", r"\vdash": "⊢", r"\dashv": "⊣",
    # --- 重音 ---
    r"\bar": "̄", r"\hat": "̂", r"\tilde": "̃", r"\vec": "⃗", r"\dot": "̇",
    r"\overline": "̄", r"\underline": "̲",
    # --- 集合大符 ---
    r"\mathbb{R}": "ℝ", r"\mathbb{N}": "ℕ", r"\mathbb{Z}": "ℤ",
    r"\mathbb{Q}": "ℚ", r"\mathbb{C}": "ℂ", r"\mathbb{P}": "ℙ",
    r"\mathcal{L}": "ℒ", r"\mathcal{F}": "ℱ",
}

# 上标 Unicode
SUPER = {
    "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
    "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹",
    "+": "⁺", "-": "⁻", "=": "⁼", "(": "⁽", ")": "⁾",
    "n": "ⁿ", "T": "ᵀ", "t": "ᵗ", "k": "ᵏ", "m": "ᵐ",
    "a": "ᵃ", "b": "ᵇ", "c": "ᶜ", "d": "ᵈ", "e": "ᵉ", "f": "ᶠ",
    "g": "ᵍ", "h": "ʰ", "i": "ⁱ", "j": "ʲ", "l": "ˡ", "o": "ᵒ",
    "p": "ᵖ", "r": "ʳ", "s": "ˢ", "u": "ᵘ", "v": "ᵛ", "w": "ʷ",
    "x": "ˣ", "y": "ʸ", "z": "ᶻ",
}

# 下标 Unicode
SUB = {
    "0": "₀", "1": "₁", "2": "₂", "3": "₃", "4": "₄",
    "5": "₅", "6": "₆", "7": "₇", "8": "₈", "9": "₉",
    "+": "₊", "-": "₋", "=": "₌", "(": "₍", ")": "₎",
    "i": "ᵢ", "j": "ⱼ", "k": "ₖ", "n": "ₙ", "m": "ₘ",
    "a": "ₐ", "e": "ₑ", "o": "ₒ", "x": "ₓ",
    "u": "ᵤ", "v": "ᵥ", "r": "ᵣ",
}


# ==================== 内部函数 ====================
def _replace_simple_latex(text: str) -> str:
    """对 \\xxx 这类简单命令做替换（必须按单词边界）"""
    # 按 key 长度倒序，避免短前缀先吃掉（虽然一般不会，但保险）
    for k in sorted(LATEX_ALIAS.keys(), key=len, reverse=True):
        v = LATEX_ALIAS[k]
        # \alpha 后面如果是字母，要避免吃掉 \alpha2 这种
        text = re.sub(re.escape(k) + r"(?![A-Za-z])", v, text)
    return text


def _normalize_powers(text: str) -> str:
    """x^2 → x²；x^{n+1} → xⁿ⁺¹；x_{i+1} → xᵢ₊₁"""
    # 单字符上标（无大括号）
    text = re.sub(r"\^([0-9nTkm])", lambda m: SUPER.get(m.group(1), m.group(0)), text)
    text = re.sub(r"\^([+\-=()a-zA-Z])", lambda m: SUPER.get(m.group(1), m.group(0)), text)
    # 多字符上标 x^{...}
    def _brace_super(m: re.Match) -> str:
        inner = m.group(1)
        out = "".join(SUPER.get(c, c) for c in inner)
        return out
    text = re.sub(r"\^\{([^{}]+)\}", _brace_super, text)
    # 多字符下标 x_{...}
    def _brace_sub(m: re.Match) -> str:
        inner = m.group(1)
        out = "".join(SUB.get(c, c) for c in inner)
        return out
    text = re.sub(r"_\{([^{}]+)\}", _brace_sub, text)
    # 单字符下标（无大括号）
    text = re.sub(r"_([0-9ijknm])", lambda m: SUB.get(m.group(1), m.group(0)), text)
    return text


def _frac_to_slash(text: str) -> str:
    """\\frac{a}{b} → (a)/(b)，支持多层嵌套"""
    # 多层：递归到只剩非 \\frac 内容
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"\\frac\s*\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", text)
    return text


def _strip_latex_env(text: str, env: str) -> str:
    """把 \\begin{env}...\\end{env} 替换为更可读形式"""
    def _repl(m: re.Match) -> str:
        # 外层正则只 capture 了 \\begin 后面到 \\end 前的内容
        body = m.group(1)
        # 删除 \\ 和 \\\\ 行分隔
        body = re.sub(r"\\\\\s*", " | ", body)
        # 删除残留的 & 矩阵对齐
        body = body.replace("&", " ")
        return f" [{env}: {body.strip()[:200]}] "
    pattern = rf"\\begin{{{env}}}(?:\[[^\]]*\])?(?:\{{[^{{}}]*\}})?(.*?)\\end{{{env}}}"
    return re.sub(pattern, _repl, text, flags=re.DOTALL)


def _normalize_matrix_envs(text: str) -> str:
    """处理 cases / pmatrix / bmatrix / vmatrix / matrix 等数学环境"""
    for env in ["cases", "pmatrix", "bmatrix", "vmatrix", "Vmatrix",
                 "matrix", "array", "aligned", "split"]:
        text = _strip_latex_env(text, env)
    return text


# ==================== 公开 API ====================
def extract_formula_spans(text: str) -> List[Tuple[str, str]]:
    """抽出所有公式块（保留原文），返回 (type, content) 列表

    type: 'display' | 'inline' | 'env'
    """
    spans: List[Tuple[str, str]] = []
    for m in re.finditer(r"\$\$([^$]{1,1000})\$\$", text):
        spans.append(("display", m.group(1)))
    for m in re.finditer(r"\$([^$\n]{1,500})\$", text):
        spans.append(("inline", m.group(1)))
    for env in ["equation", "align", "gather", "multline", "cases",
                "pmatrix", "bmatrix", "vmatrix", "matrix", "array"]:
        for m in re.finditer(
            rf"\\begin{{{env}}}(?:\[[^\]]*\])?(?:\{{[^{{}}]*\}})?(.*?)\\end{{{env}}}",
            text, flags=re.DOTALL,
        ):
            spans.append((env, m.group(0)))
    return spans


def latex_normalize(text: str) -> str:
    """主入口：规范化 LaTeX / 数学符号"""
    if not text:
        return text
    text = _frac_to_slash(text)
    text = _normalize_matrix_envs(text)
    text = _replace_simple_latex(text)
    text = _normalize_powers(text)
    # 清理多余空白
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def formula_text_for_search(text: str) -> str:
    """为检索准备公式增强文本：保留原公式 + 提取 Unicode 化的可读版本

    用法：把 chunk_text 和 formula_text_for_search(chunk_text) 拼接后用于 BM25/embedding
    """
    spans = extract_formula_spans(text)
    if not spans:
        return ""
    # 每条公式做规范化（独立，避免上下文污染）
    readable = [latex_normalize(s[1]) for s in spans if len(s[1]) < 500]
    return " ".join(readable)


# ==================== 调试 ====================
if __name__ == "__main__":
    import sys, io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

    samples = [
        r"$x_{i+1} = x_i^2 + \frac{a}{b}$",
        r"$\sum_{i=1}^{n} x_i^2$",
        r"\begin{cases} x + y = 1 \\ x - y = 3 \end{cases}",
        r"Let $V = \mathbb{R}^n$ and $T: V \to V$ be a linear map.",
        r"$\int_0^\infty e^{-x^2} dx = \frac{\sqrt{\pi}}{2}$",
        r"$A \in \mathbb{R}^{m \times n}$",
        r"$x^{n+1} + y^{n+1}$",
        r"$\frac{\frac{a}{b}}{c}$",  # 多层 frac
    ]
    for s in samples:
        print("\nIN :", s)
        print("OUT:", latex_normalize(s))
        print("FTS:", formula_text_for_search(s))

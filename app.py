import re
from flask import Flask, request, jsonify, send_from_directory
from fractions import Fraction

app = Flask(__name__, static_folder="static")


@app.route("/")
def home():
    return send_from_directory("static", "index.html")


# ── Helpers ────────────────────────────────────────────────────────────────

def fmt(f):
    """Return a clean string for a Fraction: integer if whole, else a/b."""
    if f.denominator == 1:
        return str(f.numerator)
    return f"{f.numerator}/{f.denominator}"


# ── Linear equation parser ─────────────────────────────────────────────────

# Matches individual terms such as: 2x, -x, x, x/3, 2/3x, 3, -4, 1/2
_TERM_RE = re.compile(
    r'[+-]?(?:'
    r'[0-9]+/[0-9]+x'   # fraction coefficient: 2/3x
    r'|[0-9]*\.?[0-9]+x'  # decimal/int coefficient: 2x, 0.5x
    r'|x/[0-9]+'         # x divided by int: x/2
    r'|x'                # bare x
    r'|[0-9]+/[0-9]+'   # fraction constant: 1/2
    r'|[0-9]+\.?[0-9]*' # int/decimal constant: 3, 4.5
    r')'
)


def parse_side(expr):
    """
    Parse one side of a linear equation (e.g. '2x + 4', '-x', 'x/2', '10').

    Returns (coef_of_x, constant) as Fractions, or None if the expression
    contains unsupported syntax.
    """
    expr = expr.strip().replace(" ", "").replace("−", "-")
    if not expr:
        return None

    terms = _TERM_RE.findall(expr)

    # Make sure the terms account for the entire expression so we don't
    # silently ignore unsupported characters (e.g. parentheses, letters).
    reconstructed = "".join(terms)
    # Strip a leading '+' from both sides before comparing
    if reconstructed.lstrip("+") != expr.lstrip("+"):
        return None

    coef = Fraction(0)
    const = Fraction(0)

    for term in terms:
        if "x" in term:
            # Extract the numeric part that multiplies x
            num_part = term.replace("x", "")

            if term.startswith("x/"):
                # Form: x/2  →  coefficient = 1/divisor
                divisor = int(term.split("/")[1])
                coef += Fraction(1, divisor)

            elif "/" in num_part:
                # Form: 2/3x  →  coefficient = 2/3
                n_str, d_str = num_part.split("/")
                n = int(n_str) if n_str not in ("", "+", "-") else (1 if n_str != "-" else -1)
                coef += Fraction(n, int(d_str))

            else:
                # Form: 2x, -x, x, +x
                if num_part in ("", "+"):
                    coef += Fraction(1)
                elif num_part == "-":
                    coef += Fraction(-1)
                else:
                    coef += Fraction(num_part)
        else:
            # Pure numeric constant
            if "/" in term:
                n_str, d_str = term.split("/")
                const += Fraction(int(n_str), int(d_str))
            else:
                const += Fraction(term)

    return coef, const


def solve_linear_equation(equation_str):
    """
    Solve a simple one-variable linear equation (ax + b = cx + d).

    Returns a result dict on success, or None if the equation is unsupported
    or cannot be parsed.
    """
    eq = equation_str.strip().replace("−", "-")

    if eq.count("=") != 1:
        return None

    left_str, right_str = eq.split("=")

    try:
        left = parse_side(left_str)
        right = parse_side(right_str)
    except Exception:
        return None

    if left is None or right is None:
        return None

    lc, lk = left   # left coefficient, left constant
    rc, rk = right  # right coefficient, right constant

    # (lc)x + lk = (rc)x + rk
    # → (lc - rc)x = rk - lk
    net_coef = lc - rc
    net_const = rk - lk

    if net_coef == 0:
        # Either 0 = 0 (infinite solutions) or contradiction — skip both
        return None

    x = net_const / net_coef

    return {
        "equation": equation_str.strip(),
        "lc": lc, "lk": lk,
        "rc": rc, "rk": rk,
        "net_coef": net_coef,
        "net_const": net_const,
        "x": x,
    }


# ── Equation extractor ─────────────────────────────────────────────────────

# Matches a simple equation like "2x + 4 = 10" inside free-form text.
# Allows digits, x, basic operators, spaces, and one '='.
_EQ_RE = re.compile(r'[\dx+\-*/\s./]+=[+\-\s\d.x*/]+')


def extract_equation(text):
    """
    Try to find a linear equation containing 'x' in `text`.
    Returns the equation string or None.
    """
    match = _EQ_RE.search(text)
    if not match:
        return None
    candidate = match.group(0).strip()
    if "x" not in candidate:
        return None
    return candidate


# ── Uzbek step-by-step answer builder ──────────────────────────────────────

def build_math_answer(question):
    """
    Try to extract and solve a linear equation from the question.
    Returns a formatted Uzbek step-by-step string, or None to signal fallback.
    """
    eq_str = extract_equation(question)
    if eq_str is None:
        return None

    result = solve_linear_equation(eq_str)
    if result is None:
        return None

    lc  = result["lc"]
    lk  = result["lk"]
    rc  = result["rc"]
    rk  = result["rk"]
    nc  = result["net_coef"]
    nk  = result["net_const"]
    x   = result["x"]
    eq  = result["equation"]

    lines = []
    lines.append(f"📘 Fan: Matematika\n")
    lines.append(f"Berilgan tenglama:  {eq}\n")

    # ── Step 1: write out both sides clearly ──────────────────────────────
    lines.append("1-qadam: Tenglamaning chap va o'ng tomonlarini yozamiz.")

    def side_str(coef, const):
        """Human-readable representation of  coef·x + const."""
        parts = []
        if coef != 0:
            parts.append(f"{fmt(coef)}x" if coef != 1 else "x")
        if const != 0:
            parts.append(fmt(const) if const < 0 else f"+ {fmt(const)}")
        return " ".join(parts) if parts else "0"

    lines.append(f"   Chap tomon:  {side_str(lc, lk)}")
    lines.append(f"   O'ng tomon:  {side_str(rc, rk)}\n")

    # ── Step 2: move x-terms left, constants right ────────────────────────
    lines.append("2-qadam: x bo'lgan hadlarni chap tomonga,")
    lines.append("         sonlarni o'ng tomonga o'tkazamiz.\n")

    # Show what moves across the '='
    moves = []
    if lk != 0:
        moves.append(f"{fmt(-lk)} (chap tomondagi {fmt(lk)} o'ng tomonga o'tadi)")
    if rc != 0:
        moves.append(f"{fmt(-rc)}x (o'ng tomondagi {fmt(rc)}x chap tomonga o'tadi)")
    if moves:
        for m in moves:
            lines.append(f"   → {m}")
        lines.append("")

    lines.append(f"   Natija:  {fmt(nc)}x = {fmt(nk)}\n")

    # ── Step 3: divide both sides ─────────────────────────────────────────
    lines.append(f"3-qadam: Ikki tarafni ham {fmt(nc)} ga bo'lamiz.")
    lines.append(f"   {fmt(nc)}x ÷ {fmt(nc)} = {fmt(nk)} ÷ {fmt(nc)}")
    lines.append(f"\nDemak,  x = {fmt(x)}\n")

    # ── Step 4: verification ──────────────────────────────────────────────
    left_val  = lc * x + lk
    right_val = rc * x + rk
    lines.append("Tekshirish: x qiymatini tenglamaga qo'yamiz.")
    lines.append(f"   Chap tomon  = {fmt(left_val)}")
    lines.append(f"   O'ng tomon  = {fmt(right_val)}")

    if left_val == right_val:
        lines.append("\n✅ Ikkala tomon teng — javob to'g'ri!")
    else:
        lines.append("\n⚠️ Tekshirishda farq chiqdi — qayta ko'ring.")

    return "\n".join(lines)


# ── Subject answer dispatcher ──────────────────────────────────────────────

def generate_answer(subject, question):
    """
    Return an answer string for the given subject and question.
    For Matematika, tries real solving first; falls back to a demo template.
    Other subjects always return their demo template.
    """
    subject_lower = subject.lower()
    q_lower = question.lower()

    # ── Matematika ─────────────────────────────────────────────────────────
    if subject_lower == "matematika":
        real_answer = build_math_answer(question)
        if real_answer:
            return real_answer

        # Demo fallback when equation cannot be parsed/solved
        return (
            f'📘 Fan: Matematika\n\n'
            f'1. Qisqa tushuntirish:\n'
            f'Siz matematik savol yubordingiz: "{question}"\n\n'
            f'2. Bosqichma-bosqich yechim:\n'
            f'- Avval berilgan ifodani yoki tenglamani diqqat bilan o\'qiymiz.\n'
            f'- Noma\'lum son bo\'lsa, uni ajratishga harakat qilamiz.\n'
            f'- Kerakli amallarni ketma-ket bajaramiz.\n'
            f'- Yakunda javobni tekshirib chiqamiz.\n\n'
            f'3. Yakuniy javob:\n'
            f'Bu hozir demo rejimida. Keyinchalik bu yerda haqiqiy AI matematik yechim beradi.'
        )

    # ── Ingliz tili ────────────────────────────────────────────────────────
    elif subject_lower == "ingliz tili":
        return (
            f'📗 Fan: Ingliz tili\n\n'
            f'1. Qisqa tushuntirish:\n'
            f'Siz ingliz tili bo\'yicha savol yubordingiz: "{question}"\n\n'
            f'2. Bosqichma-bosqich yechim:\n'
            f'- Avval gap yoki so\'zning ma\'nosini aniqlaymiz.\n'
            f'- Grammatik xatolar bo\'lsa, tuzatamiz.\n'
            f'- To\'g\'ri variantni ko\'rsatamiz.\n'
            f'- Kerak bo\'lsa tarjima ham beramiz.\n\n'
            f'3. Yakuniy javob:\n'
            f'Bu hozir demo rejimida. Keyinchalik bu yerda haqiqiy AI grammar va tarjima yordamchisi ishlaydi.'
        )

    # ── Fizika ─────────────────────────────────────────────────────────────
    elif subject_lower == "fizika":
        return (
            f'📙 Fan: Fizika\n\n'
            f'1. Qisqa tushuntirish:\n'
            f'Siz fizika savolini yubordingiz: "{question}"\n\n'
            f'2. Bosqichma-bosqich yechim:\n'
            f'- Berilgan kattaliklarni ajratamiz.\n'
            f'- Mos formulani topamiz.\n'
            f'- Qiymatlarni formulaga qo\'yamiz.\n'
            f'- Natijani izoh bilan chiqaramiz.\n\n'
            f'3. Yakuniy javob:\n'
            f'Bu hozir demo rejimida. Keyinchalik bu yerda haqiqiy AI fizik masalalarni yechadi.'
        )

    # ── General / unknown subject ──────────────────────────────────────────
    else:
        # Try to guess the likely subject from keywords in the question
        if any(w in q_lower for w in ["yech", "tenglama", "x =", "hisobla", "+", "-", "*", "/"]):
            detected = "Matematika"
        elif any(w in q_lower for w in ["translate", "tarjima", "grammar", "english", "sentence"]):
            detected = "Ingliz tili"
        elif any(w in q_lower for w in ["tezlik", "massa", "kuch", "fizika", "motion", "acceleration"]):
            detected = "Fizika"
        else:
            detected = "Umumiy"

        return (
            f'📕 Fan: {detected}\n\n'
            f'1. Qisqa tushuntirish:\n'
            f'Sizning savolingiz: "{question}"\n\n'
            f'2. Bosqichma-bosqich yechim:\n'
            f'- Savol mazmuni tahlil qilinadi.\n'
            f'- Asosiy tushunchalar ajratiladi.\n'
            f'- Sodda tilda tushuntirish beriladi.\n'
            f'- Yakunda xulosa chiqariladi.\n\n'
            f'3. Yakuniy javob:\n'
            f'Ilova ishlayapti. Hozir demo rejimida. Keyinchalik bu yerda haqiqiy AI javobi chiqadi.'
        )


# ── Route ──────────────────────────────────────────────────────────────────

@app.route("/ask", methods=["POST"])
def ask():
    data = request.get_json()

    subject = data.get("subject", "Umumiy").strip()
    user_question = data.get("question", "").strip()

    if not user_question:
        return jsonify({"error": "Iltimos, savol kiriting."}), 400

    answer = generate_answer(subject, user_question)

    return jsonify({
        "subject": subject,
        "question": user_question,
        "answer": answer,
    })


if __name__ == "__main__":
    app.run(debug=True)
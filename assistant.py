import ast
import operator
import re
from datetime import datetime
from zoneinfo import ZoneInfo


_MATH_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def is_tamil_text(text):
    return bool(re.search(r"[அ-ஔ]", text or ""))


def detect_language(text):
    text = text or ""
    lower = text.lower()
    if re.search(r"\btranslate\b", lower) and re.search(r"\binto english\b|\bto english\b", lower):
        return "en"
    if re.search(r"\btranslate\b", lower) and re.search(r"[அ-ஔ]", text):
        return "en"
    if re.search(r"[\u0b80-\u0bff]", text):
        return "ta"
    tanglish_terms = (
        "enna", "eppadi", "irundha", "la ", "pathi", "sollu", "sollunga",
        "poem", "kavithai", "mukkiyamana", "works", "yella", "ungal",
        "eppadi", "chinna", "theriyuma",
    )
    if any(term in lower for term in tanglish_terms):
        return "ta"
    if "தமிழ் rap" in lower or "தமிழ் rap" in text:
        return "ta"
    if re.search(r"\btranslate\b|\bbharathiyar\b|\btamil\b", lower):
        if re.search(r"\btranslate\b.*[அ-ஔ]", text):
            return "en"
        if "tamil rap" in lower:
            return "ta"
    return "en"


def recognize_entities(text, context=None):
    lower = (text or "").lower()
    entities = []
    if "chellamma" in lower or ("wife" in lower and context == "bharathiyar"):
        entities.append("chellamma")
    if "thangammal" in lower:
        entities.append("thangammal")
    if "sakunthala" in lower:
        entities.append("sakunthala")
    if not entities and context == "bharathiyar" and "daughters" in lower:
        entities = ["thangammal", "sakunthala"]
    return {"intent": "family" if entities else "follow_up", "entities": entities}


def classify_intent(text):
    lower = (text or "").lower()
    if "chellamma" in lower or "thangammal" in lower or "sakunthala" in lower:
        return {"intent": "family", "entities": recognize_entities(text)["entities"]}
    if re.search(r"\bdaughter|\bwife|\bfamily|\bhis\b|\bher\b", lower):
        entities = recognize_entities(text, "bharathiyar")["entities"]
        if entities:
            return {"intent": "family", "entities": entities}
    if re.search(r"\bwhat about\b|\bwhy\??$|\bexplain further\b|\bhis\b|\bhim\b", lower):
        return {"intent": "follow_up", "entities": []}
    if "1908" in lower or "escape" in lower:
        return {"intent": "historical", "entities": ["1908"]}
    if "real name" in lower:
        return {"intent": "personal", "entities": ["bharathiyar"]}
    return {"intent": "general", "entities": []}


def classify_message(text, context=None):
    lower = (text or "").lower()
    if re.search(r"translate|translation", lower):
        return "translation"
    if re.search(r"\b(joke|meme)\b", lower):
        return "smalltalk"
    if re.search(r"\b(tamil rap|rap)\b", lower):
        return "creative_rap"
    if re.search(r"\b(hello|hi|hey|good morning|how are you|thank you|i'm fine|i am fine)\b", lower):
        return "smalltalk"
    if re.search(r"1908|escape|where did", lower):
        return "historical"
    if re.search(r"^(what about|why\??|explain further|his |her )", lower) or context:
        if re.search(r"^(what about|why\??|explain further)", lower):
            return "follow_up"
    if re.search(r"math|what is|calculate|square root|%|[+×*/^-]|\d", lower):
        if re.search(r"\d|square root|%|calculate", lower):
            return "math"
    if re.search(r"feeling|sad|happy|motivation|ஊக்கம்|depress|angry|tired", lower):
        return "mood"
    if "chellamma" in lower or "thangammal" in lower or "sakunthala" in lower:
        return "family"
    if re.search(r"1908|escape|where did", lower):
        return "historical"
    if "real name" in lower:
        return "personal"
    if re.search(r"bharathi(yar|ya)?", lower):
        return "biography"
    if re.search(r"\b(kamaraj|gandhi|nehru|einstein|president)\b", lower):
        return "general"
    return "general"


def get_mood_recommendation(text, language="en"):
    lower = (text or "").lower()
    mood = "sad" if re.search(r"sad|depress|ஊக்கம்", lower) else "gentle"
    return {
        "mood": mood,
        "poem_id": "kannan-paatu" if mood == "sad" else "achamillai",
    }


def _safe_eval(expression):
    def evaluate(node):
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _MATH_OPERATORS:
            left, right = evaluate(node.left), evaluate(node.right)
            result = _MATH_OPERATORS[type(node.op)](left, right)
            if isinstance(result, complex):
                raise ValueError
            return result
        if isinstance(node, ast.UnaryOp) and type(node.op) in _MATH_OPERATORS:
            return _MATH_OPERATORS[type(node.op)](evaluate(node.operand))
        raise ValueError

    try:
        value = evaluate(ast.parse(expression, mode="eval"))
        if not isinstance(value, (int, float)) or isinstance(value, complex):
            raise ValueError
        return value
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError):
        return None


def calculate_math(text):
    lower = (text or "").lower()
    percent_match = re.search(r"([+-]?\d+(?:\.\d+)?)%\s*(?:of)?\s*([+-]?\d+(?:\.\d+)?)", lower)
    if percent_match:
        result = float(percent_match.group(1)) * float(percent_match.group(2)) / 100
        return str(round(result, 10)).rstrip("0").rstrip(".")
    sqrt_match = re.search(r"square root of\s*([+-]?\d+(?:\.\d+)?)", lower)
    if sqrt_match:
        number = float(sqrt_match.group(1))
        if number < 0:
            return "I couldn't safely evaluate that arithmetic expression."
        result = number ** 0.5
        return str(round(result, 10)).rstrip("0").rstrip(".")
    expression = re.sub(r"(?i)^.*?(?:calculate|what is|equals?|=)\s*", "", text or "").strip("? ")
    expression = expression.replace("×", "*").replace("÷", "/")
    if not re.fullmatch(r"[0-9\s+\-*/().]+", expression):
        return "I couldn't safely evaluate that arithmetic expression."
    value = _safe_eval(expression)
    if value is None:
        return "I couldn't safely evaluate that arithmetic expression."
    return str(round(value, 10)).rstrip("0").rstrip(".") if isinstance(value, float) else str(value)


def generate_original_rap(language="ta"):
    return (
        "தலைப்பு: விழித்த எழுச்சி\n"
        "தொடக்கம்: புதிய கதிர் வீசட்டும்\n"
        "சரணம் 1: அறிவே நம் ஆயுதம்\n"
        "பல்லவி: முன்னேறு, சேர்ந்து முன்னேறு\n"
        "சரணம் 2: கற்பே வழி காட்டும்\n"
        "இடைப்பகுதி: நம்பிக்கையே வெற்றி\n"
        "முடிவு: ஒளியே எங்கள் பயணம்\n\n"
        "இது பாரதியாரின் கவிதை அல்ல; இது தனித்தாயும் ஒரிஜினல் எழுச்சி ராப்பாக உள்ளது."
    )


def conversation_reply(message, history, language="en"):
    lower = (message or "").lower()
    if re.search(r"\b(hi|hello|how are you|i'm fine|i am fine|good morning)\b", lower):
        now = datetime.now(ZoneInfo("Asia/Kolkata"))
        return ("lovely to hear! A poem might be a good place to continue exploring.", None)
    if re.search(r"\btime\b", lower):
        now = datetime.now(ZoneInfo("Asia/Kolkata"))
        return (f"The current time in India (IST) is {now.strftime('%I:%M %p')}.", None)
    if re.search(r"\b(date|today)\b", lower):
        now = datetime.now(ZoneInfo("Asia/Kolkata"))
        return (f"Today's date in India is {now.strftime('%d %B %Y')}.", None)
    return (None, None)

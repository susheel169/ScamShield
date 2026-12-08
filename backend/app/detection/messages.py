"""Small contextual lexicons. All evidence describes matched patterns without user text."""

import re
import unicodedata
from .contracts import Analysis


def normalize(text):
    t = unicodedata.normalize("NFKC", text)
    return " ".join(
        "".join(c for c in t if unicodedata.category(c) != "Cf").casefold().split()
    )


SECRET = r"\b(?:otp|pin|cvv|password|one[- ]time (?:code|passcode|password)|verification code)\b|ओटीपी|पिन|पासवर्ड|ఓటీపీ|ఓటిపి|పిన్|పాస్‌వర్డ్|పాస్వర్డ్"
ASK = r"\b(?:send|share|tell|provide|reply with|disclose|forward|batao|bhejo|pampu|cheppandi)\b|बताएं|बताइए|भेजें|भेजो|साझा करें|बताओ|పంపండి|చెప్పండి|తెలియజేయండి"
PAY = r"\b(?:pay|transfer|send money|deposit|remit|payment required|भुगतान)\b|पैसे भेज|भुगतान करें|చెల్లించ|డబ్బు పంప"
URGENCY = r"\b(?:urgent(?:ly)?|immediately|today only|within \d+ (?:hours?|minutes?)|last chance|act now|abhi|turant)\b|तुरंत|अभी|तुरन्त|వెంటనే|తక్షణం"
CREDENTIAL_CONTEXT = (
    "Verify through the official app or a phone number you already trust."
)


def has(pattern, text):
    return re.search(pattern, text, re.I) is not None


def warning_clause(text):
    return has(
        r"\b(?:never (?:share|send|tell|ask|pay)|(?:do not|don['’]t) (?:ever )?(?:share|send|tell|pay|disclose)|will never|no (?:registration|interview|processing) fee|fee (?:is )?(?:waived|not required))\b|साझा न करें|मत भेज|नहीं मांग|शेयर न करें|పంచుకోవద్దు|చెప్పవద్దు|పంపవద్దు|చెల్లించవద్దు",
        text,
    )


def inspect_text(text, case: Analysis):
    t = normalize(text)
    clauses = [
        c.strip()
        for c in re.split(r"[.!?।;\n]+|\b(?:but|however)\b", t)
        if c.strip() and not warning_clause(c)
    ]
    active = " . ".join(clauses)
    case.assessable |= len(t) >= 12 and sum(c.isalpha() for c in t) >= 5

    def add(code, family, level, title, why, fact, action=CREDENTIAL_CONTEXT):
        case.add(
            code,
            "Social engineering",
            family,
            level,
            title,
            why,
            fact,
            action,
            detector="message",
        )

    if any(has(SECRET, c) and has(ASK, c) for c in clauses):
        add(
            "text.secret",
            "credentials",
            "critical",
            "Request to disclose a secret",
            "A sender requesting a private code or password could take control of an account.",
            "A disclosure verb and a private credential term occur in the same clause.",
            "Keep codes private and contact the service independently.",
        )
    if has(r"\bkyc\b|केवाईसी|కేవైసీ", active) and has(
        r"\b(?:block|suspend|freeze|close|disable|expire)\w*|बंद|ब्लॉक|రద్దు|బ్లాక్", active
    ):
        add(
            "text.kyc",
            "coercion",
            "strong",
            "KYC suspension pressure",
            "A KYC demand was paired with a threat to account access.",
            "Identity-verification wording and an account restriction were detected.",
        )
    if has(r"\b(?:parcel|shipment|courier|delivery)\b|पार्सल|పార్సిల్", active) and has(
        PAY, active
    ):
        add(
            "text.parcel",
            "payment",
            "strong",
            "Delivery payment demand",
            "Unsolicited delivery charges can divert payments.",
            "Delivery language appears with a payment request.",
            "Check tracking through the carrier's independently located app.",
        )
    if has(
        r"\b(?:lottery|prize|jackpot|winner|winnings|reward)\b|इनाम|లాటరీ", active
    ) and has(r"\b(?:fee|pay|claim|deposit|transfer)\b|भुगतान|చెల్లించ", active):
        add(
            "text.prize",
            "advance_fee",
            "strong",
            "Payment or claim attached to a prize",
            "An unexpected prize with an action requirement needs independent verification.",
            "A reward claim and a fee or claim instruction occur together.",
        )
    if has(r"electricity|power supply|बिजली|విద్యుత్", active) and has(
        r"disconnect|cut off|काट|कनेक्शन कट|నిలిపి|కట్", active
    ):
        add(
            "text.power",
            "coercion",
            "strong",
            "Utility shutoff threat",
            "A disconnection claim may pressure a rushed response.",
            "Utility and disconnection terms occur together.",
            "Check the balance in the utility's official account.",
        )
    if has(URGENCY, active) and has(PAY, active):
        add(
            "text.urgent_pay",
            "coercion",
            "strong",
            "Time pressure on a payment",
            "Pressure can discourage verification before money moves.",
            "Urgency and a payment instruction occur together.",
            "Pause and verify the request with the intended recipient.",
        )
    if has(
        r"guaranteed (?:returns?|profit)|double your money|risk[- ]free (?:profit|investment)|पैसे दोगुने|రెట్టింపు",
        active,
    ) and has(r"invest|return|money|deposit|पैस|డబ్బు", active):
        add(
            "text.invest",
            "investment",
            "strong",
            "Guaranteed investment outcome",
            "Promises of effortless or guaranteed returns need independent verification.",
            "An investment or money claim accompanies a guaranteed gain.",
        )
    if has(
        r"new (?:number|phone)|pretend|from (?:the )?(?:bank support|fraud department)|this is (?:your boss|the ceo)",
        active,
    ) and has(r"transfer|payment|gift card|send money", active):
        add(
            "text.identity",
            "impersonation",
            "strong",
            "Authority claim and money request",
            "A claimed familiar identity is asking for a transfer.",
            "An identity-change or authority cue coincides with a payment request.",
        )
    if has(
        r"(?:new|changed|updated|revised) (?:bank |payment )?(?:account|payment details|bank details)|redirect (?:the )?payment",
        active,
    ) and has(r"invoice|wire|transfer|pay", active):
        add(
            "text.redirect",
            "payment",
            "strong",
            "Payment destination change",
            "An invoice or transfer redirects payment details.",
            "Changed destination and settlement instructions appear together.",
            "Call a known contact using previously held details.",
        )
    case.check(
        "Message rules",
        "checked",
        "Checked English patterns and selected Hindi, Telugu and transliterated phrases.",
    )
    if any("\u0900" <= c <= "\u097f" or "\u0c00" <= c <= "\u0c7f" for c in t):
        case.limit(
            "Hindi and Telugu support covers selected phrases. Independent multilingual model accuracy has not been measured."
        )
    return active


def recruitment(text, case):
    t = normalize(text)
    active = " . ".join(c for c in re.split(r"[.!?।;\n]+|\b(?:but|however)\b", t) if not warning_clause(c))

    def add(code, family, level, title, reason, evidence):
        case.add(
            code,
            "Recruitment",
            family,
            level,
            title,
            reason,
            evidence,
            "Check the vacancy on the employer's careers page and call HR using an independently sourced number.",
            detector="job",
        )

    if has(
        r"\b(?:registration|interview|application|onboarding|training|processing) (?:fee|charge)|(?:refundable )?security deposit|refundable deposit|रजिस्ट्रेशन फीस|రిజిస్ట్రేషన్ ఫీజు",
        active,
    ) and has(PAY + r"|required|mandatory|refundable|must|fee of|fee is", active):
        add(
            "job.fee",
            "advance_fee",
            "strong",
            "Upfront recruitment payment",
            "A fee or deposit is tied to a recruitment step.",
            "Recruitment fee language includes a payment or obligation.",
        )
    if has(
        r"guaranteed (?:job|placement|selection)|100\s*%\s*(?:job|placement|selection)|selection guaranteed|without (?:an? )?interview",
        active,
    ):
        add(
            "job.guarantee",
            "promise",
            "strong",
            "Guaranteed selection",
            "Unconditional selection claims remove normal hiring checks.",
            "The offer promises selection or explicitly bypasses an interview.",
        )
    if has(r"(?:lakh|lakhs|crore|[₹$]\s*[\d,]{5,})", active) and has(
        r"no experience|no skills|(?:one|1|two|2) hours? (?:a|per) day|easy work",
        active,
    ):
        add(
            "job.salary",
            "promise",
            "caution",
            "Pay claim with minimal requirements",
            "High compensation paired with minimal work deserves a check against the actual role.",
            "A substantial pay claim occurs with unusually low stated requirements.",
        )
    if has(r"aadhaar|aadhar|passport|pan card", active) and has(
        r"before (?:the )?interview|whatsapp|telegram|immediately", active
    ):
        add(
            "job.id",
            "identity",
            "caution",
            "Early identity-document request",
            "An ID request is combined with early timing or informal delivery.",
            "Document names coincide with an early or informal submission channel.",
        )
    if has(
        r"(?:telegram|whatsapp) only|only (?:on |via )?(?:telegram|whatsapp)", active
    ) or has(r"[\w.+-]+@(?:gmail|yahoo|outlook)\.com", t):
        add(
            "job.channel",
            "identity",
            "info",
            "Recruiter identity needs confirmation",
            "A personal or chat contact cannot establish an employer's identity.",
            "An informal contact channel appears in the offer.",
        )
    if has(URGENCY, active) and has(r"offer|joining|vacancy|selection", active):
        add(
            "job.pressure",
            "coercion",
            "caution",
            "Short recruitment deadline",
            "Time pressure can discourage a vacancy check.",
            "An urgent deadline accompanies recruitment wording.",
        )
    case.check(
        "Recruitment rules",
        "checked",
        "Checked payment conditions, promises, identity requests and contact context.",
    )

import re
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qsl, urlsplit
from .messages import has, normalize, warning_clause

VPA = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{1,127}@[a-zA-Z][a-zA-Z0-9-]{1,63}")
URI = re.compile(r"upi://[^\s<>\x22\x27]{1,2048}", re.I)
ACTION = "Verify the recipient and the transaction in your own payment app."


def masked(vpa):
    user, handle = vpa.split("@", 1)
    return user[0] + "•••@" + handle[:1] + "•••"


def inspect_payment(text, case):
    value = text.strip()
    t = normalize(value)
    active = " . ".join(c for c in re.split(r"[.!?।;\n]+", t) if not warning_clause(c))

    def emit(code, level, title, why, evidence, family="payment"):
        case.add(
            code,
            "Payments",
            family,
            level,
            title,
            why,
            evidence,
            ACTION,
            detector="upi",
        )

    if has(
        r"\b(?:refund|receive|cashback|reimbursement)\b|रिफंड|पैसे पाने|రిఫండ్|డబ్బు పొంద",
        active,
    ) and has(
        r"(?:enter|type|send|share|provide|डालें|दर्ज|నమోదు|ఎంటర్).{0,30}(?:pin|otp|पिन|ఓటీపీ|పిన్)|(?:pin|otp|पिन|పిన్).{0,18}(?:डालें|నమోదు|ఎంటర్)",
        active,
    ):
        emit(
            "upi.receive_pin",
            "critical",
            "Credential requested to receive money",
            "A claimed refund or incoming payment is tied to entering a PIN or code.",
            "Receipt/refund wording includes a credential-entry instruction.",
            "credentials",
        )
    if has(r"refund|receive money|cashback|रिफंड|రిఫండ్", active) and has(
        r"approve|accept|scan (?:the |this )?qr|collect request", active
    ):
        emit(
            "upi.collect",
            "strong",
            "Incoming-money claim asks for approval",
            "Approving a collect request can authorise money leaving the account.",
            "A refund or receipt is linked to approval or QR scanning.",
        )
    if has(r"screenshot|screen shot|payment proof", active) and has(
        r"paid|payment|credited|release|dispatch|sent", active
    ):
        emit(
            "upi.screenshot",
            "info",
            "Payment proof needs a ledger check",
            "A screenshot cannot confirm payment settlement.",
            "Payment confirmation is claimed through an image.",
        )
    matches = URI.findall(value)
    if value.lower().startswith("upi:") and not matches:
        case.check("Payment structure", "limited", "Malformed UPI URI.")
        return
    for raw in matches[:3]:
        try:
            p = urlsplit(raw)
            if p.netloc.lower() != "pay" or p.path not in {"", "/"} or p.fragment:
                raise ValueError()
            pairs = parse_qsl(
                p.query, keep_blank_values=True, max_num_fields=24, strict_parsing=True
            )
            params = {k.lower(): v for k, v in pairs}
            if len(params) != len(pairs):
                raise ValueError()
            if not VPA.fullmatch(params.get("pa", "")):
                raise ValueError()
            if "am" in params:
                if (
                    not re.fullmatch(r"\d{1,10}(?:\.\d{1,2})?", params["am"])
                    or Decimal(params["am"]) <= 0
                ):
                    raise ValueError()
            if params.get("cu", "INR") != "INR":
                raise ValueError()
            case.assessable = True
            case.display.append("Payment destination: " + masked(params["pa"]))
            if "am" in params:
                case.display.append("The URI specifies a payment amount.")
        except (ValueError, InvalidOperation):
            emit(
                "upi.structure",
                "caution",
                "Unexpected payment URI structure",
                "The recipient, amount, currency, action or parameter set could not be interpreted unambiguously.",
                "Standard UPI pay fields failed structural validation.",
            )
    if VPA.fullmatch(value):
        case.display.append("Payment destination: " + masked(value))
        case.assessable = True
    case.check(
        "Payment structure",
        "checked",
        "Checked standard UPI pay fields and contextual payment claims.",
    )
    case.limit(
        "A valid UPI address or QR does not verify ownership, recipient identity, account balance or settlement."
    )

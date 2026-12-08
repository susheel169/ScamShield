from email import policy
from email.parser import BytesParser
from email.utils import getaddresses
from html.parser import HTMLParser
import re
from .urls import BRANDS, suffixes


class VisibleHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.links = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "head"}:
            self.hidden += 1
        if tag == "a" and not self.hidden and len(self.links) < 8:
            href = dict(attrs).get("href", "") or ""
            if href.lower().startswith(("http://", "https://")):
                self.links.append(href[:4096])

    def handle_endtag(self, tag):
        if tag in {"script", "style", "head"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def extract_email(raw, case):
    if not re.search(
        rb"(?im)^(?:from|to|subject|reply-to|mime-version|content-type|authentication-results):",
        raw[:16384],
    ):
        case.check("Email headers", "off", "No message headers were supplied.")
        plain = raw.decode("utf-8", errors="replace")
        if re.search(r"<(?:html|body|a\s|script|img\s)", plain, re.I):
            view = VisibleHTML()
            view.feed(plain)
            return " ".join(view.text + view.links)[:12000]
        return plain[:12000]
    if raw.lower().count(b"content-type:") > 60 or raw.count(b"\n--") > 120:
        case.check(
            "MIME parts", "limited", "The message exceeds the MIME complexity limit."
        )
        return ""
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw)
        senders = getaddresses(msg.get_all("From", []))
        replies = getaddresses(msg.get_all("Reply-To", []))

        def domain(entry):
            address = entry[1].rsplit("@", 1)[-1].lower()
            return suffixes(address).top_domain_under_public_suffix or address

        if senders and replies and domain(senders[0]) != domain(replies[0]):
            case.add(
                "email.reply",
                "Email identity",
                "sender",
                "caution",
                "Reply destination differs",
                "Replies go to a different registrable domain from the visible sender.",
                "From and Reply-To domains differ.",
                "Verify the reply address using a trusted directory.",
                detector="email",
            )
        if senders:
            display = senders[0][0].casefold()
            if any(
                re.search(r"\b" + name + r"\b", display)
                and domain(senders[0]) not in domains
                for name, domains in BRANDS.items()
            ):
                case.add(
                    "email.brand",
                    "Email identity",
                    "sender",
                    "strong",
                    "Display name and domain differ",
                    "A tracked brand appears in the display name outside known domains.",
                    "A brand label and sender domain do not align.",
                    "Contact the organisation independently.",
                    detector="email",
                )
        if msg.get("Authentication-Results"):
            case.check(
                "Email authentication",
                "limited",
                "Authentication-Results is present but its provenance is untrusted.",
            )
        else:
            case.check(
                "Email authentication",
                "off",
                "Trusted mail-server authentication evidence was not supplied.",
            )
        case.limit(
            "Pasted or uploaded headers cannot independently verify SPF, DKIM or DMARC."
        )
        chunks = [str(msg.get("Subject", ""))]
        stack = [(msg, 0)]
        count = 0
        while stack and count < 30:
            part, depth = stack.pop()
            count += 1
            if (
                depth > 8
                or part.get_content_disposition() == "attachment"
                or part.get_filename()
                or part.get_content_maintype() == "message"
            ):
                continue
            if part.is_multipart():
                stack.extend(
                    (p, depth + 1) for p in reversed(list(part.iter_parts())[:30])
                )
                continue
            kind = part.get_content_type()
            if kind not in {"text/plain", "text/html"}:
                continue
            body = part.get_content()[:12000]
            if kind == "text/html":
                view = VisibleHTML()
                view.feed(body)
                chunks.extend(view.text + view.links)
            else:
                chunks.append(body)
        if stack:
            case.check(
                "MIME parts", "limited", "Part inspection reached the bounded limit."
            )
        case.check(
            "Email parser",
            "checked",
            "Read bounded text parts; ignored attachments and remote resources.",
        )
        return " ".join(chunks)[:12000]
    except (
        ValueError,
        TypeError,
        UnicodeError,
        LookupError,
        RecursionError,
        IndexError,
    ):
        case.check(
            "Email parser", "unavailable", "The message could not be safely parsed."
        )
        return ""

from app.detection.contracts import Analysis


def test_independent_evidence_and_incomplete_results():
    case = Analysis("message")
    assert case.finish().verdict == "insufficient"
    case.assessable = True
    assert case.finish().risk == "low"

    def add(code, family):
        case.add(
            code,
            "Message",
            family,
            "strong",
            "Test finding",
            "Controlled rule test",
            "Synthetic indicator",
            "Verify.",
        )

    add("a", "money")
    add("b", "money")
    add("a", "money")
    assert case.finish().risk == "medium" and len(case.finish().findings) == 2
    case.check("Optional enrichment", "unavailable", "Timed out.")
    assert case.finish().quality == "partial"
    add("c", "identity")
    assert case.finish().risk == "high"


def test_more_than_one_address_does_not_hide_unavailable_checks():
    case = Analysis("message")
    case.assessable = True
    case.check("URL structure", "limited", "One address could not be interpreted.")
    case.check("URL structure", "checked", "Another address was readable.")
    assert (
        case.finish().quality == "partial"
        and "One address" in case.checks["URL structure"].detail
    )

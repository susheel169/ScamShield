"""Run explicitly in the optional training environment."""

from .train import groups_for_sms, prepare


def test_grouped_sms_variants():
    texts = [
        ("Call 123 for tomorrow's appointment at our main office", 0),
        ("Call 456 for tomorrow's appointment at our main office", 0),
        ("Coffee at six?", 0),
    ]
    groups = groups_for_sms(texts)
    assert groups[0] == groups[1] and groups[0] != groups[2]
    rows, split, meta = prepare(
        "sms",
        "ham\tExample text\nspam\tEXAMPLE TEXT\nham\tA different message\nham\tA different message",
    )
    assert (
        len(rows) == 1
        and meta["duplicate_rows"] == 2
        and meta["conflicting_keys_removed"] == 1
    )


def test_domain_partition_and_conflicting_labels():
    csv = "URL,label\nhttps://alpha.example.com/a,1\nhttps://beta.example.com/b,0\nhttps://x.example.org/a,1\nhttps://x.example.org/a,0\ninvalid,0"
    rows, split, meta = prepare("url", csv)
    assert len(rows) == 2 and len(set(split)) == 1 and meta["overlap"] == 0
    assert meta["invalid"] == 1 and meta["conflicting_keys_removed"] == 1

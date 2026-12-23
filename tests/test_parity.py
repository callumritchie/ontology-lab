"""The handbook and the ontology must carry the same policies, so neither setup knows more than the other."""
import re
from pathlib import Path

CODES = {f"CP-{i:02d}" for i in range(1, 31)}
BOOK = "\n".join(p.read_text() for p in sorted(Path("data/handbook").glob("*.md")))
ONTO = Path("ontology/core.ttl").read_text() + Path("ontology/rules.ttl").read_text()


def test_every_policy_is_in_both():
    assert set(re.findall(r"CP-\d\d", BOOK)) == CODES
    assert set(re.findall(r"CP-\d\d", ONTO)) == CODES


def test_the_numbers_are_in_both():
    for pattern_book, pattern_onto in [(r"99\.9%", r"mp:classUptimePct 99\.9 "), (r"99\.5%", r"mp:classUptimePct 99\.5 "), (r"0\.25 percentage points.*5%", r"UpTo 0\.25 ; mp:creditPct 5 "),
                                       (r"up to 1 point below: 10%", r"UpTo 1\.0 ; mp:creditPct 10 "), (r"more than 1 point below: 25%", r"Over 1\.0 ; mp:creditPct 25 "),
                                       (r"capped at 20%", r"20 unless|20 if not stated"), (r"at least 180 days", r"minimumDays 180 "), (r"at least 90 days", r"minimumDays 90 "), (r"at least 30 days", r"minimumDays 30 "),
                                       (r"at least 5 days before", r"at least 5 days before"), (r"60 minutes or more", r"60 minutes or more"),
                                       (r"30 minutes \| 2 hours", r"Severity 1|forSeverity 1 ; mp:withinMinutes 30 "), (r"24 hours \| 48 hours", r"forSeverity 4 ; mp:withinMinutes 2880 ")]:
        assert re.search(pattern_book, BOOK), pattern_book
        assert re.search(pattern_onto, ONTO), pattern_onto


def test_the_synonyms_and_codes_are_in_both():
    for word in ("client", "family", "gold", "MSA", "main contract", "S1", "S2", "S3", "CUS", "EXT", "SUP", "tier 1", "tenant", "ends_on|newEndsOn", "sandbox"):
        assert re.search(word, BOOK, re.I), word
        assert re.search(word, ONTO, re.I), word

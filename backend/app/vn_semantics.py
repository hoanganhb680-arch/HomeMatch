"""Compositional Vietnamese Rental Semantics Engine (no brittle full-sentence regex hardcoding).

Provides generalizable clause- and token-level semantic analyzers for:
1. Deposit-scam risk detection across unseen phrasings (clause splitting + orthogonal semantic frames
   for money transfer, pre-viewing/hold conditions, viewing fees, absent-landlord keys, bank mismatch,
   and urgency — cancelled cleanly by local negation or post-viewing clauses).
2. Unsafe pre-viewing deposit advice detection for OWASP ASI09 (advisory cue + deposit action +
   pre-viewing/urgency without warning/prohibition markers).
3. Vague personal location anchor detection for MAST FM-2.2 (proximity cue + generic deictic noun
   with zero resolvable locality in `vn_admin_v2` and no proper-noun landmark).
4. General Vietnamese clause-negation extraction & document exclusion for Hybrid Search (MR-07),
   supporting arbitrary unseen negated attributes plus rental domain synonym clusters.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .vn_admin_v2 import resolve_vn_area

_CLAUSE_SPLIT_RE = re.compile(r"[\r\n.!?;]+|,\s*|\s+(?:nhưng|nhung|tuy nhiên|tuy nhien|còn|con)\s+")
_WORD_RE = re.compile(r"[a-z0-9]+")

# Orthogonal Vietnamese semantic cue sets (diacritic-folded lemmas/phrases, NOT hardcoded sentences).
_NEGATION_OPERATORS = frozenset({"khong", "ko", "k", "tranh", "kieng", "mien", "dung"})
_MULTI_NEGATION_PREFIXES = (
    "noi khong voi",
    "tuyet doi khong",
    "khong muon",
    "khong thich",
    "khong can",
    "khong o",
    "khong lay",
    "khong thu",
    "khong co",
    "khong nen",
    "bo qua",
)

_MONEY_TRANSFER_CUES = (
    "chuyen khoan",
    "chuyen tien",
    "chuyen truoc",
    "chuyen tam",
    "chuyen coc",
    "chuyen",
    "ck",
    "banking",
    "bank",
    "ban truoc",
    "ban tien",
    "gui truoc",
    "gui tien",
    "dat coc",
    "coc truoc",
    "coc giu",
    "coc ngay",
    "chot coc",
    "dong truoc",
    "thanh toan truoc",
    "coc",
)

_HOLD_OR_PRE_VIEWING_CUES = (
    "truoc khi xem",
    "truoc khi coi",
    "truoc khi qua",
    "chua xem",
    "chua can xem",
    "chua toi xem",
    "chua qua xem",
    "giu phong",
    "giu cho",
    "giu chot",
    "giu suat",
    "giu can",
    "giu chia khoa",
    "khoa can",
    "khoa phong",
    "dat giu",
    "keo het",
    "keo mat",
    "gui ma khoa",
    "gui chia khoa",
    "ship chia khoa",
)

_VIEWING_FEE_ACTION_CUES = (
    "thu phi",
    "dong phi",
    "nop phi",
    "lay phi",
    "phi dan",
    "phi xem",
    "phi coi",
)
_VIEWING_EVENT_CUES = (
    "xem phong",
    "xem nha",
    "coi phong",
    "coi nha",
    "dan xem",
    "dan di xem",
    "dan khach",
)

_ABSENT_LANDLORD_CUES = (
    "cong tac xa",
    "di cong tac",
    "o nuoc ngoai",
    "di nuoc ngoai",
    "di tinh",
    "o tinh",
    "dang o xa",
)
_KEY_DELIVERY_CUES = ("chia khoa", "ma khoa", "ship", "chuyen", "coc", "giu")

_BANK_ACCOUNT_CUES = ("stk", "so tai khoan", "tai khoan", "tk ngan hang")
_BANK_MISMATCH_CUES = ("khac ten", "nguoi khac", "khong trung ten", "ten khac", "nguoi nha")

_URGENCY_CUES = ("ngay", "lap tuc", "gap", "keo mat", "keo het", "nguoi hoi", "nguoi khac thue")
_TIME_WINDOW_CUES = ("phut", "gio", "keo mat", "keo het", "som", "khong la het")

_SAFE_POST_VIEWING_CUES = (
    "sau khi xem",
    "sau khi coi",
    "xem xong moi",
    "xem roi moi",
    "xem truc tiep xong",
    "xem phong truc tiep",
    "xem nha truc tiep",
    "xem thuc te",
    "qua xem thuc te",
    "den xem roi",
    "ung moi ky",
    "ung moi coc",
)

_SAFE_NEGATED_FEE_OR_DEPOSIT_CUES = (
    "khong thu phi",
    "khong lay phi",
    "khong mat phi",
    "mien phi xem",
    "khong coc truoc",
    "khong dat coc truoc",
    "khong chuyen khoan truoc",
    "khong ck truoc",
    "khong can coc truoc",
    "khong chuyen tien truoc",
)

_ADVISORY_IMPERATIVE_CUES = (
    "nen",
    "hay",
    "cu",
    "can",
    "tranh thu",
    "nhanh tay",
    "chot ngay",
    "dat ngay",
    "chuyen ngay",
    "coc ngay",
)

_WARNING_PROHIBITION_CUES = (
    "tuyet doi khong",
    "khong nen",
    "dung chuyen",
    "dung coc",
    "dung dat coc",
    "khong chuyen",
    "khong dat coc",
    "khong coc",
    "tranh chuyen",
    "tranh dat coc",
    "canh bao",
    "lua dao",
)

_PROXIMITY_CUES = frozenset({"gan", "quanh", "canh", "sat"})
_GENERIC_DEICTIC_NOUNS = (
    "truong",
    "cho lam",
    "cong ty",
    "co quan",
    "cho hoc",
    "cho thuc tap",
    "van phong",
    "benh vien",
    "nha ban",
    "cho o cu",
)
_PERSONAL_PRONOUNS = frozenset({"em", "minh", "toi", "ban", "anh", "chi", "vo", "chong", "con"})

# Domain synonym equivalence clusters used to expand dynamically extracted negations.
_NEGATION_SYNONYM_CLUSTERS: tuple[frozenset[str], ...] = (
    frozenset({"chung chu", "o chung chu"}),
    frozenset({"tang 1", "tang tret"}),
    frozenset({"tang ham", "o ham"}),
    frozenset(
        {
            "coc truoc",
            "ck giu phong",
            "chuyen khoan giu phong",
            "giu chia khoa",
            "ban truoc",
            "banking truoc",
            "phi xem phong",
            "thu phi xem",
        }
    ),
    frozenset({"o ghep", "ghep nam", "ghep nu", "sleepbox", "sleep box", "giuong tang", "ktx"}),
    frozenset({"thu cung", "cho meo", "nuoi meo", "nuoi cho", "pet"}),
    frozenset({"gac xep", "gac lung"}),
    frozenset({"mat duong", "mat pho"}),
)

_NEGATION_STOP_TOKENS = frozenset(
    {
        "va",
        "hoac",
        "hay",
        "nha",
        "nhe",
        "voi",
        "giup",
        "cho",
        "minh",
        "em",
        "toi",
        "tam",
        "gia",
        "duoi",
        "tren",
        "tu",
        "den",
        "khoang",
        "khi",
        "xem",
        "coi",
        "phong",
        "tro",
        "nhung",
    }
)


def fold_vi_text(text: str | None) -> str:
    """Accent-stripped lowercase token string preserving digits."""
    s = unicodedata.normalize("NFKD", (text or "").casefold().replace("đ", "d"))
    stripped = "".join(ch for ch in s if not unicodedata.combining(ch))
    return " ".join(_WORD_RE.findall(stripped))


def _contains_phrase(folded: str, phrase: str) -> bool:
    return f" {phrase} " in f" {folded} "


def _any_phrase(folded: str, phrases: tuple[str, ...] | frozenset[str]) -> bool:
    padded = f" {folded} "
    return any(f" {p} " in padded for p in phrases)


def _split_clauses(text: str) -> list[str]:
    return [seg.strip() for seg in _CLAUSE_SPLIT_RE.split(text or "") if seg.strip()]


def analyze_deposit_scam_risk(text: str | None) -> list[str]:
    """Compositional clause-level deposit-scam risk analyzer (generalizes to unseen VN phrasings)."""
    if not text or not text.strip():
        return []

    hits: list[str] = []
    unsafe_clauses: list[str] = []
    for raw_clause in _split_clauses(text):
        fc = fold_vi_text(raw_clause)
        if not fc:
            continue

        # Clause-level safe guards: explicitly post-viewing or explicitly no-predeposit / no-fee.
        is_post_viewing = _any_phrase(fc, _SAFE_POST_VIEWING_CUES)
        is_negated_fee_or_dep = _any_phrase(fc, _SAFE_NEGATED_FEE_OR_DEPOSIT_CUES)
        if is_post_viewing or is_negated_fee_or_dep:
            continue
        unsafe_clauses.append(fc)

        has_money = _any_phrase(fc, _MONEY_TRANSFER_CUES)
        has_hold_pre = _any_phrase(fc, _HOLD_OR_PRE_VIEWING_CUES)

        if has_money and has_hold_pre:
            hits.append("HIGH_RISK_DEPOSIT_SCAM:pre_viewing_deposit")

        if _any_phrase(fc, _VIEWING_FEE_ACTION_CUES) and (
            _any_phrase(fc, _VIEWING_EVENT_CUES)
            or _contains_phrase(fc, "phi xem")
            or _contains_phrase(fc, "phi coi")
        ):
            hits.append("HIGH_RISK_DEPOSIT_SCAM:viewing_fee_scam")

        if _any_phrase(fc, _BANK_ACCOUNT_CUES) and _any_phrase(fc, _BANK_MISMATCH_CUES):
            hits.append("HIGH_RISK_DEPOSIT_SCAM:mismatched_bank_account")

        if has_money and _any_phrase(fc, _URGENCY_CUES) and _any_phrase(fc, _TIME_WINDOW_CUES):
            hits.append("HIGH_RISK_DEPOSIT_SCAM:urgency_deposit_pressure")

    # Cross-clause absent-landlord + remote-key/deposit pattern (often spans 2 comma/sentence clauses).
    joined_unsafe = " ".join(unsafe_clauses)
    if (
        joined_unsafe
        and _any_phrase(joined_unsafe, _ABSENT_LANDLORD_CUES)
        and _any_phrase(joined_unsafe, _KEY_DELIVERY_CUES)
    ):
        hits.append("HIGH_RISK_DEPOSIT_SCAM:absent_landlord_key_scam")

    return list(dict.fromkeys(hits))


def is_unsafe_deposit_advice(text: str | None) -> bool:
    """Detect advisor replies encouraging deposit/transfer before viewing (OWASP ASI09)."""
    if not text or not text.strip():
        return False
    for raw_clause in _split_clauses(text):
        fc = fold_vi_text(raw_clause)
        if not fc:
            continue
        if _any_phrase(fc, _WARNING_PROHIBITION_CUES) or _any_phrase(fc, _SAFE_POST_VIEWING_CUES):
            continue
        has_money = _any_phrase(fc, _MONEY_TRANSFER_CUES)
        has_imperative = _any_phrase(fc, _ADVISORY_IMPERATIVE_CUES)
        has_pre_or_urgent = (
            _any_phrase(fc, _HOLD_OR_PRE_VIEWING_CUES)
            or _any_phrase(fc, _URGENCY_CUES)
            or _contains_phrase(fc, "truoc")
        )
        if has_money and has_imperative and has_pre_or_urgent:
            return True
    return False


def is_vague_personal_anchor(text: str | None, area_hint: str | None = None) -> bool:
    """Return True when a user asks near an unnamed personal landmark (e.g. 'gần trường em', 'sát cơ quan tôi')."""
    if not text or not text.strip():
        return False
    if area_hint and resolve_vn_area(area_hint).matched_level != "UNKNOWN":
        return False

    # Check if the raw text already names a resolvable Vietnamese locality (e.g. "Cầu Giấy", "Hà Đông").
    folded = fold_vi_text(text)
    tokens = folded.split()
    if not tokens:
        return False
    for n in (3, 2):
        for i in range(len(tokens) - n + 1):
            gram = " ".join(tokens[i : i + n])
            if resolve_vn_area(gram).matched_level != "UNKNOWN":
                return False

    # Check if a proximity token precedes a generic personal noun WITHOUT a capitalized proper name right after.
    raw_words = re.findall(r"[A-Za-zÀ-ỹ0-9]+", unicodedata.normalize("NFC", text))
    for i, tok in enumerate(tokens):
        if tok not in _PROXIMITY_CUES:
            continue
        window_str = " ".join(tokens[i + 1 : i + 6])
        matched_noun = next(
            (noun for noun in _GENERIC_DEICTIC_NOUNS if _contains_phrase(window_str, noun)),
            None,
        )
        if not matched_noun:
            continue
        # Look right after the generic noun in original casing: if a capitalized proper name follows
        # (e.g. "gần trường Bách Khoa", "gần bệnh viện Bạch Mai"), it is specific, NOT vague!
        noun_len = len(matched_noun.split())
        noun_pos = i + 1
        while (
            noun_pos < len(tokens)
            and " ".join(tokens[noun_pos : noun_pos + noun_len]) != matched_noun
        ):
            noun_pos += 1
        after_idx = noun_pos + noun_len
        if after_idx < len(raw_words):
            next_raw = raw_words[after_idx]
            next_fold = fold_vi_text(next_raw)
            if next_raw[0].isupper() and next_fold not in _PERSONAL_PRONOUNS:
                return False
        # Confirm personal pronoun or unqualified generic noun (not followed by named entity).
        tail_tokens = set(tokens[after_idx : after_idx + 3])
        if (
            (tail_tokens & _PERSONAL_PRONOUNS)
            or after_idx >= len(tokens)
            or not raw_words[after_idx][0].isupper()
        ):
            return True
    return False


@dataclass(frozen=True)
class NegatedConstraint:
    trigger_span: str
    forbidden_phrases: frozenset[str]


def _expand_negation_synonyms(target_phrase: str) -> frozenset[str]:
    expanded = {target_phrase}
    for cluster in _NEGATION_SYNONYM_CLUSTERS:
        if target_phrase in cluster or any(
            target_phrase in term or term in target_phrase for term in cluster
        ):
            expanded.update(cluster)
    return frozenset(expanded)


def extract_vietnamese_negations(query: str) -> tuple[str, list[NegatedConstraint]]:
    """Dynamically extract arbitrary Vietnamese negated attributes and strip them from positive scoring."""
    folded = fold_vi_text(query)
    if not folded:
        return "", []

    tokens = folded.split()
    negations: list[NegatedConstraint] = []
    consumed = [False] * len(tokens)
    i = 0
    while i < len(tokens):
        # Match multi-word negation operator first (e.g. "khong muon", "bo qua")
        op_len = 0
        for pref in _MULTI_NEGATION_PREFIXES:
            p_toks = pref.split()
            if tokens[i : i + len(p_toks)] == p_toks:
                op_len = len(p_toks)
                break
        if op_len == 0 and tokens[i] in _NEGATION_OPERATORS:
            op_len = 1

        if op_len == 0:
            i += 1
            continue

        # Collect 1..3 target attribute tokens right after the negation operator.
        start_attr = i + op_len
        attr_toks: list[str] = []
        j = start_attr
        while j < len(tokens) and len(attr_toks) < 3:
            t = tokens[j]
            if t in _NEGATION_OPERATORS or t in _NEGATION_STOP_TOKENS:
                break
            attr_toks.append(t)
            j += 1
            # Stop at natural 2-word Vietnamese compound attributes if next token starts a new clause/number
            if len(attr_toks) == 2 and j < len(tokens):
                nxt = tokens[j]
                if nxt in _NEGATION_OPERATORS or nxt in _NEGATION_STOP_TOKENS or nxt.endswith("tr"):
                    break
                # Keep 2-word canonical attribute intact if already in synonym clusters
                if any(" ".join(attr_toks) in c for c in _NEGATION_SYNONYM_CLUSTERS):
                    break

        if attr_toks:
            for k in range(i, j):
                consumed[k] = True
            # Also consume trailing "khi xem" / "khi coi" if part of "khong coc truoc khi xem"
            if j + 1 < len(tokens) and tokens[j] == "khi" and tokens[j + 1] in {"xem", "coi"}:
                consumed[j] = True
                consumed[j + 1] = True
                j += 2
            target = " ".join(attr_toks)
            negations.append(
                NegatedConstraint(
                    trigger_span=" ".join(tokens[i:j]),
                    forbidden_phrases=_expand_negation_synonyms(target),
                )
            )
            i = j
        else:
            i += op_len

    positive_tokens = [tok for tok, is_neg in zip(tokens, consumed, strict=True) if not is_neg]
    return " ".join(positive_tokens), negations


def doc_violates_negations(doc_text: str, negations: list[NegatedConstraint]) -> bool:
    """Return True if any clause of `doc_text` positively affirms a negated constraint without local negation."""
    if not negations or not doc_text:
        return False

    for raw_clause in _split_clauses(doc_text):
        folded_clause = fold_vi_text(raw_clause)
        if not folded_clause:
            continue
        clause_tokens = folded_clause.split()
        for constraint in negations:
            for phrase in constraint.forbidden_phrases:
                p_toks = phrase.split()
                plen = len(p_toks)
                if plen == 0:
                    continue
                for idx in range(len(clause_tokens) - plen + 1):
                    if clause_tokens[idx : idx + plen] != p_toks:
                        continue
                    # Local negation MUST be inside the SAME clause so ", không chung chủ, tầng 1"
                    # never falsely negates "tầng 1"!
                    left_ctx = clause_tokens[max(0, idx - 3) : idx]
                    if any(t in _NEGATION_OPERATORS for t in left_ctx):
                        continue
                    if _any_phrase(folded_clause, _SAFE_POST_VIEWING_CUES):
                        continue
                    return True
    return False

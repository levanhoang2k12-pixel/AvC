#!/usr/bin/env python3
"""Builds AvC's offline CEFR vocabulary packs (A1..C2) with Vietnamese meanings.

Legal inputs, downloaded at build time and never shipped:
  * data/raw/oxford_3000.json, oxford_5000.json  -> (word, POS, CEFR level) tuples only.
  * data/raw/octanove-c1c2.csv -> (word, POS, C1/C2) tuples, CC BY-SA 4.0.
  * data/raw/vi-extract.jsonl.gz -> vi.wiktionary.org extraction by kaikki.org / wiktextract,
    CC BY-SA 3.0/4.0. Used twice, as two independent witnesses:
      (a) English headwords -> Vietnamese definition glosses.
      (b) Vietnamese headwords -> English translations, reversed into English -> Vietnamese
          equivalents (short, dictionary-style).
    A word is only trusted when the two witnesses agree, or when one strong witness exists.

Outputs: data/packs/<level>.json, build/vocab-qc.json, build/vocab-review.csv
"""

import csv
import gzip
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PACKS = ROOT / "data" / "packs"
BUILD = ROOT / "build"
OVERRIDES_PATHS = [Path(__file__).with_name("overrides.json"),
                   Path(__file__).with_name("overrides-short.json")]

LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"]
MAX_GLOSS = 60
MAX_TOKENS = 3
MIN_CONFIDENCE = 3.0          # below this a word is dropped instead of shown wrong

POS_MAP = {
    "noun": {"noun"},
    "verb": {"verb", "modal verb", "auxiliary verb", "verb form"},
    "adjective": {"adjective", "adj"},
    "adverb": {"adverb", "adv"},
    "pronoun": {"pronoun", "pron"},
    "preposition": {"preposition", "prep", "postposition"},
    "determiner": {"determiner", "det", "article", "definite article", "indefinite article"},
    "conjunction": {"conjunction", "conj"},
    "exclamation": {"interjection", "int", "exclamation"},
    "number": {"numeral", "number", "cardinal number"},
    "ordinal number": {"ordinal", "ordinal numeral", "numeral"},
    "prefix": {"prefix"},
    "suffix": {"suffix"},
}

FIELD_LABEL = re.compile(r"^\((?P<label>[^)]{2,40})\)\s*")
NOMINALIZE = ("sự ", "cái ", "việc ", "quá trình ")
VI_LETTERS = "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ"
SHORT_OK_ASCII = {"ca", "ka", "co", "khong", "va", "la", "di", "ki", "ly", "tu", "chi", "yi"}

ATTRIBUTION = (
    "Vietnamese meanings are derived from vi.wiktionary.org (Wiktionary) through kaikki.org / "
    "wiktextract, licensed CC BY-SA 3.0/4.0; this data pack is a derivative work distributed under "
    "CC BY-SA 4.0. CEFR levels reference the Oxford Learner's Word Lists (Oxford 3000 / 5000, Oxford "
    "University Press) and the Octanove Vocabulary Profile C1/C2 v1.0 (CC BY-SA 4.0, Open Language "
    "Profiles / CEFR-J). AvC bundles only word + level + part-of-speech tuples and one short "
    "Vietnamese gloss per word; no dictionary definitions, examples, phonetics or audio are shipped."
)


def norm(text):
    """Unicode-preserving normalisation: lowercase, NFC, curly quotes, collapsed whitespace."""
    text = unicodedata.normalize("NFC", text or "").strip().lower().replace("\u2019", "'")
    kept = []
    for ch in text:
        category = unicodedata.category(ch)
        if category[0] in ("L", "N") or ch in (" ", "'", "-"):
            kept.append(ch)
    return re.sub(r"\s+", " ", "".join(kept)).strip()


def ascii_key(text):
    """Matching key for English headwords: ASCII letters, digits, apostrophe and hyphen only."""
    text = unicodedata.normalize("NFKD", norm(text)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9' -]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def is_word_like(en):
    tokens_ = en.split()
    return 1 <= len(tokens_) <= MAX_TOKENS and 2 <= len(en) <= 30 and not re.fullmatch(r"\d+", en)


def has_vietnamese(text):
    lowered = text.lower()
    if any(ch in VI_LETTERS for ch in lowered):
        return True
    tokens = set(lowered.split())
    return bool(tokens & SHORT_OK_ASCII) or (len(tokens) >= 1 and all(re.search(r"[áàảãạăâêôơưỳýđ]", t) for t in tokens))


def clean_gloss(gloss):
    gloss = re.sub(r"\s+", " ", gloss).strip().strip("[]{}\"'")
    gloss = FIELD_LABEL.sub("", gloss, count=1)
    # Wiktionary writes open lists as "(nhà... )". On a card that reads as broken text, so it becomes
    # the Vietnamese equivalent "(nhà, v.v.)" and any other run of dots simply disappears.
    gloss = re.sub(r"\s*\.{3,}\s*(?=\))", ", v.v.", gloss)
    gloss = re.sub(r"\s*\.{3,}\s*", " ", gloss)
    return gloss.rstrip(".。;:, ").strip()


def score_gloss(gloss, pos, index, tags, want_type):
    if len(gloss) > MAX_GLOSS or not has_vietnamese(gloss):
        return -1000.0
    score = 0.0
    allowed = POS_MAP.get(want_type or "", set())
    if allowed and pos in allowed:
        score += 4.0
    elif allowed:
        score -= 1.5
    if index == 0:
        score += 2.0
    elif index <= 2:
        score += 0.5
    if len(gloss) > 50:
        score -= 4.0
    elif len(gloss) > 35:
        score -= 1.0
    if len(gloss) < 3:
        score -= 3.0
    if "form-of" in (tags or ()):
        score -= 8.0
    if FIELD_LABEL.search(gloss):
        score -= 3.0
    elif gloss.count("(") + gloss.count(")") >= 2:
        score -= 2.5
    lowered = gloss.lower()
    if want_type == "verb" and lowered.startswith(NOMINALIZE):
        score -= 3.0
    for marker in ("xem ", "dùng để chỉ", "tương tự", "một loại", "loài ", "phiên âm",
                   "self-", "như một", "(như)", "động từ", "danh từ", "tính từ"):
        if marker in lowered:
            score -= 2.0
    if any(ch.isdigit() for ch in gloss):
        score -= 1.0
    return score


VI_STOPWORDS = {
    "và", "có", "của", "là", "không", "được", "sự", "cái", "việc", "từ", "chỉ", "như",
    "trong", "theo", "để", "với", "cho", "mà", "thì", "này", "đó", "các", "những", "một",
    "hai", "ba", "bốn", "năm", "khi", "ở", "tại", "bởi", "hay", "hoặc", "thường", "người",
}


def tokens(text):
    """Meaningful Vietnamese syllables of a phrase; function words never count as evidence."""
    parts = [t for t in re.split(r"[^0-9\w']+", norm(text), flags=re.UNICODE) if len(t) >= 2]
    return {t for t in parts if t not in VI_STOPWORDS}


def trim_synonyms(gloss, limit=40):
    """Keeps the first synonym groups so the card stays readable without changing the meaning."""
    parts = [p.strip() for p in re.split(r"[,;]", gloss) if p.strip()]
    if not parts:
        return gloss
    kept = parts[0]
    for part in parts[1:]:
        if len(kept) + 2 + len(part) > limit:
            break
        kept += ", " + part
    if kept.count("(") != kept.count(")"):
        # Splitting on a comma inside "(chuông điện thoại)" leaves a fragment that reads as broken
        # text on a card, so the unfinished parenthesis is dropped rather than guessed closed.
        open_at = kept.rfind("(")
        kept = kept[:open_at].rstrip(" ,;") if kept.count("(") > kept.count(")") else kept.replace(")", "").rstrip(" ,;")
    return kept


def load_oxford():
    rows = []
    for name in ("oxford_3000.json", "oxford_5000.json"):
        path = RAW / name
        if not path.exists():
            sys.exit(f"Missing input {path}. Re-download the Oxford word lists.")
        data = json.loads(path.read_text(encoding="utf-8"))
        values = data.values() if isinstance(data, dict) else data
        for entry in values:
            word = (entry.get("word") or "").strip()
            level = (entry.get("cefr") or "").strip().upper()
            pos = (entry.get("type") or "").strip().lower()
            if word and level in LEVELS:
                rows.append((word, level, pos, "oxford"))
    return rows


def load_octanove():
    path = RAW / "octanove-c1c2.csv"
    if not path.exists():
        print("octanove-c1c2.csv missing: the C2 pack will be empty.")
        return []
    rows = []
    with path.open(encoding="utf-8", newline="") as handle:
        for entry in csv.DictReader(handle):
            word = (entry.get("headword") or "").strip()
            level = (entry.get("CEFR") or "").strip().upper()
            pos = (entry.get("pos") or "").strip().lower()
            if word and level in LEVELS:
                rows.append((word, level, pos, "octanove"))
    return rows


def load_wiktionary():
    """Returns (glosses_by_en_headword, reverse_equivalents, vi_sense_gloss)."""
    path = RAW / "vi-extract.jsonl.gz"
    if not path.exists():
        sys.exit(f"Missing {path}. Re-download the kaikki Vietnamese extraction.")
    glosses = defaultdict(list)
    reverse = defaultdict(Counter)
    scanned = 0
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            scanned += 1
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            code = entry.get("lang_code")
            if code == "en":
                key = ascii_key(entry.get("word"))
                pos = (entry.get("pos") or "").strip()
                for index, sense in enumerate(entry.get("senses") or []):
                    tags = tuple(sense.get("tags") or ())
                    if any(t in ("obsolete", "archaic") for t in tags):
                        continue
                    for gloss in sense.get("glosses") or []:
                        cleaned = clean_gloss(gloss)
                        if cleaned:
                            glosses[key].append((pos, cleaned, index, tags))
            elif code == "vi":
                raw_vi = (entry.get("word") or "").strip()
                if not raw_vi or len(raw_vi.split()) > 5 or len(raw_vi) > 45:
                    continue
                if not has_vietnamese(raw_vi):
                    continue
                vi = norm(raw_vi)
                for tr in entry.get("translations") or []:
                    if tr.get("lang_code") != "en":
                        continue
                    en = ascii_key(tr.get("word"))
                    if not en:
                        continue
                    reverse[en][vi] += 1
    return glosses, reverse, scanned


def rank_glosses(candidates, want_type):
    """Scored, ranked definitions written under the English headword. Briefer ranks higher."""
    rows = []
    for pos, gloss, index, tags in candidates:
        score = score_gloss(gloss, pos, index, tags, want_type)
        if score <= -1000:
            continue
        rows.append((round(score - 0.06 * len(gloss), 3), gloss, pos, index))
    rows.sort(key=lambda row: row[0], reverse=True)
    return rows


def choose(key, word, want_type, glosses, reverse):
    """
    Two independent witnesses inside vi.wiktionary are compared:
      * the Vietnamese definitions written under the *English* headword, and
      * the Vietnamese headwords whose "translations" section names this English word.
    Agreement between them is the strongest evidence; a single weak witness is dropped rather than
    shown as a wrong meaning. Returns (gloss, confidence, method) or None.
    """
    scored = rank_glosses(glosses.get(key, []), want_type)
    wanted = POS_MAP.get(want_type or "", set())
    equivalents = reverse.get(key, Counter())

    agreement = None
    if scored and equivalents:
        for vi, support in equivalents.most_common(8):
            vi_tokens = tokens(vi)
            if not vi_tokens:
                continue
            for score, gloss, pos, _ in scored[:14]:
                gloss_tokens = tokens(gloss)
                if not gloss_tokens:
                    continue
                shared = len(vi_tokens & gloss_tokens)
                if shared == 0:
                    continue
                ratio = shared / min(len(vi_tokens), len(gloss_tokens))
                pos_ok = 1.0 if (not wanted or pos in wanted) else 0.0
                if ratio < 0.5 and not (pos_ok and shared >= 1):
                    continue
                value = (6.0 + 1.5 * ratio + 0.20 * max(score, 0.0)
                         + 0.4 * min(support, 3) + pos_ok - 0.02 * len(gloss))
                if agreement is None or value > agreement[0]:
                    agreement = (value, gloss)

    if agreement is not None:
        return trim_synonyms(agreement[1]), round(agreement[0], 2), "witnesses-agree"

    if equivalents:
        vi, support = sorted(equivalents.items(), key=lambda item: (-item[1], len(item[0])))[0]
        confidence = 4.2 + min(support, 3) * 0.6 - (0.8 if len(vi) > 25 else 0.0)
        return trim_synonyms(vi), round(confidence, 2), "vietnamese-entry-translation"

    if scored:
        score, gloss, pos, _ = scored[0]
        method = "english-entry-gloss" if score >= 3.5 else "weak-gloss"
        return trim_synonyms(gloss), round(score, 2), method

    return None


def titlecase(text):
    stripped = text.strip()
    if not stripped:
        return stripped
    if stripped[0].isupper() and not stripped[1:2].islower():
        return stripped
    return stripped[0].upper() + stripped[1:]


PROBE_WORDS = ["list", "beach", "rock", "social", "punctual", "mum", "claim", "lovely",
               "welcome", "important", "environment", "achievement", "book", "head", "plain"]


def evidence_report(target, glosses, reverse):
    """Dumps the raw witnesses for a handful of homograph-heavy words so QA can see what fired."""
    report = {}
    for word in PROBE_WORDS:
        key = ascii_key(word)
        entry = target.get(key)
        want_type = entry[2] if entry else None
        report[word] = {
            "graded": list(entry) if entry else None,
            "chosen": choose(key, word, want_type, glosses, reverse),
            "top_glosses": rank_glosses(glosses.get(key, []), want_type)[:6],
            "top_equivalents": reverse.get(key, Counter()).most_common(6),
        }
    return report


def main():
    graded = load_oxford() + load_octanove()
    glosses, reverse, scanned = load_wiktionary()
    overrides = {}
    for path in OVERRIDES_PATHS:
        if path.exists():
            overrides.update({ascii_key(k): v for k, v in json.loads(path.read_text(encoding="utf-8")).items()})
    print(f"graded rows={len(graded)} en-headwords={len(glosses)} reverse={len(reverse)} scanned={scanned}")

    # One level per word: the lowest CEFR level any source assigns to it.
    target = {}
    for word, level, pos, origin in graded:
        key = ascii_key(word)
        if not is_word_like(key):
            continue
        current = target.get(key)
        if current is None or LEVELS.index(level) < LEVELS.index(current[1]):
            target[key] = (word, level, pos)

    per_level = defaultdict(list)
    stats = Counter()
    review = []
    suspect = []
    single_witness = []
    for key, (word, level, pos) in sorted(target.items()):
        if key in overrides:
            gloss, confidence, method = overrides[key], 9.9, "curated"
            stats["curated"] += 1
        else:
            picked = choose(key, word, pos, glosses, reverse)
            if picked is None:
                stats["dropped-no-trustworthy-gloss"] += 1
                review.append((word, level, pos, "", 0.0, "no-trustworthy-gloss"))
                continue
            gloss, confidence, method = picked
        confidence = round(float(confidence), 2)
        if confidence < MIN_CONFIDENCE:
            stats["dropped-low-confidence"] += 1
            review.append((word, level, pos, gloss, confidence, f"low-confidence:{method}"))
            continue
        if len(gloss) > MAX_GLOSS or gloss.lower() == key:
            stats["dropped-bad-gloss"] += 1
            review.append((word, level, pos, gloss, confidence, "bad-gloss"))
            continue
        if not has_vietnamese(gloss):
            stats["dropped-not-vietnamese"] += 1
            review.append((word, level, pos, gloss, confidence, "not-vietnamese"))
            continue
        per_level[level].append({"en": word, "vi": titlecase(gloss), "pos": pos or None, "c": confidence, "m": method})
        stats["kept"] += 1
        if confidence < 4.0:
            review.append((word, level, pos, gloss, confidence, f"check:{method}"))
        if method != "curated":
            # A kept word whose gloss shares no content word with the Vietnamese side of the dictionary
            # is the single class of error the witnesses cannot cross-check, so it is exported for QA.
            equivalents = reverse.get(key, Counter())
            support = set()
            for vi, _count in equivalents.most_common(8):
                support |= tokens(vi)
            if support and not (tokens(gloss) & support):
                suspect.append((word, level, pos, gloss, confidence, method,
                                "; ".join(vi for vi, _ in equivalents.most_common(4))))
            elif method == "english-entry-gloss":
                # The largest class: a meaning read from the English entry alone, never cross-checked
                # against the Vietnamese side. Exported so a human can read every row.
                single_witness.append((word, level, pos, titlecase(gloss), confidence))

    counts, methods = {}, Counter()
    PACKS.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)
    for level in LEVELS:
        words = sorted(per_level.get(level, []), key=lambda item: item["en"].lower())
        for item in words:
            methods[item["m"]] += 1
            item.pop("c", None)
            item.pop("m", None)
        path = PACKS / f"{level.lower()}.json"
        path.write_text(json.dumps({
            "format": 1, "level": level,
            "source": "AvC lexicon 1.0: Oxford/CEFR-J word+level tuples + Wiktionary (kaikki) Vietnamese meanings",
            "license": "CC BY-SA 4.0 (data pack)",
            "attribution": ATTRIBUTION,
            "built_at": date.today().isoformat(),
            "words": words,
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        counts[level] = len(words)

    qc = {
        "generated": date.today().isoformat(),
        "inputs": {"graded_rows": len(graded), "unique_graded_words": len(target),
                   "english_headwords": len(glosses), "reverse_headwords": len(reverse),
                   "kaikki_lines_scanned": scanned},
        "decisions": dict(stats),
        "selection_methods": dict(methods),
        "words_per_level": counts,
        "total_words": sum(counts.values()),
        "review_rows": len(review),
        "suspect_rows": len(suspect),
        "min_confidence": MIN_CONFIDENCE,
        "max_gloss_length": MAX_GLOSS,
        "attribution": ATTRIBUTION,
    }
    (BUILD / "vocab-qc.json").write_text(json.dumps(qc, ensure_ascii=False, indent=2), encoding="utf-8")
    with (BUILD / "vocab-review.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["en", "level", "pos", "gloss", "confidence", "reason"])
        writer.writerows(sorted(review, key=lambda row: (LEVELS.index(row[1]), -row[4], row[0])))
    (BUILD / "vocab-probe.json").write_text(
        json.dumps(evidence_report(target, glosses, reverse), ensure_ascii=False, indent=2), encoding="utf-8")
    with (BUILD / "vocab-suspect.tsv").open("w", encoding="utf-8") as handle:
        handle.write("en\tlevel\tpos\tgloss\tconfidence\tmethod\tvietnamese-side evidence\n")
        for row in sorted(suspect, key=lambda r: (LEVELS.index(r[1]), r[0])):
            handle.write("\t".join(str(cell) for cell in row) + "\n")
    with (BUILD / "vocab-single-witness.tsv").open("w", encoding="utf-8") as handle:
        handle.write("en\tlevel\tpos\tgloss\tconfidence\n")
        for row in sorted(single_witness, key=lambda r: (LEVELS.index(r[1]), r[0])):
            handle.write("\t".join(str(cell) for cell in row) + "\n")
    print(json.dumps(counts), "\ntotal", sum(counts.values()))
    print("decisions", dict(stats))
    print("methods", dict(methods))
    print("review rows", len(review), "| suspect rows", len(suspect))


if __name__ == "__main__":
    main()

"""Fix names and spellings in a transcript with the script the speaker read."""

import difflib
import re


def _tokens(text):
    return re.findall(r"\S+", text)


def _norm(token):
    return re.sub(r"[^a-z0-9]+", "", token.lower())


def correct_with_script(words, script_text):
    """Return (new_words, changes) where new_words use the script spelling.

    Whisper times are kept. A transcript word is replaced by the script word
    when the two lines up and look alike. Words with no script match stay as heard.
    """
    script_tokens = _tokens(script_text)
    script_norm = [_norm(t) for t in script_tokens]

    trans_norm = []
    usable = []  # index in words for each normalized token
    for i, w in enumerate(words):
        n = _norm(w.get("word", ""))
        if n:
            trans_norm.append(n)
            usable.append(i)

    new_words = [dict(w) for w in words]
    changes = []
    matcher = difflib.SequenceMatcher(None, trans_norm, script_norm, autojunk=False)

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        pairs = []
        if tag == "equal":
            pairs = zip(range(i1, i2), range(j1, j2))
        elif tag == "replace" and (i2 - i1) == (j2 - j1):
            # Same number of words: treat each pair as a spelling match when close enough.
            for a, b in zip(range(i1, i2), range(j1, j2)):
                r = difflib.SequenceMatcher(None, trans_norm[a], script_norm[b]).ratio()
                if r >= 0.6:
                    pairs.append((a, b))
        for a, b in pairs:
            if not script_norm[b]:
                continue
            idx = usable[a]
            old = new_words[idx]["word"]
            new = script_tokens[b]
            # Keep a trailing punctuation mark from the transcript if the script token has none.
            if old and old[-1] in ",.!?;:" and new[-1] not in ",.!?;:":
                new = new + old[-1]
            if new != old:
                new_words[idx]["word"] = new
                changed = {"old": old, "new": new}
                if changed not in changes:
                    changes.append(changed)
    return new_words, changes

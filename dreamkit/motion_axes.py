"""One way to describe a movement, whichever library or card it comes from.

Sources organise themselves differently (CMU by session, ACCAD by action code,
100STYLE by style x gait). This maps each onto the same axes at search time, so
nothing is stored: improving the vocabulary improves the next search.

An axis value is *stated* when the source's own structure says so and *inferred*
when it is read out of a description. A missing axis means nobody recorded it,
which is not evidence against a clip: only a known, different value excludes one.
"""

import re
from dataclasses import dataclass
from pathlib import PurePath

AXES = ("action", "manner", "direction", "phase", "interaction")

# value -> words and phrases that mean it. Words match with a short suffix (walk, walking).
VOCAB = {
    "action": {
        "walk": ["walk", "stroll", "stride", "strut", "march", "swagger", "tiptoe"],
        "run": ["run", "jog", "sprint"],
        "idle": ["idle", "stand", "wait", "waiting"],
        "sidestep": ["sidestep", "side step"],
        "jump": ["jump", "hop", "leap"],
        "skip": ["skip"],
        "turn": ["turn", "spin", "pirouette", "twirl"],
        "sit": ["sit", "seated"],
        "lie": ["lie", "laying", "lay down"],
        "rise": ["get up", "getting up", "stand up", "standing up", "rise", "lie to crouch"],
        "crouch": ["crouch", "squat", "duck", "ducking"],
        "crawl": ["crawl"],
        "climb": ["climb"],
        "carry": ["carry", "carrying", "with box"],
        "pick-up": ["pick up", "pickup", "picking up"],
        "put-down": ["put down", "putting down"],
        "push": ["push"],
        "reach": ["reach"],
        "throw": ["throw"],
        "catch": ["catch"],
        "kick": ["kick", "roundhouse"],
        "fight": ["fight", "punch", "jab", "uppercut", "boxing", "martial arts"],
        "dance": ["dance", "dancing", "salsa", "charleston", "breakdance"],
        "acrobatics": ["acrobatics", "cartwheel", "cart wheel", "flip", "backflip", "handspring"],
        "swim": ["swim"],
        "wave": ["wave", "waving"],
        "look": ["look", "looking"],
        "gesture": ["gesture", "signal", "conversation", "talking"],
        "sway": ["sway"],
        "bow": ["bow"],
        "stretch": ["stretch", "yawn"],
        "eat": ["eat", "eating", "drink", "drinking"],
    },
    "manner": {
        "neutral": ["neutral", "normal"],
        "tired": ["tired", "exhausted", "weary"],
        "sad": ["sad", "depressed", "dejected"],
        "happy": ["happy", "elated", "joyful", "cheerful"],
        "angry": ["angry", "mad", "furious"],
        "proud": ["proud", "confident"],
        "drunk": ["drunk"],
        "old": ["old", "elderly"],
        "injured": ["injured", "wounded", "hurt", "limp", "limping", "drag left leg", "drag right leg"],
        "sneaky": ["sneaky", "sneaking", "stealthy", "creeping", "careful", "tiptoe"],
        "hurried": ["hurried", "rushed", "quick", "fast"],
        "slow": ["slow", "slowly"],
        "heavy": ["heavy", "heavyset"],
        "light": ["light", "fairy steps", "graceful"],
        "bouncy": ["bouncy", "bounce"],
        "stiff": ["stiff", "robot"],
        "playful": ["playful", "silly", "goofy"],
        "zombie": ["zombie"],
    },
    "direction": {
        "forward": ["forward", "advance"],
        "backward": ["backward", "back ward", "walk back", "run back", "retreat"],
        "sideways": ["sideways", "sidestep", "side step"],
        "left": ["left"],
        "right": ["right"],
        "around": ["around"],
    },
    "phase": {
        "transition": ["transition", "start stop"],
        "start": ["start", "stand to walk", "stand to run", "stand to skip"],
        "stop": ["stop", "to stand"],
        "cycle": ["cycle", "loop"],
    },
    "interaction": {
        "box": ["box"],
        "stairs": ["stairs", "staircase"],
        "ladder": ["ladder"],
        "chair": ["chair", "stool", "stepstool", "seat"],
        "ball": ["ball", "basketball", "soccer", "football"],
        "phone": ["phone"],
        "suitcase": ["suitcase"],
        "obstacle": ["obstacle", "uneven terrain", "slope"],
        "playground": ["playground"],
        "person": ["two subjects", "another person", "partner", "shake hands"],
    },
}

# Not the same thing, but worth seeing when the exact value is scarce. Ranked below a match.
NEAR = {
    "tired": ["sad", "old", "heavy", "slow"],
    "sad": ["tired"],
    "happy": ["bouncy", "playful", "proud"],
    "angry": ["hurried"],
    "proud": ["happy"],
    "drunk": ["injured"],
    "old": ["tired", "slow", "stiff"],
    "injured": ["stiff"],
    "sneaky": ["slow", "light"],
    "hurried": ["angry"],
    "slow": ["tired", "old", "sneaky"],
    "heavy": ["tired"],
    "light": ["bouncy", "sneaky"],
    "bouncy": ["happy", "light", "playful"],
    "playful": ["happy", "bouncy"],
}

GAITS = {  # 100STYLE filename suffix
    "FW": ("walk", "forward"), "BW": ("walk", "backward"), "SW": ("walk", "sideways"),
    "FR": ("run", "forward"), "BR": ("run", "backward"), "SR": ("run", "sideways"),
    "ID": ("idle", None),
}

STATED, INFERRED, CLOSE, SESSION, MISSING = 4, 3, 2, 1, 0


def normalise(text):
    text = re.sub(r"(?<=[a-z])2(?=[\sA-Z])", " to ", str(text))
    text = re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[A-Z0-9])(?=[A-Z][a-z])", " ", text)
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def has(text, phrase):
    """Whether normalised text contains the phrase, each word allowing a short suffix."""
    pattern = r"\b" + r"[a-z]{0,4} ".join(map(re.escape, phrase.split()))
    # very short words take less suffix, or "old" finds "older" but also "olding..."
    return re.search(pattern + (r"[a-z]{0,2}\b" if len(phrase) <= 3 and phrase not in ("run", "sit")
                                else r"[a-z]{0,4}\b"), text) is not None


def infer(text):
    text = normalise(text)
    found = {}
    for axis, values in VOCAB.items():
        hits = {value for value, phrases in values.items() if any(has(text, p) for p in phrases)}
        if hits:
            found[axis] = hits
    return found


@dataclass
class Facets:
    stated: dict
    inferred: dict
    text: str            # what is said about this clip or card itself
    context: str = ""    # what is said about the session it came from
    performer: str = ""


def clip_facets(row):
    """Facets of one motion_library index row."""
    source, path = row["source"], PurePath(row["path"])
    own, _, context = row["description"].partition("  [")
    if source == "100style":
        style, _, suffix = path.stem.rpartition("_")
        stated = {}
        manner = infer(style).get("manner", set()) | {normalise(style)}
        stated["manner"] = manner
        if suffix in GAITS:
            action, direction = GAITS[suffix]
            stated["action"] = {action}
            if direction:
                stated["direction"] = {direction}
        elif suffix.startswith("TR"):
            stated["phase"] = {"transition"}
        inferred = {a: v for a, v in infer(style).items() if a not in stated}
        return Facets(stated, inferred, normalise(own), performer="100style")
    if source == "accad":
        match = re.match(r"((?:Fe)?[Mm]ale\d)_", path.stem)
        name = path.stem[match.end():] if match else path.stem
        inferred = infer(name)
        if re.search(r"(?<=[a-z])(To|2)(?=[A-Z])", name):
            inferred.setdefault("phase", set()).add("transition")
        return Facets({}, inferred, normalise(name),
                      performer=f"accad-{match[1].lower()}" if match else "")
    own = "" if own.lower() in ("no description", "unknown") else own
    subject = path.stem.split("_")[0] if source == "cmu" else ""
    return Facets({}, infer(own), normalise(own), normalise(context.rstrip("]")),
                  performer=f"cmu-{subject}" if subject else "")


@dataclass(frozen=True)
class Term:
    word: str
    axes: tuple   # ((axis, value), ...); empty for a word the vocabulary does not know


def lookup(word, axes=AXES):
    word = normalise(word.replace("-", " "))
    return tuple((axis, value) for axis in axes for value, phrases in VOCAB[axis].items()
                 if word == normalise(value.replace("-", " ")) or word in phrases)


def parse(words, **forced):
    """Search words and per-axis flags -> Terms. Known phrases ("get up") stay together."""
    tokens = normalise(" ".join(words)).split()
    terms, i = [], 0
    while i < len(tokens):
        for size in (3, 2, 1):
            phrase = " ".join(tokens[i:i + size])
            axes = lookup(phrase)
            if axes or size == 1:
                terms.append(Term(phrase, axes))
                i += len(tokens[i:i + size])
                break
    for axis, value in forced.items():
        if value:
            terms.append(Term(normalise(value), lookup(value, (axis,)) or ((axis, None),)))
    return terms


def match_term(term, f):
    """(tier, note) for one term against one clip or card, or None if it conflicts."""
    for tier, side in ((STATED, f.stated), (INFERRED, f.inferred)):
        for axis, value in term.axes:
            have = side.get(axis, ())
            if value in have or (value is None and term.word in have):
                return tier, ""
    if has(f.text, term.word):
        return INFERRED, ""
    for axis, value in term.axes:
        have = f.stated.get(axis, set()) | f.inferred.get(axis, set())
        for near in NEAR.get(value, ()):
            if near in have:
                return CLOSE, f"close to {term.word}: {near}"
    if f.context and (has(f.context, term.word)
                      or any(value in infer(f.context).get(axis, ()) for axis, value in term.axes)):
        return SESSION, f"{term.word}: session description only"
    for axis, _ in term.axes:
        # An unknown action is no reason to show a clip; an unknown manner is.
        if axis != "action" and not f.stated.get(axis) and not f.inferred.get(axis):
            return MISSING, f"{axis} not recorded"
    return None


def match(terms, f):
    """(sort key, notes) if every term matches or is merely unrecorded, else None.

    Something must match positively, or a query for "tired" would return every
    clip that says nothing about manner.
    """
    results = []
    for term in terms:
        result = match_term(term, f)
        if result is None:
            return None
        results.append(result)
    tiers = [tier for tier, _ in results]
    if tiers and max(tiers) == MISSING:
        return None
    key = (-min(tiers, default=STATED), -sum(tiers))
    return key, [note for _, note in results if note]


def summary(f):
    """'walk · drunk · backward', inferred values marked ~."""
    parts = []
    for axis in AXES:
        stated = f.stated.get(axis, set())
        parts += sorted(stated) + [f"~{v}" for v in sorted(f.inferred.get(axis, set()) - stated)]
    return " · ".join(parts)

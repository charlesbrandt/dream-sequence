"""Joint names for the skeletons this toolkit reads: one shared definition.

Each skeleton lists its file's own joint names and the standard name each one stands
for. A joint that is a helper, or has no counterpart, maps to None and keeps its file
name in every lookup, so no file is renamed.

The standard names are SOMA's: the somaskel77 skeleton in github.com/nv-tlabs/kimodo
(kimodo/skeleton/definitions.py). SOMA_NAMES below is copied from that file. This module
only labels joints. It imports nothing from Kimodo or SOMA, and needs no package.

    from dreamkit import joints
    joints.native("cmu", "LeftLeg")                  # 'LeftUpLeg'
    joints.standard("100style", "LeftHip")           # 'LeftLeg'
    joints.mhr_native(61, "bvh")                     # 'joint_061' (unnamed, keeps its number)
    joints.mhr_index("LeftLeg")                      # 2

APPROXIMATE says where a standard name is the nearest joint rather than the same one
(a different number of spine segments, say). VERIFIED says how each table was checked.
"""

from dataclasses import dataclass, field

# The 77 names of kimodo's somaskel77, in its bone order.
SOMA_NAMES = (
    "Hips", "Spine1", "Spine2", "Chest", "Neck1", "Neck2", "Head", "HeadEnd", "Jaw",
    "LeftEye", "RightEye", "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand",
    "LeftHandThumb1", "LeftHandThumb2", "LeftHandThumb3", "LeftHandThumbEnd",
    "LeftHandIndex1", "LeftHandIndex2", "LeftHandIndex3", "LeftHandIndex4", "LeftHandIndexEnd",
    "LeftHandMiddle1", "LeftHandMiddle2", "LeftHandMiddle3", "LeftHandMiddle4", "LeftHandMiddleEnd",
    "LeftHandRing1", "LeftHandRing2", "LeftHandRing3", "LeftHandRing4", "LeftHandRingEnd",
    "LeftHandPinky1", "LeftHandPinky2", "LeftHandPinky3", "LeftHandPinky4", "LeftHandPinkyEnd",
    "RightShoulder", "RightArm", "RightForeArm", "RightHand",
    "RightHandThumb1", "RightHandThumb2", "RightHandThumb3", "RightHandThumbEnd",
    "RightHandIndex1", "RightHandIndex2", "RightHandIndex3", "RightHandIndex4", "RightHandIndexEnd",
    "RightHandMiddle1", "RightHandMiddle2", "RightHandMiddle3", "RightHandMiddle4", "RightHandMiddleEnd",
    "RightHandRing1", "RightHandRing2", "RightHandRing3", "RightHandRing4", "RightHandRingEnd",
    "RightHandPinky1", "RightHandPinky2", "RightHandPinky3", "RightHandPinky4", "RightHandPinkyEnd",
    "LeftLeg", "LeftShin", "LeftFoot", "LeftToeBase", "LeftToeEnd",
    "RightLeg", "RightShin", "RightFoot", "RightToeBase", "RightToeEnd",
)

LEG_NAMES = ("LeftLeg", "LeftShin", "LeftFoot", "RightLeg", "RightShin", "RightFoot")


@dataclass
class Skeleton:
    key: str
    title: str
    forms: dict            # form ("bvh", "glb") -> {file joint name: standard name or None}
    approximate: dict = field(default_factory=dict)   # standard name -> why it is only the nearest
    verified: str = ""

    def __post_init__(self):
        self._native = {}
        for form, table in self.forms.items():
            back = {}
            for name, std in table.items():
                if std is None:
                    continue
                if std not in SOMA_NAMES:
                    raise ValueError(f"{self.key}: {std!r} is not a SOMA name")
                if std in back:
                    raise ValueError(f"{self.key}: {std!r} names two joints in {form}")
                back[std] = name
            self._native[form] = back

    def default_form(self):
        return next(iter(self.forms))

    def standard(self, name):
        """The standard name for a joint in the file, or None if it is unnamed."""
        for table in self.forms.values():
            if name in table:
                return table[name]
        raise KeyError(f"{self.key}: no joint {name!r}")

    def native(self, standard, form=None):
        """The name this skeleton's file uses for a standard joint."""
        form = form or self.default_form()
        try:
            return self._native[form][standard]
        except KeyError:
            raise KeyError(f"{self.key}: no joint {standard!r} in form {form!r}") from None

    def named(self, form=None):
        """Standard names this skeleton covers, in the given form."""
        return sorted(self._native[form or self.default_form()])


# ---- ours: the MHR capture (126 joints plus the body_world root) ------------------------

MHR_NAMED = {
    1: "Hips",
    2: "LeftLeg", 3: "LeftShin", 4: "LeftFoot", 8: "LeftToeBase",
    18: "RightLeg", 19: "RightShin", 20: "RightFoot", 24: "RightToeBase",
    34: "Spine1", 35: "Spine2", 37: "Chest",
    38: "RightShoulder", 39: "RightArm", 40: "RightForeArm", 42: "RightHand",
    74: "LeftShoulder", 75: "LeftArm", 76: "LeftForeArm", 78: "LeftHand",
    110: "Neck1", 113: "Head", 126: "HeadEnd",
}
MHR_COUNT = 127  # indices 0 (body_world) to 126


def _mhr_name(index, form):
    if form == "glb":          # glTF from ComfyUI: bone_NNN, the root included
        return f"bone_{index:03d}"
    if index == 0:
        return "body_world"
    if index == 1:
        return "Hips"
    return f"joint_{index:03d}"


_MHR_FORMS = ("bvh", "glb")
_MHR_INDEX = {_mhr_name(i, form): i for form in _MHR_FORMS for i in range(MHR_COUNT)}
_MHR_BY_STANDARD = {std: i for i, std in MHR_NAMED.items()}

# Fingers (right hand; the left hand is the same plus 36). The numbers are known from the
# wrist's children; which finger is which is NOT verified (see VERIFIED). The wrist itself
# is named (RightHand, LeftHand). Joints 43 and 60 are the bases of the pinky and thumb.
MHR_FINGERS = {
    "thumb": (61, 62, 63, 64),
    "index": (56, 57, 58, 59),
    "middle": (52, 53, 54, 55),
    "ring": (48, 49, 50, 51),
    "pinky": (44, 45, 46, 47),
}
MHR_LEFT_OFFSET = 36


def mhr_native(index, form="bvh"):
    """The file's name for MHR joint `index`, named or not."""
    if not 0 <= index < MHR_COUNT:
        raise KeyError(f"MHR joint {index} is out of range")
    return _mhr_name(index, form)


def mhr_index(name):
    """The MHR index for a file name (bvh or glb form) or for a standard name."""
    if name in _MHR_INDEX:
        return _MHR_INDEX[name]
    if name in _MHR_BY_STANDARD:
        return _MHR_BY_STANDARD[name]
    raise KeyError(f"not an MHR joint: {name!r}")


def mhr_chain(finger, side):
    """Indices of a finger, base to tip. side is 'r' or 'l'."""
    offset = 0 if side == "r" else MHR_LEFT_OFFSET
    return tuple(i + offset for i in MHR_FINGERS[finger])


def _mhr_forms():
    return {form: {_mhr_name(i, form): MHR_NAMED.get(i) for i in range(MHR_COUNT)} for form in _MHR_FORMS}


# ---- the other skeletons ------------------------------------------------------------------

CMU = Skeleton(
    key="cmu",
    title="CMU mocap (31 joints, 7 end sites)",
    forms={"bvh": {
        "Hips": "Hips", "LowerBack": "Spine1", "Spine": "Spine2", "Spine1": "Chest",
        "Neck": "Neck1", "Neck1": "Neck2", "Head": "Head",
        "LHipJoint": None, "RHipJoint": None,
        "LeftUpLeg": "LeftLeg", "LeftLeg": "LeftShin", "LeftFoot": "LeftFoot",
        "LeftToeBase": "LeftToeBase",
        "RightUpLeg": "RightLeg", "RightLeg": "RightShin", "RightFoot": "RightFoot",
        "RightToeBase": "RightToeBase",
        "LeftShoulder": "LeftShoulder", "LeftArm": "LeftArm", "LeftForeArm": "LeftForeArm",
        "LeftHand": "LeftHand",
        "RightShoulder": "RightShoulder", "RightArm": "RightArm", "RightForeArm": "RightForeArm",
        "RightHand": "RightHand",
        "LeftFingerBase": None, "LeftHandIndex1": None, "LThumb": None,
        "RightFingerBase": None, "RightHandIndex1": None, "RThumb": None,
    }},
    approximate={
        "Spine1": "CMU has three spine joints between Hips and Chest; SOMA has Spine1, Spine2, Chest",
        "Chest": "CMU's Spine1 carries the shoulders and neck, as SOMA's Chest does; no separate Chest row",
        "Neck2": "CMU's Neck1 is the second neck joint; SOMA's Neck2 sits between it and Head",
        "LeftToeBase": "the foot ends here: no toe-end joint in CMU",
        "LeftHand": "one joint per hand; its finger joints are unnamed",
    },
    verified=(
        "Hierarchy read from the BVH (names and parents, one clip). Bone lengths from the "
        "offsets: thigh 7.2-7.5, shin 7.5, foot to toe base 2.4 (file units). Left vs right: "
        "for every frame of 01_01 the LeftUpLeg-RightUpLeg, LeftArm-RightArm and "
        "LeftHand-RightHand vectors point the same way as up x toe direction (1.000)."
    ),
)

STYLE100 = Skeleton(
    key="100style",
    title="100STYLE (23 joints, 5 end sites)",
    forms={"bvh": {
        "Hips": "Hips",
        "Chest": "Spine1", "Chest2": "Spine2", "Chest3": None, "Chest4": "Chest",
        "Neck": "Neck1", "Head": "Head",
        "RightHip": "RightLeg", "RightKnee": "RightShin", "RightAnkle": "RightFoot",
        "RightToe": "RightToeBase",
        "LeftHip": "LeftLeg", "LeftKnee": "LeftShin", "LeftAnkle": "LeftFoot",
        "LeftToe": "LeftToeBase",
        "RightCollar": "RightShoulder", "RightShoulder": "RightArm", "RightElbow": "RightForeArm",
        "RightWrist": "RightHand",
        "LeftCollar": "LeftShoulder", "LeftShoulder": "LeftArm", "LeftElbow": "LeftForeArm",
        "LeftWrist": "LeftHand",
    }},
    approximate={
        "Spine1": "100STYLE has four spine joints (Chest to Chest4); Chest3 is left unnamed",
        "Chest": "Chest4 carries the collars and neck, as SOMA's Chest does",
        "Neck2": "one neck joint: Neck stands for Neck1, Neck2 is missing",
        "LeftToeBase": "the foot ends here: no toe-end joint",
        "LeftHand": "a wrist with no fingers",
    },
    verified=(
        "Hierarchy and bone lengths from one clip's offsets (thigh 43.7, shin 43.2, ankle to "
        "toe 21.5 in the file's units; arms 15.8 collar, 31 upper arm, 25.5 forearm). Left vs "
        "right: for every frame of Morris_FW the hip, shoulder and elbow vectors agree with "
        "up x toe direction (1.000)."
    ),
)

ACCAD = Skeleton(
    key="accad",
    title="ACCAD (22 joints, 5 end sites; 296 of 304 clips)",
    forms={"bvh": {
        "Hips": "Hips", "ToSpine": "Spine1", "Spine": "Spine2", "Spine1": "Chest",
        "Neck": "Neck1", "Head": "Head",
        "LeftUpLeg": "LeftLeg", "LeftLeg": "LeftShin", "LeftFoot": "LeftFoot",
        "LeftToeBase": "LeftToeBase",
        "RightUpLeg": "RightLeg", "RightLeg": "RightShin", "RightFoot": "RightFoot",
        "RightToeBase": "RightToeBase",
        "LeftShoulder": "LeftShoulder", "LeftArm": "LeftArm", "LeftForeArm": "LeftForeArm",
        "LeftHand": "LeftHand",
        "RightShoulder": "RightShoulder", "RightArm": "RightArm", "RightForeArm": "RightForeArm",
        "RightHand": "RightHand",
    }},
    approximate={
        "Spine1": "ToSpine is the first of three spine joints; Spine is the second, as in SOMA",
        "Neck2": "one neck joint: Neck stands for Neck1, Neck2 is missing",
        "LeftToeBase": "the foot ends here: no toe-end joint",
        "LeftHand": "a wrist with no fingers",
    },
    verified=(
        "Hierarchy and bone lengths from the offsets of Male2_B17 (thigh 42.9, shin 42.8, "
        "ankle to toe 14.2 in the file's units). Left vs right: for every frame the hip, arm and "
        "hand vectors agree with up x toe direction (1.000). Zero-rotation arms in this file "
        "do not form a T-pose, so arm lengths were not used."
    ),
)

ACCAD_SHORT = Skeleton(
    key="accad-short",
    title="ACCAD, 21-joint variant (Male2_C19; 3 clips)",
    forms={"bvh": {
        "Hips": "Hips", "Spine": "Spine1", "Spine1": "Chest",
        "Neck": "Neck1", "Head": "Head",
        "LeftUpLeg": "LeftLeg", "LeftLeg": "LeftShin", "LeftFoot": "LeftFoot",
        "LeftToeBase": "LeftToeBase",
        "RightUpLeg": "RightLeg", "RightLeg": "RightShin", "RightFoot": "RightFoot",
        "RightToeBase": "RightToeBase",
        "LeftShoulder": "LeftShoulder", "LeftArm": "LeftArm", "LeftForeArm": "LeftForeArm",
        "LeftHand": "LeftHand",
        "RightShoulder": "RightShoulder", "RightArm": "RightArm", "RightForeArm": "RightForeArm",
        "RightHand": "RightHand",
    }},
    approximate={
        "Spine1": "this variant has two spine joints between Hips and Chest, not three: Spine is "
                  "SOMA's Spine1 here, and Spine2 is missing",
        "Neck2": "one neck joint: Neck stands for Neck1, Neck2 is missing",
        "LeftToeBase": "the foot ends here: no toe-end joint",
    },
    verified=(
        "Hierarchy from Male2_C19 (the spine has no ToSpine, so Spine is the first spine joint "
        "and the one below Chest). Left vs right per frame on that clip: legs and arms agree "
        "with up x toe direction on 100% of frames, hands 97%. Legs and arms as in accad."
    ),
)

SKELETONS = {s.key: s for s in (
    Skeleton(
        key="mhr",
        title="our capture (MHR, 126 joints plus body_world)",
        forms=_mhr_forms(),
        approximate={
            "Spine1": "four spine joints run from Hips to the shoulder line (34, 35, 36, 37); "
                      "36 is left unnamed. SOMA's Chest sits lower, under longer shoulder bones",
            "Chest": "the joint at shoulder height that carries both clavicles and the neck",
            "Neck1": "the only neck joint; SOMA's Neck2 is missing",
            "Head": "the head's base joint (113), about where SOMA's Head sits",
            "HeadEnd": "the top-most joint of the head (126)",
            "LeftHand": "the wrist joint the fingers hang from (78); 77 is a zero-length helper at the same point",
        },
        verified=(
            "Left vs right per frame on one of our captures (private, read locally only): hips, "
            "shoulders and the wrist vectors agree with up x toe direction on 100% of frames "
            "(hands 96.6%). Toe direction taken from ankle 4 to ball 8, and 20 to 24. Thigh 43 cm, "
            "shin 40 cm, ankle to ball 14.3 cm (SOMA: 43.2, 42.3, 14.2). Arms: clavicle 12-16 cm, "
            "upper arm 27, forearm 27-28. Ball 8 is the leaf that touches the floor, and 7 is a "
            "higher helper; the feet, ankles and ball match SOMA's distances. Heights above Hips "
            "at frame 0: Head 61 cm (SOMA 60), HeadEnd 80 (76), Neck1 52 (46). Finger "
            "joints are not named: the captured hands are curled, so the rest-pose checks do not "
            "apply. Names are SOMA's by correspondence; MHR's own joint list was not available."
        ),
    ),
    CMU, STYLE100, ACCAD, ACCAD_SHORT,
)}


def skeleton(key):
    try:
        return SKELETONS[key]
    except KeyError:
        raise KeyError(f"no skeleton {key!r}: known {', '.join(SKELETONS)}") from None


def standard(key, name):
    return skeleton(key).standard(name)


def native(key, standard_name, form=None):
    return skeleton(key).native(standard_name, form)

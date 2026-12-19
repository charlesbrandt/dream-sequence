"""Every generated sound: name -> (prompt, seconds, takes). Edit here, then run jobs.py."""
SFX = {
    # beds
    "room_day":    ("Quiet room tone of a small old apartment, a cast iron radiator ticking now and then, very faint distant city traffic outside a closed window.", 20, 6),
    "room_night":  ("Silent apartment at night, a low steady room hum and a slow quiet clock ticking, very peaceful.", 20, 6),
    "city_window": ("Muffled busy New York street heard from indoors through window glass, car engines, a faraway horn, footsteps.", 12, 6),
    "kitchen_bed": ("A small busy kitchen, bowls and spoons clinking, flour being sifted, light movement, no talking.", 10, 6),
    "eating_walla": ("Relaxed friends eating together, soft unintelligible murmur of conversation, plates and forks clinking.", 10, 8),
    # the city
    "siren_far":   ("A single police siren wailing very far away across a city at night, faint and distant.", 8, 6),
    "pigeon":      ("A pigeon making its soft rolling coo, hoo hoo hroooo, hoo hoo hroooo, bird calls clearly audible, close.", 6, 10),
    "taxi_pass":   ("A car driving past on a city street, engine and tyres, one short friendly horn toot.", 6, 8),
    # James
    "paw_steps":   ("A cat walking on old wooden floorboards, soft light padding paw footsteps, a small floor creak, very close.", 6, 10),
    "mrrp":        ("A house cat makes one short friendly trill, mrrp, close to the microphone, quiet room.", 3, 14),
    "purr":        ("A cat purring loudly and steadily right against the microphone, deep rhythmic rumbling purr.", 10, 14),
    "snore":       ("A sleeping cat breathing slowly and peacefully with a tiny soft snore, very close.", 8, 8),
    "cushion_pad": ("A cat kneading a soft blanket, gentle repeating muffled thumps and soft fabric rustle, close to the microphone.", 8, 10),
    # arriving
    "knock":       ("Three cheerful knocks on a wooden apartment door.", 3, 8),
    "door_open":   ("An old wooden door unlatching and creaking open.", 3, 8),
    "boing":       ("A short playful springy cartoon boing, a single bounce.", 2, 14),
    "whoosh":      ("A quick light airy whoosh of something rushing in and stopping.", 2, 10),
    "bags":        ("Crinkling and rustling of a paper grocery bag being carried and shifted, close, crisp paper sounds.", 4, 8),
    "hello_walla": ("Four friends arriving at a door, all talking cheerfully at once, happy unintelligible greetings.", 4, 10),
    # the kitchen
    "knife_chop":  ("A single knife cut through soft dough ending with one knock on a wooden cutting board.", 2, 10),
    "dough_thump": ("One soft heavy thump of a lump of dough slapped onto a floured wooden counter.", 2, 14),
    "butter_cut":  ("A metal pastry cutter working butter into flour in a ceramic bowl, rhythmic scraping.", 6, 8),
    "pan_grease":  ("Gently rubbing butter around a metal baking pan, soft metallic swishing and light taps.", 6, 8),
    "giggle":      ("A young woman stifling a quiet giggle behind her hand, trying hard not to laugh.", 3, 10),
    # the table
    "plate_down":  ("A ceramic plate set down gently on a wooden table, one soft clink, quiet room.", 3, 12),
    "butter_sizzle": ("Butter melting on a hot fresh biscuit, a very soft tiny sizzle.", 5, 6),
    "cutlery":     ("A single small ceramic clink of a mug set down on a table.", 2, 8),
    "laugh_group": ("A small group of adult friends laughing warmly together in a cosy living room.", 4, 12),
    # added after the first listen: the laugh track and the heavy footsteps
    "laugh_soft":  ("Three friends in a small living room laughing quietly and warmly together, a few real giggles and chuckles, breathy, intimate, close, no audience, no applause, no crowd.", 4, 14),
    "chuckle":     ("One person chuckling softly to themselves, warm, low, amused, close up, quiet room.", 3, 14),
    "paw_soft":    ("A small cat padding slowly across a wooden floor, very soft muffled pat pat pat of paws, light, quiet, close, no meowing.", 6, 14),
    "crunch":      ("Someone taking one bite of a warm flaky biscuit, soft crumbly crunch.", 2, 10),
    # leaving
    "stairs":      ("Several people walking down a wooden stairwell, footsteps fading away, echoing.", 7, 8),
    "door_far":    ("A heavy front door closing far below in an echoing stairwell, one dull thud.", 4, 8),
}

# instrumental cues: name -> (description, seconds, bpm)
MUSIC = {
    "alone":   ("gentle solo felt piano with a soft clarinet, slow, sparse, warm and contented, lots of space, children's picture book score, instrumental", 30, 72),
    "guests":  ("light bouncy small ensemble, pizzicato strings, clarinet, ukulele, glockenspiel, brushed percussion, cheerful and quietly funny, children's picture book score, instrumental", 40, 112),
    "kitchen": ("playful little waltz for accordion, pizzicato double bass and clarinet, busy and cheerful, small kitchen, instrumental", 30, 132),
    "supper":  ("warm mellow jazz trio, upright bass, brushed drums and soft piano, relaxed happy evening with friends, instrumental", 30, 88),
    "lullaby": ("tiny music box and soft cello lullaby, very slow and quiet, peaceful bedtime ending, instrumental", 30, 60),
}
MUSIC_TAKES = {"ace": 5, "mm3": 3}

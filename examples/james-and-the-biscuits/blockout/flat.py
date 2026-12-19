"""The layout of James's flat: the one place its dimensions live.

Metres, the axes of shots.py: x east, y toward the window, z up. floorplan.py
draws it. Rectangles are (x0, y0, x1, y1).
"""
MAIN = (-2.05, -2.1, 2.05, 1.9)
KITCHEN = (2.05, -2.1, 5.25, 1.0)          # 3.2 x 3.1
HALL = (-1.95, -4.1, -0.55, -2.1)
LANDING = (-2.5, -5.0, 0.2, -4.1)
BEDROOM = (-5.05, -4.1, -2.05, -0.7)       # 3.0 x 3.4, west of the hall
BATHROOM = (-0.55, -4.1, 1.35, -2.1)       # 1.9 x 2.0, east of the hall
BEDROOM_DOOR = (-3.15, -2.25)               # y span, in the hall's west wall, bottom quarter cut off
BATH_DOOR = (-3.15, -2.25)                  # y span, in the hall's east wall, bottom quarter cut off
THRESHOLD = (-2.05, BEDROOM_DOOR[0], -1.95, BEDROOM_DOOR[1])  # floor in the bedroom doorway
# the first four are the rooms a south cut keeps or drops by position (sets.the_flat)
FLOORS = (MAIN, KITCHEN, HALL, LANDING, BEDROOM, BATHROOM, THRESHOLD)

WINDOW = (-0.6, 0.6)                       # x span, in the north wall
BEDROOM_WINDOW = (-4.15, -2.95)            # x span, in the bedroom's north wall
# South walls of the two new rooms stand just inside the line y = -4.1, hidden behind the stairwell's.
BACK = -3.97
HALL_DOOR = (-1.7, -0.8)                   # x span, at y = -2.1, bottom quarter cut off
FRONT_DOOR = (-1.7, -0.8)                  # x span, at y = -4.1, whole
KITCHEN_DOOR = (-1.45, -0.55)              # y span, at x = 2.05, bottom quarter cut off

# wall runs (x0, y0, x1, y1), leaving the window and the three doorways open
WALLS = (
    (-2.05, 1.9, WINDOW[0], 1.9), (WINDOW[1], 1.9, 2.05, 1.9),
    (-2.05, -2.1, -2.05, 1.9),
    (2.05, -2.1, 2.05, KITCHEN_DOOR[0]), (2.05, KITCHEN_DOOR[1], 2.05, 1.9),
    (-2.05, -2.1, HALL_DOOR[0], -2.1), (HALL_DOOR[1], -2.1, 2.05, -2.1),
    (2.05, 1.0, 5.25, 1.0), (5.25, -2.1, 5.25, 1.0), (2.05, -2.1, 5.25, -2.1),
    (-1.95, -4.1, -1.95, BEDROOM_DOOR[0]), (-1.95, BEDROOM_DOOR[1], -1.95, -2.1),
    (-0.55, -4.1, -0.55, BATH_DOOR[0]), (-0.55, BATH_DOOR[1], -0.55, -2.1),
    # bedroom (its east wall above the hall is the main room's) and bathroom (north likewise)
    (-5.05, -0.7, BEDROOM_WINDOW[0], -0.7), (BEDROOM_WINDOW[1], -0.7, -2.15, -0.7),
    (-5.05, -4.1, -5.05, -0.7), (-5.05, BACK, -2.05, BACK),
    (1.35, -4.1, 1.35, -2.1), (-0.45, BACK, 1.35, BACK),
    (-1.95, -4.1, FRONT_DOOR[0], -4.1), (FRONT_DOOR[1], -4.1, -0.55, -4.1),
)

SHELVES = ((-1.80, 1.62, -0.78, 1.86), (0.74, 1.62, 1.84, 1.86), (-1.99, 0.45, -1.75, 1.59))
RADIATOR = (-0.45, 1.72, 0.45, 1.84)
ARMCHAIR = (1.22, 0.90, -28)               # centre, yaw
SOFA = (0.55, -1.75, 1.30, 0.10)           # 0.75 of walkway behind it to the kitchen door
JAMES_STACK = (0.0, 0.15)
STACKS = ((-1.05, 1.25), (-0.66, 1.50), (-1.45, -0.05))

# kitchen
COUNTERS = ((2.15, 0.52, 5.20, 0.98), (4.75, -0.10, 5.20, 0.48), (3.10, -2.05, 5.20, -1.60))
FRIDGE = (4.55, -0.95, 5.25, -0.25)        # on the east wall, clear of the corners, door faces west
FRIDGE_HINGE = (4.55, -0.95)               # so the door swings out into the room
TABLE = (3.30, -1.25, 3.80, 0.00)          # where the dough is worked

# bedroom and bathroom
BED = (-5.0, -2.75, -3.0, -1.35)           # full size, head to the west, walkable on both long sides
NIGHTSTAND = (-5.0, -1.32, -4.55, -0.87)
WARDROBE = (-3.55, -3.95, -2.35, -3.42)
BEDROOM_SHELF = (-2.82, -1.07, -2.17, -0.83)
TUB = (-0.20, -3.95, 1.30, -3.27)
TOILET = (0.80, -3.02, 1.30, -2.62)
SINK = (0.55, -2.61, 1.05, -2.23)

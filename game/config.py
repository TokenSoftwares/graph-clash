"""Gameplay tuning constants.

Everything that affects balance or feel lives here so it can be adjusted
without touching game logic.
"""

GAME_TITLE = "GRAPH CLASH"
GAME_SUBTITLE = "Equation Artillery"
VERSION = "1.0.0"

# --- Display -----------------------------------------------------------------
SCREEN_W, SCREEN_H = 1280, 720
FPS = 60

# --- World / coordinate system (mathematical units, +y is up) ----------------
WORLD_BOUNDS = (-30.0, -15.0, 30.0, 15.0)  # xmin, ymin, xmax, ymax
CELL_SIZE = 0.25  # size of one destructible terrain cell in world units

# --- Health and damage -------------------------------------------------------
MAX_HP = 100
DIRECT_HIT_DAMAGE = 25
SPLASH_DAMAGE = 10        # damage to players caught near an explosion
SPLASH_RADIUS = 1.4       # measured from the impact point to the player's edge
CRATER_RADIUS = 1.2       # radius of destructible terrain removed by impacts
SELF_DAMAGE = False       # can a shooter be hurt by their own splash?

# --- Bodies and projectiles --------------------------------------------------
PLAYER_RADIUS = 0.6
PROJECTILE_RADIUS = 0.1
PROJECTILE_SPEED = 22.0   # world units per second
MAX_FLIGHT_TIME = 4.0     # very long paths are sped up to finish within this
GRAVITY = 40.0            # used when terrain under a player is destroyed
MAX_FALL_SPEED = 30.0

# --- Trajectory tracing ------------------------------------------------------
TRACE_TARGET_SEGMENT = 0.08   # preferred distance between path samples
TRACE_MAX_SEGMENT = 0.15      # longer steps are refined
TRACE_MAX_JUMP = 2.0          # vertical jumps beyond this end the shot (asymptote)
TRACE_INITIAL_DT = 0.02
TRACE_MIN_DT = 1e-5
TRACE_MAX_DT = 0.1
TRACE_MAX_POINTS = 12000
TRACE_MAX_LENGTH = 600.0
COLLISION_STEP = 0.06         # continuous collision sub-sampling distance
# If f(0) is undefined (e.g. log(x)), the curve starts from the first of these
# local x offsets where f is defined.
START_OFFSETS = (0.0, 0.001, 0.01, 0.05, 0.1)

# --- Equation limits ---------------------------------------------------------
MAX_EQUATION_LENGTH = 160
MAX_AST_NODES = 160

# --- Match setup -------------------------------------------------------------
MIN_PARTICIPANTS = 2
TURNS_PER_PLAYER_LIMIT = 15  # round ends after 15 x players turns; most HP wins
# Match formats (round counts, tiebreaks) live in game/turn_manager.py: MATCH_FORMATS.
MAX_PARTICIPANTS = 6
TURN_TIMER_OPTIONS = (0, 30, 45, 60, 90)
AI_DIFFICULTIES = ("Easy", "Medium", "Hard")
PREVIEW_MODES = ("Full", "Partial", "Off")
PARTIAL_PREVIEW_LENGTH = 9.0  # world units shown in "Partial" preview mode

# Order = default colour for seats 1, 2, 3... It is chosen so the first players' colours stay
# distinguishable under protanopia/deuteranopia/tritanopia too (see docs/UX_AUDIT.md, P2).
PLAYER_COLORS = [
    ("Blue", (64, 156, 255)),
    ("Orange", (255, 150, 60)),
    ("Red", (255, 84, 104)),
    ("Cyan", (60, 228, 236)),
    ("Yellow", (255, 214, 72)),
    ("Pink", (255, 120, 200)),
    ("Green", (80, 230, 140)),
    ("Purple", (186, 110, 255)),
]

BOT_NAMES = ["Euler", "Gauss", "Noether", "Turing", "Lovelace", "Riemann", "Hypatia", "Fermat"]

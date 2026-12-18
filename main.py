# Apple Catcher - pygame-native rewrite.
#
# Everything is drawn to a fixed-size 500x500 "canvas" Surface using native
# pygame calls (pygame.Rect, pygame.draw, pygame.font, Sprite/Group). The
# canvas is then scaled once to the live window, so the game scales cleanly
# without any per-primitive scaling math.
import math
import asyncio

import pygame 
import random
import os
import json
import copy
from apple import Apple
from booster import Booster
pygame.init()

CANVAS_SIZE = (500, 500)
WHITE = (255, 255, 255)

screen = pygame.display.set_mode((650, 650), pygame.RESIZABLE)
pygame.display.set_caption("Apple Catcher")
canvas = pygame.Surface(CANVAS_SIZE)    
clock = pygame.time.Clock()
running = True


# ----------------------------------------------------------------------
# Save data
# ----------------------------------------------------------------------

SAVE_PATH = "save.json"
# Template for save.json. Anything missing from the file is filled in from here.
DEFAULT_SAVE = {
    "version": 1,
    "alps": 0,                # shared currency for every shop
    "settings": {
        "bg_index": 0,        # index into bgColors
        "show_cords": False,
        "difficulty": 3,      # 1, 2, or 3 (matches start_game)
    },
    "solo": {
        "high_score": {"1": 0, "2": 0, "3": 0},  # keyed by level
        "owned":    {"orange": False, "pear": False, "trail": False},
        "equipped": {"orange": False, "pear": False, "trail": False},
    },
    "players": {
        "p1": {
            "wins": 0,
            "owned":    {"orange": False, "pear": False, "trail": False},
            "equipped": {"orange": False, "pear": False, "trail": False},
        },
        "p2": {
            "wins": 0,
            "owned":    {"orange": False, "pear": False, "trail": False},
            "equipped": {"orange": False, "pear": False, "trail": False},
        },
    },
}


def merge(defaults, loaded):
    """Fill in any keys missing from an older save file."""
    out = copy.deepcopy(defaults)
    for k, v in loaded.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


def load_data():
    try:
        with open(SAVE_PATH) as f:
            return merge(DEFAULT_SAVE, json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        return copy.deepcopy(DEFAULT_SAVE)


def save_data(data):
    tmp = SAVE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, SAVE_PATH)  # atomic: a crash mid-write keeps the old save

def sync_data():
    data["alps"] = alps
    data["settings"]["bg_index"] = bgIndex
    data["settings"]["show_cords"] = showCords
    data["settings"]["difficulty"] = difficulty
    data["solo"]["owned"]["orange"] = orangeOwned
    data["solo"]["equipped"]["orange"] = orangeEquipped
    data["solo"]["owned"]["pear"] = pearOwned
    data["solo"]["equipped"]["pear"] = pearEquipped
    data["solo"]["owned"]["trail"] = trailOwned
    data["solo"]["equipped"]["trail"] = trailEquipped
    data["players"]["p1"]["owned"]["orange"] = p1_orangeOwned
    data["players"]["p1"]["equipped"]["orange"] = p1_orangeEquipped
    data["players"]["p1"]["owned"]["pear"] = p1_pearOwned
    data["players"]["p1"]["equipped"]["pear"] = p1_pearEquipped
    data["players"]["p1"]["owned"]["trail"] = p1_trailOwned
    data["players"]["p1"]["equipped"]["trail"] = p1_trailEquipped
    data["players"]["p2"]["owned"]["orange"] = p2_orangeOwned
    data["players"]["p2"]["equipped"]["orange"] = p2_orangeEquipped
    data["players"]["p2"]["owned"]["pear"] = p2_pearOwned
    data["players"]["p2"]["equipped"]["pear"] = p2_pearEquipped
    data["players"]["p2"]["owned"]["trail"] = p2_trailOwned
    data["players"]["p2"]["equipped"]["trail"] = p2_trailEquipped
    data["solo"]["high_score"]["1"] = highScore1
    data["solo"]["high_score"]["2"] = highScore2
    data["solo"]["high_score"]["3"] = highScore3

def save_game():
    sync_data()
    save_data(data) 

# ----------------------------------------------------------------------
# Asset loading
# ----------------------------------------------------------------------

def load_img(filename):
    path = os.path.join("assets", filename)
    try:
        return pygame.image.load(path).convert_alpha()
    except Exception:
        return None


alpsimg = load_img("pixil-frame-0 (6).png")
pauseimg = load_img("pause.png")
heart = load_img("heartemoji.png")
resumeimg = load_img("resume.png")
basket = load_img("download__4_-removebg-preview.png")
orange = load_img("ORANGE.png")
pear = load_img("PEAR.png")
settings_img = load_img("settings.png")
trail_img = load_img("trail.png")


# ----------------------------------------------------------------------
# Native drawing helpers (cached fonts + cached scaled images)
# ----------------------------------------------------------------------

_font_cache = {}
_scaled_cache = {}


def get_font(size):
    font = _font_cache.get(size)
    if font is None:
        font = pygame.font.Font(None, size)
        _font_cache[size] = font
    return font


def draw_img(img, x, y, w, h):
    """Blit an image scaled to (w, h) at (x, y). Scaled results are cached."""
    if img is None:
        return
    key = (id(img), w, h)
    scaled = _scaled_cache.get(key)
    if scaled is None:
        scaled = pygame.transform.scale(img, (w, h))
        _scaled_cache[key] = scaled
    canvas.blit(scaled, (x, y))


def draw_text(msg, x, y, size, color, anchor="topleft"):
    surf = get_font(size).render(str(msg), True, color)
    canvas.blit(surf, surf.get_rect(**{anchor: (x, y)}))


def draw_text_centered(msg, rect, size, color):
    surf = get_font(size).render(str(msg), True, color)
    canvas.blit(surf, surf.get_rect(center=rect.center))

def format_time(seconds):
    minutes = seconds // 60
    seconds = seconds % 60
    return f"{minutes}:{seconds:02d}"

def display_time_left():
    global timeLeft
    draw_text("Time Left: " + format_time(timeLeft), 176, 28, 25, (255, 0, 0), anchor="midleft")


# ----------------------------------------------------------------------
# Layout: button hitboxes as pygame.Rect (canvas space)
# ----------------------------------------------------------------------

BTN_PAUSE = pygame.Rect(447, 10, 50, 50)
BTN_MENU_PAUSED = pygame.Rect(320, 11, 100, 50)
BTN_SETTINGS_PAUSED = pygame.Rect(254, 11, 50, 50)

BTN_1V1_RESUME = pygame.Rect(447, 10, 50, 50)
BTN_1V1_PAUSE = pygame.Rect(448.5, 448, 50, 50)

BTN_LEVEL1 = pygame.Rect(75, 200, 100, 50)
BTN_LEVEL2 = pygame.Rect(200, 200, 100, 50)
BTN_LEVEL3 = pygame.Rect(325, 200, 100, 50)
BTN_SHOP = pygame.Rect(200, 350, 100, 50)
BTN_SETTINGS_MENU = pygame.Rect(0, 0, 50, 50)
BTN_CONTINUE = pygame.Rect(50, 0, 100, 50)
BTN_1V1 = pygame.Rect(200,280,100,50)
BTN_SETTINGS_BACK = pygame.Rect(410, 460, 90, 40)
BTN_BG_COLOR = pygame.Rect(110, 120, 270, 50)
BTN_CORDS = pygame.Rect(110, 180, 270, 50)

BTN_GAMEOVER_MENU = pygame.Rect(150, 300, 200, 50)

BTN_SHOP_BACK = pygame.Rect(0, 430, 100, 69)
SHOP_ORANGE = pygame.Rect(10, 150, 80, 30)
SHOP_PEAR = pygame.Rect(120, 150, 80, 30)
SHOP_TRAIL = pygame.Rect(230, 150, 80, 30)
BTN_P1_1V1_SHOP = pygame.Rect(386,390,100,50)
BTN_P2_1V1_SHOP = pygame.Rect(386,390,100,50)


# ----------------------------------------------------------------------
# Game state
# ----------------------------------------------------------------------
data = load_data()

basket_rect = pygame.Rect(191, 220, 100, 50)

player1_pos = pygame.Vector2(100, 400)
player2_pos = pygame.Vector2(400, 400)

player1_rect = pygame.Rect(player1_pos.x, player1_pos.y, 100, 50)
player2_rect = pygame.Rect(player2_pos.x, player2_pos.y, 100, 50)

apples = pygame.sprite.Group()
boosters = pygame.sprite.Group()
score = 0   
p1_score = 0
p2_score = 0
lives = 3
difficulty = data["settings"]["difficulty"]
gameState = "menu"
previousState = "menu"
alps = data["alps"]
speed = 9
p1_speed = 9
p2_speed = 9
baseSpeed = 9
baseSpeed_1v1 = 9
baseSpeed_1v1 = 9
speedBoostTimer = 0
p1_speedBoostTimer = 0
p2_speedBoostTimer = 0
boostAmount = 4
boostAmount_1v1 = 4 
boostLength = 150
boosterSpawnCooldown = 0
p1_boosterSpawnCooldown = 0
p2_boosterSpawnCooldown = 0 
trailPoints = []
p1_trailPoints = []
p2_trailPoints = []
trailMaxLength = 30
save = False
saveLevel = 1
showCords = data["settings"]["show_cords"]
timerEvent = pygame.USEREVENT + 1
TIMER_MS = 900  # posted manually in main(); pygame.time.set_timer isn't supported under pygbag/WASM
timeLeft = 90
tiebreaker_apples = 11
tiebreaker_text_counter = 0
text_counter_1v1 = 0

bgColors = [
    (21, 39, 237), (219, 98, 22), (56, 217, 75), (245, 232, 93),
    (0, 255, 0), (255, 255, 0), (0, 255, 255), (255, 0, 255),
    (255, 165, 0), (128, 0, 128), (255, 192, 203), (165, 42, 42),
    (0, 128, 0), (0, 0, 128), (0, 128, 128), (128, 128, 0), (128, 128, 128),
]
bgIndex = data["settings"]["bg_index"]
bgSettings = [
    (30, 30, 30), (219, 98, 22), (56, 217, 75), (245, 232, 93),
    (0, 255, 0), (255, 255, 0), (0, 255, 255), (255, 0, 255),
    (255, 165, 0), (128, 0, 128), (255, 192, 203), (165, 42, 42),
    (0, 128, 0), (0, 0, 128), (0, 128, 128), (128, 128, 0), (128, 128, 128),
]

orangeOwned = data["solo"]["owned"]["orange"]
orangeEquipped = data["solo"]["equipped"]["orange"]
p1_orangeOwned = data["players"]["p1"]["owned"]["orange"]
p1_orangeEquipped = data["players"]["p1"]["equipped"]["orange"]
p2_orangeOwned = data["players"]["p2"]["owned"]["orange"]
p2_orangeEquipped = data["players"]["p2"]["equipped"]["orange"]
pearOwned = data["solo"]["owned"]["pear"]
pearEquipped = data["solo"]["equipped"]["pear"]
p1_pearOwned  = data["players"]["p1"]["owned"]["pear"]
p1_pearEquipped = data["players"]["p1"]["equipped"]["pear"]
p2_pearOwned = data["players"]["p2"]["owned"]["pear"]
p2_pearEquipped = data["players"]["p2"]["equipped"]["pear"]
trailOwned = data["solo"]["owned"]["trail"]
trailEquipped = data["solo"]["equipped"]["trail"]
p1_trailOwned = data["players"]["p1"]["owned"]["trail"]
p1_trailEquipped = data["players"]["p1"]["equipped"]["trail"]
p2_trailOwned = data["players"]["p2"]["owned"]["trail"]
p2_trailEquipped = data["players"]["p2"]["equipped"]["trail"]
highScore1 = data["solo"]["high_score"]["1"]
highScore2 = data["solo"]["high_score"]["2"]
highScore3 = data["solo"]["high_score"]["3"]
orangeBoughtFlashFrames = pearBoughtFlashFrames = trailBoughtFlashFrames = 0
BOUGHT_FLASH_MAX = 45



# Faint red trail stamp, built once.
trail_stamp = pygame.Surface((10, 10), pygame.SRCALPHA)
pygame.draw.circle(trail_stamp, (237, 9, 9, 80), (5, 5), 5)


# ----------------------------------------------------------------------
# Game helpers
# ----------------------------------------------------------------------

def current_basket_img(hasPear, hasOrange):
    if hasPear:
        return pear
    if hasOrange:
        return orange
    return basket


def viewport():
    """Largest canvas-aspect rect centered in the window (black bars fill the rest)."""
    w, h = screen.get_size()
    scale = min(w / CANVAS_SIZE[0], h / CANVAS_SIZE[1])
    rect = pygame.Rect(0, 0, max(int(CANVAS_SIZE[0] * scale), 1),
                       max(int(CANVAS_SIZE[1] * scale), 1))
    rect.center = (w // 2, h // 2)
    return rect


def to_canvas(pos):
    """Map a window-space point into canvas space."""
    mx, my = pos
    view = viewport()
    return ((mx - view.x) * CANVAS_SIZE[0] / view.w,
            (my - view.y) * CANVAS_SIZE[1] / view.h)


def mouse_canvas():
    """Current mouse position mapped from window space into canvas space."""
    return to_canvas(pygame.mouse.get_pos())


def draw_trail():
    for (x, y) in trailPoints:
        canvas.blit(trail_stamp, trail_stamp.get_rect(center=(x, y)))

def p1_draw_trail():
    for (x, y) in p1_trailPoints:
        canvas.blit(trail_stamp, trail_stamp.get_rect(center=(x, y)))

def p2_draw_trail():
    for (x, y) in p2_trailPoints:
        canvas.blit(trail_stamp, trail_stamp.get_rect(center=(x, y)))


def show_score():
    draw_text("Score: " + str(score), 41, 25, 25, WHITE)


def show_lives():
    for i in range(lives):
        draw_img(heart, 330 + i * 50, 425, 70, 50)


def start_game(level):
    global difficulty, baseSpeed, saveLevel, speed, speedBoostTimer, gameState
    global score, lives, alps, save, timeLeft
    if level == 1:
        difficulty, baseSpeed, saveLevel = 1, 9, 1
    elif level == 2:
        difficulty, baseSpeed, saveLevel = 2, 9, 2
    elif level == 3:
        difficulty, baseSpeed, saveLevel = 3, 11, 3
    speed = baseSpeed
    speedBoostTimer = 0
    boosters.empty()
    apples.empty()
    score = 0
    lives = 3
    basket_rect.topleft = (191, 220)
    gameState = "play"


# ----------------------------------------------------------------------
# Event handling
# ----------------------------------------------------------------------

def handle_keydown(event):
    global gameState, showCords, bgIndex
    k = event.key

    if gameState == "menu":
        if k == pygame.K_1:
            start_game(1)
        elif k == pygame.K_2:
            start_game(2)
        elif k == pygame.K_3:
            start_game(3)
        elif k == pygame.K_BACKQUOTE:
            gameState = "shop"
        elif k == pygame.K_s:
            gameState = "settings"
        elif k == pygame.K_c:
            gameState = "paused"
    elif gameState == "shop":
        if k in (pygame.K_t, pygame.K_b):
            gameState = "menu"
    elif gameState == "settings":
        if k == pygame.K_b:
            gameState = "menu"
        elif k == pygame.K_c:
            showCords = False
        elif k == pygame.K_g:
            bgIndex = (bgIndex + 1) % len(bgColors)
    elif gameState == "paused":
        if k == pygame.K_q:
            gameState = "play"
        elif k == pygame.K_b:
            gameState = "menu"
        elif k == pygame.K_s:
            gameState = "settings"
    elif gameState == "play":
        if k == pygame.K_BACKQUOTE:
            gameState = "paused"
    elif gameState == "gameOver":
        if k == pygame.K_SPACE:
            gameState = "menu"


def handle_mouse_click(pos):
    global gameState, save, previousState, bgIndex, showCords
    global orangeOwned, orangeEquipped, alps, orangeBoughtFlashFrames
    global pearOwned, pearEquipped, pearBoughtFlashFrames
    global trailOwned, trailEquipped, trailPoints, trailBoughtFlashFrames, score, lives
    global speedBoostTimer, speed, player1_rect, player2_rect, p1_score, p2_score, timeLeft, tiebreaker_apples,p1_pearOwned,p1_pearEquipped,p2_pearOwned,p2_pearEquipped,p1_orangeOwned,p1_orangeEquipped,p2_orangeOwned,p2_orangeEquipped,p1_trailOwned,p1_trailEquipped,p2_trailOwned,p2_trailEquipped
    global text_counter_1v1,tiebreaker_text_counter
    p = to_canvas(pos)
    gs = gameState

    if BTN_PAUSE.collidepoint(p):
        if gs == "play":
            gameState = "paused"
            save_game()
            return
        if gs == "paused":
            gameState = "play"
            save_game()
            return
    
    # if BTN_1V1_PAUSE.collidepoint(p):
    #     if gs == "1v1":
    #         gameState = "paused1v1"
    #         return
    
    if BTN_1V1_RESUME.collidepoint(p):
        if gs == "paused1v1":
            gameState = "1v1"
            return

    if gs == "paused":
        if BTN_MENU_PAUSED.collidepoint(p):
            gameState = "menu"
            save = True
            return
        if BTN_SETTINGS_PAUSED.collidepoint(p):
            previousState = "paused"
            gameState = "settings"
            return

    if gs == "settings":
        if BTN_SETTINGS_BACK.collidepoint(p):
            gameState = previousState
            save_game()
            return
        if BTN_BG_COLOR.collidepoint(p):
            bgIndex = (bgIndex + 1) % len(bgColors)
            return
        if BTN_CORDS.collidepoint(p):
            showCords = not showCords
            return

    if gs == "menu":
        if BTN_LEVEL1.collidepoint(p):
            start_game(1)
            return
        if BTN_LEVEL2.collidepoint(p):
            start_game(2)
            return
        if BTN_LEVEL3.collidepoint(p):
            start_game(3)
            return
        if BTN_SHOP.collidepoint(p):
            gameState = "shop"
            return
        if BTN_SETTINGS_MENU.collidepoint(p):
            previousState = "menu"
            gameState = "settings"
            return
        if BTN_1V1.collidepoint(p):
            gameState = "p1_1v1_shop"
            return
        


        
        if save and BTN_CONTINUE.collidepoint(p):
            gameState = "paused"
            return

    if gs == "gameOver":
        if BTN_GAMEOVER_MENU.collidepoint(p):
            save = False
            apples.empty()
            boosters.empty()
            score = 0
            lives = 3
            gameState = "menu" 
            speedBoostTimer = 0
            speed = baseSpeed
            basket_rect.topleft = (191, 220)
            trailPoints = []
            save_game()
            return
    
    if gs == "gameOver1v1":
        if BTN_GAMEOVER_MENU.collidepoint(p):
            save = False
            apples.empty()
            boosters.empty()
            gameState = "menu"
            speedBoostTimer = 0
            speed = baseSpeed
            basket_rect.topleft = (191, 220)
            trailPoints = []
            player1_rect.x = 100
            player1_rect.y = 400
            player2_rect.x = 400
            player2_rect.y = 400
            p1_score = 0
            p2_score = 0
            timeLeft = 90
            save_game()
            return
    

    if gs == "shop" :
        if BTN_SHOP_BACK.collidepoint(p):
            gameState = "menu"
            save_game()
            return
        if SHOP_ORANGE.collidepoint(p):
            if orangeBoughtFlashFrames > 0:
                return
            if not orangeOwned:
                if alps >= 6:
                    orangeOwned = True
                    orangeEquipped = False
                    alps -= 6
                    orangeBoughtFlashFrames = BOUGHT_FLASH_MAX
                return
            orangeEquipped = not orangeEquipped
            if orangeEquipped:
                pearEquipped = False
            return
        if SHOP_PEAR.collidepoint(p):
            if pearBoughtFlashFrames > 0:
                return
            if not pearOwned:
                if alps >= 8:
                    pearOwned = True
                    alps -= 8
                    pearBoughtFlashFrames = BOUGHT_FLASH_MAX
                return
            pearEquipped = not pearEquipped
            if pearEquipped:
                orangeEquipped = False
            return
        if SHOP_TRAIL.collidepoint(p):
            if trailBoughtFlashFrames > 0:
                return
            if not trailOwned:
                if alps >= 9:
                    trailOwned = True
                    alps -= 9
                    trailBoughtFlashFrames = BOUGHT_FLASH_MAX
                return
            trailEquipped = not trailEquipped
            trailPoints = []
            save_game()
            return


    if gs == "p1_1v1_shop":
        if BTN_P1_1V1_SHOP.collidepoint(p):
                    gameState = "p2_1v1_shop"    
                    return
        if BTN_SHOP_BACK.collidepoint(p):
            gameState = "menu"
            return
        if SHOP_ORANGE.collidepoint(p):
            if orangeBoughtFlashFrames > 0:
                return
            if not p1_orangeOwned:
                if alps >= 6:
                    p1_orangeOwned = True
                    p1_orangeEquipped = False
                    alps -= 6
                    orangeBoughtFlashFrames = BOUGHT_FLASH_MAX
                return
            p1_orangeEquipped = not p1_orangeEquipped
            if p1_orangeEquipped:
                p1_pearEquipped = False

        if BTN_P1_1V1_SHOP.collidepoint(p):
            gameState = "p2_1v1_shop"   
            return

        if SHOP_PEAR.collidepoint(p):
            if pearBoughtFlashFrames > 0:
                return
            if not p1_pearOwned:
                if alps >= 8:
                    p1_pearOwned = True
                    alps -= 8
                    pearBoughtFlashFrames = BOUGHT_FLASH_MAX
                return
            p1_pearEquipped = not p1_pearEquipped
            if p1_pearEquipped:
                p1_orangeEquipped = False
            return
        if SHOP_TRAIL.collidepoint(p):
            if trailBoughtFlashFrames > 0:
                return
            if not p1_trailOwned:
                if alps >= 9:
                    p1_trailOwned = True
                    alps -= 9
                    trailBoughtFlashFrames = BOUGHT_FLASH_MAX
                return
            p1_trailEquipped = not p1_trailEquipped
            trailPoints = []
            save_game()
            return

    if gs == "p2_1v1_shop":
        if BTN_SHOP_BACK.collidepoint(p):
            gameState = "p1_1v1_shop"
            return

        if BTN_P2_1V1_SHOP.collidepoint(p):
            gameState = "1v1"
            text_counter_1v1=0
            return
        
        
        if SHOP_ORANGE.collidepoint(p):
            if orangeBoughtFlashFrames > 0:
                return
            if not p2_orangeOwned:
                if alps >= 6:
                    p2_orangeOwned = True
                    p2_orangeEquipped = False
                    alps -= 6
                    orangeBoughtFlashFrames = BOUGHT_FLASH_MAX
                return
            p2_orangeEquipped = not p2_orangeEquipped
            if p2_orangeEquipped:
                p2_pearEquipped = False
            return
        if SHOP_PEAR.collidepoint(p):
            if pearBoughtFlashFrames > 0:
                return
            if not p2_pearOwned:
                if alps >= 8:
                    p2_pearOwned = True
                    alps -= 8
                    pearBoughtFlashFrames = BOUGHT_FLASH_MAX
                return
            p2_pearEquipped = not p2_pearEquipped
            if p2_pearEquipped:
                p2_orangeEquipped = False
            return
        if SHOP_TRAIL.collidepoint(p):
            if trailBoughtFlashFrames > 0:
                return
            if not p2_trailOwned:
                if alps >= 9:
                    p2_trailOwned = True
                    alps -= 9
                    trailBoughtFlashFrames = BOUGHT_FLASH_MAX
                return
            p2_trailEquipped = not p2_trailEquipped
            trailPoints = []
            save_game()
            return


    if gs == "paused1v1":
        if BTN_MENU_PAUSED.collidepoint(p):
            gameState = "menu"
            save = True
            save_game()
            return
        
        if BTN_SETTINGS_PAUSED.collidepoint(p):
            previousState = "paused1v1"
            gameState = "settings"
            return
        




# ----------------------------------------------------------------------
# Drawing per state
# ----------------------------------------------------------------------

def draw_menu():
    for r in (BTN_LEVEL1, BTN_LEVEL2, BTN_LEVEL3, BTN_SHOP, BTN_SETTINGS_MENU,BTN_1V1):
        pygame.draw.rect(canvas, WHITE, r)
    draw_img(settings_img, -10, 0, 70, 50)

    c = (31, 150, 255)
    draw_text_centered("Level 1", BTN_LEVEL1, 20, c)
    draw_text_centered("Level 2", BTN_LEVEL2, 20, c)
    draw_text_centered("Level 3", BTN_LEVEL3, 20, c)
    draw_text_centered("Shop", BTN_SHOP, 20, c)
    draw_text_centered("1v1",BTN_1V1,20,c)
    if save:
        pygame.draw.rect(canvas, WHITE, BTN_CONTINUE)
        draw_text_centered("Continue", pygame.Rect(50, 0, 100, 25), 17, (31, 150, 25))
        draw_text_centered("Level " + str(saveLevel),
                           pygame.Rect(50, 25, 100, 25), 17, (31, 150, 25))


def _draw_shop_item(item_rect, icon_rect, owned, equipped, flash, cost, hovered):
    pygame.draw.rect(canvas, WHITE, icon_rect)
    pygame.draw.rect(canvas, WHITE, item_rect)
    if flash > 0:
        draw_text_centered("Bought", item_rect, 20, (0, 128, 0))
    elif not owned:
        if hovered:
            if alps >= cost:
                draw_text_centered("Buy", item_rect, 20, (0, 128, 0))
            else:
                draw_text_centered("Not enough", item_rect, 13, (232, 46, 53))
        else:
            draw_text_centered(str(cost) + " Alps", item_rect, 20, (237, 141, 45))
    elif equipped:
        draw_text_centered("Unequip", item_rect, 18, (237, 141, 45))
    else:
        draw_text_centered("Equip", item_rect, 20, (0, 128, 0) if hovered else (237, 141, 45))


def draw_shop():
    global p
    p = mouse_canvas()

    draw_img(alpsimg, 330, 387, 200, 200)
    draw_text(":", 455, 463, 20, (48, 217, 205))
    draw_text(str(alps), 465, 465, 20, (48, 217, 205))

    pygame.draw.rect(canvas, WHITE, pygame.Rect(0, 0, 500, 50))
    draw_text_centered("WELCOME TO THE SHOP", pygame.Rect(0, 0, 500, 50), 40, (237, 22, 22))

    pygame.draw.rect(canvas, WHITE, BTN_SHOP_BACK)
    draw_text_centered("Back To Menu", BTN_SHOP_BACK, 14, (237, 22, 22))

    _draw_shop_item(SHOP_ORANGE, pygame.Rect(10, 70, 80, 70), orangeOwned,
                    orangeEquipped, orangeBoughtFlashFrames, 6, SHOP_ORANGE.collidepoint(p))
    draw_img(orange, 20, 70, 60, 60)

    _draw_shop_item(SHOP_PEAR, pygame.Rect(120, 70, 80, 70), pearOwned,
                    pearEquipped, pearBoughtFlashFrames, 8, SHOP_PEAR.collidepoint(p))
    draw_img(pear, 121, 64, 80, 80)

    _draw_shop_item(SHOP_TRAIL, pygame.Rect(230, 71, 80, 70), trailOwned,
                    trailEquipped, trailBoughtFlashFrames, 9, SHOP_TRAIL.collidepoint(p))
    draw_img(trail_img, 240, 76, 60, 60)

def draw_p1_1v1_shop():
    global p
    p = mouse_canvas()

    draw_img(alpsimg, 330, 387, 200, 200)
    draw_text(":", 455, 463, 20, (48, 217, 205))
    draw_text(str(alps), 465, 465, 20, (48, 217, 205))

    pygame.draw.rect(canvas, WHITE, pygame.Rect(0, 0, 500, 50))
    draw_text_centered("PLAYER 1 CHOOSE YOUR ITEMS", pygame.Rect(0, 0, 500, 50), 40, (237, 22, 22))

    pygame.draw.rect(canvas, WHITE, BTN_SHOP_BACK)
    draw_text_centered("Back To Menu", BTN_SHOP_BACK, 14, (237, 22, 22))

    _draw_shop_item(SHOP_ORANGE, pygame.Rect(10, 70, 80, 70), p1_orangeOwned,
                    p1_orangeEquipped, orangeBoughtFlashFrames, 6, SHOP_ORANGE.collidepoint(p))
    draw_img(orange, 20, 70, 60, 60)

    _draw_shop_item(SHOP_PEAR, pygame.Rect(120, 70, 80, 70), p1_pearOwned,
                    p1_pearEquipped, pearBoughtFlashFrames, 8, SHOP_PEAR.collidepoint(p))
    draw_img(pear, 121, 64, 80, 80)

    _draw_shop_item(SHOP_TRAIL, pygame.Rect(230, 71, 80, 70), p1_trailOwned,
                    p1_trailEquipped, trailBoughtFlashFrames, 9, SHOP_TRAIL.collidepoint(p))
    draw_img(trail_img, 240, 76, 60, 60)
 
    pygame.draw.rect(canvas,WHITE,BTN_P1_1V1_SHOP)
    draw_text_centered("Next", BTN_P1_1V1_SHOP,25,(230,22,22))



def draw_p2_1v1_shop():
    global p
    p = mouse_canvas()


    draw_img(alpsimg, 330, 387, 200, 200)
    draw_text(":", 455, 463, 20, (48, 217, 205))
    draw_text(str(alps), 465, 465, 20, (48, 217, 205))

    pygame.draw.rect(canvas, WHITE, pygame.Rect(0, 0, 500, 50))
    draw_text_centered("PLAYER 2 CHOOSE YOUR ITEMS", pygame.Rect(0, 0, 500, 50), 40, (184, 138, 13))

    pygame.draw.rect(canvas, WHITE, BTN_SHOP_BACK)
    draw_text_centered("Back", BTN_SHOP_BACK, 25, (184, 138, 13))

    _draw_shop_item(SHOP_ORANGE, pygame.Rect(10, 70, 80, 70), p2_orangeOwned,
                    p2_orangeEquipped, orangeBoughtFlashFrames, 6, SHOP_ORANGE.collidepoint(p))
    draw_img(orange, 20, 70, 60, 60)

    _draw_shop_item(SHOP_PEAR, pygame.Rect(120, 70, 80, 70), p2_pearOwned,
                    p2_pearEquipped, pearBoughtFlashFrames, 8, SHOP_PEAR.collidepoint(p))
    draw_img(pear, 121, 64, 80, 80)

    _draw_shop_item(SHOP_TRAIL, pygame.Rect(230, 71, 80, 70), p2_trailOwned,
                    p2_trailEquipped, trailBoughtFlashFrames, 9, SHOP_TRAIL.collidepoint(p))
    draw_img(trail_img, 240, 76, 60, 60) 

    pygame.draw.rect(canvas,WHITE,BTN_P2_1V1_SHOP)
    draw_text_centered("Start Game", BTN_P2_1V1_SHOP,25,(184, 138, 13))


def draw_settings():
    canvas.fill(bgSettings[bgIndex])
    draw_text("SETTINGS", 173, 60, 40, WHITE)

    pygame.draw.rect(canvas, WHITE, BTN_SETTINGS_BACK, border_radius=15)
    draw_text_centered("Back", BTN_SETTINGS_BACK, 18, (0, 0, 0))

    pygame.draw.rect(canvas, (220, 220, 220), BTN_BG_COLOR, border_radius=15)
    draw_text_centered("Change background color", BTN_BG_COLOR, 18, (0, 0, 0))

    pygame.draw.rect(canvas, (220, 220, 220), BTN_CORDS, border_radius=15)
    draw_text_centered("Coords:ON" if showCords else "Coords:OFF", BTN_CORDS, 18, (0, 0, 0))
    


def draw_basket_and_entities():
    if trailEquipped:
        draw_trail()
    draw_img(current_basket_img(pearEquipped, orangeEquipped), basket_rect.x, basket_rect.y, 100, 50)
    apples.draw(canvas)
    boosters.draw(canvas)
    show_score()
    show_lives()
    
def draw_basket_and_entities_1v1():

    if p1_trailEquipped:
        p1_draw_trail()
    if p2_trailEquipped:
        p2_draw_trail()

    draw_img(current_basket_img(p1_pearEquipped, p1_orangeEquipped), player1_rect.x, player1_rect.y, 100, 50)
    draw_img(current_basket_img(p2_pearEquipped,p2_orangeEquipped), player2_rect.x, player2_rect.y, 100, 50)
    
    draw_text("Player 1", player1_rect.x+22, player1_rect.y+29.5, 20, (237, 22, 22))
    draw_text("Player 2", player2_rect.x+22, player2_rect.y+29.5, 20, (255, 255, 0))

    draw_text("Player 1 score: " + str(p1_score), 20, 20, 20, (237, 22, 22))
    draw_text("Player 2 score: " + str(p2_score), 350, 20, 20, (255, 255, 0))
    
    apples.draw(canvas) 


    


def draw_paused():
    draw_basket_and_entities()
    
    draw_img(alpsimg, 220, -50, 200, 200)
    draw_text(":", 345, 27, 20, (48, 217, 205))
    draw_text(str(alps), 357, 27, 20, (48, 217, 205))

    pygame.draw.rect(canvas, WHITE, BTN_PAUSE, border_radius=15)
    draw_img(resumeimg, 447, 10, 50, 50)
    pygame.draw.rect(canvas, WHITE, BTN_MENU_PAUSED, border_radius=15)
    draw_text_centered("Menu", BTN_MENU_PAUSED, 20, (0, 0, 0))
    pygame.draw.rect(canvas, WHITE, BTN_SETTINGS_PAUSED, border_radius=15)
    draw_img(settings_img, 244, 11, 70, 50)
    


    if speedBoostTimer > 0:
        draw_text("BOOST READY", 180, 80, 20, (255, 240, 0))

# def draw_paused1v1():
#     draw_basket_and_entities_1v1()

#     pygame.draw.rect(canvas, WHITE, BTN_PAUSE, border_radius=15)
#     draw_img(resumeimg, 448, 11, 50, 50)
#     pygame.draw.rect(canvas, WHITE, BTN_MENU_PAUSED, border_radius=15)
#     draw_text_centered("Menu", BTN_MENU_PAUSED, 20, (0, 0, 0))
#     pygame.draw.rect(canvas, WHITE, BTN_SETTINGS_PAUSED, border_radius=15)
#     draw_img(settings_img, 244, 11, 70, 50)

  

#     apples.draw(canvas)

def draw_game_over():
    global highScore1
    canvas.fill((0, 0, 0))
    draw_text("GAME OVER", 55, 190, 90, (80, 240, 31))
    draw_text("Final Score: " + str(score), 166, 395, 35, (73, 217, 48))
    pygame.draw.rect(canvas, (80, 240, 31), BTN_GAMEOVER_MENU, border_radius=15)
    draw_text_centered("MENU", BTN_GAMEOVER_MENU, 40, (35, 161, 156))
    if score > highScore1:
        highScore1 = score
        save_game()
    draw_text("High Score: " + str(highScore1), 166, 435, 35, (73, 217, 48))

def draw_1v1_game_over():
    canvas.fill((0, 0, 0))

    if p1_score > p2_score:
        winner = "Player 1 wins!"
        draw_text(winner, 163, 395, 35, (237, 22, 22))
    else:
        winner = "Player 2 wins!"
        draw_text (winner, 163, 395, 35, (255, 255, 0))
    
    
    draw_text("GAME OVER", 55, 190, 90, (80, 240, 31))
    
    pygame.draw.rect(canvas, (80, 240, 31), BTN_GAMEOVER_MENU, border_radius=15)
    draw_text_centered("MENU", BTN_GAMEOVER_MENU, 40, (35, 161, 156))

def update_and_draw_play():
    global speed, speedBoostTimer, boosterSpawnCooldown, score, lives, alps, gameState,timeLeft

    if random.randint(1, 57) == 8:
        apples.add(Apple(difficulty))

    if boosterSpawnCooldown > 0:
        boosterSpawnCooldown -= 1
    elif random.randint(1, 220) == 12:
        boosters.add(Booster())
        boosterSpawnCooldown = 120

    if speedBoostTimer > 0:
        speedBoostTimer -= 1
        speed = baseSpeed + boostAmount
    else:
        speed = baseSpeed

    if trailEquipped:
        trailPoints.append((basket_rect.x + 50, basket_rect.y + 30))
        if len(trailPoints) > trailMaxLength:
            trailPoints.pop(0)
        draw_trail()

    draw_img(alpsimg, 220, -45, 200, 200)
    draw_text(":", 345, 27, 20, (48, 217, 205))
    draw_text(str(alps), 357, 27, 20, (48, 217, 205))

    draw_img(current_basket_img(pearEquipped,orangeEquipped), basket_rect.x, basket_rect.y, 100, 50)

    # Apples: a loose catch box around the basket; missed if they fall past 425.
    catch_box = pygame.Rect(basket_rect.x - 49, basket_rect.y - 49, 149, 49)
    apples.update()
    for apple in list(apples):
        if apple.rect.top >= 425:
            apple.kill()
            lives -= 1
        elif catch_box.collidepoint(apple.rect.topleft):
            apple.kill()
            score += 1
            if (difficulty == 1 and score % 5 == 0) or \
               (difficulty == 3 and score % 3 == 0) or \
               (difficulty == 6 and score % 2 == 0):
                alps += 1
    apples.draw(canvas)

    # Boosters.
    boost_box = pygame.Rect(basket_rect.x - 20, basket_rect.y - 35, 120, 55)
    boosters.update()
    for booster in list(boosters):
        if booster.rect.centery > 520:
            booster.kill()
        elif boost_box.collidepoint(booster.rect.center):
            booster.kill()
            speedBoostTimer = boostLength
    boosters.draw(canvas)

    if speedBoostTimer > 0:
        draw_text("Boost!", 227, 65, 22, (255, 230, 0))

    if lives <= 0:
        gameState = "gameOver"

    show_score()
    show_lives()

    pygame.draw.rect(canvas, WHITE, BTN_PAUSE, border_radius=15)
    draw_img(pauseimg, 446, 10, 50, 50)


def draw_1v1():
    global p1_score, p2_score, timeLeft, difficulty, p1_speed, p2_speed, boosterSpawnCooldown ,boosters, p1_speedBoostTimer, p2_speedBoostTimer, boostLength, boostAmount,text_counter_1v1
    global player1_rect,player2_rect,bgIndex,bgColors
    canvas.fill(bgColors[bgIndex])

    text_counter_1v1 += 1
    if text_counter_1v1 < 240:
            countdownNum = 4 - (text_counter_1v1 / 60)
            countdownNum = math.floor(countdownNum)
            if text_counter_1v1 >= 180:
                draw_text("GO", 225, 210, 40, (255, 0, 0))
                draw_text("Catch those apples!", 114 , 250, 40, (255, 0, 0))

            else:
                draw_text(countdownNum, 240, 222, 40, (255, 0, 0))
            
            player1_rect = pygame.Rect(100,400,120, 55)
            player2_rect = pygame.Rect(400,400,120,55)    
    else:
    
        p1_speed = 9
        p2_speed = 9

        if boosterSpawnCooldown > 0:
            boosterSpawnCooldown -= 1
        elif random.randint(1, 220) == 12:
            boosters.add(Booster())
            boosterSpawnCooldown = 300

        p1_boost_box = pygame.Rect(player1_rect.x - 20, player1_rect.y - 35, 120, 55)
        p2_boost_box = pygame.Rect(player2_rect.x - 20, player2_rect.y - 35, 120, 55)

        boosters.update()
        for booster in list(boosters):
            if booster.rect.centery > 520:
                booster.kill()
            elif p1_boost_box.collidepoint(booster.rect.center): 
                booster.kill()
                p1_speedBoostTimer = boostLength
            elif p2_boost_box.collidepoint(booster.rect.center):
                booster.kill()
                p2_speedBoostTimer = boostLength   

        boosters.draw(canvas)
        
        if p1_speedBoostTimer > 0:
            p1_speedBoostTimer -= 1
            p1_speed = baseSpeed_1v1 + boostAmount_1v1
        else:
            p1_speed = baseSpeed_1v1   

        if p2_speedBoostTimer > 0:
            p2_speedBoostTimer -= 1
            p2_speed = baseSpeed_1v1 + boostAmount_1v1
        else:
            p2_speed = baseSpeed_1v1   





        display_time_left()

        if p1_trailEquipped:
            p1_trailPoints.append((player1_rect.x + 50, player1_rect.y + 30))
            if len(p1_trailPoints) > trailMaxLength:
                p1_trailPoints.pop(0)
            draw_trail()

        if p2_trailEquipped:
            p2_trailPoints.append((player2_rect.x + 50, player2_rect.y + 30))
            if len(p2_trailPoints) > trailMaxLength:
                p2_trailPoints.pop(0)
            draw_trail()

            
        if random.randint(1, 57) == 8:
            apples.add(Apple(4))
        apples.update()
            
        player1_hitbox = pygame.Rect(player1_rect.x - 49, player1_rect.y - 49, 149, 49)
        player2_hitbox = pygame.Rect(player2_rect.x - 49, player2_rect.y - 49, 149, 49)
            
        for apple in list(apples):
            if apple.rect.top >= 425:
                apple.kill()
            elif player1_hitbox.collidepoint(apple.rect.topleft):
                apple.kill()
                p1_score += 1
            elif player2_hitbox.collidepoint(apple.rect.topleft):
                apple.kill()
                p2_score += 1

        draw_basket_and_entities_1v1()
    
    
def draw_tiebreaker():
    global p1_score, p2_score, tiebreaker_apples, gameState, apples,tiebreaker_text_counter
    global player1_rect,player2_rect
    canvas.fill(bgColors[bgIndex])
    tiebreaker_text_counter += 1
    if tiebreaker_text_counter < 240:
        countdownNum = 4 - (tiebreaker_text_counter / 60)
        countdownNum = math.floor(countdownNum)
        if tiebreaker_text_counter >= 180:
            draw_text("TIEBREAKER!", 150, 200, 40, (255, 0, 0))
            draw_text("First to 11 wins!", 143 , 250, 40, (255, 0, 0))
        else:      
            
            draw_text(countdownNum, 240, 222, 40, (255, 0, 0))
                        
        player1_rect = pygame.Rect(100,400,120, 55)
        player2_rect = pygame.Rect(400,400,120,55)      
    else:
        draw_text("Apples left: " + str(tiebreaker_apples), 176, 28, 25, (255, 0, 0), anchor="midleft")

        if not apples:
            apples.add(Apple(3))
        
            

                
        apples.update()
        
        player1_hitbox = pygame.Rect(player1_rect.x - 49, player1_rect.y - 49, 149, 49)
        player2_hitbox = pygame.Rect(player2_rect.x - 49, player2_rect.y - 49, 149, 49)
        
        for apple in list(apples):
                if apple.rect.top >= 425:
                    apple.kill()    
                elif player1_hitbox.collidepoint(apple.rect.topleft):
                    apple.kill()
                    tiebreaker_apples -= 1
                    p1_score += 1
                elif player2_hitbox.collidepoint(apple.rect.topleft):
                    apple.kill()
                    tiebreaker_apples -= 1
                    p2_score += 1
                    
        if tiebreaker_apples <= 0 and not apples:
            print("game over")
            gameState = "gameOver1v1"

        draw_basket_and_entities_1v1()


# ----------------------------------------------------------------------
# Main loop
# ----------------------------------------------------------------------

async def main():
    global event, gameState, keys, mx, my, orangeBoughtFlashFrames, p1_score, p2_score, pearBoughtFlashFrames, player1_pos, player1_rect, player2_pos, player2_rect, running, screen, tiebreaker_apples, tiebreaker_text_counter, timeLeft, trailBoughtFlashFrames, view
    next_timer_tick = pygame.time.get_ticks() + TIMER_MS
    while running:
        if pygame.time.get_ticks() >= next_timer_tick:
            next_timer_tick += TIMER_MS
            pygame.event.post(pygame.event.Event(timerEvent))
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.VIDEORESIZE:
                screen = pygame.display.set_mode((max(event.w, 1), max(event.h, 1)),
                                                 pygame.RESIZABLE)
            elif event.type == pygame.KEYDOWN:
                handle_keydown(event)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                handle_mouse_click(event.pos)

            elif event.type == timerEvent:
                if timeLeft > 0 and gameState == "1v1":
                    timeLeft -= 1
                    display_time_left()
                elif timeLeft <= 0 and gameState == "1v1":
                    if p1_score != p2_score:
                        gameState = "gameOver1v1"
                        timeLeft = 90
                    else:
                        gameState = "tiebreaker"
                        apples.empty()
                        print(apples)
                        player1_pos = pygame.Vector2(100, 400)
                        player2_pos = pygame.Vector2(400, 400)
                        p1_score = 0
                        p2_score = 0
                        tiebreaker_apples = 11
                        tiebreaker_text_counter = 0
                        player1_rect = pygame.Rect(player1_pos.x, player1_pos.y, 100, 50)
                        player2_rect = pygame.Rect(player2_pos.x, player2_pos.y, 100, 50)


        

        if gameState == "play":
            keys = pygame.key.get_pressed()
            if (keys[pygame.K_LEFT] or keys[pygame.K_a]) and basket_rect.x >= 0:
                basket_rect.x -= speed
            if (keys[pygame.K_RIGHT] or keys[pygame.K_d]) and basket_rect.x <= 400:
                basket_rect.x += speed
            if (keys[pygame.K_DOWN] or keys[pygame.K_s]) and basket_rect.y <= 450:
                basket_rect.y += speed
            if (keys[pygame.K_UP] or keys[pygame.K_w]) and basket_rect.y >= 62:
                basket_rect.y -= speed




    
        elif gameState =="1v1":
            keys = pygame.key.get_pressed()
            if (keys[pygame.K_a]) and player1_rect.x >= 0:
                player1_rect.x -= p1_speed
            if (keys[pygame.K_d]) and player1_rect.x <= 400:
                player1_rect.x += p1_speed
            if (keys[pygame.K_s]) and player1_rect.y <= 450:
                player1_rect.y += p1_speed
            if (keys[pygame.K_w]) and player1_rect.y >= 40:
                player1_rect.y -= p1_speed

            if (keys[pygame.K_LEFT]) and player2_rect.x >= 0:
                player2_rect.x -= p2_speed
            if (keys[pygame.K_RIGHT]) and player2_rect.x <= 400:
                player2_rect.x += p2_speed
            if (keys[pygame.K_DOWN]) and player2_rect.y <= 450:
                player2_rect.y += p2_speed
            if (keys[pygame.K_UP]) and player2_rect.y >= 40:
                player2_rect.y -= p2_speed

        elif gameState == "tiebreaker" and tiebreaker_text_counter >= 120:
            keys = pygame.key.get_pressed()
            if (keys[pygame.K_a]) and player1_rect.x >= 0:
                player1_rect.x -= p1_speed
            if (keys[pygame.K_d]) and player1_rect.x <= 400:
                player1_rect.x += p1_speed
            if (keys[pygame.K_s]) and player1_rect.y <= 450:
                player1_rect.y += p1_speed
            if (keys[pygame.K_w]) and player1_rect.y >= 40:
                player1_rect.y -= p1_speed

            if (keys[pygame.K_LEFT]) and player2_rect.x >= 0:
                player2_rect.x -= p2_speed
            if (keys[pygame.K_RIGHT]) and player2_rect.x <= 400:
                player2_rect.x += p2_speed
            if (keys[pygame.K_DOWN]) and player2_rect.y <= 450:
                player2_rect.y += p2_speed
            if (keys[pygame.K_UP]) and player2_rect.y >= 32:
                player2_rect.y -= p2_speed

    

        if gameState not in ("settings", "gameOver"):
            canvas.fill(bgColors[bgIndex])
        if gameState in ("1v1", "tiebreaker"):
            canvas.fill(bgColors[bgIndex])

        if orangeBoughtFlashFrames > 0:
            orangeBoughtFlashFrames -= 1
        if pearBoughtFlashFrames > 0:
            pearBoughtFlashFrames -= 1
        if trailBoughtFlashFrames > 0:
            trailBoughtFlashFrames -= 1

        if gameState == "menu":
            draw_menu()
        elif gameState == "shop":
            draw_shop()
        elif gameState == "settings":
            draw_settings()
        elif gameState == "paused":
            draw_paused()
        # elif gameState == "paused1v1":
        #     draw_paused1v1()    
        elif gameState == "gameOver":
            draw_game_over()
        elif gameState == "play":
            update_and_draw_play()
        elif gameState == "1v1":
            draw_1v1()
    
        elif gameState == "p1_1v1_shop":
            draw_p1_1v1_shop()
        elif gameState == "tiebreaker":
            draw_tiebreaker()
        elif gameState == "gameOver1v1":
            draw_1v1_game_over()
        elif gameState == "p2_1v1_shop":
            draw_p2_1v1_shop()

        if showCords:
            mx, my = mouse_canvas()
            draw_text(str(int(mx)) + ", " + str(int(my)), 20, 497, 15, (255, 0, 0),
                      anchor="bottomleft")

        # Scale the fixed canvas into the aspect-correct viewport and present,
        # letterboxing the rest of the window in black.
        # smoothscale anti-aliases the upscale so text/edges aren't pixelated.
        view = viewport()
        screen.fill((0, 0, 0))
        pygame.transform.smoothscale(canvas, view.size, screen.subsurface(view))
        pygame.display.flip()
        clock.tick(60)
        await asyncio.sleep(0)  # yield to the browser event loop (pygbag)

    pygame.quit()


asyncio.run(main())

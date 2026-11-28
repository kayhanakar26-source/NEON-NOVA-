

import array
import json
import math
import os
import random
import sys

try:
    import pygame
except ImportError:
    print("pygame modülü bulunamadı. Lütfen yükleyin: pip install pygame")
    sys.exit(1)

from pygame import Vector2 as V2


W, H = 960, 720
FPS = 60
SAVE_FILE = os.path.join(os.path.expanduser("~"), ".neon_nova_save.json")

CYAN = (80, 235, 255)
PINK = (255, 80, 170)
GOLD = (255, 215, 80)
GREEN = (90, 255, 150)
WHITE = (255, 255, 255)
RED = (255, 70, 70)

STATE_MENU, STATE_PLAY, STATE_PAUSE, STATE_OVER = "menu", "play", "pause", "over"


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def lerp(a, b, t):
    return a + (b - a) * t


def scale_color(c, k):
    """Rengi k ile çarpar (0..1 karartır, >1 aydınlatır)."""
    return (clamp(int(c[0] * k), 0, 255),
            clamp(int(c[1] * k), 0, 255),
            clamp(int(c[2] * k), 0, 255))


def hsv(h, s=0.7, v=1.0):
    c = pygame.Color(0)
    c.hsva = (h % 360, s * 100, v * 100, 100)
    return (c.r, c.g, c.b)


def xform(points, pos, angle):
    """Yerel noktaları döndürüp pos'a taşır. angle derece."""
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    return [(pos[0] + x * c - y * s, pos[1] + x * s + y * c) for x, y in points]


_glow_cache = {}


def glow_surface(radius, color):
    key = (radius, color)
    s = _glow_cache.get(key)
    if s is None:
        s = pygame.Surface((radius * 2, radius * 2))
        s.fill((0, 0, 0))
        for r in range(radius, 0, -2):
            t = 1 - r / radius
            pygame.draw.circle(s, scale_color(color, t * t), (radius, radius), r)
        _glow_cache[key] = s
    return s


def draw_glow(surf, pos, radius, color):
    """Toplamalı (additive) parlama - neon görünümün sırrı."""
    radius = max(4, int(radius))
    s = glow_surface(radius, tuple(color))
    surf.blit(s, (int(pos[0]) - radius, int(pos[1]) - radius),
              special_flags=pygame.BLEND_RGB_ADD)


def load_highscore():
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f:
            return int(json.load(f).get("high", 0))
    except (OSError, ValueError, TypeError):
        return 0


def save_highscore(v):
    try:
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump({"high": int(v)}, f)
    except OSError:
        pass



class Audio:
    def __init__(self):
        self.enabled = False
        self.muted = False
        self.sounds = {}
        try:
            pygame.mixer.init(44100, -16, 1, 512)
            pygame.mixer.set_num_channels(20)
            self.channels = pygame.mixer.get_init()[2]
            self.enabled = True
        except pygame.error:
            return
        mk = self._synth
        self.sounds = {
            "shoot":   mk(900, 420, 0.07, 0.10, "square"),
            "hit":     mk(320, 120, 0.05, 0.14, "saw", 0.3),
            "explode": mk(220, 40, 0.38, 0.38, "noise", 0.85),
            "big":     mk(160, 30, 1.00, 0.50, "noise", 0.85),
            "pickup":  mk(500, 1300, 0.22, 0.28, "sine"),
            "hurt":    mk(220, 55, 0.30, 0.40, "saw", 0.4),
            "bomb":    mk(300, 25, 0.90, 0.50, "noise", 0.7),
            "dash":    mk(280, 950, 0.15, 0.22, "sine", 0.2),
            "wave":    mk(440, 880, 0.40, 0.28, "sine"),
            "warning": mk(130, 85, 0.90, 0.30, "square"),
        }

    def _synth(self, f0, f1, dur, vol, kind="square", noise=0.0):
        rate = 44100
        n = int(rate * dur)
        buf = array.array("h")
        phase = 0.0
        for i in range(n):
            t = i / n
            phase += (f0 + (f1 - f0) * t) / rate
            if kind == "square":
                v = 1.0 if (phase % 1.0) < 0.5 else -1.0
            elif kind == "saw":
                v = 2.0 * (phase % 1.0) - 1.0
            elif kind == "sine":
                v = math.sin(math.tau * phase)
            else:
                v = random.uniform(-1, 1)
            if noise and kind != "noise":
                v = v * (1 - noise) + random.uniform(-1, 1) * noise
            elif noise:
                v = v * 0.5 + math.sin(math.tau * phase) * 0.5
            sample = int(v * ((1 - t) ** 2) * vol * 32767)
            buf.append(sample)
            if self.channels == 2:
                buf.append(sample)
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def play(self, name):
        if self.enabled and not self.muted:
            snd = self.sounds.get(name)
            if snd:
                snd.play()

    def toggle(self):
        self.muted = not self.muted



def build_nebula():
    surf = pygame.Surface((W, H * 2))
    for y in range(H * 2):
        k = 0.5 + 0.5 * math.sin(y / (H * 2) * math.tau)
        pygame.draw.line(surf, (int(6 + 8 * k), int(4 + 6 * k), int(20 + 22 * k)),
                         (0, y), (W, y))
    rng = random.Random(7)
    palette = [(60, 20, 110), (20, 60, 120), (110, 20, 70), (20, 90, 90)]
    for _ in range(9):
        r = rng.randint(160, 260)
        draw_glow(surf, (rng.randint(0, W), rng.randint(r, H * 2 - r)), r,
                  rng.choice(palette))
    return surf


class Starfield:
    LAYERS = [(30, 70, 1), (75, 40, 2), (150, 20, 3)]  # hız, adet, boyut

    def __init__(self):
        self.stars = []
        for speed, count, size in self.LAYERS:
            for _ in range(count):
                self.stars.append([random.uniform(0, W), random.uniform(0, H),
                                   speed, size, random.randint(90, 210)])
        self.nebula = build_nebula()
        self.offset = 0.0

    def update(self, dt, boost=1.0):
        self.offset = (self.offset + 18 * dt * boost) % (H * 2)
        for s in self.stars:
            s[1] += s[2] * dt * boost
            if s[1] > H:
                s[1] = -2
                s[0] = random.uniform(0, W)

    def draw(self, surf):
        o = int(self.offset)
        surf.blit(self.nebula, (0, o - H * 2))
        surf.blit(self.nebula, (0, o))
        for x, y, _, size, b in self.stars:
            c = (b, b, min(255, b + 40))
            if size == 1:
                surf.set_at((int(x) % W, int(y) % H), c)
            else:
                pygame.draw.circle(surf, c, (int(x), int(y)), size - 1)



class Particles:
    def __init__(self):
        self.p = []

    def emit(self, pos, color, n, smin=40, smax=260, lmin=0.3, lmax=0.9,
             size=3.0, angle=None, spread=360, drag=1.5):
        for _ in range(n):
            a = random.uniform(0, 360) if angle is None else \
                angle + random.uniform(-spread / 2, spread / 2)
            v = V2(0, 1).rotate(a) * random.uniform(smin, smax)
            life = random.uniform(lmin, lmax)
            self.p.append([pos[0], pos[1], v.x, v.y, life, life,
                           random.uniform(size * 0.6, size * 1.3), color, drag])
        if len(self.p) > 1800:
            del self.p[:len(self.p) - 1800]

    def update(self, dt):
        out = []
        for q in self.p:
            q[4] -= dt
            if q[4] <= 0:
                continue
            k = max(0.0, 1 - q[8] * dt)
            q[2] *= k
            q[3] *= k
            q[0] += q[2] * dt
            q[1] += q[3] * dt
            out.append(q)
        self.p = out

    def draw(self, surf):
        for x, y, _, _, life, mlife, size, col, _ in self.p:
            t = life / mlife
            r = max(1, int(size * t + 0.5))
            pygame.draw.circle(surf, scale_color(col, t), (int(x), int(y)), r)
            if r >= 3 and t > 0.5:
                draw_glow(surf, (x, y), r * 3, scale_color(col, 0.5))


class Shockwaves:
    def __init__(self):
        self.w = []

    def add(self, pos, maxr, color, life=0.45, width=3):
        self.w.append([pos[0], pos[1], maxr, 0.0, life, color, width])

    def update(self, dt):
        for s in self.w:
            s[3] += dt
        self.w = [s for s in self.w if s[3] < s[4]]

    def draw(self, surf):
        for x, y, maxr, t, life, col, width in self.w:
            k = t / life
            r = int(maxr * (1 - (1 - k) ** 2))
            if r > 2:
                pygame.draw.circle(surf, scale_color(col, 1 - k), (int(x), int(y)),
                                   r, max(1, int(width * (1 - k)) + 1))


class FloatTexts:
    def __init__(self):
        self.t = []

    def add(self, text, pos, color=WHITE, life=0.9):
        self.t.append([text, pos[0], pos[1], life, life, color])

    def update(self, dt):
        for f in self.t:
            f[3] -= dt
            f[2] -= 38 * dt
        self.t = [f for f in self.t if f[3] > 0]

    def draw(self, surf, font):
        for text, x, y, life, mlife, col in self.t:
            img = font.render(text, True, scale_color(col, min(1, life / mlife * 1.6)))
            surf.blit(img, img.get_rect(center=(int(x), int(y))))



class PBullet:
    """Oyuncu mermisi."""

    def __init__(self, pos, angle, dmg=1.0):
        a = math.radians(angle)
        self.pos = V2(pos)
        self.vel = V2(math.sin(a), -math.cos(a)) * 780
        self.dmg = dmg
        self.alive = True

    def update(self, dt):
        self.pos += self.vel * dt
        if self.pos.y < -30 or self.pos.x < -30 or self.pos.x > W + 30:
            self.alive = False

    def draw(self, surf):
        tail = self.pos - self.vel * 0.028
        draw_glow(surf, self.pos, 14, (30, 110, 140))
        pygame.draw.line(surf, CYAN, tail, self.pos, 3)
        pygame.draw.line(surf, WHITE, tail * 0.3 + self.pos * 0.7, self.pos, 2)


class EBullet:
    """Düşman mermisi."""

    def __init__(self, pos, vel, color, r=5):
        self.pos = V2(pos)
        self.vel = V2(vel)
        self.color = color
        self.r = r
        self.alive = True
            #BİTMİYO
    def update(self, dt):
        self.pos += self.vel * dt
        if not (-40 < self.pos.x < W + 40 and -40 < self.pos.y < H + 40):
            self.alive = False

    def draw(self, surf):
        draw_glow(surf, self.pos, self.r * 3.2, scale_color(self.color, 0.6))
        pygame.draw.circle(surf, self.color, (int(self.pos.x), int(self.pos.y)), self.r)
        pygame.draw.circle(surf, WHITE, (int(self.pos.x), int(self.pos.y)),
                           max(1, self.r - 2))



SHIP_SHAPE = [(0, -24), (9, -6), (20, 15), (8, 9), (0, 15), (-8, 9), (-20, 15), (-9, -6)]

# (x kayması, açı)  -  silah seviyelerine göre ateş düzeni
WEAPON_PATTERNS = {
    1: [(0, 0)],
    2: [(-9, 0), (9, 0)],
    3: [(0, 0), (-12, -8), (12, 8)],
    4: [(-8, 0), (8, 0), (-16, -10), (16, 10)],
    5: [(0, 0), (-10, -6), (10, 6), (-18, -14), (18, 14)],
}


def draw_player_ship(surf, pos, t, angle=0.0, flame=True, tint=CYAN):
    draw_glow(surf, pos, 46, scale_color(tint, 0.35))
    if flame:
        fl = 12 + 8 * math.sin(t * 40) + random.uniform(0, 5)
        pygame.draw.polygon(surf, (255, 150, 40),
                            xform([(-5, 11), (0, 11 + fl), (5, 11)], pos, angle))
        pygame.draw.polygon(surf, (255, 240, 180),
                            xform([(-2.5, 11), (0, 11 + fl * 0.55), (2.5, 11)], pos, angle))
    poly = xform(SHIP_SHAPE, pos, angle)
    pygame.draw.polygon(surf, (14, 34, 60), poly)
    pygame.draw.polygon(surf, tint, poly, 2)
    pygame.draw.polygon(surf, scale_color(tint, 0.8),
                        xform([(0, -12), (4, 0), (0, 4), (-4, 0)], pos, angle))


class Player:
    SPEED = 390

    def __init__(self):
        self.pos = V2(W / 2, H - 110)
        self.vel = V2()
        self.hp = 100.0
        self.max_hp = 100.0
        self.radius = 9
        self.weapon = 1
        self.bombs = 3
        self.shield = 0.0
        self.invuln = 0.0
        self.fire_cd = 0.0
        self.dash_t = 0.0
        self.dash_cd = 0.0
        self.dash_dir = V2(0, -1)
        self.ghosts = []
        self.alive = True
        self.t = 0.0

    @property
    def dashing(self):
        return self.dash_t > 0

    def try_dash(self, keys):
        if self.dash_cd > 0 or not self.alive:
            return False
        d = self.input_dir(keys)
        self.dash_dir = d if d.length_squared() > 0 else V2(0, -1)
        self.dash_t = 0.17
        self.dash_cd = 1.3
        self.invuln = max(self.invuln, 0.3)
        return True

    @staticmethod
    def input_dir(keys):
        d = V2(0, 0)
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            d.x -= 1
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            d.x += 1
        if keys[pygame.K_UP] or keys[pygame.K_w]:
            d.y -= 1
        if keys[pygame.K_DOWN] or keys[pygame.K_s]:
            d.y += 1
        if d.length_squared() > 0:
            d = d.normalize()
        return d

    def update(self, dt, keys):
        self.t += dt
        if self.alive:
            if self.dash_t > 0:
                self.dash_t -= dt
                self.vel = self.dash_dir * 1150
                self.ghosts.append([V2(self.pos), 0.25])
            else:
                target = self.input_dir(keys) * self.SPEED
                self.vel += (target - self.vel) * min(1.0, 12 * dt)
            self.pos += self.vel * dt
            self.pos.x = clamp(self.pos.x, 24, W - 24)
            self.pos.y = clamp(self.pos.y, 40, H - 30)
        self.fire_cd = max(0.0, self.fire_cd - dt)
        self.invuln = max(0.0, self.invuln - dt)
        self.shield = max(0.0, self.shield - dt)
        self.dash_cd = max(0.0, self.dash_cd - dt)
        for g in self.ghosts:
            g[1] -= dt
        self.ghosts = [g for g in self.ghosts if g[1] > 0]

    def shoot(self):
        """Yeni mermilerin listesini döndürür."""
        if self.fire_cd > 0 or not self.alive:
            return []
        self.fire_cd = 0.17 - 0.01 * self.weapon
        return [PBullet((self.pos.x + ox, self.pos.y - 18), ang)
                for ox, ang in WEAPON_PATTERNS[self.weapon]]

    def draw(self, surf):
        if not self.alive:
            return
        for pos, life in self.ghosts:
            poly = xform(SHIP_SHAPE, pos, 0)
            pygame.draw.polygon(surf, scale_color(CYAN, life * 2.2), poly, 1)
        if self.invuln > 0 and not self.dashing and int(self.invuln * 18) % 2 == 0:
            return
        draw_player_ship(surf, self.pos, self.t, angle=self.vel.x * 0.018)
        if self.shield > 0:
            pulse = 0.6 + 0.4 * math.sin(self.t * 9)
            col = scale_color((90, 150, 255), pulse if self.shield > 2 else
                              pulse * (0.4 + 0.6 * (int(self.t * 12) % 2)))
            pygame.draw.circle(surf, col, (int(self.pos.x), int(self.pos.y)), 32, 2)
            draw_glow(surf, self.pos, 44, scale_color(col, 0.5))



ENEMY_DATA = {
    "drone":   dict(hp=3,  r=16, score=100, color=(255, 80, 130)),
    "swarm":   dict(hp=2,  r=13, score=120, color=(255, 210, 70)),
    "tank":    dict(hp=14, r=26, score=350, color=(255, 130, 50)),
    "spinner": dict(hp=10, r=22, score=400, color=(190, 100, 255)),
}

DRONE_SHAPE = [(0, 17), (15, -6), (9, -15), (0, -7), (-9, -15), (-15, -6)]
SWARM_SHAPE = [(0, 15), (11, -11), (0, -5), (-11, -11)]
TANK_SHAPE = [(0, 27), (22, 11), (27, -12), (11, -25), (-11, -25), (-27, -12), (-22, 11)]
BOSS_SHAPE = [(0, 66), (72, 22), (104, -8), (66, -44), (32, -34), (0, -54),
              (-32, -34), (-66, -44), (-104, -8), (-72, 22)]


class Enemy:
    def __init__(self, game, kind, x):
        d = ENEMY_DATA[kind]
        self.g = game
        self.kind = kind
        self.color = d["color"]
        self.r = d["r"]
        self.score = d["score"]
        self.hp = self.max_hp = d["hp"] * (1 + 0.10 * (game.wave - 1))
        self.pos = V2(x, -40)
        self.vel = V2()
        self.base_x = x
        self.age = 0.0
        self.flash = 0.0
        self.alive = True
        self.shoot_t = random.uniform(0.8, 2.0)
        self.spin = random.uniform(0, 360)
        self.dived = False
        self.is_boss = False
        self.angle = 0.0

    # --- yardımcılar ---
    def hurt(self, dmg):
        self.hp -= dmg
        self.flash = 0.08
        return self.hp <= 0

    def aim(self):
        d = self.g.player.pos - self.pos
        return d.normalize() if d.length_squared() > 1 else V2(0, 1)

    def fire(self, direction, speed=240, r=5, color=None):
        speed *= min(1.5, 1 + 0.02 * self.g.wave)
        self.g.enemy_bullets.append(
            EBullet(self.pos, direction * speed, color or self.color, r))

    # --- davranış ---
    def update(self, dt):
        self.age += dt
        self.flash = max(0.0, self.flash - dt)
        k = self.kind
        if k == "drone":
            self.pos.y += 95 * dt
            self.pos.x = self.base_x + math.sin(self.age * 2.2 + self.spin) * 70
            self.shoot_t -= dt
            if self.shoot_t <= 0 and self.pos.y > 0:
                self.shoot_t = random.uniform(1.6, 2.8)
                self.fire(V2(0, 1), 230)
        elif k == "swarm":
            if self.age < 0.7:
                self.vel = V2(0, 220)
            elif not self.dived:
                self.dived = True
                self.vel = self.aim() * 420
            self.pos += self.vel * dt
            if self.vel.length_squared() > 1:
                self.angle = math.degrees(math.atan2(-self.vel.x, self.vel.y))
        elif k == "tank":
            if self.age > 14:
                self.pos.y += 120 * dt
            else:
                self.pos.y += (120 - self.pos.y) * min(1.0, 2 * dt)
                self.pos.x = self.base_x + math.sin(self.age * 0.6) * 120
                self.shoot_t -= dt
                if self.shoot_t <= 0 and self.pos.y > 20:
                    self.shoot_t = 2.0
                    base = self.aim()
                    for off in (-18, 0, 18):
                        self.fire(base.rotate(off), 250, r=6)
        elif k == "spinner":
            if self.age > 13:
                self.pos.y -= 150 * dt
            else:
                self.pos.y += (140 - self.pos.y) * min(1.0, 2 * dt)
                self.pos.x = self.base_x + math.sin(self.age * 0.5) * 100
                self.shoot_t -= dt
                if self.shoot_t <= 0 and self.pos.y > 20:
                    self.shoot_t = 0.14
                    self.spin += 23
                    for arm in (0, 180):
                        self.fire(V2(0, 1).rotate(self.spin + arm), 190, r=4)
        if (self.pos.y > H + 60 or self.pos.x < -80 or self.pos.x > W + 80
                or (self.age > 1.5 and self.pos.y < -100)):
            self.alive = False

    def draw(self, surf):
        col = WHITE if self.flash > 0 else self.color
        fill = (230, 230, 230) if self.flash > 0 else scale_color(self.color, 0.22)
        draw_glow(surf, self.pos, self.r * 2.4, scale_color(self.color, 0.5))
        k = self.kind
        if k == "drone":
            poly = xform(DRONE_SHAPE, self.pos, 0)
        elif k == "swarm":
            poly = xform(SWARM_SHAPE, self.pos, self.angle)
        elif k == "tank":
            poly = xform(TANK_SHAPE, self.pos, 0)
        else:  # spinner: dönen yıldız
            pts = []
            for i in range(10):
                rr = 23 if i % 2 == 0 else 10
                a = math.radians(self.spin * 1.5 + i * 36)
                pts.append((math.sin(a) * rr, -math.cos(a) * rr))
            poly = xform(pts, self.pos, 0)
        pygame.draw.polygon(surf, fill, poly)
        pygame.draw.polygon(surf, col, poly, 2)
        if k == "tank":
            pygame.draw.circle(surf, col, (int(self.pos.x), int(self.pos.y)), 7, 2)


class Boss(Enemy):
    def __init__(self, game):
        super().__init__(game, "tank", W / 2)
        self.kind = "boss"
        self.is_boss = True
        self.r = 70
        self.color = (255, 60, 100)
        self.score = 5000
        self.hp = self.max_hp = 220 + game.wave * 28
        self.pos = V2(W / 2, -130)
        self.entering = True
        self.patterns = ["aimed", "ring", "spiral", "rest"]
        self.pi = 0
        self.ptime = 0.0
        self.pshot = 0.6
        self.spin = 0.0

    @property
    def phase(self):
        ratio = self.hp / self.max_hp
        return 1 if ratio > 0.66 else (2 if ratio > 0.33 else 3)

    def update(self, dt):
        self.age += dt
        self.flash = max(0.0, self.flash - dt)
        if self.entering:
            self.pos.y += 80 * dt
            if self.pos.y >= 150:
                self.entering = False
            return
        ph = self.phase
        self.pos.x = W / 2 + math.sin(self.age * 0.6) * (240 + 30 * ph)
        self.pos.y = 150 + math.sin(self.age * 1.1) * 18
        pat = self.patterns[self.pi]
        self.ptime += dt
        self.pshot -= dt
        length = 1.0
        if pat == "aimed":
            length = 3.2
            if self.pshot <= 0:
                self.pshot = 0.55 - 0.08 * ph
                base = self.aim()
                n = 3 + ph * 2
                for i in range(n):
                    self.fire(base.rotate((i - (n - 1) / 2) * 9), 270)
        elif pat == "ring":
            length = 3.6
            if self.pshot <= 0:
                self.pshot = 1.0 - 0.15 * ph
                n = 16 + ph * 6
                off = random.uniform(0, 360)
                for i in range(n):
                    self.fire(V2(0, 1).rotate(off + 360 * i / n), 190, r=6)
        elif pat == "spiral":
            length = 3.2
            if self.pshot <= 0:
                self.pshot = 0.09
                self.spin += 15
                arms = min(3, 1 + ph)
                for a in range(arms):
                    self.fire(V2(0, 1).rotate(self.spin + a * 360 / arms), 210, r=4)
        if self.ptime >= length:
            self.ptime = 0.0
            self.pi = (self.pi + 1) % len(self.patterns)
            self.pshot = 0.3

    def draw(self, surf):
        flash = self.flash > 0
        col = WHITE if flash else self.color
        draw_glow(surf, self.pos, 170, scale_color(self.color, 0.45))
        poly = xform(BOSS_SHAPE, self.pos, 0)
        pygame.draw.polygon(surf, (230, 230, 230) if flash else (40, 8, 20), poly)
        pygame.draw.polygon(surf, col, poly, 3)
        inner = xform([(x * 0.55, y * 0.55) for x, y in BOSS_SHAPE], self.pos, 0)
        pygame.draw.polygon(surf, scale_color(self.color, 0.7), inner, 2)
        pulse = 14 + 4 * math.sin(self.age * 6) + (3 - self.phase) * 3
        pygame.draw.circle(surf, col, (int(self.pos.x), int(self.pos.y)), int(pulse))
        pygame.draw.circle(surf, WHITE, (int(self.pos.x), int(self.pos.y)),
                           int(pulse * 0.45))
        draw_glow(surf, self.pos, 60, (200, 40, 60))


POWERUPS = {
    "weapon": ((70, 225, 255), "S"),
    "shield": ((100, 150, 255), "K"),
    "heal":   ((90, 255, 150), "C"),
    "bomb":   ((255, 100, 225), "B"),
}


class PowerUp:
    def __init__(self, pos, kind):
        self.pos = V2(pos)
        self.kind = kind
        self.alive = True
        self.t = random.uniform(0, 6)

    def update(self, dt):
        self.t += dt
        self.pos.y += 70 * dt
        if self.pos.y > H + 30:
            self.alive = False

    def draw(self, surf, font):
        col, letter = POWERUPS[self.kind]
        x = self.pos.x + math.sin(self.t * 3) * 6
        c = (int(x), int(self.pos.y))
        draw_glow(surf, c, 34, scale_color(col, 0.55))
        pts = [(math.cos(self.t * 2 + i * math.pi / 3) * 15,
                math.sin(self.t * 2 + i * math.pi / 3) * 15) for i in range(6)]
        poly = xform(pts, c, 0)
        pygame.draw.polygon(surf, scale_color(col, 0.2), poly)
        pygame.draw.polygon(surf, col, poly, 2)
        img = font.render(letter, True, WHITE)
        surf.blit(img, img.get_rect(center=c))



class Game:
    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 1, 512)
        pygame.init()
        pygame.display.set_caption("NEON NOVA")
        flags = pygame.SCALED | pygame.RESIZABLE
        try:
            self.screen = pygame.display.set_mode((W, H), flags, vsync=1)
        except (pygame.error, TypeError):
            self.screen = pygame.display.set_mode((W, H), flags)
        self.canvas = pygame.Surface((W, H))
        self.clock = pygame.time.Clock()

        names = "segoeui,dejavusans,arial,liberationsans,helvetica"
        self.f_tiny = pygame.font.SysFont(names, 16, bold=True)
        self.f_small = pygame.font.SysFont(names, 20, bold=True)
        self.f_med = pygame.font.SysFont(names, 30, bold=True)
        self.f_big = pygame.font.SysFont(names, 52, bold=True)
        self.f_huge = pygame.font.SysFont(names, 96, bold=True)

        self.audio = Audio()
        self.stars = Starfield()
        self.vignette = pygame.Surface((W, H), pygame.SRCALPHA)
        for i in range(70):
            a = int(150 * (1 - i / 70) ** 2)
            pygame.draw.rect(self.vignette, (0, 0, 0, a), (i, i, W - 2 * i, H - 2 * i), 1)
        self.flash_surf = pygame.Surface((W, H))

        self.high = load_highscore()
        self.state = STATE_MENU
        self.t = 0.0
        self.reset()

    def reset(self):
        self.player = Player()
        self.enemies = []
        self.p_bullets = []
        self.enemy_bullets = []
        self.powerups = []
        self.particles = Particles()
        self.waves_fx = Shockwaves()
        self.texts = FloatTexts()
        self.score = 0
        self.kills = 0
        self.combo = 0
        self.combo_t = 0.0
        self.best_combo = 0
        self.wave = 0
        self.spawn_queue = []
        self.wave_clock = 0.0
        self.intermission = 1.5
        self.banner = ("", 0.0, WHITE)
        self.shake = 0.0
        self.flash = 0.0
        self.flash_color = WHITE
        self.time_scale = 1.0
        self.slowmo_t = 0.0
        self.death_timer = 0.0
        self.play_time = 0.0
        self.new_record = False

    @property
    def multiplier(self):
        return min(8, 1 + self.combo // 4)

    def boss_alive(self):
        return any(e.is_boss for e in self.enemies)

    def add_shake(self, v):
        self.shake = min(26.0, max(self.shake, v))

    def do_flash(self, color, amount):
        self.flash_color = color
        self.flash = max(self.flash, amount)

    def explode(self, pos, color, scale=1.0):
        n = int(34 * scale)
        self.particles.emit(pos, color, n, 60, 320 * scale, 0.3, 1.0, 3.5)
        self.particles.emit(pos, WHITE, int(n * 0.4), 80, 380 * scale, 0.15, 0.5, 2.5)
        self.particles.emit(pos, (255, 190, 80), int(n * 0.5), 30, 200 * scale, 0.4, 1.1, 3)
        self.waves_fx.add(pos, 60 * scale + 30, color)
        self.add_shake(4 * scale)


    def start_wave(self):
        self.wave += 1
        self.wave_clock = 0.0
        self.spawn_queue = []
        if self.wave % 5 == 0:
            self.banner = ("UYARI!  DEV GEMİ YAKLAŞIYOR", 3.0, RED)
            self.spawn_queue.append((2.5, "boss", W / 2))
            self.audio.play("warning")
            return
        self.banner = (f"DALGA {self.wave}", 2.2, CYAN)
        self.audio.play("wave")
        kinds = ["drone"]
        if self.wave >= 2:
            kinds.append("swarm")
        if self.wave >= 3:
            kinds.append("tank")
        if self.wave >= 4:
            kinds.append("spinner")
        budget = min(30, 5 + self.wave * 2)
        t = 0.5
        while budget > 0:
            kind = random.choice(kinds)
            if kind == "tank" and random.random() < 0.5:
                kind = "drone"
            if kind == "drone" and random.random() < 0.45 and budget >= 4:
                n = random.randint(3, 5)  # çizgi formasyonu
                xs = [W * (i + 1) / (n + 1) for i in range(n)]
                for x in xs:
                    self.spawn_queue.append((t, "drone", x))
                budget -= n
                t += 1.4
            else:
                self.spawn_queue.append((t, kind, random.uniform(70, W - 70)))
                budget -= {"tank": 3, "spinner": 3}.get(kind, 1)
                t += random.uniform(0.4, 1.1)
        self.spawn_queue.sort(key=lambda s: s[0])

    def update_waves(self, dt):
        if self.player.alive is False:
            return
        self.wave_clock += dt
        while self.spawn_queue and self.spawn_queue[0][0] <= self.wave_clock:
            _, kind, x = self.spawn_queue.pop(0)
            self.enemies.append(Boss(self) if kind == "boss" else Enemy(self, kind, x))
        if not self.spawn_queue and not self.enemies and self.wave > 0 \
                and self.intermission <= 0:
            self.intermission = 2.6
            bonus = 250 * self.wave
            self.score += bonus
            self.player.hp = min(self.player.max_hp, self.player.hp + 8)
            self.banner = (f"DALGA {self.wave} TEMİZLENDİ   +{bonus}", 2.4, GOLD)
        if self.intermission > 0:
            self.intermission -= dt
            if self.intermission <= 0 and not self.spawn_queue:
                self.start_wave()

    def register_kill(self, e):
        self.combo = self.combo + 1 if self.combo_t > 0 else 1
        self.combo_t = 2.4
        self.best_combo = max(self.best_combo, self.combo)
        self.kills += 1
        pts = e.score * self.multiplier
        self.score += pts
        col = GOLD if self.multiplier > 1 else WHITE
        self.texts.add(f"+{pts}", e.pos, col)

    def kill_enemy(self, e):
        e.alive = False
        self.register_kill(e)
        if e.is_boss:
            for i in range(9):
                p = e.pos + V2(random.uniform(-70, 70), random.uniform(-50, 50))
                self.explode(p, random.choice([RED, GOLD, WHITE, PINK]), 2.0)
            self.explode(e.pos, WHITE, 3.5)
            self.waves_fx.add(e.pos, 800, WHITE, 1.2, 8)
            self.audio.play("big")
            self.do_flash(WHITE, 0.9)
            self.add_shake(24)
            self.slowmo_t = 1.4
            self.enemy_bullets.clear()
            for kind in ("weapon", "heal", "bomb"):
                self.powerups.append(
                    PowerUp(e.pos + V2(random.uniform(-80, 80), random.uniform(-20, 40)), kind))
        else:
            self.explode(e.pos, e.color, 1.0 if e.r < 20 else 1.6)
            self.audio.play("explode")
            chance = 0.12 if e.kind in ("drone", "swarm") else 0.35
            if random.random() < chance:
                kind = random.choices(["weapon", "shield", "heal", "bomb"],
                                      [30, 25, 30, 15])[0]
                self.powerups.append(PowerUp(e.pos, kind))

    def hurt_player(self, amount):
        p = self.player
        if not p.alive or p.invuln > 0 or p.dashing:
            return
        if p.shield > 0:
            p.shield = max(0.0, p.shield - 1.2)
            p.invuln = 0.25
            self.waves_fx.add(p.pos, 60, (100, 150, 255), 0.3)
            self.audio.play("hit")
            return
        p.hp -= amount
        p.invuln = 1.1
        self.combo = 0
        self.combo_t = 0.0
        self.add_shake(14)
        self.do_flash(RED, 0.45)
        self.audio.play("hurt")
        self.particles.emit(p.pos, RED, 22, 60, 240, 0.3, 0.8, 3)
        if p.hp <= 0:
            p.hp = 0
            p.alive = False
            self.explode(p.pos, CYAN, 3.0)
            self.explode(p.pos, WHITE, 2.0)
            self.audio.play("big")
            self.do_flash(WHITE, 0.7)
            self.slowmo_t = 1.6
            self.death_timer = 2.0

    def use_bomb(self):
        p = self.player
        if p.bombs <= 0 or not p.alive:
            return
        p.bombs -= 1
        for b in self.enemy_bullets:
            self.particles.emit(b.pos, b.color, 3, 30, 120, 0.3, 0.7, 2)
            self.score += 5
        self.enemy_bullets.clear()
        for e in self.enemies:
            if e.pos.y > -20 and e.hurt(40 if e.is_boss else 25):
                self.kill_enemy(e)
        self.waves_fx.add(p.pos, 900, (255, 120, 230), 0.9, 10)
        self.waves_fx.add(p.pos, 600, WHITE, 0.6, 5)
        self.do_flash((255, 150, 240), 0.7)
        self.add_shake(20)
        self.audio.play("bomb")

    def collect(self, pu):
        p = self.player
        pu.alive = False
        self.audio.play("pickup")
        self.waves_fx.add(pu.pos, 70, POWERUPS[pu.kind][0], 0.4)
        self.particles.emit(pu.pos, POWERUPS[pu.kind][0], 16, 40, 200, 0.3, 0.7, 3)
        if pu.kind == "weapon":
            if p.weapon < 5:
                p.weapon += 1
                self.texts.add(f"SİLAH SEVİYE {p.weapon}", pu.pos, CYAN, 1.4)
            else:
                self.score += 500
                self.texts.add("+500", pu.pos, GOLD)
        elif pu.kind == "shield":
            p.shield = 8.0
            self.texts.add("KALKAN", pu.pos, (120, 170, 255), 1.2)
        elif pu.kind == "heal":
            p.hp = min(p.max_hp, p.hp + 35)
            self.texts.add("+CAN", pu.pos, GREEN, 1.2)
        elif pu.kind == "bomb":
            p.bombs = min(5, p.bombs + 1)
            self.texts.add("+BOMBA", pu.pos, PINK, 1.2)


    def update_play(self, dt):
        # yavaş çekim (boss ölümü / oyuncu ölümü)
        target = 0.35 if self.slowmo_t > 0 else 1.0
        self.slowmo_t = max(0.0, self.slowmo_t - dt)
        self.time_scale += (target - self.time_scale) * min(1.0, 8 * dt)
        dt *= self.time_scale
        self.play_time += dt

        keys = pygame.key.get_pressed()
        p = self.player
        p.update(dt, keys)

        if p.alive and (keys[pygame.K_SPACE] or pygame.mouse.get_pressed()[0]):
            shots = p.shoot()
            if shots:
                self.p_bullets.extend(shots)
                self.audio.play("shoot")

        # motor egzozu
        if p.alive and random.random() < 0.9:
            self.particles.emit((p.pos.x + random.uniform(-4, 4), p.pos.y + 14),
                                random.choice([(255, 160, 50), (255, 90, 30), CYAN]),
                                1, 60, 160, 0.15, 0.35, 2.5, angle=0, spread=26)

        self.stars.update(dt, 1.0 + (p.dash_t > 0) * 5)
        self.update_waves(dt)

        for e in self.enemies:
            e.update(dt)
        for b in self.p_bullets:
            b.update(dt)
        for b in self.enemy_bullets:
            b.update(dt)
        for pu in self.powerups:
            pu.update(dt)

  
        for b in self.p_bullets:
            for e in self.enemies:
                if not e.alive or e.pos.y < -10:
                    continue
                if b.pos.distance_to(e.pos) < e.r + 4:
                    b.alive = False
                    self.particles.emit(b.pos, e.color, 4, 40, 160, 0.15, 0.4, 2)
                    self.audio.play("hit")
                    if e.hurt(b.dmg):
                        self.kill_enemy(e)
                    break

  
        if p.alive:
            for b in self.enemy_bullets:
                if b.pos.distance_to(p.pos) < b.r + p.radius:
                    b.alive = False
                    self.hurt_player(10)
            for e in self.enemies:
                if e.alive and e.pos.distance_to(p.pos) < e.r + p.radius + 4:
                    if e.is_boss:
                        self.hurt_player(25)
                    elif p.invuln <= 0 and not p.dashing:
                        self.hurt_player(20)
                        if e.hurt(6):
                            self.kill_enemy(e)
            for pu in self.powerups:
                if pu.alive and pu.pos.distance_to(p.pos) < 30:
                    self.collect(pu)

        # --- temizlik ---
        self.enemies = [e for e in self.enemies if e.alive]
        self.p_bullets = [b for b in self.p_bullets if b.alive]
        self.enemy_bullets = [b for b in self.enemy_bullets if b.alive]
        self.powerups = [x for x in self.powerups if x.alive]

  
        if self.combo_t > 0:
            self.combo_t -= dt
            if self.combo_t <= 0:
                self.combo = 0
        self.shake = max(0.0, self.shake - 40 * dt)
        self.flash = max(0.0, self.flash - 1.8 * dt)
        self.particles.update(dt)
        self.waves_fx.update(dt)
        self.texts.update(dt)
        if self.banner[1] > 0:
            self.banner = (self.banner[0], self.banner[1] - dt, self.banner[2])

        if not p.alive:
            self.death_timer -= dt
            if self.death_timer <= 0:
                self.game_over()

    def game_over(self):
        self.state = STATE_OVER
        if self.score > self.high:
            self.high = self.score
            self.new_record = True
            save_highscore(self.high)

    def handle_events(self):
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                self.quit()
            if ev.type != pygame.KEYDOWN:
                continue
            k = ev.key
            if k == pygame.K_F11:
                pygame.display.toggle_fullscreen()
            elif k == pygame.K_m:
                self.audio.toggle()
            elif self.state == STATE_MENU:
                if k in (pygame.K_RETURN, pygame.K_SPACE):
                    self.reset()
                    self.state = STATE_PLAY
                elif k == pygame.K_ESCAPE:
                    self.quit()
            elif self.state == STATE_PLAY:
                if k in (pygame.K_p, pygame.K_ESCAPE):
                    self.state = STATE_PAUSE
                elif k == pygame.K_b:
                    self.use_bomb()
                elif k in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                    if self.player.try_dash(pygame.key.get_pressed()):
                        self.audio.play("dash")
            elif self.state == STATE_PAUSE:
                if k in (pygame.K_p, pygame.K_ESCAPE):
                    self.state = STATE_PLAY
                elif k == pygame.K_q:
                    self.state = STATE_MENU
            elif self.state == STATE_OVER:
                if k in (pygame.K_r, pygame.K_RETURN):
                    self.reset()
                    self.state = STATE_PLAY
                elif k == pygame.K_ESCAPE:
                    self.state = STATE_MENU

    @staticmethod
    def quit():
        pygame.quit()
        sys.exit()

  
    def text(self, surf, s, font, color, pos, anchor="topleft", glow=True):
        img = font.render(s, True, color)
        rect = img.get_rect(**{anchor: pos})
        if glow:
            g = font.render(s, True, scale_color(color, 0.35))
            for ox, oy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                surf.blit(g, rect.move(ox, oy))
        surf.blit(img, rect)

    def bar(self, surf, x, y, w, h, frac, color):
        pygame.draw.rect(surf, (20, 20, 36), (x, y, w, h), border_radius=4)
        if frac > 0:
            pygame.draw.rect(surf, color, (x, y, max(2, int(w * clamp(frac, 0, 1))), h),
                             border_radius=4)
        pygame.draw.rect(surf, scale_color(color, 0.7), (x, y, w, h), 1, border_radius=4)

    def draw_world(self, surf):
        self.stars.draw(surf)
        for pu in self.powerups:
            pu.draw(surf, self.f_small)
        for e in self.enemies:
            e.draw(surf)
        for b in self.p_bullets:
            b.draw(surf)
        for b in self.enemy_bullets:
            b.draw(surf)
        self.player.draw(surf)
        self.particles.draw(surf)
        self.waves_fx.draw(surf)
        self.texts.draw(surf, self.f_small)

    def draw_hud(self, surf):
        p = self.player
        self.text(surf, f"{self.score:,}".replace(",", "."), self.f_med, WHITE, (20, 14))
        self.text(surf, f"REKOR {max(self.high, self.score):,}".replace(",", "."),
                  self.f_tiny, (150, 160, 200), (22, 50), glow=False)
        self.text(surf, f"DALGA {self.wave}", self.f_small, CYAN, (W // 2, 16),
                  "midtop")

        if self.combo >= 2:
            col = hsv(self.t * 120, 0.6)
            self.text(surf, f"x{self.multiplier}", self.f_big, col, (W - 24, 8), "topright")
            self.text(surf, f"{self.combo} KOMBO", self.f_tiny, col, (W - 26, 62),
                      "topright", glow=False)
            self.bar(surf, W - 146, 84, 122, 6, self.combo_t / 2.4, col)

        # can / kalkan
        hp_frac = p.hp / p.max_hp
        hp_col = GREEN if hp_frac > 0.5 else (GOLD if hp_frac > 0.25 else RED)
        self.text(surf, "CAN", self.f_tiny, hp_col, (20, H - 54), glow=False)
        self.bar(surf, 62, H - 52, 230, 14, hp_frac, hp_col)
        if p.shield > 0:
            self.bar(surf, 62, H - 34, 230, 6, p.shield / 8.0, (110, 160, 255))

        # silah seviyesi
        self.text(surf, "SİLAH", self.f_tiny, CYAN, (20, H - 28), glow=False)
        for i in range(5):
            c = CYAN if i < p.weapon else (35, 45, 70)
            pygame.draw.rect(surf, c, (78 + i * 22, H - 26, 18, 8), border_radius=2)

        # bombalar & atılma
        self.text(surf, "BOMBA", self.f_tiny, PINK, (W - 190, H - 54), glow=False)
        for i in range(5):
            c = PINK if i < p.bombs else (50, 30, 50)
            pygame.draw.circle(surf, c, (W - 96 + i * 20, H - 45), 7)
        self.text(surf, "ATIL", self.f_tiny, GOLD, (W - 190, H - 28), glow=False)
        self.bar(surf, W - 144, H - 26, 120, 8, 1 - p.dash_cd / 1.3, GOLD)

        # boss can barı
        for e in self.enemies:
            if e.is_boss:
                self.text(surf, "KOMUTA GEMİSİ", self.f_tiny, RED, (W // 2, 44), "midtop",
                          glow=False)
                self.bar(surf, W // 2 - 260, 64, 520, 12, e.hp / e.max_hp, RED)

        # banner
        txt, life, col = self.banner
        if life > 0:
            a = clamp(min(life, 0.6) / 0.6, 0, 1)
            font = self.f_big if len(txt) < 24 else self.f_med
            self.text(surf, txt, font, scale_color(col, a), (W // 2, H // 3), "center")

        if self.audio.muted:
            self.text(surf, "SES KAPALI", self.f_tiny, (140, 140, 160), (20, 76),
                      glow=False)

    def draw_menu(self, surf):
        self.stars.draw(surf)
        t = self.t
        col = hsv(t * 60 + 180, 0.65)
        self.text(surf, "NEON NOVA", self.f_huge, col, (W // 2, 170), "center")
        self.text(surf, "U Z A Y   S A V A Ş I", self.f_med, (170, 180, 230),
                  (W // 2, 245), "center", glow=False)
        draw_player_ship(surf, (W // 2, 360 + math.sin(t * 2) * 10), t)
        if int(t * 2) % 2 == 0:
            self.text(surf, "BAŞLAMAK İÇİN  ENTER", self.f_med, WHITE, (W // 2, 460),
                      "center")
        lines = ["WASD / OK TUŞLARI  hareket        SPACE  ateş",
                 "SHIFT  atılma (dash)        B  bomba        P  duraklat",
                 "S = silah   K = kalkan   C = can   B = bomba"]
        for i, ln in enumerate(lines):
            self.text(surf, ln, self.f_small, (140, 150, 190), (W // 2, 540 + i * 28),
                      "center", glow=False)
        self.text(surf, f"REKOR: {self.high}", self.f_small, GOLD, (W // 2, H - 40),
                  "center")

    def draw_overlay_box(self, surf, alpha=170):
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 0, 10, alpha))
        surf.blit(dim, (0, 0))

    def draw_pause(self, surf):
        self.draw_overlay_box(surf)
        self.text(surf, "DURAKLATILDI", self.f_big, CYAN, (W // 2, H // 2 - 40), "center")
        self.text(surf, "P / ESC  devam        Q  ana menü", self.f_small,
                  (170, 180, 220), (W // 2, H // 2 + 30), "center", glow=False)

    def draw_over(self, surf):
        self.draw_overlay_box(surf, 190)
        self.text(surf, "OYUN BİTTİ", self.f_big, RED, (W // 2, 160), "center")
        mins, secs = divmod(int(self.play_time), 60)
        rows = [("SKOR", f"{self.score}", WHITE), ("DALGA", f"{self.wave}", CYAN),
                ("ÖLDÜRÜLEN", f"{self.kills}", GREEN),
                ("EN İYİ KOMBO", f"x{self.best_combo}", GOLD),
                ("SÜRE", f"{mins:02d}:{secs:02d}", (180, 190, 230))]
        for i, (k, v, c) in enumerate(rows):
            y = 255 + i * 46
            self.text(surf, k, self.f_small, (150, 160, 200), (W // 2 - 170, y),
                      "midleft", glow=False)
            self.text(surf, v, self.f_med, c, (W // 2 + 170, y), "midright")
        if self.new_record:
            self.text(surf, "* YENİ REKOR *", self.f_med,
                      hsv(self.t * 200), (W // 2, 505), "center")
        else:
            self.text(surf, f"Rekor: {self.high}", self.f_small, GOLD, (W // 2, 505),
                      "center", glow=False)
        if int(self.t * 2) % 2 == 0:
            self.text(surf, "R  tekrar oyna        ESC  ana menü", self.f_small, WHITE,
                      (W // 2, 590), "center", glow=False)

    def draw(self):
        c = self.canvas
        c.fill((0, 0, 0))
        if self.state == STATE_MENU:
            self.draw_menu(c)
        else:
            self.draw_world(c)
            self.draw_hud(c)
            if self.flash > 0:
                self.flash_surf.fill(self.flash_color)
                self.flash_surf.set_alpha(int(150 * clamp(self.flash, 0, 1)))
                c.blit(self.flash_surf, (0, 0))
            if self.state == STATE_PAUSE:
                self.draw_pause(c)
            elif self.state == STATE_OVER:
                self.draw_over(c)
        c.blit(self.vignette, (0, 0))

        ox = oy = 0
        if self.shake > 0 and self.state == STATE_PLAY:
            ox = int(random.uniform(-self.shake, self.shake))
            oy = int(random.uniform(-self.shake, self.shake))
        self.screen.fill((0, 0, 0))
        self.screen.blit(c, (ox, oy))
        pygame.display.flip()


    def step(self, dt):
        self.t += dt
        self.handle_events()
        if self.state == STATE_PLAY:
            self.update_play(dt)
        elif self.state == STATE_MENU:
            self.stars.update(dt, 2.0)
        elif self.state == STATE_OVER:
            self.stars.update(dt, 0.5)
            self.particles.update(dt)
        self.draw()

    def run(self):
        while True:
            dt = min(self.clock.tick(FPS) / 1000.0, 1 / 30)
            self.step(dt)


if __name__ == "__main__":
    Game().run()

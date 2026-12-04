# Kidzivora animated alphabet Short (Manim). Rendered by pipeline.py:  manim -qh kids_scene.py Kids
# reads out/anim/spec.json (letters, words, pictures) + voice.json (voice clips) and the sound effects in out/anim/
from manim import *
import json, os, math, random

config.pixel_width, config.pixel_height = 1080, 1920
config.frame_width, config.frame_height = 9, 16
config.frame_rate = 30
F, HF = "DejaVu Sans", "Noto Sans Devanagari"
random.seed(3)
SPEC = json.load(open("spec.json", encoding="utf-8"))
VOICE = json.load(open("voice.json", encoding="utf-8")) if os.path.exists("voice.json") else {}
EM = SPEC.get("emoji_dir", "em"); SFX = SPEC.get("sfx_dir", ".")
RAINBOW = ["#ef4444", "#f97316", "#eab308", "#22c55e", "#3b82f6", "#a855f7", "#ec4899"]
GROUND = -1.25


def is_hindi(t):
    return any("\u0900" <= ch <= "\u097f" for ch in t)


def font_for(t):
    return HF if is_hindi(t) else F


def emoji(code, h):
    im = ImageMobject(os.path.join(EM, f"emoji_u{code}.png"))
    im.set_resampling_algorithm(RESAMPLING_ALGORITHMS["bicubic"])
    return im.scale_to_fit_height(h)


def picture(it, h):
    """3D picture (emoji) if there is one, else the AI picture in a white rounded frame"""
    if it.get("emoji"):
        return emoji(it["emoji"], h)
    im = ImageMobject(it["image"]); im.set_resampling_algorithm(RESAMPLING_ALGORITHMS["bicubic"])
    im.scale_to_fit_height(h * 0.92)
    frame = RoundedRectangle(corner_radius=0.3, width=im.width + 0.25, height=im.height + 0.25,
                             fill_color=WHITE, fill_opacity=1, stroke_color="#7c3aed", stroke_width=6)
    return Group(frame, im.move_to(frame))


class Didi(VGroup):
    def __init__(self, **kw):
        super().__init__(**kw)
        skin, top, hair = "#f5c9a0", "#ec4899", "#1f1410"
        back_hair = RoundedRectangle(corner_radius=0.5, width=1.5, height=1.7, fill_color=hair, fill_opacity=1, stroke_width=0).shift(UP * 0.2)
        body = RoundedRectangle(corner_radius=0.5, width=1.8, height=1.6, fill_color=top, fill_opacity=1, stroke_width=0).shift(DOWN * 1.05)
        collar = Polygon([-0.3, -0.25, 0], [0.3, -0.25, 0], [0, -0.55, 0], fill_color="#fde68a", fill_opacity=1, stroke_width=0)
        neck = Rectangle(width=0.32, height=0.25, fill_color=skin, fill_opacity=1, stroke_width=0).shift(DOWN * 0.2)
        head = Circle(radius=0.6, fill_color=skin, fill_opacity=1, stroke_width=0).shift(UP * 0.45)
        fringe = Sector(radius=0.64, angle=PI, start_angle=0, fill_color=hair, fill_opacity=1, stroke_width=0).shift(UP * 0.6)
        bun = Circle(radius=0.28, fill_color=hair, fill_opacity=1, stroke_width=0).move_to([0, 1.32, 0])
        bow = VGroup(*[Triangle(fill_color="#facc15", fill_opacity=1, stroke_width=0).scale(0.12).rotate(s * PI / 2).move_to([s * 0.12 + 0.35, 1.1, 0]) for s in (-1, 1)])
        self.eyes = VGroup(*[Ellipse(width=0.14, height=0.18, fill_color="#111827", fill_opacity=1, stroke_width=0).move_to([s * 0.22, 0.5, 0]) for s in (-1, 1)])
        shine = VGroup(*[Dot([s * 0.22 + 0.03, 0.54, 0], radius=0.025, color=WHITE) for s in (-1, 1)])
        cheeks = VGroup(*[Circle(radius=0.1, fill_color="#fb7185", fill_opacity=0.45, stroke_width=0).move_to([s * 0.36, 0.28, 0]) for s in (-1, 1)])
        self.mouth = Ellipse(width=0.24, height=0.06, fill_color="#be123c", fill_opacity=1, stroke_width=0).move_to([0, 0.17, 0])
        left_arm = Line([-0.8, -0.6, 0], [-0.95, -1.5, 0], stroke_color=top, stroke_width=22)
        self.shoulder = Dot([0.78, -0.55, 0], radius=0.01, fill_opacity=0)
        upper = Line([0.78, -0.55, 0], [1.5, -0.25, 0], stroke_color=top, stroke_width=22)
        hand = Circle(radius=0.14, fill_color=skin, fill_opacity=1, stroke_width=0).move_to([1.55, -0.22, 0])
        self.arm = VGroup(upper, hand); self.head = head
        self.add(back_hair, left_arm, body, collar, neck, head, fringe, bun, bow, self.eyes, shine, cheeks, self.mouth, self.arm, self.shoulder)
        self.clock = 0.0; self.talk_until = -1; self.base_y = None
        self.add_updater(Didi.tick)

    def tick(self, dt):
        self.clock += dt
        if self.base_y is None: self.base_y = self.get_y()
        self.shift(UP * (self.base_y + 0.05 * math.sin(self.clock * 2.5) - self.get_y()))
        blink = (self.clock % 2.9) < 0.12
        for e in self.eyes: e.stretch_to_fit_height(0.02 if blink else 0.18)
        talking = self.clock < self.talk_until
        self.mouth.stretch_to_fit_height(max(0.06 + (0.16 * abs(math.sin(self.clock * 12)) if talking else 0), 0.05))

    def wave(self):
        s = self.shoulder.get_center()
        return Succession(*[Rotate(self.arm, a, about_point=s) for a in (0.5, -0.5, 0.5, -0.5)], run_time=1.0)


class Kids(MovingCameraScene):
    def sfx(self, name, gain=-6):
        p = os.path.join(SFX, f"sfx_{name}.wav")
        if os.path.exists(p): self.add_sound(p, gain=gain)

    def bg(self):
        sky = Rectangle(width=12, height=20, stroke_width=0).set_fill(color=["#fff1f9", "#bfe9ff"], opacity=1).set_z_index(-20)
        hills = VGroup(Ellipse(width=14, height=6, fill_color="#bbf7d0", fill_opacity=1, stroke_width=0).move_to([-3, -5.2, 0]),
                       Ellipse(width=12, height=5, fill_color="#86efac", fill_opacity=1, stroke_width=0).move_to([3.5, -5.6, 0]),
                       Rectangle(width=12, height=6, fill_color="#4ade80", fill_opacity=1, stroke_width=0).move_to([0, -6.0 - 1.6, 0])).set_z_index(-15)
        sun = emoji("1f31e", 1.8).move_to([3.3, 6.6, 0]).set_z_index(-14)
        sun.add_updater(lambda m, dt: m.rotate(dt * 0.25))
        clouds = Group(*[emoji("2601", h).move_to([x, y, 0]).set_z_index(-14) for x, y, h in [(-3, 6.4, 1.3), (0.5, 5.6, 1.0), (-2.2, 4.6, 0.8)]])
        for i, c in enumerate(clouds):
            c.add_updater(lambda m, dt, k=i: m.shift(RIGHT * dt * (0.12 + 0.05 * k)) if m.get_x() < 5.5 else m.set_x(-5.5))
        flowers = Group(*[emoji(random.choice(["1f33c", "1f337"]), random.uniform(0.5, 0.8)).move_to([x, random.uniform(-3.4, -2.6), 0]).set_z_index(-13)
                          for x in [-4, -1.6, 0.9, 3.0, 4.1]])
        bf = emoji("1f98b", 0.7).set_z_index(-12)
        bf.t = 0.0
        def fly(m, dt):
            m.t += dt; m.move_to([3.2 * math.sin(m.t * 0.5), 2.0 + 0.6 * math.sin(m.t * 1.7), 0])
        bf.add_updater(fly)
        self.add(sky, hills, sun, *clouds, *flowers, bf)

    def sync(self):
        left = getattr(self, "need_until", 0) - self.renderer.time
        if left > 0.03: self.wait(left)

    def speak(self, key, fallback=2.0):
        self.sync()
        v = VOICE.get(key)
        dur = v["dur"] if v else fallback
        if v: self.add_sound(v["file"])
        self.need_until = self.renderer.time + dur + 0.15
        self.didi.talk_until = self.didi.clock + dur

    def shadow(self, x, w=2.2):
        return Ellipse(width=w, height=0.35, fill_color="#14532d", fill_opacity=0.28, stroke_width=0).move_to([x, GROUND, 0]).set_z_index(1)

    def stars(self, at):
        self.sfx("sparkle", -10)
        ss = Group(*[emoji("2b50", 0.5).move_to(at).set_z_index(8) for _ in range(8)])
        self.add(ss)
        self.play(*[s.animate.shift([math.cos(k * PI / 4) * 2.3, math.sin(k * PI / 4) * 2.3, 0]).scale(0.4).set_opacity(0)
                    for k, s in enumerate(ss)], run_time=0.8, rate_func=rate_functions.ease_out_cubic)
        self.remove(ss)

    # ---- one small "story" per picture ----
    def act(self, kind, it):
        H = 3.2
        extra = Group()
        if kind == "fall":
            tree = emoji("1f333", 4.6).move_to([-1.6, 1.0, 0]).set_z_index(2)
            self.play(FadeIn(tree, shift=UP * 0.5), run_time=0.5)
            pic = picture(it, 1.3).move_to([-1.0, 1.9, 0]).set_z_index(4)
            self.play(FadeIn(pic, scale=0.3), run_time=0.3)
            self.play(Wiggle(pic), run_time=0.5)
            sh = self.shadow(1.3, 1.4)
            self.sfx("whoosh", -12)
            self.play(pic.animate.move_to([1.3, GROUND + 0.7, 0]).scale(1.6), FadeIn(sh), run_time=0.6, rate_func=rate_functions.ease_in_quad)
            self.sfx("boing", -8)
            self.play(pic.animate.shift(UP * 0.6), rate_func=there_and_back, run_time=0.35)
            extra.add(tree, sh)
        elif kind == "bounce":
            pic = picture(it, 2.2).move_to([0, 6, 0]).set_z_index(4)
            sh = self.shadow(0, 1.8)
            self.add(pic); self.play(FadeIn(sh), run_time=0.1)
            for hgt in (6, 2.6, 1.2):
                pic.move_to([0, GROUND + 1.1 + hgt, 0])
                self.play(pic.animate.move_to([0, GROUND + 1.1, 0]), run_time=0.22 + 0.05 * hgt, rate_func=rate_functions.ease_in_quad)
                self.sfx("boing", -9)
                self.play(pic.animate.stretch(0.8, 1).stretch(1.15, 0), rate_func=there_and_back, run_time=0.15)
            extra.add(sh)
        elif kind == "walk":
            pic = picture(it, H).move_to([6.5, GROUND + H / 2, 0]).set_z_index(4)
            sh = self.shadow(6.5, 2.4)
            self.add(pic, sh)
            hop = ValueTracker(0)
            sh.add_updater(lambda m: m.set_x(pic.get_x()))
            self.play(pic.animate.set_x(0), run_time=1.4, rate_func=rate_functions.ease_out_sine)
            for _ in range(2):
                self.play(pic.animate.shift(UP * 0.35).rotate(0.08), rate_func=there_and_back, run_time=0.3)
            sh.clear_updaters(); extra.add(sh)
        elif kind == "swim":
            waves = Group(*[emoji("1f30a", 1.6).move_to([x, GROUND - 0.2, 0]).set_z_index(5) for x in (-3.6, -1.2, 1.2, 3.6)])
            self.play(LaggedStart(*[FadeIn(w, shift=UP) for w in waves], lag_ratio=0.15), run_time=0.6)
            pic = picture(it, 2.4).move_to([-5.5, 0.6, 0]).set_z_index(4)
            self.add(pic)
            path = ParametricFunction(lambda t: [t, 0.6 + 0.5 * math.sin(t * 2), 0], t_range=[-5.5, 0])
            bubbles = VGroup(*[Circle(radius=random.uniform(0.08, 0.18), stroke_color=WHITE, stroke_width=3).move_to([random.uniform(-2, 1), random.uniform(-0.5, 0.5), 0]) for _ in range(8)]).set_z_index(6)
            self.play(MoveAlongPath(pic, path), run_time=1.5, rate_func=rate_functions.ease_out_sine)
            self.sfx("pop", -10)
            self.play(LaggedStart(*[b.animate.shift(UP * 2.5).set_opacity(0) for b in bubbles], lag_ratio=0.1), run_time=1.0)
            extra.add(waves)
        elif kind == "stomp":
            pic = picture(it, 3.6).move_to([0, GROUND + 1.8, 0]).set_z_index(4)
            sh = self.shadow(0, 3.0)
            self.play(FadeIn(pic, shift=DOWN * 2), FadeIn(sh), run_time=0.5, rate_func=rate_functions.ease_in_quad)
            self.sfx("thud", -4)
            fr = self.camera.frame
            self.play(Succession(*[fr.animate(run_time=0.06).shift(v) for v in (UP * 0.12, DOWN * 0.24, UP * 0.2, DOWN * 0.08)]))
            spray = emoji("1f4a6", 1.2).move_to(pic.get_corner(UL) + RIGHT * 0.3).set_z_index(6)
            self.play(FadeIn(spray, shift=UP * 0.6, scale=0.4), run_time=0.4)
            extra.add(sh, spray)
        elif kind == "fly":
            pic = picture(it, 2.4).move_to([-5.5, 5.5, 0]).set_z_index(4)
            self.add(pic)
            path = ParametricFunction(lambda t: [t, 1.0 + 0.7 * math.sin(t * 1.6) + 0.35 * (-t), 0], t_range=[-5.5, 0])
            self.sfx("whoosh", -12)
            self.play(MoveAlongPath(pic, path), run_time=1.6, rate_func=rate_functions.ease_out_sine)
            for _ in range(2):
                self.play(pic.animate.shift(UP * 0.3), rate_func=there_and_back, run_time=0.3)
        elif kind == "none":   # letter without a word (e.g. ङ, ञ, ण)
            pic = emoji("2b50", 2.0).move_to([0, 0.6, 0]).set_z_index(4)
            self.sfx("sparkle", -10)
            self.play(FadeIn(pic, scale=0.2), Rotate(pic, PI), run_time=0.8)
        else:  # pop
            pic = picture(it, H).move_to([0, GROUND + H / 2, 0]).set_z_index(4)
            sh = self.shadow(0, 2.4)
            self.sfx("pop", -8)
            self.play(FadeIn(pic, scale=0.2), FadeIn(sh), run_time=0.6, rate_func=rate_functions.ease_out_back)
            extra.add(sh)
        return pic, extra

    def construct(self):
        self.bg()
        badge = Text(SPEC.get("channel", "Kidzivora"), font=F, weight=BOLD, color="#7c3aed").scale(0.42)
        bbg = SurroundingRectangle(badge, color="#7c3aed", stroke_width=3, fill_color=WHITE, fill_opacity=0.9, buff=0.12, corner_radius=0.2)
        self.add(VGroup(bbg, badge).move_to([-2.6, 7.3, 0]).set_z_index(30))

        self.didi = Didi().scale(1.15).set_z_index(15)
        self.didi.shift([-2.9, -5.6, 0] - self.didi.head.get_center())
        self.add(self.didi); self.didi.shift(LEFT * 3); self.didi.base_y = None
        self.sfx("whoosh", -12)
        self.play(self.didi.animate.shift(RIGHT * 3), run_time=0.6, rate_func=rate_functions.ease_out_back)

        # intro: "A - F" bounces in
        self.speak("intro")
        tt = SPEC["title_big"]
        title = Text(tt, font=font_for(tt), weight=BOLD, color=RAINBOW[0]).set_stroke(WHITE, 12, background=True)
        title.set_color_by_gradient(*RAINBOW[:4])
        title.scale_to_fit_width(min(7.0, title.width * 3)).move_to([0, 2.6, 0])
        if title.height > 2.4: title.scale_to_fit_height(2.4)
        sub = Text(SPEC.get("title_small", ""), font=font_for(SPEC.get("title_small", "")), weight=BOLD, color="#7c3aed").set_stroke(WHITE, 8, background=True).scale(0.8).next_to(title, DOWN, 0.4)
        if sub.width > 7.5: sub.scale_to_fit_width(7.5)
        self.sfx("pop", -10)
        self.play(FadeIn(title, shift=DOWN * 1.5, scale=2), run_time=0.5, rate_func=rate_functions.ease_out_back)
        self.play(Write(sub), self.didi.wave(), run_time=1.0)
        self.sync()
        self.play(FadeOut(title, shift=UP), FadeOut(sub, shift=UP), run_time=0.4)

        for i, it in enumerate(SPEC["items"]):
            c = RAINBOW[i % 7]
            self.speak(f"i{i}")
            big = Text(it["big"], font=font_for(it["big"]), weight=BOLD, color=c).set_stroke(WHITE, 14, background=True)
            big.scale_to_fit_height(2.4).move_to([0, 4.6, 0])
            if big.width > 7.5: big.scale_to_fit_width(7.5)
            pencil = emoji("270f", 0.9).set_z_index(12).move_to(big[0].get_start())
            self.add(pencil)
            self.play(Write(big), MoveAlongPath(pencil, big[0].copy()), run_time=1.0)
            self.remove(pencil)
            self.sfx("ding", -12)
            self.play(big.animate.scale(1.15), rate_func=there_and_back, run_time=0.35)
            pic, extra = self.act(it.get("act", "pop") if it.get("word") else "none", it)
            parts = [big, pic, *extra]
            if it.get("word"):
                w = it["word"]
                if is_hindi(w):   # Hindi: whole word at once (keeps the matras joined), first letter coloured
                    letters = Text(w, font=HF, weight=BOLD, color="#1e293b", t2c={w[0]: c})
                else:
                    letters = VGroup(*[Text(ch, font=F, weight=BOLD, color=(c if k == 0 else "#1e293b")) for k, ch in enumerate(w)]).arrange(RIGHT, buff=0.06)
                letters.scale_to_fit_height(0.9)
                if letters.width > 7: letters.scale_to_fit_width(7)
                letters.move_to([0.9, -2.75, 0])
                plate = SurroundingRectangle(letters, color=c, stroke_width=6, fill_color=WHITE, fill_opacity=0.95, buff=0.22, corner_radius=0.3)
                VGroup(plate, letters).set_z_index(10)
                self.play(GrowFromCenter(plate), run_time=0.3)
                if isinstance(letters, VGroup) and not is_hindi(w):
                    for l in letters:
                        self.play(FadeIn(l, shift=UP * 0.4, scale=1.5), run_time=0.12)
                else:
                    self.sfx("pop", -12)
                    self.play(FadeIn(letters, scale=1.5), run_time=0.4)
                parts += [plate, letters]
            self.sync()
            self.stars(pic.get_center())
            self.sfx("whoosh", -14)
            self.play(*[FadeOut(m, shift=LEFT * 4) for m in parts], run_time=0.45)

        self.speak("outro")
        rb = emoji("1f308", 3).move_to([0, 2.8, 0])
        et = SPEC.get("end_text", "Well done!")
        well = Text(et, font=font_for(et), weight=BOLD, color="#7c3aed").set_stroke(WHITE, 10, background=True).scale(1.1).next_to(rb, DOWN, 0.4)
        if well.width > 7.5: well.scale_to_fit_width(7.5)
        self.sfx("sparkle", -8)
        self.play(FadeIn(rb, scale=0.3), Write(well), self.didi.wave(), run_time=1.2)
        bs = Group(*[emoji("1f388", random.uniform(0.9, 1.4)).move_to([random.uniform(-3.8, 3.8), -9 - random.uniform(0, 2), 0]).set_z_index(5) for _ in range(8)])
        self.add(bs)
        self.play(*[b.animate.shift(UP * random.uniform(19, 22)) for b in bs], run_time=2.2, rate_func=linear)
        self.sync()
        self.wait(0.6)

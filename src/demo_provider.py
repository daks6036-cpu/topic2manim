"""Built-in offline demo provider.

Generates the educational script and Manim scene code from templates — no
network, no API keys. Used for sandboxed environments (like cloud previews)
where outbound connections to LLM APIs are blocked, so users can still see
the complete pipeline working end-to-end: topic -> script -> Manim render ->
concat -> final video.

The output videos are silent (TTS requires OpenAI's API). For real AI
generated content, configure any of the network providers.
"""

import json

# Scene order matches generate_demo_script(); index i (1-based) -> type i-1
SCENE_TYPES = ['title', 'bullets', 'steps', 'shapes', 'example', 'summary']


def generate_demo_script(topic):
    """Build a 6-scene educational script from templates.

    Scene text uses ' | ' as a bullet separator in scenes that render lists
    (the demo Manim templates split on it); narration-style sentences
    elsewhere. The title scene carries the raw topic inside its animation
    description so the demo code generator can put it on screen.
    """
    topic = (topic or 'this topic').strip().rstrip('?!. ')
    topic_display = topic if len(topic) <= 60 else topic[:57] + '...'

    script = [
        {
            'type': 'title',
            'text': f"Welcome! Today we will explore {topic_display}.",
            'animation': f"Title card with the topic name: {topic_display}",
        },
        {
            'type': 'bullets',
            'text': "What it means | How it works | Why it matters",
            'animation': "Three bullet points appearing one by one.",
        },
        {
            'type': 'steps',
            'text': ("Every idea becomes clear when you break it into steps. "
                     "First we see the big picture, then each part, then how "
                     "they connect."),
            'animation': "Three step boxes connected by arrows, appearing in order.",
        },
        {
            'type': 'shapes',
            'text': ("Think of it as an idea that gets processed and turned "
                     "into a result."),
            'animation': "A circle, a square and a triangle with labels, "
                         "linked left to right.",
        },
        {
            'type': 'example',
            'text': (f"Let's see it in action. Take {topic_display}: notice "
                     f"how each piece builds on the previous one until the "
                     f"whole concept clicks into place."),
            'animation': "A paragraph of text with the key idea highlighted.",
        },
        {
            'type': 'summary',
            'text': ("We saw what it means | we saw how it works | "
                     "and we saw why it matters"),
            'animation': "Summary card with green checkmarks.",
        },
    ]
    return script


# ---------------------------------------------------------------------------
# Demo Manim code generation
# ---------------------------------------------------------------------------

def _pystr(s):
    """Quote a string safely for embedding in generated Python code"""
    return json.dumps(str(s), ensure_ascii=False)


def _end_hold(audio_duration, base):
    """Extra wait to (approximately) match narration duration"""
    if not audio_duration:
        return 1.0
    return round(max(0.2, float(audio_duration) - base), 2)


def _scene_title(idx, topic, hold):
    return f'''from manim import *

class Scene{idx}(Scene):
    def construct(self):
        topic = Text({_pystr(topic)}, font_size=44, color=WHITE)
        if topic.width > 11:
            topic.scale_to_fit_width(11)
        subtitle = Text("An educational explainer", font_size=26, color=GRAY)
        subtitle.next_to(topic, DOWN, buff=0.7)
        underline = Line(LEFT * 4, RIGHT * 4, color=BLUE)
        underline.next_to(topic, UP, buff=0.5)
        self.play(Write(topic), run_time=1.5)
        self.play(Create(underline), FadeIn(subtitle), run_time=1.0)
        self.wait({hold})
        self.play(FadeOut(topic), FadeOut(subtitle), FadeOut(underline), run_time=0.8)
        self.wait(0.4)
'''


def _scene_bullets(idx, items, hold):
    n = min(len(items), 4)
    blocks = []
    for i in range(n):
        y = 1.5 - i * 1.3
        blocks.append(f'''        dot{i} = Dot(color=BLUE, radius=0.12).move_to(LEFT * 5 + DOWN * {y})
        line{i} = Text({_pystr(items[i])}, font_size=32, color=WHITE)
        if line{i}.width > 9:
            line{i}.scale_to_fit_width(9)
        line{i}.next_to(dot{i}, RIGHT, buff=0.4)
        self.play(FadeIn(dot{i}, shift=RIGHT * 0.3), Write(line{i}), run_time=0.9)
        self.wait(0.4)''')
    body = '\n'.join(blocks)
    cleanup = ('self.play(*[FadeOut(m) for m in ['
               + ', '.join(f'dot{i}, line{i}' for i in range(n)) + ']], run_time=0.8)')
    return f'''from manim import *

class Scene{idx}(Scene):
    def construct(self):
        heading = Text("Key points", font_size=36, color=YELLOW).to_edge(UP, buff=0.5)
        self.play(Write(heading), run_time=0.8)
{body}
        self.wait({hold})
        {cleanup}
        self.play(FadeOut(heading), run_time=0.6)
        self.wait(0.4)
'''


def _scene_steps(idx, hold):
    return f'''from manim import *

class Scene{idx}(Scene):
    def construct(self):
        heading = Text("Step by step", font_size=36, color=YELLOW).to_edge(UP, buff=0.5)
        self.play(Write(heading), run_time=0.8)
        labels = ["See it", "Break it down", "Connect it"]
        colors = [BLUE, GREEN, ORANGE]
        boxes = []
        arrows = []
        for i, label in enumerate(labels):
            box = RoundedRectangle(
                corner_radius=0.2, width=2.6, height=1.4, color=colors[i]
            ).move_to(RIGHT * (i * 4.2 - 4.2) + DOWN * 0.5)
            text = Text(label, font_size=24, color=WHITE)
            if text.width > 2.3:
                text.scale_to_fit_width(2.3)
            text.move_to(box.get_center())
            group = VGroup(box, text)
            if i > 0:
                arrow = Arrow(
                    boxes[i - 1].get_right(), group.get_left(),
                    color=GRAY, buff=0.1, stroke_width=6, tip_length=0.25
                )
                arrows.append(arrow)
                self.play(Create(arrow), run_time=0.4)
            self.play(DrawBorderThenFill(box), Write(text), run_time=0.9)
            self.wait(0.3)
            boxes.append(group)
        self.wait({hold})
        self.play(*[FadeOut(m) for m in boxes + arrows], FadeOut(heading), run_time=0.8)
        self.wait(0.4)
'''


def _scene_shapes(idx, hold):
    return f'''from manim import *

class Scene{idx}(Scene):
    def construct(self):
        circle = Circle(radius=0.9, color=BLUE).move_to(LEFT * 4.2 + UP * 0.5)
        square = Square(side_length=1.7, color=GREEN).move_to(UP * 0.5)
        triangle = Triangle(color=ORANGE).scale(0.9).move_to(RIGHT * 4.2 + UP * 0.5)
        labels = ["Idea", "Process", "Result"]
        parts = []
        for shape, label in zip([circle, square, triangle], labels):
            t = Text(label, font_size=24, color=GRAY)
            t.next_to(shape, DOWN, buff=0.4)
            parts.append((shape, t))
        arrows = [
            Arrow(LEFT * 3.0, LEFT * 1.1, color=GRAY, buff=0.1, stroke_width=6, tip_length=0.25),
            Arrow(RIGHT * 1.1, RIGHT * 3.0, color=GRAY, buff=0.1, stroke_width=6, tip_length=0.25),
        ]
        shape, t = parts[0]
        self.play(Create(shape), Write(t), run_time=0.9)
        self.wait(0.3)
        self.play(Create(arrows[0]), run_time=0.5)
        shape, t = parts[1]
        self.play(Create(shape), Write(t), run_time=0.9)
        self.wait(0.3)
        self.play(Create(arrows[1]), run_time=0.5)
        shape, t = parts[2]
        self.play(Create(shape), Write(t), run_time=0.9)
        self.wait({hold})
        everything = [m for pair in parts for m in pair] + arrows
        self.play(*[FadeOut(m) for m in everything], run_time=0.8)
        self.wait(0.4)
'''


def _scene_example(idx, text, hold):
    return f'''from manim import *

class Scene{idx}(Scene):
    def construct(self):
        heading = Text("Example", font_size=36, color=YELLOW).to_edge(UP, buff=0.5)
        self.play(Write(heading), run_time=0.8)
        body = Paragraph({_pystr(text)}, width=11, font_size=28, line_spacing=1.2)
        self.play(FadeIn(body, shift=UP * 0.3), run_time=1.2)
        highlight = SurroundingRectangle(body, color=BLUE, buff=0.35)
        self.play(Create(highlight), run_time=0.8)
        self.wait({hold})
        self.play(FadeOut(body), FadeOut(highlight), FadeOut(heading), run_time=0.8)
        self.wait(0.4)
'''


def _scene_summary(idx, items, hold):
    n = min(len(items), 3)
    blocks = []
    for i in range(n):
        y = 1.5 - i * 1.3
        blocks.append(f'''        check{i} = Text("✓", font_size=34, color=GREEN).move_to(LEFT * 4.5 + DOWN * {y})
        line{i} = Text({_pystr(items[i])}, font_size=28, color=WHITE)
        if line{i}.width > 8:
            line{i}.scale_to_fit_width(8)
        line{i}.next_to(check{i}, RIGHT, buff=0.4)
        self.play(FadeIn(check{i}, scale=0.5), Write(line{i}), run_time=0.8)
        self.wait(0.3)''')
    body = '\n'.join(blocks)
    cleanup = ('self.play(*[FadeOut(m) for m in ['
               + ', '.join(f'check{i}, line{i}' for i in range(n)) + ']], run_time=0.8)')
    return f'''from manim import *

class Scene{idx}(Scene):
    def construct(self):
        heading = Text("Summary", font_size=40, color=GREEN).to_edge(UP, buff=0.5)
        self.play(Write(heading), run_time=0.8)
{body}
        self.wait({hold})
        {cleanup}
        self.play(FadeOut(heading), run_time=0.6)
        self.wait(0.4)
'''


def generate_demo_manim_code(text, animation, index, audio_duration=None):
    """Return {'content', 'class_name'} for scene `index` using templates"""
    scene_type = SCENE_TYPES[(index - 1) % len(SCENE_TYPES)]
    items = [p.strip() for p in (text or '').split('|') if p.strip()]
    text = (text or '').strip()

    if scene_type == 'title':
        # the demo script embeds the raw topic in the animation description
        marker = 'topic name:'
        topic = animation.split(marker, 1)[1].strip() if marker in (animation or '') else text
        if len(topic) > 60:
            topic = topic[:57] + '...'
        code = _scene_title(index, topic, _end_hold(audio_duration, 4.5))
    elif scene_type == 'bullets':
        code = _scene_bullets(index, items or ['What it means', 'How it works', 'Why it matters'],
                              _end_hold(audio_duration, 5.5))
    elif scene_type == 'steps':
        code = _scene_steps(index, _end_hold(audio_duration, 5.5))
    elif scene_type == 'shapes':
        code = _scene_shapes(index, _end_hold(audio_duration, 5.5))
    elif scene_type == 'example':
        code = _scene_example(index, text or 'A concrete example in action.',
                              _end_hold(audio_duration, 4.5))
    else:
        code = _scene_summary(index, items or ['Idea', 'Process', 'Result'],
                              _end_hold(audio_duration, 5.0))

    return {'content': code, 'class_name': f'Scene{index}'}

"""The coach's window. Start it with run.bat."""
import json
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cards as C           # noqa: E402
import day                  # noqa: E402
import grade                # noqa: E402
import win                  # noqa: E402

BG, CARD, INK, SOFT, AMBER, RED, GREEN, LINE = "#0d0d0d", "#161616", "#f5f5f5", "#9a9a9a", "#ffb000", "#ff5a4f", "#5fd38a", "#2a2a2a"
SIGN = {1: ("✓", GREEN), 0.5: ("◐", AMBER), 0: ("✗", RED)}
VERDICT = [
    (2, ["That was nothing. The interviewer has already moved on.", "You talked, but you didn't answer.", "If this is on your CV, take it off or learn it tonight."]),
    (5, ["You know the words, not the idea.", "Half remembered. In an interview that's worse than saying you don't know.", "This falls apart at the first follow-up."]),
    (7, ["Passable. Nobody gets hired for passable.", "You had it, and then you stopped halfway.", "The core is there. The part that shows you built it isn't."]),
    (9.5, ["Good. One more detail and it's a strong answer.", "Solid. You'd get a nod for this.", "That's how someone talks who has actually worked on it."]),
    (11, ["Nothing to add. Say it exactly like that.", "Clean. That's an answer people remember.", "Full marks, and I don't hand those out."])]


def grader():
    """Which grader won the exam on this laptop."""
    try:
        return json.loads((HERE / "data" / "grader.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


class Window:
    def __init__(self, root, cards):
        self.root, self.cards, self.cfg = root, cards, grade.settings()
        self.log, self.model = day.Log(), grade.Model(name=self.cfg.get("model", ""))
        self.seen_code = C.checked()
        self.queue, self.at, self.round, self.busy, self.after_exam = [], 0, [], False, ""
        self.jobs = []                                              # what other threads want done in this one
        fams = tkfont.families()
        self.fam = "Segoe UI" if "Segoe UI" in fams else "TkDefaultFont"
        self.mono = "Cascadia Mono" if "Cascadia Mono" in fams else "Consolas" if "Consolas" in fams else "TkFixedFont"
        root.title("Explain it back")
        root.configure(bg=BG)
        w, h = min(860, root.winfo_screenwidth() - 60), min(760, root.winfo_screenheight() - 110)
        root.geometry(f"{w}x{h}+{(root.winfo_screenwidth() - w) // 2}+{max(0, (root.winfo_screenheight() - h) // 3)}")
        root.minsize(640, 520)
        self.wide = w - 72
        self.foot = tk.Frame(root, bg=BG, padx=28, pady=16)         # the buttons, always in sight
        self.foot.pack(side="bottom", fill="x")
        hold = tk.Frame(root, bg=BG)
        hold.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(hold, bg=BG, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.page = tk.Frame(self.canvas, bg=BG, padx=28, pady=20)
        self.inner = self.canvas.create_window(0, 0, window=self.page, anchor="nw")
        self.page.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=(0, 0, e.width, e.height)))
        self.canvas.bind("<Configure>", self.resized)
        root.bind_all("<MouseWheel>", lambda e: self.scroll(-1 if e.delta > 0 else 1))
        root.bind("<Control-Return>", lambda e: self.press())
        root.bind("<Return>", lambda e: None if isinstance(e.widget, tk.Text) else self.press())
        root.after(50, lambda: win.dark_title(root))
        self.main = None                                            # what Enter does on this page
        self.tick()
        self.home()

    # ---------- small parts ----------
    def f(self, size, bold=False):
        return (self.fam, size, "bold" if bold else "normal")

    def resized(self, e):
        self.canvas.itemconfigure(self.inner, width=e.width)
        self.wide = e.width - 60
        for x in self.page.winfo_children():
            self.fit(x)

    def fit(self, x):
        if isinstance(x, tk.Label) and x.cget("wraplength"):
            x.config(wraplength=self.wide - getattr(x, "less", 0))
        for y in x.winfo_children():
            self.fit(y)

    def scroll(self, by):
        a, b = self.canvas.yview()
        if b - a < 1 and not isinstance(self.root.focus_get(), tk.Listbox):
            self.canvas.yview_scroll(by * 2, "units")

    def clear(self):
        for x in self.page.winfo_children() + self.foot.winfo_children():
            x.destroy()
        self.canvas.yview_moveto(0)
        self.main = None

    def text(self, t, size=11, color=INK, bold=False, parent=None, less=0, **pack):
        x = tk.Label(parent or self.page, text=t, font=self.f(size, bold), fg=color, bg=(parent or self.page).cget("bg"), anchor="w", justify="left", wraplength=self.wide - less)
        x.less = less
        x.pack(**{"fill": "x", "anchor": "w", **pack})
        return x

    def button(self, t, cmd, main=False, side="left", parent=None):
        b = tk.Button(parent or self.foot, text=t, command=cmd, bd=0, padx=18, pady=8, font=self.f(11, main), cursor="hand2", takefocus=0,
                      bg=AMBER if main else CARD, fg=BG if main else INK, activebackground=INK if main else LINE, activeforeground=BG if main else INK)
        b.pack(side=side, padx=(0, 10) if side == "left" else (10, 0))
        if main:
            self.main = cmd
        return b

    def press(self):
        if self.main and not self.busy:
            self.main()
        return "break"

    def bar(self, name, part, parent):
        r = tk.Frame(parent, bg=CARD)
        r.pack(fill="x", pady=5)
        tk.Label(r, text=name, font=self.f(11), fg=INK, bg=CARD, width=16, anchor="w").pack(side="left")
        tk.Label(r, text=f"{part * 100:.0f}%", font=self.f(11, True), fg=INK, bg=CARD, width=5, anchor="e").pack(side="right")
        c = tk.Canvas(r, height=10, bg=LINE, highlightthickness=0)
        c.pack(side="left", fill="x", expand=True)
        c.bind("<Configure>", lambda e: (c.delete("all"), c.create_rectangle(0, 0, e.width * part, 10, fill=AMBER, width=0)))

    def tick(self):
        if win.called("ExplainBack"):
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        while self.jobs:
            self.jobs.pop(0)()
        if getattr(self, "clock", None) and self.clock.winfo_exists():
            s = int(time.time() - self.began)
            self.clock.config(text=f"{s // 60}:{s % 60:02}", fg=SOFT if s < 120 else RED)
        self.root.after(150, self.tick)

    # ---------- home ----------
    def home(self):
        self.clear()
        now = time.time()
        book = day.replay(self.log.rows(), self.cards)
        gone = {k for k, c in self.cards.items() if C.state(c, self.seen_code) == "gone"}
        todo = day.pick(self.cards, book, now, self.cfg.get("a_day", 10), self.cfg.get("main", "servellm"), gone=gone)
        self.text("If they asked you today", 20, bold=True)
        self.text("How much of a full answer you'd give right now, counting what you've probably forgotten since. Never asked counts as zero.", 10, SOFT, pady=(2, 12))
        box = tk.Frame(self.page, bg=CARD, padx=16, pady=10)
        box.pack(fill="x")
        main = self.cfg.get("main", "servellm")
        for folder in sorted({c.folder for c in self.cards.values()}, key=lambda x: (x != main, x)):
            name = next(c.project for c in self.cards.values() if c.folder == folder)
            self.bar(name, day.ready(self.cards, book, now, folder), box)
        done = len(day.done_today(book, now))
        n = day.streak(book, now)
        if todo:
            head = f"{len(todo)} questions today" if not done else f"{len(todo)} left today"
            new = sum(k not in book.known for k in todo)
            self.text(head, 15, bold=True, pady=(22, 2))
            parts = [f"{new} new" if new else "", f"{len(todo) - new} you're about to forget" if len(todo) > new else "", f"about {max(1, round(len(todo) * 2))} minutes"]
            self.text(",  ".join(p for p in parts if p) + ".  You can stop after any question, each one counts.", 10, SOFT)
            self.button("Start", lambda: self.start(todo), True)
            if len(todo) > 3:
                self.button("Just three", lambda: self.start(todo[:3]))
        else:
            self.text("Done for today", 15, bold=True, pady=(22, 2))
            soon = sorted(day.forget.days_until(k.memory) + k.memory.last - now / day.DAY for k in book.known.values())
            self.text("Come back tomorrow." if soon and soon[0] < 1.5 else "Nothing is close to being forgotten yet.", 10, SOFT)
            self.button("Three more anyway", lambda: self.start(day.pick(self.cards, book, now, done + 3, main, gone=gone)))
        bad = [w for w in day.weak(self.cards, book, now) if w[0] < 7]
        if bad:
            self.text("Weakest: " + ",  ".join(f"{t} ({s:.0f}/10)" for s, _, t in bad), 10, SOFT, pady=(14, 0))
        if n > 1:
            self.text(f"{n} days in a row.", 10, SOFT, pady=(4, 0))
        changed = sum(C.state(c, self.seen_code) == "changed" for c in self.cards.values())
        if changed or gone:
            self.text(f"The code changed under {changed + len(gone)} questions. Ask Claude to look at them (python cards.py lists them).", 10, SOFT, pady=(4, 0))
        self.text(self.trust(book), 9, SOFT, pady=(18, 0))
        self.button("Close", self.root.destroy, side="right")

    def trust(self, book):
        g, f, c = grader(), day.fairness(book), day.calibration(book)
        out = []
        if g:
            e = g["exam"][g["way"]]
            out.append(f"Marked {'by ' + g['model'] if g['way'] != 'words' else 'by words only'}. In its exam it got {e['agree'] * 100:.0f}% of the marks right.")
        if f["agree"] is not None:
            out.append(f"On the {f['blind']} answers you marked yourself first, you two agreed on {f['agree'] * 100:.0f}% of the marks.")
        if c and c["repeats"] >= 20:
            out.append(f"It expected you to remember {c['expected'] * 100:.0f}% of the repeats. You did for {c['real'] * 100:.0f}%.")
        return "  ".join(out)

    # ---------- a round ----------
    def start(self, keys):
        if not keys:
            return self.home()
        self.queue, self.at, self.round = list(keys), 0, []
        threading.Thread(target=self.wake_model, daemon=True).start()
        self.ask()

    def wake_model(self):
        if not grade.resting() and self.model.find():
            self.model.warm()

    def ask(self, again=False):
        self.clear()
        self.card, self.again = self.cards[self.queue[self.at]], again
        c = self.card
        self.text(f"{self.at + 1} of {len(self.queue)}   ·   {c.project}   ·   {c.topic}", 10, AMBER)
        self.text(c.question, 17, bold=True, pady=(6, 10))
        s = C.shown(c)
        if s:
            path, first, lines, mark = s
            box = tk.Text(self.page, font=(self.mono, 10), bg=CARD, fg=INK, bd=0, padx=12, pady=8, height=len(lines), wrap="none", highlightthickness=0, takefocus=0)
            box.tag_configure("it", foreground=AMBER)
            for i, x in enumerate(lines):
                box.insert("end", f"{first + i:4}  {x}" + ("\n" if i < len(lines) - 1 else ""), "it" if i == mark else "")
            box.config(state="disabled")
            box.pack(fill="x", pady=(0, 10))
        self.answer_box("Say it out loud with Wispr Flow, like to a person across the table. No peeking.")
        self.button("Mark it", self.submit, True)
        self.button("I don't know", lambda: self.submit(blank=True))
        self.button("Stop here", self.end if self.round else self.home, side="right")

    def answer_box(self, hint, height=9):
        rim = tk.Frame(self.page, bg=CARD, highlightthickness=1, highlightbackground=AMBER, padx=12, pady=10)
        rim.pack(fill="both", expand=True)
        self.box = tk.Text(rim, font=self.f(12), bg=CARD, fg=INK, insertbackground=AMBER, bd=0, height=height, wrap="word", highlightthickness=0, undo=True,
                           selectbackground=AMBER, selectforeground=BG, spacing3=3)
        self.box.pack(fill="both", expand=True)
        self.box.bind("<Control-Return>", lambda e: self.press())
        row = tk.Frame(self.page, bg=BG)
        row.pack(fill="x", pady=(6, 0))
        self.clock = tk.Label(row, font=self.f(10), fg=SOFT, bg=BG)
        self.clock.pack(side="right")
        tk.Label(row, text=hint + "  Ctrl+Enter when you're done.", font=self.f(10), fg=SOFT, bg=BG, anchor="w").pack(side="left")
        self.began = time.time()
        self.root.focus_force()
        self.box.focus_set()

    def marking(self, question, points, traps, answer, then):
        """Marks in the background, so the window stays alive."""
        self.busy = True
        for b in self.foot.winfo_children():
            b.config(state="disabled")
        note = self.text("Marking…", 11, AMBER, pady=(8, 0))
        g = grader()

        def work():
            model = None if grade.resting() else self.model if self.model.name or self.model.find() else None
            way = g.get("way", "both") if model and g.get("model") == model.name else "both"
            r = grade.grade(question, points, traps, answer, model, way,
                            lambda i, n: self.jobs.append(lambda: note.winfo_exists() and note.config(text=f"Marking… {i} of {n}")))

            def show():
                self.busy = False
                then(r)
            self.jobs.append(show)
        threading.Thread(target=work, daemon=True).start()

    def submit(self, blank=False):
        said = "" if blank else self.box.get("1.0", "end").strip()
        if not blank and len(said.split()) < 3:
            return
        self.secs = time.time() - self.began
        c = self.card
        if blank:
            r = grade.Result([grade.Mark(0) for _ in c.points], [grade.Mark(0) for _ in c.traps], "you")
            return self.result(r, "")
        done = len(day.replay(self.log.rows(), self.cards).answers)
        blind = not self.again and done % self.cfg.get("blind_every", 3) == 1
        self.marking(c.question, c.points, c.traps, said, lambda r: self.yourself(r, said) if blind else self.result(r, said))

    # ---------- mark yourself first ----------
    def yourself(self, r, said):
        self.clear()
        self.text("First you", 10, AMBER)
        self.text("Which of these did you really say?", 17, bold=True, pady=(6, 4))
        self.text("I've marked it too, but you only see mine afterwards. That's how we find out if I'm fair. Click once for yes, twice for half.", 10, SOFT, pady=(0, 10))
        mine = [0.0] * len(self.card.points)
        for i, p in enumerate(self.card.points):
            row = tk.Frame(self.page, bg=CARD, padx=12, pady=8, cursor="hand2")
            row.pack(fill="x", pady=3)
            sign = tk.Label(row, text="☐", font=self.f(14), fg=SOFT, bg=CARD, width=2)
            sign.pack(side="left", anchor="n")
            t = self.text(p.text, 11, parent=row, less=90, side="left")

            def turn(e, i=i, sign=sign):
                mine[i] = {0.0: 1.0, 1.0: 0.5, 0.5: 0.0}[mine[i]]
                sign.config(text={0.0: "☐", 1.0: "☑", 0.5: "◐"}[mine[i]], fg=AMBER if mine[i] else SOFT)
            for x in (row, sign, t):
                x.bind("<Button-1>", turn)
        self.text("What you said", 10, SOFT, pady=(12, 2))
        self.text(said, 11, SOFT)
        self.button("Show me yours", lambda: self.result(r, said, mine), True)
        self.root.focus_set()

    # ---------- the marks ----------
    def result(self, r, said, mine=None):
        c = self.card
        given = [m.value for m in r.points]
        row = {"kind": "answer", "card": c.key, "text": said, "marks": given, "given": given, "traps": [int(m.value) for m in r.traps], "by": r.by, "secs": round(self.secs)}
        if mine is not None:
            row["mine"] = mine
        if self.again:
            row["again"] = True
        self.row = self.log.add(row)
        self.r, self.said, self.mine = r, said, mine
        self.round.append((c.key, self.row["t"]))
        self.show_result()

    def show_result(self):
        self.clear()
        c, r = self.card, self.r
        s = grade.score(c.points, [m.value for m in r.points], [m.value for m in r.traps])
        head = tk.Frame(self.page, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text=f"{s:g}", font=self.f(40, True), fg=GREEN if s >= 7 else AMBER if s >= 5 else RED, bg=BG).pack(side="left")
        tk.Label(head, text="/10", font=self.f(16), fg=SOFT, bg=BG).pack(side="left", anchor="s", pady=(0, 10))
        lines = next(v for top, v in VERDICT if s < top) if self.said else ["Honest. That's a zero, but now you'll see it again tomorrow."]
        self.text(lines[int(self.row["t"]) % len(lines)], 13, parent=head, less=170, side="left", padx=(18, 0))
        extra = grade.delivery(self.said, self.secs) if self.said else ""
        if extra:
            self.text(extra, 10, SOFT, pady=(2, 0))
        tk.Frame(self.page, bg=BG, height=10).pack()
        for i, (p, m) in enumerate(zip(c.points, r.points)):
            self.mark_row(p.text, m, i, "point", "key point" if p.must else "")
        for i, (t, m) in enumerate(zip(c.traps, r.traps)):
            if m.value:
                self.mark_row(f"You claimed: {t.text}\n{t.why}", grade.Mark(0, m.quote), i, "trap", "minus 2")
        self.text("How to say it", 10, AMBER, pady=(16, 2))
        self.text(c.best, 12)
        if C.state(c, self.seen_code) == "changed":
            self.text("The code behind this question changed since it was written, so check this one yourself.", 10, RED, pady=(8, 0))
        if self.said:
            self.text("What you said", 10, SOFT, pady=(14, 2))
            self.text(self.said, 11, SOFT)
        if r.by == "words" and self.said:
            self.text("Marked by words only, " + ("because a game is running." if grade.resting() else "because Ollama isn't running.") + " It's stricter than it should be with unusual wording.", 9, SOFT, pady=(10, 0))
        self.button("Next" if self.follow() is None else "Follow-up", self.next, True)
        self.button("Show me the code", self.code)
        self.button("Stop here", self.end, side="right")
        self.root.focus_set()

    def mark_row(self, text, m, i, what, tag):
        row = tk.Frame(self.page, bg=CARD, padx=12, pady=8)
        row.pack(fill="x", pady=3)
        sign, color = SIGN[m.value]
        tk.Label(row, text=sign, font=self.f(14, True), fg=color, bg=CARD, width=2).pack(side="left", anchor="n")
        if self.said:
            b = tk.Button(row, text="too kind" if m.value == 1 else "not fair", font=self.f(9), fg=SOFT, bg=CARD, bd=0, cursor="hand2", takefocus=0, activebackground=LINE, activeforeground=INK, command=lambda: self.unfair(what, i))
            b.pack(side="right", anchor="n")
        mid = tk.Frame(row, bg=CARD)
        mid.pack(side="left", fill="x", expand=True)
        self.text(text, 11, parent=mid, less=170)
        small = [tag] if tag else []
        if m.quote and what == "point":
            small.append(f"“{m.quote[:140]}”")
        if m.unsure:
            small.append("I'm not sure about this one")
        if self.mine and what == "point" and self.mine[i] != self.row["given"][i]:
            small.append({1: "you said yes", 0.5: "you said half", 0: "you said no"}[self.mine[i]])
        if small:
            self.text("  ·  ".join(small), 9, SOFT, parent=mid, less=170)

    def unfair(self, what, i):
        """Your call counts. It goes into the log, and into the numbers about how fair the grader is."""
        m = (self.r.points if what == "point" else self.r.traps)[i]
        m.value = {0: 1, 1: 0.5, 0.5: 0}[m.value] if what == "point" else 0
        m.unsure = False
        self.log.add({"kind": "fix", "of": self.row["t"], "what": what, "n": i, "to": m.value})
        at = self.canvas.yview()[0]
        self.show_result()
        self.root.after(10, lambda: self.canvas.yview_moveto(at))

    def code(self):
        found = C.shown(self.card) or C.code_of(self.card)
        if found:
            win.show_file(found[0], found[1] + (found[3] if len(found) == 4 else 0))

    # ---------- the follow-up ----------
    def follow(self):
        """What a real interviewer would ask next: into the hole, or one level deeper when there is none."""
        if self.again or not self.said:
            return None
        c = self.card
        hole = next((i for must in (True, False) for i, (p, m) in enumerate(zip(c.points, self.r.points)) if p.must == must and m.value < 1), None)
        if hole is not None:
            return c.points[hole].dig, [c.points[hole]]
        return (c.deeper, c.deeper_points) if c.deeper else None

    def next(self):
        f = self.follow()
        if f is None:
            return self.onward()
        self.clear()
        question, points = f
        deeper = question == self.card.deeper
        self.text("Good. One level deeper" if deeper else "Follow-up. You left a hole here", 10, AMBER)
        self.text(question, 17, bold=True, pady=(6, 10))
        self.answer_box("One or two sentences.", 6)
        self.button("Mark it", lambda: self.follow_marks(question, points), True)
        self.button("Skip", self.onward)

    def follow_marks(self, question, points):
        said = self.box.get("1.0", "end").strip()
        if len(said.split()) < 2:
            return

        def then(r):
            self.log.add({"kind": "follow", "of": self.row["t"], "question": question, "text": said, "marks": [m.value for m in r.points], "by": r.by})
            self.clear()
            v = min(m.value for m in r.points)
            self.text({1: "There it is.", 0.5: "Nearly.", 0: "No."}[v], 22, SIGN[v][1], True)
            self.text(question, 11, SOFT, pady=(4, 12))
            self.said = said
            for p, m in zip(points, r.points):
                row = tk.Frame(self.page, bg=CARD, padx=12, pady=10)
                row.pack(fill="x", pady=3)
                tk.Label(row, text=SIGN[m.value][0], font=self.f(14, True), fg=SIGN[m.value][1], bg=CARD, width=2).pack(side="left", anchor="n")
                self.text(p.text, 12, parent=row, less=90, side="left")
            self.text("Why it matters: say this without being asked, next time." if v == 1 and question != self.card.deeper else "", 10, SOFT, pady=(10, 0))
            self.button("Next", self.onward, True)
            self.root.focus_set()
        self.marking(question, points, [], said, then)

    def onward(self):
        self.at += 1
        if self.at < len(self.queue):
            self.ask(self.again)
        else:
            self.end()

    # ---------- the end ----------
    def end(self):
        self.clear()
        book = day.replay(self.log.rows(), self.cards)
        mine = {t for _, t in self.round}
        got = [a for a in book.answers if a["t"] in mine]
        if not got:
            return self.home()
        avg = sum(a["score"] for a in got) / len(got)
        mins = sum(a["secs"] for a in got) / 60
        self.text(f"{avg:.1f} out of 10", 26, GREEN if avg >= 7 else AMBER if avg >= 5 else RED, True)
        self.text(f"{len(got)} answers, {mins:.0f} minutes of talking.", 11, SOFT, pady=(2, 14))
        for a in sorted(got, key=lambda a: a["score"]):
            row = tk.Frame(self.page, bg=CARD, padx=12, pady=7)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=f"{a['score']:g}", font=self.f(12, True), width=4, bg=CARD, fg=GREEN if a["score"] >= 7 else AMBER if a["score"] >= 5 else RED).pack(side="left", anchor="n")
            self.text(self.cards[a["card"]].question, 11, parent=row, less=100, side="left")
        bad = [a["card"] for a in got if a["score"] < 5]
        main = self.cfg.get("main", "servellm")
        name = next(c.project for c in self.cards.values() if c.folder == main)
        self.text(f"If they asked you about {name} right now: {day.ready(self.cards, book, time.time(), main) * 100:.0f}%.", 11, pady=(14, 0))
        self.exam_note = self.text("", 10, SOFT, pady=(8, 0))
        self.button("Done", self.root.destroy, True)
        if bad and not self.again:
            self.button(f"Again: the {len(bad)} you blew" if len(bad) > 1 else "Again: the one you blew", lambda: self.redo(bad))
        self.button("Overview", self.home, side="right")
        self.root.focus_set()
        self.take_exam()

    def redo(self, keys):
        self.queue, self.at, self.round = keys, 0, []
        self.ask(again=True)

    def take_exam(self):
        """Once per AI model: the grader itself sits an exam, in the background, after your first round."""
        if grade.resting() or not self.model.name or grader().get("model") == self.model.name or getattr(self, "examined", False):
            return
        self.examined = True
        self.exam_note.config(text=f"One-time check: {self.model.name} is now taking an exam as a grader, a few minutes in the background. You can close this.")
        quiet = {"creationflags": 0x08000000 | 0x4000} if win.ON else {}

        def work():
            subprocess.run([sys.executable, str(HERE / "eval" / "run.py"), "--save"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **quiet)
            self.jobs.append(lambda: self.exam_note.winfo_exists() and self.exam_note.config(text=self.trust(day.replay(self.log.rows(), self.cards))))
        threading.Thread(target=work, daemon=True).start()


class Nudge:
    """The small card in the corner. It never takes the keyboard away from what you are doing."""

    def __init__(self, root, n):
        self.root, self.open = root, False
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=AMBER)
        fam = "Segoe UI" if "Segoe UI" in tkfont.families() else "TkDefaultFont"
        box = tk.Frame(root, bg=BG, padx=16, pady=12)
        box.pack(padx=1, pady=1)
        tk.Label(box, text=f"{n} questions about your own code", font=(fam, 12, "bold"), fg=INK, bg=BG).pack(anchor="w")
        tk.Label(box, text=f"About {n * 2} minutes. Three also count.", font=(fam, 10), fg=SOFT, bg=BG).pack(anchor="w", pady=(0, 10))
        for t, hours in (("Start", 0), ("In two hours", 2), ("Not today", 24)):
            tk.Button(box, text=t, command=lambda h=hours: self.choose(h), bd=0, padx=12, pady=5, font=(fam, 10), cursor="hand2", takefocus=0,
                      bg=CARD if hours else AMBER, fg=INK if hours else BG).pack(side="left", padx=(0, 8))
        root.update_idletasks()
        root.geometry(f"+{root.winfo_screenwidth() - root.winfo_width() - 24}+{root.winfo_screenheight() - root.winfo_height() - 72}")
        root.after(45000, lambda: self.choose(1))                   # nobody there: try again in an hour

    def choose(self, hours):
        self.open = hours == 0
        now = time.time()
        later(now + 3600 * hours if hours < 24 else day.today(None, now) + day.DAY)
        self.root.destroy()


def later(until):
    (HERE / "data").mkdir(exist_ok=True)
    (HERE / "data" / "nudge.json").write_text(json.dumps({"until": until}), encoding="utf-8")


def main():
    cards = C.load()
    if "--nudge" in sys.argv:                                       # started by wait.py
        now = time.time()
        book, cfg = day.replay(day.Log().rows(), cards), grade.settings()
        todo = day.pick(cards, book, now, cfg.get("a_day", 10), cfg.get("main", "servellm"))
        if not todo or day.done_today(book, now):                   # started already today: that counts, leave them alone
            return later(day.today(book, now) + day.DAY)
        root = tk.Tk()
        n = Nudge(root, len(todo))
        root.mainloop()
        if not n.open:
            return
    if not win.first_copy("ExplainBack"):
        return
    win.looks()
    root = tk.Tk()
    ico = HERE / "coach.ico"
    if ico.exists() and win.ON:
        root.iconbitmap(default=str(ico))
    Window(root, cards)
    root.mainloop()


if __name__ == "__main__":
    main()

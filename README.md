# Explain it back

Ten questions a day about my own projects, answered out loud and marked harshly. What I get wrong comes back, what I know well stays away longer. So when an interviewer asks why a line in ServeLLM exists, I've already said it a few times.

124 questions so far: 63 on ServeLLM, 9 on [Project memory](../project-memory), 8 each on [Alcom](../alcom-mate) and the [Undo button](../undo-button), 7 each on the [Keeper](../keeper) and the [Nightly breaker](../nightly-breaker), 6 each on the [Night shift](../night-shift) and [Quests](../quests), 5 each on the [Day planner](../day-planner) and the [Video builder](../video-builder).

## Start

| Do this | What happens |
|---|---|
| Double-click `run.bat` | Today's round opens. Talk with Wispr Flow, Ctrl+Enter when done. |
| Double-click `remind-me-daily.bat` | A small card asks once a day, after 11:00. Never in a game, while OBS is open, or when I'm away. `stop-reminding.bat` ends it. |
| Quit Claude, double-click `connect-claude.bat`, open Claude | "Ask me my questions of today" works in a chat, and Claude marks me. |

Ten take about 20 minutes. Three also count.

## A round

1. **A question.** Sometimes with a line of real code, with its comments hidden, because they'd give it away.
2. **The marks.** Every point I made or missed, with my own words as proof. Key points count double, a wrong claim costs two.
3. **How to say it.** A full answer that was checked against the code.
4. **A follow-up** into the hole I left, or one level deeper if there was none.

*Not fair* changes a mark. My call counts, and it goes into the numbers about how fair the grader is. Every third answer I mark myself first, before I see its marks.

## Who marks me?

The AI on this laptop never decides what is true. Questions, points and explanations were written beforehand (by Claude, from the code). The model gets one small question at a time: *does this answer say this point?* It has to copy the words that say so. No words, no credit.

There are two graders. One looks for known ways to say a point, the other is the Llama that Alcom already uses. Both take the same exam: 24 answers in my way of talking, with marks fixed beforehand. The better one marks me. This runs by itself after the first round.

| Exam for the word grader | marks right | kappa | average error |
|---|---|---|---|
| 35 hidden answers, first look | 85% | 0.70 | 1.7 points |
| 24 fresh answers, after the rules were final | 82% | 0.64 | 2.0 points, mostly too harsh |

Kappa is agreement beyond luck: 0 is guessing, 1 is perfect. Llama's result is in `data/grader.json` once it has run. The exam answers and their marks were written by Claude, so the marks I give myself are the more honest test.

While a game runs, the AI stays off the GPU and the word grader takes over.

## How it works

```
questions/     the questions with their marking sheets (FORMAT.md)
cards.py       reads them, and checks that the code they talk about still looks the same
matters.py     which code matters most, and has no question yet
forget.py      what I'm about to forget
day.py         today's ten, and how ready I am
hear.py        "cave cash" is "KV cache"
grade.py       the two graders         eval/   their exam
coach.pyw      the window              wait.py     the daily card
claude_tools.py   the same inside a Claude chat (MCP)
```

**Forgetting.** FSRS-6, written from its formulas. It gives the same numbers as the official library over 36,000 random reviews. Every question has a stability: the days until the chance that I still know it drops to 90%. Under 5 out of 10 counts as forgotten.

**Which code matters.** `matters.py` builds the call graph and runs PageRank on it: a function matters when functions that matter use it. It showed seven gaps in the first set of questions. Now 19 of ServeLLM's 30 most important functions have one.

**One file is the truth.** Every answer is one line added to `data/answers.jsonl`. Everything else is worked out from it, so a crash costs at most the last answer.

## Good to know

- If the code behind a question changes, the coach says so. If the code is gone, the question isn't asked.
- *If they asked you today* is an estimate: the chance I still know it times how well I said it last. Never asked counts as zero.
- New questions for another project: ask Claude, then `python cards.py --accept`.
- `config.json`: questions per day, main project, time of the reminder.

Tests: `python tests/test_coach.py`. The grader's exam: `python eval/run.py --show`.

"""Stateful Quiz App: a web development quiz built on Streamlit session state.

Run it with:  python -m streamlit run quiz_app.py

The app opens on the five core questions. The sidebar builds other quizzes from
the full question bank. Finished quizzes are saved in quiz_history.json, next to
this file. Delete that file to clear the history.
"""

import csv
import html
import io
import json
import math
import os
import random
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import NotRequired, TypedDict

import altair as alt
import pandas as pd
import streamlit as st
from streamlit import runtime
from streamlit.web import cli


class Question(TypedDict):
    """The shape of one quiz question."""

    topic: str
    level: str
    question: str
    code: NotRequired[str]  # Shown above the options when present
    options: list[str]
    answer: int  # Index of the correct option
    hint: str
    explanation: str


class Attempt(TypedDict):
    """One finished quiz, as saved in the history file."""

    date: str
    mode: str
    score: int
    total: int
    points: int
    answers: dict[str, bool]  # Question text -> answered correctly


TOPICS = ["HTML", "CSS", "JavaScript", "Python", "APIs"]
LEVELS = ["Easy", "Medium", "Hard"]
LEVEL_POINTS = {"Easy": 10, "Medium": 20, "Hard": 30}
MODES = ["Standard", "Adaptive", "Smart review"]
LENGTHS = [5, 10, 15, 20, 25]
TIME_LIMITS = {"Off": 0, "15 seconds": 15, "30 seconds": 30, "60 seconds": 60}
CORE_QUESTIONS = 5  # The first questions in the bank, one per topic
FIFTY_FIFTY_USES = 2
MAX_STREAK_BONUS = 20
CERTIFICATE_PERCENT = 80
HISTORY_FILE = Path(__file__).with_name("quiz_history.json")

QUESTIONS: list[Question] = [
    # ----- The five core questions -----
    {
        "topic": "HTML",
        "level": "Easy",
        "question": "What does HTML stand for?",
        "options": [
            "Hyper Text Markup Language",
            "High Tech Modern Language",
            "Hyper Transfer Markup Language",
            "Home Tool Markup Language",
        ],
        "answer": 0,
        "hint": "The first two words describe text that links to other text.",
        "explanation": "HTML marks up text with tags that describe a page's structure.",
    },
    {
        "topic": "CSS",
        "level": "Easy",
        "question": "Which CSS property changes the color of an element's text?",
        "options": ["text-color", "font-color", "color", "foreground"],
        "answer": 2,
        "hint": "The property name is a single word.",
        "explanation": "The property is just color. The other three do not exist.",
    },
    {
        "topic": "JavaScript",
        "level": "Easy",
        "question": "Which keyword declares a variable that cannot be reassigned?",
        "options": ["let", "const", "var", "static"],
        "answer": 1,
        "hint": "It is short for a word that means never changing.",
        "explanation": "Assigning a new value to a const variable throws a TypeError.",
    },
    {
        "topic": "Python",
        "level": "Easy",
        "question": "Which built-in function returns the number of items in a list?",
        "options": ["count()", "size()", "length()", "len()"],
        "answer": 3,
        "hint": "Python shortens the name to three letters.",
        "explanation": "len() also works on strings, tuples, dictionaries and sets.",
    },
    {
        "topic": "APIs",
        "level": "Easy",
        "question": "Which HTTP method is meant for reading data from a REST API?",
        "options": ["POST", "GET", "PUT", "DELETE"],
        "answer": 1,
        "hint": "Browsers use this method when you open a web page.",
        "explanation": "GET only reads. POST, PUT and DELETE change server data.",
    },
    # ----- HTML -----
    {
        "topic": "HTML",
        "level": "Easy",
        "question": "Which element creates a link to another page?",
        "options": ["a", "link", "href", "nav"],
        "answer": 0,
        "hint": "Its name is short for anchor.",
        "explanation": "The a element makes links. The link element loads stylesheets.",
    },
    {
        "topic": "HTML",
        "level": "Medium",
        "question": "Which attribute describes an image for screen readers?",
        "options": ["title", "alt", "label", "caption"],
        "answer": 1,
        "hint": "It is short for alternative.",
        "explanation": "The alt text also appears when an image fails to load.",
    },
    {
        "topic": "HTML",
        "level": "Medium",
        "question": "Which element should wrap the unique content of a page?",
        "options": ["section", "div", "main", "article"],
        "answer": 2,
        "hint": "A page should show only one of these.",
        "explanation": "The main element lets assistive tools jump to the content.",
    },
    {
        "topic": "HTML",
        "level": "Hard",
        "question": "What does the defer attribute do on an external script?",
        "options": [
            "Runs it before the HTML is parsed",
            "Loads it when the user scrolls",
            "Stops it from running twice",
            "Runs it after the HTML is parsed",
        ],
        "answer": 3,
        "hint": "To defer something means to put it off until later.",
        "explanation": "Deferred scripts download in the background and run in order.",
    },
    # ----- CSS -----
    {
        "topic": "CSS",
        "level": "Easy",
        "question": "Which property adds space between content and its border?",
        "options": ["margin", "padding", "gap", "spacing"],
        "answer": 1,
        "hint": "Think of the soft filling inside a jacket.",
        "explanation": "Padding is inside the border. Margin is outside it.",
    },
    {
        "topic": "CSS",
        "level": "Medium",
        "question": "Which display value lays children out in one row by default?",
        "options": ["block", "grid", "flex", "none"],
        "answer": 2,
        "hint": "Its children can grow and shrink to fit.",
        "explanation": "A flex container uses the row direction unless you change it.",
    },
    {
        "topic": "CSS",
        "level": "Medium",
        "question": "Which unit always follows the root element's font size?",
        "options": ["em", "px", "vh", "rem"],
        "answer": 3,
        "hint": "The first letter of the unit stands for root.",
        "explanation": "rem means root em, so it follows the html element's font size.",
    },
    {
        "topic": "CSS",
        "level": "Hard",
        "question": "Which kind of selector has the highest specificity?",
        "options": ["Type", "ID", "Class", "Attribute"],
        "answer": 1,
        "hint": "It should match only one element on a page.",
        "explanation": "One ID outranks any number of classes, attributes or types.",
    },
    # ----- JavaScript -----
    {
        "topic": "JavaScript",
        "level": "Easy",
        "question": "Which call writes a message to the browser console?",
        "options": ["print()", "echo()", "console.log()", "document.write()"],
        "answer": 2,
        "hint": "The answer names the place the message goes to.",
        "explanation": "console.log() is the usual first step when debugging.",
    },
    {
        "topic": "JavaScript",
        "level": "Medium",
        "question": "What is the value of this expression?",
        "code": "typeof null",
        "options": ["object", "null", "undefined", "number"],
        "answer": 0,
        "hint": "The result surprises most people.",
        "explanation": "This old quirk was kept so that existing websites still work.",
    },
    {
        "topic": "JavaScript",
        "level": "Medium",
        "question": "Which array method returns a new array of changed items?",
        "options": ["forEach()", "push()", "indexOf()", "map()"],
        "answer": 3,
        "hint": "It turns every item into a new one, one to one.",
        "explanation": "map() returns a new array. forEach() returns undefined.",
    },
    {
        "topic": "JavaScript",
        "level": "Hard",
        "question": "In what order does this code print the letters?",
        "code": (
            'console.log("A");\n'
            'setTimeout(() => console.log("B"), 0);\n'
            'Promise.resolve().then(() => console.log("C"));\n'
            'console.log("D");'
        ),
        "options": ["A, B, C, D", "A, D, B, C", "A, D, C, B", "A, C, D, B"],
        "answer": 2,
        "hint": "Promise callbacks run before timers.",
        "explanation": "Normal code runs first, then promise callbacks, then timers.",
    },
    # ----- Python -----
    {
        "topic": "Python",
        "level": "Easy",
        "question": "Which keyword starts a function definition?",
        "options": ["function", "func", "def", "fun"],
        "answer": 2,
        "hint": "It is short for define.",
        "explanation": "A definition looks like def greet(name): and then a body.",
    },
    {
        "topic": "Python",
        "level": "Medium",
        "question": "What does this line of code print?",
        "code": 'print("quiz"[-1])',
        "options": ["q", "z", "i", "An error message"],
        "answer": 1,
        "hint": "Negative indexes count from the end.",
        "explanation": "Index -1 is always the last item of a sequence.",
    },
    {
        "topic": "Python",
        "level": "Medium",
        "question": "Which of these types cannot be changed after creation?",
        "options": ["list", "dict", "set", "tuple"],
        "answer": 3,
        "hint": "You write it with parentheses.",
        "explanation": "Tuples are immutable, so they can also be dictionary keys.",
    },
    {
        "topic": "Python",
        "level": "Hard",
        "question": "What does the second call to add() return?",
        "code": (
            "def add(item, items=[]):\n"
            "    items.append(item)\n"
            "    return items\n"
            "\n"
            "add(1)\n"
            "print(add(2))"
        ),
        "options": ["[1, 2]", "[2]", "[1]", "An error message"],
        "answer": 0,
        "hint": "Python creates a default value only once.",
        "explanation": "Both calls share one default list, so it keeps the first item.",
    },
    # ----- APIs -----
    {
        "topic": "APIs",
        "level": "Easy",
        "question": "Which data format do most web APIs use today?",
        "options": ["JSON", "CSV", "PDF", "INI"],
        "answer": 0,
        "hint": "Its name includes the word JavaScript.",
        "explanation": "JSON stands for JavaScript Object Notation.",
    },
    {
        "topic": "APIs",
        "level": "Medium",
        "question": "Which status code means a new resource was created?",
        "options": ["200", "201", "301", "404"],
        "answer": 1,
        "hint": "Codes that start with 2 mean success.",
        "explanation": "200 means OK, 301 means moved and 404 means not found.",
    },
    {
        "topic": "APIs",
        "level": "Medium",
        "question": "Which header names the format of the request body?",
        "options": ["Accept", "Authorization", "Host", "Content-Type"],
        "answer": 3,
        "hint": "The body of a request is also called its content.",
        "explanation": "Accept is different: it names the format you want back.",
    },
    {
        "topic": "APIs",
        "level": "Hard",
        "question": "Which method can create duplicates when a request is repeated?",
        "options": ["GET", "PUT", "POST", "DELETE"],
        "answer": 2,
        "hint": "The other three are idempotent.",
        "explanation": "Repeating PUT or DELETE leaves the server in the same state.",
    },
]


# ---------- Saved history ----------


class HistoryError(Exception):
    """The history file exists but could not be read or written."""


def load_history() -> list[Attempt]:
    """Read every saved attempt, oldest first."""
    try:
        saved = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return [
            Attempt(
                date=str(entry["date"]),
                mode=str(entry["mode"]),
                score=int(entry["score"]),
                total=max(int(entry["total"]), 1),
                points=int(entry["points"]),
                answers={str(k): bool(v) for k, v in entry["answers"].items()},
            )
            for entry in saved
        ]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise HistoryError from error


def save_history(attempts: list[Attempt]) -> None:
    """Write a new file first, then swap it in, so a crash loses nothing."""
    new_file = HISTORY_FILE.with_suffix(".tmp")
    try:
        new_file.write_text(json.dumps(attempts, indent=2), encoding="utf-8")
        os.replace(new_file, HISTORY_FILE)
    except OSError as error:
        raise HistoryError from error


def percent(score: int, total: int) -> int:
    """Return a score as a whole percentage."""
    return round(100 * score / total)


def full_quizzes(attempts: list[Attempt]) -> list[Attempt]:
    """Leave out practice rounds, which would distort the best score."""
    return [attempt for attempt in attempts if attempt["mode"] != "Practice"]


# ---------- Choosing questions ----------


def smart_order(pool: list[int]) -> list[int]:
    """Put the questions that were missed most often first."""
    asked: Counter[str] = Counter()
    missed: Counter[str] = Counter()
    try:
        for attempt in load_history():
            asked.update(attempt["answers"].keys())
            missed.update(text for text, ok in attempt["answers"].items() if not ok)
    except HistoryError:
        pass  # Without a readable history, every question counts as new

    def miss_rate(number: int) -> float:
        # The +1 and +2 place new questions between known and missed ones.
        text = QUESTIONS[number]["question"]
        return (missed[text] + 1) / (asked[text] + 2)

    return sorted(random.sample(pool, len(pool)), key=miss_rate, reverse=True)


def closest_level(pool: list[int], target: int) -> int:
    """Pick a random question whose level is as near as possible to target."""
    shuffled = random.sample(pool, len(pool))
    return min(
        shuffled, key=lambda n: abs(LEVELS.index(QUESTIONS[n]["level"]) - target)
    )


def next_adaptive_question() -> int:
    """Go one level up after a correct answer and one level down after a miss."""
    state = st.session_state
    last = QUESTIONS[state.quiz[-1]]
    step = 1 if state.choices[-1] == last["answer"] else -1
    unused = [number for number in state.pool if number not in state.quiz]
    return closest_level(unused, LEVELS.index(last["level"]) + step)


# ---------- Session state ----------


def start_quiz(
    quiz: list[int],
    *,
    mode: str = "Core",
    total: int | None = None,
    pool: list[int] | None = None,
    seconds: int = 0,
    shuffle: bool = False,
) -> None:
    """Set every value that belongs to one quiz back to its start."""
    state = st.session_state
    state.current_question = 0
    state.score = 0
    state.answered = False

    state.quiz_id = time.time_ns()  # Gives each quiz its own widget keys
    state.quiz = quiz  # Positions in QUESTIONS, in the order they are asked
    state.total = total or len(quiz)
    state.pool = pool or quiz
    state.mode = mode
    state.seconds = seconds  # Time limit per question, 0 for none
    state.shuffle = shuffle
    state.orders = {}  # Question index -> order of its options

    state.choices = []  # Picked option per question, None when time ran out
    state.times = []  # Seconds spent per question
    state.points = 0
    state.last_points = 0
    state.streak = 0
    state.best_streak = 0
    state.bookmarks = []  # Question indexes
    state.hints = []  # Question indexes
    state.removed = {}  # Question index -> options removed by 50/50

    state.builder_note = ""
    state.new_best = False
    state.celebrate = False
    state.save_failed = False
    state.question_started = time.time()


def init_state() -> None:
    """Create the session state the first time the app runs or after Restart."""
    if "current_question" not in st.session_state:
        start_quiz(list(range(CORE_QUESTIONS)))
    # The sidebar widgets read their starting values from these keys.
    st.session_state.setdefault("new_topics", TOPICS)
    st.session_state.setdefault("new_levels", LEVELS)
    st.session_state.setdefault("new_length", 10)
    st.session_state.setdefault("new_mode", MODES[0])
    st.session_state.setdefault("new_limit", "Off")
    st.session_state.setdefault("new_shuffle", True)


def active_question() -> Question:
    """Return the question that is on screen."""
    number: int = st.session_state.quiz[st.session_state.current_question]
    return QUESTIONS[number]


def choice_key() -> str:
    """Name the radio widget. A new name after 50/50 clears the old selection."""
    state = st.session_state
    index = state.current_question
    return f"choice_{state.quiz_id}_{index}_{len(state.removed.get(index, []))}"


def seconds_left() -> int:
    """Return the whole seconds left on the current question."""
    deadline: float = st.session_state.question_started + st.session_state.seconds
    return max(math.ceil(deadline - time.time()), 0)


def record_answer(choice: int | None) -> None:
    """Grade an answer, update the score and lock the question."""
    state = st.session_state
    index = state.current_question
    question = active_question()
    spent = time.time() - state.question_started

    state.answered = True
    state.choices.append(choice)
    state.times.append(round(min(spent, state.seconds or spent), 1))
    state.last_points = 0
    if choice != question["answer"]:
        state.streak = 0
        return
    state.score += 1
    state.streak += 1
    state.best_streak = max(state.best_streak, state.streak)
    earned = LEVEL_POINTS[question["level"]]
    if index in state.hints or index in state.removed:
        earned //= 2
    earned += min(5 * (state.streak - 1), MAX_STREAK_BONUS)
    state.last_points = earned
    state.points += earned


def finish_quiz() -> None:
    """Save the finished quiz and check for a new personal best."""
    state = st.session_state
    state.celebrate = state.score == state.total
    attempt = Attempt(
        date=datetime.now().isoformat(timespec="seconds"),
        mode=state.mode,
        score=state.score,
        total=state.total,
        points=state.points,
        answers={
            QUESTIONS[number]["question"]: choice == QUESTIONS[number]["answer"]
            for number, choice in zip(state.quiz, state.choices, strict=True)
        },
    )
    try:
        attempts = load_history()
        earlier = [percent(a["score"], a["total"]) for a in full_quizzes(attempts)]
        if earlier and state.mode != "Practice":
            state.new_best = percent(state.score, state.total) > max(earlier)
        save_history([*attempts, attempt])
    except HistoryError:
        state.save_failed = True


# ---------- Button callbacks ----------

# Streamlit runs a button's callback before it redraws the page, so the page
# always shows the updated state. The checks on `answered` make a fast
# double-click harmless: it cannot score twice or skip a question.


def submit_answer() -> None:
    """Grade the selected option, or count a miss when time has run out."""
    state = st.session_state
    if state.answered or state.current_question >= state.total:
        return
    choice = state.get(choice_key())
    if state.seconds and seconds_left() == 0:
        record_answer(None)
    elif choice is not None:
        record_answer(choice)


def next_question() -> None:
    """Move on to the next question, or to the results after the last one."""
    state = st.session_state
    if not state.answered:
        return
    state.current_question += 1
    state.answered = False
    state.question_started = time.time()
    if state.current_question == state.total:
        finish_quiz()
    elif state.current_question == len(state.quiz):  # Only in adaptive mode
        state.quiz.append(next_adaptive_question())


def restart_quiz() -> None:
    """Reset all session state. init_state() then sets the starting values."""
    st.session_state.clear()


def use_hint(index: int) -> None:
    """Reveal the hint for a question."""
    if index not in st.session_state.hints:
        st.session_state.hints.append(index)


def use_fifty_fifty(index: int) -> None:
    """Remove two wrong options from a question."""
    state = st.session_state
    if index in state.removed or len(state.removed) >= FIFTY_FIFTY_USES:
        return
    question = QUESTIONS[state.quiz[index]]
    wrong = [n for n in range(len(question["options"])) if n != question["answer"]]
    state.removed[index] = random.sample(wrong, 2)


def toggle_bookmark(index: int) -> None:
    """Add a question to the bookmarks, or take it out again."""
    bookmarks = st.session_state.bookmarks
    if index in bookmarks:
        bookmarks.remove(index)
    else:
        bookmarks.append(index)


def build_quiz() -> None:
    """Start the quiz described by the sidebar form."""
    state = st.session_state
    pool = [
        number
        for number, question in enumerate(QUESTIONS)
        if question["topic"] in state.new_topics
        and question["level"] in state.new_levels
    ]
    if not pool:
        state.builder_note = "Pick at least one topic and one level."
        return

    mode = state.new_mode
    wanted = state.new_length
    total = min(wanted, len(pool))
    if mode == "Adaptive":
        quiz = [closest_level(pool, LEVELS.index("Medium"))]
    elif mode == "Smart review":
        quiz = smart_order(pool)[:total]
    elif state.new_shuffle:
        quiz = random.sample(pool, total)
    else:
        quiz = pool[:total]
    start_quiz(
        quiz,
        mode=mode,
        total=total,
        pool=pool,
        seconds=TIME_LIMITS[state.new_limit],
        shuffle=state.new_shuffle,
    )
    if total < wanted:
        state.builder_note = f"{total} questions match, so this quiz has {total}."


# ---------- Question screen ----------

# The shortcuts use Alt because Streamlit ignores plain letters while an answer
# option has the keyboard focus. Buttons with a shortcut are not type="primary",
# because the shortcut text is hard to read on a colored button.


@st.fragment(run_every=1)
def show_timer(index: int) -> None:
    """Count down once a second without redrawing the rest of the page."""
    state = st.session_state
    if state.answered or state.current_question != index:
        return
    left = seconds_left()
    if left == 0:
        record_answer(None)
        st.rerun()
    st.progress(left / state.seconds, text=f"Time left: {left} seconds")


def show_bookmark_button(index: int) -> None:
    """Show the button that adds or removes a bookmark."""
    marked = index in st.session_state.bookmarks
    st.button(
        "Remove bookmark" if marked else "Bookmark",
        key=f"bookmark_{index}",
        icon=":material/bookmark_remove:" if marked else ":material/bookmark_add:",
        shortcut="Alt+B",
        on_click=toggle_bookmark,
        args=(index,),
    )


def show_answer_form(index: int, question: Question) -> None:
    """Show the options, the Submit button and the helpers."""
    state = st.session_state
    options = question["options"]
    if index not in state.orders:
        order = list(range(len(options)))
        if state.shuffle:
            random.shuffle(order)
        state.orders[index] = order
    removed = state.removed.get(index, [])

    if state.seconds:
        show_timer(index)
    with st.form(f"form_{state.quiz_id}_{index}", border=False):
        st.radio(
            question["question"],
            [number for number in state.orders[index] if number not in removed],
            index=None,
            format_func=lambda number: options[number],
            key=choice_key(),
            label_visibility="collapsed",
        )
        submitted = st.form_submit_button(
            "Submit",
            icon=":material/check:",
            shortcut="Alt+S",
            on_click=submit_answer,
        )
    if submitted:
        # A graded question no longer shows this form, so nothing was selected.
        st.warning("Select an answer first, then click Submit.")
    if index in state.hints:
        st.info(f"Hint: {question['hint']}")

    with st.container(horizontal=True):
        if index not in state.hints:
            st.button(
                "Hint",
                key=f"hint_{index}",
                icon=":material/lightbulb:",
                shortcut="Alt+H",
                on_click=use_hint,
                args=(index,),
            )
        uses_left = FIFTY_FIFTY_USES - len(state.removed)
        if uses_left and not removed:
            st.button(
                f"50/50 ({uses_left} left)",
                key=f"fifty_{index}",
                icon=":material/filter_alt:",
                shortcut="Alt+5",
                on_click=use_fifty_fifty,
                args=(index,),
            )
        show_bookmark_button(index)


def show_feedback(index: int, question: Question) -> None:
    """Mark the options, say whether the answer was right, and offer Next."""
    state = st.session_state
    correct = question["answer"]
    choice = state.choices[index]

    for number in state.orders[index]:
        option = question["options"][number]
        if number == correct:
            st.markdown(f":material/check_circle: **{option}** (correct answer)")
        elif number == choice:
            st.markdown(f":material/cancel: **{option}** (your answer)")
        else:
            st.markdown(f":material/radio_button_unchecked: {option}")

    if choice == correct:
        streak = f" That is {state.streak} in a row." if state.streak > 1 else ""
        st.success(f"Correct! You earned {state.last_points} points.{streak}")
    else:
        reason = "Time is up." if choice is None else "Incorrect."
        st.error(f"{reason} The correct answer is **{question['options'][correct]}**.")
    st.markdown(question["explanation"])

    with st.container(horizontal=True):
        st.button(
            "Next",
            key=f"next_{index}",
            icon=":material/arrow_forward:",
            shortcut="Alt+N",
            on_click=next_question,
        )
        show_bookmark_button(index)


def show_question() -> None:
    """Show the progress indicator and the current question."""
    state = st.session_state
    index = state.current_question
    question = active_question()

    st.progress(
        (index + 1) / state.total, text=f"Question {index + 1} of {state.total}"
    )
    st.markdown(
        f"Score: **{state.score}** · Points: **{state.points}** · "
        f"Streak: **{state.streak}**"
    )
    with st.container(border=True):
        st.markdown(f"**Topic: {question['topic']} ({question['level']})**")
        st.subheader(question["question"], anchor=False)
        if "code" in question:
            st.code(question["code"], language=None)
        if state.answered:
            show_feedback(index, question)
        else:
            show_answer_form(index, question)


# ---------- Results screen ----------


def practice_questions() -> list[int]:
    """Return the missed and bookmarked questions of this quiz."""
    state = st.session_state
    return [
        number
        for index, number in enumerate(state.quiz)
        if state.choices[index] != QUESTIONS[number]["answer"]
        or index in state.bookmarks
    ]


def show_review() -> None:
    """List every question with the given and the correct answer."""
    state = st.session_state
    show = st.radio(
        "Questions",
        ["All", "Missed", "Bookmarked"],
        horizontal=True,
        key="review_filter",
    )
    shown = 0
    for index, number in enumerate(state.quiz):
        question = QUESTIONS[number]
        options = question["options"]
        correct = question["answer"]
        choice = state.choices[index]
        if (show == "Missed" and choice == correct) or (
            show == "Bookmarked" and index not in state.bookmarks
        ):
            continue
        shown += 1
        with st.container(border=True):
            st.markdown(f"**{index + 1}. {question['topic']}: {question['question']}**")
            if "code" in question:
                st.code(question["code"], language=None)
            if choice == correct:
                st.markdown(f":material/check_circle: {options[correct]}")
            else:
                given = "No answer in time" if choice is None else options[choice]
                st.markdown(f":material/cancel: Your answer: {given}")
                st.markdown(
                    f":material/check_circle: Correct answer: {options[correct]}"
                )
            st.markdown(f"Time: {state.times[index]} seconds")
    if not shown:
        st.markdown("No questions to show here.")


def show_statistics() -> None:
    """Show the accuracy per topic and the time per question."""
    state = st.session_state
    asked: Counter[str] = Counter()
    right: Counter[str] = Counter()
    for number, choice in zip(state.quiz, state.choices, strict=True):
        question = QUESTIONS[number]
        asked[question["topic"]] += 1
        right[question["topic"]] += choice == question["answer"]

    st.markdown("**Correct answers by topic**")
    for topic in TOPICS:
        if asked[topic]:
            st.progress(
                right[topic] / asked[topic],
                text=f"{topic}: {right[topic]} of {asked[topic]}",
            )

    average = sum(state.times) / len(state.times)
    st.markdown(f"**Time per question** (average {average:.1f} seconds)")
    labels = [
        f"{index + 1}. {QUESTIONS[number]['topic']}"
        for index, number in enumerate(state.quiz)
    ]
    data = pd.DataFrame({"Question": labels, "Seconds": state.times})
    st.altair_chart(
        alt.Chart(data, height=60 + 28 * len(labels))
        .mark_bar(size=14, cornerRadiusEnd=4)
        .encode(
            x=alt.X("Seconds:Q"),
            y=alt.Y("Question:N", sort=None, title=None),
            tooltip=["Question:N", "Seconds:Q"],
        )
    )


def show_history() -> None:
    """Show the saved quizzes and the best score."""
    if st.session_state.save_failed:
        st.warning("This quiz could not be saved to the history file.")
    try:
        attempts = full_quizzes(load_history())
    except HistoryError:
        st.warning(f"{HISTORY_FILE.name} cannot be read. Fix it or delete it.")
        return
    if not attempts:
        st.markdown("No finished quizzes yet. Practice rounds are not listed.")
        return

    scores = [percent(a["score"], a["total"]) for a in attempts]
    with st.container(horizontal=True):
        st.metric("Quizzes finished", len(attempts))
        st.metric("Best score", f"{max(scores)}%")
        st.metric("Average score", f"{round(sum(scores) / len(scores))}%")

    st.markdown("**Last 10 quizzes, newest first**")
    recent = list(enumerate(attempts, start=1))[-10:]
    st.table(
        pd.DataFrame(
            {
                "Quiz": [str(number) for number, _ in reversed(recent)],
                "Date": [a["date"].replace("T", " ")[:16] for _, a in reversed(recent)],
                "Mode": [a["mode"] for _, a in reversed(recent)],
                "Score": [f"{a['score']} / {a['total']}" for _, a in reversed(recent)],
                "Points": [str(a["points"]) for _, a in reversed(recent)],
            }
        ).set_index("Quiz")
    )
    if len(recent) > 1:
        st.markdown("**Score in percent, oldest first**")
        data = pd.DataFrame(
            {
                "Quiz": [str(number) for number, _ in recent],
                "Percent": [percent(a["score"], a["total"]) for _, a in recent],
            }
        )
        st.altair_chart(
            alt.Chart(data, height=240)
            .mark_bar(size=24, cornerRadiusEnd=4)
            .encode(
                x=alt.X("Quiz:N", sort=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("Percent:Q", scale=alt.Scale(domain=[0, 100])),
                tooltip=["Quiz:N", "Percent:Q"],
            )
        )


def report_csv() -> str:
    """Return the results as CSV text for a spreadsheet."""
    state = st.session_state
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "Number",
            "Topic",
            "Level",
            "Question",
            "Your answer",
            "Correct answer",
            "Result",
            "Seconds",
        ]
    )
    for index, number in enumerate(state.quiz):
        question = QUESTIONS[number]
        choice = state.choices[index]
        writer.writerow(
            [
                index + 1,
                question["topic"],
                question["level"],
                question["question"],
                "" if choice is None else question["options"][choice],
                question["options"][question["answer"]],
                "Correct" if choice == question["answer"] else "Incorrect",
                state.times[index],
            ]
        )
    return output.getvalue()


def certificate_html(name: str) -> str:
    """Return a printable certificate as a web page."""
    state = st.session_state
    today = f"{datetime.now():%B %d, %Y}"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Quiz certificate</title>
<style>
  body {{ margin: 0; padding: 40px; background: #fff; color: #14182b;
         font-family: Georgia, serif; text-align: center; }}
  main {{ max-width: 720px; margin: auto; padding: 56px 32px;
         border: 6px double #2f4bc7; }}
  h1 {{ margin: 0 0 32px; font-size: 40px; }}
  .name {{ margin: 16px 0; font-size: 32px; font-weight: bold;
          overflow-wrap: anywhere; }}
  p {{ font-size: 18px; line-height: 1.5; }}
</style>
</head>
<body>
<main>
<h1>Web Development Quiz</h1>
<p>This certificate is awarded to</p>
<p class="name">{html.escape(name)}</p>
<p>for a score of {state.score} out of {state.total}
({percent(state.score, state.total)}%) and {state.points} points.</p>
<p>{today}</p>
</main>
</body>
</html>
"""


def show_downloads() -> None:
    """Offer the results as a spreadsheet and, for a good score, a certificate."""
    state = st.session_state
    st.download_button(
        "Download results (CSV)",
        report_csv(),
        file_name="quiz_results.csv",
        mime="text/csv",
        icon=":material/table:",
        on_click="ignore",
    )
    passed = percent(state.score, state.total) >= CERTIFICATE_PERCENT
    if not passed or state.total < CORE_QUESTIONS:
        st.markdown(
            f"Score {CERTIFICATE_PERCENT}% or more on a quiz with at least "
            f"{CORE_QUESTIONS} questions to unlock a certificate."
        )
        return
    name = st.text_input("Name on the certificate", max_chars=60, key="name").strip()
    if name:
        st.download_button(
            "Download certificate",
            certificate_html(name),
            file_name="quiz_certificate.html",
            mime="text/html",
            icon=":material/workspace_premium:",
            on_click="ignore",
        )


def show_results() -> None:
    """Show the final score, the Restart button and the details."""
    state = st.session_state

    st.header("Your results", anchor=False)
    with st.container(border=True):
        with st.container(horizontal=True):
            st.metric("Final score", f"{state.score} / {state.total}")
            st.metric("Points", state.points)
            st.metric("Best streak", state.best_streak)
            st.metric("Total time", f"{round(sum(state.times))} s")
        if state.score == state.total:
            st.markdown("Perfect score. You got every question right!")
        elif state.score >= state.total / 2:
            st.markdown("Nice work. Check the review below for the ones you missed.")
        else:
            st.markdown("Keep practicing. Read the review below, then try again.")
        if state.new_best:
            st.success("New personal best!")

        with st.container(horizontal=True):
            st.button("Restart", type="primary", on_click=restart_quiz)
            practice = practice_questions()
            if practice:
                st.button(
                    f"Practice missed and bookmarked ({len(practice)})",
                    icon=":material/replay:",
                    on_click=start_quiz,
                    args=(practice,),
                    kwargs={"mode": "Practice", "shuffle": True},
                )
    if state.celebrate:
        state.celebrate = False  # Only once, not on every redraw of this screen
        st.balloons()

    view = st.radio(
        "Details",
        ["Review", "Statistics", "History", "Downloads"],
        horizontal=True,
        key="details_view",
    )
    if view == "Review":
        show_review()
    elif view == "Statistics":
        show_statistics()
    elif view == "History":
        show_history()
    else:
        show_downloads()


# ---------- Page ----------


def show_quiz_builder() -> None:
    """Show the sidebar form that builds a custom quiz."""
    with st.sidebar:
        st.header("Build a quiz", anchor=False)
        with st.form("builder", border=False):
            st.multiselect("Topics", TOPICS, key="new_topics")
            st.multiselect("Levels", LEVELS, key="new_levels")
            st.selectbox("Number of questions", LENGTHS, key="new_length")
            st.selectbox(
                "Mode",
                MODES,
                key="new_mode",
                help="Adaptive gets harder when you are right and easier when you "
                "miss. Smart review starts with the questions you miss most.",
            )
            st.selectbox("Time limit per question", list(TIME_LIMITS), key="new_limit")
            st.toggle("Shuffle questions and options", key="new_shuffle")
            st.form_submit_button("Start new quiz", on_click=build_quiz)
        if st.session_state.builder_note:
            st.info(st.session_state.builder_note)


def main() -> None:
    """Draw the screen that matches the current session state."""
    st.set_page_config(page_title="Web Development Quiz", page_icon="📝")
    init_state()
    show_quiz_builder()
    st.title("Web Development Quiz", anchor=False)
    if st.session_state.current_question < st.session_state.total:
        show_question()
    else:
        show_results()


if __name__ == "__main__":
    if runtime.exists():
        main()
    else:
        # Started with "python quiz_app.py" or the editor's Run button.
        # Hand the file to Streamlit so that the app opens this way too.
        sys.argv = ["streamlit", "run", __file__]
        sys.exit(cli.main())

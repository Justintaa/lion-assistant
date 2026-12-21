from datetime import datetime, timedelta

import pytest

from lion.router import Command, parse
from lion.timers import (Reminders, SharedSpeaker, describe_duration, describe_left, find_duration, handle_timer,
                         make_notifier, parse_when)

NOW = datetime(2026, 12, 21, 0, 30)          # Monday, 12:30 AM


class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, **kw):
        self.now += timedelta(**kw)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def sched(tmp_path, clock):
    return Reminders(tmp_path / "data" / "reminders.json", now_fn=clock)


def say(sched, text):
    return handle_timer(parse(text), sched)


# ------------------------------------------------------------------ durations
@pytest.mark.parametrize("text,seconds", [
    ("5 minutes", 300), ("a minute", 60), ("an hour", 3600), ("90 seconds", 90),
    ("five minutes", 300), ("twenty five minutes", 1500), ("ten minute", 600),
    ("an hour and a half", 5400), ("half an hour", 1800), ("half hour", 1800), ("a quarter of an hour", 900),
    ("1 hour 30 minutes", 5400), ("1 hour and 30 minutes", 5400), ("2 hours", 7200),
    ("1 point 5 hours", 5400), ("2 and a half minutes", 150), ("1 and a half hours", 5400), ("45 secs", 45),
])
def test_find_duration(text, seconds):
    assert find_duration(text)[0] == seconds


def test_find_duration_none():
    assert find_duration("call mom") is None
    assert find_duration("at 5 pm") is None


def test_describe():
    assert describe_duration(300) == "5 minutes"
    assert describe_duration(60) == "1 minute"
    assert describe_duration(5400) == "1 hour and 30 minutes"
    assert describe_duration(90) == "1 minute and 30 seconds"
    assert describe_left(252) == "4 minutes and 12 seconds"


# ------------------------------------------------------------------ clock times
@pytest.mark.parametrize("text,when", [
    ("at 7 am", datetime(2026, 12, 21, 7, 0)),
    ("at 7 a m", datetime(2026, 12, 21, 7, 0)),
    ("7 30 pm", datetime(2026, 12, 21, 19, 30)),
    ("at 5 pm", datetime(2026, 12, 21, 17, 0)),
    ("at 7", datetime(2026, 12, 21, 7, 0)),                    # next 7 on the clock
    ("tomorrow", datetime(2026, 12, 22, 9, 0)),
    ("tomorrow at 9", datetime(2026, 12, 22, 9, 0)),
    ("tomorrow at 5", datetime(2026, 12, 22, 17, 0)),
    ("tomorrow morning", datetime(2026, 12, 22, 9, 0)),
    ("tomorrow evening", datetime(2026, 12, 22, 18, 0)),
    ("tonight", datetime(2026, 12, 21, 20, 0)),
    ("tonight at 9", datetime(2026, 12, 21, 21, 0)),
    ("at noon", datetime(2026, 12, 21, 12, 0)),
    ("at midnight", datetime(2026, 12, 22, 0, 0)),
    ("in 10 minutes", NOW + timedelta(minutes=10)),
    ("in an hour and a half", NOW + timedelta(minutes=90)),
    ("at 12 30 am", datetime(2026, 12, 21, 0, 30) + timedelta(days=1)),   # that moment just passed
    ("at 13 15", datetime(2026, 12, 21, 13, 15)),
])
def test_parse_when(text, when):
    assert parse_when(text, NOW)[0] == when


def test_parse_when_returns_the_message_left_over():
    when, rest = parse_when("to call mom at 5 pm", NOW)
    assert rest == "to call mom"
    assert parse_when("about dinner tomorrow", NOW)[1] == "about dinner"
    assert parse_when("in 10 minutes to stretch", NOW)[1] == "to stretch"


def test_parse_when_none_and_past():
    assert parse_when("to call mom", NOW) is None
    assert parse_when("call 30 people", NOW) is None
    assert parse_when("today", NOW) is None
    with pytest.raises(ValueError):
        parse_when("this morning", datetime(2026, 12, 21, 15, 0))


def test_afternoon_without_am_pm_picks_pm():
    assert parse_when("tomorrow afternoon at 3", NOW)[0] == datetime(2026, 12, 22, 15, 0)


# ------------------------------------------------------------------ routing
@pytest.mark.parametrize("said,target,query", [
    ("set a timer for 5 minutes", "set_timer", "5 minutes"),
    ("hey lion set a 10 minute timer", "set_timer", "10 minute"),
    ("start a timer for an hour and a half", "set_timer", "an hour and a half"),
    ("5 minute timer", "set_timer", "5 minute"),
    ("Set an alarm for 5 minutes", "set_alarm", "5 minutes"),
    ("set an alarm for 7 am", "set_alarm", "7 am"),
    ("wake me up at 7", "set_alarm", "at 7"),
    ("set a 7 am alarm", "set_alarm", "7 am"),
    ("remind me to call mom at 5 pm", "remind", "to call mom at 5 pm"),
    ("remind me about a dinner tomorrow", "remind", "about a dinner tomorrow"),
    ("set a reminder for-", "remind", ""),
    ("set a reminder to call mom in 10 minutes", "remind", "call mom in 10 minutes"),
    ("cancel the timer", "cancel", "timer"),
    ("stop my alarm", "cancel", "alarm"),
    ("cancel all timers", "cancel_all", "timer"),
    ("clear my reminders", "cancel_all", "reminder"),
    ("what timers do I have", "list", "timer"),
    ("list my reminders", "list", "reminder"),
    ("do I have any alarms set", "list", "alarm"),
    ("how much time is left", "left", ""),
    ("how long is left on the timer", "left", ""),
])
def test_timer_routing(said, target, query):
    assert parse(said) == Command("timer", target, query)


def test_timer_phrases_do_not_steal_other_commands():
    assert parse("stop").target == "play_pause"
    assert parse("play music").target == "play_pause"
    assert parse("what time is it").target == "time_now"
    assert parse("open the timer app").kind == "open"
    assert parse("search timers on amazon").kind == "search"


# ------------------------------------------------------------------ timers
def test_set_timer_and_it_fires(sched, clock):
    assert say(sched, "set a timer for 5 minutes") == "Timer set for 5 minutes."
    fired = []
    sched.tick(lambda item, late: fired.append((item.say, late)))
    assert fired == []
    clock.advance(minutes=5, seconds=1)
    sched.tick(lambda item, late: fired.append((item.say, late)))
    assert fired == [("Your timer for 5 minutes is done.", False)]
    sched.tick(lambda item, late: fired.append("again"))      # only once
    assert len(fired) == 1


def test_timer_needs_a_length(sched):
    assert "For how long" in say(sched, "set a timer")
    assert "For how long" in say(sched, "set a timer for 5")
    assert sched.items() == []


def test_timer_too_long(sched):
    assert "too long" in say(sched, "set a timer for 48 hours")
    assert sched.items() == []


def test_how_much_time_is_left(sched, clock):
    assert say(sched, "how much time is left") == "You don't have a timer running."
    say(sched, "set a timer for 10 minutes")
    clock.advance(minutes=5, seconds=48)
    assert say(sched, "how much time is left") == "4 minutes and 12 seconds left on your timer."
    say(sched, "set a timer for 1 hour")
    assert "and 1 more" in say(sched, "how long is left on the timer")


def test_cancel_timer_next_and_all(sched):
    say(sched, "set a timer for 5 minutes")
    say(sched, "set a timer for 20 minutes")
    say(sched, "set a timer for 1 hour")
    assert say(sched, "cancel the timer") == "Cancelled your timer."
    assert [i.label for i in sched.items()] == ["timer for 20 minutes", "timer for 1 hour"]
    assert say(sched, "cancel all timers") == "Cancelled 2 timers."
    assert say(sched, "cancel the timer") == "You don't have any timers."


# ------------------------------------------------------------------ alarms
def test_alarm_for_a_clock_time(sched):
    assert say(sched, "set an alarm for 7 am") == "Alarm set for 7:00 AM."
    item = sched.items("alarm")[0]
    assert item.say == "It's 7:00 AM. Your alarm is going off."


def test_alarm_tomorrow_and_wake_me_up(sched):
    assert say(sched, "wake me up tomorrow at 6 30 am") == "Alarm set for tomorrow at 6:30 AM."
    assert say(sched, "set an alarm for 7") == "Alarm set for 7:00 AM."


def test_alarm_with_a_length_still_works(sched, clock):
    """"Set an alarm for 5 minutes" is something people actually say."""
    assert say(sched, "set an alarm for 5 minutes") == "Alarm set for 5 minutes."
    assert sched.items("alarm")[0].due == (NOW + timedelta(minutes=5)).timestamp()


def test_alarm_without_a_time_asks(sched):
    assert "What time" in say(sched, "set an alarm")


# ------------------------------------------------------------------ reminders
def test_reminder_to_do_something(sched):
    reply = say(sched, "remind me to call my mom at 5 pm")
    assert reply == "Okay, I'll remind you to call your mom at 5:00 PM."
    assert sched.items()[0].say == "Reminder: call your mom."


def test_reminder_about_something_tomorrow(sched):
    reply = say(sched, "remind me about a dinner tomorrow")
    assert reply == "Okay, I'll remind you about a dinner tomorrow at 9:00 AM."
    assert sched.items()[0].say == "Reminder about a dinner."


def test_reminder_in_a_while(sched, clock):
    assert say(sched, "remind me in 10 minutes to stretch") == "Okay, I'll remind you to stretch at 12:40 AM."


def test_incomplete_reminders_ask_instead_of_guessing(sched):
    assert "all at once" in say(sched, "set a reminder for")
    assert "When should I remind you" in say(sched, "remind me to call mom")
    assert "What should I remind you about" in say(sched, "remind me at 5 pm")
    assert sched.items() == []


def test_reminder_for_a_time_that_has_passed(tmp_path):
    afternoon = Reminders(tmp_path / "r.json", now_fn=Clock(datetime(2026, 12, 21, 15, 0)))
    assert "already passed" in say(afternoon, "remind me this morning to stretch")
    assert afternoon.items() == []


def test_list_shows_time_left_on_timers_only(sched, clock):
    assert "don't have any timers" in say(sched, "what timers do I have")
    say(sched, "set a timer for 5 minutes")
    say(sched, "remind me to call mom at 5 pm")
    clock.advance(minutes=1)
    assert say(sched, "list my timers") == "You have 1: timer for 5 minutes, 4 minutes left."
    assert say(sched, "list my reminders") == "You have 1: reminder to call mom at 5:00 PM."


# ------------------------------------------------------------------ saving and alerts
def test_items_survive_a_restart(tmp_path, clock):
    path = tmp_path / "r.json"
    first = Reminders(path, now_fn=clock)
    say(first, "set a timer for 5 minutes")
    second = Reminders(path, now_fn=clock)
    assert [i.label for i in second.items()] == ["timer for 5 minutes"]


def test_late_items_are_flagged_and_announced_once(tmp_path, clock):
    path = tmp_path / "r.json"
    first = Reminders(path, now_fn=clock)
    say(first, "set a timer for 5 minutes")
    clock.advance(hours=3)                                    # Lion was off for hours
    again = Reminders(path, now_fn=clock)
    seen = []
    again.tick(lambda item, late: seen.append(late))
    again.tick(lambda item, late: seen.append("dup"))
    assert seen == [True]


def test_damaged_file_is_set_aside(tmp_path, clock):
    path = tmp_path / "r.json"
    path.write_text("{ not json", encoding="utf-8")
    sched = Reminders(path, now_fn=clock)
    assert sched.items() == []
    assert path.with_suffix(".bad").exists()
    say(sched, "set a timer for 1 minute")                    # and it still works afterwards
    assert len(sched.items()) == 1


def test_one_failing_alert_does_not_stop_the_rest(sched, clock, capsys):
    say(sched, "set a timer for 1 minute")
    say(sched, "set a timer for 2 minutes")
    clock.advance(minutes=3)
    got = []

    def notify(item, late):
        got.append(item.label)
        if len(got) == 1:
            raise RuntimeError("speaker broke")

    sched.tick(notify)
    assert len(got) == 2


def test_notifier_chimes_then_speaks(sched, clock):
    say(sched, "set a timer for 1 minute")
    clock.advance(minutes=1, seconds=1)
    events = []

    class Speaker:
        def say(self, text, shorten=True):
            events.append(("say", text, shorten))

    notify = make_notifier(Speaker(), chime=lambda: events.append("chime"), print_fn=lambda t: None)
    sched.tick(notify)
    assert events == ["chime", ("say", "Your timer for 1 minute is done.", False)]


def test_notifier_says_when_it_was_off(sched):
    events = []

    class Speaker:
        def say(self, text, shorten=True):
            events.append(text)

    item = sched.add("timer", NOW, "Your timer for 1 minute is done.", "timer for 1 minute")
    make_notifier(Speaker(), chime=lambda: None, print_fn=lambda t: None)(item, True)
    assert events == ["You missed this one while I was off. Your timer for 1 minute is done."]


def test_background_thread_fires_items(sched, clock):
    import threading

    say(sched, "set a timer for 1 minute")
    clock.advance(minutes=2)
    done = threading.Event()
    sched.start(lambda item, late: done.set(), interval=0.01)
    assert done.wait(2)
    sched.stop()


def test_shared_speaker_passes_calls_through():
    calls = []

    class Speaker:
        enabled = True

        def say(self, text, shorten=True):
            calls.append((text, shorten))
            return True

        def warm(self, phrases):
            calls.append(("warm", phrases))

    shared = SharedSpeaker(Speaker())
    assert shared.say("hi", shorten=False) is True
    shared.warm(["a"])
    assert shared.enabled is True
    assert calls == [("hi", False), ("warm", ["a"])]

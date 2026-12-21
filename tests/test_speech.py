import subprocess

from lion.speech import MAX_SPOKEN_CHARS, Speaker, list_voices, spoken_version


def test_only_the_first_sentence_is_spoken():
    reply = "I don't have a shortcut called 'x'. Add it under [apps] or [sites]. I saved it."
    assert spoken_version(reply) == "I don't have a shortcut called 'x'."


def test_which_one_questions_keep_the_options():
    reply = "Which one did you mean? Portal, Portal 2. Try saying more of the name."
    assert spoken_version(reply).startswith("Which one did you mean? Portal, Portal 2.")


def test_config_section_names_are_not_read_aloud():
    assert "[" not in spoken_version("Add it under [apps] in config. Then retry.")


def test_long_replies_are_capped_at_a_word_boundary():
    spoken = spoken_version("Apps: " + ", ".join(f"app{i}" for i in range(100)) + ".")
    assert len(spoken) <= MAX_SPOKEN_CHARS + 1 and spoken.endswith(".")
    assert not spoken[:-1].endswith("ap")


def test_say_sends_the_short_text_and_rate_to_the_runner():
    calls = []
    speaker = Speaker(rate=3, runner=lambda text, rate: calls.append((text, rate)))
    assert speaker.say("Opening vs code.") is True
    assert calls == [("Opening vs code.", 3)]


def test_rate_is_kept_in_range():
    assert Speaker(rate=99).rate == 10 and Speaker(rate=-99).rate == -10


def test_disabled_speaker_stays_silent():
    calls = []
    assert Speaker(enabled=False, runner=lambda *a: calls.append(a)).say("hello.") is False
    assert calls == []


def test_empty_reply_is_not_spoken():
    calls = []
    assert Speaker(runner=lambda *a: calls.append(a)).say("   ") is False and calls == []


def test_speaking_failure_turns_speech_off_instead_of_crashing():
    def broken(text, rate):
        raise FileNotFoundError("no powershell")

    speaker = Speaker(runner=broken)
    assert speaker.say("hello.") is False
    assert speaker.enabled is False


def test_a_timeout_also_turns_speech_off():
    def slow(text, rate):
        raise subprocess.TimeoutExpired("powershell", 30)

    speaker = Speaker(runner=slow)
    assert speaker.say("hello.") is False and speaker.enabled is False


def test_list_voices_cleans_up_the_output():
    assert list_voices(lambda: "Microsoft David Desktop\r\n\r\n Microsoft Zira Desktop \r\n") == [
        "Microsoft David Desktop", "Microsoft Zira Desktop"]


def test_list_voices_returns_nothing_when_powershell_is_missing():
    def broken():
        raise FileNotFoundError("no powershell")

    assert list_voices(broken) == []


def test_voice_name_goes_in_the_environment_not_the_command(monkeypatch):
    import lion.speech as speech

    calls = {}
    monkeypatch.setattr(speech.subprocess, "run", lambda cmd, **kw: calls.update(cmd=cmd, **kw))
    speech.make_powershell_runner("Microsoft Zira Desktop")("Hello.", 2)
    assert calls["env"]["LION_VOICE"] == "Microsoft Zira Desktop"
    assert "Zira" not in " ".join(calls["cmd"])
    assert calls["input"] == b"Hello." and "$s.Rate = 2" in calls["cmd"][-1]


def test_tricky_voice_names_cannot_inject_commands(monkeypatch):
    import lion.speech as speech

    calls = {}
    monkeypatch.setattr(speech.subprocess, "run", lambda cmd, **kw: calls.update(cmd=cmd, **kw))
    nasty = "x'; Remove-Item C:\\ -Recurse; '"
    speech.make_powershell_runner(nasty)("Hi.", 0)
    assert nasty not in " ".join(calls["cmd"])


def test_say_can_skip_shortening_for_voice_previews():
    calls = []
    speaker = Speaker(runner=lambda text, rate: calls.append(text))
    speaker.say("Good evening. All systems are running normally.", shorten=False)
    speaker.say("Good evening. All systems are running normally.")
    assert calls == ["Good evening. All systems are running normally.", "Good evening."]

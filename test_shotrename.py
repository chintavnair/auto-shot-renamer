from pathlib import Path

import pytest

from shotrename import format_name, parse_slate, plan


@pytest.mark.parametrize("text,expected", [
    ("Scene 12A, shot 3, take 2", "Scene12A_Shot03_Take02"),
    ("scene twelve apple shot three take two", "Scene12A_Shot03_Take02"),
    ("seen 4 shop 1 tape 7", "Scene04_Shot01_Take07"),
    ("take 3 scene 5 shot 2", "Scene05_Shot02_Take03"),
    ("sc 7 sh 2 tk 11", "Scene07_Shot02_Take11"),
    ("scene twenty one shot oh three take thirty", "Scene21_Shot03_Take30"),
    ("Scene 5, shot 2B, take 1", "Scene05_Shot02B_Take01"),
    ("Scene 3 shots, scene 3A, shot 6, take 3. Action", "Scene03A_Shot06_Take03"),
])
def test_parse(text, expected):
    assert format_name(parse_slate(text), "") == expected


def test_missing_shot_number_uses_description():
    s = parse_slate("Scene 3A, shot, shot. Teddy walking in. Take 1. Action.")
    assert format_name(s, ".mov") == "Scene03A_ShotTeddyWalkingIn_Take01.mov"


def test_missing_scene_number_uses_description():
    s = parse_slate("Scene, scene. Opening Diner. Shot 2, take 4. Action.")
    assert format_name(s, ".mov") == "SceneOpeningDiner_Shot02_Take04.mov"


def test_missing_take_number_never_falls_back():
    assert parse_slate("Scene 3A, shot 2, take. Action.") is None


@pytest.mark.parametrize("text", ["scene 5 shot 2", "hello everyone quiet please", "take two", ""])
def test_no_slate(text):
    assert parse_slate(text) is None


@pytest.mark.parametrize("text,expected", [
    ("Opening Diner", "Opening Diner.mov"), ("x.MOV", "x.MOV"), ("a/b", None), ("  ", None), ('bad?', None),
])
def test_clean_name(text, expected):
    from shotrename import clean_name
    assert clean_name(text, ".mov") == expected


def test_plan_conflict(tmp_path):
    a, b = tmp_path / "a.mov", tmp_path / "b.mov"
    a.touch(); b.touch()
    s = ((1, ""), (1, ""), 1)
    rows = plan([(a, "", s, ""), (b, "", s, "")])
    assert [r[3] for r in rows] == ["ok", "CONFLICT"]


def test_plan_existing_target(tmp_path):
    a = tmp_path / "a.wav"
    a.touch()
    (tmp_path / "Scene01_Shot01_Take01.wav").touch()
    assert plan([(a, "", ((1, ""), (1, ""), 1), "")])[0][3] == "CONFLICT"

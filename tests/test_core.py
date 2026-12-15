"""UI-free logic: playlists, subtitle discovery and parsing, A-B loop, resume history, paths, settings, themes."""
from __future__ import annotations

import os
import sqlite3

import pytest

from tekvideo.core import paths
from tekvideo.core.abloop import ABLoop
from tekvideo.core.history import History, file_key, should_resume
from tekvideo.core.playlist import Playlist, folder_media, natural_key
from tekvideo.core.settings import Settings
from tekvideo.core.subtitles import CueTrack, find_external_subs, load_cues, parse_ass, parse_srt_vtt
from tekvideo.core.timefmt import fmt_time


def touch(p, text=""):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return str(p)


# ---- playlists ---------------------------------------------------------------------------------------------
def test_natural_sort_numbers_and_case():
    names = ["Episode 10.mkv", "episode 2.mkv", "Episode 1.mkv", "Episode 1b.mkv", "extra.mp4", "Episode 02a.mkv"]
    assert sorted(names, key=natural_key) == ["Episode 1.mkv", "Episode 1b.mkv", "episode 2.mkv",
                                              "Episode 02a.mkv", "Episode 10.mkv", "extra.mp4"]


def test_folder_media_skips_non_media(tmp_path):
    for n in ("b 10.mkv", "b 9.mp4", "notes.txt", "cover.jpg", "b 1.WEBM", "song.flac"):
        touch(tmp_path / n)
    (tmp_path / "sub.mkv").mkdir()
    assert [os.path.basename(p) for p in folder_media(str(tmp_path))] == ["b 1.WEBM", "b 9.mp4", "b 10.mkv",
                                                                          "song.flac"]


def test_playlist_for_file_next_prev_repeat(tmp_path):
    files = [touch(tmp_path / f"ep {i}.mkv") for i in (1, 2, 3)]
    pl = Playlist.for_file(files[1])
    assert pl.index == 1 and pl.current.endswith("ep 2.mkv")
    assert pl.next_index() == 2 and pl.prev_index() == 0
    pl.go(2)
    assert pl.next_index() is None                 # end of list, repeat off
    pl.repeat = "all"
    assert pl.next_index() == 0
    pl.repeat = "one"
    assert pl.next_index(auto=True) == 2           # file ended by itself: play it again
    assert pl.next_index(auto=False) == 0          # "Next" button still moves on


def test_playlist_shuffle_visits_everything_once(tmp_path):
    files = [touch(tmp_path / f"v{i}.mp4") for i in range(12)]
    pl = Playlist.for_file(files[0], shuffle=True, seed=7)
    seen = [pl.index]
    while (n := pl.next_index()) is not None:
        pl.go(n)
        seen.append(n)
    assert sorted(seen) == list(range(12)) and seen != list(range(12))
    again = Playlist.for_file(files[0], shuffle=True, seed=7)
    assert again._order == Playlist.for_file(files[0], shuffle=True, seed=7)._order    # deterministic per seed


# ---- subtitles ---------------------------------------------------------------------------------------------
def test_find_external_subs(tmp_path):
    v = touch(tmp_path / "Movie Night.mkv")
    exact = touch(tmp_path / "Movie Night.srt")
    en = touch(tmp_path / "Movie Night.en.ass")
    sub_dir = touch(tmp_path / "Subs" / "Movie Night.English.vtt")
    touch(tmp_path / "Movie Nightly.srt")           # different film
    touch(tmp_path / "Other.srt")
    touch(tmp_path / "Movie Night.txt")
    found = find_external_subs(v)
    assert found[0] == exact
    assert set(found) == {exact, en, sub_dir}


SRT = "1\n00:00:01,000 --> 00:00:03,500\n<i>Hello</i> Tribe\n\n2\n00:00:04,000 --> 00:00:06,000\nLine one\nLine two\n"
VTT = "WEBVTT\n\n00:01.000 --> 00:03.500 align:start\nHello <b>Tribe</b>\n\n00:00:04.000 --> 00:00:06.000\nNext\n"
ASS = ("[Script Info]\nScriptType: v4.00+\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, "
       "MarginV, Effect, Text\nDialogue: 0,0:00:01.00,0:00:03.50,Default,,0,0,0,,{\\b1}Hello, Tribe\\Nagain\n")


def test_parse_srt_vtt_ass():
    s = parse_srt_vtt(SRT)
    assert [(c.start, c.end, c.text) for c in s] == [(1.0, 3.5, "Hello Tribe"), (4.0, 6.0, "Line one\nLine two")]
    v = parse_srt_vtt(VTT)
    assert [(c.start, c.text) for c in v] == [(1.0, "Hello Tribe"), (4.0, "Next")]
    a = parse_ass(ASS)
    assert [(c.start, c.end, c.text) for c in a] == [(1.0, 3.5, "Hello, Tribe\nagain")]


def test_cue_lookup_with_delay(tmp_path):
    p = touch(tmp_path / "x.srt", SRT)
    t = CueTrack(load_cues(p))
    assert t.text_at(2.0) == "Hello Tribe"
    assert t.text_at(3.7) == ""
    assert t.text_at(3.7, delay=0.5) == "Hello Tribe"     # subtitles shown 0.5 s later


def test_load_cues_legacy_encoding(tmp_path):
    p = tmp_path / "latin.srt"
    p.write_bytes("1\n00:00:01,000 --> 00:00:02,000\nCafé déjà vu\n".encode("cp1252"))
    assert load_cues(str(p))[0].text == "Café déjà vu"


# ---- A-B loop ----------------------------------------------------------------------------------------------
def test_ab_loop_state_machine():
    ab = ABLoop()
    assert ab.state == "off" and ab.wrap(5) is None
    ab = ab.cycle(2.0)
    assert ab.state == "a" and ab.a == 2.0 and ab.wrap(50) is None
    ab = ab.cycle(5.0)
    assert ab.state == "active" and (ab.a, ab.b) == (2.0, 5.0)
    assert ab.wrap(4.9) is None and ab.wrap(5.0) == 2.0
    assert ab.cycle(1.0).state == "off"
    swapped = ABLoop().cycle(8.0).cycle(3.0)          # B before A: swapped
    assert (swapped.a, swapped.b) == (3.0, 8.0)
    same = ABLoop().cycle(3.0).cycle(3.01)            # zero-length loop ignored, still waiting for B
    assert same.state == "a"
    assert "→" in swapped.label()


# ---- resume history ----------------------------------------------------------------------------------------
def test_should_resume_window():
    assert not should_resume(10, 1000)                # 1 %
    assert should_resume(100, 1000)                   # 10 %
    assert not should_resume(960, 1000)               # 96 %
    assert should_resume(960, 1000, 5, 98)
    assert not should_resume(5, 0)


def test_history_persists_and_clears(tmp_path):
    v = touch(tmp_path / "film.mkv", "x" * 100)
    db = tmp_path / "h" / "history.db"
    h = History(db)
    h.save(v, 61.5, 600, aid="2", sid="3", speed=1.25)
    h.close()
    h2 = History(db)
    e = h2.get(v)
    assert (e.position, e.duration, e.aid, e.sid, e.speed) == (61.5, 600, "2", "3", 1.25)
    assert abs(e.fraction - 0.1025) < 1e-9 and h2.count() == 1
    h2.save(v, 70, 600)
    assert h2.count() == 1 and h2.get(v).position == 70
    (tmp_path / "film.mkv").write_text("y" * 200)     # file replaced: new size = new key
    assert h2.get(v) is None
    h2.clear()
    assert h2.count() == 0
    assert sqlite3.connect(db).execute("SELECT COUNT(*) FROM history").fetchone()[0] == 0


def test_file_key_is_path_and_size(tmp_path):
    v = touch(tmp_path / "a.mp4", "abc")
    assert file_key(v).endswith("|3")


# ---- paths: installed vs portable --------------------------------------------------------------------------
def test_data_dir_installed_and_portable(tmp_path, monkeypatch):
    monkeypatch.delenv("TEKVIDEO_DATA_DIR", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    prog = tmp_path / "TekVideo-0.1.0"
    prog.mkdir()
    monkeypatch.setattr(paths, "program_dir", lambda: prog)
    paths.set_portable(False)
    d = paths.data_dir()
    assert d in (tmp_path / "appdata" / "TekVideo", tmp_path / "xdg" / "tekvideo")
    (prog / "portable.flag").write_text("")
    assert paths.is_portable() and paths.data_dir() == prog / "data"
    assert paths.history_path() == prog / "data" / "history.db"
    assert paths.settings_path() == prog / "data" / "settings.json"
    (prog / "portable.flag").unlink()
    paths.set_portable(True)                          # --portable switch
    try:
        assert paths.data_dir() == prog / "data"
    finally:
        paths.set_portable(False)


def test_history_in_portable_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("TEKVIDEO_DATA_DIR", raising=False)
    prog = tmp_path / "Portable"
    prog.mkdir()
    (prog / "portable.flag").write_text("")
    monkeypatch.setattr(paths, "program_dir", lambda: prog)
    v = touch(tmp_path / "clip.mp4", "data")
    h = History(paths.history_path())
    h.save(v, 12, 100)
    h.close()
    assert (prog / "data" / "history.db").is_file()
    assert History(prog / "data" / "history.db").get(v).position == 12


# ---- settings & themes -------------------------------------------------------------------------------------
def test_settings_round_trip_and_clamp(tmp_path):
    p = tmp_path / "settings.json"
    s = Settings(path=str(p))
    s.engine, s.hwdec, s.sub_scale, s.volume, s.repeat = "qt", False, 1.5, 150, "one"
    s.save()
    s2 = Settings.load(p)
    assert (s2.engine, s2.hwdec, s2.sub_scale, s2.volume, s2.repeat) == ("qt", False, 1.5, 100, "one")
    p.write_text('{"engine": "vlc", "sub_delay": 2, "volume": "loud", "repeat": "forever"}')
    s3 = Settings.load(p)
    assert (s3.engine, s3.sub_delay, s3.volume, s3.repeat) == ("auto", 2.0, 80, "off")
    p.write_text("{broken")
    assert Settings.load(p).engine == "auto"


def test_themes_ember_default_and_jungle(tmp_path):
    from tekvideo.gui.theme.palette import DEFAULT_THEME, THEMES, Appearance
    assert DEFAULT_THEME == "ember" and THEMES["ember"].label == "Ember"
    assert not any(t.label == "TekTribe Ember" for t in THEMES.values())
    j = THEMES["jungle"]
    assert (j.text, j.accent, j.base_top, j.action) == ("#FFFFFF", "#55FF00", "#00AA00", "#00FF7F")
    e = THEMES["ember"]
    assert (e.action, e.danger) == ("#D9A441", "#E5573B")       # "Tek" gold + "Video" ember
    a = Appearance(theme="jungle", custom_accent="#123400")
    a.save(tmp_path / "appearance.json")
    b = Appearance.load(tmp_path / "appearance.json")
    assert (b.theme, b.custom_accent) == ("jungle", "#123400")
    assert Appearance.from_dict({"theme": "tektribe"}).theme == "ember"


def test_fmt_time():
    assert fmt_time(0) == "0:00" and fmt_time(65.9) == "1:05" and fmt_time(3723) == "1:02:03"
    assert fmt_time(5, True) == "0:00:05" and fmt_time(None) == "0:00" and fmt_time(float("nan")) == "0:00"

import copy

import mutagen.id3 as id3
from mutagen.flac import FLAC

from qobuz_dl import downloader


def test_credit_key_folds_accents_case_and_whitespace():
    assert downloader._credit_key("João Gilberto") == "joao gilberto"
    assert downloader._credit_key("JOAO GILBERTO") == downloader._credit_key(
        "João  Gilberto"
    )
    assert downloader._credit_key("Patrícia Hora") == downloader._credit_key(
        "PATRICIA HORA"
    )


def test_parse_performers_handles_missing_or_empty_data():
    assert downloader._parse_performers({}) == []
    assert downloader._parse_performers({"performers": None}) == []
    assert downloader._parse_performers({"performers": ""}) == []
    assert downloader._parse_performers(
        {"performers": "A, MainArtist - B, FeaturedArtist, Composer"}
    ) == [("A", ["MainArtist"]), ("B", ["FeaturedArtist", "Composer"])]


def test_dedupe_credits_keeps_first_spelling():
    assert downloader._dedupe_credits(
        ["João Gilberto", "Joao Gilberto", "JOAO GILBERTO", "Ana Carolina"]
    ) == ["João Gilberto", "Ana Carolina"]


def test_normalize_credit_title_cases_uppercase_names():
    assert downloader._normalize_credit("JOAO GILBERTO") == "Joao Gilberto"
    assert downloader._normalize_credit("JOÃO GILBERTO") == "João Gilberto"
    assert downloader._normalize_credit("  João   Gilberto ") == "João Gilberto"
    assert downloader._normalize_credit("João Gilberto") == "João Gilberto"


def test_dedupe_credits_prefers_accented_spelling():
    assert downloader._dedupe_credits(
        ["Joao Gilberto", "João Gilberto"]
    ) == ["João Gilberto"]
    assert downloader._dedupe_credits(
        ["João Gilberto", "Joao Gilberto"]
    ) == ["João Gilberto"]
    assert downloader._dedupe_credits(["JOAO GILBERTO"]) == ["Joao Gilberto"]
    assert downloader._dedupe_credits(
        ["Patricia Hora", "Patrícia Hora", "Ana Carolina"]
    ) == ["Patrícia Hora", "Ana Carolina"]


def test_get_artists_and_composers_normalize_uppercase_and_accents():
    track = {
        "performer": {"name": "JOAO GILBERTO"},
        "performers": (
            "João Gilberto, MainArtist - "
            "Antônio Carlos Jobim, Composer"
        ),
        "composer": {"name": "ANTONIO CARLOS JOBIM"},
    }

    assert downloader._get_artists(track, {}, False) == "João Gilberto"
    assert downloader._get_composers(track, {}, False) == (
        "Antônio Carlos Jobim"
    )


def test_various_artists_album_artist_skips_other_artists(album_meta, track_meta):
    meta = copy.deepcopy(album_meta)
    for name in ("Various Artists", "VARIOUS ARTISTS"):
        meta["artist"]["name"] = name
        for track in meta["tracks"]["items"]:
            assert downloader._get_album_artists(track, meta, False) == (
                "Various Artists"
            )

    track = copy.deepcopy(track_meta)
    track["album"]["artist"]["name"] = "Various Artists"
    assert downloader._get_album_artists(track, track, True) == "Various Artists"


def test_album_artists_normalize_uppercase_album_artist(album_meta):
    meta = copy.deepcopy(album_meta)
    meta["artist"]["name"] = "GRUPO FUNDO DE QUINTAL"

    assert downloader._get_album_artists(
        meta["tracks"]["items"][0], meta, False
    ) == "Grupo Fundo De Quintal, Arlindo Cruz, Patrícia Hora"


def test_get_artists_dedupes_normalized_credits(album_meta):
    items = album_meta["tracks"]["items"]
    assert downloader._get_artists(items[0], album_meta, False) == (
        "Grupo Fundo De Quintal, João Gilberto, Arlindo Cruz, Patrícia Hora"
    )
    assert downloader._get_artists(items[1], album_meta, False) == (
        "Arlindo Cruz, Grupo Fundo de Quintal, Zeca Pagodinho, Patrícia Hora"
    )
    assert downloader._get_artists(items[2], album_meta, False) == (
        "Patrícia Hora, Ana Carolina, Grupo Fundo De Quintal, Arlindo Cruz"
    )


def test_get_artists_falls_back_to_album_artist(track_meta):
    track = dict(track_meta)
    track["performer"] = None
    track["performers"] = ""
    assert downloader._get_artists(track, track, True) == (
        "Grupo Fundo De Quintal, Arlindo Cruz, Patrícia Hora"
    )


def test_get_composers_dedupes_normalized_credits(album_meta):
    items = album_meta["tracks"]["items"]
    assert downloader._get_composers(items[0], album_meta, False) == (
        "Antônio Carlos Jobim, Tom Jobim"
    )
    assert downloader._get_composers(items[1], album_meta, False) == (
        "Arlindo Cruz, Antônio Carlos Jobim"
    )
    assert downloader._get_composers(items[2], album_meta, False) == (
        "Antônio Carlos Jobim"
    )


def test_get_album_artists_includes_all_main_artists(album_meta, track_meta):
    expected = "Grupo Fundo De Quintal, Arlindo Cruz, Patrícia Hora"
    for track in album_meta["tracks"]["items"]:
        assert downloader._get_album_artists(track, album_meta, False) == expected
    assert downloader._get_album_artists(track_meta, track_meta, True) == expected


def test_map_role_maps_album_and_track_spellings():
    assert downloader._map_role("main-artist") == "MainArtist"
    assert downloader._map_role("MainArtist") == "MainArtist"
    assert downloader._map_role("featured-artist") == "FeaturedArtist"
    assert downloader._map_role("composer-lyricist") == "ComposerLyricist"
    assert downloader._map_role("ComposerLyricist") == "ComposerLyricist"
    assert downloader._map_role("conductor") == "conductor"


def test_parse_artists_maps_roles_and_skips_invalid_entries():
    item = {
        "artists": [
            {"name": "A", "roles": ["main-artist"]},
            {"name": "", "roles": ["composer"]},
            "bad",
            {"name": "B", "roles": ["featured-artist", "composer-lyricist"]},
        ]
    }

    assert downloader._parse_artists(item) == [
        ("A", ["MainArtist"]),
        ("B", ["FeaturedArtist", "ComposerLyricist"]),
    ]


def test_album_artists_field_roles_merge_into_tags():
    album = {
        "title": "Album",
        "artist": {"name": "Album Artist"},
        "artists": [
            {"name": "Album Artist", "roles": ["main-artist"]},
            {"name": "Featured Guest", "roles": ["featured-artist"]},
            {"name": "Composer One", "roles": ["composer"]},
            {"name": "Composer Two", "roles": ["composer-lyricist"]},
            {"name": "Conductor Person", "roles": ["conductor"]},
        ],
        "composer": {"name": "Composer One"},
        "genres_list": ["Rock"],
        "release_date_original": "2020-01-01",
        "tracks_count": 1,
        "copyright": "(P) 2020",
        "tracks": {
            "items": [
                {
                    "title": "Track",
                    "track_number": 1,
                    "media_number": 1,
                    "performer": {"name": "Track Artist"},
                    "performers": "Track Artist, Performer",
                    "composer": {"name": "Track Composer"},
                    "copyright": "(P) 2020",
                }
            ]
        },
    }
    track = album["tracks"]["items"][0]

    assert downloader._get_artists(track, album, False) == (
        "Track Artist, Album Artist, Featured Guest"
    )
    assert downloader._get_album_artists(track, album, False) == "Album Artist"
    assert downloader._get_composers(track, album, False) == (
        "Track Composer, Composer One, Composer Two"
    )
    assert downloader._build_tags(track, album, False)["title"] == (
        "Track feat. Featured Guest"
    )


def test_featured_artists_are_normalized_deduped_and_formatted():
    track = {
        "title": "Song",
        "performers": (
            "Main Artist, MainArtist - "
            "JOAO, FeaturedArtist - João, FeaturedArtist - "
            "Ana Carolina, FeaturedArtist - ANA CAROLINA, FeaturedArtist"
        ),
    }

    featured = downloader._get_featured_artists(track, {}, False)

    assert featured == ["João", "Ana Carolina"]
    assert downloader._append_featured_artists("Song", featured) == (
        "Song feat. João, Ana Carolina"
    )


def test_various_artists_skips_album_artists_for_track_tags(album_meta):
    meta = copy.deepcopy(album_meta)
    meta["artist"]["name"] = "Various Artists"
    meta["artists"].append(
        {"name": "Guest Featured", "roles": ["featured-artist"]}
    )
    items = meta["tracks"]["items"]

    assert downloader._get_artists(items[0], meta, False) == (
        "Grupo Fundo De Quintal, João Gilberto"
    )
    assert downloader._get_composers(items[1], meta, False) == "Arlindo Cruz"
    assert downloader._get_featured_artists(items[0], meta, False) == [
        "João Gilberto"
    ]


def test_tag_flac_album_metadata(tmp_path, album_meta, make_audio_file):
    track = album_meta["tracks"]["items"][0]
    path = make_audio_file(tmp_path / "01. Nosso Fogo.flac")

    downloader.tag_flac(
        str(path), str(tmp_path), str(path), track, album_meta, is_track=False
    )

    audio = FLAC(str(path))
    assert audio["TITLE"][0] == "Nosso Fogo feat. João Gilberto"
    assert audio["ARTIST"][0] == (
        "Grupo Fundo De Quintal, João Gilberto, Arlindo Cruz, Patrícia Hora"
    )
    assert audio["ALBUMARTIST"][0] == (
        "Grupo Fundo De Quintal, Arlindo Cruz, Patrícia Hora"
    )
    assert audio["COMPOSER"][0] == "Antônio Carlos Jobim, Tom Jobim"
    assert audio["ALBUM"][0] == "Nosso Fogo (Ao Vivo)"
    assert audio["DATE"][0] == "2004"
    assert audio["TRACKNUMBER"][0] == "1"
    assert audio["TRACKTOTAL"][0] == "3"
    assert audio["GENRE"][0] == "Samba, Pagode"
    assert audio["LABEL"][0] == "Fixtures Records"


def test_tag_flac_track_metadata(tmp_path, track_meta, make_audio_file):
    path = make_audio_file(tmp_path / "Nosso Fogo.flac")

    downloader.tag_flac(
        str(path), str(tmp_path), str(path), track_meta, track_meta, is_track=True
    )

    audio = FLAC(str(path))
    assert audio["TITLE"][0] == "Nosso Fogo feat. João Gilberto"
    assert audio["ARTIST"][0] == (
        "Grupo Fundo De Quintal, João Gilberto, Arlindo Cruz, Patrícia Hora"
    )
    assert audio["ALBUMARTIST"][0] == (
        "Grupo Fundo De Quintal, Arlindo Cruz, Patrícia Hora"
    )
    assert audio["COMPOSER"][0] == "Antônio Carlos Jobim, Tom Jobim"
    assert audio["ALBUM"][0] == "Nosso Fogo (Ao Vivo)"
    assert audio["TRACKTOTAL"][0] == "3"


def test_tag_mp3_album_metadata(tmp_path, album_meta, make_audio_file):
    track = album_meta["tracks"]["items"][1]
    path = make_audio_file(tmp_path / "02. O Samba Continua.mp3")

    downloader.tag_mp3(
        str(path), str(tmp_path), str(path), track, album_meta, is_track=False
    )

    audio = id3.ID3(str(path))
    assert audio["TIT2"].text[0] == "O Samba Continua feat. Zeca Pagodinho"
    assert audio["TPE1"].text[0] == (
        "Arlindo Cruz, Grupo Fundo de Quintal, Zeca Pagodinho, Patrícia Hora"
    )
    assert audio["TPE2"].text[0] == (
        "Grupo Fundo De Quintal, Arlindo Cruz, Patrícia Hora"
    )
    assert audio["TCOM"].text[0] == "Arlindo Cruz, Antônio Carlos Jobim"
    assert audio["TALB"].text[0] == "Nosso Fogo (Ao Vivo)"
    assert str(audio["TDRC"].text[0]) == "2004"

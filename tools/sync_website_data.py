"""Sync the editorial website with the podcast's published episode registry.

The website deliberately does not invent episode copy. Published state, dates,
audio paths, headlines, and summaries are derived only from ``docs/episodes.json``.
The curated track list and any hand-written key points stay in the website data.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PODCAST_EPISODES = ROOT / "docs" / "episodes.json"
WEB_EPISODES = ROOT / "web" / "src" / "data" / "episodes.json"
WEB_ALBUMS = ROOT / "web" / "src" / "data" / "albums.json"

SERIES = {
    "lux": {"image": "art/lux.jpg", "tracks": 18, "year": 2025},
    "good-kid-maad-city": {"image": "art/gkmc.jpg", "tracks": 12, "year": 2012},
    "lemonade": {"image": "art/lemonade.jpg", "tracks": 12, "year": 2016},
    "debi-tirar-mas-fotos": {"image": "art/dtmf.jpg", "tracks": 17, "year": 2025},
    "ok-computer": {"image": "art/okc.jpg", "tracks": 12, "year": 1997},
    "barrio-fino": {"image": "art/barrio.jpg", "tracks": 21, "year": 2004},
    "discovery": {"image": "art/discovery.jpg", "tracks": 14, "year": 2001},
    "illmatic": {"image": "art/illmatic.jpg", "tracks": 10, "year": 1994},
    "velvet-underground-nico": {"image": "art/velvet.jpg", "tracks": 11, "year": 1967},
    "tour-de-france": {"image": "art/tdf.jpg", "tracks": 12, "year": 2003},
    "blonde": {"image": "art/blonde.jpg", "tracks": 17, "year": 2016},
    "richard-d-james-album": {"image": "art/rdj.jpg", "tracks": 10, "year": 1996},
    "homogenic": {"image": "art/homogenic.jpg", "tracks": 10, "year": 1997},
    "taylor-swift-1989": {"image": "art/1989.jpg", "tracks": 13, "year": 2014},
    "the-art-of-loving": {"image": "art/artofloving.jpg", "tracks": 12, "year": 2025},
    "pet-sounds": {"image": "art/petsounds.jpg", "tracks": 13, "year": 1966},
}

TRACK_TITLES = {
    "lux": [
        "Sexo, Violencia y Llantas",
        "Reliquia",
        "Divinize",
        "Porcelana",
        "Mio Cristo Piange Diamanti",
        "Berghain",
        "La Perla",
        "Mundo Nuevo",
        "De Madrugá",
        "Dios Es un Stalker",
        "La Yugular",
        "Focu ’Ranni",
        "Sauvignon Blanc",
        "Jeanne",
        "Novia Robot",
        "La Rumba del Perdón",
        "Memória",
        "Magnolias",
    ],
    "good-kid-maad-city": [
        "Sherane a.k.a Master Splinter's Daughter",
        "Bitch, Don't Kill My Vibe",
        "Backseat Freestyle",
        "The Art of Peer Pressure",
        "Money Trees (feat. Jay Rock)",
        "Poetic Justice (feat. Drake)",
        "good kid",
        "m.A.A.d city (feat. MC Eiht)",
        "Swimming Pools (Drank)",
        "Sing About Me, I'm Dying of Thirst",
        "Real (feat. Anna Wise)",
        "Compton (feat. Dr. Dre)",
    ],
    "discovery": [
        "One More Time",
        "Aerodynamic",
        "Digital Love",
        "Harder, Better, Faster, Stronger",
        "Crescendolls",
        "Nightvision",
        "Superheroes",
        "High Life",
        "Something About Us",
        "Voyager",
        "Veridis Quo",
        "Short Circuit",
        "Face to Face",
        "Too Long",
    ],
    "lemonade": [
        "Pray You Catch Me",
        "Hold Up",
        "Don't Hurt Yourself (feat. Jack White)",
        "Sorry",
        "6 Inch (feat. The Weeknd)",
        "Daddy Lessons",
        "Love Drought",
        "Sandcastles",
        "Forward (feat. James Blake)",
        "Freedom (feat. Kendrick Lamar)",
        "All Night",
        "Formation",
    ],
    "debi-tirar-mas-fotos": [
        "Nuevayol",
        "Voy a Llevarte Pa' PR",
        "Baile Inolvidable",
        "Perfumito Nuevo (feat. RaiNao)",
        "Weltita (feat. Chuwi)",
        "Veldá (feat. Omar Courtz & Dei V)",
        "El Clúb",
        "Ketu Tecré",
        "Bokete",
        "Kloufrens",
        "Turista",
        "Café con Ron (feat. Los Pleneros de la Cresta)",
        "Pitorro de Coco",
        "Lo Que Le Pasó a Hawaii",
        "Eoo",
        "DtMF",
        "La Mudanza",
    ],
    "ok-computer": [
        "Airbag",
        "Paranoid Android",
        "Subterranean Homesick Alien",
        "Exit Music (For a Film)",
        "Let Down",
        "Karma Police",
        "Fitter Happier",
        "Electioneering",
        "Climbing Up the Walls",
        "No Surprises",
        "Lucky",
        "The Tourist",
    ],
    "illmatic": [
        "The Genesis",
        "N.Y. State of Mind",
        "Life's a Bitch (feat. AZ)",
        "The World Is Yours",
        "Halftime",
        "Memory Lane (Sittin' in da Park)",
        "One Love",
        "One Time 4 Your Mind",
        "Represent",
        "It Ain't Hard to Tell",
    ],
    "velvet-underground-nico": [
        "Sunday Morning",
        "I'm Waiting for the Man",
        "Femme Fatale",
        "Venus in Furs",
        "Run Run Run",
        "All Tomorrow's Parties",
        "Heroin",
        "There She Goes Again",
        "I'll Be Your Mirror",
        "The Black Angel's Death Song",
        "European Son",
    ],
    # 2009年リマスター版の曲名。2003年の初出時は表題が『Tour de France
    # Soundtracks』で、2〜4曲目は「Étape 1／2／3」名義だった。
    "tour-de-france": [
        "Prologue",
        "Tour de France Étape 1",
        "Tour de France Étape 2",
        "Tour de France Étape 3",
        "Chrono",
        "Vitamin",
        "Aéro Dynamik",
        "Titanium",
        "Elektro Kardiogramm",
        "La Forme",
        "Régéneration",
        "Tour de France",
    ],
    # 配信版の曲順。雑誌付属のフィジカル版とは収録・曲順が異なる。
    "blonde": [
        "Nikes", "Ivy", "Pink + White", "Be Yourself", "Solo", "Skyline To",
        "Self Control", "Good Guy", "Nights", "Solo (Reprise)", "Pretty Sweet",
        "Facebook Story", "Close to You", "White Ferrari", "Seigfried",
        "Godspeed", "Futura Free",
    ],
    # 配信版(全10曲)。米国盤などは Girl/Boy EP 由来のボーナス曲を含み曲数が異なる。
    "richard-d-james-album": [
        "4", "Cornish Acid", "Peek 824545201", "Fingerbib", "Carn Marth",
        "To Cure a Weakling Child", "Goon Gumpas", "Yellow Calx", "Girl/Boy Song",
        "Logan Rock Witch",
    ],
    "homogenic": [
        "Hunter", "Jóga", "Unravel", "Bachelorette", "All Neon Like", "5 Years",
        "Immature", "Alarm Call", "Pluto", "All Is Full of Love",
    ],
    # 2014年オリジナルの標準盤(全13曲)。2023年の再録音版(Taylor's Version)は扱わない。
    "taylor-swift-1989": [
        "Welcome to New York", "Blank Space", "Style", "Out of the Woods",
        "All You Had to Do Was Stay", "Shake It Off", "I Wish You Would", "Bad Blood",
        "Wildest Dreams", "How You Get the Girl", "This Love", "I Know Places", "Clean",
    ],
    "the-art-of-loving": [
        "The Art of Loving (Intro)", "Nice to Each Other", "Lady Lady", "Close Up",
        "So Easy (To Fall in Love)", "Let Alone the One You Love", "Man I Need",
        "Something Inbetween", "Loud", "Baby Steps", "A Couple Minutes", "I've Seen It",
    ],
    # オリジナル(1966)の13曲の曲順。配信のモノ/ステレオ併録版や別テイク入りの版は扱わない。
    "pet-sounds": [
        "Wouldn't It Be Nice", "You Still Believe in Me", "That's Not Me",
        "Don't Talk (Put Your Head on My Shoulder)", "I'm Waiting for the Day",
        "Let's Go Away for Awhile", "Sloop John B", "God Only Knows",
        "I Know There's an Answer", "Here Today", "I Just Wasn't Made for These Times",
        "Pet Sounds", "Caroline, No",
    ],
}

TITLE_PATTERN = re.compile(
    r"#(?P<track>\d+)\s*(?P<headline>.+)『(?P<track_title>[^『』]+)』$"
)
COPYRIGHT_NOTE = re.compile(r"※歌詞の朗読.*$")


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _summary(description: str, limit: int = 150, min_sentence_boundary: int = 80) -> str:
    """Create display copy from the published show note without adding facts."""

    text = description.strip()
    text = re.sub(
        r"^海外アーティストの名盤を1曲ずつ深掘りするポッドキャスト。",
        "",
        text,
        count=1,
    )
    text = re.sub(r"^第\d+弾は[^。]+。", "", text, count=1)
    text = COPYRIGHT_NOTE.sub("", text).strip()
    if len(text) <= limit:
        return text

    clipped = text[: limit - 1]
    for punctuation in ("。", "、"):
        boundary = clipped.rfind(punctuation)
        if boundary >= min_sentence_boundary:
            return clipped[: boundary + 1]
    return clipped.rstrip() + "…"


def sync_website_data() -> int:
    podcast = _read_json(PODCAST_EPISODES)
    web_episodes = _read_json(WEB_EPISODES)
    albums = _read_json(WEB_ALBUMS)
    albums_by_id = {album["id"]: album for album in albums}

    published_by_image: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    for episode_number, episode in enumerate(podcast, start=1):
        image = episode.get("image")
        if image:
            published_by_image.setdefault(image, []).append((episode_number, episode))

    existing_ids = {episode["id"] for episode in web_episodes}
    for album_id, track_titles in TRACK_TITLES.items():
        album = albums_by_id[album_id]
        for track_number, track_title in enumerate(track_titles, start=1):
            episode_id = f"{album_id}-{track_number:02d}"
            if episode_id in existing_ids:
                continue
            web_episodes.append(
                {
                    "id": episode_id,
                    "episode_number": None,
                    "series_number": album["series_number"],
                    "track_number": track_number,
                    "album_id": album_id,
                    "track_title": track_title,
                    "title": None,
                    "web_summary": None,
                    "key_points": [],
                    "album_role": None,
                    "audio_file": None,
                    "duration": None,
                    "published": None,
                    "status": "upcoming",
                }
            )

    sources_by_album: dict[
        str, dict[int, tuple[int, dict[str, Any], re.Match[str]]]
    ] = {}
    for album_id in {*TRACK_TITLES, "barrio-fino"}:
        album_sources: dict[int, tuple[int, dict[str, Any], re.Match[str]]] = {}
        image = SERIES[album_id]["image"]
        for episode_number, source in published_by_image.get(image, []):
            match = TITLE_PATTERN.search(source.get("title", ""))
            if match:
                album_sources[int(match.group("track"))] = (
                    episode_number,
                    source,
                    match,
                )
        sources_by_album[album_id] = album_sources

    for target in web_episodes:
        album_sources = sources_by_album.get(target.get("album_id"))
        if album_sources is None:
            continue
        found = album_sources.get(target["track_number"])
        if not found:
            target.update(
                {
                    "episode_number": None,
                    "title": None,
                    "web_summary": None,
                    "audio_file": None,
                    "duration": None,
                    "published": None,
                    "status": "upcoming",
                }
            )
            continue

        episode_number, source, match = found
        target.update(
            {
                "episode_number": episode_number,
                "title": match.group("headline").strip(),
                "web_summary": _summary(
                    source["description"],
                    min_sentence_boundary=(
                        50
                        if target["album_id"] in {"lux", "good-kid-maad-city"}
                        else 80
                    ),
                ),
                "audio_file": f"audio/{source['audio_file']}",
                "published": source["published"].split("T", 1)[0],
                "status": "published",
            }
        )

    for album in albums:
        config = SERIES.get(album["id"])
        if not config:
            continue
        published_count = len(published_by_image.get(config["image"], []))
        album.update(
            {
                "release_year": config["year"],
                "episode_count": config["tracks"],
                "published_count": published_count,
                "status": "complete" if published_count >= config["tracks"] else "in_progress",
                "original_artwork": {
                    "src": config["image"],
                    "alt": f"{album['artist_name']}『{album['album_title']}』全曲解説シリーズのアートワーク",
                },
            }
        )

    _write_json(WEB_EPISODES, web_episodes)
    _write_json(WEB_ALBUMS, albums)
    return sum(len(sources) for sources in sources_by_album.values())


if __name__ == "__main__":
    count = sync_website_data()
    print(f"website data synced: {count} published episodes")

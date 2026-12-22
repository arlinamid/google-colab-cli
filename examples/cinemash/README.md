# CineMash – Reptér Edition

Egy dal énekhangját filmekből kivágott, valódi megszólalásokra cseréli. A zenei
alap, a ritmus és a szöveg marad. Beszédgenerálás és hangklónozás nincs benne.

A program a saját gépeden fut. A GPU-igényes lépéseket (Demucs, WhisperX) a
`colab` CLI-vel egy Colab GPU-n végzi, a munkamenetet a végén leállítja.
Saját GPU-val: `"gpu": "local"` a `project.json`-ban.

Kell hozzá: Python 3.12+, FFmpeg (`rubberband` szűrővel; enélkül
`"tempo_engine": "atempo"`), `yt-dlp` vagy `uvx`, és bejelentkezett `colab` CLI.

## Használat

```bash
alias cinemash="python examples/cinemash/cinemash.py --root ~/cinemash"

cinemash init repter --song "Reptér" --artist "Korda György"
# lyrics.txt: a szakasz szövege; project.json: "section": [kezdet, vég] másodpercben
cinemash prepare repter --source dal.wav      # vagy URL
# song_timeline.json: az időzítés kézi ellenőrzése

cinemash index ~/cinemash/data/subtitles      # .srt és .csv
# data/sources.json: a filmek forrása

cinemash run repter
```

A `run` addig ismétli a `match`, `fetch` és `verify` lépést (legfeljebb `rounds`
kör), amíg a terv minden klipje ellenőrzött, utána jön a `render` és a `report`.
A lépések külön is futtathatók; a letöltött klip, a felismert szöveg és a kész
vágás megmarad.

**Feliratok.** Az `.srt` fájl neve a film címe. A kézzel gyűjtött találatok (például
az MMKK keresőjéből) CSV-ben adhatók meg:

```csv
film,start,end,text
Egy film,00:12:34,00:12:36,"Már indul a gép."
```

**Források** (`data/sources.json`). Az `offset` másodpercben tolja el a feliratot, ha
a film más vágású. Forrás nélküli film nem kerül a tervbe.

```json
{
  "Egy film": {"source": "https://…", "offset": 0},
  "Másik film": {"source": "filmek/masik.mkv", "offset": 2.5}
}
```

Csak olyan felvételt adj meg, amelyet felhasználhatsz.

## Kézi felülbírálás

A `candidates.json` felsorolja a jelölteket, az `edit_plan.json` a kiválasztottakat.
A `project.json`-ban:

- `"pins": {"3": "914fff88b2a3"}`: a 3. szónál ez a klip kezdődjön;
- `"banned": ["baaa8fdd70d5"]`: ez a klip ne szerepeljen;
- `"matching": {"weights": {…}, "cut_penalty": …}`: a pontozás hangolása.

Utána `run` újra. A sikertelen letöltéseket a `failed.json` jegyzi; törlésével
újrapróbálhatók.

## Ahol eltér az eredeti tervtől

- **Szöveg pontja.** A pontos egyezés kötelező, ezért nem különböztetné meg a
  jelölteket; a 35% a hosszabb, egyben hagyott frázist jutalmazza.
- **Nyalábkeresés** a dinamikus programozás helyett: a filmismétlés büntetése a
  teljes addigi sorozattól függ, amit az egyszerű DP nem tud kezelni.
- **A dal szövegét nem felismerjük, hanem illesztjük** (forced alignment) a
  `lyrics.txt` alapján. Üres fájlnál marad a felismerés.
- **Frázison belüli tempó.** Ha egyetlen sebességgel minden szó 60 ms-on belül
  kezdődik, a frázis érintetlen marad; különben szavanként igazodik. 0,8× alatt nem
  lassít: szünetet hagy. 1,25× fölé csak akkor megy (legfeljebb 1,5×), ha a szó
  másképp nem férne el a következő előtt.

## Korlátok

- Hosszú hangszeres résznél az utolsó klip fut tovább, majd kimerevedik; az
  ütemre vágás a V0.3 feladata.
- Az MMKK-hoz nincs automatikus letöltő, mert a tömeges hozzáférés tisztázatlan.
- A `report` a szókezdéseket a beszédfelismerő időpontjaiból számolja, nem a kész
  videóból méri.

## Teszt

```bash
uv run pytest examples/cinemash/tests
```

A teszt szintetikus filmekből teljes videót készít, és a kész MP4-ben méri vissza
a szókezdéseket és a képváltásokat.

"""Globe requests Rigel recognizes in code, so they work without a model.

``answer(text)`` matches the whole sentence against a small grammar and calls
God's Eye View directly. Small local models are slow and unreliable at picking
the globe's tools (seen live 2026-12-24: "what's flying over Atlanta" worked 1
time in 10), and Claude can be over its limit.

A wrong match is worse than none: anything not recognized word for word, or
whose "place" doesn't look like one, returns None and goes to the model. Every
tool called here is read-only, so nothing needs approval.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Callable

from sidecar import capitals, gods_eye, street_level

# ── clearing away the words around a request ──────────────────────────────

_BEFORE = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo)[,\s]+|rigel[,\s]+|(?:please|now|just)[,\s]+|"
    r"(?:can|could|would|will)\s+you\s+(?:please\s+)?|(?:i\s+want|i'd\s+like)\s+(?:you\s+)?to\s+(?!see\b)|"
    r"you\s+(?=(?:show|put|display|pull|bring)\b)|"
    r"(?:tell|show)\s+me\s+(?=(?:what|which|how|when|where)\b))", re.I)
_AFTER = re.compile(
    r"[,\s]+(?:please|for\s+me|right\s+now|now|currently|at\s+the\s+moment|today|live|recently|lately|"
    r"in\s+the\s+(?:last|past)\s+(?:24\s+hours|day))$", re.I)
_GLOBE = r"(?:the\s+)?(?:god'?s\s+eye(?:\s+view)?(?:\s+globe)?|globe)"
_ON_GLOBE = re.compile(rf"\s+(?:up\s+)?(?:on|in|using|with)\s+{_GLOBE}$", re.I)
_SHOW_VERB = r"(?:show|put|display|plot|pull\s+up|bring\s+up)"
# "I'd like to see the flights ..." asks for the same thing as "show me the flights ...".
_SEE = re.compile(r"^(?:i\s+(?:want|wanna|need)(?:\s+to)?|i'd\s+like\s+to|i\s+would\s+like\s+to|(?:can|could|may)\s+i|let\s+me)\s+see\s+", re.I)
# The globe named first: "on the globe, show me ...", "open the globe and show me ...", "show me on the globe the ...".
_GLOBE_FIRST = re.compile(
    rf"^(?:(?:on|in|using|with)\s+{_GLOBE}[,\s]+|(?:use|open|bring\s+up|pull\s+up|launch|go\s+to)\s+(?:up\s+)?{_GLOBE}[,\s]+(?:to|and|then)\s+)"
    rf"(?={_SHOW_VERB}\b|(?:find|what|which|where|how|zoom|take|go|fly|give|track|follow|turn|switch|put|stop|exit|leave|try|do)\b)", re.I)
_GLOBE_MIDDLE = re.compile(rf"^({_SHOW_VERB}(?:\s+me)?)\s+(?:up\s+)?on\s+{_GLOBE}\s+(?=\S)", re.I)


# What speech-to-text writes for words it hears here (all seen live, 2026-12-25).
_HEARD = (
    (re.compile(r"\bquakes\s?n(?:ier|ear)\b", re.I), "quakes near"),
    (re.compile(r"\bquake's\b", re.I), "quakes"),
    (re.compile(r"\b(flight|plane)'s\b(?=\s+(?:over|above|near|around|in|on|flying)\b)", re.I), r"\1s"),
    # "Tell me, the aircraft and God's Eye View."
    (re.compile(rf"\b(flights?|planes?|aircraft|airplanes?)\s+and\s+(?={_GLOBE}\b)", re.I), r"\1 in "),
    (re.compile(r"^((?:rigel[,\s]+)?(?:tell|show|give)\s+me)[,.]\s+", re.I), r"\1 "),
    (re.compile(r"\b(?:cop|cock|cook)[\s-]?(?:pit|tick|pick)\b", re.I), "cockpit"),
)
# "Show me quakes near Tokyo. Take me to them on the globe."
_THEN_SHOW = re.compile(
    rf"[.,!?]?\s+(?:and\s+|then\s+)*(?:take\s+me\s+to|show\s+me|show|put|display)\s+(?:them|those|these|it|that)\s+(?:up\s+)?(?:on|in)\s+{_GLOBE}[.!?]*$", re.I)


def _clean(text: str) -> tuple[str, bool]:
    """The request without politeness, and whether it asked for the globe."""
    text = " ".join(text.replace("\u2019", "'").split()).strip()
    for heard, meant in _HEARD:
        text = heard.sub(meant, text)
    alone = _THEN_SHOW.sub("", text)
    globe = alone != text and len(alone.split()) > 2
    text = alone if globe else text
    while True:
        shorter = _SEE.sub("show me ", _AFTER.sub("", _BEFORE.sub("", text.rstrip(" .,?!"))))
        without = _GLOBE_MIDDLE.sub(r"\1 ", _GLOBE_FIRST.sub("", _ON_GLOBE.sub("", shorter)))
        globe = globe or without != shorter
        if without == text:
            if globe:   # "put the flights over Atlanta on the globe"
                text = re.sub(rf"^(?:{_SHOW_VERB}\s+(?:me\s+)?|(?:tell|give)\s+me\s+(?=(?:the\s+)?(?:flights?|planes?|aircraft|airplanes?)\b))",
                              "show me ", text, flags=re.I)
            return text, globe
        text = without


# ── places ────────────────────────────────────────────────────────────────

# Words that mean the rest of the sentence isn't just a place name: another
# clause, a time, a pointer to something earlier, or somewhere only Tony knows.
_NOT_IN_A_PLACE = frozenset("""
    a an my your our his her their its this that these those them it me us you we they he she here there
    what which who when where why how if because but or then is are was were do does did has have can could should
    to from for with without about than like as via versus vs between
    yesterday tomorrow tonight last next past ago week weekend month year hour hours minutes day days
    january february march april june july august september october november december
    monday tuesday wednesday thursday friday saturday sunday
    christmas thanksgiving easter holiday holidays summer winter spring autumn
    history general movie movies film book books novel game games war navy army fleet bottle song dream dreams news
    world's website site app code file files page dollars feet
""".split())
_JOINED_NAMES = frozenset((
    "trinidad and tobago", "bosnia and herzegovina", "antigua and barbuda", "turks and caicos", "saint kitts and nevis",
    "st kitts and nevis", "newfoundland and labrador", "tyne and wear", "sao tome and principe"))


_PLACE_WORDS: list[str] = []   # the words taken as a place in the request being answered


def _place(text: str) -> str | None:
    """A place name worth looking up, or None if this isn't one. A capital
    that is only misspelled comes back spelled right."""
    _PLACE_WORDS.append(text)
    place = re.sub(r"^the\s+", "", text.strip(" ,'\""), flags=re.I)
    words = re.findall(r"[^\W\d_]+(?:'s)?", place.lower())
    if not words or len(words) > 6 or not re.match(r"[^\W\d_]", place):
        return None
    if re.search(r"[^\w\s.,'()-]", place):
        return None
    if other := _NOT_IN_A_PLACE.intersection(words):
        return capitals.sounds_like(place) if other <= {"a", "an"} else None   # "a craw ganna"
    if "and" in words and place.lower() not in _JOINED_NAMES:
        return None
    return capitals.sounds_like(place, gods_eye.SURE_SPELLING) or place


# ── "<show me> <things> <near> <place>" ───────────────────────────────────

_SMALL = r"(?:(?:any|all|some|the|an?|recent|current|live|nearby|active|latest|of)\s+)*"
_LEAD = (r"(?:(?:show|give|get|find|list|check|tell)(?:\s+(?:me|us))?(?:\s+about)?\s+|"
         r"(?:what|which)(?:'s|\s+is|\s+are|\s+kinds?\s+of)?\s+|how\s+many\s+|(?:what|how)\s+about\s+|"
         r"(?:are|is)\s+there\s+|(?:do|can)\s+you\s+see\s+|(?:let\s+me|i\s+want\s+to)\s+see\s+)?")
_LEAD_PAST = _LEAD[:-2] + r"|(?:were|was)\s+there\s+|(?:have|has)\s+there\s+been\s+)?"
_BE = r"(?:\s+(?:(?:that|which)\s+)?(?:are|is)(?:\s+there)?)?(?:\s+(?:currently|now|right\s+now))?"
_OVER = r"(?:over|above|near|around|close\s+to|by)"
_NEAR = r"(?:near|around|in|at|by|close\s+to|outside|over)"
_AT_SEA = r"(?:near|around|in|by|close\s+to|outside|off(?:\s+of)?(?:\s+the\s+coast\s+of)?|at)"


def _asks(noun: str, where: str, lead: str = _LEAD, moving: str = "") -> re.Pattern:
    moving = rf"(?:\s+(?:{moving}))?" if moving else ""
    return re.compile(rf"^{lead}{_SMALL}(?:{noun}){_BE}{moving}\s+{where}\s+(?P<place>.+)$", re.I)


_FLYING = r"flying|in\s+the\s+(?:air|sky)|up|overhead|passing|in\s+flight"
_PLANES = r"planes?|airplanes?|aeroplanes?|aircraft|flights?|jets?|air\s+traffic"
_FLIGHTS = (
    _asks(_PLANES, _OVER, moving=_FLYING),
    re.compile(rf"^(?:what(?:'s|\s+is)|is|show\s+me\s+what(?:'s|\s+is)|see\s+what(?:'s|\s+is))\s+"
               rf"(?:(?:anything|currently|everything)\s+)*(?:flying|(?:up\s+)?in\s+the\s+(?:air|sky))\s+{_OVER}\s+(?P<place>.+)$", re.I),
    re.compile(rf"^(?:what|which|show\s+me(?:\s+the)?)\s+(?P<airlines>airlines)(?:\s+are)?(?:\s+currently)?\s+flying\s+{_OVER}\s+(?P<place>.+)$", re.I),
)
_MILITARY_FLIGHTS = _asks(rf"military\s+(?:{_PLANES})", rf"(?:{_OVER}|in)", moving=_FLYING)
_SHIP_TYPES = (("tanker", "tanker"), ("cargo", "cargo"), ("container", "cargo"), ("cruise", "passenger"),
               ("passenger", "passenger"), ("ferr", "passenger"), ("fishing", "fishing"))
_SHIPS = _asks(r"(?P<kind>(?:(?:oil\s+)?tanker|cargo|container|cruise|passenger|fishing)\s+(?:ship|boat|vessel)s?|"
               r"(?:oil\s+)?tankers?|ferr(?:y|ies)|ships?|boats?|vessels?|marine\s+traffic|ship\s+traffic)",
               _AT_SEA, moving=r"sailing|anchored|docked|moored|at\s+sea|out")
_SATELLITE_GROUPS = {"starlink": "starlink", "gps": "gps-ops", "galileo": "galileo", "glonass": "glo-ops",
                     "weather": "weather"}
_SATELLITES = _asks(r"(?:(?P<group>starlink|gps|galileo|glonass|weather)\s+)?satellites?",
                    r"(?:over|above|overhead\s+(?:in|at|near))", moving="passing|flying|visible|orbiting|up")
_ISS = r"(?:the\s+)?(?:iss|(?:international\s+)?space\s+station)"
_ISS_PASS = (
    re.compile(rf"^when(?:'s|\s+is|\s+will|\s+does|\s+can)\s+(?P<see>(?:i|we)\s+see\s+)?(?:the\s+next\s+)?{_ISS}"
               r"(?:\s+next)?(?:\s+(?:be|pass|passes|passing|fly|flies|flying|come|go|goes|going|visible|pass\s+is))*"
               r"\s+(?:over|above|from|near|in)\s+(?P<place>.+)$", re.I),
    re.compile(rf"^(?:show\s+me\s+|what(?:'s|\s+is)\s+)?(?:the\s+)?next\s+{_ISS}\s+pass\s+(?:over|above|for|near|in)\s+(?P<place>.+)$", re.I),
)
_QUAKES = _asks(r"(?:earth)?quakes?(?:\s+(?:picture|activity))?|seismic\s+activity", _NEAR, _LEAD_PAST)

# (pattern, tool, arguments; the place goes in as `area`, or as `location` where marked)
_SEARCHES: tuple[tuple[re.Pattern, str, dict[str, Any], str], ...] = (
    (_asks(r"(?:wild|forest|brush)?\s*fires?", _NEAR, _LEAD_PAST, "burning"), "get_active_fires", {}, "area"),
    (re.compile(rf"^(?:(?:what|how)(?:'s|\s+is)\s+|show\s+me\s+|check\s+)?(?:the\s+)?(?:air\s+quality|aqi)(?:\s+like)?\s+{_NEAR}\s+(?P<place>.+)$", re.I),
     "get_air_quality", {}, "area"),
    (_asks(r"(?:hurricanes?|cyclones?|typhoons?|tropical\s+storms?)", r"(?:near|around|in)"), "get_cyclones", {}, "area"),
    (re.compile(rf"^(?:(?:what|how)(?:'s|\s+is)\s+|show\s+me\s+|check\s+)?(?:the\s+)?(?:road\s+)?traffic(?:\s+like)?\s+(?:in|near|around)\s+(?P<place>.+)$", re.I),
     "get_traffic_flow", {}, "area"),
    (_asks(r"(?:(?:public\s+)?(?:traffic|city|cctv)|public)\s+cam(?:era)?s?", _NEAR), "find_cctv_cameras", {}, "area"),
    (_asks(r"(?:license|number)\s+plate\s+(?:readers?|cameras?)|alprs?", _NEAR), "find_alpr_cameras", {}, "area"),
    (_asks(r"data\s?cent(?:er|re)s?", _NEAR), "find_infrastructure", {"kind": "datacenters"}, "area"),
    (_asks(r"dams?", _NEAR), "find_infrastructure", {"kind": "dams"}, "area"),
    (_asks(r"military\s+(?:bases?|installations?)", _NEAR), "find_military_installations", {}, "area"),
    (_asks(r"(?:undersea|submarine|subsea)\s+(?:internet\s+)?cables?", _AT_SEA, moving="landing|running"),
     "find_submarine_cables", {}, "area"),
    (_asks(r"military\s+activity", _NEAR), "military_awareness", {}, "location"),
    (_asks(r"gps\s+(?:jamming|interference|spoofing)", _NEAR), "get_gnss_integrity", {}, "location"),
    (_asks(r"(?:weather\s+|rain\s+)?radar(?:\s+(?:map|image))?", r"(?:over|for|near|in|around|of)"),
     "get_weather_map", {"map": "radar"}, "area"),
    (_asks(r"lightning(?:\s+(?:map|strikes?))?", r"(?:over|for|near|in|around)"), "get_weather_map", {"map": "lightning"}, "area"),
    (_asks(r"(?:(?:latest|newest|recent)\s+)?satellite\s+(?:images?|imagery|photos?|pictures?)", r"(?:of|over|for)"),
     "get_recent_imagery", {}, "area"),
    (_asks(r"situation(?:al)?\s+(?:brief|briefing|report|overview)", r"(?:for|on|of|in|around|near)"), "situation_brief", {}, "area"),
)
_WORLDWIDE: tuple[tuple[re.Pattern, str], ...] = (
    (re.compile(rf"^(?:(?:show\s+me|list|are\s+there|is\s+there|what|which)\s+)?(?P<q>{_SMALL})"
                r"(?:hurricanes?|cyclones?|typhoons?|tropical\s+(?:storms?|cyclones?))(?P<active>\s+(?:are\s+)?active)?$", re.I), "get_cyclones"),
    (re.compile(r"^(?:(?:show\s+me|list|what\s+are|any|were\s+there\s+any|have\s+there\s+been\s+any)\s+)?(?:the\s+)?(?:recent|latest)\s+"
                r"(?:(?:rocket|space|orbital)\s+)launches$|^what\s+rockets?\s+(?:have\s+|has\s+)?(?:been\s+)?launched$", re.I), "get_recent_launches"),
)

# ── one flight or ship ────────────────────────────────────────────────────

AIRLINES = {
    "DAL": "Delta", "AAL": "American", "UAL": "United", "SWA": "Southwest", "JBU": "JetBlue", "ASA": "Alaska",
    "FFT": "Frontier", "NKS": "Spirit", "BAW": "British Airways", "AFR": "Air France", "DLH": "Lufthansa",
    "UAE": "Emirates", "ACA": "Air Canada", "KLM": "KLM", "QFA": "Qantas", "FDX": "FedEx", "UPS": "UPS",
    "EDV": "Endeavor", "SKW": "SkyWest", "RPA": "Republic", "ENY": "Envoy", "JIA": "PSA"}
_AIRLINE_CODE = {name.lower(): code for code, name in AIRLINES.items()}
_ONE_FLIGHT = re.compile(
    r"^(?P<verb>track|follow|find|locate|show\s+me|where(?:'s|\s+is))\s+(?:(?P<flight>flight)\s+)?"
    rf"(?P<airline>{'|'.join(sorted(_AIRLINE_CODE, key=len, reverse=True))}|[a-z]{{3}})"
    r"(?:\s+air\s?lines?|\s+airways)?\s*(?:flight\s+)?(?P<number>\d{1,4}[a-z]?)$", re.I)
# A callsign as Rigel lists it: CAL5345, BAW27K, or a tail number like N883AE.
_CALLSIGN = re.compile(r"[a-z]{3}\d{1,4}[a-z]{0,2}|n\d{1,5}[a-z]{0,2}", re.I)
# Speech-to-text hears the N of a tail number as a word, and "AM" as a time: "in 728 AM", "in 7:28 a.m.".
_HEARD_TAIL = re.compile(r"(?:(?:in|an|and|end|en|m|n)\s+)?(?P<tail>\d[\d\s:.-]*(?:\s*[a-z]\.?\s?){0,2})", re.I)
_BY_CALLSIGN = re.compile(r"^(?P<verb>track|follow|find|locate|show\s+me|where(?:'s|\s+is))\s+(?P<flight>flight\s+)?(?P<name>[a-z0-9][a-z0-9 .:-]{1,15})$", re.I)
_ONE_SHIP = re.compile(r"^(?:track|find|locate|show\s+me|where(?:'s|\s+is))\s+(?:the\s+)?(?:(?:cargo|cruise|container)\s+)?(?:ship|vessel|tanker)\s+"
                       r"(?:called\s+|named\s+)?(?P<name>[\w][\w .'-]{1,40})$", re.I)
_FOLLOW_ISS = re.compile(rf"^(?:track|follow|show\s+me|where(?:'s|\s+is))\s+{_ISS}$", re.I)

# ── the globe itself ──────────────────────────────────────────────────────

_LAYER_WORDS = {
    "flights": "flights|planes|airplanes|aircraft|air traffic",
    "military": "military flights|military planes|military aircraft",
    "satellites": "satellites",
    "earthquakes": "earthquakes|quakes",
    "ais-live-vessels": "ships|boats|vessels|ship traffic|marine traffic",
    "weather-radar": "radar|weather radar|rain|rain radar",
    "weather-lightning": "lightning",
    "weather-satellite": "clouds|cloud cover|weather satellite",
    "weather-cyclones": "hurricanes|cyclones|typhoons|tropical storms",
    "wind": "wind|winds",
    "traffic": "traffic|road traffic",
    "transit": "transit|public transit|buses",
    "rail": "trains|rail|railways|railroads",
    "bikeshare": "bike share|bikeshare|bike shares",
    "cctv": "cameras|traffic cameras|cctv|cctv cameras",
    "alpr-cameras": "license plate readers|license plate cameras",
    "air-quality": "air quality",
    "local-firms": "fires|active fires|wildfires",
    "fire-perimeters": "fire perimeters|wildfire perimeters",
    "rocket-launches": "launches|rocket launches",
    "telegeography-submarine-cables": "undersea cables|submarine cables|internet cables",
    "local-dams": "dams",
    "local-datacenters": "data centers|datacenters|data centres",
    "military-installations": "military bases|military installations",
    "drone-airspace": "drone airspace|drone zones",
    "gnss-integrity": "gps jamming|gps interference",
    "shipwrecks": "shipwrecks",
    "ski-pistes": "ski slopes|ski runs|ski pistes",
    "radio": "radio stations|radio",
    "wildlife-sightings": "wildlife|wildlife sightings",
    "sea-marks": "sea marks|buoys",
}
_LAYERS = {word: layer for layer, words in _LAYER_WORDS.items() for word in words.split("|")}
_ON = re.compile(r"^(?:(?:turn|switch)\s+on|show(?:\s+me)?|display|add|enable|put)\s+(?P<what>.+)$|^(?:turn|switch)\s+(?P<what2>.+)\s+on$", re.I)
_OFF = re.compile(r"^(?:(?:turn|switch)\s+off|hide|remove|disable|clear|take\s+off)\s+(?P<what>.+)$|^(?:turn|switch)\s+(?P<what2>.+)\s+off$", re.I)

_STYLES = {"night vision": "surveillance", "surveillance": "surveillance", "thermal": "thermal", "infrared": "thermal",
           "flir": "thermal", "heat vision": "thermal", "retro": "retro", "crt": "retro", "noir": "noir",
           "black and white": "noir", "anime": "anime", "cartoon": "anime", "normal": "normal", "regular": "normal"}
_MAPS = {"street map": "osm", "openstreetmap": "osm", "satellite imagery": "esri-imagery", "satellite": "esri-imagery",
         "aerial": "bing-aerial", "photoreal": "photoreal", "3d": "photoreal"}
_LOOK = "|".join(sorted((*_STYLES, *_MAPS), key=len, reverse=True))
_RESTYLE = (
    re.compile(rf"^(?:switch|change|set|turn|put)\s+{_GLOBE}\s+(?:to|into|in|on)\s+(?:the\s+)?(?P<look>{_LOOK})(?:\s+(?:mode|view|style|map))?$", re.I),
    re.compile(rf"^(?:turn\s+on|use|switch\s+to|show(?:\s+me)?)\s+(?:the\s+)?(?P<look>{_LOOK})(?:\s+(?:mode|view|style|map))?$", re.I),   # "... on the globe"
)
_ZOOM = (
    re.compile(rf"^zoom\s+(?:{_GLOBE}\s+)?(?P<way>in|out)$", re.I),
    re.compile(rf"^zoom\s+(?P<way>in|out)\s+{_GLOBE}$", re.I),
    re.compile(rf"^zoom\s+(?:{_GLOBE}\s+)?(?P<way>in|out)\s+(?P<all>as\s+(?:far|close|much)\s+as\s+(?:you|it|we)\s+can(?:\s+(?:go|get|zoom))?|"
               r"as\s+(?:far|close|much)\s+as\s+possible|all\s+the\s+way|completely|fully|(?:to\s+the\s+)?max(?:imum)?)$", re.I),
    re.compile(rf"^zoom\s+(?P<all>all\s+the\s+way)\s+(?P<way>in|out)$", re.I),
)
_RESET = re.compile(rf"^(?:reset|recenter)(?:\s+{_GLOBE})?(?:\s+view)?$", re.I)
_GO = (
    re.compile(rf"^(?:move|point|fly|spin|turn|take|center|centre|focus|zoom|aim)\s+{_GLOBE}\s+(?:in\s+)?(?:to|at|on|over|onto)\s+(?P<place>.+)$", re.I),
    re.compile(r"^(?:take\s+me\s+to|go\s+to|fly(?:\s+me)?\s+(?:to|over)|move\s+to|jump\s+to|zoom\s+(?:in\s+)?(?:to|on)|(?:center|centre|focus)\s+on|"
               r"show(?:\s+me)?|find|where(?:'s|\s+is))\s+(?P<place>.+)$", re.I),   # only with "on the globe"
)
# Named on the globe, but not a place: a map of "weather" would be a guess.
_NOT_PLACES = re.compile(
    r"\b(?:weather|temperature|time|view|map|globe|settings|results?|layers?|everything|something|nothing|anything|"
    r"flights?|planes?|airlines?|aircraft|jets?|ships?|boats?|vessels?|satellites?|earthquakes?|quakes?|fires?|wildfires?|"
    r"cameras?|traffic|storms?|hurricanes?|radar|clouds?|wind|cables?|launch(?:es)?|trains?|buses|cyclones?|typhoons?)\b", re.I)

# ── cockpit and street level ──────────────────────────────────────────────

_COCKPIT = re.compile(r"^(?P<before>(?:[\w']+\s+){0,6})cockpit(?:\s+view)?(?:\s+(?:of|from|in|on|for|inside)\s+(?P<what>.+))?$", re.I)
_THAT_FLIGHT = re.compile(r"^(?:(?:that|this|the|it|its|same)\s*)+(?:(?:same\s+)?(?:plane|airplane|flight|aircraft|jet|one))?$", re.I)
_STREET_NAME = r"street[\s-]*(?:level|view)(?:\s+(?:view|photos?|pictures?|images?|imagery|mode))?"
_STREET = re.compile(rf"^(?P<before>(?:[\w']+\s+){{0,6}}?)(?:google\s+)?{_STREET_NAME}(?:\s+(?:of|in|at|near|for|on|around|over)\s+(?P<place>.+)|\s+(?P<there>there|here))?$", re.I)
_STREET_AT = re.compile(rf"^(?P<before>(?:take\s+me|go|fly|zoom(?:\s+in)?|bring\s+me)\s+to|show(?:\s+me)?)\s+(?P<place>.+?)\s+(?:at|in|on|from|with)\s+(?:the\s+)?{_STREET_NAME}$", re.I)
_STOP_FOLLOWING = re.compile(rf"^(?:stop|quit)\s+(?:following|tracking)(?:\s+(?:it|them|(?:(?:that|this|the)\s+)?(?:{_PLANES}|satellite|ship|{_ISS})|(?:flight\s+)?[a-z]{{2,3}}\s?\d{{1,4}}[a-z]{{0,2}}|that|this))?$", re.I)

LOWEST_ABOVE_GROUND_M = 300
WHOLE_EARTH = {"lat": 20, "lon": 0, "altitude_m": 15_000_000}
MIN_PLACE_ALTITUDE_M = 12_000   # some cities come back as a single point: Tokyo was framed from 500 m (2026-12-24)

# These feeds need a free key in the globe's own .env, and some only say "the tool failed".
_KEY_HINTS = {"vessels_in_area": "Live ships need a free AISStream key in the globe's settings.",
              "find_vessel": "Live ships need a free AISStream key in the globe's settings.",
              "get_traffic_flow": "Live traffic needs a TomTom key in the globe's settings."}
# Ordinary questions that ToolBox may also have a tool for. If the globe can't
# answer one, it goes to the model instead of ending in an error.
_OTHERS_CAN_ANSWER = ("get_air_quality", "get_traffic_flow", "get_weather_map")


# ── "their positions" ─────────────────────────────────────────────────────

# Pointing back at the last results. "Show me those" could mean anything, so
# this counts only when the globe is named or was the subject just before.
_THEM = r"(?:those|these|them|they|that|it|all\s+of\s+(?:them|those))"
_FOUND = r"(?:flights?|planes?|aircraft|airplanes?|airlines?|jets?|ships?|boats?|vessels?|satellites?|quakes?|earthquakes?|fires?|storms?|ones|results?)"
_WHERE = r"(?:positions?|locations?|whereabouts)"
_POINTS_BACK = re.compile(
    rf"^(?:(?:{_SHOW_VERB}\s+(?:me\s+)?|(?:take\s+me|go|fly|zoom(?:\s+in)?)\s+to\s+)(?:{_THEM}(?:\s+{_FOUND})?|(?:their|its|the|those|these)\s+(?:(?:exact|current)\s+)?{_WHERE}"
    rf"(?:\s+of\s+{_THEM}(?:\s+{_FOUND})?)?)|(?:show\s+me\s+)?where\s+{_THEM}(?:\s+{_FOUND})?\s+(?:are|is)|"
    rf"where\s+(?:are|is)\s+{_THEM}(?:\s+{_FOUND})?|what\s+(?:are|is)\s+(?:their|its)\s+{_WHERE})"
    r"(?:\s+(?:up\s+)?on\s+(?:the|a)\s+map)?$", re.I)
# One of the last results: "show me that one", "follow it", "the second flight".
_ONE_THING = r"(?:one|flight|plane|airplane|aircraft|jet|ship|boat|vessel|satellite|quake|earthquake|fire|storm)"
_WHICH_ONE = {"first": 0, "nearest": 0, "closest": 0, "second": 1, "third": 2}
_SHOW_ONE = re.compile(
    rf"^(?:(?P<verb>{_SHOW_VERB}(?:\s+me)?|track|follow|find|(?:take\s+me|go|fly|zoom(?:\s+in)?)\s+to|where(?:'s|\s+is))\s+)?"
    rf"(?:(?:that|this|the)\s+(?:same\s+)?(?P<thing>{_ONE_THING})|(?:that|this|the)\s+(?P<which>{'|'.join(_WHICH_ONE)})(?:\s+{_ONE_THING})?|(?P<it>it|that|this))$", re.I)
_SHOW_ME = re.compile(r"^show(?:\s+me)*$", re.I)   # "show me on the globe"; _clean adds a second "me"
_NO_PLACE = re.compile(rf"^(?:(?:tell|show)\s+me\s+)?(?:what|which|how\s+many)\s+(?:{_PLANES})\s+(?:are|is)\s+"
                       r"(?:currently\s+|now\s+)?(?:flying|up|in\s+(?:the\s+)?(?:air|sky))$", re.I)


# ── answers ───────────────────────────────────────────────────────────────

_UNKNOWN_PLACE = re.compile(r'(?:.*?: )?No place matched "(.+?)"')
_ISO_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?Z")


def _local_times(text: str) -> str:
    """UTC timestamps in the globe's sentences as this Mac's local time."""
    def local(m: re.Match) -> str:
        when = datetime.fromisoformat(m.group().replace("Z", "+00:00")).astimezone()
        clock = when.strftime("%I:%M %p").lstrip("0")
        return clock if when.date() == datetime.now().astimezone().date() else f"{clock} on {when:%B} {when.day}"
    return _ISO_TIME.sub(local, text)


def _say(reply: str, cards: list[dict] | None = None, url: str | None = None, opened: bool = False) -> dict[str, Any]:
    return {"reply": reply, "cards": cards or [], "commands": [gods_eye.open_command(url)] if opened else []}


def _failed(response: dict[str, Any]) -> dict[str, Any]:
    if m := _UNKNOWN_PLACE.match(str(response["error"] or "")):
        # No card, and nothing kept: "those" must not go back to the results for another place.
        gods_eye.remember(response["tool"], {"rows": []}, f"I couldn't find a place called {m.group(1)}.")
        return {**_say(f"I couldn't find a place called {m.group(1)}. Say \"try again\" and the place, "
                       "with its country or state."), "unknown_place": m.group(1)}
    card = gods_eye.to_card(response)
    if card["status"] == "offline":
        return _say(f"God's Eye View is offline. {card['detail']}", [card])
    error = str(response["error"] or "").rstrip(".")
    if "is not reported now" in error:   # a followed plane landed or went out of range
        return _say("It isn't in the live feed right now.", [card])
    hint = _KEY_HINTS.get(response["tool"], "") if "tool failed" in error else ""
    return _say(f"God's Eye View couldn't answer that: {error}. {hint}".strip(), [card])


def _unsure(asked: str, response: dict[str, Any]) -> dict[str, Any]:
    """The globe's place search found somewhere that doesn't fit the name, so its answer isn't given."""
    found = response["unsure_place"]
    gods_eye.remember(response["tool"], {"rows": []}, f"I wasn't sure I had the right place for {asked}.")
    return {**_say(f"I'm not sure I have the right place. For {asked}, the globe found {found}. If that's it, say \"yes\". "
                   "If not, say \"try again\" and the place, with its country or state."), "unsure_place": asked}


def _names(rows: list[dict], count: int = 3) -> str:
    names = [gods_eye.row_label(r) for r in rows[:count]]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _traffic_reply(noun: str, place: str, response: dict[str, Any], airlines: bool = False) -> str:
    data = response["data"] or {}
    rows, total = data.get("rows") or [], data.get("total", len(data.get("rows") or []))
    near = f"within {response['within_miles']} miles of" if response.get("within_miles") else "over" if noun == "aircraft" else "in"
    if not rows:
        return f"I found no {noun} {near} {place} right now."
    text = f"{total} {noun if total != 1 or noun == 'aircraft' else noun[:-1]} {near} {place} right now. Nearest: {_names(rows)}."
    if airlines:
        groups = [g for g in (data.get("breakdown") or {}).get("groups") or [] if g.get("value")]
        listed = ", ".join(f"{AIRLINES.get(g['value'], g['value'])} {g['count']}" for g in groups[:6])
        text += f" By airline: {listed}." if listed else ""
    return text


def _quakes_reply(place: str, response: dict[str, Any]) -> str:
    card = gods_eye.to_card(response)
    note = " The list is truncated." if card["status"] == "truncated" else ""
    strongest = f" Strongest: {card['detail']}." if card.get("detail") else ""
    near = f"within {response['within_miles']} miles of" if response.get("within_miles") else "near"
    return f"Quakes {near} {place}, last 24 hours: {card['headline']}.{strongest}{note}"


def _satellites_reply(kind: str, place: str, response: dict[str, Any]) -> str:
    data = response["data"] or {}
    rows, total = data.get("rows") or [], data.get("total", 0)
    if not rows:
        return f"I found no {kind} satellites above {place} right now."
    return f"{total} {kind} satellite{'s are' if total != 1 else ' is'} above {place} right now. Highest: {_names(rows)}."


def _search(tool: str, arguments: dict[str, Any], globe: bool,
            reply: Callable[[dict[str, Any]], str] | None = None) -> dict[str, Any] | None:
    """Run one lookup, keep it for "show me those", and say what it found."""
    response = gods_eye.call_tool(tool, arguments)
    if not response["ok"] and tool == "get_active_fires" and "key" in str(response["error"]).lower():
        # Satellite fire detections need a NASA key; mapped US wildfires don't.
        tool, response = "get_fire_perimeters", gods_eye.call_tool("get_fire_perimeters", arguments)
    if not response["ok"]:
        if tool in _OTHERS_CAN_ANSWER and not globe and "offline" not in str(response["error"]):
            return None
        return _failed(response)
    if response.get("unsure_place"):
        return _unsure((arguments.get("area") or arguments.get("location"))["place"], response)
    gods_eye.remember(tool, response["data"], response.get("summary") or "")
    text = reply(response) if reply else _local_times((response.get("summary") or "Done.").strip())
    cards = [gods_eye.to_card(response)]
    view = (response["data"] or {}).get("view") if isinstance(response["data"], dict) else None
    if not globe or not view:
        return _say(text, cards)
    shown = gods_eye.call_tool(gods_eye.SHOW_TOOL, {"view": view})
    if not shown["ok"]:
        return _say(f"{text} I couldn't open that on the globe: {shown['error']}", cards)
    return _say(f"{text} It's on the globe.", cards, (shown["data"] or {}).get("url"), opened=True)


def _show(arguments: dict[str, Any], reply: str) -> dict[str, Any]:
    shown = gods_eye.call_tool(gods_eye.SHOW_TOOL, arguments)
    if not shown["ok"]:
        return _failed(shown)
    return _say(reply, url=(shown["data"] or {}).get("url"), opened=True)


def _current(**changes: Any) -> dict[str, Any]:
    """The view Rigel last opened, with changes. It can't see where the globe
    was moved by hand since."""
    view = gods_eye.current_view()
    return {**({"view": view} if view else {"camera": WHOLE_EARTH}), **changes}


def _without_follow(**changes: Any) -> dict[str, Any]:
    """Following a plane or satellite keeps its layer on, so turning layers off
    stops the following too."""
    view = gods_eye.current_view()
    return _current(**({"view": {**view, "follow": None}} if view else {}), **changes)


def _go_to(place: str) -> dict[str, Any]:
    view = gods_eye.current_view()
    # Keep the layers and look; drop what belonged to the old place.
    keep = {"view": {**view, "follow": None, "annotations": [], "street_level": None}} if view else {}
    shown = gods_eye.call_tool(gods_eye.SHOW_TOOL, {**keep, "area": {"place": place}})
    if not shown["ok"]:
        return _failed(shown)
    if shown.get("unsure_place"):
        return _unsure(place, shown)
    camera = ((shown["data"] or {}).get("view") or {}).get("camera") or {}
    if camera.get("altitude_m", MIN_PLACE_ALTITUDE_M) < MIN_PLACE_ALTITUDE_M:
        higher = {**camera, "altitude_m": MIN_PLACE_ALTITUDE_M}
        again = gods_eye.call_tool(gods_eye.SHOW_TOOL, {"view": shown["data"]["view"], "camera": higher})
        shown = again if again["ok"] else shown
    return _say(f"The globe is on {place}.", url=(shown["data"] or {}).get("url"), opened=True)


def _layer_names(what: str) -> list[str] | None:
    """Layer ids for "the flights and ships", or None if any part isn't one."""
    ids = []
    for part in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", what.strip().lower()):
        layer = _LAYERS.get(re.sub(r"^(?:(?:the|all|live)\s+)+", "", part))
        if layer is None:
            return None
        ids.append(layer)
    return ids


def _layers(text: str, globe: bool) -> dict[str, Any] | None:
    """Turning layers on and off. Needs the word "layer" or the globe named, so
    "turn on the radio" is left alone."""
    for on, pattern in ((True, _ON), (False, _OFF)):
        m = pattern.match(text)
        if not m:
            continue
        what = m.group("what") or m.group("what2")
        named = re.sub(r"\s+(?:data\s+)?layers?$", "", what, flags=re.I)
        if globe:   # "the flights in the air"
            named = re.sub(r"\s+(?:(?:that|which)\s+are\s+)?(?:(?:currently|now)\s+)?(?:in\s+the\s+(?:air|sky)|flying)$", "", named, flags=re.I)
        if named == what and not globe:
            return None
        showing = list((gods_eye.current_view() or {}).get("layers") or [])
        if not on and re.fullmatch(r"(?:(?:all|the|of|every|data)\s*)+(?:layers?)?", what, re.I):
            return _show(_without_follow(layers=[]), "All the layers are off.")
        ids = _layer_names(named)
        if ids is None:
            return None
        said = re.sub(r"^the\s+", "", named, flags=re.I)
        if on:
            return _show(_current(layers=list(dict.fromkeys(showing + ids))), f"Showing {said} on the globe.")
        if not set(ids) & set(showing):
            return _say(f"I haven't turned on {said}, so I can't turn it off from here. Use the globe's own layer list.")
        return _show(_without_follow(layers=[x for x in showing if x not in ids]), f"Turned off {said} on the globe.")
    return None


def _ground_m(lat: float, lon: float) -> float:
    """Height of the ground, so zooming in over Denver doesn't end up below it."""
    response = gods_eye.call_tool("get_terrain_height", {"points": [{"lat": lat, "lon": lon}]})
    rows = (response["data"] or {}).get("rows") or [] if isinstance(response["data"], dict) else []
    height = rows[0].get("ellipsoid_m", rows[0].get("elevation_m")) if rows and isinstance(rows[0], dict) else None
    return max(0.0, float(height)) if isinstance(height, (int, float)) else 0.0


def _zoom(way: str, all_the_way: bool) -> dict[str, Any]:
    view = gods_eye.current_view()
    if not view:
        return _say("Tell me where to look first, like \"take me to Tokyo on the globe\".")
    if view.get("follow"):
        return _say("The globe is following something, so it sets its own distance. Say \"stop following\" first.")
    if way == "out" and all_the_way:
        return _show({"view": _without_photo(view), "camera": WHOLE_EARTH}, "Zoomed all the way out.")
    camera = view["camera"]
    altitude = min(camera["altitude_m"] * (0.4 if way == "in" else 2.5), 15_000_000)
    if way == "in":
        lowest = _ground_m(camera["lat"], camera["lon"]) + LOWEST_ABOVE_GROUND_M
        if camera["altitude_m"] <= lowest * 1.01:
            return _say("That's as close as I go from above. Say \"take me to street level\" for photos from the ground.")
        altitude = lowest if all_the_way else max(altitude, lowest)
    return _show({"view": _without_photo(view), "camera": {**camera, "altitude_m": round(altitude)}},
                 "Zoomed all the way in." if all_the_way else f"Zoomed {way}.")


def _without_photo(view: dict[str, Any]) -> dict[str, Any]:
    return {**view, "street_level": None, "layers": [x for x in view.get("layers") or [] if x != "street-level"]}


def _leaving(before: str) -> bool:
    return re.search(r"\b(?:exit|leave|close|hide|stop|quit|out\s+of|turn\s+off)\b", before, re.I) is not None


def _asking(before: str) -> bool:
    """"What is a cockpit view", "I live at street level" and "don't ..." aren't requests for one."""
    return re.search(r"\b(?:what|how|why|when|who|is|are|does|did|do|don't|not|never|about|i|we|my|was|were)\b", before, re.I) is not None


def _flight_in_hand() -> tuple[dict[str, Any], str] | list[str] | None:
    """What "that plane" means: ``(follow, name)``, or several names to choose from."""
    last = gods_eye.last()
    rows = (last or {}).get("rows") or []
    flights = [r for r in rows if r.get("callsign") and r.get("id")]
    if len(flights) == 1:
        return {"kind": "aircraft", "id": flights[0]["id"]}, gods_eye.row_label(flights[0])
    follow = (gods_eye.current_view() or {}).get("follow")
    if follow and "aircraft" in follow["kind"]:
        name = next((gods_eye.row_label(r) for r in flights if r["id"] == follow["id"]), "that flight")
        return {"kind": follow["kind"], "id": follow["id"]}, name
    return [gods_eye.row_label(r) for r in flights[:3]] or None


def _cockpit(before: str, what: str | None) -> dict[str, Any] | None:
    if _asking(before):
        return None
    if _leaving(before):
        view = gods_eye.current_view() or {}
        follow = view.get("follow") or {}
        if not follow.get("cockpit"):
            return _say("The globe isn't in a cockpit view.")
        return _show({"view": {**view, "follow": {"kind": follow["kind"], "id": follow["id"]}}},
                     "Out of the cockpit. I'm still following the flight.")
    if what and not _THAT_FLIGHT.match(what):
        flight = "track flight " + re.sub(r"^(?:the\s+)?(?:flight\s+)?", "", what, flags=re.I)
        named = _callsign(flight) or _misheard_flight(flight)
        if not isinstance(named, tuple):
            return named
        found = _one_flight("find", named[1], False)
        if "is in the air" not in found["reply"]:
            return found
    flight = _flight_in_hand()
    if not isinstance(flight, tuple):
        example = f"\"cockpit view of {flight[0]}\"" if flight else "\"cockpit view of DAL1480\""
        return _say(f"Which flight? Say something like {example}.")
    follow, name = flight
    return _show({"follow": {**follow, "cockpit": True},
                  "layers": ["military" if follow["kind"] == "military_aircraft" else "flights"]},
                 f"Taking you to the cockpit of {name}.")


def _street(before: str, place: str | None) -> dict[str, Any] | None:
    """Open the nearest street-level photo to a place, or to where the globe is."""
    if _asking(before):
        return None
    if _leaving(before):
        view = gods_eye.current_view()
        if not view or not view.get("street_level"):
            return _say("The globe isn't showing a street-level photo.")
        return _show({"view": _without_photo(view)}, "Back to the view from above.")
    if place and not re.match(r"^(?:there|here|it|that|this|that\s+place|this\s+place|(?:the\s+)?globe)$", place, re.I):
        name = place if re.match(r"^\d{1,5}\s+[\w .,'-]+$", place) else _place(place)
        if not name:
            return None
        framed = gods_eye.call_tool(gods_eye.SHOW_TOOL, {"area": {"place": name}})
        if not framed["ok"]:
            return _failed(framed)
        if framed.get("unsure_place"):
            return _unsure(name, framed)
    else:
        name = "there"
        view = gods_eye.current_view()
        if not view or view["camera"]["altitude_m"] > 1_000_000:
            return _say("Where should I go? Try \"take me to street level in Atlanta\".")
    view = gods_eye.current_view() or {}
    at = view["camera"]
    try:
        photo = street_level.nearest_photo(at["lat"], at["lon"])
    except street_level.Unreachable:
        return _say("I couldn't reach the street-level photo services just now, so I don't know if there are photos "
                    f"{'there' if name == 'there' else f'in {name}'}. Try again in a moment.")
    if photo is None:
        near = "of where the globe is looking" if name == "there" else f"of the center of {name}"
        return _say(f"I found no free street-level photos within about half a mile {near}. "
                    "A street address or landmark may work better.")
    feet = photo["metres"] * 3.28084
    far = f"about {round(feet, -1):.0f} feet away" if feet < 1000 else f"about {feet / 5280:.1f} miles away"
    return _show({"camera": {"lat": photo["lat"], "lon": photo["lon"], "altitude_m": 500 + round(_ground_m(photo["lat"], photo["lon"]))},
                  "street_level": {k: photo[k] for k in ("provider", "lat", "lon")}},
                 f"Opening the nearest street-level photo{'' if name == 'there' else f' to the center of {name}'}, "
                 f"{far}, from {street_level.SOURCES[photo['provider']]}.")


def _globe_controls(text: str, globe: bool) -> dict[str, Any] | None:
    names_globe = globe or gods_eye.in_conversation() or re.search(rf"\b{_GLOBE}\b", text, re.I) is not None
    if names_globe:
        for pattern in _ZOOM:
            if m := pattern.match(text):
                return _zoom(m.group("way").lower(), m.groupdict().get("all") is not None)
        if _RESET.match(text):
            return _show({"camera": WHOLE_EARTH}, "The globe is back to the whole Earth.")
        for pattern in _RESTYLE:
            if m := pattern.match(text):
                look = m.group("look").lower()
                change = {"style": _STYLES[look]} if look in _STYLES else {"map": _MAPS[look]}
                return _show(_current(**change), f"The globe is on {look} now.")
    answer = _layers(text, globe)
    if answer:
        return answer
    for pattern, needs_globe in zip(_GO, (False, True)):
        m = pattern.match(text)
        if m and (globe or not needs_globe) and not _NOT_PLACES.search(m.group("place")):
            place = _place(m.group("place"))
            return _go_to(place) if place else None
    return None


def _callsign(text: str) -> tuple[str, str] | None:
    """``(verb, callsign)`` when one flight is asked for, or None."""
    if m := _BY_CALLSIGN.match(text):
        verb, name = m.group("verb").lower(), re.sub(r"[ .:-]", "", m.group("name")).upper()
        rows = (gods_eye.last() or {}).get("rows") or []
        listed = name in {str(r.get("callsign") or "").strip().upper() for r in rows} - {""}
        # "find abc123" could be anything, unless Rigel just listed it.
        if listed or (_CALLSIGN.fullmatch(m.group("name")) and (m.group("flight") or verb in ("track", "follow"))):
            return verb, name
    m = _ONE_FLIGHT.match(text)
    if not m:
        return None
    spoken = m.group("airline").lower()
    code = _AIRLINE_CODE.get(spoken) or spoken.upper()
    if not m.group("flight") and code not in AIRLINES:
        return None
    return m.group("verb").lower(), f"{code}{m.group('number').upper()}"


def points_at_one(text: str) -> bool:
    """Whether this asks for one of the last results, not all of them."""
    m = _SHOW_ONE.match(_clean(text)[0])
    return bool(m and not m.group("it") and (m.group("thing") or "").lower() != "aircraft")


def _one_of_them(text: str) -> dict[str, Any] | None:
    """"Show me that one": the one result there is, or the one named by its
    place in the list. Otherwise Rigel asks. None when it isn't about one."""
    m = _SHOW_ONE.match(text)
    if not m or not (m.group("verb") or _ASKED_WHICH):
        return None
    following = (m.group("verb") or "track").lower() in ("track", "follow")
    if m.group("it") and not following:
        return None   # "show me that" can mean all of them
    result = gods_eye.last()
    if result is None:
        return _say(gods_eye.show_last()["text"]) if gods_eye.last_is_empty() else None
    rows = result["rows"]
    if len(rows) > 1 and (m.group("thing") or "").lower() == "aircraft" and not following:
        return None   # "that aircraft" can be many
    at = _WHICH_ONE[m.group("which").lower()] if m.group("which") else 0 if len(rows) == 1 else len(rows)
    if at >= len(rows):
        return {**_say(f"Which one? The first ones are {_names(rows)}. Say a name, or \"the first one\"."), "asked_which": True}
    row = rows[at]
    name = str(row.get("callsign") or "").strip().upper()
    if name and not row.get("mmsi"):
        return _one_flight("follow", name, True)
    if len(rows) == 1:
        shown = gods_eye.show_last()
        return _say(shown["text"], [shown["card"]] if shown["card"] else [], shown["url"], opened=shown["ok"])
    if not gods_eye.has_position(row):
        return _say(f"I don't have a position for {gods_eye.row_label(row)}, so I can't show it on its own.")
    layers = (result["view"] or {}).get("layers") or []
    return _show({**gods_eye.view_for({"rows": [row], "view": None}), "layers": layers},
                 f"The globe is on {gods_eye.row_label(row)}.")


def _flight_picked(text: str) -> tuple[str, str] | None:
    """A bare "DAL60" or "Delta 60" in reply to "Which one?"."""
    if not _ASKED_WHICH:
        return None
    named = _callsign(f"track {text}") or _misheard_flight(f"track flight {text}")
    rows = (gods_eye.last() or {}).get("rows") or []
    listed = {str(r.get("callsign") or "").strip().upper() for r in rows}
    return ("track", named[1]) if isinstance(named, tuple) and named[1] in listed else None


def _misheard_flight(text: str) -> tuple[str, str] | dict[str, Any] | None:
    """A tail number that came through as "in 728 AM". It counts only as the one
    flight in the last results that ends that way; otherwise Rigel asks."""
    m = _BY_CALLSIGN.match(text)
    heard = _HEARD_TAIL.fullmatch(m.group("name")) if m else None
    if not heard:
        return None
    tail = re.sub(r"[^a-z0-9]", "", heard.group("tail"), flags=re.I).upper()
    # "track 5" or "find in 10" on its own could be about anything.
    if len(tail) < 3 or not (m.group("flight") or (m.group("verb").lower() in ("track", "follow") and tail[-1].isalpha())):
        return None
    rows = (gods_eye.last() or {}).get("rows") or []
    listed = dict.fromkeys(str(r.get("callsign") or "").strip().upper() for r in rows)
    matches = [name for name in listed if re.fullmatch(rf"[A-Z]*{tail}", name)]
    if len(matches) == 1:
        return m.group("verb").lower(), matches[0]
    said = m.group("name").strip()
    if matches:
        return {**_say(f"Which flight? \"{said}\" could be {' or '.join(matches[:3])}."), "asked_which": True}
    return _say(f"Which flight? I heard \"{said}\", and none of the flights I last listed end that way.")


def _one_flight(verb: str, callsign: str, globe: bool) -> dict[str, Any]:
    response = gods_eye.call_tool("find_aircraft", {"callsign": callsign})
    if not response["ok"]:
        return _failed(response)
    rows = (response["data"] or {}).get("rows") or []
    row = next((r for r in rows if str(r.get("callsign") or "").strip().upper() == callsign), None)
    if row is None:
        return _say(f"{callsign} isn't in the live flight feed right now.")
    gods_eye.remember("find_aircraft", {**response["data"], "rows": [row], "total": 1, "returned": 1},
                      response.get("summary") or "")
    card = gods_eye.to_card({**response, "data": {**response["data"], "rows": [row], "total": 1, "returned": 1}})
    follow = globe or verb in ("track", "follow")
    if not follow:
        return _say(f"{callsign} is in the air." if not row.get("on_ground") else f"{callsign} is on the ground.", [card])
    shown = _show({"follow": {"kind": "aircraft", "id": row["id"]}, "layers": ["flights"]},
                  f"Following {callsign} on the globe.")
    return {**shown, "cards": [card, *shown["cards"]]}


_TRY_AGAIN = re.compile(r"^(?:(?:no|sorry|okay|ok)[,.\s]+)?(?:try|do)(?:\s+(?:it|that))?\s+again"
                        r"(?:[,.:\s]+(?:(?:with|for|in|over|near|at|using)\s+)?(?P<place>.+))?$", re.I)


_YES = re.compile(r"^(?:yes|yeah|yep|yup|correct|right|sure)(?:[,\s]+(?:it\s+is|that's\s+(?:it|right|correct|the\s+one)))?$|"
                  r"^that's\s+(?:it|right|correct|the\s+one)$", re.I)
_NO = re.compile(r"^(?:no|nope|nah)(?:[,\s]+(?:it\s+isn't|it's\s+not|that's\s+(?:not\s+(?:it|right|the\s+one)|wrong)))?$|"
                 r"^that's\s+(?:not\s+(?:it|right|the\s+one)|wrong)$", re.I)
_UNSURE: str | None = None    # the place Rigel just asked about
_ASKED_WHICH = False          # Rigel just asked which of the results was meant
_ANSWERED = False             # the turn before this one was answered here
# "What about Paris?" repeats the last request there; so does "and Paris?".
_WHAT_ABOUT = re.compile(r"^(?:(?:and\s+|so\s+|okay\s+|ok\s+)?(?:what|how)\s+about|(?P<bare>and|now))\s+(?:(?:in|over|near|around|at|for)\s+)?(?P<place>.+)$", re.I)


def new_subject() -> None:
    """A globe request answered elsewhere leaves nothing to say yes to."""
    global _UNSURE, _ASKED_WHICH, _ANSWERED
    _UNSURE, _ASKED_WHICH, _ANSWERED = None, False, True


def is_yes(text: str) -> bool:
    return _YES.match(_clean(text)[0]) is not None


NOTHING_ASKED = "I haven't asked you a yes or no question just now. What would you like to see?"


def answer(text: str) -> dict[str, Any] | None:
    """``{reply, cards, commands}`` for a globe request, or None for anything else."""
    global _UNSURE, _ASKED_WHICH, _ANSWERED
    try:
        result = _answer_turn(text)
    except Exception:
        _UNSURE, _ASKED_WHICH, _ANSWERED = None, False, False
        raise
    _UNSURE = result.pop("unsure_place", None) if result else None
    _ASKED_WHICH = bool(result and result.pop("asked_which", False))
    _ANSWERED = result is not None
    return result


def _answer_turn(text: str) -> dict[str, Any] | None:
    text, globe = _clean(text)
    guess = False
    if _YES.match(text) and gods_eye.in_conversation():
        if not _UNSURE or not gods_eye.last_request():
            return _say(NOTHING_ASKED) if _ANSWERED else None
        gods_eye.accept_place(_UNSURE)
        text, _, globe = gods_eye.last_request()
    elif _UNSURE and _NO.match(text) and gods_eye.in_conversation():
        return _say("Okay. Say \"try again\" and the place, with its country or state.")
    elif (m := _WHAT_ABOUT.match(text)) and gods_eye.in_conversation() and gods_eye.last_request():
        words = m.group("place")
        place = None if re.search(r"\d", words) or _NOT_PLACES.search(words) else _place(words)
        if place and (words[0].isupper() or not m.group("bare")):
            text, old, was_globe = gods_eye.last_request()
            text, globe = _swap(text, old, place), globe or was_globe
            guess = not words[0].isupper()
    if m := _TRY_AGAIN.match(text):
        before = gods_eye.last_request()
        if not before or not (globe or gods_eye.in_conversation()):
            return None
        text, old, was_globe = before
        globe = globe or was_globe
        if m.group("place"):
            place = _place(m.group("place"))
            if not place:
                return None
            text = _swap(text, old, place)
    result, place = _answer_for_place(text, globe)
    unknown = result and result.pop("unknown_place", None)
    if unknown and (meant := capitals.sounds_like(unknown)):
        text = _swap(text, place, meant)
        result, place = _answer_for_place(text, globe)
        if result:
            result.pop("unknown_place", None)
    if guess and result and (unknown or "unsure_place" in result):
        return None   # "how about lunch"
    if place and result:
        gods_eye.remember_request(text, place, globe)
    return result


def _swap(text: str, old: str, new: str) -> str:
    before, _, after = text.rpartition(old)
    return f"{before}{new}{after}"


def _answer_for_place(text: str, globe: bool) -> tuple[dict[str, Any] | None, str | None]:
    """The answer, and the words in ``text`` it took as a place."""
    _PLACE_WORDS.clear()
    result = _answer(text, globe)
    return result, _PLACE_WORDS[-1] if _PLACE_WORDS else None


def _answer(text: str, globe: bool) -> dict[str, Any] | None:
    if globe or gods_eye.in_conversation():
        if one := _one_of_them(text):
            return one
        if picked := _flight_picked(text):
            return _one_flight(*picked, True)
    if (_POINTS_BACK.match(text) and (globe or gods_eye.in_conversation())) or (globe and _SHOW_ME.match(text)):
        shown = gods_eye.show_last()
        return _say(shown["text"], [shown["card"]] if shown["card"] else [], shown["url"], opened=shown["ok"])
    if m := _COCKPIT.match(text):
        if cockpit := _cockpit(m.group("before"), m.group("what")):
            return cockpit
    if m := _STREET_AT.match(text) or _STREET.match(text):
        if street := _street(m.group("before"), m.group("place")):
            return street
    if _STOP_FOLLOWING.match(text) and (globe or gods_eye.in_conversation()):
        if not (gods_eye.current_view() or {}).get("follow"):
            return _say("The globe isn't following anything.")
        return _show(_without_follow(), "I've stopped following it.")
    if _NO_PLACE.match(text) and not globe:
        return _say("Where should I look? Try \"what's flying over Atlanta\".")
    if _FOLLOW_ISS.match(text) and (globe or re.match(r"track|follow", text, re.I)):
        return _show({"camera": WHOLE_EARTH, "layers": ["satellites"], "follow": {"kind": "satellite", "id": "25544"}},
                     "Following the space station on the globe.")
    if flight := _callsign(text) or _misheard_flight(text):
        return _one_flight(*flight, globe) if isinstance(flight, tuple) else flight
    if m := _ONE_SHIP.match(text):
        return _search("find_vessel", {"name": m.group("name").strip()}, globe)

    for pattern in (*_FLIGHTS, _MILITARY_FLIGHTS):
        if m := pattern.match(text):
            place = _place(m.group("place"))
            if not place:
                return None
            arguments: dict[str, Any] = {"area": {"place": place}, "group_by": "airline", "limit": 50}
            if pattern is _MILITARY_FLIGHTS:
                arguments = {"area": {"place": place}, "military": True, "limit": 50}
            return _search("aircraft_in_area", arguments, globe, lambda r: _traffic_reply(
                "aircraft" if pattern is not _MILITARY_FLIGHTS else "military aircraft", place, r,
                airlines="airlines" in m.groupdict()))
    if m := _SHIPS.match(text):
        place = _place(m.group("place"))
        if not place:
            return None
        kind = next((value for word, value in _SHIP_TYPES if word in m.group("kind").lower()), None)
        noun = f"{kind} ships" if kind else "ships"
        return _search("vessels_in_area", {"area": {"place": place}, "limit": 50, **({"type": kind} if kind else {})},
                       globe, lambda r: _traffic_reply(noun, place, r))
    if m := _SATELLITES.match(text):
        place = _place(m.group("place"))
        if not place:
            return None
        named = (m.group("group") or "").lower()
        kind = {"gps": "GPS", "weather": "weather", "": "bright"}.get(named, named.capitalize())
        return _search("satellites_overhead", {"location": {"place": place}, "group": _SATELLITE_GROUPS.get(named, "visual")},
                       globe, lambda r: _satellites_reply(kind, place, r))
    for pattern in _ISS_PASS:
        if m := pattern.match(text):
            place = _place(m.group("place"))
            seen = {"visible_only": True, "hours": 72} if m.groupdict().get("see") else {}
            return _search("next_satellite_pass", {"location": {"place": place}, **seen}, globe,
                           lambda r: _local_times((r.get("summary") or "").split(". ")[0].rstrip(".") + ".")) if place else None
    if m := _QUAKES.match(text):
        place = _place(m.group("place"))
        return _search("get_earthquakes", {"area": {"place": place}, "limit": 25}, globe,
                       lambda r: _quakes_reply(place, r)) if place else None
    for pattern, tool, arguments, where in _SEARCHES:
        if m := pattern.match(text):
            place = _place(m.group("place"))
            return _search(tool, {where: {"place": place}, **arguments}, globe) if place else None
    for pattern, tool in _WORLDWIDE:
        if m := pattern.match(text):
            groups = m.groupdict()
            if "q" in groups and not (groups["active"] or re.search(r"\b(?:any|active|current|live)\b", groups["q"], re.I)):
                return None   # "typhoons" alone could be a question about them
            return _search(tool, {}, globe)
    return _globe_controls(text, globe)

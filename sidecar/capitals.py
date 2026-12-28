"""Capital cities by how they sound, for place names speech-to-text got wrong.

Whisper writes "Accra, Ghana" as "a craw ganna" (seen live, 2026-12-25). The
globe can't look that up, but the consonants are the same. Only capitals are
listed: they are what gets asked for by city and country, and a longer list
would start matching things nobody said.
"""
from __future__ import annotations

import difflib
import re
import unicodedata

_CAPITALS = """
Kabul, Afghanistan|Tirana, Albania|Algiers, Algeria|Luanda, Angola|Buenos Aires, Argentina|Yerevan, Armenia
Canberra, Australia|Vienna, Austria|Baku, Azerbaijan|Nassau, Bahamas|Manama, Bahrain|Dhaka, Bangladesh
Bridgetown, Barbados|Minsk, Belarus|Brussels, Belgium|Belmopan, Belize|Porto-Novo, Benin|Thimphu, Bhutan
La Paz, Bolivia|Sarajevo, Bosnia and Herzegovina|Gaborone, Botswana|Brasilia, Brazil|Sofia, Bulgaria
Ouagadougou, Burkina Faso|Gitega, Burundi|Phnom Penh, Cambodia|Yaounde, Cameroon|Ottawa, Canada|Praia, Cape Verde
Bangui, Central African Republic|N'Djamena, Chad|Santiago, Chile|Beijing, China|Bogota, Colombia|Moroni, Comoros
Kinshasa, Democratic Republic of the Congo|Brazzaville, Republic of the Congo|San Jose, Costa Rica|Zagreb, Croatia
Havana, Cuba|Nicosia, Cyprus|Prague, Czech Republic|Copenhagen, Denmark|Djibouti, Djibouti
Santo Domingo, Dominican Republic|Quito, Ecuador|Cairo, Egypt|San Salvador, El Salvador|Malabo, Equatorial Guinea
Asmara, Eritrea|Tallinn, Estonia|Mbabane, Eswatini|Addis Ababa, Ethiopia|Suva, Fiji|Helsinki, Finland|Paris, France
Libreville, Gabon|Banjul, Gambia|Tbilisi, Georgia|Berlin, Germany|Accra, Ghana|Athens, Greece
Guatemala City, Guatemala|Conakry, Guinea|Bissau, Guinea-Bissau|Georgetown, Guyana|Port-au-Prince, Haiti
Tegucigalpa, Honduras|Budapest, Hungary|Reykjavik, Iceland|New Delhi, India|Jakarta, Indonesia|Tehran, Iran
Baghdad, Iraq|Dublin, Ireland|Jerusalem, Israel|Rome, Italy|Yamoussoukro, Ivory Coast|Kingston, Jamaica|Tokyo, Japan
Amman, Jordan|Astana, Kazakhstan|Nairobi, Kenya|Pristina, Kosovo|Kuwait City, Kuwait|Bishkek, Kyrgyzstan
Vientiane, Laos|Riga, Latvia|Beirut, Lebanon|Maseru, Lesotho|Monrovia, Liberia|Tripoli, Libya|Vilnius, Lithuania
Luxembourg City, Luxembourg|Antananarivo, Madagascar|Lilongwe, Malawi|Kuala Lumpur, Malaysia|Male, Maldives
Bamako, Mali|Valletta, Malta|Nouakchott, Mauritania|Port Louis, Mauritius|Mexico City, Mexico|Chisinau, Moldova
Ulaanbaatar, Mongolia|Podgorica, Montenegro|Rabat, Morocco|Maputo, Mozambique|Naypyidaw, Myanmar|Windhoek, Namibia
Kathmandu, Nepal|Amsterdam, Netherlands|Wellington, New Zealand|Managua, Nicaragua|Niamey, Niger|Abuja, Nigeria
Pyongyang, North Korea|Skopje, North Macedonia|Oslo, Norway|Muscat, Oman|Islamabad, Pakistan|Panama City, Panama
Port Moresby, Papua New Guinea|Asuncion, Paraguay|Lima, Peru|Manila, Philippines|Warsaw, Poland|Lisbon, Portugal
Doha, Qatar|Bucharest, Romania|Moscow, Russia|Kigali, Rwanda|Riyadh, Saudi Arabia|Dakar, Senegal|Belgrade, Serbia
Freetown, Sierra Leone|Singapore, Singapore|Bratislava, Slovakia|Ljubljana, Slovenia|Mogadishu, Somalia
Pretoria, South Africa|Seoul, South Korea|Juba, South Sudan|Madrid, Spain|Colombo, Sri Lanka|Khartoum, Sudan
Paramaribo, Suriname|Stockholm, Sweden|Bern, Switzerland|Damascus, Syria|Taipei, Taiwan|Dushanbe, Tajikistan
Dodoma, Tanzania|Bangkok, Thailand|Dili, Timor-Leste|Lome, Togo|Port of Spain, Trinidad and Tobago|Tunis, Tunisia
Ankara, Turkey|Ashgabat, Turkmenistan|Kampala, Uganda|Kyiv, Ukraine|Abu Dhabi, United Arab Emirates
London, United Kingdom|Montevideo, Uruguay|Tashkent, Uzbekistan|Caracas, Venezuela|Hanoi, Vietnam|Sanaa, Yemen
Lusaka, Zambia|Harare, Zimbabwe
"""
_SAME_SOUND = (("th", "0"), ("ph", "f"), ("gh", "g"), ("tch", "ch"), ("dj", "j"), ("ck", "k"), ("qu", "kw"), ("x", "ks"), ("z", "s"))


def _consonants(name: str) -> str:
    """"Accra, Ghana" and "a craw ganna" are both "krgn"."""
    plain = unicodedata.normalize("NFKD", name.lower())
    plain = re.sub(r"[^a-z]", "", plain)
    for written, sound in _SAME_SOUND:
        plain = plain.replace(written, sound)
    plain = re.sub(r"c(?=[eiy])", "s", plain).replace("c", "k").replace("q", "k")
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouyhw]", "", plain))


def _index() -> dict[str, str]:
    index: dict[str, str] = {}
    for place in re.split(r"[|\n]", _CAPITALS.strip()):
        key = _consonants(place)
        # Two capitals that sound alike would be a guess.
        index[key] = "" if key in index else place
    return index


_BY_SOUND = _index()


_KNOWN = {part.lower() for place in _BY_SOUND.values() for part in (place, *place.split(", "))}


def known(name: str) -> bool:
    """Whether this is a capital or a country, spelled as it is in English."""
    return name.strip().lower() in _KNOWN


def sounds_like(name: str, alike: float = 0.6) -> str | None:
    """The one capital, with its country, that ``name`` sounds like. ``alike``
    is how much of the spelling must agree as well, from 0 to 1."""
    key = _consonants(name)
    place = _BY_SOUND.get(key) if len(key) >= 4 else None
    if not place:
        return None
    # Consonants alone would make "two weekend" into Ottawa, Canada.
    letters = [re.sub(r"[^a-z]", "", n.lower()) for n in (name, place)]
    return place if difflib.SequenceMatcher(None, *letters).ratio() >= alike else None

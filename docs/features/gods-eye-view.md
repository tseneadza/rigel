# God's Eye View requests

Rigel recognizes common globe requests in code (`sidecar/globe_intents.py`) and calls the globe directly, so they work
without a language model. Anything else goes to the model, which can use every tool the globe offers.

## Recognized without the model

Polite wrapping ("Rigel, can you... please"), "right now" and similar are ignored. Add "on the globe" to a lookup to open the
result there, or say "show me those on the globe" afterwards.

| Ask about | For example |
|---|---|
| Flights | "what's flying over Atlanta", "which airlines are flying over Denver", "any military aircraft near Taiwan" |
| One flight | "where is Delta 1480", "track CAL5345" (any callsign Rigel lists; opens the globe and follows it) |
| Ships | "what ships are near Rotterdam", "oil tankers off the coast of Texas", "find the ship Ever Given" |
| Satellites | "what satellites are above Atlanta", "Starlink satellites over Denver", "when is the next ISS pass over Tulsa", "follow the ISS" |
| Hazards | "quakes near Tokyo", "wildfires in California", "are there any hurricanes right now", "air quality in Delhi" |
| Weather maps | "show me the radar over Georgia", "lightning near Miami" |
| Places | "dams in Tennessee", "data centers near Ashburn", "military bases near San Diego", "undersea cables near Marseille" |
| Cameras and traffic | "traffic cameras in Austin", "license plate readers near Decatur", "how's the traffic in Atlanta" |
| Overviews | "situation brief for Seattle", "military activity around Taiwan", "GPS jamming near Kaliningrad" |
| Space and imagery | "recent rocket launches", "latest satellite image of Dubai" |
| Moving the globe | "take me to Tokyo on the globe", "move the globe to Paris", "zoom the globe in", "reset the globe" |
| Layers | "turn on the flights layer", "show ships on the globe", "turn off all the layers on the globe" |
| Look | "switch the globe to night vision" (or thermal, retro, noir, anime, normal, street map, satellite) |

## Still needs the model

- Tools: `get_aircraft_info`, `get_aircraft_track`, `get_vessel_track`, `get_cctv_snapshot`, `satellite_passes`,
  `get_terrain_height`, `get_map_features`, `get_bhote_koshi_flood`. `get_fire_perimeters` is only used in code when active
  fires can't be read.
- Finer choices on the other tools: altitude limits, magnitude limits, grouping by country or type, coordinates.
- Drawing pins, arrows or routes, cockpit view, street-level photos, and camera heading or tilt.
- Questions with two parts, a time other than now, or "near me".

## The window

Rigel opens the globe's bare view (`?embed=1`): only the globe, with no panels, HUD or voice controls. Press V in the window for the
controls, and V again to hide them.

## Follow-ups

Right after a globe request, "show me their positions", "where are they" or "put them on the map" shows the last results on the globe.
After another subject, name the globe: "show me those on the globe". Requests that are only about the globe never use ToolBox.

## How far "near" reaches

A place name means its own boundary to the globe, so Rigel searches at least this far around it, and says so: quakes 190 miles,
storms 620 miles, aircraft, ships and fires 50 miles. Bigger places, such as a state or country, are searched as they are.

## Limits

- Layer, zoom and look commands start from the view Rigel last opened. If the globe was moved by hand, they jump back there.
- Ships, active fires, air quality and traffic need free keys (AISStream, NASA FIRMS, OpenAQ, TomTom) in the globe's own `.env`.
  On 2026-12-24 the globe on the Mac could not answer any of the four. Fires fall back to mapped US wildfires, which need no key.
- If the globe can't answer an air quality, traffic or radar question, it goes on to the model, since ToolBox may have a tool for it.

## Adding a request

All of these are read-only, so they have no approval step. Match the whole sentence, pass the place through `_place()`, and add the
wording to `sidecar/tests/test_globe_intents.py` together with ordinary sentences that must not match.

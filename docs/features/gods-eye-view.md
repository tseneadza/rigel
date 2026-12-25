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
| Moving the globe | "take me to Tokyo on the globe", "move the globe to Paris", "zoom the globe in", "zoom in as far as you can go", "reset the globe" |
| Street level | "take me to street level", "street view of the Eiffel Tower", "show me Paris at street level", "exit street view" |
| Cockpit | "give me a cockpit view of that plane", "cockpit view of flight FFT3457", "get out of the cockpit", "stop following it" |
| Layers | "turn on the flights layer", "show ships on the globe", "turn off all the layers on the globe" |
| Look | "switch the globe to night vision" (or thermal, retro, noir, anime, normal, street map, satellite) |

## Still needs the model

- Tools: `get_aircraft_info`, `get_aircraft_track`, `get_vessel_track`, `get_cctv_snapshot`, `satellite_passes`,
  `get_terrain_height`, `get_map_features`, `get_bhote_koshi_flood`. `get_fire_perimeters` is only used in code when active
  fires can't be read.
- Finer choices on the other tools: altitude limits, magnitude limits, grouping by country or type, coordinates.
- Drawing pins, arrows or routes, and camera heading or tilt.
- Questions with two parts, a time other than now, or "near me".

## The window

Rigel opens the globe's bare view (`?embed=1`): only the globe, with no panels, HUD or voice controls. Press V in the window for the
controls, and V again to hide them. The globe's cockpit view brings its own instruments and two small panels, also in the bare view.

A window that is already open is given each new view as a message (`globe_show_view`), not a link: a link can't enter the
cockpit, and one followed while in it doesn't move the globe. The globe also stays in the cockpit when asked to follow the plane
it already follows, so Rigel ends the following first.

## Street level and zoom

- The globe opens a photo only within 50 m of a point. `sidecar/street_level.py` finds the nearest one first, in Panoramax (up to
  1 km) and KartaView (up to 500 m). Both are free, need no key and receive only coordinates. Coverage is uneven and some photos
  are years old; Rigel says how far away the photo is and which source it's from.
- With no place named, it uses where the globe is looking. Rigel asks for a place if the globe is zoomed out past 1,000 km.
- Google Street View covers more, but needs a billed Google key in the globe's settings. Rigel doesn't use it.
- "All the way in" stops 300 m above the ground. While the globe follows something it sets its own distance, so zoom says to stop
  following first.

## Follow-ups

Right after a globe request, "show me their positions", "where are they" or "put them on the map" shows the last results on the globe.
A request Rigel misses doesn't end the subject; one that uses another tool does. After another subject, name the globe: "show me those on the globe". Requests that are only about the globe never use ToolBox,
and never fall back to clicking a menu item in another app.

## Short follow-ups

- "What about Paris?" repeats the last request that named a place, there.
- "Show me that one" or "follow it" means the only result, or Rigel asks which. Answer with a name or "the first one".
- "Show me those" still means all of them.
- "Yes" only answers something Rigel has just asked.

## Misheard requests

- "Try again" repeats the last request that named a place. "Try again, Accra" repeats it for another place.
- A capital city that came through wrong ("a craw ganna") is matched by sound when the globe can't find it.
- "Track in 728 AM" means N728AM if that is the only listed flight ending in 728AM. If not, Rigel asks which one.
- If the place the globe found doesn't fit the name, Rigel says what it found and asks. "Yes" goes ahead with it.
- If a place can't be found, Rigel says so and doesn't fall back on earlier results.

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

## Rigel's orb on the globe

While the globe window is in front, Rigel's orb sits in a corner of it and shows what Rigel is doing: blue when idle, orange while listening, yellow while working, green while speaking.

- Say the wake phrase as usual, or click the orb to talk without it. Clicking while Rigel speaks cuts the reply short and listens. Clicking again while it listens stops it.
- Drag the orb to another corner to keep it there.
- If a request needs an approval, Rigel's own window comes to the front with the card.
- "Voice is off" on the orb means listening is off in Settings → Voice.

The orb is its own small window (`globe-orb`, `desktop/src/globeOrb.js`). It never takes the keyboard from the globe, and holds no logic: the main window sends it a state and a caption.

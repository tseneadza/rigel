import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import ChatConsole from "../components/ChatConsole.jsx";

const card = {
  status: "truncated", title: "On the globe", headline: "2 of 40", detail: null,
  source: "OpenSky Network, God's Eye View", time: "2026-12-24T04:51:41.000Z",
  rows: [{ label: "DAL1480", note: "on the ground" }, { label: "EDV4989", note: "2,927 ft" }],
  groups: ["DAL 30"], missing: ["DAL507"], image: null,
};

it("lists results under the reply, and names the missing ones", () => {
  render(<ChatConsole turns={[{ role: "rigel", text: "The globe is open.", cards: [card] }]} />);
  expect(screen.getByText("DAL1480")).toBeTruthy();
  expect(screen.getByText("DAL 30")).toBeTruthy();
  expect(screen.getByText("No longer in the live feed: DAL507")).toBeTruthy();
  expect(screen.getByText(/OpenSky Network.*partial list/)).toBeTruthy();
});

it("shows an offline card with the restart command, and older turns without cards", () => {
  const offline = { status: "offline", title: "Show", headline: null, detail: "Globe offline. Restart: x", source: "God's Eye View", time: null };
  render(<ChatConsole turns={[{ role: "rigel", text: "old" }, { role: "rigel", text: "no", cards: [offline] }]} />);
  expect(screen.getByText("Globe offline. Restart: x")).toBeTruthy();
});

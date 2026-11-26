import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import ToolBoxLive, { toolboxBase, probeToolbox, openRequest, DEFAULT_TOOLBOX_BASE, RETRY_MS, FRAME_SANDBOX } from "../components/ToolBoxLive.jsx";
import ViewArea from "../components/ViewArea.jsx";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("toolboxBase", () => {
  it("defaults to http://127.0.0.1:8795 (the sidecar's default; http://toolbox redirects)", () => {
    expect(toolboxBase(undefined)).toBe("http://127.0.0.1:8795");
    expect(DEFAULT_TOOLBOX_BASE).toBe("http://127.0.0.1:8795");
  });
  it("uses the sidecar's ToolBox URL without a trailing slash or /mcp", () => {
    expect(toolboxBase("http://127.0.0.1:8795/")).toBe("http://127.0.0.1:8795");
    expect(toolboxBase("http://127.0.0.1:8795/mcp")).toBe("http://127.0.0.1:8795");
  });
});

describe("probeToolbox", () => {
  it("is true when /status answers (opaque no-cors reply) and false on a network error", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce({ type: "opaque" }).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);
    expect(await probeToolbox("http://toolbox")).toBe(true);
    expect(await probeToolbox("http://toolbox")).toBe(false);
    expect(fetchMock.mock.calls[0][0]).toBe("http://toolbox/status");
    expect(fetchMock.mock.calls[0][1].mode).toBe("no-cors");
  });
});

describe("ToolBoxLive", () => {
  it("shows the Live view frame with the right src and title when ToolBox answers", async () => {
    const probe = vi.fn().mockResolvedValue(true);
    render(<ToolBoxLive baseUrl="http://127.0.0.1:8795" probe={probe} />);
    const frame = await screen.findByTitle("ToolBox Live view");
    expect(frame.tagName).toBe("IFRAME");
    expect(frame).toHaveAttribute("src", "http://127.0.0.1:8795/live");
    expect(frame).toHaveAttribute("sandbox", "allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox");
    expect(FRAME_SANDBOX.split(" ")).not.toContain("allow-top-navigation");
    expect(probe).toHaveBeenCalledWith("http://127.0.0.1:8795");
  });

  it("uses http://127.0.0.1:8795/live when Rigel has no ToolBox URL", async () => {
    render(<ToolBoxLive probe={vi.fn().mockResolvedValue(true)} />);
    expect(await screen.findByTitle("ToolBox Live view")).toHaveAttribute("src", "http://127.0.0.1:8795/live");
  });

  it("shows a not-running message and Retry, not a blank frame, when ToolBox is down", async () => {
    render(<ToolBoxLive probe={vi.fn().mockResolvedValue(false)} />);
    expect(await screen.findByText("ToolBox isn't running")).toBeInTheDocument();
    expect(screen.getByText("toolbox serve")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
    expect(screen.queryByTitle("ToolBox Live view")).toBeNull();
  });

  it("Retry calls the probe again and shows the frame once ToolBox is up", async () => {
    const probe = vi.fn().mockResolvedValueOnce(false).mockResolvedValue(true);
    render(<ToolBoxLive probe={probe} />);
    fireEvent.click(await screen.findByRole("button", { name: "Retry" }));
    await waitFor(() => expect(probe).toHaveBeenCalledTimes(2));
    expect(await screen.findByTitle("ToolBox Live view")).toBeInTheDocument();
  });

  it("retries on its own every 10 s while ToolBox is down", async () => {
    vi.useFakeTimers();
    const probe = vi.fn().mockResolvedValue(false);
    render(<ToolBoxLive probe={probe} />);
    await act(async () => {});
    expect(screen.getByText("ToolBox isn't running")).toBeInTheDocument();
    expect(probe).toHaveBeenCalledTimes(1);
    expect(RETRY_MS).toBe(10000);
    await act(async () => { vi.advanceTimersByTime(RETRY_MS); });
    expect(probe).toHaveBeenCalledTimes(2);
    await act(async () => { vi.advanceTimersByTime(RETRY_MS); });
    expect(probe).toHaveBeenCalledTimes(3);
  });
});

describe("ToolBoxLive keeps probing while the frame is shown", () => {
  it("swaps the frame for the message when ToolBox stops, and loads a fresh frame when it comes back", async () => {
    vi.useFakeTimers();
    let up = true;
    const probe = vi.fn(async () => up);
    render(<ToolBoxLive probe={probe} />);
    await act(async () => {});
    const first = screen.getByTitle("ToolBox Live view");

    // Still up after 10 s: same frame, not reloaded.
    await act(async () => { vi.advanceTimersByTime(RETRY_MS); });
    expect(probe).toHaveBeenCalledTimes(2);
    expect(screen.getByTitle("ToolBox Live view")).toBe(first);

    // ToolBox stops: the next probe shows the message, no frame.
    up = false;
    await act(async () => { vi.advanceTimersByTime(RETRY_MS); });
    expect(probe).toHaveBeenCalledTimes(3);
    expect(screen.getByText("ToolBox isn't running")).toBeInTheDocument();
    expect(screen.queryByTitle("ToolBox Live view")).toBeNull();

    // ToolBox is back: a new frame (a fresh load), message gone.
    up = true;
    await act(async () => { vi.advanceTimersByTime(RETRY_MS); });
    expect(probe).toHaveBeenCalledTimes(4);
    const again = screen.getByTitle("ToolBox Live view");
    expect(again).not.toBe(first);
    expect(again).toHaveAttribute("src", "http://127.0.0.1:8795/live");
    expect(screen.queryByText("ToolBox isn't running")).toBeNull();
  });
});

describe("ViewArea toolbox view", () => {
  it("embeds the Live view instead of the old ToolBox map", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ type: "opaque" }));
    const { container } = render(<ViewArea view="toolbox" toolbox={{ url: "http://127.0.0.1:8795" }} />);
    expect(await screen.findByTitle("ToolBox Live view")).toHaveAttribute("src", "http://127.0.0.1:8795/live");
    expect(container.querySelector(".tb-map-wrap")).toBeNull();
  });
});

describe("links from the Live view", () => {
  const base = "http://127.0.0.1:8795";
  const win = {};
  const msg = (data, over = {}) => ({ source: win, origin: base, data, ...over });

  it("accepts only toolbox:open with a plain path, from the frame, at ToolBox's origin", () => {
    expect(openRequest(msg({ type: "toolbox:open", path: "/#server-gmail" }), win, base)).toBe("/#server-gmail");
    expect(openRequest(msg({ type: "toolbox:open", path: "/" }), win, base)).toBe("/");
  });

  it("refuses other windows, origins, types and paths", () => {
    const ok = { type: "toolbox:open", path: "/" };
    expect(openRequest(msg(ok, { source: {} }), win, base)).toBeNull();
    expect(openRequest(msg(ok, { origin: "http://evil.com" }), win, base)).toBeNull();
    expect(openRequest(msg(ok), null, base)).toBeNull();
    expect(openRequest(msg({ type: "other", path: "/" }), win, base)).toBeNull();
    for (const path of ["https://evil.com", "//evil.com", "/a b", "/x\\y", 42, "/" + "a".repeat(400)]) {
      expect(openRequest(msg({ type: "toolbox:open", path }), win, base)).toBeNull();
    }
  });

  it("opens a link the frame asks for, and ignores messages from anywhere else", async () => {
    const openLink = vi.fn().mockResolvedValue(undefined);
    render(<ToolBoxLive baseUrl={base} probe={vi.fn().mockResolvedValue(true)} openLink={openLink} />);
    const frame = await screen.findByTitle("ToolBox Live view");
    const data = { type: "toolbox:open", path: "/#settings" };
    await act(async () => {
      window.dispatchEvent(new MessageEvent("message", { data, origin: base, source: frame.contentWindow }));
    });
    expect(openLink).toHaveBeenCalledWith(base, "/#settings");
    await act(async () => {
      window.dispatchEvent(new MessageEvent("message", { data, origin: base, source: window }));
      window.dispatchEvent(new MessageEvent("message", { data, origin: "http://evil.com", source: frame.contentWindow }));
    });
    expect(openLink).toHaveBeenCalledTimes(1);
  });
});

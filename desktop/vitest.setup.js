import "@testing-library/jest-dom/vitest";

// Node 25 and later have a localStorage of their own, undefined unless a file is
// given for it, and it hides jsdom's. Use jsdom's, as the app's webview would.
if (!globalThis.localStorage && globalThis.jsdom) {
  Object.defineProperty(globalThis, "localStorage", { value: globalThis.jsdom.window.localStorage, configurable: true });
}

import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App.jsx";
import GlobeOrb from "./components/GlobeOrb.jsx";
import "./styles.css";

// The same bundle also draws the small orb window over the globe (globeOrb.js).
const isGlobeOrb = new URLSearchParams(window.location.search).has("orb");
if (isGlobeOrb) document.body.dataset.window = "globe-orb";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>{isGlobeOrb ? <GlobeOrb /> : <App />}</React.StrictMode>
);

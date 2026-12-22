/**
 * ViewArea — the main content area for non-chat views (PRD v6 FR-3, FR-4).
 * Toolbox embeds ToolBox's shared Live view (live-view-v8 AC8; replaces the
 * old ToolBoxMap / ToolBoxScene). Presentation is still a placeholder.
 */
import ToolBoxLive from "./ToolBoxLive.jsx";
import GodsEyeView from "./GodsEyeView.jsx";
export default function ViewArea({ view, toolbox }) {
  if (view === "gods-eye") {
    return <GodsEyeView />;
  }
  if (view === "toolbox") {
    return (
      <section className="view-area view-area--embed" aria-label="Toolbox view">
        <ToolBoxLive baseUrl={toolbox?.url} />
      </section>
    );
  }
  if (view === "presentation") {
    return (
      <section className="view-area" aria-label="Presentation view">
        <h2>Presentation</h2>
        <p>Rigel hasn't presented anything yet.</p>
      </section>
    );
  }
  return null;
}

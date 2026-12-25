import { Link, Route, Routes } from "react-router-dom";
import { NudgeScreen } from "./features/nudges/NudgeScreen";
import { MomentScreen } from "./features/calls/MomentScreen";

/**
 * Demo shell for Gauravi's screens only.
 *
 * Om's ChatScreen is the real home, from feat/call-loop. This shell survives
 * so NudgeScreen + MomentScreen are still reachable in isolation while that
 * branch lands.
 */
export function App() {
  return (
    <div style={{ fontFamily: "system-ui, sans-serif" }}>
      <nav style={{ padding: 12, borderBottom: "1px solid #eee" }}>
        <Link to="/nudge/n_demo" style={{ marginRight: 12 }}>Nudge demo</Link>
        <Link to="/moment/c_demo">Moment demo</Link>
      </nav>
      <Routes>
        <Route path="/" element={<NudgeDemoHint />} />
        <Route path="/nudge/:nudgeId" element={<NudgeScreen />} />
        <Route path="/moment/:callId" element={<MomentScreen />} />
      </Routes>
    </div>
  );
}

function NudgeDemoHint() {
  return (
    <section style={{ padding: 16, maxWidth: 480 }}>
      <h2>Gauravi's screens</h2>
      <p>
        The real chat home screen comes from Om's <code>feat/call-loop</code>.
        Use the nav above to open just the nudge and moment screens.
      </p>
    </section>
  );
}

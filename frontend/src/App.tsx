import { Link, Route, Routes } from "react-router-dom";
import { TalkScreen } from "./features/chat/TalkScreen";
import { NudgeScreen } from "./features/nudges/NudgeScreen";
import { MomentScreen } from "./features/calls/MomentScreen";

/**
 * Demo shell.
 *
 * TODO(akshat): this is Gauravi's placeholder so the four screens she owns
 * are reachable today. Your main.tsx shell will replace it with the real
 * router, nav and auth gate.
 */
export function App() {
  return (
    <div style={{ fontFamily: "system-ui, sans-serif" }}>
      <nav style={{ padding: 12, borderBottom: "1px solid #eee" }}>
        <Link to="/talk" style={{ marginRight: 12 }}>Talk</Link>
        <Link to="/nudge/n_demo" style={{ marginRight: 12 }}>Nudge demo</Link>
        <Link to="/moment/c_demo">Moment demo</Link>
      </nav>
      <Routes>
        <Route path="/" element={<TalkScreen />} />
        <Route path="/talk" element={<TalkScreen />} />
        <Route path="/nudge/:nudgeId" element={<NudgeScreen />} />
        <Route path="/moment/:callId" element={<MomentScreen />} />
      </Routes>
    </div>
  );
}

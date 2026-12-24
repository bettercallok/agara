import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type NudgeView } from "../../api/client";

/**
 * Nudge screen — opens from a tap on the push notification (SRS flow A, step 4).
 * Shows the person's name + one-line reason + big Call button.
 */
export function NudgeScreen() {
  const { nudgeId } = useParams<{ nudgeId: string }>();
  const navigate = useNavigate();
  const [nudge, setNudge] = useState<NudgeView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    if (!nudgeId) return;
    api.nudges.get(nudgeId).then(setNudge).catch((e) => setError(String(e)));
  }, [nudgeId]);

  async function call() {
    if (!nudge) return;
    setStarting(true);
    try {
      // TODO(vaishnavi): look up phone by person_id from /people. Demo phone
      // for now so the flow is end-to-end.
      const { call_id, link } = await api.calls.start({
        person_id: "p_demo",
        person_name: nudge.person_name,
        channel: "phone",
        phone: "+919000000000",
        nudge_id: nudge.id,
      });
      window.location.href = link;
      navigate(`/moment/${call_id}`);
    } catch (e) {
      setError(String(e));
      setStarting(false);
    }
  }

  if (error) return <p style={{ color: "crimson" }}>{error}</p>;
  if (!nudge) return <p>Loading…</p>;

  return (
    <section style={{ padding: 16, maxWidth: 480 }}>
      <h2>{nudge.person_name}</h2>
      <p style={{ color: "#555" }}>{nudge.reason}</p>
      <button
        type="button"
        onClick={call}
        disabled={starting}
        style={{ padding: "12px 20px", fontSize: 16 }}
      >
        {starting ? "Starting…" : "Call"}
      </button>
    </section>
  );
}

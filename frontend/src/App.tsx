import { Link, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { useAccount, type SignedIn } from "./features/auth/useAccount";
import { SetupScreen } from "./features/auth/SetupScreen";
import { SignInScreen } from "./features/auth/SignInScreen";
import { useAuthWords } from "./features/auth/words";
import { MomentScreen } from "./features/calls/MomentScreen";
import { ChatScreen } from "./features/chat/ChatScreen";
import { NudgeScreen } from "./features/nudges/NudgeScreen";
import { useWords, WordsProvider, wordsFor } from "./voice/words";

/** Sign in, then set up your agent, then talk to it. */
export function App() {
  const account = useAccount();
  const words = wordsFor(
    account.step === "signedIn" && account.me.account
      ? account.me.account.language
      : navigator.language,
  );
  document.documentElement.lang = words.locale;
  return (
    <WordsProvider value={words}>
      {account.step === "opening" && <Opening />}
      {account.step === "offline" && <Offline onRetry={account.retry} />}
      {account.step === "signedOut" && (
        <SignInScreen
          isDemo={account.isDemo}
          hasFailed={account.hasFailed}
          onSignIn={account.signIn}
        />
      )}
      {/* The key drops everything on screen when someone else signs in. */}
      {account.step === "signedIn" && <Inside key={account.me.user_id} account={account} />}
    </WordsProvider>
  );
}

function Inside({ account }: { account: SignedIn }) {
  const words = useAuthWords();
  const navigate = useNavigate();
  const { me } = account;
  if (!me.account) return <SetupScreen me={me} onSave={account.save} onSignOut={account.signOut} />;
  return (
    <Routes>
      <Route
        path="/"
        element={
          <ChatScreen title={me.account.agent_name} corner={<Link to="/settings">{words.settings}</Link>} />
        }
      />
      <Route
        path="/settings"
        element={
          <SetupScreen
            me={me}
            onSave={async (setup) => {
              await account.save(setup);
              navigate("/");
            }}
            onSignOut={account.signOut}
          />
        }
      />
      {/* Gauravi's screens. Nothing links to them yet. */}
      <Route path="/nudge/:nudgeId" element={<NudgeScreen />} />
      <Route path="/moment/:callId" element={<MomentScreen />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

function Opening() {
  return (
    <main className="screen screen--center">
      <p className="note" role="status">
        {useAuthWords().opening}
      </p>
    </main>
  );
}

function Offline({ onRetry }: { onRetry: () => void }) {
  const words = useWords().guest;
  return (
    <main className="screen screen--center" role="alert">
      <h1 className="title">{words.offlineTitle}</h1>
      <p className="note">{words.offlineBody}</p>
      <button type="button" className="button button--main" onClick={onRetry}>
        {words.tryAgain}
      </button>
    </main>
  );
}

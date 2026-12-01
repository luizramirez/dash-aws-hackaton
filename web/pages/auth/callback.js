import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/router";
import { finishSignIn } from "../../lib/auth";

export default function Callback() {
  const router = useRouter();
  const [error, setError] = useState("");
  // Strict mode runs effects twice in development. A code can only be used once,
  // so only the first run may exchange it.
  const started = useRef(false);

  useEffect(() => {
    if (!router.isReady || started.current) return;
    started.current = true;

    const failure = router.query.error_description || router.query.error;
    if (failure) return setError(String(failure));
    const code = router.query.code;
    if (!code) return setError("Missing sign-in code. Please try again.");

    finishSignIn(String(code))
      .then(() => router.replace("/"))
      .catch((err) => setError(err.message));
  }, [router]);

  return (
    <main className="wrap">
      {error ? (
        <>
          <h1>Sign-in did not finish</h1>
          <p className="error">{error}</p>
          <a href="/">Back to the start</a>
        </>
      ) : (
        <p>Signing you in…</p>
      )}
    </main>
  );
}

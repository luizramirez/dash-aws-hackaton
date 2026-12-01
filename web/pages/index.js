import { useEffect, useState } from "react";
import { getIdToken, signOut, startSignIn } from "../lib/auth";
import { api, uploadPhoto } from "../lib/api";

// Member ids the backend knows, with the labels the family sees.
const MEMBERS = [
  { id: "boy", label: "Boy" },
  { id: "girl", label: "Girl" },
  { id: "mom", label: "Mom" },
  { id: "dad", label: "Dad" },
];
const labelFor = (id) => MEMBERS.find((m) => m.id === id)?.label ?? id;

export default function Home() {
  // null while we check for a saved sign-in.
  const [signedIn, setSignedIn] = useState(null);

  useEffect(() => {
    getIdToken().then((token) => setSignedIn(Boolean(token)));
  }, []);

  if (signedIn === null) {
    return (
      <main className="wrap">
        <p>Loading…</p>
      </main>
    );
  }

  if (!signedIn) {
    return (
      <main className="wrap">
        <h1>Family photos</h1>
        <p>Sign in with Google to start your family album.</p>
        <button className="primary" onClick={() => startSignIn()}>
          Sign in with Google
        </button>
      </main>
    );
  }

  return <Dashboard />;
}

function Dashboard() {
  return (
    <main className="wrap">
      <header className="top">
        <h1>Family photos</h1>
        <button className="link" onClick={() => signOut()}>
          Sign out
        </button>
      </header>
      <TeachMember />
      <FindPeople />
    </main>
  );
}

// Teach the app what one person looks like. Use a photo of only that person.
function TeachMember() {
  const [member, setMember] = useState(MEMBERS[0].id);
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState("");
  const [error, setError] = useState("");

  async function teach(event) {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    setResult("");
    try {
      const photoKey = await uploadPhoto(file);
      const outcome = await api("/api/teach", { memberId: member, photoKey });
      if (outcome.ok) {
        setResult(`The app learned ${labelFor(member)} from this photo. Add more photos to make it surer.`);
      } else {
        setError(`We could not learn from this photo. Try one with only ${labelFor(member)} in it.`);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>Teach the app a family member</h2>
      <p className="hint">Use a photo of only this person, so the app learns their face. Five to seven photos work well.</p>
      <form onSubmit={teach}>
        <label>
          Who is this?
          <select value={member} onChange={(e) => setMember(e.target.value)}>
            {MEMBERS.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Choose a photo
          <input type="file" accept="image/jpeg,image/png" onChange={(e) => setFile(e.target.files[0] || null)} />
        </label>
        <button className="primary" disabled={!file || busy}>
          {busy ? "Teaching…" : "Teach"}
        </button>
      </form>
      {error && <p className="error">{error}</p>}
      {result && <p className="reply">{result}</p>}
    </section>
  );
}

// Find who is in a new photo. The app suggests; a family member decides.
function FindPeople() {
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [photoKey, setPhotoKey] = useState("");
  const [suggestions, setSuggestions] = useState(null);
  const [tagged, setTagged] = useState("");
  const [caption, setCaption] = useState("");
  const [error, setError] = useState("");

  async function find(event) {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    setSuggestions(null);
    setTagged("");
    setCaption("");
    try {
      const key = await uploadPhoto(file);
      setPhotoKey(key);
      const response = await api("/api/find", { photoKey: key });
      setSuggestions(response.suggestions);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function confirm(memberId) {
    setError("");
    try {
      const response = await api("/api/tags", { photoKey, memberId });
      setTagged(memberId);
      setCaption(response.caption || "");
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="card">
      <h2>Find who is in a new photo</h2>
      <form onSubmit={find}>
        <label>
          Choose a photo
          <input type="file" accept="image/jpeg,image/png" onChange={(e) => setFile(e.target.files[0] || null)} />
        </label>
        <button className="primary" disabled={!file || busy}>
          {busy ? "Looking…" : "Find people"}
        </button>
      </form>
      {error && <p className="error">{error}</p>}

      {suggestions && suggestions.length === 0 && (
        <p className="reply">The app did not recognize anyone in this photo. You can still tag it by hand below.</p>
      )}
      {suggestions && suggestions.length > 0 && (
        <p className="reply">
          Likely in this photo: {suggestions.map((s) => `${labelFor(s.member_id)} (${s.similarity}%)`).join(", ")}.
        </p>
      )}

      {photoKey && (
        <div className="tags">
          <p className="hint">The app suggests. You decide. Tap the people who are in this photo:</p>
          {MEMBERS.map((m) => (
            <button key={m.id} className={tagged === m.id ? "tag on" : "tag"} onClick={() => confirm(m.id)}>
              {m.label}
            </button>
          ))}
          {tagged && <p className="reply">Saved. {labelFor(tagged)} is tagged in this photo.</p>}
          {caption && <p className="reply">Caption: {caption}</p>}
          {tagged && !caption && <p className="hint">Saved. No caption this time.</p>}
        </div>
      )}
    </section>
  );
}

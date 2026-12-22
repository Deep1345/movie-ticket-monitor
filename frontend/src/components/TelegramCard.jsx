import { useEffect, useState } from "react";

import { apiGet, apiPost } from "../api.js";
import { FieldErrors, errorsFrom } from "./FormErrors.jsx";
import { SendIcon } from "./Icons.jsx";

// "Telegram alerts" on the Account page: connect, see the status, disconnect.
//
// Connecting: the API gives a one-time t.me link. The user opens it and presses Start in
// Telegram; Telegram tells our backend, which links the account. This page can't see that
// happen, so while waiting it asks GET /api/telegram/ every few seconds until "linked" is true.
export default function TelegramCard() {
  const [status, setStatus] = useState(null); // {enabled, linked, linked_at, bot_username}
  const [link, setLink] = useState(null); // {url, expires_at} while waiting for Start
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiGet("/api/telegram/").then(setStatus, setError);
  }, []);

  // While a link is open: check every 3 seconds, and stop when linked or when the link expires.
  useEffect(() => {
    if (!link) return undefined;
    const timer = setInterval(async () => {
      if (Date.now() > new Date(link.expires_at).getTime()) {
        setLink(null);
        return;
      }
      try {
        const next = await apiGet("/api/telegram/");
        if (next.linked) {
          setStatus(next);
          setLink(null);
        }
      } catch {
        // A failed check is retried on the next tick.
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [link]);

  async function run(action) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (problem) {
      setError(problem);
    } finally {
      setBusy(false);
    }
  }

  const connect = () => run(async () => setLink(await apiPost("/api/telegram/connect/")));
  const disconnect = () =>
    run(async () => {
      if (window.confirm("Stop sending alerts to Telegram?")) setStatus(await apiPost("/api/telegram/disconnect/"));
    });

  return (
    <section className="settings-card">
      <span className="settings-icon">
        <SendIcon size={20} />
      </span>
      <div className="settings-body">
        <div className="settings-title">
          <h3>Telegram alerts</h3>
          {status?.linked && <span className="pill pill-success">Connected</span>}
        </div>
        <TelegramState status={status} link={link} />
        {error && <FieldErrors messages={errorsFrom(error)._form} />}
        {status?.enabled && (
          <div className="settings-actions">
            {status.linked && (
              <button type="button" className="button button-ghost button-small" onClick={disconnect} disabled={busy}>
                Disconnect
              </button>
            )}
            {!status.linked && !link && (
              <button type="button" className="button button-small" onClick={connect} disabled={busy}>
                Connect Telegram
              </button>
            )}
            {link && (
              <>
                <a className="button button-small" href={link.url} target="_blank" rel="noreferrer">
                  Open Telegram
                </a>
                <button type="button" className="button button-ghost button-small" onClick={() => setLink(null)}>
                  Cancel
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </section>
  );
}

// The sentence under the heading, for each state.
function TelegramState({ status, link }) {
  if (!status) return <p className="muted small">Loading…</p>;
  if (!status.enabled) return <p className="muted small">Telegram alerts aren't available on this server yet.</p>;
  if (link) {
    return (
      <p className="muted small">
        Open Telegram and press <strong>Start</strong> in the chat with @{status.bot_username}. This page updates by
        itself once you're connected. The link works once and expires in 15 minutes.
      </p>
    );
  }
  if (status.linked) {
    return (
      <p className="muted small">
        Alerts from your watchlists are also sent to Telegram, grouped into one message every few minutes. Turn it off
        for a single watchlist on the Watchlists page.
      </p>
    );
  }
  return (
    <p className="muted small">
      Get your watchlist alerts as Telegram messages too. Only alerts that match your own watchlists are sent.
    </p>
  );
}

"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Flag,
  Radio,
  RefreshCw,
  ShieldAlert,
  ShieldBan,
  UserCheck,
  WifiOff,
} from "lucide-react";
import {
  blockPresenceUser,
  createAuthSession,
  getWebSocketPresenceUrl,
  reportPresenceUser,
} from "@/lib/api";
import type { PresenceUser } from "@/types/spontaneous";

interface SocialPresencePanelProps {
  lat: number | null;
  lon: number | null;
  selectedPlaceId: number | null;
  onUsersChange: (users: PresenceUser[]) => void;
}

export function SocialPresencePanel({
  lat,
  lon,
  selectedPlaceId,
  onUsersChange,
}: SocialPresencePanelProps) {
  const [token, setToken] = useState<string | null>(null);
  const [userId, setUserId] = useState<string | null>(null);
  const [displayName, setDisplayName] = useState<string>("");
  const [nameInput, setNameInput] = useState<string>("");
  const [statusNote, setStatusNote] = useState<string>("");
  const [authError, setAuthError] = useState<string | null>(null);

  // Location sharing MUST be disabled by default and separate from discovery location access
  const [sharingEnabled, setSharingEnabled] = useState<boolean>(false);
  const [wsStatus, setWsStatus] = useState<"idle" | "connecting" | "connected" | "disconnected">(
    "idle",
  );
  const [wsError, setWsError] = useState<string | null>(null);
  const [nearbyUsers, setNearbyUsers] = useState<PresenceUser[]>([]);
  const [actionBanner, setActionBanner] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const heartbeatRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    try {
      const saved = sessionStorage.getItem("spontaneous_social_auth");
      if (saved) {
        const parsed = JSON.parse(saved) as {
          token: string;
          userId: string;
          displayName: string;
        };
        setToken(parsed.token);
        setUserId(parsed.userId);
        setDisplayName(parsed.displayName);
      }
    } catch {
      // Ignore invalid storage
    }
  }, []);

  useEffect(() => {
    onUsersChange(nearbyUsers);
  }, [nearbyUsers, onUsersChange]);

  const cleanupConnection = useCallback(() => {
    if (heartbeatRef.current) {
      clearInterval(heartbeatRef.current);
      heartbeatRef.current = null;
    }
    if (wsRef.current) {
      try {
        if (wsRef.current.readyState === WebSocket.OPEN) {
          wsRef.current.send(JSON.stringify({ type: "disable" }));
        }
        wsRef.current.close();
      } catch {
        // Ignore close errors
      }
      wsRef.current = null;
    }
  }, []);

  const connectWebSocket = useCallback(() => {
    if (!token || lat === null || lon === null) return;
    cleanupConnection();
    setWsStatus("connecting");
    setWsError(null);

    const ws = new WebSocket(getWebSocketPresenceUrl(token));
    wsRef.current = ws;

    ws.onopen = () => {
      setWsStatus("connected");
      setWsError(null);
      ws.send(
        JSON.stringify({
          type: "enable",
          latitude: lat,
          longitude: lon,
          status_note: statusNote.trim() || null,
          selected_place_id: selectedPlaceId,
        }),
      );

      heartbeatRef.current = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(
            JSON.stringify({
              type: "heartbeat",
              latitude: lat,
              longitude: lon,
              status_note: statusNote.trim() || null,
              selected_place_id: selectedPlaceId,
            }),
          );
        }
      }, 25000);
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data as string);
        if (msg.type === "snapshot") {
          setNearbyUsers(msg.users || []);
        } else if (msg.type === "join" || msg.type === "update") {
          const incoming = msg.user as PresenceUser;
          if (!incoming || incoming.user_id === userId) return;
          setNearbyUsers((prev) => {
            const filtered = prev.filter((u) => u.user_id !== incoming.user_id);
            return [...filtered, incoming];
          });
        } else if (msg.type === "leave") {
          const leavingId = msg.user_id as string;
          setNearbyUsers((prev) => prev.filter((u) => u.user_id !== leavingId));
        }
      } catch {
        // Ignore malformed frame
      }
    };

    ws.onerror = () => {
      setWsStatus("disconnected");
      setWsError("Live presence connection interrupted.");
    };

    ws.onclose = () => {
      setWsStatus((prev) => (prev === "idle" ? "idle" : "disconnected"));
    };
  }, [token, lat, lon, statusNote, selectedPlaceId, userId, cleanupConnection]);

  useEffect(() => {
    if (sharingEnabled && token && lat !== null && lon !== null) {
      connectWebSocket();
    } else {
      cleanupConnection();
      setWsStatus("idle");
      setNearbyUsers([]);
    }
    return () => {
      cleanupConnection();
    };
  }, [sharingEnabled, token, lat, lon, connectWebSocket, cleanupConnection]);

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    const trimmed = nameInput.trim();
    if (trimmed.length < 2) {
      setAuthError("Please enter at least 2 characters.");
      return;
    }
    try {
      const res = await createAuthSession(trimmed);
      setToken(res.access_token);
      setUserId(res.user_id);
      setDisplayName(res.display_name);
      sessionStorage.setItem(
        "spontaneous_social_auth",
        JSON.stringify({
          token: res.access_token,
          userId: res.user_id,
          displayName: res.display_name,
        }),
      );
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Could not create session");
    }
  };

  const handleToggleSharing = () => {
    if (!token) return;
    setSharingEnabled((prev) => !prev);
  };

  const handleBlock = async (targetUser: PresenceUser) => {
    if (!token) return;
    try {
      await blockPresenceUser(targetUser.user_id, token);
      setNearbyUsers((prev) => prev.filter((u) => u.user_id !== targetUser.user_id));
      setActionBanner(`Blocked ${targetUser.display_name}. They are hidden immediately.`);
    } catch (err) {
      setActionBanner(err instanceof Error ? err.message : "Block failed");
    }
  };

  const handleReport = async (targetUser: PresenceUser) => {
    if (!token) return;
    try {
      await reportPresenceUser(
        targetUser.user_id,
        "Reported via Spontaneous live social presence",
        token,
      );
      setActionBanner(`Reported ${targetUser.display_name}. Thank you for keeping Spontaneous safe.`);
    } catch (err) {
      setActionBanner(err instanceof Error ? err.message : "Report failed");
    }
  };

  return (
    <section className="rounded-2xl border border-brand-muted/25 bg-brand-surface p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-primary/15">
            <Radio className="h-4 w-4 text-brand-primary" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-brand-text">Nearby Social Presence</h2>
            <p className="text-xs text-brand-muted">
              Disabled by default · Shares H3 cell region only (never exact GPS)
            </p>
          </div>
        </div>

        {token && (
          <button
            type="button"
            role="switch"
            aria-checked={sharingEnabled}
            disabled={lat === null || lon === null}
            onClick={handleToggleSharing}
            className={`inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-xs font-semibold transition ${
              sharingEnabled
                ? "bg-brand-primary text-white shadow-md shadow-brand-primary/30"
                : "border border-brand-muted/40 bg-brand-bg text-brand-secondary hover:border-brand-secondary"
            } disabled:cursor-not-allowed disabled:opacity-50`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                sharingEnabled ? "animate-pulse bg-white" : "bg-brand-muted"
              }`}
            />
            {sharingEnabled ? "Sharing On" : "Sharing Off"}
          </button>
        )}
      </div>

      {!token ? (
        <form onSubmit={handleSignIn} className="mt-4 flex flex-col gap-2.5 sm:flex-row">
          <input
            type="text"
            value={nameInput}
            onChange={(e) => setNameInput(e.target.value)}
            placeholder="Pick a display name to join social presence..."
            maxLength={32}
            className="flex-1 rounded-xl border border-brand-muted/30 bg-brand-bg px-3.5 py-2 text-sm text-brand-text placeholder:text-brand-muted focus:border-brand-primary focus:outline-none"
          />
          <button
            type="submit"
            className="rounded-xl bg-brand-primary px-4 py-2 text-xs font-semibold text-white transition hover:brightness-110"
          >
            Sign In to Share
          </button>
        </form>
      ) : (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-brand-secondary">
            <span className="inline-flex items-center gap-1.5">
              <UserCheck className="h-3.5 w-3.5 text-brand-primary" />
              Signed in as <strong className="text-white">{displayName}</strong>
            </span>
            <input
              type="text"
              value={statusNote}
              onChange={(e) => setStatusNote(e.target.value)}
              placeholder="Optional mood note (e.g. Grabbing matcha)"
              maxLength={80}
              className="w-full rounded-lg border border-brand-muted/25 bg-brand-bg px-3 py-1.5 text-xs text-brand-text placeholder:text-brand-muted focus:border-brand-primary focus:outline-none sm:w-64"
            />
          </div>

          {sharingEnabled && wsStatus === "disconnected" && (
            <div className="flex items-center justify-between gap-2 rounded-xl border border-amber-400/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
              <span className="inline-flex items-center gap-1.5">
                <WifiOff className="h-3.5 w-3.5" />
                {wsError || "WebSocket disconnected."}
              </span>
              <button
                type="button"
                onClick={connectWebSocket}
                className="inline-flex items-center gap-1 rounded-lg bg-amber-400/20 px-2.5 py-1 font-medium text-amber-100 hover:bg-amber-400/30"
              >
                <RefreshCw className="h-3 w-3" />
                Reconnect
              </button>
            </div>
          )}

          {actionBanner && (
            <div className="flex items-center gap-2 rounded-xl border border-brand-primary/30 bg-brand-primary/10 px-3 py-2 text-xs text-brand-secondary">
              <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-brand-primary" />
              <span>{actionBanner}</span>
            </div>
          )}

          {sharingEnabled && (
            <div className="space-y-2 pt-1">
              {nearbyUsers.length === 0 ? (
                <p className="rounded-xl bg-brand-bg/70 px-3 py-2.5 text-xs text-brand-muted">
                  No other participating users in adjacent H3 cells right now. Keep sharing on to
                  appear as others join.
                </p>
              ) : (
                nearbyUsers.map((u) => (
                  <div
                    key={u.user_id}
                    className="flex items-center justify-between gap-3 rounded-xl bg-brand-bg/80 px-3.5 py-2.5"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="h-2 w-2 rounded-full bg-brand-primary" />
                        <span className="text-sm font-medium text-brand-text">
                          {u.display_name}
                        </span>
                        <span className="font-mono text-[10px] text-brand-muted">
                          {u.h3_index}
                        </span>
                      </div>
                      {u.status_note && (
                        <p className="mt-0.5 text-xs text-brand-secondary">{u.status_note}</p>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleBlock(u)}
                        title="Block user"
                        className="inline-flex items-center gap-1 rounded-lg border border-brand-muted/30 px-2 py-1 text-[11px] text-brand-muted transition hover:border-red-400/50 hover:text-red-300"
                      >
                        <ShieldBan className="h-3 w-3" />
                        Block
                      </button>
                      <button
                        type="button"
                        onClick={() => handleReport(u)}
                        title="Report user"
                        className="inline-flex items-center gap-1 rounded-lg border border-brand-muted/30 px-2 py-1 text-[11px] text-brand-muted transition hover:border-amber-400/50 hover:text-amber-300"
                      >
                        <Flag className="h-3 w-3" />
                        Report
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}

      {authError && <p className="mt-2 text-xs text-red-400">{authError}</p>}
    </section>
  );
}

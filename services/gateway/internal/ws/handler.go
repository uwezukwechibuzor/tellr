package ws

import (
	"encoding/json"
	"log/slog"
	"net/http"

	"github.com/tellr-ai/tellr/gateway/internal/auth"
	"nhooyr.io/websocket"
	"nhooyr.io/websocket/wsjson"
)

// Handler is the HTTP handler for the /ws endpoint.
type Handler struct {
	auth   *auth.Service
	stream TipStream
}

// NewHandler creates a WebSocket handler.
func NewHandler(authSvc *auth.Service, stream TipStream) *Handler {
	return &Handler{auth: authSvc, stream: stream}
}

// ServeHTTP upgrades the connection to WebSocket, verifies the token, and
// streams tips until the client disconnects or the call ends.
//
// Query params:
//
//	token    — call-scoped JWT (scope "call:<call_id>")
//	call_id  — the call to subscribe to
//	last_id  — Redis stream ID to resume from (default "0-0")
func (h *Handler) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	token := r.URL.Query().Get("token")
	callID := r.URL.Query().Get("call_id")
	lastID := r.URL.Query().Get("last_id")
	if lastID == "" {
		lastID = "0-0"
	}

	if token == "" || callID == "" {
		http.Error(w, "missing token or call_id", http.StatusBadRequest)
		return
	}

	claims, err := h.auth.Verify(token)
	if err != nil {
		http.Error(w, "unauthorized", http.StatusUnauthorized)
		return
	}
	if !auth.ScopeAllowsCall(claims.Scope, callID) {
		http.Error(w, "forbidden", http.StatusForbidden)
		return
	}

	conn, err := websocket.Accept(w, r, &websocket.AcceptOptions{
		// nhooyr.io/websocket matches OriginPatterns against the host portion only,
		// so chrome-extension:// origins can't be matched by pattern.
		// InsecureSkipVerify skips the check entirely — safe here because the
		// gateway validates every token before sending any data, and in production
		// a reverse proxy enforces origin policy at the edge.
		InsecureSkipVerify: true,
	})
	if err != nil {
		slog.Error("ws accept error", "err", err)
		return
	}
	defer conn.CloseNow()

	ctx := r.Context()
	slog.Info("ws client connected", "call_id", callID, "tenant_id", claims.TenantID)

	for {
		select {
		case <-ctx.Done():
			conn.Close(websocket.StatusNormalClosure, "server shutdown")
			return
		default:
		}

		entries, nextID, err := h.stream.ReadOnce(ctx, claims.TenantID, callID, lastID)
		if err != nil {
			slog.Error("stream read error", "err", err, "call_id", callID)
			conn.Close(websocket.StatusInternalError, "stream error")
			return
		}
		lastID = nextID

		for _, entry := range entries {
			// The "data" field holds the JSON-serialised tip payload.
			payload := entry.Fields["data"]
			if payload == "" {
				continue
			}
			var msg map[string]any
			if err := json.Unmarshal([]byte(payload), &msg); err != nil {
				slog.Warn("malformed tip payload", "id", entry.ID, "err", err)
				continue
			}
			if err := wsjson.Write(ctx, conn, msg); err != nil {
				slog.Info("ws client disconnected", "call_id", callID, "err", err)
				return
			}
			slog.Info("tip sent to ws client", "call_id", callID, "entry_id", entry.ID)
		}
	}
}

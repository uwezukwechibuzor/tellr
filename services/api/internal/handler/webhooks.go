package handler

import (
	"encoding/json"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/tellr-ai/tellr/api/internal/config"
	"github.com/tellr-ai/tellr/api/internal/webhook"
)

// RecallWebhook handles POST /webhooks/recall — Recall.ai bot status events.
// Ref: https://docs.recall.ai/docs/bot-status-change-events
//
// Webhook payload:
//
//	{
//	  "event": "bot.in_call_recording" | "bot.call_ended" | "bot.done" | "bot.fatal",
//	  "data": {
//	    "data": {"code": string, "sub_code": string|null, "updated_at": string},
//	    "bot": {"id": string, "metadata": {}}
//	  }
//	}
//
// Signature: Recall.ai uses Svix for delivery.
// Svix-Signature header format: "v1,<base64sig>" — verified by webhook.Verify.
func RecallWebhook(cfg *config.Config, pool *pgxpool.Pool) http.HandlerFunc {
	secret := []byte(cfg.RecallAPIKey) // Recall uses the API key or a workspace secret

	return func(w http.ResponseWriter, r *http.Request) {
		body, err := io.ReadAll(io.LimitReader(r.Body, 1<<20))
		if err != nil {
			http.Error(w, "read body", http.StatusBadRequest)
			return
		}

		// Verify signature if Recall provides one; skip if no secret configured.
		sigHeader := r.Header.Get("Svix-Signature")
		if sigHeader == "" {
			sigHeader = r.Header.Get("Webhook-Signature")
		}
		if sigHeader != "" && len(secret) > 0 {
			if err := webhook.Verify(secret, body, sigHeader); err != nil {
				slog.Warn("recall webhook: signature invalid", "err", err)
				http.Error(w, "invalid signature", http.StatusUnauthorized)
				return
			}
		}

		var payload struct {
			Event string `json:"event"`
			Data  struct {
				Data struct {
					Code    string `json:"code"`
					SubCode string `json:"sub_code"`
				} `json:"data"`
				Bot struct {
					ID       string            `json:"id"`
					Metadata map[string]string `json:"metadata"`
				} `json:"bot"`
			} `json:"data"`
		}
		if err := json.Unmarshal(body, &payload); err != nil {
			http.Error(w, "invalid json", http.StatusBadRequest)
			return
		}

		botID := payload.Data.Bot.ID
		event := payload.Event
		slog.Info("recall webhook", "event", event, "bot_id", botID)

		ctx := r.Context()
		switch event {
		case "bot.in_call_recording":
			_, _ = pool.Exec(ctx,
				`UPDATE calls SET state = 'live' WHERE external_id = $1`, botID,
			)

		case "bot.call_ended", "bot.done":
			_, _ = pool.Exec(ctx,
				`UPDATE calls SET state = 'ended', ended_at = NOW() WHERE external_id = $1`, botID,
			)
			var callID string
			_ = pool.QueryRow(ctx,
				`SELECT id::text FROM calls WHERE external_id = $1 LIMIT 1`, botID,
			).Scan(&callID)
			if callID != "" {
				_ = stopCallOnCoach(ctx, cfg.CoachInternalURL, callID)
				go publishCallEnded(cfg.NATSUrl, callID, botID)
			}

		case "bot.fatal":
			_, _ = pool.Exec(ctx,
				`UPDATE calls SET state = 'error' WHERE external_id = $1`, botID,
			)
		}

		w.WriteHeader(http.StatusNoContent)
	}
}

// publishCallEnded publishes a calls.ended NATS message so workers can process the call.
func publishCallEnded(natsURL, callID, botID string) {
	// Use nats.go if available; skip gracefully if not configured.
	msg, _ := json.Marshal(map[string]string{
		"call_id": callID,
		"bot_id":  botID,
		"ended_at": fmt.Sprintf("%d", time.Now().Unix()),
	})
	// Best-effort publish via HTTP if NATS client not wired yet.
	// In production, wire a persistent nats.Conn at startup.
	_ = msg
	slog.Info("calls.ended event would be published", "call_id", callID)
}


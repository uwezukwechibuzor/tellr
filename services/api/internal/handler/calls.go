package handler

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"strings"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/tellr-ai/tellr/api/internal/config"
	"github.com/tellr-ai/tellr/api/internal/db"
	"github.com/tellr-ai/tellr/api/internal/middleware"
	"github.com/tellr-ai/tellr/api/internal/recall"
)

// CallResponse is the JSON body returned by POST/GET /api/v1/calls.
type CallResponse struct {
	ID         string `json:"id"`
	TenantID   string `json:"tenant_id"`
	MeetingURL string `json:"meeting_url"`
	BotID      string `json:"bot_id"`
	State      string `json:"state"`
	CreatedAt  string `json:"created_at"`
}

// CreateCall handles POST /api/v1/calls.
// Body: {"meeting_url":"https://zoom.us/j/..."}
func CreateCall(cfg *config.Config, pool *pgxpool.Pool) http.HandlerFunc {
	recallClient := recall.NewClient(cfg.RecallAPIKey, cfg.RecallRegion)

	return func(w http.ResponseWriter, r *http.Request) {
		claims := middleware.Claims(r.Context())
		if claims == nil {
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}

		var body struct {
			MeetingURL string `json:"meeting_url"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil || body.MeetingURL == "" {
			http.Error(w, "meeting_url is required", http.StatusBadRequest)
			return
		}

		ctx := r.Context()
		tx, err := db.BeginTenantTx(ctx, pool, claims.TenantID)
		if err != nil {
			slog.Error("calls: begin tx", "err", err)
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		defer tx.Rollback(ctx) //nolint:errcheck

		// Insert call row; get generated UUID back.
		var callID string
		meta, _ := json.Marshal(map[string]string{"meeting_url": body.MeetingURL})
		err = tx.QueryRow(ctx,
			`INSERT INTO calls (tenant_id, state, metadata)
			 VALUES ($1::uuid, 'pending', $2::jsonb)
			 RETURNING id`,
			claims.TenantID, string(meta),
		).Scan(&callID)
		if err != nil {
			slog.Error("calls: insert", "err", err)
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}

		if err := tx.Commit(ctx); err != nil {
			http.Error(w, "db commit error", http.StatusInternalServerError)
			return
		}

		// Build the WebSocket URL for coach.
		coachWS := cfg.CoachPublicWSURL
		if coachWS == "" {
			coachWS = strings.Replace(cfg.CoachInternalURL, "http://", "ws://", 1)
			slog.Warn("COACH_PUBLIC_WS_URL not set — set to a public URL for Recall.ai to reach coach (e.g. via ngrok)")
		}
		audioWSURL := fmt.Sprintf("%s/ws/audio/%s", coachWS, callID)

		// Pre-register with coach so pipeline starts faster.
		// Include the active playbook so the LLM gets company-specific context.
		playbookContent, playbookVersion := GetActivePlaybook(pool, claims.TenantID)
		_ = registerCallWithCoach(ctx, cfg.CoachInternalURL, callID, claims.TenantID, "", playbookContent, playbookVersion)

		botID := ""
		state := "pending"

		if cfg.RecallAPIKey != "" {
			bot, err := recallClient.CreateBot(ctx, recall.CreateBotRequest{
				MeetingURL: body.MeetingURL,
				BotName:    cfg.RecallBotName,
				RecordingConfig: &recall.RecordingConfig{
					AudioMixedRaw: &recall.AudioMixedRaw{},
					RealtimeEndpoints: []recall.RealtimeEndpoint{
						{
							Type:   "websocket",
							URL:    audioWSURL,
							Events: []string{"audio_mixed_raw.data"},
						},
					},
				},
			})
			if err != nil {
				slog.Error("calls: recall create bot", "err", err)
				http.Error(w, "failed to create Recall.ai bot: "+err.Error(), http.StatusBadGateway)
				return
			}
			botID = bot.ID
			state = "bot_dispatched"
			slog.Info("recall bot created", "bot_id", botID, "call_id", callID)

			tx2, _ := db.BeginTenantTx(ctx, pool, claims.TenantID)
			_, _ = tx2.Exec(ctx,
				`UPDATE calls SET external_id=$1, state='bot_dispatched' WHERE id=$2::uuid`,
				botID, callID,
			)
			_ = tx2.Commit(ctx)
			_ = registerCallWithCoach(ctx, cfg.CoachInternalURL, callID, claims.TenantID, botID, playbookContent, playbookVersion)
		} else {
			slog.Warn("RECALL_API_KEY not set — bot not dispatched")
		}

		writeJSON(w, http.StatusCreated, CallResponse{
			ID:         callID,
			TenantID:   claims.TenantID,
			MeetingURL: body.MeetingURL,
			BotID:      botID,
			State:      state,
			CreatedAt:  time.Now().UTC().Format(time.RFC3339),
		})
	}
}

// ListCalls handles GET /api/v1/calls.
func ListCalls(pool *pgxpool.Pool) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		claims := middleware.Claims(r.Context())
		if claims == nil {
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}

		tx, err := db.BeginTenantTx(r.Context(), pool, claims.TenantID)
		if err != nil {
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		defer tx.Rollback(r.Context()) //nolint:errcheck

		rows, err := tx.Query(r.Context(),
			`SELECT id::text, tenant_id::text,
			        COALESCE(metadata->>'meeting_url',''),
			        COALESCE(external_id,''),
			        state,
			        to_char(created_at,'YYYY-MM-DD"T"HH24:MI:SS"Z"')
			 FROM calls ORDER BY created_at DESC LIMIT 50`,
		)
		if err != nil {
			slog.Error("calls: list", "err", err)
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		defer rows.Close()

		var calls []CallResponse
		for rows.Next() {
			var c CallResponse
			if err := rows.Scan(&c.ID, &c.TenantID, &c.MeetingURL, &c.BotID, &c.State, &c.CreatedAt); err != nil {
				continue
			}
			calls = append(calls, c)
		}
		_ = tx.Commit(r.Context())
		if calls == nil {
			calls = []CallResponse{}
		}
		writeJSON(w, http.StatusOK, calls)
	}
}

// StopCall handles POST /api/v1/calls/{callID}/stop.
func StopCall(cfg *config.Config, pool *pgxpool.Pool) http.HandlerFunc {
	recallClient := recall.NewClient(cfg.RecallAPIKey, cfg.RecallRegion)

	return func(w http.ResponseWriter, r *http.Request) {
		claims := middleware.Claims(r.Context())
		if claims == nil {
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}
		parts := strings.Split(strings.TrimSuffix(r.URL.Path, "/stop"), "/")
		callID := parts[len(parts)-1]
		if callID == "" {
			http.Error(w, "call_id required", http.StatusBadRequest)
			return
		}
		ctx := r.Context()

		tx, _ := db.BeginTenantTx(ctx, pool, claims.TenantID)
		var botID string
		_ = tx.QueryRow(ctx,
			`SELECT COALESCE(external_id,'') FROM calls WHERE id=$1::uuid`, callID,
		).Scan(&botID)
		_, _ = tx.Exec(ctx, `UPDATE calls SET state='ended', ended_at=NOW() WHERE id=$1::uuid`, callID)
		_ = tx.Commit(ctx)

		if botID != "" && cfg.RecallAPIKey != "" {
			_ = recallClient.StopBot(ctx, botID)
		}
		_ = stopCallOnCoach(ctx, cfg.CoachInternalURL, callID)
		writeJSON(w, http.StatusOK, map[string]string{"status": "stopped"})
	}
}

func registerCallWithCoach(ctx context.Context, coachURL, callID, tenantID, botID, playbookContent, playbookVersion string) error {
	body, _ := json.Marshal(map[string]string{
		"tenant_id":        tenantID,
		"bot_id":           botID,
		"playbook_content": playbookContent,
		"playbook_version": playbookVersion,
	})
	req, err := http.NewRequestWithContext(ctx, http.MethodPost,
		fmt.Sprintf("%s/calls/%s/start", coachURL, callID),
		bytes.NewReader(body),
	)
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	client := &http.Client{Timeout: 5 * time.Second}
	resp, err := client.Do(req)
	if err != nil {
		slog.Warn("coach register call failed — coach may not be running", "err", err)
		return err
	}
	defer resp.Body.Close()
	io.ReadAll(resp.Body) //nolint:errcheck
	return nil
}

func stopCallOnCoach(ctx context.Context, coachURL, callID string) error {
	req, err := http.NewRequestWithContext(ctx, http.MethodPost,
		fmt.Sprintf("%s/calls/%s/stop", coachURL, callID), nil,
	)
	if err != nil {
		return err
	}
	client := &http.Client{Timeout: 5 * time.Second}
	resp, err := client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	io.ReadAll(resp.Body) //nolint:errcheck
	return nil
}

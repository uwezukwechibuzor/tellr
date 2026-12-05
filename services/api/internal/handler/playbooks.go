package handler

import (
	"context"
	"encoding/json"
	"log/slog"
	"net/http"
	"strings"

	"github.com/go-chi/chi/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	nats "github.com/nats-io/nats.go"
	"github.com/tellr-ai/tellr/api/internal/db"
	"github.com/tellr-ai/tellr/api/internal/middleware"
)

// PlaybookResponse is the JSON shape returned by all playbook endpoints.
type PlaybookResponse struct {
	ID        string `json:"id"`
	TenantID  string `json:"tenant_id"`
	Name      string `json:"name"`
	Version   int    `json:"version"`
	Active    bool   `json:"active"`
	Content   string `json:"content"`
	CreatedAt string `json:"created_at"`
	UpdatedAt string `json:"updated_at"`
}

// ListPlaybooks handles GET /api/v1/playbooks.
func ListPlaybooks(pool *pgxpool.Pool) http.HandlerFunc {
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

		rows, err := tx.Query(r.Context(), `
			SELECT id::text, tenant_id::text, name, version, active, content,
			       to_char(created_at,'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
			       to_char(updated_at,'YYYY-MM-DD"T"HH24:MI:SS"Z"')
			FROM playbooks ORDER BY active DESC, created_at DESC LIMIT 50`)
		if err != nil {
			slog.Error("playbooks: list", "err", err)
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		defer rows.Close()

		var playbooks []PlaybookResponse
		for rows.Next() {
			var p PlaybookResponse
			if err := rows.Scan(&p.ID, &p.TenantID, &p.Name, &p.Version, &p.Active,
				&p.Content, &p.CreatedAt, &p.UpdatedAt); err != nil {
				continue
			}
			playbooks = append(playbooks, p)
		}
		_ = tx.Commit(r.Context())
		if playbooks == nil {
			playbooks = []PlaybookResponse{}
		}
		writeJSON(w, http.StatusOK, playbooks)
	}
}

// GetPlaybook handles GET /api/v1/playbooks/{id}.
func GetPlaybook(pool *pgxpool.Pool) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		claims := middleware.Claims(r.Context())
		if claims == nil {
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}
		id := chi.URLParam(r, "id")
		if id == "" {
			http.Error(w, "id required", http.StatusBadRequest)
			return
		}
		tx, err := db.BeginTenantTx(r.Context(), pool, claims.TenantID)
		if err != nil {
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		defer tx.Rollback(r.Context()) //nolint:errcheck

		var p PlaybookResponse
		err = tx.QueryRow(r.Context(), `
			SELECT id::text, tenant_id::text, name, version, active, content,
			       to_char(created_at,'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
			       to_char(updated_at,'YYYY-MM-DD"T"HH24:MI:SS"Z"')
			FROM playbooks WHERE id = $1::uuid`, id,
		).Scan(&p.ID, &p.TenantID, &p.Name, &p.Version, &p.Active,
			&p.Content, &p.CreatedAt, &p.UpdatedAt)
		if err != nil {
			http.Error(w, "not found", http.StatusNotFound)
			return
		}
		_ = tx.Commit(r.Context())
		writeJSON(w, http.StatusOK, p)
	}
}

// CreatePlaybook handles POST /api/v1/playbooks.
// Body: {"name":"...", "content":"..."}
func CreatePlaybook(pool *pgxpool.Pool, nc *nats.Conn) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		claims := middleware.Claims(r.Context())
		if claims == nil {
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}
		var body struct {
			Name    string `json:"name"`
			Content string `json:"content"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil || strings.TrimSpace(body.Name) == "" || strings.TrimSpace(body.Content) == "" {
			http.Error(w, "name and content are required", http.StatusBadRequest)
			return
		}

		tx, err := db.BeginTenantTx(r.Context(), pool, claims.TenantID)
		if err != nil {
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		defer tx.Rollback(r.Context()) //nolint:errcheck

		var p PlaybookResponse
		err = tx.QueryRow(r.Context(), `
			INSERT INTO playbooks (tenant_id, name, content)
			VALUES ($1::uuid, $2, $3)
			RETURNING id::text, tenant_id::text, name, version, active, content,
			          to_char(created_at,'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
			          to_char(updated_at,'YYYY-MM-DD"T"HH24:MI:SS"Z"')`,
			claims.TenantID, body.Name, body.Content,
		).Scan(&p.ID, &p.TenantID, &p.Name, &p.Version, &p.Active,
			&p.Content, &p.CreatedAt, &p.UpdatedAt)
		if err != nil {
			slog.Error("playbooks: insert", "err", err)
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		if err := tx.Commit(r.Context()); err != nil {
			http.Error(w, "db commit error", http.StatusInternalServerError)
			return
		}

		publishPlaybookUpdated(nc, p.ID, p.TenantID, p.Content)
		writeJSON(w, http.StatusCreated, p)
	}
}

// UpdatePlaybook handles PUT /api/v1/playbooks/{id}.
// Body: {"name":"...", "content":"..."}  (both optional — omit to keep existing)
func UpdatePlaybook(pool *pgxpool.Pool, nc *nats.Conn) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		claims := middleware.Claims(r.Context())
		if claims == nil {
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}
		id := chi.URLParam(r, "id")
		if id == "" {
			http.Error(w, "id required", http.StatusBadRequest)
			return
		}
		var body struct {
			Name    *string `json:"name"`
			Content *string `json:"content"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			http.Error(w, "invalid body", http.StatusBadRequest)
			return
		}

		tx, err := db.BeginTenantTx(r.Context(), pool, claims.TenantID)
		if err != nil {
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		defer tx.Rollback(r.Context()) //nolint:errcheck

		var p PlaybookResponse
		err = tx.QueryRow(r.Context(), `
			UPDATE playbooks
			SET name    = COALESCE($2, name),
			    content = COALESCE($3, content),
			    version = version + 1
			WHERE id = $1::uuid
			RETURNING id::text, tenant_id::text, name, version, active, content,
			          to_char(created_at,'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
			          to_char(updated_at,'YYYY-MM-DD"T"HH24:MI:SS"Z"')`,
			id, body.Name, body.Content,
		).Scan(&p.ID, &p.TenantID, &p.Name, &p.Version, &p.Active,
			&p.Content, &p.CreatedAt, &p.UpdatedAt)
		if err != nil {
			slog.Error("playbooks: update", "err", err)
			http.Error(w, "not found or db error", http.StatusNotFound)
			return
		}
		if err := tx.Commit(r.Context()); err != nil {
			http.Error(w, "db commit error", http.StatusInternalServerError)
			return
		}

		publishPlaybookUpdated(nc, p.ID, p.TenantID, p.Content)
		writeJSON(w, http.StatusOK, p)
	}
}

// DeletePlaybook handles DELETE /api/v1/playbooks/{id}.
func DeletePlaybook(pool *pgxpool.Pool) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		claims := middleware.Claims(r.Context())
		if claims == nil {
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}
		id := chi.URLParam(r, "id")
		if id == "" {
			http.Error(w, "id required", http.StatusBadRequest)
			return
		}
		tx, err := db.BeginTenantTx(r.Context(), pool, claims.TenantID)
		if err != nil {
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		defer tx.Rollback(r.Context()) //nolint:errcheck

		ct, err := tx.Exec(r.Context(), `DELETE FROM playbooks WHERE id = $1::uuid`, id)
		if err != nil || ct.RowsAffected() == 0 {
			http.Error(w, "not found", http.StatusNotFound)
			return
		}
		_ = tx.Commit(r.Context())
		writeJSON(w, http.StatusOK, map[string]string{"status": "deleted"})
	}
}

// ActivatePlaybook handles POST /api/v1/playbooks/{id}/activate.
// Sets this playbook as the active one for the tenant (deactivates all others).
func ActivatePlaybook(pool *pgxpool.Pool) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		claims := middleware.Claims(r.Context())
		if claims == nil {
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}
		id := chi.URLParam(r, "id")
		if id == "" {
			http.Error(w, "id required", http.StatusBadRequest)
			return
		}
		tx, err := db.BeginTenantTx(r.Context(), pool, claims.TenantID)
		if err != nil {
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		defer tx.Rollback(r.Context()) //nolint:errcheck

		// Deactivate all, then activate the target — single transaction keeps it atomic.
		if _, err := tx.Exec(r.Context(),
			`UPDATE playbooks SET active = false WHERE tenant_id = $1::uuid`, claims.TenantID,
		); err != nil {
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		ct, err := tx.Exec(r.Context(),
			`UPDATE playbooks SET active = true WHERE id = $1::uuid`, id,
		)
		if err != nil || ct.RowsAffected() == 0 {
			http.Error(w, "not found", http.StatusNotFound)
			return
		}
		if err := tx.Commit(r.Context()); err != nil {
			http.Error(w, "db commit error", http.StatusInternalServerError)
			return
		}
		writeJSON(w, http.StatusOK, map[string]string{"status": "activated", "id": id})
	}
}

// GetActivePlaybook fetches the active playbook content for a tenant.
// Returns empty strings if none is set — callers fall back to the default playbook.
func GetActivePlaybook(pool *pgxpool.Pool, tenantID string) (content, version string) {
	ctx := context.Background()
	tx, err := db.BeginTenantTx(ctx, pool, tenantID)
	if err != nil {
		return "", ""
	}
	defer tx.Rollback(ctx) //nolint:errcheck
	_ = tx.QueryRow(ctx,
		`SELECT content, version::text FROM playbooks WHERE active = true LIMIT 1`,
	).Scan(&content, &version)
	_ = tx.Commit(ctx)
	return content, version
}

func publishPlaybookUpdated(nc *nats.Conn, playbookID, tenantID, content string) {
	if nc == nil {
		return
	}
	payload, _ := json.Marshal(map[string]string{
		"playbook_id": playbookID,
		"tenant_id":   tenantID,
		"content":     content,
	})
	if err := nc.Publish("playbooks.updated", payload); err != nil {
		slog.Warn("NATS publish playbooks.updated failed", "err", err)
	}
}

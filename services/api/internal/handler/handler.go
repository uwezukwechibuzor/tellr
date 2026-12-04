// Package handler contains HTTP handlers for the Tellr API.
package handler

import (
	"encoding/json"
	"net/http"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/tellr-ai/tellr/api/internal/auth"
	"github.com/tellr-ai/tellr/api/internal/db"
	"github.com/tellr-ai/tellr/api/internal/middleware"
)

// Health is the GET /health endpoint — no auth required.
func Health(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{
		"status": "ok",
		"time":   time.Now().UTC().Format(time.RFC3339),
	})
}

// IssueToken is a dev-only endpoint: POST /auth/token with JSON body
// {"tenant_id":"..","user_id":"..","role":"rep"} → returns a signed JWT.
// In production this endpoint is replaced by the OIDC callback flow.
func IssueToken(authSvc *auth.Service) http.HandlerFunc {
	type req struct {
		TenantID string `json:"tenant_id"`
		UserID   string `json:"user_id"`
		Role     string `json:"role"`
	}
	return func(w http.ResponseWriter, r *http.Request) {
		var body req
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil || body.TenantID == "" || body.UserID == "" {
			http.Error(w, "invalid request body", http.StatusBadRequest)
			return
		}
		if body.Role == "" {
			body.Role = "rep"
		}
		token, err := authSvc.Issue(body.TenantID, body.UserID, body.Role, "api")
		if err != nil {
			http.Error(w, "token issue failed", http.StatusInternalServerError)
			return
		}
		writeJSON(w, http.StatusOK, map[string]string{"token": token})
	}
}

// GetMe returns the caller's tenant/user identity from their JWT claims.
func GetMe(w http.ResponseWriter, r *http.Request) {
	claims := middleware.Claims(r.Context())
	if claims == nil {
		http.Error(w, "unauthorized", http.StatusUnauthorized)
		return
	}
	writeJSON(w, http.StatusOK, map[string]string{
		"tenant_id": claims.TenantID,
		"user_id":   claims.UserID,
		"role":      claims.Role,
		"scope":     claims.Scope,
	})
}

// ListTenantTables returns the names of RLS-enabled tables (used by gate tests).
func ListTenantTables(pool *pgxpool.Pool) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		claims := middleware.Claims(r.Context())
		if claims == nil || claims.Role != "admin" {
			http.Error(w, "forbidden", http.StatusForbidden)
			return
		}
		tx, err := db.BeginTenantTx(r.Context(), pool, claims.TenantID)
		if err != nil {
			http.Error(w, "db error", http.StatusInternalServerError)
			return
		}
		defer tx.Rollback(r.Context()) //nolint:errcheck

		rows, err := tx.Query(r.Context(), `
			SELECT tablename FROM pg_tables
			WHERE schemaname = 'public'
			ORDER BY tablename`)
		if err != nil {
			http.Error(w, "query error", http.StatusInternalServerError)
			return
		}
		defer rows.Close()

		var tables []string
		for rows.Next() {
			var t string
			if err := rows.Scan(&t); err == nil {
				tables = append(tables, t)
			}
		}
		writeJSON(w, http.StatusOK, map[string]any{"tables": tables})
	}
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

package main

import (
	"context"
	"flag"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/go-chi/chi/v5"
	chimw "github.com/go-chi/chi/v5/middleware"
	nats "github.com/nats-io/nats.go"
	"github.com/tellr-ai/tellr/api/internal/auth"
	"github.com/tellr-ai/tellr/api/internal/config"
	"github.com/tellr-ai/tellr/api/internal/db"
	"github.com/tellr-ai/tellr/api/internal/handler"
	"github.com/tellr-ai/tellr/api/internal/middleware"
)

func main() {
	migrateOnly := flag.Bool("migrate", false, "run migrations and exit")
	flag.Parse()

	cfg, err := config.Load()
	if err != nil {
		slog.Error("config", "err", err)
		os.Exit(1)
	}

	slog.SetDefault(slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{
		Level: slog.LevelInfo,
	})))

	if err := db.Migrate(cfg.DatabaseURL); err != nil {
		slog.Error("migration failed", "err", err)
		os.Exit(1)
	}
	slog.Info("migrations ok")

	if *migrateOnly {
		return
	}

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	pool, err := db.Connect(ctx, cfg.DatabaseURL)
	cancel()
	if err != nil {
		slog.Error("db connect", "err", err)
		os.Exit(1)
	}
	defer pool.Close()

	// NATS — optional; playbook embedding still works via DB even without NATS.
	var nc *nats.Conn
	if nc2, err := nats.Connect(cfg.NATSUrl); err != nil {
		slog.Warn("NATS not reachable — playbook embed events disabled", "url", cfg.NATSUrl)
	} else {
		nc = nc2
		defer nc.Close()
	}

	authSvc := auth.NewService(cfg.JWTSecret)

	r := chi.NewRouter()
	r.Use(chimw.Recoverer)
	r.Use(middleware.RequestLogger)
	r.Use(middleware.CORS)

	r.Get("/health", handler.Health)

	// Dev-only token endpoint — disabled when ENV != dev.
	if cfg.Env == "dev" {
		r.Post("/auth/token", handler.IssueToken(authSvc))
	}

	// Recall.ai webhooks — no auth, signature verified inside handler.
	r.Post("/webhooks/recall", handler.RecallWebhook(cfg, pool))

	r.Group(func(r chi.Router) {
		r.Use(middleware.Authenticate(authSvc))
		r.Get("/api/v1/me", handler.GetMe)
		r.Get("/api/v1/admin/tables", handler.ListTenantTables(pool))

		// Calls
		r.Post("/api/v1/calls", handler.CreateCall(cfg, pool))
		r.Get("/api/v1/calls", handler.ListCalls(pool))
		r.Post("/api/v1/calls/{callID}/stop", handler.StopCall(cfg, pool))

		// Playbooks
		r.Get("/api/v1/playbooks", handler.ListPlaybooks(pool))
		r.Post("/api/v1/playbooks", handler.CreatePlaybook(pool, nc))
		r.Get("/api/v1/playbooks/{id}", handler.GetPlaybook(pool))
		r.Put("/api/v1/playbooks/{id}", handler.UpdatePlaybook(pool, nc))
		r.Delete("/api/v1/playbooks/{id}", handler.DeletePlaybook(pool))
		r.Post("/api/v1/playbooks/{id}/activate", handler.ActivatePlaybook(pool))
	})

	srv := &http.Server{
		Addr:         fmt.Sprintf(":%s", cfg.Port),
		Handler:      r,
		ReadTimeout:  10 * time.Second,
		WriteTimeout: 30 * time.Second,
		IdleTimeout:  60 * time.Second,
	}

	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)

	go func() {
		slog.Info("api listening", "addr", srv.Addr)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			slog.Error("server error", "err", err)
			os.Exit(1)
		}
	}()

	<-quit
	slog.Info("shutting down")
	ctx, cancel = context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	_ = srv.Shutdown(ctx)
}

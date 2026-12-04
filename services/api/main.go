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

	authSvc := auth.NewService(cfg.JWTSecret)

	r := chi.NewRouter()
	r.Use(chimw.Recoverer)
	r.Use(middleware.RequestLogger)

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

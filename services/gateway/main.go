// Package main — Tellr gateway service.
// Accepts WebSocket connections from the Chrome extension, verifies call-scoped
// JWTs, and streams tips from the Redis stream to connected clients.
package main

import (
	"context"
	"encoding/json"
	"log/slog"
	"net"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/tellr-ai/tellr/gateway/internal/auth"
	"github.com/tellr-ai/tellr/gateway/internal/config"
	"github.com/tellr-ai/tellr/gateway/internal/ws"
)

func main() {
	cfg := config.Load()

	authSvc := auth.NewService(cfg.JWTSecret)

	stream, err := ws.NewRedisStream(cfg.RedisURL)
	if err != nil {
		slog.Error("failed to create redis stream", "err", err)
		os.Exit(1)
	}
	defer stream.Close()

	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", healthHandler)
	mux.Handle("GET /ws", ws.NewHandler(authSvc, stream))

	srv := &http.Server{
		Addr:         net.JoinHostPort("", cfg.Port),
		Handler:      mux,
		ReadTimeout:  10 * time.Second,
		WriteTimeout: 0, // streaming: no write deadline
		IdleTimeout:  120 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
	defer stop()

	go func() {
		slog.Info("gateway listening", "port", cfg.Port)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			slog.Error("server error", "err", err)
			os.Exit(1)
		}
	}()

	<-ctx.Done()
	slog.Info("shutting down gateway")
	shutCtx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	if err := srv.Shutdown(shutCtx); err != nil {
		slog.Error("shutdown error", "err", err)
	}
}

func healthHandler(w http.ResponseWriter, _ *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]string{"status": "ok", "service": "gateway"})
}

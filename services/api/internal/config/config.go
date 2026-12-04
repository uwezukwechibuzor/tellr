package config

import (
	"fmt"
	"os"
	"strconv"
)

type Config struct {
	Port        string
	DatabaseURL string
	JWTSecret   string
	Env         string // dev | staging | prod
	// Recall.ai
	RecallAPIKey  string
	RecallRegion  string // e.g. "us-east-1"
	RecallBotName string
	// Coach service (internal URL for call registration, public WS URL for Recall)
	CoachInternalURL string // e.g. http://coach:8000
	CoachPublicWSURL string // e.g. wss://my-ngrok-url.ngrok.io  (must be public for Recall.ai)
	// NATS
	NATSUrl string
}

func Load() (*Config, error) {
	c := &Config{
		Port:             getenv("API_PORT", "8080"),
		DatabaseURL:      getenv("POSTGRES_DSN", "postgresql://tellr:tellr@localhost:5433/tellr"),
		JWTSecret:        getenv("API_JWT_SECRET", "dev-secret-change-in-prod"),
		Env:              getenv("ENV", "dev"),
		RecallAPIKey:     getenv("RECALL_API_KEY", ""),
		RecallRegion:     getenv("RECALL_REGION", "us-east-1"),
		RecallBotName:    getenv("RECALL_BOT_NAME", "Tellr Coach"),
		CoachInternalURL: getenv("COACH_INTERNAL_URL", "http://localhost:8000"),
		CoachPublicWSURL: getenv("COACH_PUBLIC_WS_URL", ""),
		NATSUrl:          getenv("NATS_URL", "nats://localhost:4222"),
	}
	if c.DatabaseURL == "" {
		return nil, fmt.Errorf("POSTGRES_DSN is required")
	}
	if len(c.JWTSecret) < 16 {
		return nil, fmt.Errorf("API_JWT_SECRET must be at least 16 characters")
	}
	return c, nil
}

func getenv(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func GetenvInt(key string, fallback int) int {
	if v := os.Getenv(key); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return fallback
}

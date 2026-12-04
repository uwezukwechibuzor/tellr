package config

import (
	"fmt"
	"os"
	"strconv"
)

type Config struct {
	Port       string
	DatabaseURL string
	JWTSecret  string
	Env        string // dev | staging | prod
}

func Load() (*Config, error) {
	c := &Config{
		Port:        getenv("API_PORT", "8080"),
		DatabaseURL: getenv("POSTGRES_DSN", "postgresql://tellr:tellr@localhost:5433/tellr"),
		JWTSecret:   getenv("API_JWT_SECRET", "dev-secret-change-in-prod"),
		Env:         getenv("ENV", "dev"),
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

// Package config loads gateway configuration from environment variables.
package config

import "os"

// Config holds all runtime configuration for the gateway.
type Config struct {
	Port      string // GATEWAY_PORT (default "8081")
	JWTSecret string // GATEWAY_JWT_SECRET
	RedisURL  string // GATEWAY_REDIS_URL
}

// Load reads configuration from the environment.
func Load() Config {
	return Config{
		Port:      envOr("GATEWAY_PORT", "8081"),
		JWTSecret: envOr("GATEWAY_JWT_SECRET", "dev-secret-change-in-production"),
		RedisURL:  envOr("GATEWAY_REDIS_URL", "redis://localhost:6379"),
	}
}

func envOr(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

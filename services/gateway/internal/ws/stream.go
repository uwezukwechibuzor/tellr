// Package ws provides the WebSocket handler and Redis stream reader for tip fan-out.
package ws

import "context"

// TipEntry is a single tip from the Redis stream.
type TipEntry struct {
	ID     string            // Redis stream ID, e.g. "1704067200000-0"
	Fields map[string]string // stream field → value pairs
}

// TipStream reads from a Redis stream for one call.
// The interface is separated for unit-test injection.
type TipStream interface {
	// ReadOnce blocks up to blockDuration and returns new entries after lastID.
	// Returns the new lastID to pass on the next call. If the context is cancelled,
	// returns an empty slice and the original lastID with no error.
	ReadOnce(ctx context.Context, tenantID, callID, lastID string) ([]TipEntry, string, error)
}

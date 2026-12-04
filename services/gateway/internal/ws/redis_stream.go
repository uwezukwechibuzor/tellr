package ws

import (
	"context"
	"fmt"
	"time"

	"github.com/redis/go-redis/v9"
)

// RedisStream implements TipStream using a real Redis client.
type RedisStream struct {
	rdb *redis.Client
}

// NewRedisStream creates a stream reader from a parsed Redis URL.
func NewRedisStream(redisURL string) (*RedisStream, error) {
	opts, err := redis.ParseURL(redisURL)
	if err != nil {
		return nil, fmt.Errorf("parse redis url: %w", err)
	}
	return &RedisStream{rdb: redis.NewClient(opts)}, nil
}

// Close releases the Redis connection pool.
func (r *RedisStream) Close() error {
	return r.rdb.Close()
}

// ReadOnce reads up to 100 tip entries from the stream, blocking for up to 2s.
// The stream key format: t:{tenant_id}:call:{call_id}:tips
func (r *RedisStream) ReadOnce(ctx context.Context, tenantID, callID, lastID string) ([]TipEntry, string, error) {
	key := fmt.Sprintf("t:%s:call:%s:tips", tenantID, callID)
	res, err := r.rdb.XRead(ctx, &redis.XReadArgs{
		Streams: []string{key, lastID},
		Count:   100,
		Block:   2 * time.Second,
	}).Result()
	if err == redis.Nil || err == context.Canceled || err == context.DeadlineExceeded {
		return nil, lastID, nil
	}
	if err != nil {
		return nil, lastID, fmt.Errorf("xread: %w", err)
	}

	var entries []TipEntry
	newLastID := lastID
	for _, stream := range res {
		for _, msg := range stream.Messages {
			fields := make(map[string]string, len(msg.Values))
			for k, v := range msg.Values {
				if s, ok := v.(string); ok {
					fields[k] = s
				}
			}
			entries = append(entries, TipEntry{ID: msg.ID, Fields: fields})
			newLastID = msg.ID
		}
	}
	return entries, newLastID, nil
}

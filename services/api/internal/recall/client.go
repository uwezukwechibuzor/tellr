// Package recall provides a minimal Recall.ai REST API client.
// Ref: https://docs.recall.ai/reference/bot_create
// Ref: https://docs.recall.ai/docs/how-to-get-mixed-audio-real-time
package recall

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"time"
)

const apiVersion = "v1"

// Client is a Recall.ai REST API client.
type Client struct {
	apiKey     string
	region     string // e.g. "us-east-1"
	httpClient *http.Client
}

// NewClient creates a Recall.ai client for the given region.
func NewClient(apiKey, region string) *Client {
	return &Client{
		apiKey: apiKey,
		region: region,
		httpClient: &http.Client{
			Timeout: 15 * time.Second,
		},
	}
}

func (c *Client) baseURL() string {
	return fmt.Sprintf("https://%s.recall.ai/api/%s", c.region, apiVersion)
}

// CreateBotRequest is the body for POST /bot.
// Ref: https://docs.recall.ai/reference/bot_create
type CreateBotRequest struct {
	MeetingURL string `json:"meeting_url"`
	BotName    string `json:"bot_name,omitempty"`
	// RecordingConfig enables real-time audio streaming.
	RecordingConfig *RecordingConfig `json:"recording_config,omitempty"`
}

// RecordingConfig enables real-time mixed audio and configures delivery endpoints.
type RecordingConfig struct {
	AudioMixedRaw     *AudioMixedRaw     `json:"audio_mixed_raw,omitempty"`
	RealtimeEndpoints []RealtimeEndpoint `json:"realtime_endpoints,omitempty"`
}

// AudioMixedRaw enables raw PCM mixed audio capture (required for audio streaming).
type AudioMixedRaw struct{}

// RealtimeEndpoint configures where Recall.ai should push real-time events.
// For audio streaming: type="websocket", url=wss://coach-service/ws/audio/{call_id}
type RealtimeEndpoint struct {
	Type   string   `json:"type"`   // "websocket" | "webhook"
	URL    string   `json:"url"`
	Events []string `json:"events"` // e.g. ["audio_mixed_raw.data"]
}

// Bot is the response from POST /bot and GET /bot/{id}.
type Bot struct {
	ID          string `json:"id"`
	MeetingURL  string `json:"meeting_url"`
	StatusCode  string `json:"status_code,omitempty"`
}

// CreateBot dispatches a Recall.ai bot to the given meeting URL.
// The bot will stream mixed audio to wsURL/ws/audio/{callID}.
func (c *Client) CreateBot(ctx context.Context, req CreateBotRequest) (*Bot, error) {
	body, err := json.Marshal(req)
	if err != nil {
		return nil, fmt.Errorf("recall: marshal: %w", err)
	}

	httpReq, err := http.NewRequestWithContext(
		ctx, http.MethodPost, c.baseURL()+"/bot/", bytes.NewReader(body),
	)
	if err != nil {
		return nil, fmt.Errorf("recall: new request: %w", err)
	}
	httpReq.Header.Set("Authorization", c.apiKey)
	httpReq.Header.Set("Content-Type", "application/json")

	resp, err := c.httpClient.Do(httpReq)
	if err != nil {
		return nil, fmt.Errorf("recall: post /bot: %w", err)
	}
	defer resp.Body.Close()

	respBody, _ := io.ReadAll(resp.Body)
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return nil, fmt.Errorf("recall: post /bot status %d: %s", resp.StatusCode, string(respBody))
	}

	var bot Bot
	if err := json.Unmarshal(respBody, &bot); err != nil {
		return nil, fmt.Errorf("recall: unmarshal bot: %w", err)
	}
	return &bot, nil
}

// StopBot removes the bot from a meeting.
func (c *Client) StopBot(ctx context.Context, botID string) error {
	url := fmt.Sprintf("%s/bot/%s/leave_call/", c.baseURL(), botID)
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, url, nil)
	if err != nil {
		return fmt.Errorf("recall: stop bot req: %w", err)
	}
	req.Header.Set("Authorization", c.apiKey)
	resp, err := c.httpClient.Do(req)
	if err != nil {
		return fmt.Errorf("recall: stop bot: %w", err)
	}
	defer resp.Body.Close()
	return nil
}

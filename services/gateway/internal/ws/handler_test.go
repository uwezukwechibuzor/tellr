package ws_test

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"
	"github.com/tellr-ai/tellr/gateway/internal/auth"
	"github.com/tellr-ai/tellr/gateway/internal/ws"
	wslib "nhooyr.io/websocket"
	"nhooyr.io/websocket/wsjson"
)

const testSecret = "test-secret-32-bytes-long-enough!"

func issueToken(t *testing.T, tenantID, userID, scope string, ttl time.Duration) string {
	t.Helper()
	now := time.Now()
	claims := jwt.MapClaims{
		"tid":   tenantID,
		"uid":   userID,
		"scope": scope,
		"role":  "rep",
		"iss":   "tellr-api",
		"iat":   now.Unix(),
		"exp":   now.Add(ttl).Unix(),
	}
	tok := jwt.NewWithClaims(jwt.SigningMethodHS256, claims)
	str, err := tok.SignedString([]byte(testSecret))
	if err != nil {
		t.Fatalf("sign token: %v", err)
	}
	return str
}

// fakeTipStream returns a preset sequence of entries then blocks forever.
type fakeTipStream struct {
	entries []ws.TipEntry
	sent    bool
}

func (f *fakeTipStream) ReadOnce(ctx context.Context, _, _, lastID string) ([]ws.TipEntry, string, error) {
	if !f.sent && len(f.entries) > 0 {
		f.sent = true
		last := f.entries[len(f.entries)-1].ID
		return f.entries, last, nil
	}
	// Block until context cancelled (simulates XREAD blocking)
	<-ctx.Done()
	return nil, lastID, nil
}

func TestHandler_ValidTokenConnects(t *testing.T) {
	authSvc := auth.NewService(testSecret)
	stream := &fakeTipStream{}
	h := ws.NewHandler(authSvc, stream)

	srv := httptest.NewServer(h)
	defer srv.Close()

	token := issueToken(t, "t1", "u1", "call:c1", 15*time.Minute)
	wsURL := "ws" + strings.TrimPrefix(srv.URL, "http") + "/ws?token=" + token + "&call_id=c1"

	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()

	conn, _, err := wslib.Dial(ctx, wsURL, nil)
	if err != nil {
		t.Fatalf("dial: %v", err)
	}
	conn.CloseNow()
}

func TestHandler_InvalidTokenRejects(t *testing.T) {
	authSvc := auth.NewService(testSecret)
	stream := &fakeTipStream{}
	h := ws.NewHandler(authSvc, stream)

	srv := httptest.NewServer(h)
	defer srv.Close()

	wsURL := "ws" + strings.TrimPrefix(srv.URL, "http") + "/ws?token=not-a-valid-token&call_id=c1"

	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()

	_, resp, err := wslib.Dial(ctx, wsURL, nil)
	if err == nil {
		t.Fatal("expected error for invalid token, got nil")
	}
	if resp == nil || resp.StatusCode != http.StatusUnauthorized {
		t.Errorf("expected 401, got %v", resp)
	}
}

func TestHandler_WrongScopeRejects(t *testing.T) {
	authSvc := auth.NewService(testSecret)
	stream := &fakeTipStream{}
	h := ws.NewHandler(authSvc, stream)

	srv := httptest.NewServer(h)
	defer srv.Close()

	// Token scoped to call:other, but connecting to call:c1
	token := issueToken(t, "t1", "u1", "call:other", 15*time.Minute)
	wsURL := "ws" + strings.TrimPrefix(srv.URL, "http") + "/ws?token=" + token + "&call_id=c1"

	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()

	_, resp, err := wslib.Dial(ctx, wsURL, nil)
	if err == nil {
		t.Fatal("expected error for wrong scope, got nil")
	}
	if resp == nil || resp.StatusCode != http.StatusForbidden {
		t.Errorf("expected 403, got %v", resp)
	}
}

func TestHandler_ApiScopeAllowsAnyCall(t *testing.T) {
	authSvc := auth.NewService(testSecret)
	stream := &fakeTipStream{}
	h := ws.NewHandler(authSvc, stream)

	srv := httptest.NewServer(h)
	defer srv.Close()

	token := issueToken(t, "t1", "u1", "api", 15*time.Minute)
	wsURL := "ws" + strings.TrimPrefix(srv.URL, "http") + "/ws?token=" + token + "&call_id=any-call"

	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()

	conn, _, err := wslib.Dial(ctx, wsURL, nil)
	if err != nil {
		t.Fatalf("dial: %v", err)
	}
	conn.CloseNow()
}

func TestHandler_TipDeliveredToClient(t *testing.T) {
	authSvc := auth.NewService(testSecret)
	tipPayload := `{"id":"tip1","call_id":"c1","tip":"Highlight the ROI."}`
	stream := &fakeTipStream{
		entries: []ws.TipEntry{
			{ID: "1-0", Fields: map[string]string{"data": tipPayload}},
		},
	}
	h := ws.NewHandler(authSvc, stream)

	srv := httptest.NewServer(h)
	defer srv.Close()

	token := issueToken(t, "t1", "u1", "call:c1", 15*time.Minute)
	wsURL := "ws" + strings.TrimPrefix(srv.URL, "http") + "/ws?token=" + token + "&call_id=c1"

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	conn, _, err := wslib.Dial(ctx, wsURL, nil)
	if err != nil {
		t.Fatalf("dial: %v", err)
	}
	defer conn.CloseNow()

	var msg map[string]any
	if err := wsjson.Read(ctx, conn, &msg); err != nil {
		t.Fatalf("read tip: %v", err)
	}

	data, _ := json.Marshal(msg)
	if !strings.Contains(string(data), "Highlight the ROI.") {
		t.Errorf("unexpected tip content: %s", data)
	}
}

func TestHandler_MissingCallIDRejects(t *testing.T) {
	authSvc := auth.NewService(testSecret)
	h := ws.NewHandler(authSvc, &fakeTipStream{})

	srv := httptest.NewServer(h)
	defer srv.Close()

	token := issueToken(t, "t1", "u1", "call:c1", 15*time.Minute)
	wsURL := "ws" + strings.TrimPrefix(srv.URL, "http") + "/ws?token=" + token

	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()

	_, resp, err := wslib.Dial(ctx, wsURL, nil)
	if err == nil {
		t.Fatal("expected error for missing call_id, got nil")
	}
	if resp == nil || resp.StatusCode != http.StatusBadRequest {
		t.Errorf("expected 400, got %v", resp)
	}
}

package middleware_test

import (
	"bytes"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/tellr-ai/tellr/api/internal/middleware"
)

func okHandler() http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusOK)
	})
}

func TestLimitBody_UnderLimit(t *testing.T) {
	h := middleware.LimitBody(100)(okHandler())
	body := bytes.Repeat([]byte("a"), 50)
	req := httptest.NewRequest("POST", "/", bytes.NewReader(body))
	req.ContentLength = int64(len(body))
	rr := httptest.NewRecorder()
	h.ServeHTTP(rr, req)
	if rr.Code != http.StatusOK {
		t.Errorf("expected 200, got %d", rr.Code)
	}
}

func TestLimitBody_ExactLimit(t *testing.T) {
	h := middleware.LimitBody(100)(okHandler())
	body := bytes.Repeat([]byte("a"), 100)
	req := httptest.NewRequest("POST", "/", bytes.NewReader(body))
	req.ContentLength = int64(len(body))
	rr := httptest.NewRecorder()
	h.ServeHTTP(rr, req)
	if rr.Code != http.StatusOK {
		t.Errorf("expected 200 at exact limit, got %d", rr.Code)
	}
}

func TestLimitBody_OverLimit_ContentLength(t *testing.T) {
	h := middleware.LimitBody(100)(okHandler())
	body := bytes.Repeat([]byte("a"), 200)
	req := httptest.NewRequest("POST", "/", bytes.NewReader(body))
	req.ContentLength = int64(len(body))
	rr := httptest.NewRecorder()
	h.ServeHTTP(rr, req)
	if rr.Code != http.StatusRequestEntityTooLarge {
		t.Errorf("expected 413, got %d", rr.Code)
	}
}

func TestLimitBody_NoContentLength_PassedThrough(t *testing.T) {
	// Without Content-Length, the middleware wraps with MaxBytesReader
	// but doesn't reject up-front. The handler receives the request.
	h := middleware.LimitBody(100)(okHandler())
	body := bytes.Repeat([]byte("a"), 50)
	req := httptest.NewRequest("POST", "/", bytes.NewReader(body))
	req.ContentLength = -1 // unknown
	rr := httptest.NewRecorder()
	h.ServeHTTP(rr, req)
	if rr.Code != http.StatusOK {
		t.Errorf("expected 200 for unknown-length under-limit body, got %d", rr.Code)
	}
}

func TestLimitBody_GetRequest_NoBodyCheck(t *testing.T) {
	h := middleware.LimitBody(100)(okHandler())
	req := httptest.NewRequest("GET", "/health", nil)
	rr := httptest.NewRecorder()
	h.ServeHTTP(rr, req)
	if rr.Code != http.StatusOK {
		t.Errorf("expected 200 for GET, got %d", rr.Code)
	}
}

func TestLimitBody_CustomLimit(t *testing.T) {
	const limit = 10
	h := middleware.LimitBody(limit)(okHandler())
	body := strings.Repeat("x", limit+1)
	req := httptest.NewRequest("POST", "/", strings.NewReader(body))
	req.ContentLength = int64(len(body))
	rr := httptest.NewRecorder()
	h.ServeHTTP(rr, req)
	if rr.Code != http.StatusRequestEntityTooLarge {
		t.Errorf("expected 413 for body over custom limit, got %d", rr.Code)
	}
}

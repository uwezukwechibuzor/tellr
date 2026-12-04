package webhook_test

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"testing"

	"github.com/tellr-ai/tellr/api/internal/webhook"
)

var (
	testSecret = []byte("test-webhook-secret")
	testBody   = []byte(`{"event":"call.ended","call_id":"c1"}`)
)

func sign(secret, body []byte) []byte {
	mac := hmac.New(sha256.New, secret)
	mac.Write(body)
	return mac.Sum(nil)
}

func TestVerify_ValidBase64Sig(t *testing.T) {
	sig := base64.StdEncoding.EncodeToString(sign(testSecret, testBody))
	if err := webhook.Verify(testSecret, testBody, "v1,"+sig); err != nil {
		t.Fatalf("expected nil, got %v", err)
	}
}

func TestVerify_ValidSvixMultiSig(t *testing.T) {
	sig := base64.StdEncoding.EncodeToString(sign(testSecret, testBody))
	// Svix sends multiple signatures space-separated
	header := "v1,invalidsig v1," + sig
	if err := webhook.Verify(testSecret, testBody, header); err != nil {
		t.Fatalf("expected nil for multi-sig header, got %v", err)
	}
}

func TestVerify_WrongSecret(t *testing.T) {
	sig := base64.StdEncoding.EncodeToString(sign([]byte("wrong-secret"), testBody))
	if err := webhook.Verify(testSecret, testBody, "v1,"+sig); err == nil {
		t.Fatal("expected error for wrong secret, got nil")
	}
}

func TestVerify_TamperedBody(t *testing.T) {
	sig := base64.StdEncoding.EncodeToString(sign(testSecret, testBody))
	tampered := append(testBody, '!')
	if err := webhook.Verify(testSecret, tampered, "v1,"+sig); err == nil {
		t.Fatal("expected error for tampered body, got nil")
	}
}

func TestVerify_EmptyHeader(t *testing.T) {
	if err := webhook.Verify(testSecret, testBody, ""); err == nil {
		t.Fatal("expected error for empty header, got nil")
	}
}

func TestVerify_InvalidBase64(t *testing.T) {
	if err := webhook.Verify(testSecret, testBody, "v1,!!!not-base64!!!"); err == nil {
		t.Fatal("expected error for invalid base64, got nil")
	}
}

func TestVerify_HexFormat(t *testing.T) {
	sig := hex.EncodeToString(sign(testSecret, testBody))
	if err := webhook.Verify(testSecret, testBody, "sha256="+sig); err != nil {
		t.Fatalf("expected nil for hex format, got %v", err)
	}
}

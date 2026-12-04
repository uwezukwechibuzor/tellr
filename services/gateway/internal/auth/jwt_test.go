package auth_test

import (
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"
	"github.com/tellr-ai/tellr/gateway/internal/auth"
)

const testSecret = "test-secret-32-bytes-long-enough!"

func issueToken(t *testing.T, tenantID, userID, scope string, ttl time.Duration) string {
	t.Helper()
	now := time.Now()
	claims := jwt.MapClaims{
		"tid": tenantID,
		"uid": userID,
		"scp": scope, // unused field — real field is "scope"
		"scope": scope,
		"role": "rep",
		"iss": "tellr-api",
		"iat": now.Unix(),
		"exp": now.Add(ttl).Unix(),
	}
	tok := jwt.NewWithClaims(jwt.SigningMethodHS256, claims)
	str, err := tok.SignedString([]byte(testSecret))
	if err != nil {
		t.Fatalf("sign token: %v", err)
	}
	return str
}

func TestVerify_ValidToken(t *testing.T) {
	svc := auth.NewService(testSecret)
	tok := issueToken(t, "tenant-1", "user-1", "call:c1", 15*time.Minute)
	claims, err := svc.Verify(tok)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if claims.TenantID != "tenant-1" {
		t.Errorf("TenantID = %q, want %q", claims.TenantID, "tenant-1")
	}
	if claims.Scope != "call:c1" {
		t.Errorf("Scope = %q, want %q", claims.Scope, "call:c1")
	}
}

func TestVerify_ExpiredToken(t *testing.T) {
	svc := auth.NewService(testSecret)
	tok := issueToken(t, "tenant-1", "user-1", "call:c1", -1*time.Second)
	_, err := svc.Verify(tok)
	if err == nil {
		t.Fatal("expected error for expired token, got nil")
	}
}

func TestVerify_WrongSecret(t *testing.T) {
	svc := auth.NewService("wrong-secret")
	tok := issueToken(t, "tenant-1", "user-1", "call:c1", 15*time.Minute)
	_, err := svc.Verify(tok)
	if err == nil {
		t.Fatal("expected error for wrong secret, got nil")
	}
}

func TestVerify_TamperedSignature(t *testing.T) {
	svc := auth.NewService(testSecret)
	tok := issueToken(t, "tenant-1", "user-1", "call:c1", 15*time.Minute)
	// Modify the middle character of the signature
	parts := make([]byte, len(tok))
	copy(parts, tok)
	tokStr := string(parts)
	for i := len(tokStr) - len(tokStr)/4; i < len(tokStr); i++ {
		if tokStr[i] != '.' {
			b := []byte(tokStr)
			if b[i] == 'X' {
				b[i] = 'Y'
			} else {
				b[i] = 'X'
			}
			tokStr = string(b)
			break
		}
	}
	_, err := svc.Verify(tokStr)
	if err == nil {
		t.Fatal("expected error for tampered token, got nil")
	}
}

func TestVerify_MissingTenantID(t *testing.T) {
	svc := auth.NewService(testSecret)
	now := time.Now()
	claims := jwt.MapClaims{
		"uid":   "user-1",
		"scope": "call:c1",
		"role":  "rep",
		"iss":   "tellr-api",
		"iat":   now.Unix(),
		"exp":   now.Add(15 * time.Minute).Unix(),
	}
	tok := jwt.NewWithClaims(jwt.SigningMethodHS256, claims)
	str, _ := tok.SignedString([]byte(testSecret))
	_, err := svc.Verify(str)
	if err == nil {
		t.Fatal("expected error for missing tenant_id, got nil")
	}
}

func TestScopeAllowsCall(t *testing.T) {
	cases := []struct {
		scope  string
		callID string
		want   bool
	}{
		{"call:abc", "abc", true},
		{"call:abc", "def", false},
		{"api", "anything", true},
		{"", "abc", false},
	}
	for _, c := range cases {
		got := auth.ScopeAllowsCall(c.scope, c.callID)
		if got != c.want {
			t.Errorf("ScopeAllowsCall(%q, %q) = %v, want %v", c.scope, c.callID, got, c.want)
		}
	}
}

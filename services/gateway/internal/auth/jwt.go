// Package auth verifies call-scoped JWTs issued by services/api.
// Ref: services/api/internal/auth/jwt.go (same claims schema, same secret).
package auth

import (
	"fmt"

	"github.com/golang-jwt/jwt/v5"
)

const issuer = "tellr-api"

// Claims mirrors services/api — same token format, same secret.
type Claims struct {
	TenantID string `json:"tid"`
	UserID   string `json:"uid"`
	Role     string `json:"role"`
	// Scope: "api" (admin) or "call:<call_id>" (call-scoped).
	Scope string `json:"scope"`
	jwt.RegisteredClaims
}

// Service verifies tokens signed by services/api.
type Service struct {
	secret []byte
}

// NewService creates a verifier for the given HMAC-SHA256 secret.
func NewService(secret string) *Service {
	return &Service{secret: []byte(secret)}
}

// Verify parses and validates a JWT, returning its claims on success.
func (s *Service) Verify(tokenStr string) (*Claims, error) {
	token, err := jwt.ParseWithClaims(tokenStr, &Claims{}, func(t *jwt.Token) (any, error) {
		if _, ok := t.Method.(*jwt.SigningMethodHMAC); !ok {
			return nil, fmt.Errorf("unexpected signing method: %v", t.Header["alg"])
		}
		return s.secret, nil
	}, jwt.WithIssuer(issuer), jwt.WithExpirationRequired())
	if err != nil {
		return nil, fmt.Errorf("invalid token: %w", err)
	}
	claims, ok := token.Claims.(*Claims)
	if !ok || !token.Valid {
		return nil, fmt.Errorf("invalid token claims")
	}
	if claims.TenantID == "" || claims.UserID == "" {
		return nil, fmt.Errorf("token missing required claims")
	}
	return claims, nil
}

// ScopeAllowsCall reports whether the token scope covers the given call_id.
// Scope "api" is a super-scope; "call:<id>" is call-scoped.
func ScopeAllowsCall(scope, callID string) bool {
	return scope == "api" || scope == "call:"+callID
}

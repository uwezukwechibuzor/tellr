// Package auth issues and verifies short-lived JWTs for Tellr API access.
// In dev the secret comes from API_JWT_SECRET (env); prod uses RS256 via
// WorkOS / Auth0 (plugged in via the Verifier interface).
package auth

import (
	"fmt"
	"time"

	"github.com/golang-jwt/jwt/v5"
)

const (
	tokenTTL      = 24 * time.Hour   // dev tokens last 24 h so the extension works without manual refresh
	callTokenTTL  = 15 * time.Minute // call-scoped tokens remain short-lived
	issuer        = "tellr-api"
)

// Claims is the payload embedded in every Tellr JWT.
type Claims struct {
	TenantID string `json:"tid"`
	UserID   string `json:"uid"`
	Role     string `json:"role"`
	Scope    string `json:"scope"` // "api" | "call:<id>"
	jwt.RegisteredClaims
}

// Service issues and verifies JWTs using HMAC-SHA256 with the given secret.
type Service struct {
	secret []byte
}

func NewService(secret string) *Service {
	return &Service{secret: []byte(secret)}
}

// Issue creates a signed JWT for the given user/tenant.
func (s *Service) Issue(tenantID, userID, role, scope string) (string, error) {
	now := time.Now()
	ttl := tokenTTL
	if scope != "api" {
		ttl = callTokenTTL
	}
	claims := Claims{
		TenantID: tenantID,
		UserID:   userID,
		Role:     role,
		Scope:    scope,
		RegisteredClaims: jwt.RegisteredClaims{
			Issuer:    issuer,
			IssuedAt:  jwt.NewNumericDate(now),
			ExpiresAt: jwt.NewNumericDate(now.Add(ttl)),
		},
	}
	token := jwt.NewWithClaims(jwt.SigningMethodHS256, claims)
	return token.SignedString(s.secret)
}

// Verify parses and validates a signed JWT, returning its claims.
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

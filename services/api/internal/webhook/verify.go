// Package webhook verifies HMAC-SHA256 signatures on inbound webhooks.
//
// Recall.ai sends a Svix-Signature header; we verify it matches the
// expected HMAC-SHA256 of the raw request body using the webhook secret.
//
// Ref: https://docs.svix.com/receiving/verifying-payloads/how
package webhook

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"strings"
)

// ErrInvalidSignature is returned when no provided signature matches.
var ErrInvalidSignature = errors.New("webhook: signature verification failed")

// Verify checks that at least one of the comma-separated signatures in
// sigHeader matches HMAC-SHA256(secret, body).
//
// sigHeader format (Svix): "v1,<base64sig1> v1,<base64sig2> ..."
// or a plain "sha256=<hex>" header used by some providers.
func Verify(secret []byte, body []byte, sigHeader string) error {
	if sigHeader == "" {
		return ErrInvalidSignature
	}

	mac := hmac.New(sha256.New, secret)
	mac.Write(body)
	expected := mac.Sum(nil)

	for _, part := range strings.Fields(sigHeader) {
		part = strings.TrimPrefix(part, "v1,")
		part = strings.TrimPrefix(part, "sha256=")
		// Try base64 (standard and raw/unpadded)
		for _, enc := range []*base64.Encoding{base64.StdEncoding, base64.RawStdEncoding} {
			if decoded, err := enc.DecodeString(part); err == nil && hmac.Equal(expected, decoded) {
				return nil
			}
		}
		// Try hex
		if hmacMatchesHex(expected, part) {
			return nil
		}
	}
	return ErrInvalidSignature
}

func hmacMatchesHex(expected []byte, hexStr string) bool {
	got, err := hex.DecodeString(hexStr)
	if err != nil {
		return false
	}
	return hmac.Equal(expected, got)
}

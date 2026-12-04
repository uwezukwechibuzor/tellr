module github.com/tellr-ai/tellr/gateway

go 1.23

require (
	github.com/tellr-ai/tellr/contracts v0.0.0
	nhooyr.io/websocket v1.8.17
)

replace github.com/tellr-ai/tellr/contracts => ../../packages/contracts/gen/go

module github.com/tellr-ai/tellr/api

go 1.23

require (
	github.com/go-chi/chi/v5 v5.1.0
	github.com/tellr-ai/tellr/contracts v0.0.0
)

replace github.com/tellr-ai/tellr/contracts => ../../packages/contracts/gen/go
